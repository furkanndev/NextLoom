"""Otomatik guvenlik guncellemeleri: izin listesi uretimi (Mint/Ubuntu/Debian) ve panel uclari. Linux + aiohttp ister."""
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
    import secupdates as S
except ImportError:
    aiohttp = None

MINT = 'NAME="Linux Mint"\nVERSION_CODENAME=zena\nID=linuxmint\nID_LIKE="ubuntu debian"\nUBUNTU_CODENAME=noble\n'
UBUNTU = 'NAME="Ubuntu"\nVERSION_CODENAME=noble\nID=ubuntu\nID_LIKE=debian\nUBUNTU_CODENAME=noble\n'
DEBIAN = 'PRETTY_NAME="Debian GNU/Linux 12"\nVERSION_CODENAME=bookworm\nID=debian\n'


@unittest.skipIf(aiohttp is None, "aiohttp yok")
class Origins(unittest.TestCase):
    def test_mint_uses_ubuntu_codename_not_mint_codename(self):
        self.assertEqual(S.security_origins(S.read_release(MINT)), ["origin=Ubuntu,archive=noble-security"])

    def test_ubuntu(self):
        self.assertEqual(S.security_origins(S.read_release(UBUNTU)), ["origin=Ubuntu,archive=noble-security"])

    def test_debian_security_only(self):
        o = S.security_origins(S.read_release(DEBIAN))
        self.assertTrue(o and all("security" in x.lower() or "Debian-Security" in x for x in o))
        self.assertFalse(any(x.endswith("label=Debian") for x in o))

    def test_unknown_or_hostile(self):
        self.assertIsNone(S.security_origins(S.read_release("ID=arch\n")))
        self.assertIsNone(S.security_origins(S.read_release('ID=debian\nVERSION_CODENAME="x;}{"\n')))
        self.assertIsNone(S.security_origins({}))

    def test_conf_clears_defaults_and_never_reboots(self):
        txt = S.conf_text(True, ["origin=Ubuntu,archive=noble-security"])
        self.assertIn("#clear Unattended-Upgrade::Allowed-Origins;", txt)
        self.assertIn('Automatic-Reboot "false"', txt)
        self.assertIn('"origin=Ubuntu,archive=noble-security";', txt)
        self.assertTrue(S.conf_enabled(txt))
        self.assertFalse(S.conf_enabled(S.conf_text(False, [])))

    def test_recent_log(self):
        log = "x INFO Starting\ny INFO Packages that will be upgraded: curl\nz INFO All upgrades installed\nq DEBUG noise\n"
        self.assertEqual(len(S.recent_log(log)), 2)


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class Api(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(t / "data"))
        env.start()
        self.addCleanup(env.stop)
        import app
        import features
        self.app, self.t = app, t
        (t / "os-release").write_text(MINT)
        self.calls, self.installed = [], False

        async def fake_sh(*cmd, timeout=20, stdin=None, sudo=False, mut=False):
            self.calls.append((sudo, list(cmd), stdin))
            if cmd[:1] == ("dpkg-query",):
                return (0, "install ok installed") if self.installed else (1, "")
            if cmd[:1] == ("tee",):
                Path(cmd[1]).write_text(stdin)
                return 0, ""
            if cmd[:2] == ("apt-config", "dump"):
                return 0, 'Unattended-Upgrade::Allowed-Origins:: "origin=Ubuntu,archive=noble-security";\n'
            if cmd[:3] == ("env", "DEBIAN_FRONTEND=noninteractive", "apt-get"):
                self.installed = True
            return 0, ""

        patches = [mock.patch.object(features, "sh", fake_sh), mock.patch.object(app, "check_password", lambda pw: pw == "dogru"),
                   mock.patch.object(S, "CONF", t / "52nextloom-security"), mock.patch.object(S, "OS_RELEASE", t / "os-release"),
                   mock.patch.object(S, "LOG", t / "none.log"), mock.patch.object(app.shutil, "which", lambda n: "/usr/bin/" + n)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        app.FAILS.clear()

    def call(self, method, body=None):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                c.session.headers.update({"Origin": f"http://{c.host}:{c.port}"})
                r = await c.request(method, "/api/secupdates", json=body)
                st, js = r.status, await r.json()
                await asyncio.sleep(0.3)        # arka plan gorevi
                return st, js, await (await c.get("/api/secupdates")).json()
        return asyncio.run(go())

    def test_status_off_by_default(self):
        st, js, after = self.call("GET")
        self.assertEqual(st, 200)
        self.assertTrue(js["supported"] and not js["installed"] and not js["enabled"])

    def test_enable_installs_package_writes_conf_and_starts_timers(self):
        st, js, after = self.call("POST", {"enabled": True, "password": "dogru"})
        self.assertEqual((st, js), (200, {"ok": True}))
        self.assertTrue(after["installed"] and after["enabled"], after)
        self.assertEqual(after["job"]["state"], "done")
        conf = (self.t / "52nextloom-security").read_text()
        self.assertIn("noble-security", conf)
        self.assertNotIn("zena", conf)
        cmds = [c for _, c, _ in self.calls]
        self.assertTrue(any(c[-1] == "unattended-upgrades" and "apt-get" in c for c in cmds))
        self.assertTrue(any(c[:3] == ["systemctl", "enable", "--now"] for c in cmds))

    def test_already_installed_is_not_reinstalled(self):
        self.installed = True
        self.call("POST", {"enabled": True, "password": "dogru"})
        self.assertFalse(any("apt-get" in c for _, c, _ in self.calls))

    def test_disable_writes_zero(self):
        self.installed = True
        self.call("POST", {"enabled": True, "password": "dogru"})
        _, _, after = self.call("POST", {"enabled": False, "password": "dogru"})
        self.assertFalse(after["enabled"])
        self.assertIn('Unattended-Upgrade "0"', (self.t / "52nextloom-security").read_text())

    def test_wrong_password_changes_nothing(self):
        st, js, _ = self.call("POST", {"enabled": True, "password": "yanlis"})
        self.assertNotEqual(st, 200)
        self.assertFalse((self.t / "52nextloom-security").exists())

    def test_leftover_default_origins_means_not_enabled(self):
        import features
        orig = features.sh

        async def leaky(*cmd, **kw):
            if cmd[:2] == ("apt-config", "dump"):
                return 0, 'Unattended-Upgrade::Allowed-Origins:: "${distro_id}:${distro_codename}-security";\n'
            return await orig(*cmd, **kw)
        with mock.patch.object(features, "sh", leaky):
            _, _, after = self.call("POST", {"enabled": True, "password": "dogru"})
        self.assertEqual(after["job"]["state"], "error")
        self.assertFalse(after["enabled"])

    def test_unknown_distro_refuses_enable(self):
        (self.t / "os-release").write_text("ID=arch\n")
        st, js, _ = self.call("POST", {"enabled": True, "password": "dogru"})
        self.assertEqual(st, 400)
        self.assertFalse((self.t / "52nextloom-security").exists())


if __name__ == "__main__":
    unittest.main()
