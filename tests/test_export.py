"""Disa aktarma: Prometheus metni ve HA JSON'u (saf), anahtarla korunan uclar (Linux + aiohttp)."""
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

import export as E  # noqa: E402

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

RAW = {
    "hostname": "ev", "version": "1.7.2",
    "m": {"cpu": 12.5, "iowait": 0.4, "mem_used": 2048, "mem_total": 8192, "swap_used": 0, "swap_total": 1024,
          "disk_used": 50.0, "disk_total": 200.0, "temp": 47.0, "rx": 1500, "tx": 300, "load": [0.5, 0.4, 0.3], "uptime": 7200},
    "ps": [{"Names": "jellyfin", "State": "running"}, {"Names": 'tuhaf"ad\\x\nyeni', "State": "exited"}],
    "monitors": [{"id": "m1", "name": "Modem", "type": "ping", "ok": True, "ms": 2.5, "paused": False},
                 {"id": "m2", "name": "Modem", "type": "ping", "ok": False, "ms": None, "paused": False},
                 {"name": "Yeni", "type": "http", "ok": None, "ms": None, "paused": False},
                 {"name": "Durdu", "type": "tcp", "ok": False, "ms": None, "paused": True}],
    "apt": (7, 2), "svc_updates": {"jellyfin": {"state": "available"}, "x": {"state": "current"}},
    "backup_ok": True, "backup_at": 1797900000, "alerts": 1, "now": 1797907200,
    "energy": {"watts": 18.5, "cpu_w": 8.5, "today_kwh": 0.21},
}


class Pure(unittest.TestCase):
    def test_snapshot(self):
        d = E.snapshot(RAW)
        self.assertEqual(d["mem_pct"], 25.0)
        self.assertEqual(d["disk_pct"], 25.0)
        self.assertEqual(d["disk_free_gb"], 150.0)
        self.assertEqual(d["net_rx_kbs"], 1.5)
        self.assertEqual(d["uptime_h"], 2.0)
        self.assertEqual((d["containers_running"], d["containers_total"]), (1, 2))
        self.assertEqual(d["monitors"]["Modem"], {"up": True, "ms": 2.5})
        self.assertEqual(d["monitors"]["Modem (m2)"], {"up": False, "ms": None})      # ayni ad ezilmez
        self.assertIsNone(d["monitors"]["Yeni"]["up"])
        self.assertIsNone(d["monitors"]["Durdu"]["up"])          # duraklatilmis kontrol "kapali" sayilmaz
        self.assertEqual((d["updates_apt"], d["updates_security"], d["updates_containers"]), (7, 2, 1))
        self.assertEqual(d["backup_age_h"], 2.0)
        self.assertEqual((d["power_w"], d["energy_today_kwh"]), (18.5, 0.21))

    def test_zero_totals_and_unknowns(self):
        raw = {**RAW, "m": {"mem_used": 0, "mem_total": 0, "disk_used": 0, "disk_total": 0, "temp": None}, "apt": None, "backup_at": None, "backup_ok": None}
        d = E.snapshot(raw)
        self.assertIsNone(d["mem_pct"])
        self.assertIsNone(d["disk_pct"])
        self.assertIsNone(d["updates_apt"])
        self.assertIsNone(d["backup_age_h"])
        text = E.to_prometheus(raw)
        self.assertNotIn("nextloom_temperature_celsius", text)
        self.assertNotIn("nextloom_updates_pending", text)
        self.assertNotIn("nextloom_backup_last_success", text)
        self.assertNotIn("nextloom_power_watts", E.to_prometheus({**raw, "energy": None}))

    def test_prometheus(self):
        text = E.to_prometheus(RAW)
        lines = text.splitlines()
        self.assertIn("nextloom_cpu_percent 12.5", lines)
        self.assertIn("nextloom_memory_used_bytes 2147483648", lines)
        self.assertIn("nextloom_disk_total_bytes 200000000000", lines)
        self.assertIn("nextloom_temperature_celsius 47.0", lines)
        self.assertIn('nextloom_container_up{name="jellyfin"} 1', lines)
        self.assertIn('nextloom_container_up{name="tuhaf\\"ad\\\\x\\nyeni"} 0', lines)   # kacis: " \ ve satir sonu
        self.assertIn('nextloom_container_update_available{name="jellyfin"} 1', lines)
        self.assertIn('nextloom_monitor_up{id="m1",name="Modem",type="ping"} 1', lines)
        self.assertIn('nextloom_monitor_up{id="m2",name="Modem",type="ping"} 0', lines)
        self.assertIn('nextloom_monitor_response_ms{id="m1",name="Modem",type="ping"} 2.5', lines)
        self.assertFalse(any("monitor_up" in ln and ("Yeni" in ln or "Durdu" in ln) for ln in lines))
        self.assertIn('nextloom_updates_pending{kind="apt"} 7', lines)
        self.assertIn("nextloom_backup_last_success 1", lines)
        self.assertIn("nextloom_backup_last_timestamp_seconds 1797900000", lines)
        self.assertIn("nextloom_power_watts 18.5", lines)
        self.assertIn("nextloom_energy_today_kwh 0.21", lines)
        self.assertIn('nextloom_info{hostname="ev",version="1.7.2"} 1', lines)
        self.assertTrue(text.endswith("\n"))
        for ln in lines:                                           # her ornegin bir HELP/TYPE satiri olmali
            if not ln.startswith("#"):
                name = ln.split("{")[0].split(" ")[0]
                self.assertIn(f"# TYPE {name} gauge", lines)


