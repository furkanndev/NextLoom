"""Servis portunu degistirme: Caddyfile islevleri her yerde, panel ucu Linux + aiohttp ister (komutlar sahte)."""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0, str(SERVER))

import svcports as P  # noqa: E402

try:
    import aiohttp  # noqa: F401
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

CADDY = """{
\tadmin off
\tdefault_sni 192.168.1.10
}

# Jellyfin
192.168.1.10:18096, 100.64.0.10:18096 {
\ttls internal {
\t\tprotocols tls1.2 tls1.3
\t}
\treverse_proxy 127.0.0.1:8096
}

# qBittorrent
192.168.1.10:18085 {
\treverse_proxy 127.0.0.1:8085 {
\t\theader_up Host {upstream_hostport}
\t}
}

192.168.1.10:18000 {
\treverse_proxy 127.0.0.1:8765
}

https://10.10.10.1:18000 {
\treverse_proxy 127.0.0.1:8765
}

film.ev {
\treverse_proxy 127.0.0.1:8096
}

# BEGIN nextloom-app paperless-ngx
192.168.1.10:18200 {
\treverse_proxy 127.0.0.1:28200
}
# END nextloom-app paperless-ngx

# BEGIN nextloom-app custom-notlar
192.168.1.10:18400 {
\treverse_proxy 127.0.0.1:28400
}
# END nextloom-app custom-notlar
"""


class Caddyfile(unittest.TestCase):
    def test_reads_the_public_port_of_an_upstream(self):
        self.assertEqual([P.site_port(CADDY, u) for u in (8096, 8085, 8765, 28200, 809, 9999)], [18096, 18085, 18000, 18200, None, None])
        self.assertEqual(P.site_ports(CADDY), {18096, 18085, 18000, 18200, 18400})

    def test_moves_only_the_header_of_that_service(self):
        new = P.move_site(CADDY, 8096, 18096, 9500)
        self.assertEqual(new, CADDY.replace("192.168.1.10:18096, 100.64.0.10:18096 {", "192.168.1.10:9500, 100.64.0.10:9500 {"))
        self.assertEqual(P.move_site(new, 8096, 9500, 18096), CADDY)

    def test_block_with_nested_braces(self):
        self.assertEqual(P.move_site(CADDY, 8085, 18085, 9001), CADDY.replace(":18085 {", ":9001 {"))


