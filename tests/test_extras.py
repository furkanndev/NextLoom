"""Salt okunur kullanici, olay gunlugu aramasi, ayar surumleri, nasil duzeltilir, kurtarma belgesi, bildirim
kanallari, MCP, demo modu, Homepage ice aktarma ve widget ekleri."""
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import confver  # noqa: E402
import drdoc  # noqa: E402
import fixes  # noqa: E402
import homepage_import as HP  # noqa: E402
import mcp  # noqa: E402
import notify  # noqa: E402
import widgets as W  # noqa: E402

try:
    import aiohttp  # noqa: F401
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

ROOT = Path(__file__).resolve().parents[1]

HOMEPAGE = """
# yorum
- Medya:
    - Jellyfin:
        icon: jellyfin.png
        href: http://192.168.1.10:8096
        description: "Filmler"
        widget:
          type: jellyfin
          url: http://ic-adres:8096
    - Gizli:
        href: "{{HOMEPAGE_VAR_URL}}"
- Ağ:
    - AdGuard:
        href: http://192.168.1.10:8080
        siteMonitor: http://192.168.1.10:3000   # izleme adresi
    - Bos grup ogesi:
        description: adresi yok
"""


class Pure(unittest.TestCase):
    def test_homepage_parse(self):
        got = HP.parse(HOMEPAGE)
        self.assertEqual([(x["group"], x["name"], x["url"], x["ok"]) for x in got], [
            ("Medya", "Jellyfin", "http://192.168.1.10:8096", True),
            ("Medya", "Gizli", "{{HOMEPAGE_VAR_URL}}", False),
            ("Ağ", "AdGuard", "http://192.168.1.10:3000", True)])
        self.assertEqual(got[0]["description"], "Filmler")
        self.assertEqual(HP.parse("rastgele: metin\n- x\n"), [])

    def test_confver_redacts_and_diffs(self):
        old = json.dumps({"notify": {"kind": "telegram", "token": "gizli123", "chat": "42"}, "retention": 7}).encode()
        new = json.dumps({"notify": {"kind": "ntfy", "token": "gizli456", "chat": "42"}, "retention": 9}).encode()
        d = "\n".join(confver.diff(old, new, "a", "b"))
        self.assertNotIn("gizli", d)
        self.assertIn('-  "kind": "telegram"', d)
        self.assertIn('+ "retention": 9', d)
        self.assertEqual(confver.redact({"smtp_pass": "x", "port": 25, "list": [{"api_key": "k"}]}),
                         {"smtp_pass": confver.MASK, "port": 25, "list": [{"api_key": confver.MASK}]})

    def test_confver_store_keeps_changes_only(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        st = confver.Store(t)
        f = t / "monitors.json"
        f.write_text("[1]")
        self.assertTrue(st.snap("monitors.json"))
        self.assertIsNone(st.snap("monitors.json"))          # degismedi: yeni surum yok
        f.write_text("[1, 2]")
        time.sleep(0.002)
        vid = st.snap("monitors.json")
        self.assertEqual(st.versions("monitors.json")[0], vid)
        self.assertEqual(st.read("monitors.json", vid), b"[1, 2]")
        self.assertIsNone(st.read("../auth.json", vid))       # listede olmayan dosya okunmaz
        self.assertIsNone(st.read("monitors.json", "../x"))
        with mock.patch.object(confver, "KEEP", 2):
            for i in range(4):
                f.write_text(f"[{i}]")
                time.sleep(0.002)
                st.snap("monitors.json")
            self.assertEqual(len(st.versions("monitors.json")), 2)

    def test_every_alert_fix_key_exists(self):
        src = (ROOT / "server" / "features.py").read_text(encoding="utf-8")
        import re
        keys = set(re.findall(r'add\([^\n]*, "([a-z_]+)"\)\n', src))
        self.assertGreaterEqual(len(keys), 15)
        self.assertEqual(keys - set(fixes.FIXES), set())
        for k, steps in fixes.FIXES.items():
            self.assertTrue(steps, k)
            for tr_, en in steps:
                self.assertTrue(tr_ and en, k)

    def test_drdoc_escapes_and_has_no_secrets(self):
        d = {"host": "<b>ev</b>", "version": "1.7.2", "now": 0, "ip": "192.168.1.5", "panel_url": "https://192.168.1.5:18000", "user": "kullanici",
             "layout": {"root": "/home/f/nextloom", "backups": "/home/f/nextloom/backups", "photos": "/depo/photos", "downloads": "/d"},
             "disks": [["sda", "1T", "ext4", "/depo", "abcd-1234"]], "containers": [["jellyfin", "running", "jf:1", ""]],
             "domains": [["film.ev", "jellyfin"]], "monitors": [], "notify": "ntfy",
             "backup": {"auto": True, "auto_hour": 4, "count": 2, "latest": "nextloom-20261230-040000.tar.gz", "encrypted": True}}
        html = drdoc.render(d)
        self.assertNotIn("<b>ev</b>", html)
        self.assertIn("&lt;b&gt;ev&lt;/b&gt;", html)
        self.assertIn("abcd-1234", html)
        self.assertIn("nextloom-20261230-040000.tar.gz", html)
        self.assertNotIn("<script", html)
        rows = drdoc.lsblk_rows(json.dumps({"blockdevices": [
            {"name": "sda", "size": "1T", "type": "disk", "children": [{"name": "sda1", "size": "1T", "fstype": "ext4", "mountpoints": ["/depo"], "uuid": "u1", "type": "part"}]},
            {"name": "loop0", "type": "loop"}]}))
        self.assertEqual(rows, [["sda", "1T", "", "", ""], ["  sda1", "1T", "ext4", "/depo", "u1"]])
        self.assertEqual(drdoc.lsblk_rows("bozuk"), [])

    def test_notify_channel_checks(self):
        self.assertTrue(notify.hook_ok("discord", "https://discord.com/api/webhooks/1/abc"))
        self.assertFalse(notify.hook_ok("discord", "http://discord.com/api/webhooks/1/abc"))
        self.assertFalse(notify.hook_ok("discord", "https://evil.example/api/webhooks/1/abc"))
        self.assertFalse(notify.hook_ok("slack", "https://discord.com/api/webhooks/1/abc"))
        self.assertTrue(notify.hook_ok("slack", "https://hooks.slack.com/services/T/B/X"))
        ok = {"smtp_host": "smtp.ornek.com", "smtp_port": 587, "smtp_tls": "starttls", "mail_from": "a@ornek.com", "mail_to": "b@ornek.com"}
        self.assertIsNone(notify.email_cfg_error(ok))
        self.assertTrue(notify.email_cfg_error({**ok, "mail_to": "b@ornek.com\r\nBcc: x@y.z"}))
        self.assertTrue(notify.email_cfg_error({**ok, "smtp_tls": "none"}))
        self.assertTrue(notify.email_cfg_error({**ok, "smtp_host": "a b"}))

    def test_mcp_protocol(self):
        async def status(_):
            return {"cpu": 3}

        async def boom(_):
            raise RuntimeError("x")
        tools = {n: status for n in mcp.TOOL_NAMES}
        tools["get_alerts"] = boom

        def call(msg):
            return asyncio.run(mcp.handle(msg, tools))
        init = call({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
        self.assertEqual(init["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(call({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "1999"}})["result"]["protocolVersion"], mcp.PROTOCOL)
        self.assertIsNone(call({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        names = [t["name"] for t in call({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]]
        self.assertEqual(set(names), mcp.TOOL_NAMES)
        res = call({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_status", "arguments": {}}})["result"]
        self.assertEqual(json.loads(res["content"][0]["text"]), {"cpu": 3})
        self.assertTrue(call({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_alerts"}})["result"]["isError"])
        self.assertEqual(call({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "stop_service"}})["error"]["code"], -32602)
        self.assertEqual(call({"jsonrpc": "2.0", "id": 6, "method": "nope"})["error"]["code"], -32601)
        self.assertEqual(call({"id": 7, "method": "ping"})["error"]["code"], -32600)

    def test_new_widget_parsers_and_history(self):
        v = lambda items: {i["k"]: i["v"] for i in items}  # noqa: E731
        self.assertEqual(v(W.parse_mealie({"totalRecipes": 40, "totalCategories": 5})), {"Tarif": 40, "Kategori": 5})
        self.assertEqual(v(W.parse_audiobookshelf([("book", {"totalItems": 10, "totalDuration": 7200}), ("podcast", {"totalItems": 3, "totalDuration": 3600})])),
                         {"Kitap": 10, "Podcast": 3, "Süre (saat)": 3})
        self.assertNotIn("Podcast", v(W.parse_audiobookshelf([("book", {"totalItems": 1})])))
        self.assertEqual(v(W.parse_grocy([{}, {}], {"due_products": [1], "overdue_products": [1], "expired_products": [1, 2], "missing_products": []})),
                         {"Stokta": 2, "Tarihi yaklaşan": 1, "Süresi geçmiş": 3, "Eksik": 0})
        with self.assertRaises(W.BadReply):
            W.parse_grocy({}, {})
        for k in ("mealie", "audiobookshelf", "grocy"):
            self.assertIn(k, W.LABELS)
            self.assertEqual(W.kind_of("hlapp-" + k), k)
        h = {}
        W.remember(h, "x", [W.item("a", "a", 1)], 100)
        W.remember(h, "x", [W.item("a", "a", 2)], 110)       # 30 sn dolmadi: alinmaz
        W.remember(h, "x", [W.item("a", "a", 3)], 140)
        W.remember(h, "x", [W.item("a", "a", "metin")], 200)  # sayi degil
        self.assertEqual([b for _, b in h["x"]], [1, 3])

    def test_demo_widgets_shape(self):
        import demo
        d = demo.widgets(1000)
        self.assertTrue(all(x["kind"] for x in d.values()))
        self.assertTrue(all(len(x["hist"]) >= 3 for x in d.values()))
        self.assertFalse(demo.enabled({}))
        self.assertTrue(demo.enabled({"HLP_DEMO": "1"}))
        self.assertEqual(demo.password({}), "demo")


@unittest.skipIf(aiohttp is None or sys.platform == "win32", "aiohttp ve Linux gerekir")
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
        for f in ("viewer.json", "mcp_token.txt", "audit.log", "audit.log.1", "monitors.json"):
            (app.DATA / f).unlink(missing_ok=True)
        app.FAILS.clear()
        app.SESSIONS.clear()
        app.SESSION_META.clear()

    def run_client(self, body):
        async def state():
            return [{"Names": "jellyfin", "State": "running", "Image": "jf"}], {}

        async def go():
            with mock.patch.object(self.app, "docker_state", state), mock.patch.object(self.app, "docker_ps", lambda: state_ps()), \
                    mock.patch.object(self.app, "check_password", lambda pw: pw == "panel-parolasi"), \
                    mock.patch.object(self.app, "auth_configured", lambda: True):
                async with TestClient(TestServer(self.app.make_app())) as c:
                    return await body(c, {"Origin": f"http://{c.host}:{c.port}"})

        async def state_ps():
            return (await state())[0]
        return asyncio.run(go())

    def owner(self, c):
        self.app.SESSIONS["sahip"] = time.time() + 600
        self.app.SESSION_META["sahip"] = {"ip": "x", "ua": "", "t": 0, "seen": 0, "role": "owner"}
        c.session.cookie_jar.update_cookies({"hl_session": "sahip"})

    def test_viewer_login_is_read_only(self):
        async def body(c, origin):
            o = {}
            self.owner(c)
            o["set_same"] = (await c.post("/api/settings/viewer", json={"password": "panel-parolasi", "new": "panel-parolasi"}, headers=origin)).status
            o["set"] = await (await c.post("/api/settings/viewer", json={"password": "panel-parolasi", "new": "izleyici-parola"}, headers=origin)).json()
            o["owner_pw_same"] = (await c.post("/api/settings/panel-password", json={"current": "panel-parolasi", "new": "izleyici-parola"}, headers=origin)).status
            c.session.cookie_jar.clear()
            o["login"] = await (await c.post("/api/login", json={"password": "izleyici-parola"}, headers=origin)).json()
            if o["login"].get("role") != "viewer":
                return o
            tok = next(t for t, m in self.app.SESSION_META.items() if m.get("role") == "viewer")
            c.session.cookie_jar.update_cookies({"hl_session": tok})
            o["me"] = await (await c.get("/api/me")).json()
            o["services"] = (await c.get("/api/services")).status
            o["widgets"] = (await c.get("/api/widgets")).status
            o["widget_cfg"] = (await c.get("/api/widgets/jellyfin")).status
            o["files"] = (await c.get("/api/files")).status
            o["audit"] = (await c.get("/api/audit")).status
            o["settings"] = (await c.get("/api/settings/info")).status
            o["logs"] = (await c.get("/api/services/jellyfin/logs")).status
            o["action"] = await (await c.post("/api/services/jellyfin/restart", json={}, headers=origin)).json()
            o["ws"] = (await c.get("/ws/terminal")).status
            o["logout"] = (await c.post("/api/logout", headers=origin)).status
            self.owner(c)
            o["remove"] = await (await c.post("/api/settings/viewer", json={"password": "panel-parolasi", "remove": True}, headers=origin)).json()
            return o
        o = self.run_client(body)
        self.assertEqual(o["login"], {"ok": True, "role": "viewer"}, o)
        self.assertEqual(o["set_same"], 400)
        self.assertTrue(o["set"]["ok"])
        self.assertEqual(o["owner_pw_same"], 400)
        self.assertEqual(o["login"], {"ok": True, "role": "viewer"})
        self.assertEqual(o["me"]["role"], "viewer")
        self.assertEqual(o["services"], 200)
        self.assertEqual(o["widgets"], 200)
        for k in ("widget_cfg", "files", "audit", "settings", "logs", "ws"):
            self.assertEqual(o[k], 403, k)
        self.assertEqual(o["action"]["error"], "readonly")
        self.assertEqual(o["logout"], 200)
        self.assertTrue(o["remove"]["ok"])
        self.assertFalse((self.app.DATA / "viewer.json").exists())
        self.assertFalse(any(m.get("role") == "viewer" for m in self.app.SESSION_META.values()))

    def test_audit_search_and_mcp(self):
        lines = [{"t": 100, "ip": "1.1.1.1", "action": "servis.restart", "detail": "jellyfin"},
                 {"t": 200, "ip": "2.2.2.2", "action": "yedek.al", "detail": "gece"},
                 {"t": 300, "ip": "3.3.3.3", "action": "servis.stop", "detail": "qbittorrent"}]
        (self.app.DATA / "audit.log.1").write_text(json.dumps(lines[0]) + "\n")
        (self.app.DATA / "audit.log").write_text("".join(json.dumps(x) + "\n" for x in lines[1:]))

        async def body(c, origin):
            o = {}
            self.owner(c)
            o["all"] = await (await c.get("/api/audit")).json()
            o["cat"] = await (await c.get("/api/audit?cat=servis")).json()
            o["q"] = await (await c.get("/api/audit?q=JELLY")).json()
            o["since"] = await (await c.get("/api/audit?since=150")).json()
            o["mcp_off"] = (await c.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})).status
            st = await (await c.post("/api/mcp/settings", json={"password": "panel-parolasi", "action": "enable"}, headers=origin)).json()
            c.session.cookie_jar.clear()
            o["mcp_bad"] = (await c.post("/api/mcp", json={}, headers={"Authorization": "Bearer yanlis"})).status
            auth = {"Authorization": "Bearer " + st["token"]}
            o["init"] = await (await c.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, headers=auth)).json()
            o["note"] = (await c.post("/api/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=auth)).status
            o["svc"] = await (await c.post("/api/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_services"}}, headers=auth)).json()
            o["act"] = await (await c.post("/api/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "recent_activity", "arguments": {"limit": 1}}}, headers=auth)).json()
            o["get"] = (await c.get("/api/mcp", headers=auth)).status
            return o
        o = self.run_client(body)
        self.assertEqual([x["action"] for x in o["all"]][:2], ["servis.stop", "yedek.al"])    # en yeni basta
        self.assertEqual([x["detail"] for x in o["cat"]], ["qbittorrent", "jellyfin"])        # arsiv dosyasi da aranir
        self.assertEqual([x["detail"] for x in o["q"]], ["jellyfin"])
        self.assertEqual(len([x for x in o["since"] if x["t"] < 150]), 0)
        self.assertEqual(o["mcp_off"], 404)
        self.assertEqual(o["mcp_bad"], 401)
        self.assertEqual(o["init"]["result"]["serverInfo"]["name"], "nextloom")
        self.assertEqual(o["note"], 202)
        self.assertEqual(json.loads(o["svc"]["result"]["content"][0]["text"])[0]["name"], "jellyfin")
        self.assertEqual(len(json.loads(o["act"]["result"]["content"][0]["text"])), 1)
        self.assertEqual(o["get"], 405)
        self.assertEqual(oct((self.app.DATA / "mcp_token.txt").stat().st_mode & 0o777), "0o600")

    def test_confver_restore_and_homepage_import(self):
        async def body(c, origin):
            o = {}
            self.owner(c)
            mon = self.app.MONITORS
            mon.items = [{"id": "a", "name": "eski", "type": "ping", "target": "1.1.1.1"}]
            mon.save()
            await asyncio.sleep(0.05)
            o["vid"] = self.app.CONFVER.snap("monitors.json") or self.app.CONFVER.versions("monitors.json")[0]   # arka plan dongusu ayni dosyayi onceden saklamis olabilir
            o["preview"] = await (await c.post("/api/monitors/import-homepage", json={"text": HOMEPAGE}, headers=origin)).json()
            o["apply"] = await (await c.post("/api/monitors/import-homepage", json={"text": HOMEPAGE, "apply": True, "pick": [0, 1, 2, 99]}, headers=origin)).json()
            o["after_import"] = [m["target"] for m in mon.items]
            self.app.CONFVER.snap("monitors.json")
            lst = await (await c.get("/api/confver")).json()
            f = next(x for x in lst if x["file"] == "monitors.json")
            first = o["vid"]
            o["listed"] = first in f["ids"]
            o["show"] = await (await c.get(f"/api/confver/monitors.json/{first}")).json()
            o["bad_id"] = (await c.get("/api/confver/auth.json/1234567890123")).status
            o["restore_badpw"] = (await c.post("/api/confver/restore", json={"password": "x", "file": "monitors.json", "id": first}, headers=origin)).status
            o["restore"] = await (await c.post("/api/confver/restore", json={"password": "panel-parolasi", "file": "monitors.json", "id": first}, headers=origin)).json()
            o["after_restore"] = [m["target"] for m in mon.items]
            o["dr"] = await (await c.get("/api/dr")).text()
            return o
        o = self.run_client(body)
        self.assertEqual(o["preview"]["room"], 29)
        self.assertEqual(o["apply"]["added"], 2)                      # sablonlu adres atlandi
        self.assertEqual(o["after_import"], ["1.1.1.1", "http://192.168.1.10:8096", "http://192.168.1.10:3000"])
        self.assertTrue(o["listed"])
        self.assertTrue(any(ln.startswith("+") and "8096" in ln for ln in o["show"]["diff"]))
        self.assertEqual(o["bad_id"], 404)
        self.assertEqual(o["restore_badpw"], 401)
        self.assertTrue(o["restore"]["ok"])
        self.assertEqual(o["after_restore"], ["1.1.1.1"])
        self.assertIn("felaket kurtarma belgesi", o["dr"])
        self.assertIn("jellyfin", o["dr"])


@unittest.skipIf(sys.platform == "win32", "Linux gerekir")
class Demo(unittest.TestCase):
    def test_demo_refuses_without_data_dir_and_is_read_only(self):
        import demo

        class Core:
            DATA = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, Core.DATA, True)
        with mock.patch.dict(os.environ, {"HLP_DEMO": "1"}, clear=False):
            os.environ.pop("HLP_DATA", None)
            with self.assertRaises(SystemExit):
                demo.apply(Core)
        with mock.patch.dict(os.environ, {"HLP_DEMO": "1", "HLP_DATA": str(Core.DATA), "HLP_DEMO_PASSWORD": "goster"}):
            demo.apply(Core)
        self.assertFalse(Core.check_password("goster"))
        self.assertTrue(Core.check_viewer("goster"))
        self.assertFalse(Core.check_viewer("demo"))
        ps, _ = asyncio.run(Core.docker_state())
        self.assertTrue(any(p["Names"] == "jellyfin" for p in ps))


if __name__ == "__main__":
    unittest.main()
