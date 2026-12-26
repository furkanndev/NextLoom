"""Pencere basligi ve sistem tepsisi: surum + build numarasi (desktop/appver.py)."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))

import appver  # noqa: E402


class AppVersion(unittest.TestCase):
    def label(self, **files):
        d = Path(tempfile.mkdtemp())
        for name, text in files.items():
            (d / name).write_text(text, encoding="utf-8")
        return appver.label(d)

    def test_label(self):
        self.assertEqual(self.label(VERSION="1.7.2\n", BUILD="61\n"), "NextLoom v1.7.2 build 61")
        self.assertEqual(self.label(VERSION="1.7.2"), "NextLoom v1.7.2")   # exe olmadan calistirma
        self.assertEqual(self.label(), "NextLoom v?")

    def test_window_and_tray_use_it_and_the_build_ships_it(self):
        shell = (ROOT / "desktop/shell.py").read_text(encoding="utf-8")
        self.assertIn("create_window(LABEL,", shell)
        self.assertIn("WinTray(ico, LABEL,", shell)
        self.assertIn("BUILD;.", (ROOT / "desktop/build.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
