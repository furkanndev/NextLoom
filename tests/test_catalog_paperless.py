"""Paperless-ngx katalog girdisi: web sunucusu + Valkey. Linux ister (features pwd kullanir)."""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

try:
    import aiohttp
except ImportError:
    aiohttp = None


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class PaperlessCatalog(unittest.TestCase):
    def setUp(self):
        import catalog
        import features
        self.C = catalog
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        for target, name, value in ((features, "EV", self.t / "services"), (features, "DOWNLOADS", self.t / "downloads"),
                                    (catalog, "APPS_DIR", self.t / "services" / "apps")):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.app = catalog.BY_ID["paperless-ngx"]
        self.d = catalog.APPS_DIR / "paperless-ngx"
        self.d.mkdir(parents=True)

    def write(self, url="https://192.168.1.10:18200"):
        asyncio.run(self.C.write_custom(self.app, 28299, self.d, self.t / "photos", url))
        return (self.d / "docker-compose.yml").read_text()

    def test_compose_is_paperless_with_data_inside_the_app_folder(self):
        text = self.write()
        for part in ("container_name: hlapp-paperless-ngx\n", "container_name: hlapp-paperless-ngx-redis\n",
                     '"127.0.0.1:28299:8000"', "./data/data:/usr/src/paperless/data", "./data/media:/usr/src/paperless/media",
                     f"{self.t / 'downloads' / 'paperless-inbox'}:/usr/src/paperless/consume",
                     "PAPERLESS_URL=https://192.168.1.10:18200\n", "PAPERLESS_OCR_LANGUAGE=tur+eng\n",
                     f"USERMAP_UID={os.getuid()}\n"):
            self.assertIn(part, text)
        self.assertNotIn("immich", text)
        self.assertNotIn("@", text)
        self.assertNotIn("\nvolumes:", text)   # adli birim yok: yedege girmez, "down -v" siler
        for sub in ("data", "media", "export"):
            self.assertTrue((self.d / "data" / sub).is_dir())

    def test_secret_is_private_and_survives_reinstall_while_url_follows_the_new_port(self):
        self.write()
        env = self.d / ".env"
        first = env.read_text()
        self.assertGreaterEqual(len(self.C.read_env(env)["PAPERLESS_SECRET_KEY"]), 50)
        self.assertEqual(env.stat().st_mode & 0o777, 0o600)
        text = self.write("https://192.168.1.10:18207")
        self.assertEqual(env.read_text(), first)
        self.assertIn("PAPERLESS_URL=https://192.168.1.10:18207\n", text)
        self.assertNotIn(self.C.read_env(env)["PAPERLESS_SECRET_KEY"], text)

    def test_backup_takes_documents_and_skips_the_inbox(self):
        self.write()
        core = mock.Mock(DATA=self.t / "config")
        core.DATA.mkdir()
        (core.DATA / "apps.json").write_text(json.dumps({"paperless-ngx": {"pubport": 1, "hostport": 2}}))
        [plan] = self.C.backup_plan(core)
        self.assertIn(self.d / "data", plan["paths"])
        self.assertIn(self.d / ".env", plan["paths"])
        self.assertEqual(plan["skipped"], [str(self.t / "downloads" / "paperless-inbox")])
        self.assertTrue(plan["stop"])


if __name__ == "__main__":
    unittest.main()
