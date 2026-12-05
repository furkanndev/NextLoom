"""Yedek yukleme/indirme uclari (gercek aiohttp uygulamasi). Linux + aiohttp ister."""
import asyncio
import io
import os
import shutil
import sys
import tarfile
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
class BackupApi(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(self.t / "data"), HLP_BACKUP_DIR=str(self.t / "backups"), HLP_DRYRUN="1",
                              HLP_DRYLOG=str(self.t / "dry.log"), HLP_NO_SUDO="1", HLP_FILES=str(self.t / "files"))
        env.start()
        self.addCleanup(env.stop)
        import app
        import features
        self.app = app
        real_sh = features.sh

        async def sh(*cmd, **kw):   # bu makinede xrdp kurulu olsa da testte "kurulu degil" sayilir
            return (1, "") if cmd[:2] == ("systemctl", "cat") else await real_sh(*cmd, **kw)

        # features baska bir test modulu tarafindan once ithal edilmis olabilir; ortam degiskenleri o zaman etkisiz kalir.
        # Yamalanmazsa testler gercek yedek klasorune yazar ve komutlari gercekten calistirir.
        for p in (mock.patch.object(features, "BACKUP_DIR", self.t / "backups"), mock.patch.object(features, "DRYRUN", True),
                  mock.patch.object(features, "sh", sh), mock.patch.object(app, "DATA", self.t / "data"),
                  mock.patch.object(app, "check_password", lambda pw: pw == "dogru")):
            p.start()
            self.addCleanup(p.stop)
        app.FAILS.clear()

    def archive(self, gz=False):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz" if gz else "w") as tf:
            info = tarfile.TarInfo("home/eski/ev-sunucusu/vaultwarden-data/db")
            info.size = 3
            tf.addfile(info, io.BytesIO(b"abc"))
        return buf.getvalue()

    def call(self, fn):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}, auto_decompress=False) as c:
                origin = f"http://{c.host}:{c.port}"
                c.session.headers.update({"Origin": origin})
                return await fn(c)
        return asyncio.run(go())

    def upload(self, c, name, data):
        fd = aiohttp.FormData()
        fd.add_field("file", data, filename=name)
        return c.post("/api/backups/upload", data=fd)

    def test_upload_list_download_and_contents(self):
        data = self.archive()   # tarayicinin acip kaydettigi duz tar

        async def go(c):
            r = await self.upload(c, "nextloom-20261203-040026.tar.gz", data)
            self.assertEqual(r.status, 200, await r.text())
            name = (await r.json())["name"]
            tok = self.t / "backups" / name
            self.assertEqual(tok.read_bytes(), data)
            units = await (await c.get(f"/api/backups/{name}/contents")).json()
            self.assertEqual(units["old_user"], "eski")
            self.assertEqual([u["id"] for u in units["units"]], ["vaultwarden-data"])   # eski yol, yeni duzendeki birimle eslesir
        self.call(go)

    def test_download_is_not_content_encoded(self):
        gz = self.archive(gz=True)

        async def go(c):
            (self.t / "backups").mkdir(exist_ok=True)
            (self.t / "backups" / "nextloom-20260101-000000.tar.gz").write_bytes(gz)
            tok = await (await c.post("/api/backups/token", json={"name": "nextloom-20260101-000000.tar.gz", "password": "dogru"})).json()
            r = await c.get("/api/backups/download?token=" + tok["token"])
            self.assertEqual(r.status, 200)
            self.assertNotIn("Content-Encoding", r.headers)
            self.assertEqual(await r.read(), gz)
        self.call(go)

    def test_missing_service_gives_a_clear_error_and_install_needs_password(self):
        async def go(c):
            r = await c.post("/api/system/unit", json={"unit": "xrdp", "action": "start"})
            self.assertEqual(r.status, 400)
            self.assertIn("kurulu değil", (await r.json())["error"])
            r = await c.post("/api/system/unit", json={"unit": "xrdp", "action": "install", "password": "yanlis"})
            self.assertEqual(r.status, 401)
            r = await c.post("/api/system/unit", json={"unit": "xrdp", "action": "install", "password": "dogru"})
            self.assertEqual(r.status, 200, await r.text())
            self.assertIn("access.sh", (self.t / "dry.log").read_text())
            r = await c.post("/api/system/unit", json={"unit": "ssh", "action": "install", "password": "dogru"})
            self.assertEqual(r.status, 400)
        self.call(go)

    def test_upload_rejects_non_backup_and_leaves_nothing(self):
        async def go(c):
            before = set((self.t / "backups").glob("*")) if (self.t / "backups").exists() else set()
            r = await self.upload(c, "x.tar.gz", b"bu bir arsiv degil")
            self.assertEqual(r.status, 400)
            self.assertEqual(set((self.t / "backups").glob("*")), before)
        self.call(go)


if __name__ == "__main__":
    unittest.main()
