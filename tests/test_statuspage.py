"""Durum sayfasi: calisma orani, secim dogrulama, herkese acik cikti ve uclar (Linux + aiohttp)."""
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

import statuspage as S  # noqa: E402

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

NOW = 1_800_000_000


class Pure(unittest.TestCase):
    def test_uptime(self):
        outs = [{"id": "a", "start": NOW - 3600, "end": NOW - 1800},      # 30 dk kesinti
                {"id": "a", "start": NOW - 600, "end": None},            # suren 10 dk
                {"id": "b", "start": NOW - 3600, "end": None}]
        self.assertEqual(S.uptime_pct(outs, "a", NOW - 86400, NOW, 0), round(100 * (1 - 2400 / 86400), 2))
        self.assertEqual(S.uptime_pct(outs, "a", NOW - 86400, NOW, NOW - 7200), round(100 * (1 - 2400 / 7200), 2))   # eklenmeden oncesi sayilmaz
        self.assertIsNone(S.uptime_pct(outs, "a", NOW - 86400, NOW, NOW - 10))
        self.assertEqual(S.uptime_pct([], "x", NOW - 86400, NOW, 0), 100.0)
        old = [{"id": "a", "start": NOW - 10 * 86400, "end": NOW - 9 * 86400}]
        self.assertEqual(S.uptime_pct(old, "a", NOW - 86400, NOW, 0), 100.0)  # pencere disi

    def test_norm_items(self):
        old = [{"kind": "monitor", "id": "router", "added": 123}]
        got = S.norm_items([{"kind": "monitor", "id": "router"}, {"kind": "service", "id": "jellyfin"},
                            {"kind": "service", "id": "jellyfin"}, {"kind": "service", "id": ""}], old)
        self.assertEqual([(x["kind"], x["id"]) for x in got], [("monitor", "router"), ("service", "jellyfin")])
        self.assertEqual(got[0]["added"], 123)
        self.assertGreater(got[1]["added"], 0)
        self.assertIsNone(S.norm_items([{"kind": "dosya", "id": "x"}], []))
        self.assertIsNone(S.norm_items("x", []))
        self.assertIsNone(S.norm_items([{"kind": "service", "id": str(i)} for i in range(S.MAX_ITEMS + 1)], []))

    def test_build_public_hides_targets(self):
        cfg = {"title": "Evim", "items": [{"kind": "monitor", "id": "r", "added": 0}, {"kind": "monitor", "id": "p", "added": 0},
                                          {"kind": "monitor", "id": "silindi", "added": 0}, {"kind": "service", "id": "jellyfin", "added": 0},
                                          {"kind": "service", "id": "yok", "added": 0}]}
        mons = [{"id": "r", "name": "Router", "type": "ping", "target": "192.168.1.1", "ok": True, "ms": 1.0},
                {"id": "p", "name": "Duran", "type": "ping", "target": "10.0.0.9", "ok": False, "paused": True}]
        ps = [{"Names": "jellyfin", "State": "running", "Image": "jellyfin/jellyfin:10.9"}]
        d = S.build_public(cfg, mons, ps, {"jellyfin": "Jellyfin"}, [], [{"id": "svc:jellyfin", "start": NOW - 864, "end": None}], NOW)
        self.assertEqual(d["title"], "Evim")
        self.assertEqual([(x["name"], x["state"]) for x in d["items"]],
                         [("Router", "up"), ("Duran", "maintenance"), ("Jellyfin", "up"), ("yok", "down")])
        self.assertEqual(d["items"][2]["up24"], 99.0)
        self.assertEqual((d["overall"], d["down"]), ("down", 1))
        text = repr(d)
        for leak in ("192.168", "10.0.0.9", "ping", "10.9", "target"):
            self.assertNotIn(leak, text)
        self.assertEqual(S.build_public({"items": []}, [], [], {}, [], [], NOW)["overall"], "unknown")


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
        self.ps = [{"Names": "jellyfin", "State": "running"}]

        async def fake_ps():
            return self.ps

        for p in [mock.patch.object(app, "check_password", lambda pw: pw == "dogru"), mock.patch.object(app, "docker_ps", fake_ps)]:
            p.start()
            self.addCleanup(p.stop)
        app.FAILS.clear()
        for n in ("statuspage.json", "status_outages.json"):        # DATA modul yuklenirken sabitlenir
            (app.DATA / n).unlink(missing_ok=True)

    def run_steps(self, steps):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            a = self.app.make_app()
            async with TestClient(TestServer(a), cookies={"hl_session": "t"}) as c:
                origin = {"Origin": f"http://{c.host}:{c.port}"}
                out = []
                for kind, arg in steps:
                    if kind == "set":
                        r = await c.post("/api/status-page/settings", json=arg, headers=origin)
                        out.append((r.status, await r.json()))
                    elif kind == "get":
                        r = await c.get("/api/status-page/settings")
                        out.append((r.status, await r.json()))
                    else:                                   # disaridan: cerezsiz istemci
                        async with aiohttp.ClientSession() as s:
                            async with s.get(str(c.make_url(arg))) as r:
                                out.append((r.status, await r.text()))
                return out
        return asyncio.run(go())

    def test_off_then_enable_and_read_without_session(self):
        res = self.run_steps([("public", "/api/status-page"), ("public", "/api/status-page/settings"), ("get", None),
                              ("set", {"password": "yanlis", "enabled": True, "items": []}),
                              ("set", {"password": "dogru", "enabled": True, "items": [{"kind": "x", "id": "y"}]}),
                              ("set", {"password": "dogru", "enabled": True, "title": "Ev\x07 sunucusu",
                                       "items": [{"kind": "service", "id": "jellyfin"}, {"kind": "service", "id": "samba"}]}),
                              ("public", "/api/status-page"), ("public", "/status")])
        self.assertEqual(res[0][0], 404)
        self.assertEqual(res[1][0], 401)                    # ayarlar oturum ister
        self.assertEqual(res[2][0], 200)
        self.assertFalse(res[2][1]["enabled"])
        self.assertIn({"id": "jellyfin", "name": "Jellyfin"}, res[2][1]["available"]["service"])
        self.assertEqual(res[3][0], 401)
        self.assertEqual(res[4][0], 400)
        self.assertEqual(res[5][0], 200)
        self.assertEqual(res[5][1]["title"], "Ev sunucusu")
        self.assertEqual(res[6][0], 200)
        self.assertIn('"name": "Jellyfin", "kind": "service", "state": "up"', res[6][1])
        self.assertIn('"name": "Samba", "kind": "service", "state": "down"', res[6][1])
        self.assertEqual(res[7][0], 200)
        self.assertIn("status.js", res[7][1])

    def test_sample_records_service_outage(self):
        self.run_steps([("set", {"password": "dogru", "enabled": True, "items": [{"kind": "service", "id": "jellyfin"}]})])
        self.ps = [{"Names": "jellyfin", "State": "exited"}]
        captured = {}

        async def go():
            a = self.app.make_app()
            with mock.patch.object(S, "SAMPLE_EVERY", 0.05):
                async with TestClient(TestServer(a)) as c:
                    await asyncio.sleep(0.4)
                    async with aiohttp.ClientSession() as s:
                        async with s.get(str(c.make_url("/api/status-page"))) as r:
                            captured["body"] = await r.json()
        asyncio.run(go())
        item = captured["body"]["items"][0]
        self.assertEqual(item["state"], "down")
        log = (self.app.DATA / "status_outages.json").read_text(encoding="utf-8")
        self.assertIn('"svc:jellyfin"', log)               # iki basarisiz olcum: kesinti acildi


if __name__ == "__main__":
    unittest.main()
