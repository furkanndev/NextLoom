"""Sunucu klasorleri (salt okunur gezinme): yol kurallari, gizlenenler, maskeleme, indirme siniri ve API."""
import asyncio
import os
import shutil
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import srvbrowse as S  # noqa: E402

try:
    import aiohttp  # noqa: F401
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")


def make_home(t: Path) -> Path:
    h = t / "home"
    for d in ("docs", "nextloom/config", "nextloom/backups", "nextloom/old", "nextloom/jobs", "nextloom/services/app", ".ssh", "media"):
        (h / d).mkdir(parents=True)
    (h / "docs" / "notes.txt").write_text("merhaba\n")
    (h / "docs" / "app.yml").write_text("name: demo\npassword: cok-gizli-deger\nport: 80\n")
    (h / "docs" / "blob.bin").write_bytes(b"\x00\x01\x02binary")
    (h / "docs" / "secret.txt").write_text("x")
    (h / "docs" / "pic.png").write_bytes(PNG)
    (h / "nextloom" / "config" / "auth.json").write_text("{}")
    (h / ".ssh" / "id_ed25519").write_text("KEY")
    (h / ".bashrc").write_text("x")
    (h / "nextloom" / "services" / ".env").write_text("A=1")
    (h / "nextloom" / "services" / "docker-compose.yml").write_text("services: {}\n")
    return h


def blocked_for(h: Path) -> list:
    return [Path(os.path.realpath(h / "nextloom" / d)) for d in ("config", "backups", "old", "jobs")]


