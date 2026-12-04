"""Dosya yoneticisinin iki koku: indirilenler ve (varsa) "Depo" adiyla gorunen depo diski."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import fileroots


class FileRoots(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.main, self.depo = self.t / "downloads", self.t / "depo"
        (self.main / "a").mkdir(parents=True)
        (self.depo / "photos").mkdir(parents=True)
        self.r = fileroots.Roots(self.main, self.depo)

    def test_paths_resolve_into_the_right_root_and_back(self):
        for rel, want in (("", self.main), ("a/x.txt", self.main / "a" / "x.txt"), ("/a", self.main / "a"),
                          ("Depo", self.depo), ("Depo/photos/y.jpg", self.depo / "photos" / "y.jpg")):
            self.assertEqual(self.r.safe(rel), want, rel)
            self.assertEqual(self.r.rel(want), rel.lstrip("/"))
        self.assertEqual(self.r.base(self.depo / "photos"), self.depo)
        self.assertEqual(self.r.base(self.main / "a"), self.main)
        self.assertTrue(self.r.is_root(self.main) and self.r.is_root(self.depo))
        self.assertFalse(self.r.is_root(self.depo / "photos"))

    def test_escapes_are_refused_in_both_roots(self):
        for rel in ("..", "../x", "a/../../x", "Depo/..", "Depo/../downloads", "Depo/photos/../../x"):
            self.assertIsNone(self.r.safe(rel), rel)
        # silme/ad degistirme yolu: son parca ".." ise kok klasorun kendisi hedeflenebilirdi
        for rel in ("a/..", "Depo/photos/..", "", "Depo"):
            self.assertIsNone(self.r.safe(rel, parent_only=True), rel)

    @unittest.skipIf(os.name == "nt", "sembolik baglanti")
    def test_symlink_cannot_leave_its_root(self):
        os.symlink(self.t, self.depo / "disari")
        os.symlink(self.depo, self.main / "depoya")
        self.assertIsNone(self.r.safe("Depo/disari/x"))
        self.assertIsNone(self.r.safe("depoya/photos"))

    def test_without_a_depot_disk_the_name_is_an_ordinary_folder(self):
        for depo in (None, self.t / "yok"):
            r = fileroots.Roots(self.main, depo)
            self.assertIsNone(r.depot())
            self.assertEqual(r.safe("Depo"), self.main / "Depo")

    def test_a_real_folder_with_the_same_name_is_not_hidden(self):
        (self.main / "Depo").mkdir()
        self.assertIsNone(self.r.depot())
        self.assertEqual(self.r.safe("Depo"), self.main / "Depo")


if __name__ == "__main__":
    unittest.main()
