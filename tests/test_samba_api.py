"""Panelden Samba ayari uclari (gercek aiohttp uygulamasi). Linux + aiohttp ister."""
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

SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0, str(SERVER))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

from test_sambacfg import COMPOSE, CONF  # noqa: E402


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class SambaApi(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        env = mock.patch.dict(os.environ, HLP_DATA=str(self.t / "data"), HLP_DRYRUN="1", HLP_DRYLOG=str(self.t / "dry.log"))
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(shutil.rmtree, self.t, True)
        import app
        import features
        self.app, self.F = app, features
        ev = self.t / "services"
        (ev / "samba").mkdir(parents=True)
        (self.t / "depo").mkdir()
        (ev / "docker-compose.yml").write_text(COMPOSE)
        (ev / "samba" / "smb.conf").write_text(CONF)
        os.chmod(ev / "docker-compose.yml", 0o664)
        for p in (mock.patch.object(features, "EV", ev), mock.patch.object(features, "DEPO", self.t / "depo"),
                  mock.patch.object(features, "DRYRUN", True), mock.patch.object(app, "check_password", lambda pw: pw == "dogru")):
            p.start()
            self.addCleanup(p.stop)
        app.FAILS.clear()
        self.ev = ev

    def call(self, method, body=None):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                c.session.headers.update({"Origin": f"http://{c.host}:{c.port}"})
                r = await c.request(method, "/api/settings/samba", json=body)
                return r.status, await r.json()
        return asyncio.run(go())

    def files(self):
        return (self.ev / "docker-compose.yml").read_bytes(), (self.ev / "samba" / "smb.conf").read_bytes()

    def recreations(self):
        log = self.t / "dry.log"
        rows = [json.loads(ln)["argv"] for ln in log.read_text().splitlines()] if log.exists() else []
        return [a for a in rows if a[-1] == "samba" and "--force-recreate" in a]

    def test_get_reports_current(self):
        self.assertEqual(self.call("GET"), (200, {"available": True, "user": "homeuser", "depo": False, "depo_available": True, "disks": []}))

    def test_post_writes_both_files_and_recreates(self):
        status, _ = self.call("POST", {"panel_password": "dogru", "user": "homeuser-server", "depo": True})
        self.assertEqual(status, 200)
        compose, conf = (b.decode() for b in self.files())
        self.assertIn("- USER=homeuser-server", compose)
        self.assertIn("[Depo]", conf)
        self.assertEqual((self.ev / "docker-compose.yml").stat().st_mode & 0o777, 0o664)
        self.assertEqual(self.recreations(), [["docker", "compose", "--project-directory", str(self.ev), "up", "-d", "--force-recreate", "--no-deps", "samba"]])

    def test_wrong_password_and_bad_input_change_nothing(self):
        before = self.files()
        self.assertEqual(self.call("POST", {"panel_password": "yanlis", "user": "yeni", "depo": False})[0], 401)
        self.assertEqual(self.call("POST", {"panel_password": "dogru", "user": "root", "depo": False})[0], 400)
        shutil.rmtree(self.t / "depo")
        self.assertEqual(self.call("POST", {"panel_password": "dogru", "user": "yeni", "depo": True})[0], 400)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.recreations(), [])

    def test_failed_start_restores_files(self):
        before = self.files()

        async def down():
            return False

        with mock.patch.object(self.F, "samba_running", down):
            status, body = self.call("POST", {"panel_password": "dogru", "user": "yeni", "depo": True})
        self.assertEqual(status, 500)
        self.assertIn("eski", body["error"])
        self.assertEqual(self.files(), before)
        self.assertEqual(len(self.recreations()), 2)
