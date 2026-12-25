"""Katalog kayitlari: bildirimsel alanlar (secrets/user/dirs/files/login), emekli uygulama, kurulum denetimi, ceviriler."""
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
    import aiohttp
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

NEW = ("bentopdf", "trilium", "vikunja", "linkding", "lubelogger", "convertx", "privatebin", "radicale")
URL = "https://192.168.1.10:18200"


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class Base(unittest.TestCase):
    def setUp(self):
        import catalog
        import features
        self.C, self.F = catalog, features
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.patch(features, "EV", self.t / "services")
        self.patch(features, "DOWNLOADS", self.t / "downloads")
        self.patch(catalog, "APPS_DIR", self.t / "services" / "apps")

    def patch(self, target, name, value):
        p = mock.patch.object(target, name, value)
        p.start()
        self.addCleanup(p.stop)

    def write(self, aid, url=URL):
        a, d = self.C.BY_ID[aid], self.C.APPS_DIR / aid
        d.mkdir(parents=True, exist_ok=True)
        self.C.prepare_app(a, d, url)
        return self.C.compose_text(a, 28200, d / "data", self.F.DOWNLOADS, url), d


class Entries(Base):
    def test_every_entry_is_complete_and_unique(self):
        ids = [a["id"] for a in self.C.CATALOG]
        self.assertEqual(len(ids), len(set(ids)))
        for a in self.C.CATALOG:
            with self.subTest(a["id"]):
                for k in ("name", "category", "desc", "first", "image"):
                    self.assertTrue(a[k])
                self.assertGreater(a["ram"], 0)
                self.assertRegex(a["id"], r"^[a-z0-9-]+$")

    def test_new_apps_are_present_and_have_no_open_placeholder(self):
        for aid in NEW:
            with self.subTest(aid):
                text, _ = self.write(aid)
                self.assertIn(f"container_name: hlapp-{aid}\n", text)
                self.assertIn('"127.0.0.1:28200:', text)
                self.assertNotRegex(text, r"(?<!\$)\{")

    def test_every_text_is_translated(self):
        js = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "web").glob("i18n*.js"))
        for a in self.C.CATALOG:
            for k in ("desc", "first", "category", "retired"):
                if a.get(k):
                    with self.subTest(a["id"], field=k):
                        self.assertIn(json.dumps(a[k], ensure_ascii=False) + ":", js)

    def test_new_apps_have_logos(self):
        logos = json.loads(re.search(r"const LOGOS = (\{.*?\});", (ROOT / "web" / "icons.js").read_text(encoding="utf-8"), re.S)[1])
        for aid in NEW:
            self.assertIn(aid, logos)

    def test_homebox_uses_the_maintained_image(self):
        text, d = self.write("homebox")
        self.assertIn("image: ghcr.io/sysadminsmedia/homebox:", text)
        self.assertIn("HBOX_AUTH_API_KEY_PEPPER=${HOMEBOX_PEPPER}\n", text)   # yoksa uygulama acilmaz
        self.assertGreaterEqual(len(self.C.read_env(d / ".env")["HOMEBOX_PEPPER"]), 32)


class Secrets(Base):
    def test_secrets_are_private_and_not_in_compose(self):
        for aid in ("vikunja", "linkding", "convertx", "radicale"):
            with self.subTest(aid):
                text, d = self.write(aid)
                self.assertEqual((d / ".env").stat().st_mode & 0o777, 0o600)
                env = self.C.read_env(d / ".env")
                self.assertTrue(env)
                for v in env.values():
                    self.assertGreaterEqual(len(v), 16)
                    self.assertNotIn(v, text)

    def test_secrets_survive_reinstall(self):
        for aid in ("vikunja", "linkding", "radicale"):
            _, d = self.write(aid)
            first = (d / ".env").read_text()
            self.write(aid, "https://192.168.1.10:18207")
            self.assertEqual((d / ".env").read_text(), first)

    def test_vikunja_follows_the_public_address(self):
        text, d = self.write("vikunja")
        self.assertIn(f"VIKUNJA_SERVICE_PUBLICURL={URL}", text)
        self.assertIn(f'user: "{os.getuid()}:{os.getgid()}"\n', text)
        self.assertTrue((d / "data" / "db").is_dir())

    def test_radicale_requires_a_login(self):
        _, d = self.write("radicale")
        conf = d / "data" / "config" / "config"
        users = d / "data" / "config" / "users"
        self.assertIn("type = htpasswd", conf.read_text())
        self.assertEqual(users.read_text(), f"admin:{self.C.read_env(d / '.env')['RADICALE_PASSWORD']}\n")
        self.assertEqual(users.stat().st_mode & 0o777, 0o600)


