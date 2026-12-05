"""Stremio'nun sertifikali adi yardim sayfasinda ve "Ac" dugmesinde kullanilir; dosyadan yalnizca gecerli ad okunur."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import layout


class StremioDomain(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        (self.t / "stremio-cache").mkdir()

    def domain(self, text):
        (self.t / "stremio-cache" / "httpsCert.json").write_text(text)
        return layout.stremio_domain(self.t)

    def test_reads_only_a_real_stremio_name(self):
        name = "192-168-1-150.0a1b2c3d4e5f.stremio.rocks"
        self.assertEqual(self.domain(json.dumps({"domain": name, "key": "gizli"})), name)
        for bad in ('{"domain": "evil.example.com"}', '{"domain": "a.b.stremio.rocks/x"}', '{"domain": 5}', "[]", "bozuk"):
            self.assertEqual(self.domain(bad), "", bad)

    def test_missing_file(self):
        self.assertEqual(layout.stremio_domain(self.t / "yok"), "")


if __name__ == "__main__":
    unittest.main()
