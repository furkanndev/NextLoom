"""Sihirbazdan gelen projelerin sunucuda yerlestirilmesi (server/incoming.py)."""
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import incoming as I  # noqa: E402


class Incoming(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.inbox, self.services, self.config = self.t / "inbox", self.t / "services", self.t / "config"
        self.inbox.mkdir()
        self.config.mkdir()

    def send(self, name, files=None, raw=None, link=None, **meta):
        up = self.inbox / ".gelen.part"
        if raw is not None:
            up.write_bytes(raw)
        else:
            with zipfile.ZipFile(up, "w") as z:
                for f, text in (files or {"proje/Dockerfile": "FROM x\nEXPOSE 80\n", "proje/app/a.txt": "yeni"}).items():
                    z.writestr(f, text)
                if link:
                    i = zipfile.ZipInfo(link)
                    i.create_system, i.external_attr = 3, 0o120777 << 16
                    z.writestr(i, "hedef")
        try:
            return I.receive(up, {"name": name, **meta}, self.inbox, self.services, self.config, {"chartfools", "stashnode", "gitea"}, {"chartfools", "stashnode"})
        finally:
            self.assertFalse(up.exists())

    def test_catalog_source_is_placed_and_the_old_one_kept(self):
        src = self.services / "sources" / "chartfools"
        src.mkdir(parents=True)
        (src / "eski.txt").write_text("e")
        self.assertEqual(self.send("ChartFools"), {"id": "chartfools", "where": "catalog"})
        self.assertEqual((src / "app" / "a.txt").read_text(), "yeni")
        self.assertFalse((src / "eski.txt").exists())
        self.assertTrue((src.with_name("chartfools.onceki") / "eski.txt").exists())
        self.assertEqual(list(self.inbox.iterdir()), [])

    def test_stashnode_gets_its_build_number(self):
        self.send("StashNode", build=321)
        self.assertEqual((self.services / "sources" / "stashnode" / "app" / "BUILD").read_text(), "321")

    def test_other_project_waits_for_the_panel(self):
        self.assertEqual(self.send("Şarkı Listem", port=8000, commit="abc1234", date="2026-12-25"), {"id": "sarki-listem", "where": "inbox"})
        [p] = I.pending(self.inbox)
        self.assertEqual((p["id"], p["name"], p["port"], p["commit"]), ("sarki-listem", "Şarkı Listem", 8000, "abc1234"))
        self.assertFalse(self.services.exists())
        I.drop(self.inbox, "../x")
        I.drop(self.inbox, "sarki-listem")
        self.assertEqual((I.pending(self.inbox), list(self.inbox.iterdir())), ([], []))

    def test_installed_app_is_not_touched(self):
        src = self.services / "sources" / "chartfools"
        src.mkdir(parents=True)
        (self.config / "apps.json").write_text(json.dumps({"chartfools": {}}))
        (self.config / "custom_apps.json").write_text(json.dumps({"listem": {}}))
        for name in ("ChartFools", "Listem"):
            with self.assertRaisesRegex(ValueError, "zaten kurulu"):
                self.send(name)
        self.assertEqual((list(src.iterdir()), I.pending(self.inbox)), ([], []))

    def test_bad_projects_are_refused(self):
        for want, args in (("Katalogda", {"name": "Gitea"}), ("Dockerfile yok", {"name": "Listem", "files": {"proje/alt/Dockerfile": "x"}}),
                           ("geçerli bir zip", {"name": "Listem", "raw": b"yarim"}), ("en az iki", {"name": "!"}),
                           ("sembolik", {"name": "ChartFools", "link": "proje/kisayol"})):
            with self.assertRaisesRegex(ValueError, want):
                self.send(**args)
        self.assertEqual((I.pending(self.inbox), self.services.exists()), ([], False))

    def test_half_written_entries_are_not_listed(self):
        (self.inbox / "a-b.zip").write_bytes(b"x")
        (self.inbox / "c-d.json").write_text('{"id": "c-d"}')
        self.assertEqual(I.pending(self.inbox), [])


if __name__ == "__main__":
    unittest.main()
