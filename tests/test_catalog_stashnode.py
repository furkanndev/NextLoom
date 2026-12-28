"""StashNode katalog girdisi: kaynaktan derlenen uygulama. Linux ister (features pwd kullanir)."""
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
class StashNodeCatalog(unittest.TestCase):
    def setUp(self):
        import catalog
        import features
        self.C = catalog
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        for name, value in (("EV", self.t / "services"), ("DOWNLOADS", self.t / "downloads"), ("DEPO", self.t / "depo")):
            p = mock.patch.object(features, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(catalog, "APPS_DIR", self.t / "services" / "apps")
        p.start()
        self.addCleanup(p.stop)
        self.app = catalog.BY_ID["stashnode"]
        self.d = catalog.APPS_DIR / "stashnode"
        self.d.mkdir(parents=True)
        self.src = self.t / "services" / "sources" / "stashnode"

    def write(self):
        asyncio.run(self.C.write_custom(self.app, 28299, self.d, self.t / "photos"))

    def test_missing_source_is_a_clear_error(self):
        with self.assertRaisesRegex(RuntimeError, "Kaynak kod"):
            self.write()

    def test_compose_builds_from_source_and_keeps_data_in_the_app_folder(self):
        self.src.mkdir(parents=True)
        (self.src / "Dockerfile").write_text("FROM scratch\n")
        self.write()
        text = (self.d / "docker-compose.yml").read_text()
        for part in (f"context: {self.src}\n", "container_name: hlapp-stashnode\n", '"127.0.0.1:28299:8484"',
                     "./data/config:/app/config", "./data/db:/app/data", f"{self.t / 'downloads' / 'StashNode'}:/app/downloads",
                     "API_KEY=${API_KEY:-}"):
            self.assertIn(part, text)
        self.assertNotIn("@", text)

    def test_every_install_gives_the_disks(self):
        self.src.mkdir(parents=True)
        (self.src / "Dockerfile").write_text("FROM scratch\n")
        (self.t / "depo").mkdir()
        depo = f'      - "{self.t / "depo" / "StashNode"}:/app/depo"\n'
        with mock.patch("os.path.ismount", return_value=True):
            for _ in range(2):   # yeniden kurulum satirlari silmez, cogaltmaz
                self.write()
                text = (self.d / "docker-compose.yml").read_text()
                self.assertEqual(text.count(depo), 1)
                self.assertEqual(text.count("      - /mnt/nextloom:/app/diskler:rslave\n    ports:\n"), 1)
        self.assertTrue((self.t / "depo" / "StashNode").is_dir())

    def test_depot_that_is_not_mounted_is_left_out(self):
        self.src.mkdir(parents=True)
        (self.src / "Dockerfile").write_text("FROM scratch\n")
        (self.t / "depo").mkdir()
        self.write()
        text = (self.d / "docker-compose.yml").read_text()
        self.assertNotIn("/app/depo", text)
        self.assertIn("/app/diskler", text)
        self.assertFalse((self.t / "depo" / "StashNode").exists())

    def test_backup_takes_source_and_skips_downloads(self):
        self.src.mkdir(parents=True)
        (self.d / "docker-compose.yml").write_text("x")
        (self.d / "data").mkdir()
        core = mock.Mock(DATA=self.t / "config")
        core.DATA.mkdir()
        (core.DATA / "apps.json").write_text(json.dumps({"stashnode": {"pubport": 1, "hostport": 2}}))
        [plan] = self.C.backup_plan(core)
        self.assertEqual(plan["extra"], [self.src])
        self.assertEqual(plan["skipped"], [str(self.t / "downloads" / "StashNode")])
        self.assertTrue(plan["stop"])
