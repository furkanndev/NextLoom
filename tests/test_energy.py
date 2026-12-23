"""Guc ve maliyet: RAPL farkindan watt, ay tahmini, ayar dogrulama ve uclar (Linux + aiohttp)."""
import asyncio
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import energy as EN  # noqa: E402

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None


class Pure(unittest.TestCase):
    def test_cpu_watts(self):
        self.assertEqual(EN.cpu_watts((0, 0), (60, 600_000_000), None), 10.0)          # 600 J / 60 s
        self.assertEqual(EN.cpu_watts((0, 999_000_000), (10, 1_000_000), 1_000_000_000), 0.2)   # sayac sarmasi
        self.assertIsNone(EN.cpu_watts((0, 5), (10, 1), None))                          # sarma, aralik bilinmiyor
        self.assertIsNone(EN.cpu_watts((0, 0), (0, 10), None))
        self.assertIsNone(EN.cpu_watts((0, 0), (EN.MAX_GAP + 1, 10), None))              # uzun bosluk tahmin edilmez
        self.assertIsNone(EN.cpu_watts((0, 0), (1, 10 ** 12), None))                    # sacma deger

    def test_month_summary(self):
        now = time.mktime((2026, 12, 11, 0, 0, 0, 0, 0, -1))      # 1-10 Aralik olculdu
        days = {f"2026-12-{d:02d}": 500.0 for d in range(1, 11)}
        days["2026-11-30"] = 9999.0
        m = EN.month_summary(days, now)
        self.assertEqual(m["kwh"], 5.0)
        self.assertAlmostEqual(m["est_kwh"], 15.5, places=1)        # gunde 0.5 kWh x 31 gun
        self.assertEqual(EN.month_summary({}, now), {"kwh": 0.0, "est_kwh": None})
        fresh = EN.month_summary({"2026-12-11": 20.0}, now + 600)   # ilk 10 dakika: tahmin yok
        self.assertIsNone(fresh["est_kwh"])

    def test_norm_cfg(self):
        self.assertEqual(EN.norm_cfg({"base_w": "12.25", "price": "3,5".replace(",", "."), "currency": "₺"}),
                         {"base_w": 12.2, "price": 3.5, "currency": "₺"})
        self.assertEqual(EN.norm_cfg({"price": ""})["price"], None)
        self.assertIsInstance(EN.norm_cfg({"base_w": -1}), str)
        self.assertIsInstance(EN.norm_cfg({"base_w": "x"}), str)
        self.assertIsInstance(EN.norm_cfg({"price": 5000}), str)
        self.assertEqual(EN.norm_cfg({"currency": "\x07"})["currency"], "TL")


@unittest.skipIf(aiohttp is None, "aiohttp yok")
class Api(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        self.rapl = t / "rapl"
        self.rapl.mkdir()
        (self.rapl / "energy_uj").write_text("1000000000\n")
        (self.rapl / "max_energy_range_uj").write_text("262143328850\n")
        env = mock.patch.dict(os.environ, HLP_DATA=str(t / "data"), HLP_RAPL=str(self.rapl))
        env.start()
        self.addCleanup(env.stop)
        import app
        self.app = app
        (app.DATA / "energy.json").unlink(missing_ok=True)       # DATA modul yuklenirken sabitlenir
        p = mock.patch.object(EN, "SAMPLE_EVERY", 0.2)
        p.start()
        self.addCleanup(p.stop)

    def test_sample_settings_and_cost(self):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                origin = {"Origin": f"http://{c.host}:{c.port}"}
                uj = 1_000_000_000
                for _ in range(16):                                       # sayac surekli artar: 0.05 sn'de 0.25 J = 5 W
                    await asyncio.sleep(0.05)
                    uj += 250_000
                    (self.rapl / "energy_uj").write_text(f"{uj}\n")
                first = await (await c.get("/api/energy")).json()
                bad = await c.post("/api/energy/settings", json={"base_w": 999}, headers=origin)
                ok = await c.post("/api/energy/settings", json={"base_w": 0, "price": 2.5}, headers=origin)
                second = await (await c.get("/api/energy")).json()
                anon = None
                async with aiohttp.ClientSession() as s:
                    async with s.get(str(c.make_url("/api/energy"))) as r:
                        anon = r.status
                return first, bad.status, ok.status, second, anon
        first, bad, ok, second, anon = asyncio.run(go())
        self.assertTrue(first["available"])
        self.assertGreater(first["cpu_w"], 2)
        self.assertLess(first["cpu_w"], 10)
        self.assertAlmostEqual(first["watts"], first["cpu_w"] + 10, places=1)   # varsayilan taban 10 W
        self.assertIsNotNone(first["today_kwh"])
        self.assertIsNone(first["month_cost"])                    # fiyat girilmeden maliyet yok
        self.assertEqual(len(first["days"]), 30)
        self.assertEqual((bad, ok, anon), (400, 200, 401))
        self.assertEqual(second["price"], 2.5)
        self.assertIsNotNone(second["month_cost"])
        self.assertTrue((self.app.DATA / "energy.json").exists())  # kapanista yazildi

    def test_root_only_counter_read_with_sudo(self):
        real_read = Path.read_text

        def read_text(p, *a, **kw):                               # sunucudaki gibi: energy_uj yalnizca root'a acik
            if p.name == "energy_uj":
                raise PermissionError(13, "Permission denied")
            return real_read(p, *a, **kw)
        calls = []
        box = {"uj": 1_000_000_000}

        real_sh = EN.F.sh

        async def fake_sh(*cmd, sudo=False, timeout=20, **kw):
            if cmd[0] != "cat":                                   # diger moduller (ping vb.) ayni yardimciyi kullanir
                return await real_sh(*cmd, sudo=sudo, timeout=timeout, **kw)
            calls.append((cmd, sudo))
            box["uj"] += 1_000_000                                # her okumada 1 J
            return 0, f"{box['uj']}\n"

        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            with mock.patch.object(EN.F, "sh", fake_sh), mock.patch.object(Path, "read_text", read_text):
                async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                    await asyncio.sleep(0.5)
                    return await (await c.get("/api/energy")).json()
        d = asyncio.run(go())
        self.assertTrue(d["available"])
        self.assertIsNotNone(d["cpu_w"])
        self.assertGreaterEqual(len(calls), 2)
        self.assertTrue(all(sudo and cmd[1].endswith("energy_uj") for cmd, sudo in calls))

    def test_no_rapl(self):
        (self.rapl / "energy_uj").unlink()

        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                await asyncio.sleep(0.1)
                return await (await c.get("/api/energy")).json()
        d = asyncio.run(go())
        self.assertFalse(d["available"])
        self.assertIsNone(d["watts"])


if __name__ == "__main__":
    unittest.main()
