"""Zip ile proje kurma/guncelleme uclari (gercek aiohttp uygulamasi, sahte docker). Linux + aiohttp ister."""
import asyncio
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None


def zipped(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


V1 = zipped({"p/Dockerfile": "FROM x\nEXPOSE 3000\n", "p/main.txt": "bir"})
V2 = zipped({"Dockerfile": "FROM x\nEXPOSE 3000\n", "main.txt": "iki"})


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class ProjectApi(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        import app
        import catalog
        import features
        import incoming
        import projects
        self.app, self.C = app, catalog
        self.calls, self.broken_steps, self.running = [], set(), True

        async def fake_sh(*cmd, timeout=20, stdin=None, sudo=False, mut=False):
            self.calls.append(list(cmd))
            if cmd[:2] == ("docker", "build"):
                return (1, "adim 3 patladi") if "build" in self.broken_steps else (0, "ok")
            if cmd[:2] == ("docker", "inspect"):
                return 0, ("true 0" if self.running else "false 3")
            if cmd[:2] == ("rm", "-rf"):
                shutil.rmtree(cmd[2], ignore_errors=True)
            return 0, ""

        caddy = self.t / "Caddyfile"
        caddy.write_text("")
        self.inbox = self.t / "inbox"
        for p in (mock.patch.object(incoming, "INBOX", self.inbox), mock.patch.object(features, "sh", fake_sh), mock.patch.object(features, "EV", self.t / "services"),
                  mock.patch.object(catalog, "APPS_DIR", self.t / "services" / "apps"), mock.patch.object(catalog, "CADDYFILE", caddy),
                  mock.patch.object(app, "DATA", self.t / "config"), mock.patch.object(projects, "SETTLE", 0),
                  mock.patch.object(app, "check_password", lambda pw: pw == "dogru"), mock.patch.object(app, "audit", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)
        app.FAILS.clear()
        self.src = self.t / "services" / "sources" / "custom-listem"
        self.dir = self.t / "services" / "apps" / "custom-listem"

    def post(self, path, data, **fields):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                form = aiohttp.FormData()
                for k, v in fields.items():
                    form.add_field(k, v)
                form.add_field("file", data, filename="proje.zip")
                r = await c.post(path, data=form, headers={"Origin": f"http://{c.host}:{c.port}"})
                body = await r.json()
                if r.status != 200:
                    return r.status, body
                self.first_reply = body
                for _ in range(500):   # kurulum arka planda: Caddy yeniden baslayinca istek kopar
                    job = await (await c.get("/api/apps/project/status")).json()
                    if job["state"] != "running":
                        break
                    await asyncio.sleep(0.01)
                return (200, job) if job["state"] == "done" else (400, {"error": job["step"]})
        return asyncio.run(go())

    def incoming(self, action="", password="dogru"):
        """Sihirbazdan gelen projeyi kurar/siler; (durum, yanit, kalan proje kimlikleri)."""
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                r = await c.post(f"/api/apps/incoming/listem/{action}", json={"password": password}, headers={"Origin": f"http://{c.host}:{c.port}"})
                status, body = r.status, await r.json()
                for _ in range(500):
                    job = await (await c.get("/api/apps/project/status")).json()
                    if job["state"] != "running":
                        break
                    await asyncio.sleep(0.01)
                left = await (await c.get("/api/apps/incoming")).json()
                return status, job if status == 200 and action == "install" else body, [p["id"] for p in left["projects"]]
        return asyncio.run(go())

    def put_incoming(self, port=None):
        self.inbox.mkdir(exist_ok=True)
        (self.inbox / "listem.zip").write_bytes(V1)
        (self.inbox / "listem.json").write_text(json.dumps({"id": "listem", "name": "Listem", "port": port}))

    def test_incoming_project_is_installed_and_leaves_the_list(self):
        self.put_incoming(port=4000)
        status, job, left = self.incoming("install")
        self.assertEqual((status, job["state"], left), (200, "done", []), job)
        self.assertEqual(self.records()["listem"]["port"], 4000)
        self.assertEqual((self.src / "main.txt").read_text(), "bir")
        self.assertEqual(list(self.inbox.iterdir()), [])
        self.put_incoming()
        self.assertEqual(self.incoming("install")[0], 409)

    def test_incoming_project_stays_when_the_install_fails(self):
        self.put_incoming()
        self.broken_steps = {"build"}
        _, job, left = self.incoming("install")
        self.assertEqual((job["state"], left), ("error", ["listem"]))
        self.broken_steps = set()
        self.assertEqual(self.incoming("install")[1]["state"], "done")

    def test_incoming_needs_the_password_and_can_be_deleted(self):
        self.put_incoming()
        for action in ("install", "delete"):
            status, _, left = self.incoming(action, password="yanlis")
            self.assertEqual((status, left), (401, ["listem"]))
        self.assertEqual(self.incoming("delete")[::2], (200, []))
        self.assertEqual(self.incoming("delete")[0], 404)

    def create(self, data=V1, password="dogru", name="Listem"):
        return self.post("/api/apps/project", data, password=password, name=name, port="")

    def records(self):
        f = self.t / "config" / "custom_apps.json"
        return json.loads(f.read_text()) if f.exists() else {}

    def test_create_builds_publishes_and_records(self):
        status, body = self.create()
        self.assertEqual(status, 200, body)
        self.assertEqual((self.first_reply["state"], self.first_reply["id"]), ("running", "listem"))
        rec = self.records()["listem"]
        self.assertTrue(rec["project"] and rec["pubport"] and rec["port"] == 3000)
        self.assertEqual((self.src / "main.txt").read_text(), "bir")
        self.assertIn(f'"127.0.0.1:{rec["hostport"]}:3000"', (self.dir / "docker-compose.yml").read_text())
        self.assertTrue((self.dir / ".env").exists() and (self.dir / "data").is_dir())
        self.assertIn("custom-listem", (self.t / "Caddyfile").read_text())
        [plan] = [p for p in self.C.backup_plan(self.app) if p["id"] == "custom-listem"]
        self.assertEqual(plan["extra"], [self.src])
        self.assertIn(self.dir / "data", plan["paths"])
        self.assertEqual(self.create()[0], 409)

    def test_wrong_password_never_stores_the_upload(self):
        self.assertEqual(self.create(password="yanlis")[0], 401)
        self.assertFalse((self.t / "services").exists())
        self.assertEqual([c for c in self.calls if c[:2] in (["docker", "build"], ["docker", "compose"], ["docker", "tag"])], [])

    def test_failed_first_build_leaves_nothing(self):
        self.broken_steps = {"build"}
        status, body = self.create()
        self.assertEqual(status, 400)
        self.assertIn("adim 3 patladi", body["error"])
        self.assertFalse(self.src.exists() or self.dir.exists() or self.records())

    def test_first_start_that_crashes_is_removed(self):
        self.running = False
        self.assertEqual(self.create()[0], 400)
        self.assertFalse(self.src.exists() or self.dir.exists() or self.records())

    def test_update_replaces_source_and_keeps_data_and_ports(self):
        self.create()
        before = self.records()["listem"]
        (self.dir / "data" / "kayit").write_text("kalsin")
        status, body = self.post("/api/apps/project/listem/update", V2, password="dogru", port="")
        self.assertEqual(status, 200, body)
        self.assertEqual((self.src / "main.txt").read_text(), "iki")
        self.assertEqual((self.dir / "data" / "kayit").read_text(), "kalsin")
        after = self.records()["listem"]
        self.assertEqual((after["pubport"], after["hostport"]), (before["pubport"], before["hostport"]))

    def test_failed_update_keeps_the_old_version(self):
        self.create()
        compose = (self.dir / "docker-compose.yml").read_text()
        for broken in ("build", "start"):
            self.calls.clear()
            self.broken_steps, self.running = ({"build"}, True) if broken == "build" else (set(), False)
            self.assertEqual(self.post("/api/apps/project/listem/update", V2, password="dogru", port="")[0], 400, broken)
            self.assertEqual((self.src / "main.txt").read_text(), "bir", broken)
            self.assertEqual((self.dir / "docker-compose.yml").read_text(), compose)
            self.assertIn("listem", self.records())
        self.assertIn(["docker", "tag", "nextloom-custom-listem:previous", "nextloom-custom-listem:latest"], self.calls)


if __name__ == "__main__":
    unittest.main()
