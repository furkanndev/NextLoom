"""Yerel hiz testi uclari (gercek aiohttp uygulamasi, sahte ip komutu). Linux + aiohttp ister."""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

NICS = [{"name": "enp1", "kind": "ethernet", "speed": 100, "state": "up"}, {"name": "wlx1", "kind": "wifi", "speed": None, "state": "up"}]


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class SpeedApi(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        import app
        import features
        import speedtest
        self.app, self.S, self.dev, self.asked = app, speedtest, "wlx1", []

        async def fake_sh(*cmd, **kw):
            if cmd[:4] == ("ip", "-j", "route", "get"):
                self.asked.append(cmd[4])
                return 0, json.dumps([{"dst": cmd[4], "dev": self.dev}])
            return 0, ""
        for p in (mock.patch.object(features, "sh", fake_sh), mock.patch.object(app, "DATA", t), mock.patch.object(speedtest, "read_net", lambda: NICS)):
            p.start()
            self.addCleanup(p.stop)

    def call(self, fn, login=True):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"} if login else {}) as c:
                c.session.headers.update({"Origin": f"http://{c.host}:{c.port}"})
                return await fn(c)
        return asyncio.run(go())

    def test_path_follows_the_route_to_the_client(self):
        async def go(c):
            return [await (await c.get("/api/network/speed", headers={"X-Forwarded-For": ip})).json() for ip in ("192.168.1.5", "bozuk; ls")]
        wifi, bad = self.call(go)
        self.assertEqual((wifi["kind"], wifi["dev"], wifi["cable_idle"]), ("wifi", "wlx1", True))
        self.assertEqual(self.asked, ["192.168.1.5"])   # gecersiz adres komuta verilmez
        self.assertEqual(bad["kind"], "unknown")
        self.dev = "enp1"
        cable = self.call(go)[0]
        self.assertEqual((cable["kind"], cable["speed"], cable["cable_idle"]), ("ethernet", 100, False))
        self.dev = "tailscale0"
        self.assertEqual(self.call(go)[0]["kind"], "vpn")

    def test_download_stops_on_time_and_does_not_compress(self):
        async def go(c):
            t0 = time.time()
            r = await c.get("/api/network/speed/down?s=1")
            n = len(await r.read())
            return r, n, time.time() - t0
        r, n, secs = self.call(go)
        self.assertEqual(r.status, 200)
        self.assertGreater(n, 1 << 20)
        self.assertLess(secs, 4)
        self.assertNotIn("Content-Encoding", r.headers)
        self.assertEqual(r.headers["Cache-Control"], "no-store")

    def test_upload_is_counted_and_capped(self):
        async def go(c):
            ok = await (await c.post("/api/network/speed/up", data=b"x" * 3_000_000)).json()
            with mock.patch.object(self.S, "UP_MAX", 1000):
                return ok, (await c.post("/api/network/speed/up", data=b"x" * 3_000_000)).status
        ok, status = self.call(go)
        self.assertEqual(ok["bytes"], 3_000_000)
        self.assertEqual(status, 413)

    def test_second_test_is_refused_and_lock_is_released(self):
        async def go(c):
            a = await c.get("/api/network/speed/down?s=1")
            await a.content.readany()
            busy = (await c.get("/api/network/speed/down?s=1")).status
            a.close()   # sekme kapandi
            for _ in range(40):
                await asyncio.sleep(0.1)
                r = await c.get("/api/network/speed/down?s=1")
                if r.status == 200:
                    r.close()
                    return busy, 200
            return busy, r.status
        self.assertEqual(self.call(go), (409, 200))

    def test_login_is_required(self):
        async def go(c):
            return [(await c.get("/api/network/speed/down?s=1")).status, (await c.post("/api/network/speed/up", data=b"x")).status]
        self.assertEqual(self.call(go, login=False), [401, 401])
