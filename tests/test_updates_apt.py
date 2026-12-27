"""Guncellemeler sayfasi: 'Tumunu guncelle' yeni paket isteyen guncellemeleri de (orn. cekirdek) kurmali."""
import asyncio
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None


class Scripts(unittest.TestCase):
    def test_wizard_upgrade_installs_new_dependencies(self):
        text = (ROOT / "deploy" / "remote" / "update.sh").read_text(encoding="utf-8")
        line = next(ln for ln in text.splitlines() if re.search(r"\bupgrade$", ln.strip()))
        self.assertIn("--with-new-pkgs", line)


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class Upgrade(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        import app
        import features
        self.app, self.calls, self.listed = app, [], "Listing...\n"

        async def sh(*cmd, timeout=20, stdin=None, sudo=False, mut=False):
            self.calls.append(list(cmd))
            return 0, self.listed if cmd[:2] == ("apt", "list") else ""

        for p in (mock.patch.object(features, "sh", sh), mock.patch.object(app, "DATA", self.t),
                  mock.patch.object(app.shutil, "which", lambda n: "/usr/bin/" + n),
                  mock.patch.object(app, "check_password", lambda pw: pw == "dogru")):
            p.start()
            self.addCleanup(p.stop)
        app.FAILS.clear()

    def upgrade(self):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                c.session.headers.update({"Origin": f"http://{c.host}:{c.port}"})
                r = await c.post("/api/updates/upgrade", json={"password": "dogru"})
                self.assertEqual(r.status, 200)
                for _ in range(100):
                    job = (await (await c.get("/api/updates")).json())["job"]
                    if job["state"] != "running":
                        return job
                    await asyncio.sleep(0.02)
                self.fail("islem bitmedi")
        return asyncio.run(go())

    def test_upgrade_installs_new_dependencies_but_never_removes(self):
        job = self.upgrade()
        self.assertEqual((job["state"], job["left"]), ("done", 0))
        cmd = next(c for c in self.calls if "upgrade" in c)
        self.assertIn("--with-new-pkgs", cmd)
        self.assertFalse({"dist-upgrade", "full-upgrade"} & set(cmd))

    def test_packages_that_stay_behind_are_counted(self):
        self.listed = "Listing...\nlibfoo/resolute-updates 2.0 amd64 [upgradable from: 1.0]\n"
        self.assertEqual(self.upgrade()["left"], 1)

    def telegram(self, text, setup=None, wait=True):
        """Bot komutunu calistirir; (yanit, gonderilen bildirimler) doner."""
        import telegram_bot
        sent = []

        async def go():
            async with TestClient(TestServer(self.app.make_app())):
                async def notify_send(title, body, urgent=False):
                    sent.append((title, body, urgent))
                    return True
                self.app.notify_send = notify_send
                if setup:
                    setup()
                reply = await self.app.telegram_cmd(*telegram_bot.parse_bot_command(text))
                for _ in range(100 if wait else 5):
                    if wait and sent:
                        break
                    await asyncio.sleep(0.02)
                return reply
        return asyncio.run(go()), sent

    def upgraded(self):
        return any("upgrade" in c for c in self.calls)

    def test_telegram_upgrades_system_and_reports_even_in_quiet_hours(self):
        reply, sent = self.telegram("/guncelle")
        self.assertIn("başlatıldı", reply)
        self.assertTrue(self.upgraded())
        self.assertFalse(any(c[0] == "docker" and "pull" in c for c in self.calls))
        self.assertEqual(len(sent), 1)
        self.assertTrue(sent[0][2])

    def test_telegram_update_takes_no_parameter(self):
        reply, sent = self.telegram("/guncelle jellyfin", wait=False)
        self.assertIn("parametre", reply)
        self.assertFalse(self.upgraded())
        self.assertEqual(sent, [])

    def test_telegram_update_refuses_while_busy(self):
        for name in ("update_running", "backup_running", "backup_busy"):
            with self.subTest(name):
                reply, sent = self.telegram("/guncelle", lambda: setattr(self.app, name, lambda: True), wait=False)
                self.assertIn("sürüyor", reply)
                self.assertFalse(self.upgraded())
                self.assertEqual(sent, [])

    def test_telegram_reports_failure(self):
        import features
        ok_sh = features.sh

        async def sh(*cmd, **kw):
            return (100, "E: kilit") if "upgrade" in cmd else await ok_sh(*cmd, **kw)

        with mock.patch.object(features, "sh", sh):
            _, sent = self.telegram("/guncelle")
        self.assertIn("başarısız", sent[0][0])



if __name__ == "__main__":
    unittest.main()
