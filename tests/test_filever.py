"""Servis dosyasi surumleri: maskeleme, izlenen dosyalar, surum deposu ve geri donus API'si."""
import asyncio
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import filever as FV  # noqa: E402

try:
    import aiohttp  # noqa: F401
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

COMPOSE_V1 = """services:
  app:
    image: demo/app:1.0
    environment:
      POSTGRES_PASSWORD: cok-gizli-deger
      - API_KEY=baska-gizli
      DB_PASS: ${DB_PASS}
      TZ: Europe/Istanbul
    ports: ["127.0.0.1:28100:80"]
"""
COMPOSE_V2 = COMPOSE_V1.replace("demo/app:1.0", "demo/app:2.0")


class Pure(unittest.TestCase):
    def test_redact(self):
        r = FV.redact(COMPOSE_V1 + "basic_auth { admin $2a$14$" + "a" * 53 + " }\n")
        text = "\n".join(r)
        self.assertNotIn("cok-gizli-deger", text)
        self.assertNotIn("baska-gizli", text)
        self.assertIn("POSTGRES_PASSWORD: " + FV.MASK, text)
        self.assertIn("- API_KEY=" + FV.MASK, text)
        self.assertIn("DB_PASS: ${DB_PASS}", text)          # degisken atfi gizlenmez
        self.assertIn("TZ: Europe/Istanbul", text)
        self.assertNotIn("$2a$14$", text)
        d = FV.diff(COMPOSE_V1, COMPOSE_V2, "a", "b")
        self.assertIn("-    image: demo/app:1.0", d)
        self.assertIn("+    image: demo/app:2.0", d)
        self.assertFalse(any("cok-gizli" in x for x in d))

    def test_targets(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        ev, apps = t / "services", t / "services" / "apps"
        for d in ("linkding", "custom-blog", "Kotu Ad"):
            (apps / d).mkdir(parents=True)
            (apps / d / "docker-compose.yml").write_text(COMPOSE_V1)
        (apps / "bos").mkdir()
        (ev / "docker-compose.yml").write_text(COMPOSE_V1)
        (ev / "caddy").mkdir()
        (ev / "caddy" / "Caddyfile").write_text(":80 {}\n")
        (ev / "samba").mkdir()
        (ev / "samba" / "smb.conf").write_text("[global]\n")
        tg = FV.targets(ev, apps, ev / "caddy" / "Caddyfile", {"linkding": "linkding", "custom-blog": "Blogum"})
        self.assertEqual(set(tg), {"base-compose", "app-linkding", "app-custom-blog", "caddy", "samba"})
        self.assertEqual(tg["app-custom-blog"]["project"], "hlapp-custom-blog")
        self.assertEqual(tg["app-custom-blog"]["label"], "Blogum (docker-compose.yml)")
        self.assertEqual(tg["base-compose"]["project"], "services")
        self.assertEqual(FV.targets(t / "yok", t / "yok", t / "yok"), {})

    def test_store(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        f = t / "docker-compose.yml"
        f.write_text(COMPOSE_V1)
        st = FV.Store(t / "data")
        v1 = st.snap("app-x", f)
        self.assertIsNotNone(v1)
        self.assertIsNone(st.snap("app-x", f))                  # degismedi
        f.write_text(COMPOSE_V2)
        v2 = st.snap("app-x", f)
        self.assertEqual(st.versions("app-x"), [v2, v1])
        self.assertEqual(st.read("app-x", v1).decode().replace("\r\n", "\n"), COMPOSE_V1)
        self.assertIsNone(st.read("../x", v1))
        self.assertIsNone(st.read("app-x", "../../etc"))
        self.assertIsNone(st.snap("../kacis", f))
        with mock.patch.object(FV, "KEEP", 3):
            for i in range(5):
                f.write_text(COMPOSE_V1 + f"# {i}\n")
                st.snap("app-x", f)
            self.assertEqual(len(st.versions("app-x")), 3)
        big = t / "big.yml"
        big.write_bytes(b"x" * (FV.MAX_BYTES + 1))
        self.assertIsNone(st.snap("app-big", big))
        if sys.platform != "win32":
            self.assertEqual(oct((st.dir("app-x") / f"{st.versions('app-x')[0]}.txt").stat().st_mode & 0o777), "0o600")
            self.assertEqual(oct(st.root.stat().st_mode & 0o777), "0o700")


@unittest.skipIf(aiohttp is None or sys.platform == "win32", "aiohttp/Linux gerekli")
class Api(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(t / "data"))
        env.start()
        self.addCleanup(env.stop)
        import app
        self.app = app
        app.DATA.mkdir(parents=True, exist_ok=True)
        (app.DATA / "audit.log").unlink(missing_ok=True)
        shutil.rmtree(app.DATA / "versions", ignore_errors=True)
        app.SESSIONS.clear()
        app.SESSION_META.clear()
        self.ev = t / "services"
        (self.ev / "apps" / "linkding").mkdir(parents=True)
        self.cf = self.ev / "apps" / "linkding" / "docker-compose.yml"
        self.cf.write_text(COMPOSE_V1)
        os.chmod(self.cf, 0o640)
        (self.ev / "caddy").mkdir()
        self.caddy = self.ev / "caddy" / "Caddyfile"
        self.caddy.write_text(":18000 { reverse_proxy 127.0.0.1:8765 }\n")

    def test_list_show_restore(self):
        import catalog as C
        import features as F
        calls = []
        cfg_ok = {"v": True}

        async def fake_sh(*cmd, **kw):
            calls.append(list(cmd))
            if "config" in cmd:
                return (0, "") if cfg_ok["v"] else (1, "yaml: line 3: mapping values are not allowed")
            return 0, "started"

        applied = []

        async def fake_caddy(text):
            applied.append(text)
            self.caddy.write_text(text)

        async def state():
            return [], {}

        async def body(c, origin):
            o = {}
            self.app.SESSIONS["sahip"] = time.time() + 600
            self.app.SESSION_META["sahip"] = {"ip": "x", "ua": "", "t": 0, "seen": 0, "role": "owner"}
            c.session.cookie_jar.update_cookies({"hl_session": "sahip"})
            st = self.app.FILEVER
            await asyncio.sleep(0.2)   # acilistaki ilk tarama ayni dosyalari zaten saklamis olabilir
            v1 = st.snap("app-linkding", self.cf) or st.versions("app-linkding")[0]
            c1 = st.snap("caddy", self.caddy) or st.versions("caddy")[0]
            self.cf.write_text(COMPOSE_V2)
            self.caddy.write_text(":18000 { bozuk }\n")
            o["list"] = await (await c.get("/api/filever")).json()
            o["show"] = await (await c.get(f"/api/filever/app-linkding/{v1}")).json()
            o["bad_id"] = (await c.get(f"/api/filever/..%2Fetc/{v1}")).status
            o["nopw"] = (await c.post("/api/filever/restore", json={"id": "app-linkding", "vid": v1, "password": "yanlis"}, headers=origin)).status
            cfg_ok["v"] = False
            o["invalid"] = await (await c.post("/api/filever/restore", json={"id": "app-linkding", "vid": v1, "password": "panel-parolasi"}, headers=origin)).json()
            o["after_invalid"] = self.cf.read_text()
            cfg_ok["v"] = True
            o["ok"] = await (await c.post("/api/filever/restore", json={"id": "app-linkding", "vid": v1, "password": "panel-parolasi"}, headers=origin)).json()
            o["same"] = (await c.post("/api/filever/restore", json={"id": "app-linkding", "vid": v1, "password": "panel-parolasi"}, headers=origin)).status
            o["caddy"] = await (await c.post("/api/filever/restore", json={"id": "caddy", "vid": c1, "password": "panel-parolasi"}, headers=origin)).json()
            o["versions"] = len(st.versions("app-linkding"))
            return o

        async def go():
            with mock.patch.object(F, "sh", fake_sh), mock.patch.object(F, "EV", self.ev), \
                    mock.patch.object(C, "APPS_DIR", self.ev / "apps"), mock.patch.object(C, "CADDYFILE", self.caddy), \
                    mock.patch.object(C, "caddy_apply", fake_caddy), mock.patch.object(self.app, "docker_state", state), \
                    mock.patch.object(self.app, "check_password", lambda pw: pw == "panel-parolasi"), \
                    mock.patch.object(self.app, "auth_configured", lambda: True):
                async with TestClient(TestServer(self.app.make_app())) as c:
                    return await body(c, {"Origin": f"http://{c.host}:{c.port}"})
        o = asyncio.run(go())
        ids = {x["id"]: x for x in o["list"]}
        self.assertEqual(set(ids), {"app-linkding", "caddy"})
        self.assertEqual(ids["app-linkding"]["label"], "linkding (docker-compose.yml)")
        self.assertIn("-    image: demo/app:1.0", o["show"]["diff"])
        self.assertFalse(any("cok-gizli" in x for x in o["show"]["diff"]))
        self.assertEqual(o["bad_id"], 404)
        self.assertIn(o["nopw"], (401, 403))
        self.assertIn("denetiminden geçmedi", o["invalid"]["error"])
        self.assertEqual(o["after_invalid"], COMPOSE_V2)                 # gecersizse dosyaya dokunulmaz
        self.assertTrue(o["ok"]["ok"] and o["ok"]["applied"])
        self.assertEqual(self.cf.read_text(), COMPOSE_V1)
        self.assertEqual(oct(self.cf.stat().st_mode & 0o777), "0o640")    # dosya izni korunur
        up = [x for x in calls if "up" in x]
        self.assertEqual(up[-1][:4], ["docker", "compose", "-p", "hlapp-linkding"])
        self.assertFalse((self.ev / "apps" / "linkding" / ".nl-check-compose.yml").exists())
        self.assertEqual(o["same"], 400)
        self.assertTrue(o["caddy"]["ok"])
        self.assertEqual(applied, [":18000 { reverse_proxy 127.0.0.1:8765 }\n"])
        self.assertEqual(o["versions"], 3)                                   # v1, geri donus oncesi v2, geri donulen hal
        log = (self.app.DATA / "audit.log").read_text()
        self.assertIn("ayar.dosya_geri", log)


if __name__ == "__main__":
    unittest.main()