class Install(Base):
    def test_wait_ready_accepts_any_http_answer(self):
        async def go():
            async def h(_r, w):
                w.write(b"HTTP/1.1 302 Found\r\n\r\n")
                await w.drain()
                w.close()
            srv = await asyncio.start_server(h, "127.0.0.1", 0)
            async with srv:
                return await self.C.wait_ready("hlapp-x", srv.sockets[0].getsockname()[1], 5)
        self.assertEqual(asyncio.run(go()), "")

    def test_wait_ready_reports_a_crash_loop(self):
        async def sh(*cmd, **_k):
            return 0, "restarting 4\n"
        self.patch(self.F, "sh", sh)
        self.assertIn("sürekli yeniden başlıyor", asyncio.run(self.C.wait_ready("hlapp-x", 1, 5)))

    def test_wait_ready_reports_silence(self):
        async def sh(*cmd, **_k):
            return 0, "running 0\n"
        self.patch(self.F, "sh", sh)
        self.assertIn("henüz yanıt vermiyor", asyncio.run(self.C.wait_ready("hlapp-x", 1, 0.1)))

    def firewall(self, answer):
        async def sh(*cmd, **_k):
            return answer

        async def src():
            return ["192.168.1.0/24"]
        self.patch(self.F, "sh", sh)
        self.patch(self.C, "lan_sources", src)
        return asyncio.run(self.C.open_firewall(18200, "x"))

    def test_firewall_ok_or_absent_is_fine_but_failure_is_reported(self):
        self.assertTrue(self.firewall((0, "Rule added")))
        self.assertTrue(self.firewall((127, "ufw: komut bulunamadı")))
        self.assertTrue(self.firewall((1, "sudo: ufw: command not found")))
        self.assertFalse(self.firewall((1, "ERROR: could not lock")))


class Api(Base):
    def call(self, fn, state=None):
        core = mock.Mock(DATA=self.t / "config", SERVICES={})
        core.METRICS.latest = {}
        core.docker_state = mock.AsyncMock(return_value=([], None))
        core.DATA.mkdir()
        (core.DATA / "apps.json").write_text(json.dumps(state or {}))

        async def reauth(_core, _req, pw):
            if pw != "dogru":
                raise web.HTTPForbidden()
        self.patch(self.F, "reauth", reauth)
        self.core = core

        async def go():
            app = web.Application()
            self.C.register(app, core)
            async with TestClient(TestServer(app)) as c:
                return await fn(c)
        return asyncio.run(go())

    def test_source_app_is_always_rebuilt(self):
        """Kaldirilan uygulamanin imaji sunucuda kalir; --build olmazsa yeni gonderilen kaynak yerine o calisir."""
        calls = []

        async def sh(*cmd, **_k):
            calls.append(cmd)
            return (1, "dur") if cmd[:2] == ("docker", "compose") else (0, "")
        self.patch(self.F, "sh", sh)
        self.patch(self.C, "JOBS", {})
        src = self.t / "services" / "sources" / "chartfools"
        src.mkdir(parents=True)
        (src / "Dockerfile").write_text("FROM x")

        async def go(c):
            for aid in ("chartfools", "linkding"):
                self.assertEqual((await c.post(f"/api/catalog/{aid}/install", json={"password": "dogru"})).status, 200)
                for _ in range(500):
                    if self.C.JOBS[aid]["state"] != "running":
                        break
                    await asyncio.sleep(0.01)
        self.call(go)
        ups = {c[3]: "--build" in c for c in calls if c[:2] == ("docker", "compose")}
        self.assertEqual(ups, {"hlapp-chartfools": True, "hlapp-linkding": False})

    def test_retired_app_is_hidden_and_cannot_be_installed(self):
        async def go(c):
            apps = (await (await c.get("/api/catalog")).json())["apps"]
            r = await c.post("/api/catalog/filebrowser/install", json={"password": "dogru"})
            return [a["id"] for a in apps], r.status
        ids, status = self.call(go)
        self.assertNotIn("filebrowser", ids)
        self.assertEqual(status, 410)

    def test_retired_app_stays_visible_with_a_warning_when_installed(self):
        async def go(c):
            return (await (await c.get("/api/catalog")).json())["apps"]
        apps = self.call(go, {"filebrowser": {"pubport": 1, "hostport": 2}})
        self.assertTrue(next(a for a in apps if a["id"] == "filebrowser")["retired"])

    def test_login_needs_the_panel_password_and_is_not_audited(self):
        self.write("linkding")

        async def go(c):
            bad = await c.post("/api/catalog/linkding/login", json={"password": "yanlis"})
            ok = await c.post("/api/catalog/linkding/login", json={"password": "dogru"})
            none = await c.post("/api/catalog/homebox/login", json={"password": "dogru"})
            return bad.status, await ok.json(), none.status
        bad, ok, none = self.call(go, {"linkding": {"pubport": 1, "hostport": 2}})
        pw = self.C.read_env(self.C.APPS_DIR / "linkding" / ".env")["LD_SUPERUSER_PASSWORD"]
        self.assertEqual((bad, ok, none), (403, {"user": "admin", "password": pw}, 404))
        self.assertNotIn(pw, str(self.core.audit.call_args_list))


if __name__ == "__main__":
    unittest.main()