class Texts(unittest.TestCase):
    def test_own_address_in_compose(self):
        text = "      - PAPERLESS_URL=https://192.168.1.10:18200\n      - X=https://192.168.1.10:182001\n      - \"127.0.0.1:18200:80\"\n"
        self.assertEqual(P.move_url(text, 18200, 9500), text.replace("10:18200\n", "10:9500\n"))

    def test_monitor_targets(self):
        hosts = {"192.168.1.10"}
        for old, new in (("https://192.168.1.10:18096/web", "https://192.168.1.10:9500/web"), ("192.168.1.10:18096", "192.168.1.10:9500"),
                         ("https://192.168.1.10:180960", None), ("https://192.168.1.99:18096", None), ("https://example.com", None)):
            self.assertEqual(P.move_target(old, hosts, 18096, 9500), new or old)

    def test_compose_ports_include_stopped_services(self):
        text = 'ports:\n  - "127.0.0.1:8086:80"\n  - "445:445"\n  - 6881:6881/udp\n  - "53:53/tcp"\nvolumes:\n  - ./a:/b\n'
        self.assertEqual(P.compose_ports(text), {8086, 445, 6881, 53})

    def test_port_input(self):
        self.assertEqual(P.parse_port(" 9500 "), (9500, ""))
        for bad in ("", "abc", "80", "1023", "32768", "99999", "-5", "9500.5", None, True, "٩٠٠٠", "6000", "6667", "10080"):
            self.assertTrue(P.parse_port(bad)[1], bad)


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class Panel(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(self.t / "data"))
        env.start()
        self.addCleanup(env.stop)
        import app
        import catalog
        import features
        self.app, self.C = app, catalog
        self.data, self.ev = self.t / "data", self.t / "services"
        self.data.mkdir()
        self.paper = self.ev / "apps" / "paperless-ngx" / "docker-compose.yml"
        self.paper.parent.mkdir(parents=True)
        self.paper.write_text("services:\n    environment:\n      - PAPERLESS_URL=https://192.168.1.10:18200\n")
        (self.ev / "docker-compose.yml").write_text('services:\n    ports:\n      - "127.0.0.1:9100:80"\n')
        self.caddy = self.t / "Caddyfile"
        self.caddy.write_text(CADDY)
        (self.data / "apps.json").write_text(json.dumps({"paperless-ngx": {"pubport": 18200, "hostport": 28200}}))
        (self.data / "custom_apps.json").write_text(json.dumps({"notlar": {"id": "notlar", "name": "Şarkı", "pubport": 18400, "hostport": 28400}}))
        self.calls, self.bad_ports, self.broken, self.running, self.during = [], set(), None, "true", None
        self.app_problem, self.waited = "", []
        P.JOB.update(state="idle", step="", name="", port=None)

        async def lan():
            return "192.168.1.10"

        async def sources():
            return ["192.168.1.0/24"]

        async def listening():
            return {9200}

        async def serves(ip, port, timeout=30):
            if self.during:
                await self.during()
            return port not in self.bad_ports

        async def ready(name, port, timeout):
            self.waited.append((name, port))
            return self.app_problem
        self.addCleanup(app.SERVICES.update, {k: dict(v) for k, v in app.SERVICES.items()})
        self.addCleanup(lambda: [app.SERVICES.pop(k, None) for k in ("hlapp-paperless-ngx", "hlapp-custom-notlar")])
        for p in (mock.patch.object(features, "EV", self.ev), mock.patch.object(app, "DATA", self.data), mock.patch.object(features, "sh", self.fake_sh),
                  mock.patch.object(catalog, "APPS_DIR", self.ev / "apps"), mock.patch.object(catalog, "CADDYFILE", self.caddy),
                  mock.patch.object(catalog, "lan_ip", lan), mock.patch.object(catalog, "lan_sources", sources), mock.patch.object(catalog, "listening_ports", listening),
                  mock.patch.object(P, "serves", serves), mock.patch.object(catalog, "wait_ready", ready), mock.patch.object(app, "docker_state", self.fake_state),
                  mock.patch.object(app, "check_password", lambda pw: pw == "dogru")):
            p.start()
            self.addCleanup(p.stop)
        app.FAILS.clear()
        catalog.JOBS.clear()

    async def fake_sh(self, *cmd, sudo=False, **kw):
        argv = list(cmd)
        if argv[:2] == ["docker", "inspect"]:
            return 0, self.running + "\n"
        if argv[0] != "ip":
            self.calls.append(argv)
        if self.broken and self.broken(argv):
            return 1, "bozuk"
        return 0, ""

    async def fake_state(self):
        return [{"Names": n, "State": "running", "Labels": ""} for n in ("jellyfin", "samba", "caddy", "stremio-server", "hlapp-paperless-ngx", "hlapp-custom-notlar")], {}

    def run_client(self, steps, monitors=()):
        async def go():
            webapp = self.app.make_app()
            webapp.on_startup.clear()
            async with TestClient(TestServer(webapp)) as c:
                self.app.MONITORS.items = [dict(m) for m in monitors]
                self.app.SESSIONS["tok"] = time.time() + 3600
                c.session.cookie_jar.update_cookies({"hl_session": "tok"})

                async def post(path, body):
                    r = await c.post(path, json=body, headers={"Origin": f"http://{c.host}:{c.port}"})
                    return r.status, await r.json()

                async def get(path):
                    return await (await c.get(path)).json()
                return await steps(post, get)
        return asyncio.run(go())

    def change(self, name, port, password="dogru", monitors=()):
        async def steps(post, get):
            status, body = await post(f"/api/svcport/{name}", {"password": password, "port": port})
            if status != 200:
                return status, body
            for _ in range(200):
                s = await get("/api/svcport")
                if s["state"] != "running":
                    break
                await asyncio.sleep(0.01)
            cards = {x["name"]: x["port"] for x in await get("/api/services")}
            return status, {**s, "cards": cards, "info": (await get("/api/info"))["ports"]}
        return self.run_client(steps, monitors)

    def ufw(self):
        return [("sil" if "delete" in c else "ekle", int(c[c.index("port") + 1])) for c in self.calls if c[0] == "ufw" and "port" in c]

    def test_cards_say_which_ports_can_move(self):
        async def steps(post, get):
            return {x["name"]: (x["movable"], x["port"]) for x in await get("/api/services")}
        self.assertEqual(self.run_client(steps), {"jellyfin": (True, 18096), "samba": (False, 445), "caddy": (False, 18000), "stremio-server": (False, 8088),
                                                  "hlapp-paperless-ngx": (True, 18200), "hlapp-custom-notlar": (True, 18400)})

    def test_base_service(self):
        mons = [{"id": "a", "name": "J", "type": "http", "target": "https://192.168.1.10:18096"}, {"id": "b", "name": "x", "type": "ping", "target": "1.1.1.1"}]
        status, s = self.change("jellyfin", "9500", monitors=mons)
        self.assertEqual((status, s["state"]), (200, "done"), s)
        self.assertEqual(self.caddy.read_text(), P.move_site(CADDY, 8096, 18096, 9500))
        self.assertEqual((s["cards"]["jellyfin"], s["info"]["jellyfin"]), (9500, 9500))
        self.assertEqual(self.ufw(), [("ekle", 9500), ("sil", 18096)])
        self.assertEqual([m["target"] for m in json.loads((self.data / "monitors.json").read_text())], ["https://192.168.1.10:9500", "1.1.1.1"])
        self.assertFalse([c for c in self.calls if "compose" in c])   # konteynere dokunulmaz

    def test_app_with_its_own_address_is_recreated_with_the_new_one(self):
        _, s = self.change("hlapp-paperless-ngx", 9500)
        self.assertEqual(s["state"], "done", s)
        self.assertIn("PAPERLESS_URL=https://192.168.1.10:9500\n", self.paper.read_text())
        self.assertEqual([c[-1] for c in self.calls if "compose" in c], ["-d"])
        self.assertEqual(self.waited, [("hlapp-paperless-ngx", 28200)])   # "Hazir" demeden once uygulama acilmis olmali
        self.assertEqual(json.loads((self.data / "apps.json").read_text())["paperless-ngx"], {"pubport": 9500, "hostport": 28200})

    def test_stopped_app_is_not_started(self):
        self.running = "false"
        self.change("hlapp-paperless-ngx", 9500)
        self.assertEqual([c[-1] for c in self.calls if "compose" in c], ["--no-start"])
        self.assertEqual((self.waited, P.JOB["state"]), ([], "done"))

    def test_own_project(self):
        _, s = self.change("hlapp-custom-notlar", 9500)
        self.assertEqual((s["state"], s["cards"]["hlapp-custom-notlar"]), ("done", 9500), s)
        rec = json.loads((self.data / "custom_apps.json").read_text(encoding="utf-8"))["notlar"]
        self.assertEqual((rec["pubport"], rec["name"]), (9500, "Şarkı"))

    def assert_untouched(self):
        self.assertEqual(self.caddy.read_text(), CADDY)
        self.assertIn(":18200\n", self.paper.read_text())
        self.assertEqual(json.loads((self.data / "apps.json").read_text())["paperless-ngx"]["pubport"], 18200)

    def test_everything_returns_when_the_new_address_does_not_answer(self):
        self.bad_ports = {9500}
        _, s = self.change("hlapp-paperless-ngx", 9500)
        self.assertEqual(s["state"], "error")
        self.assertIn("eski port geçerli", s["step"])
        self.assert_untouched()
        self.assertEqual(self.ufw(), [("ekle", 9500), ("sil", 9500)])

    def test_everything_returns_when_caddy_rejects_the_file(self):
        self.broken = lambda a: "validate" in a
        _, s = self.change("hlapp-paperless-ngx", 9500)
        self.assertEqual(s["state"], "error")
        self.assert_untouched()
        self.assertEqual(self.ufw(), [("ekle", 9500), ("sil", 9500)])

    def test_everything_returns_when_the_app_does_not_start(self):
        self.broken = lambda a: "compose" in a
        _, s = self.change("hlapp-paperless-ngx", 9500)
        self.assertEqual(s["state"], "error")
        self.assert_untouched()

    def test_everything_returns_when_the_app_does_not_open_at_the_new_address(self):
        self.app_problem = "kapandi"
        _, s = self.change("hlapp-paperless-ngx", 9500)
        self.assertEqual(s["state"], "error")
        self.assert_untouched()
        self.assertEqual([c[-1] for c in self.calls if "compose" in c], ["-d", "-d"])

    def test_refused_requests_change_nothing(self):
        for name, port, want in (("jellyfin", 18096, 400), ("jellyfin", 18085, 409), ("jellyfin", 18000, 409), ("jellyfin", 9200, 409),   # ayni, baska servis, panel, dinlenen
                                 ("jellyfin", 9100, 409), ("jellyfin", 12470, 409), ("jellyfin", 28400, 409),   # durmus servis, Stremio, ic port
                                 ("jellyfin", 80, 400), ("caddy", 9500, 404), ("samba", 9500, 404), ("stremio-server", 9500, 404), ("yok", 9500, 404)):
            self.assertEqual(self.change(name, port)[0], want, (name, port))
        self.assertEqual(self.change("jellyfin", 9500, password="yanlis")[0], 401)
        self.assertEqual(self.calls, [])
        self.assert_untouched()
        self.assertNotEqual(P.JOB["state"], "running")

    def test_other_caddy_edits_wait_for_the_port_change(self):
        seen = []

        async def steps(post, get):
            async def during():
                for path in ("/api/catalog/memos/install", "/api/domains/add", "/api/apps/custom", "/api/svcport/jellyfin"):
                    seen.append((await post(path, {"password": "dogru", "port": 9001}))[0])
            self.during = during
            await post("/api/svcport/jellyfin", {"password": "dogru", "port": 9500})
            while (await get("/api/svcport"))["state"] == "running":
                await asyncio.sleep(0.01)
        self.run_client(steps)
        self.assertEqual(seen, [409] * 4)
        self.assertEqual(P.JOB["state"], "done")

    def test_port_change_waits_for_a_running_install(self):
        self.C.JOBS["memos"] = {"state": "running"}
        self.assertEqual(self.change("jellyfin", 9500)[0], 409)

    def test_wizard_keeps_and_shows_the_chosen_port(self):
        import basestack as B
        self.caddy.write_text(P.move_site(CADDY, 8096, 18096, 9500))
        text = B.caddy_blocks("192.168.1.10", self.caddy.read_text())
        self.assertNotIn(":18096 {", text)
        self.assertEqual(P.site_port(text, 8086), 18086)   # eksik olanlar yine eklenir
        self.assertEqual((B._live_ports()["jellyfin"], B._live_ports()["vaultwarden"]), (9500, 18086))
        asyncio.run(B._firewall())
        ports = {p for _, p in self.ufw()}
        self.assertIn(9500, ports)
        self.assertNotIn(18096, ports)


if __name__ == "__main__":
    unittest.main()