@unittest.skipIf(aiohttp is None, "aiohttp yok")
class Api(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(t / "data"))
        env.start()
        self.addCleanup(env.stop)
        import app
        self.app = app

        async def fake_ps():
            return [{"Names": "jellyfin", "State": "running"}]

        async def no_apt():
            return [{"security": True}, {"security": False}]

        patches = [mock.patch.object(app, "check_password", lambda pw: pw == "dogru"), mock.patch.object(app, "docker_ps", fake_ps),
                   mock.patch.object(E, "APT_DELAY", 3600)]       # acilista sayim yok: ilk okuma beklememeli
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.no_apt = no_apt
        app.FAILS.clear()
        (app.DATA / "export_token.txt").unlink(missing_ok=True)   # DATA modul yuklenirken sabitlenir; testler arasi paylasilir

    def run_steps(self, steps):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            a = self.app.make_app()
            self.app.pending_apt = self.no_apt
            async with TestClient(TestServer(a), cookies={"hl_session": "t"}) as c:
                origin = {"Origin": f"http://{c.host}:{c.port}"}
                out = []
                for kind, arg in steps:
                    if kind == "set":
                        r = await c.post("/api/export/settings", json=arg, headers=origin)
                        out.append((r.status, await r.json()))
                    elif kind == "sleep":
                        await asyncio.sleep(arg)
                        out.append(None)
                    elif kind == "get":
                        r = await c.get("/api/export/settings")
                        out.append((r.status, await r.json()))
                    else:                                   # disaridan okuma: cerezsiz istemci
                        path, tok = arg
                        hdr = {"Authorization": "Bearer " + tok} if tok is not None else {}
                        async with aiohttp.ClientSession() as s:
                            async with s.get(str(c.make_url(path)), headers=hdr) as r:
                                out.append((r.status, r.headers.get("Content-Type", ""), await r.text()))
                return out
        return asyncio.run(go())

    def test_off_by_default_then_enable_read_rotate_disable(self):
        res = self.run_steps([("read", ("/api/export/json", "x")), ("get", None),
                              ("set", {"password": "dogru", "action": "enable"})])
        self.assertEqual(res[0][0], 404)
        self.assertEqual(res[1][1]["enabled"], False)
        self.assertEqual(res[2][0], 200)
        tok = res[2][1]["token"]
        self.assertGreaterEqual(len(tok), 40)
        res = self.run_steps([("read", ("/api/export/prometheus", tok)), ("read", ("/api/export/json", tok)),
                              ("read", ("/api/export/json", "yanlis")), ("read", ("/api/export/json", None)), ("read", ("/api/export/json", "")),
                              ("set", {"password": "dogru", "action": "rotate"})])
        self.assertEqual(res[0][0], 200)
        self.assertTrue(res[0][1].startswith("text/plain"))
        self.assertIn('nextloom_container_up{name="jellyfin"} 1', res[0][2])
        self.assertEqual(res[1][0], 200)
        self.assertIn('"containers_running": 1', res[1][2])
        self.assertEqual([x[0] for x in res[2:5]], [401, 401, 401])
        new = res[5][1]["token"]
        self.assertNotEqual(new, tok)
        res = self.run_steps([("read", ("/api/export/json", tok)), ("read", ("/api/export/json", new)),
                              ("set", {"password": "dogru", "action": "disable"}), ("read", ("/api/export/json", new))])
        self.assertEqual([x[0] for x in res], [401, 200, 200, 404])
        self.assertFalse((self.app.DATA / "export_token.txt").exists())

    def test_wrong_password_changes_nothing(self):
        res = self.run_steps([("set", {"password": "yanlis", "action": "enable"}), ("get", None),
                              ("set", {"password": "dogru", "action": "bilinmeyen"})])
        self.assertEqual(res[0][0], 401)
        self.assertFalse(res[1][1]["enabled"])
        self.assertEqual(res[2][0], 400)

    def test_apt_counted_in_background(self):
        tok = self.run_steps([("set", {"password": "dogru", "action": "enable"})])[0][1]["token"]
        res = self.run_steps([("read", ("/api/export/json", tok)), ("sleep", 0.3), ("read", ("/api/export/json", tok))])
        self.assertIn('"updates_apt": null', res[0][2])           # ilk okuma beklemez
        self.assertIn('"updates_apt": 2', res[2][2])
        self.assertIn('"updates_security": 1', res[2][2])

if __name__ == "__main__":
    unittest.main()