class Pure(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.home = make_home(self.t)
        self.blocked = blocked_for(self.home)

    def res(self, rel):
        return S.resolve(self.home, self.blocked, rel)

    def test_names(self):
        for n in (".ssh", ".env", ".bashrc", "prod.env", "id_rsa", "root.key", "cert.pem", "my-secret.txt", "api_token.json", "passwords.csv", "private",
                  "parolalar.txt", "sifre.md", "şifreler.txt", "gizli-notlar", "anahtar.json", "kuma.db", "db.sqlite3", "tailscaled.state", "htpasswd"):
            self.assertTrue(S.name_hidden(n), n)
        for n in ("docs", "README.md", "docker-compose.yml", "photo.png", "notes.txt", "environment.md", "monkey.txt"):
            self.assertFalse(S.name_hidden(n), n)

    def test_parts(self):
        self.assertEqual(S.parts_of("a//b/./c"), ["a", "b", "c"])
        self.assertEqual(S.parts_of("/a/b"), ["a", "b"])
        self.assertEqual(S.parts_of(""), [])
        for bad in ("..", "a/../b", "../../etc", "a\\..\\b", "a\x00b", "x" * 2000):
            self.assertIsNone(S.parts_of(bad), bad)

    def test_resolve_rules(self):
        self.assertEqual(self.res(""), Path(os.path.realpath(self.home)))
        self.assertIsNotNone(self.res("docs"))
        self.assertIsNotNone(self.res("nextloom/services/app"))
        self.assertIsNotNone(self.res("docs/olmayan"))                    # yok ama yasak da degil: 404 olur
        for rel in ("nextloom/config", "nextloom/config/auth.json", "nextloom/backups", "nextloom/old", "nextloom/jobs/x",
                    ".ssh", ".ssh/id_ed25519", ".bashrc", "nextloom/services/.env", "docs/secret.txt", "..", "../x", "docs/../../x"):
            self.assertIsNone(self.res(rel), rel)

    def test_symlinks(self):
        outside = self.t / "disarida"
        outside.mkdir()
        (outside / "dosya.txt").write_text("x")
        try:
            os.symlink(outside, self.home / "docs" / "dis")
            os.symlink(self.home / "nextloom" / "config", self.home / "docs" / "ayar")
            os.symlink(self.home / ".ssh", self.home / "docs" / "ssh")
            os.symlink(self.home / "nextloom" / "services", self.home / "docs" / "hizmet")
            os.symlink(self.home / "docs" / "yok", self.home / "docs" / "kirik")
        except (OSError, NotImplementedError):
            self.skipTest("sembolik baglanti kurulamiyor")
        for rel in ("docs/dis", "docs/dis/dosya.txt", "docs/ayar", "docs/ayar/auth.json", "docs/ssh", "docs/ssh/id_ed25519"):
            self.assertIsNone(self.res(rel), rel)
        ok = self.res("docs/hizmet")
        self.assertEqual(ok, Path(os.path.realpath(self.home / "nextloom" / "services")))   # ev klasorunun icinde kalan baglanti serbest
        names = {x["name"] for x in S.listing(self.home, self.blocked, "docs")["items"]}
        self.assertIn("hizmet", names)
        self.assertFalse(names & {"dis", "ayar", "ssh", "kirik"})

    def test_listing(self):
        top = S.listing(self.home, self.blocked, "")
        self.assertEqual([x["name"] for x in top["items"]], ["docs", "media", "nextloom"])
        self.assertEqual(top["hidden"], 2)                               # .ssh ve .bashrc
        nl = S.listing(self.home, self.blocked, "nextloom")
        self.assertEqual([x["name"] for x in nl["items"]], ["services"])
        self.assertEqual(nl["hidden"], 4)                                # config, backups, old, jobs
        sv = S.listing(self.home, self.blocked, "nextloom/services")
        self.assertEqual([x["name"] for x in sv["items"]], ["app", "docker-compose.yml"])   # klasor once
        self.assertEqual(sv["hidden"], 1)                                # .env
        self.assertIsNone(S.listing(self.home, self.blocked, "docs/notes.txt"))             # dosya klasor degil
        self.assertIsNone(S.listing(self.home, self.blocked, "nextloom/config"))
        many = self.home / "cok"
        many.mkdir()
        for i in range(12):
            (many / f"f{i:02}").write_text("x")
        with mock.patch.object(S, "MAX_ENTRIES", 5):
            r = S.listing(self.home, self.blocked, "cok")
        self.assertEqual((len(r["items"]), r["truncated"]), (5, True))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO yok")
    def test_special_files_are_skipped(self):
        os.mkfifo(self.home / "docs" / "boru")
        names = {x["name"] for x in S.listing(self.home, self.blocked, "docs")["items"]}
        self.assertNotIn("boru", names)

    def test_redaction_and_download_guard(self):
        text, n = S.redact_text('{"name": "x",\n  "api_key": "abc123",\n  "port": 80}\npassword = hunter2\nPASS=${PASS}\nparola: kedi123\n"şifre": "kus456"\n')
        self.assertEqual(n, 4)
        t2, n2 = S.redact_text("[Preferences]\nWebUI\\Password_PBKDF2=@ByteArray(abc==:def==)\nWebUI\\Port=8080\nimage: foo/bar:latest\nSECRET_KEY = xyz\nkeyboard_layout=us\n")
        self.assertNotIn("abc==", t2)
        self.assertNotIn("xyz", t2)
        self.assertIn("WebUI\\Port=8080", t2)
        self.assertIn("image: foo/bar:latest", t2)
        self.assertEqual(n2, 3)                                       # Password_PBKDF2, SECRET_KEY ve keyboard_layout (fazladan maskelenir)
        self.assertNotIn("kedi123", text)
        self.assertNotIn("kus456", text)
        self.assertNotIn("abc123", text)
        self.assertNotIn("hunter2", text)
        self.assertIn("PASS=${PASS}", text)
        self.assertTrue(S.has_secret_values(self.home / "docs" / "app.yml"))
        self.assertFalse(S.has_secret_values(self.home / "docs" / "notes.txt"))
        self.assertFalse(S.has_secret_values(self.home / "docs" / "blob.bin"))              # ikili: taranmaz
        with mock.patch.object(S, "MAX_SCAN", 5):
            self.assertFalse(S.has_secret_values(self.home / "docs" / "app.yml"))           # buyuk dosya: taranmaz


@unittest.skipIf(aiohttp is None or sys.platform == "win32", "aiohttp/Linux gerekli")
class Api(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.home = make_home(self.t)
        env = mock.patch.dict(os.environ, HLP_DATA=str(self.home / "nextloom" / "config"), HLP_SRV_ROOT=str(self.home))
        env.start()
        self.addCleanup(env.stop)
        import app
        self.app = app
        dp = mock.patch.object(app, "DATA", self.home / "nextloom" / "config")   # baska bir test app'i daha once yuklediyse DATA onun klasoru kalir
        dp.start()
        self.addCleanup(dp.stop)
        (app.DATA / "audit.log").unlink(missing_ok=True)
        app.SESSIONS.clear()
        app.SESSION_META.clear()

    def test_api(self):
        import features as F
        layout = F.LAYOUT._replace(root=self.home / "nextloom", config=self.home / "nextloom" / "config", backups=self.home / "nextloom" / "backups")

        async def body(c, origin):
            o = {}
            o["anon"] = (await c.get("/api/srv/list")).status
            self.app.SESSIONS["sahip"] = time.time() + 600
            self.app.SESSION_META["sahip"] = {"ip": "x", "ua": "", "t": 0, "seen": 0, "role": "owner"}
            self.app.SESSIONS["izle"] = time.time() + 600
            self.app.SESSION_META["izle"] = {"ip": "x", "ua": "", "t": 0, "seen": 0, "role": "viewer"}
            c.session.cookie_jar.update_cookies({"hl_session": "sahip"})
            g = lambda u: c.get(u)  # noqa: E731
            o["root"] = await (await g("/api/srv/list")).json()
            o["nl"] = await (await g("/api/srv/list?path=nextloom")).json()
            o["sv"] = await (await g("/api/srv/list?path=nextloom/services")).json()
            for k, u in (("cfg", "nextloom/config"), ("ssh", ".ssh"), ("up", ".."), ("up2", "docs/../../x"), ("bak", "nextloom/backups"), ("old", "nextloom/old")):
                o[k] = (await g("/api/srv/list?path=" + u)).status
            o["missing"] = (await g("/api/srv/list?path=docs/yok")).status
            o["txt"] = await (await g("/api/srv/text?path=docs/notes.txt")).json()
            o["yml"] = await (await g("/api/srv/text?path=docs/app.yml")).json()
            o["bin"] = (await g("/api/srv/text?path=docs/blob.bin")).status
            o["hidden_txt"] = (await g("/api/srv/text?path=docs/secret.txt")).status
            o["env_txt"] = (await g("/api/srv/text?path=nextloom/services/.env")).status
            big = self.home / "docs" / "buyuk.log"
            big.write_text("a" * (S.MAX_TEXT + 500))
            o["big"] = await (await g("/api/srv/text?path=docs/buyuk.log")).json()
            img = await g("/api/srv/file?path=docs/pic.png")
            o["img"] = (img.status, img.headers["Content-Type"], img.headers["X-Content-Type-Options"])
            o["nopreview"] = (await g("/api/srv/file?path=docs/notes.txt")).status
            dl = await g("/api/srv/file?path=docs/notes.txt&dl=1")
            o["dl"] = (dl.status, dl.headers["Content-Type"], dl.headers["Content-Disposition"].split(";")[0], await dl.read())
            o["dl_secret"] = (await g("/api/srv/file?path=docs/app.yml&dl=1")).status
            o["dl_bin"] = (await g("/api/srv/file?path=docs/blob.bin&dl=1")).status
            o["dl_dir"] = (await g("/api/srv/file?path=docs&dl=1")).status
            o["dl_cfg"] = (await g("/api/srv/file?path=nextloom/config/auth.json&dl=1")).status
            for m in ("post", "put", "delete", "patch"):
                o["m_" + m] = (await getattr(c, m)("/api/srv/list", headers=origin)).status
            c.session.cookie_jar.update_cookies({"hl_session": "izle"})
            v = await g("/api/srv/list")
            o["viewer"] = (v.status, (await v.json()).get("error"))
            o["viewer_file"] = (await g("/api/srv/file?path=docs/notes.txt&dl=1")).status
            return o

        async def go():
            with mock.patch.object(F, "LAYOUT", layout), mock.patch.object(F, "BACKUP_DIR", self.home / "nextloom" / "backups"), \
                    mock.patch.object(self.app, "check_password", lambda pw: False), mock.patch.object(self.app, "auth_configured", lambda: True):
                async with TestClient(TestServer(self.app.make_app())) as c:
                    return await body(c, {"Origin": f"http://{c.host}:{c.port}"})
        o = asyncio.run(go())
        self.assertEqual(o["anon"], 401)
        self.assertEqual([x["name"] for x in o["root"]["items"]], ["docs", "media", "nextloom"])
        self.assertEqual((o["root"]["path"], o["root"]["parent"]), ("", None))
        self.assertEqual([x["name"] for x in o["nl"]["items"]], ["services"])
        self.assertEqual((o["nl"]["path"], o["nl"]["parent"], o["nl"]["hidden"]), ("nextloom", "", 4))
        self.assertEqual(o["sv"]["parent"], "nextloom")
        for k in ("cfg", "ssh", "up", "up2", "bak", "old", "hidden_txt", "env_txt", "dl_cfg"):
            self.assertEqual(o[k], 403, k)
        self.assertEqual(o["missing"], 404)
        self.assertEqual((o["txt"]["content"], o["txt"]["masked"], o["txt"]["truncated"]), ("merhaba", 0, False))
        self.assertNotIn("cok-gizli-deger", o["yml"]["content"])
        self.assertEqual(o["yml"]["masked"], 1)
        self.assertIn("port: 80", o["yml"]["content"])
        self.assertEqual(o["bin"], 415)
        self.assertTrue(o["big"]["truncated"])
        self.assertEqual(len(o["big"]["content"]), S.MAX_TEXT)
        self.assertEqual(o["img"], (200, "image/png", "nosniff"))
        self.assertEqual(o["nopreview"], 415)
        self.assertEqual(o["dl"], (200, "application/octet-stream", "attachment", b"merhaba\n"))
        self.assertEqual(o["dl_secret"], 403)
        self.assertEqual(o["dl_bin"], 200)
        self.assertEqual(o["dl_dir"], 404)
        for m in ("post", "put", "delete", "patch"):
            self.assertEqual(o["m_" + m], 405, m)
        self.assertEqual(o["viewer"], (403, "readonly"))
        self.assertEqual(o["viewer_file"], 403)
        log = (self.app.DATA / "audit.log").read_text()
        self.assertIn("dosya.sunucu_indir", log)
        self.assertEqual(log.count("dosya.sunucu_indir"), 2)          # notes.txt ve blob.bin; reddedilenler yazilmaz


if __name__ == "__main__":
    unittest.main()
