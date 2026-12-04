import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import layout  # noqa: E402


class TestLayout(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.depo = self.home / "depo-yok"

    def test_fresh_server_uses_new_layout(self):
        p = layout.paths(self.home, depo=self.depo, env={})
        self.assertFalse(p.legacy)
        self.assertEqual(p.services, self.home / "nextloom" / "services")
        self.assertEqual(p.config, self.home / "nextloom" / "config")
        self.assertEqual(p.backups, self.home / "nextloom" / "backups")
        self.assertEqual(p.downloads, self.home / "nextloom" / "files" / "downloads")
        self.assertEqual(p.photos, self.home / "nextloom" / "files" / "photos")

    def test_photos_go_to_depo_when_it_exists(self):
        self.depo.mkdir()
        self.assertEqual(layout.paths(self.home, depo=self.depo, env={}).photos, self.depo / "photos")

    def test_old_server_keeps_old_folders_until_migrated(self):
        (self.home / "ev-sunucusu").mkdir()
        p = layout.paths(self.home, depo=self.depo, env={})
        self.assertTrue(p.legacy)
        self.assertEqual((p.services, p.config, p.backups, p.downloads),
                         (self.home / "ev-sunucusu", self.home / ".nextloom", self.home / "backups", self.home / "ev-sunucusu" / "downloads"))
        (self.home / "nextloom" / "services").mkdir(parents=True)
        self.assertFalse(layout.paths(self.home, depo=self.depo, env={}).legacy)

    def test_panel_without_stack_is_still_old_until_migrated(self):
        (self.home / ".nextloom").mkdir()
        (self.home / "nextloom-files").mkdir()
        p = layout.paths(self.home, depo=self.depo, env={})
        self.assertEqual((p.legacy, p.config, p.downloads), (True, self.home / ".nextloom", self.home / "nextloom-files"))

    def test_new_server_with_stray_old_folder_stays_new(self):
        (self.home / "nextloom" / "config").mkdir(parents=True)
        (self.home / "nextloom" / "config" / "auth.json").write_text("{}")
        (self.home / "ev-sunucusu").mkdir()
        self.assertFalse(layout.paths(self.home, depo=self.depo, env={}).legacy)

    def test_rules_map_old_archive_paths_to_new_places(self):
        rules = layout.archive_rules("eski", "/home/yeni", "/depo/photos")
        for src, want in (
            ("home/eski/ev-sunucusu/.env", "home/yeni/nextloom/services/.env"),
            ("home/eski/.nextloom/auth.json", "home/yeni/nextloom/config/auth.json"),
            ("home/eski/nextloom/services/caddy/x", "home/yeni/nextloom/services/caddy/x"),
            ("etc/ufw/user.rules", "etc/ufw/user.rules"),
        ):
            self.assertEqual(layout.apply_rules(src, rules), want)

    def test_text_rewrite_covers_media_and_is_repeatable(self):
        text = ('"/home/homeuser/ev-sunucusu/apps/gitea/data:/data"\n"/home/homeuser/ev-sunucusu/downloads:/m"\n'
                "UPLOAD_LOCATION=/home/homeuser/ev-sunucusu/photos\n      - ./downloads:/storage\n      - ./samba/smb.conf:/x\n")
        once = layout.rewrite_text(text, "homeuser", "/home/homeuser-server", "/depo/photos", main=True)
        app = layout.rewrite_text("      - ./downloads:/dl\n", "homeuser", "/home/homeuser-server", "/depo/photos")
        self.assertEqual(app, "      - ./downloads:/dl\n")
        self.assertIn('"/home/homeuser-server/nextloom/services/apps/gitea/data:/data"', once)
        self.assertIn('"/home/homeuser-server/nextloom/files/downloads:/m"', once)
        self.assertIn("UPLOAD_LOCATION=/depo/photos\n", once)
        self.assertIn("- ../files/downloads:/storage", once)
        self.assertIn("- ./samba/smb.conf:/x", once)
        self.assertEqual(layout.rewrite_text(once, "homeuser", "/home/homeuser-server", "/depo/photos", main=True), once)


if __name__ == "__main__":
    unittest.main()
