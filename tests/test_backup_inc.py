"""Artimli yedek: gercek restic ile gecici klasorde (Linux + aiohttp; restic yoksa yalnizca saf yardimcilar)."""
import asyncio
import io
import os
import shutil
import subprocess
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

    import backup_inc as I
except ImportError:
    aiohttp = I = None

RESTIC = os.environ.get("HLP_TEST_RESTIC") or shutil.which("restic")
NAME = "nextloom-20261222-040000.tar.gz"
DAY = 86400


@unittest.skipIf(I is None, "aiohttp")
class Pure(unittest.TestCase):
    def test_archive_time(self):
        self.assertEqual(I.archive_time(NAME), "2026-12-22 04:00:00")
        self.assertEqual(I.archive_time(NAME + ".enc"), "2026-12-22 04:00:00")
        self.assertIsNone(I.archive_time("baska.tar.gz"))

    def test_summary_ignores_noise(self):
        self.assertEqual(I.summary('uyari\n{"message_type":"summary","snapshot_id":"a"}\n{bozuk\nson'), {"message_type": "summary", "snapshot_id": "a"})
        self.assertEqual(I.summary("Fatal: x"), {})

    def test_snapshots(self):
        row = lambda i, t, tags, path: {"id": i * 64, "time": t + "T04:00:00.123+03:00", "tags": tags, "paths": [path]}  # noqa: E731
        got = I.parse_snapshots([row("a", "2026-12-20", ["yedek", NAME], "/nextloom.tar"), row("b", "2026-12-21", ["photos"], "/eski/yol"),
                                 row("c", "2026-12-22", None, "/baska")], {"/depo/photos": "photos"})
        self.assertEqual([(s["kind"], s["time"]) for s in got], [("photos", "2026-12-21T04:00:00"), ("backup", "2026-12-20T04:00:00")])

    def test_check_and_notify_intervals(self):
        now = 100 * DAY
        self.assertTrue(I.check_due(now, {}))
        self.assertFalse(I.check_due(now, {"at": now - 29 * DAY}))
        self.assertTrue(I.check_due(now, {"at": now - 30 * DAY}))
        self.assertTrue(I.should_notify(now, "x", {}))
        self.assertFalse(I.should_notify(now, "x", {"error": "x", "notified": now - DAY}))
        self.assertTrue(I.should_notify(now, "x", {"error": "x", "notified": now - 7 * DAY}))
        self.assertTrue(I.should_notify(now, "y", {"error": "x", "notified": now - DAY}))


