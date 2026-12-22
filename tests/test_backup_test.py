"""Yedek denemesi: arsiv gercekten acilir ve denetlenir. Linux + aiohttp ister."""
import asyncio
import io
import json
import os
import shutil
import sqlite3
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer

    import backup_test as B
except ImportError:
    aiohttp = B = None

DAY = 86400


def sqlite_bytes(broken=False) -> bytes:
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "x.db"
        c = sqlite3.connect(p)
        c.execute("create table a(b text)")
        c.executemany("insert into a values(?)", [("x" * 500,)] * 200)
        c.commit()
        c.close()
        d = bytearray(p.read_bytes())
    if broken:
        d[8192:16384] = b"\xff" * 8192
    return bytes(d)


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class Base(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.bk = self.t / "backups"
        self.bk.mkdir()
        self.panel = "home/u/nextloom/config"

    def make(self, files, name="nextloom-20261222-040000.tar.gz", links=()):
        p = self.bk / name
        with tarfile.open(p, "w:gz") as tf:
            for n, data in files.items():
                i = tarfile.TarInfo(n)
                i.size, i.mode = len(data), 0o000   # yedekteki izinler acmayi engellememeli
                tf.addfile(i, io.BytesIO(data))
            for n, target in links:
                i = tarfile.TarInfo(n)
                i.type, i.linkname = tarfile.SYMTYPE, target
                tf.addfile(i)
        return p

    def check(self, p):
        dest = self.t / "dest"
        dest.mkdir(exist_ok=True)
        return B.check_archive(p, dest, self.panel, ("settings.json",))


class Archive(Base):
    def test_good_archive(self):
        r = self.check(self.make({"srv/app/data.db": sqlite_bytes(), f"{self.panel}/settings.json": b"{}", "srv/not.txt": b"a"}))
        self.assertEqual((r["files"], r["dbs"], r["problems"]), (3, 1, []))

    def test_broken_database_and_panel_file_are_found(self):
        r = self.check(self.make({"srv/data.db": sqlite_bytes(broken=True), f"{self.panel}/settings.json": b"{yarim"}))
        self.assertEqual({(p["kind"], p["path"]) for p in r["problems"]}, {("db", "srv/data.db"), ("json", f"{self.panel}/settings.json")})

    def test_other_formats_are_not_reported(self):
        r = self.check(self.make({"srv/portainer.db": b"\xed\xda\x0c\xed" + b"\0" * 9000, "srv/app/settings.json": b"// yorum"}))
        self.assertEqual((r["dbs"], r["problems"]), (0, []))

    def test_wal_beside_database_is_used(self):
        src = self.t / "w.db"
        c = sqlite3.connect(src)
        c.execute("pragma journal_mode=wal")
        c.execute("create table a(b)")
        c.commit()
        files = {f"srv/w.db{s}": Path(f"{src}{s}").read_bytes() for s in ("", "-wal")}
        c.close()
        self.assertEqual(self.check(self.make(files))["problems"], [])

    def test_nothing_is_written_outside(self):
        r = self.check(self.make({"../kacak.txt": b"x", "/etc/mutlak.txt": b"y"}, links=[("srv/bag", "/etc")]))
        self.assertFalse((self.t / "kacak.txt").exists())
        self.assertFalse(Path("/etc/mutlak.txt").exists())
        self.assertFalse((self.t / "dest" / "srv" / "bag").is_symlink())
        self.assertEqual([p["kind"] for p in r["problems"]], ["path"])

    def test_truncated_archive_raises(self):
        p = self.make({"a.bin": os.urandom(400_000)})
        p.write_bytes(p.read_bytes()[:200_000])
        with self.assertRaises(Exception):
            self.check(p)

    def test_due(self):
        now = 100 * DAY
        due = lambda at, ok=True, bk=now - 600: B.due(now, {"at": at, "ok": ok} if at else {}, bk)  # noqa: E731
        self.assertTrue(due(None))
        self.assertFalse(due(now - 29 * DAY))
        self.assertTrue(due(now - 30 * DAY))
        self.assertFalse(due(now - 6 * DAY, ok=False))
        self.assertTrue(due(now - 7 * DAY, ok=False))
        self.assertFalse(due(None, bk=now - 4 * 3600))   # gunduz degil, yedekten hemen sonra
        self.assertFalse(due(None, bk=None))


class Api(Base):
    def setUp(self):
        super().setUp()
        import app
        import features
        self.app, self.F, self.sent = app, features, []
        for p in (mock.patch.object(features, "BACKUP_DIR", self.bk), mock.patch.object(features, "DRYRUN", True), mock.patch.object(app, "DATA", self.t / "data")):
            p.start()
            self.addCleanup(p.stop)

    def call(self, fn):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                c.session.headers.update({"Origin": f"http://{c.host}:{c.port}"})

                async def sent(title, text, urgent=False):
                    self.sent.append((title, text, urgent))
                    return True
                self.app.notify_send = sent
                return await fn(c)
        return asyncio.run(go())

    async def run_and_wait(self, c):
        r = await c.post("/api/backups/test/run", json={})
        if r.status != 200:
            return r.status, await r.json()
        for _ in range(100):
            await asyncio.sleep(0.05)
            d = await (await c.get("/api/backups/test")).json()
            if not d["running"]:
                return 200, d
        self.fail("deneme bitmedi")

    def leftovers(self):
        return [p.name for p in self.bk.iterdir() if p.is_dir()]

    def test_run_reports_success_and_cleans_up(self):
        self.make({"srv/data.db": sqlite_bytes()})
        _, d = self.call(self.run_and_wait)
        self.assertEqual((d["last"]["ok"], d["last"]["dbs"], d["enabled"]), (True, 1, True))
        self.assertEqual((self.leftovers(), self.sent), ([], []))
        self.assertTrue(json.loads((self.t / "data" / "backup-test.json").read_text())["ok"])

    def test_broken_backup_notifies(self):
        p = self.make({"a.bin": os.urandom(400_000)})
        p.write_bytes(p.read_bytes()[:200_000])
        _, d = self.call(self.run_and_wait)
        self.assertEqual((d["last"]["ok"], d["last"]["reason"]), (False, "archive"))
        self.assertEqual((self.leftovers(), len(self.sent), self.sent[0][2]), ([], 1, True))

    def test_no_space_is_not_a_broken_backup(self):
        self.make({"a.bin": b"x" * 1000})
        with mock.patch.object(B, "free_bytes", lambda p: 10):
            _, d = self.call(self.run_and_wait)
        self.assertEqual((d["last"]["ok"], d["last"]["reason"]), (False, "space"))
        self.assertIn("yer", self.sent[0][1])

    def test_no_backup_or_busy_is_refused(self):
        self.assertEqual(self.call(self.run_and_wait)[0], 404)
        self.make({"a": b"x"})

        async def go(c):
            with mock.patch.object(self.app, "backup_running", lambda: True):
                return (await c.post("/api/backups/test/run", json={})).status
        self.assertEqual(self.call(go), 409)

    @unittest.skipUnless(shutil.which("openssl"), "openssl")
    def test_encrypted_backup(self):
        import subprocess
        p = self.make({"srv/data.db": sqlite_bytes()})
        (self.t / "data").mkdir()
        key = self.t / "data" / "backup.key"
        key.write_text("anahtar")
        subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "100000", "-salt", "-in", str(p), "-out", f"{p}.enc", "-pass", f"file:{key}"], check=True)
        p.unlink()
        self.assertTrue(self.call(self.run_and_wait)[1]["last"]["ok"])
        key.unlink()
        self.assertEqual(self.call(self.run_and_wait)[1]["last"]["reason"], "key")

    def test_monthly_test_can_be_switched_off(self):
        async def go(c):
            await c.post("/api/backups/test/settings", json={"enabled": False})
            return (await (await c.get("/api/backups/test")).json())["enabled"], (await c.post("/api/backups/test/settings", json={"enabled": "x"})).status
        self.assertEqual(self.call(go), (False, 400))
