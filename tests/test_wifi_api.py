"""Panelden Wi-Fi guc tasarrufu uclari (gercek aiohttp uygulamasi, sahte nmcli). Linux + aiohttp ister."""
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

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class WifiPowerApi(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(t / "data"))
        env.start()
        self.addCleanup(env.stop)
        import app
        import features
        self.app = app
        self.calls, self.active, self.value, self.modify_rc, self.nmcli_rc = [], "u1:802-11-wireless:wlx1\nu2:802-3-ethernet:enp1\n", "default", 0, 0

        async def fake_sh(*cmd, timeout=20, stdin=None, sudo=False, mut=False):
            self.calls.append((sudo, list(cmd)))
            if cmd[:1] == ("nmcli",) and "--active" in cmd:
                return self.nmcli_rc, self.active
            if cmd[:3] == ("nmcli", "-g", "802-11-wireless.powersave"):
                return 0, self.value + "\n"
            if cmd[:3] == ("nmcli", "connection", "modify"):
                return self.modify_rc, "hata metni" if self.modify_rc else ""
            if cmd[:2] == ("systemctl", "is-active"):
                return 0, "active\n"
            return 0, ""

        for p in (mock.patch.object(features, "sh", fake_sh), mock.patch.object(app, "check_password", lambda pw: pw == "dogru")):
            p.start()
            self.addCleanup(p.stop)
        app.FAILS.clear()

    def call(self, method, body=None, path="/api/network/wifi"):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                c.session.headers.update({"Origin": f"http://{c.host}:{c.port}"})
                r = await c.request(method, path, json=body)
                return r.status, await r.json()
        return asyncio.run(go())

    def changes(self):
        return [c for c in self.calls if "modify" in c[1] or c[1][0] == "systemd-run"]

    def test_state_lists_active_wifi_and_timer(self):
        self.assertEqual(self.call("GET"), (200, {"available": True, "saving_off": False, "devices": ["wlx1"], "auto_reconnect": True}))
        self.value = "disable"
        self.assertTrue(self.call("GET")[1]["saving_off"])

    def test_no_nmcli_or_no_active_wifi_hides_the_setting(self):
        for rc, active in ((127, ""), (0, "u2:802-3-ethernet:enp1\n")):
            self.nmcli_rc, self.active = rc, active
            self.assertEqual(self.call("GET")[1]["available"], False)

    def test_turning_saving_off_writes_profile_then_reconnects_in_background(self):
        self.assertEqual(self.call("POST", {"saving_off": True, "password": "dogru"})[0], 200)
        self.assertEqual(self.changes(), [
            (True, ["nmcli", "connection", "modify", "uuid", "u1", "802-11-wireless.powersave", "2"]),
            (True, ["systemd-run", "--collect", "--on-active=2", "nmcli", "-w", "45", "connection", "up", "uuid", "u1", "ifname", "wlx1"]),
        ])
        self.calls.clear()
        self.call("POST", {"saving_off": False, "password": "dogru"})
        self.assertEqual(self.changes()[0][1][-1], "0")

    def test_wrong_password_or_bad_value_changes_nothing(self):
        self.assertEqual(self.call("POST", {"saving_off": True, "password": "yanlis"})[0], 401)
        self.assertEqual(self.call("POST", {"saving_off": "evet", "password": "dogru"})[0], 400)
        self.assertEqual(self.changes(), [])

    def test_auto_reconnect_can_be_switched_off_and_on(self):
        path = "/api/network/wifi/reconnect"
        for on, verb in ((False, "disable"), (True, "enable")):
            self.calls.clear()
            self.assertEqual(self.call("POST", {"on": on, "password": "dogru"}, path)[0], 200)
            self.assertEqual(self.timer_calls(), [(True, ["systemctl", verb, "--now", "nextloom-wifi.timer"])])
        self.calls.clear()
        self.assertEqual(self.call("POST", {"on": False, "password": "yanlis"}, path)[0], 401)
        self.assertEqual(self.call("POST", {"on": "hayir", "password": "dogru"}, path)[0], 400)
        self.assertEqual(self.timer_calls(), [])

    def timer_calls(self):   # panelin arka plan ornekleyicisi de ayni sh'i cagirir
        return [c for c in self.calls if "nextloom-wifi.timer" in c[1]]

    def test_failed_write_is_reported_and_does_not_reconnect(self):
        self.modify_rc = 4
        status, body = self.call("POST", {"saving_off": True, "password": "dogru"})
        self.assertEqual(status, 400)
        self.assertIn("hata metni", body["error"])
        self.assertEqual(len(self.changes()), 1)
