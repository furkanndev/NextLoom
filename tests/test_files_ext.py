import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import files_ext


class TestFilesExt(unittest.TestCase):
    def test_validate_zip_members_and_extract_safety(self):
        ok, errs = files_ext.validate_zip_members(["docs/readme.txt", "a/b.png"])
        self.assertEqual(len(ok), 2)
        self.assertEqual(errs, [])

        ok2, errs2 = files_ext.validate_zip_members(["../evil.txt", "/etc/passwd", "ok.txt"])
        self.assertEqual(ok2, ["ok.txt"])
        self.assertEqual(len(errs2), 2)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            good_zip = root / "good.zip"
            with zipfile.ZipFile(good_zip, "w") as zf:
                zf.writestr("hello/world.txt", b"hi there")
            cnt = files_ext._extract_archive_sync(good_zip, root / "out")
            self.assertEqual(cnt, 1)
            self.assertEqual((root / "out" / "hello" / "world.txt").read_bytes(), b"hi there")

            bad_zip = root / "bad.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("../../escape.txt", b"nope")
            with self.assertRaises(ValueError):
                files_ext._extract_archive_sync(bad_zip, root / "out2")

            bad_tar = root / "bad.tar.gz"
            with tarfile.open(bad_tar, "w:gz") as tf:
                ti = tarfile.TarInfo("sym")
                ti.type = tarfile.SYMTYPE
                ti.linkname = "/etc/passwd"
                tf.addfile(ti)
            with self.assertRaises(ValueError):
                files_ext._extract_archive_sync(bad_tar, root / "out3")

    def test_zip_paths_and_text_candidate(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "folder"
            src.mkdir()
            (src / "a.txt").write_text("hello", encoding="utf-8")
            (src / "b.bin").write_bytes(b"\x00\x01\x02\x03")
            out_zip = root / "bundle.zip"
            written = files_ext._zip_paths_sync([(src, "folder")], out_zip)
            self.assertGreater(written, 0)
            with zipfile.ZipFile(out_zip, "r") as zf:
                self.assertEqual(sorted(zf.namelist()), ["folder/a.txt", "folder/b.bin"])

            self.assertTrue(files_ext.is_text_candidate(src / "a.txt", b"hello"))
            self.assertFalse(files_ext.is_text_candidate(src / "b.bin", b"\x00\x01\x02"))


if __name__ == "__main__":
    unittest.main()
