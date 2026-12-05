"""Gelismis dosya yoneticisi: saf yardimcilar (Windows'ta da calisir) ve /api/files/upload + batch uclari (Linux + aiohttp)."""
import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

try:
    from aiohttp import FormData
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    web = None

import files_ext


class CleanRelpath(unittest.TestCase):
    def test_valid(self):
        for src, want in (("", ""), (None, ""), ("a", "a"), ("a/b", "a/b"), ("a/b/", "a/b"), ("Fotolar/2024", "Fotolar/2024"), ("a b/ç", "a b/ç")):
            self.assertEqual(files_ext.clean_relpath(src), want, src)

    def test_invalid(self):
        for bad in ("..", ".", "../x", "a/../b", "/etc", "a//b", "a\\..\\b", "a\\b", "a\x00b", "x" * 256, "/".join(["d"] * 33), "./a", 5):
            self.assertIsNone(files_ext.clean_relpath(bad), repr(bad))
        self.assertEqual(files_ext.clean_relpath("/".join(["d"] * 32)), "/".join(["d"] * 32))


class UniqueName(unittest.TestCase):
    def test_names(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        self.assertEqual(files_ext.unique_name(d, "a.txt"), "a.txt")
        (d / "a.txt").write_text("1")
        self.assertEqual(files_ext.unique_name(d, "a.txt"), "a (1).txt")
        (d / "a (1).txt").write_text("1")
        self.assertEqual(files_ext.unique_name(d, "a.txt"), "a (2).txt")
        (d / "x.tar.gz").write_text("1")
        self.assertEqual(files_ext.unique_name(d, "x.tar.gz"), "x (1).tar.gz")
        (d / ".env").write_text("1")
        self.assertEqual(files_ext.unique_name(d, ".env"), ".env (1)")
        (d / "klasor").mkdir()
        self.assertEqual(files_ext.unique_name(d, "klasor"), "klasor (1)")


def _en_keys() -> set[str]:
    keys: set[str] = set()
    for f in (ROOT / "web").glob("i18n*.js"):
        for m in re.finditer(r'"((?:[^"\\n]|\.)*)"\s*:', f.read_text(encoding="utf-8")):
            try:
                keys.add(json.loads('"' + m.group(1) + '"'))
            except ValueError:
                pass
    return keys


class FilesUiStrings(unittest.TestCase):
    def test_ui_strings_have_english(self):
        """files_ui.js'teki Turkce arayuz metinleri (buyuk harfle baslayan duz yazilar) EN sozlukte olmali."""
        src = (ROOT / "web" / "files_ui.js").read_text(encoding="utf-8")
        src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
        src = re.sub(r"(?m)^\s*//.*$", "", src)
        keys = _en_keys()
        missing = set()
        for m in re.finditer(r'"((?:[^"\\n]|\.)*)"', src):
            lit = m.group(1)
            if "${" in lit or not re.match(r"^[A-ZÇĞİÖŞÜ]", lit) or lit.startswith("/api"):
                continue
            if lit in {"ArrowUp", "Backspace", "Delete", "Escape", "F2", "Files", "Home", "Tab", "POST"} or re.match(r"^M[\d. hvzHVZM-]+$", lit):
                continue   # klavye tusu adlari, dataTransfer turu, svg yollari
            if lit not in keys:
                missing.add(lit)
        self.assertEqual(sorted(missing), [])


@unittest.skipIf(os.name == "nt" or web is None, "Linux + aiohttp")
class DndApi(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, t, True)
        self.main = t / "downloads"
        self.main.mkdir()
        with mock.patch.dict(os.environ, {"HLP_FILES": str(self.main), "HOME": str(t)}):
            import app as core
        import fileroots
        self.core = core
        for p in (mock.patch.object(core, "FILES_ROOT", self.main),
                  mock.patch.object(core, "ROOTS", fileroots.Roots(self.main, None, core._mounted_folders)),
                  mock.patch.object(core, "DATA", t / "config"),
                  mock.patch.object(core, "audit", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)

    def _run(self, fn):
        async def run():
            application = web.Application()
            r = application.router
            r.add_get("/api/files", self.core.api_files)
            r.add_post("/api/files/upload", self.core.api_upload)
            files_ext.register(application, self.core)
            async with TestClient(TestServer(application)) as c:
                await fn(c)
        asyncio.run(run())

    @staticmethod
    def _form(name, data=b"x"):
        fd = FormData()
        fd.add_field("file", data, filename=name, content_type="application/octet-stream")
        return fd

    def test_upload_rel_and_conflicts(self):
        async def go(c):
            r = await c.post("/api/files/upload", params={"path": "", "rel": "Fotolar/2024"}, data=self._form("a.txt", b"1"))
            self.assertEqual((r.status, (await r.json())["saved"]), (200, ["a.txt"]))
            self.assertEqual((self.main / "Fotolar" / "2024" / "a.txt").read_bytes(), b"1")
            for bad in ("../x", "/etc", "a//b", "a\\b"):
                r = await c.post("/api/files/upload", params={"path": "", "rel": bad}, data=self._form("b.txt"))
                self.assertEqual(r.status, 400, bad)
            self.assertFalse((self.main.parent / "x").exists())
            # varsayilan: uzerine yaz
            await c.post("/api/files/upload", params={"path": "Fotolar/2024"}, data=self._form("a.txt", b"2"))
            self.assertEqual((self.main / "Fotolar" / "2024" / "a.txt").read_bytes(), b"2")
            r = await c.post("/api/files/upload", params={"path": "Fotolar/2024", "on_conflict": "skip"}, data=self._form("a.txt", b"3"))
            j = await r.json()
            self.assertEqual((j["saved"], j["skipped"]), ([], ["a.txt"]))
            self.assertEqual((self.main / "Fotolar" / "2024" / "a.txt").read_bytes(), b"2")
            r = await c.post("/api/files/upload", params={"path": "Fotolar/2024", "on_conflict": "rename"}, data=self._form("a.txt", b"4"))
            self.assertEqual((await r.json())["saved"], ["a (1).txt"])
            self.assertEqual((self.main / "Fotolar" / "2024" / "a (1).txt").read_bytes(), b"4")
            # klasorun uzerine yazilmaz
            (self.main / "klasor").mkdir()
            r = await c.post("/api/files/upload", params={"path": "", "on_conflict": "overwrite"}, data=self._form("klasor", b"5"))
            j = await r.json()
            self.assertEqual((j["saved"], j["skipped"]), ([], ["klasor"]))
            self.assertTrue((self.main / "klasor").is_dir())
            # yol uzerinde ayni adli dosya
            (self.main / "dosya").write_text("d")
            r = await c.post("/api/files/upload", params={"path": "", "rel": "dosya/alt"}, data=self._form("z.txt"))
            self.assertEqual(r.status, 409)
        self._run(go)

    def test_batch_preflight(self):
        async def go(c):
            (self.main / "src").mkdir()
            (self.main / "dst").mkdir()
            (self.main / "src" / "a.txt").write_text("A")
            (self.main / "src" / "b.txt").write_text("B")
            (self.main / "dst" / "b.txt").write_text("OLD")

            async def batch(**body):
                r = await c.post("/api/files/batch", json=body)
                return r.status, await r.json()

            paths = ["src/a.txt", "src/b.txt"]
            st, j = await batch(op="move", paths=paths, dest_dir="dst")
            self.assertEqual((st, j["conflicts"]), (409, ["b.txt"]))
            self.assertTrue((self.main / "src" / "a.txt").exists())
            self.assertFalse((self.main / "dst" / "a.txt").exists())
            self.assertEqual((self.main / "dst" / "b.txt").read_text(), "OLD")
            st, j = await batch(op="copy", paths=paths, dest_dir="dst", on_conflict="rename")
            self.assertEqual((st, j["count"]), (200, 2))
            self.assertEqual((self.main / "dst" / "b (1).txt").read_text(), "B")
            self.assertTrue((self.main / "src" / "b.txt").exists())
            (self.main / "src" / "c.txt").write_text("C")
            st, j = await batch(op="move", paths=["src/c.txt", "src/b.txt"], dest_dir="dst", on_conflict="skip")
            self.assertEqual((st, j["count"], j["skipped"]), (200, 1, ["b.txt"]))
            self.assertEqual((self.main / "dst" / "c.txt").read_text(), "C")
            self.assertFalse((self.main / "src" / "c.txt").exists())
            self.assertTrue((self.main / "src" / "b.txt").exists())
            st, j = await batch(op="move", paths=["src/b.txt"], dest_dir="dst", on_conflict="overwrite")
            self.assertEqual((st, j["count"]), (200, 1))
            self.assertEqual((self.main / "dst" / "b.txt").read_text(), "B")
            # klasorun uzerine yazilmaz
            (self.main / "src" / "dst").mkdir()
            (self.main / "src" / "dst" / "i.txt").write_text("i")
            st, j = await batch(op="move", paths=["src/dst"], dest_dir="", on_conflict="overwrite")
            self.assertEqual((st, j["count"], j["skipped"]), (200, 0, ["dst"]))
            self.assertTrue((self.main / "src" / "dst" / "i.txt").exists())
            self.assertTrue((self.main / "dst" / "a.txt").exists())
            # 200'den fazla ve kendi icine
            st, _ = await batch(op="move", paths=[f"n{i}" for i in range(201)], dest_dir="")
            self.assertEqual(st, 400)
            (self.main / "t1").mkdir()
            (self.main / "t1" / "t2").mkdir()
            (self.main / "ok.txt").write_text("o")
            st, _ = await batch(op="move", paths=["ok.txt", "t1"], dest_dir="t1/t2")
            self.assertEqual(st, 400)
            self.assertTrue((self.main / "ok.txt").exists())
            self.assertFalse((self.main / "t1" / "t2" / "ok.txt").exists())
        self._run(go)


class BatchLogic(unittest.TestCase):
    """Toplu tasima/kopyalama mantigi, sahte istek nesneleriyle: aiohttp olmadan Windows'ta da calisir."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.dir, True)
        for rel, text in (("a/n.txt", "A"), ("b/n.txt", "B")):
            (self.dir / rel).parent.mkdir(exist_ok=True)
            (self.dir / rel).write_text(text)
        (self.dir / "t").mkdir()
        reply = lambda data, status=200: (status, data)
        web_p = mock.patch.object(files_ext, "web", mock.Mock(json_response=reply))
        feat_p = mock.patch.dict(sys.modules, features=mock.Mock(bad=lambda msg, status=400: (status, {"error": msg})))
        web_p.start()
        feat_p.start()
        self.addCleanup(web_p.stop)
        self.addCleanup(feat_p.stop)
        posts = {}
        app = mock.Mock()
        app.router.add_post = lambda path, fn: posts.__setitem__(path, fn)
        core = mock.Mock(DATA=self.dir / "data", safe=lambda rel, **kw: self.dir / rel)
        core.ROOTS.is_root = lambda p: p == self.dir
        files_ext.register(app, core)
        self.batch = posts["/api/files/batch"]

    def call(self, **body):
        return asyncio.run(self.batch(mock.Mock(json=mock.AsyncMock(return_value=body))))

    def test_same_name_sources(self):
        both = {"paths": ["a/n.txt", "b/n.txt"], "dest_dir": "t"}
        st, j = self.call(op="move", on_conflict="fail", **both)
        self.assertEqual((st, j["conflicts"]), (409, ["n.txt"]))
        self.assertTrue((self.dir / "a/n.txt").exists())
        st, j = self.call(op="move", on_conflict="overwrite", **both)
        self.assertEqual((j["count"], j["skipped"]), (1, ["n.txt"]))
        self.assertEqual((self.dir / "b/n.txt").read_text(), "B")   # ikinci kaynak yerinde kalir
        self.assertEqual((self.dir / "t/n.txt").read_text(), "A")

    def test_same_name_rename_keeps_both(self):
        st, j = self.call(op="copy", on_conflict="rename", paths=["a/n.txt", "b/n.txt"], dest_dir="t")
        self.assertEqual(j["count"], 2)
        self.assertEqual((self.dir / "t/n (1).txt").read_text(), "B")

    def test_failed_overwrite_keeps_target(self):
        (self.dir / "t/n.txt").write_text("eski")
        for op, fn in (("copy", "copy2"), ("move", "move")):
            with mock.patch.object(files_ext.shutil, fn, side_effect=OSError("disk dolu")):
                with self.assertRaises(OSError):
                    self.call(op=op, on_conflict="overwrite", paths=["a/n.txt"], dest_dir="t")
            self.assertEqual((self.dir / "t/n.txt").read_text(), "eski", op)
        st, j = self.call(op="move", on_conflict="overwrite", paths=["a/n.txt"], dest_dir="t")
        self.assertEqual((j["count"], (self.dir / "t/n.txt").read_text()), (1, "A"))
        self.assertEqual(sorted(p.name for p in (self.dir / "t").iterdir()), ["n.txt"])


if __name__ == "__main__":
    unittest.main()
