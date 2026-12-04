"""Zip ile yuklenen proje: kimlik, port, zip acma ve compose metni."""
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import projects as P


class Projects(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)

    def zip(self, files):
        z = self.t / "p.zip"
        with zipfile.ZipFile(z, "w") as f:
            for name, text in files.items():
                f.writestr(name, text)
        return z

    def test_slug_from_turkish_name(self):
        self.assertEqual(P.slug("Çiğdem'in Şarkı Listesi"), "cigdemin-sarki-listesi")
        self.assertEqual(P.slug("İzmir  IŞIK 2"), "izmir-isik-2")
        self.assertEqual(len(P.slug("a" * 80)), 24)
        for bad in ("", "!!!", "a"):
            self.assertEqual(P.slug(bad), "", bad)

    def test_port_comes_from_last_stage_expose_or_the_form(self):
        two = "FROM node AS b\nEXPOSE 9000\nFROM node\n# EXPOSE 1\nexpose 3000/tcp 3001\n"
        self.assertEqual(P.pick_port(two, None), 3000)
        self.assertEqual(P.pick_port(two, "8080"), 8080)
        self.assertEqual(P.pick_port("FROM x\nEXPOSE 80", ""), 80)
        for text, given in (("FROM x", None), ("FROM x\nEXPOSE $PORT", None), ("FROM x\nEXPOSE 80", "0"), ("FROM x", "abc"), ("FROM x", "70000")):
            with self.assertRaises(ValueError):
                P.pick_port(text, given)

    def test_unpack_strips_the_single_top_folder_and_junk(self):
        z = self.zip({"Proje/Dockerfile": "FROM x", "Proje/app/main.py": "1", "Proje/node_modules/a.js": "", "Proje/.git/HEAD": "",
                      "Proje/app/__pycache__/m.pyc": "", "__MACOSX/Proje/._x": ""})
        P.unpack(z, self.t / "out")
        self.assertEqual(sorted(p.relative_to(self.t / "out").as_posix() for p in (self.t / "out").rglob("*") if p.is_file()), ["Dockerfile", "app/main.py"])

    def test_unpack_refuses_bad_archives(self):
        for files, why in (({"a/readme.txt": ""}, "Dockerfile"), ({"../x": "", "Dockerfile": ""}, "")):
            with self.assertRaisesRegex(ValueError, why):
                P.unpack(self.zip(files), self.t / "out")
            self.assertFalse((self.t / "out").exists())
        (self.t / "p.zip").write_bytes(b"zip degil")
        with self.assertRaisesRegex(ValueError, "zip"):
            P.unpack(self.t / "p.zip", self.t / "out")

    def test_compose_builds_from_source_and_keeps_data(self):
        text = P.compose("custom-liste", Path("/s/custom-liste"), 28400, 3000)
        for part in ("container_name: hlapp-custom-liste\n", "context: /s/custom-liste\n", "image: nextloom-custom-liste:latest",
                     '"127.0.0.1:28400:3000"', "./data:/data", "env_file: .env", "restart: unless-stopped"):
            self.assertIn(part, text)


if __name__ == "__main__":
    unittest.main()