@unittest.skipIf(os.name == "nt" or aiohttp is None or not RESTIC, "Linux + aiohttp + restic (HLP_TEST_RESTIC)")
class Real(unittest.TestCase):
    def setUp(self):
        import app
        import features
        self.app, self.F, self.sent = app, features, []
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.bk, self.usb, self.photos, self.data = self.t / "backups", self.t / "usb", self.t / "photos", self.t / "data"
        for d in (self.bk, self.usb, self.photos, self.data):
            d.mkdir()
        self.drives = [{"uuid": "ABCD-1234", "target": str(self.usb)}]
        self.payload = os.urandom(3_000_000)
        for p in (mock.patch.object(features, "BACKUP_DIR", self.bk), mock.patch.object(features, "PHOTOS", self.photos),
                  mock.patch.object(features, "DOWNLOADS", self.t / "downloads"), mock.patch.object(features, "DRYRUN", True),
                  mock.patch.object(features, "BK_SUDO", []), mock.patch.object(app, "DATA", self.data), mock.patch.object(I, "RESTIC", RESTIC),
                  mock.patch.object(I, "RESERVE", 0), mock.patch.object(app, "check_password", lambda pw: pw == "dogru")):
            p.start()
            self.addCleanup(p.stop)

    def make(self, name=NAME, extra=b"", age=0):
        p = self.bk / name
        with tarfile.open(p, "w:gz") as tf:
            for n, d in (("srv/buyuk.bin", self.payload), ("srv/not.txt", b"merhaba" + extra)):
                i = tarfile.TarInfo(n)
                i.size = len(d)
                tf.addfile(i, io.BytesIO(d))
        os.utime(p, (time.time() - age,) * 2)
        return p

    def call(self, fn):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            self.app.FAILS.clear()
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                c.session.headers.update({"Origin": f"http://{c.host}:{c.port}"})

                async def sent(title, text, urgent=False):
                    self.sent.append(text)
                    return True

                async def drives():
                    return self.drives
                self.app.notify_send, self.app.backup_drives = sent, drives
                return await fn(c)
        return asyncio.run(go())

    async def post(self, c, path, **json):
        r = await c.post("/api/backups/inc/" + path, json={"password": "dogru", **json})
        if r.status != 200:
            return r.status
        for _ in range(600):
            d = await (await c.get("/api/backups/inc")).json()
            if d["job"]["state"] != "running":
                return d
            await asyncio.sleep(0.05)
        self.fail("is bitmedi")

    async def setup_all(self, c, **kw):
        d = await self.post(c, "setup", uuid="ABCD-1234", **kw)
        self.assertEqual(d["job"]["error"], None)
        self.assertEqual(await self.post(c, "run"), 400)   # anahtar indirilmeden kopya alinmaz
        await self.save_key(c)
        return d

    async def save_key(self, c):
        tok = (await (await c.post("/api/backups/inc/key-token", json={"password": "dogru"})).json())["token"]
        r = await c.get("/api/backups/inc/key", params={"token": tok})
        self.assertEqual((await c.get("/api/backups/inc/key", params={"token": tok})).status, 403)
        return await r.text()

    def test_backup_dedup_and_restore(self):
        src = self.make()
        original = tarfile.open(src).extractfile("srv/buyuk.bin").read()

        async def go(c):
            await self.setup_all(c)
            one = await self.post(c, "run")
            self.assertTrue(one["last"]["ok"], one["last"])
            self.assertTrue(one["last"]["check"]["ok"])
            again = await self.post(c, "run")
            self.assertEqual(len(again["last"]["snapshots"]), 1)   # ayni yedek ikinci kez yazilmaz
            self.make("nextloom-20261223-040000.tar.gz", b"!")
            os.utime(src, (time.time() - DAY,) * 2)
            two = await self.post(c, "run")
            self.assertEqual([s["name"][9:17] for s in two["last"]["snapshots"]], ["20261223", "20261222"])
            self.assertLess(two["last"]["size"], 1.8 * len(self.payload))   # degismeyen parcalar yeniden yazilmadi
            old = two["last"]["snapshots"][1]
            self.assertIn("zaten", (await self.post(c, "recover", id=old["id"]))["job"]["error"])
            src.unlink()
            d = await self.post(c, "recover", id=old["id"])
            self.assertEqual((d["job"]["state"], d["job"]["result"]), ("done", NAME))
        self.call(go)
        with tarfile.open(src) as tf:
            self.assertEqual(tf.extractfile("srv/buyuk.bin").read(), original)
        self.assertEqual(time.strftime("%Y%m%d-%H%M%S", time.localtime(src.stat().st_mtime)), "20261222-040000")
        self.assertEqual(src.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.data / "restic.key").stat().st_mode & 0o777, 0o600)

    def test_hook_runs_after_nightly_backup(self):
        self.make()

        async def go(c):
            await self.app.backup_post_hook()   # ayarli degilken dokunmaz
            self.assertFalse((self.data / "backup-inc.json").exists())
            await self.setup_all(c)
            await self.app.backup_post_hook()
            return await (await c.get("/api/backups/inc")).json()
        self.assertEqual(len(self.call(go)["last"]["snapshots"]), 1)

    def test_unplugged_disk_writes_nothing_and_notifies_once(self):
        self.make()

        async def go(c):
            await self.setup_all(c)
            shutil.rmtree(self.usb)
            self.usb.mkdir()
            self.drives = []
            for _ in range(2):
                d = await self.post(c, "run")
                self.assertIn("bağlı değil", d["last"]["error"])
            self.drives = [{"uuid": "ABCD-1234", "target": str(self.usb)}]   # bicimlendirilmis disk: kendiliginden yeni depo acilmaz
            self.assertIn("bulunamadı", (await self.post(c, "run"))["last"]["error"])
        self.call(go)
        self.assertEqual(list(self.usb.iterdir()), [])
        self.assertEqual(len(self.sent), 2)

    def test_truncated_archive_leaves_no_snapshot(self):
        p = self.make()
        p.write_bytes(p.read_bytes()[:1_500_000])

        async def go(c):
            await self.setup_all(c)
            d = await self.post(c, "run")
            self.assertFalse(d["last"]["ok"])
            p.unlink()
            return await self.post(c, "run")
        self.assertEqual(self.call(go)["last"]["snapshots"], [])

    def test_new_server_connects_with_recovery_key(self):
        self.make()

        async def go(c):
            await self.setup_all(c)
            await self.post(c, "run")
            key = await self.save_key(c)
            for f in ("restic.key", "settings.json", "backup-inc.json"):   # yeni kurulmus sunucu
                (self.data / f).unlink()
            for wrong in ({}, {"key": "yanlis-anahtar-123"}):
                d = await self.post(c, "setup", uuid="ABCD-1234", **wrong)
                self.assertIn("başka bir anahtarla", d["job"]["error"])
                self.assertFalse((self.data / "restic.key").exists())
            d = await self.post(c, "setup", uuid="ABCD-1234", key=key)
            self.assertTrue(d["ready"])
            self.assertEqual([s["name"] for s in d["last"]["snapshots"]], [NAME])
        self.call(go)

    def test_folder_is_copied_and_restored_aside(self):
        self.make()
        (self.photos / "a.jpg").write_bytes(b"foto")

        async def go(c):
            await self.setup_all(c, sources=["photos", "downloads", "/etc"])
            d = await self.post(c, "run")
            self.assertEqual(d["sources"], ["photos", "downloads"])
            self.assertEqual(sorted(s["kind"] for s in d["last"]["snapshots"]), ["backup", "photos"])
            self.assertEqual(len(d["last"]["warnings"]), 1)   # indirilenler klasoru yok
            (self.photos / "a.jpg").write_bytes(b"degisti")
            snap = next(s for s in d["last"]["snapshots"] if s["kind"] == "photos")
            return await self.post(c, "recover", id=snap["id"])
        d = self.call(go)
        self.assertEqual(d["job"]["error"], None)
        self.assertEqual([p.read_bytes() for p in Path(d["job"]["result"]).rglob("a.jpg")], [b"foto"])
        self.assertEqual((self.photos / "a.jpg").read_bytes(), b"degisti")

    def test_damaged_repo_is_reported(self):
        self.make()

        async def go(c):
            await self.setup_all(c)
            await self.post(c, "run")
            pack = max((self.usb / I.SUBDIR / "data").rglob("*"), key=lambda p: p.stat().st_size if p.is_file() else 0)
            os.chmod(pack, 0o600)
            data = bytearray(pack.read_bytes())
            data[1000:1100] = b"\0" * 100
            pack.write_bytes(data)
            f = self.data / "backup-inc.json"
            s = self.F.read_json(f, {})
            s["check"]["at"] -= 31 * DAY
            self.F.write_json(f, s)
            for _ in range(2):   # ertesi gece de "tamam" denmez
                self.assertFalse((await self.post(c, "run"))["last"]["ok"])
        self.call(go)
        self.assertIn("Bütünlük", self.sent[0])

    @unittest.skipUnless(shutil.which("openssl"), "openssl")
    def test_encrypted_local_backup(self):
        p = self.make()
        key = self.data / "backup.key"
        key.write_text("anahtar")
        subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "100000", "-salt", "-in", str(p), "-out", f"{p}.enc", "-pass", f"file:{key}"], check=True)
        p.unlink()

        async def go(c):
            await self.setup_all(c)
            d = await self.post(c, "run")
            self.assertTrue(d["last"]["ok"], d["last"])
            Path(f"{p}.enc").unlink()
            return await self.post(c, "recover", id=d["last"]["snapshots"][0]["id"])
        self.assertEqual(self.call(go)["job"]["result"], NAME)
        with tarfile.open(p) as tf:
            self.assertEqual(tf.extractfile("srv/buyuk.bin").read(), self.payload)

    def test_bad_requests(self):
        async def go(c):
            out = [(await c.post("/api/backups/inc/setup", json={"password": "yanlis", "uuid": "ABCD-1234"})).status]
            for kw in ({"uuid": "a b"}, {"uuid": "ABCD-1234", "subdir": "../x"}, {"uuid": "ABCD-1234", "key": "kisa"}):
                out.append(await self.post(c, "setup", **kw))
            out.append(await self.post(c, "recover", id="latest"))
            (self.usb / "bag").symlink_to("/tmp")
            out.append("dışına" in (await self.post(c, "setup", uuid="ABCD-1234", subdir="bag/x"))["job"]["error"])
            return out
        self.assertEqual(self.call(go), [401, 400, 400, 400, 404, True])


if __name__ == "__main__":
    unittest.main()
