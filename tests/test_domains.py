"""Yerel alan adlari: metin islevleri her yerde, panel uclari Linux + aiohttp ister (komutlar sahte)."""
import asyncio
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import domains as D  # noqa: E402
import test_svcports as TP  # noqa: E402

IP = "192.168.1.10"
YAML = "dns:\n  port: 53\nfiltering:\n  blocking_ipv4: \"\"\n  rewrites: []\n  safe_fs_patterns:\n    - /opt/x/*\n  rewrites_enabled: true\nschema_version: 35\n"
OWN = "    - domain: kendi.ev\n      answer: 10.0.0.9\n      enabled: true\n    - domain: '*.yildiz.ev'\n      answer: 10.0.0.9\n      enabled: true\n"
FULL = YAML.replace("  rewrites: []\n", "  rewrites:\n" + OWN)


class Text(unittest.TestCase):
    def test_names(self):
        self.assertEqual(D.validate_domain(" Jellyfin.EV. "), ("jellyfin.ev", ""))
        for bad in ("localhost", "a b.ev", "x.ev {", "şarkı.ev", "-a.ev", "a..ev", "192.168.1.10", "x.ev\ny.ev", "", None, 5):
            self.assertTrue(D.validate_domain(bad)[1], bad)
        self.assertEqual([D.suggested(n) for n in ("adguardhome", "jellyfin", "hlapp-paperless-ngx", "hlapp-custom-notlar")],
                         ["adguard", "jellyfin", "paperless-ngx", "notlar"])

    def test_rewrites_are_added_and_removed_exactly(self):
        new, added, clash = D.edit_rewrites(YAML, {"jellyfin.ev": IP}, {})
        self.assertEqual((added, clash), ({"jellyfin.ev"}, set()))
        self.assertIn(f"  rewrites:\n    - domain: jellyfin.ev\n      answer: {IP}\n      enabled: true\n  safe_fs", new)
        self.assertEqual(D.edit_rewrites(new, {}, {"jellyfin.ev": IP})[0], YAML)

    def test_the_users_own_rewrites_stay(self):
        new, added, clash = D.edit_rewrites(FULL, {"jellyfin.ev": IP, "kendi.ev": IP}, {"*.yildiz.ev": IP})
        self.assertEqual((added, clash), ({"jellyfin.ev"}, {"kendi.ev"}))
        self.assertIn("  rewrites:\n" + OWN + "    - domain: jellyfin.ev\n", new)
        self.assertEqual(D.edit_rewrites(FULL, {}, {"jellyfin.ev": IP})[0], FULL)

    def test_the_same_record_made_by_hand_becomes_ours(self):
        by_hand = D.edit_rewrites(FULL, {"jellyfin.home": IP}, {})[0]
        self.assertEqual(D.edit_rewrites(by_hand, {"jellyfin.home": IP}, {"jellyfin.ev": IP}), (by_hand, {"jellyfin.home"}, set()))

    def test_unknown_files_are_refused(self):
        for text in ("", "a: 1\n", YAML + "x:\n  rewrites: []\n", FULL.replace("    - domain: kendi", "    # not\n    - domain: kendi")):
            self.assertIsNone(D.edit_rewrites(text, {"a.ev": IP}, {}))

    def test_special_proxy_lines_come_along(self):
        self.assertIn("header_up Host {upstream_hostport}", D.service_body(TP.CADDY, 8085))
        self.assertNotIn("header_up", D.service_body(TP.CADDY, 8096))

    def test_our_blocks_are_replaced_and_the_rest_is_kept(self):
        b = D.block("ab12", "film2.ev", D.port_body(8096))
        text = D.with_domains(TP.CADDY, [b])
        self.assertEqual(D.with_domains(text, [b]), text)
        self.assertEqual(D.with_domains(text, []).rstrip(), TP.CADDY.rstrip())
        moved = text + "\n# BEGIN nextloom-app x\n1.1.1.1:1 {\n}\n# END nextloom-app x\n"   # sonradan eklenen uygulama: sira degisti diye yeniden yazilmaz
        self.assertEqual(D.with_domains(moved, [b]), moved)

    def test_ports_and_own_address(self):
        self.assertEqual(D.web_ports("{\n\tauto_https disable_redirects\n}\n"), {443})
        self.assertEqual(D.web_ports(TP.CADDY), {80, 443})
        self.assertTrue(D.own_address("- PAPERLESS_URL=https://192.168.1.10:18200\n", 18200))
        self.assertFalse(D.own_address("- X=https://192.168.1.10:182001\n", 18200))


@unittest.skipUnless(TP.aiohttp and sys.platform.startswith("linux"), "aiohttp + Linux gerekir")
class Panel(TP.Panel):
    """test_svcports'un sahte sunucusu; AdGuard dosyasi ve durumu eklenir."""

    def setUp(self):
        super().setUp()
        self.conf = self.ev / "adguard-conf" / "AdGuardHome.yaml"
        self.conf.parent.mkdir()
        self.conf.write_text(FULL)
        self.adguard, self.name_ok, self.dns_ok, self.caddy_caps = "true", True, True, 'null|null'
        D.JOB.update(state="idle", step="", warning="")

        async def answers(ip, domain, timeout=30):
            return self.name_ok
        start = Path(self.t / "port_start")
        start.write_text("1024\n")
        for p in (mock.patch.object(D, "answers", answers), mock.patch.object(D, "PORT_START", start),
                  mock.patch.object(D, "resolve", lambda name, *a: bytes(map(int, IP.split("."))) if self.dns_ok else b"")):
            p.start()
            self.addCleanup(p.stop)

    async def fake_sh(self, *cmd, sudo=False, stdin=None, **kw):
        argv = list(cmd)
        if argv[:2] == ["docker", "inspect"] and argv[-1] == "adguardhome":
            return (0, self.adguard) if self.adguard else (1, "yok")
        if argv[:2] == ["docker", "inspect"] and argv[-1] == "caddy":
            return 0, self.caddy_caps
        if argv[0] == "cat":
            return 0, self.conf.read_text()
        if argv[0] == "tee":
            self.calls.append(argv)
            if argv[1].startswith("/etc/"):
                return 0, stdin
            Path(argv[1]).write_text(stdin)
            return 0, stdin
        if argv[0] == "mv":
            shutil.move(argv[2], argv[3])
        return await super().fake_sh(*cmd, sudo=sudo, **kw)

    async def fake_state(self):
        ps, st = await super().fake_state()
        return ps + [{"Names": "adguardhome", "State": "running", "Labels": ""}], st

    def go(self, *requests):
        async def steps(post, get):
            out = []
            for path, body in requests:
                status, answer = await post("/api/domains/" + path, {"password": "dogru", **body})
                for _ in range(300):
                    s = await get("/api/domains")
                    if s["job"]["state"] != "running":
                        break
                    await asyncio.sleep(0.01)
                out.append((status, answer, s))
            self.cards = {x["name"]: x.get("domain") for x in await get("/api/services")}
            return out
        return self.run_client(steps)

    def dockers(self):
        return [c[1] for c in self.calls if c[0] == "docker" and c[-1] == "adguardhome"]

    def test_services_and_apps_at_once(self):
        [(status, _, s)] = self.go(("add", {"items": [{"service": "jellyfin", "domain": "jellyfin.ev"}, {"service": "hlapp-paperless-ngx", "domain": "belge.ev"},
                                                       {"service": "hlapp-custom-notlar", "domain": "notlar.ev"}]}))
        self.assertEqual((status, s["job"]["state"], s["job"]["warning"]), (200, "done", ""), s)
        text = self.caddy.read_text()
        self.assertTrue(text.startswith(TP.CADDY.rstrip()))
        self.assertIn("\njellyfin.ev {\n", text)
        self.assertIn("reverse_proxy 127.0.0.1:28400\n}\n# END nextloom-domain", text)
        self.assertIn("\tredir https://192.168.1.10:18200{uri}\n", text)   # kendi adresini tutan uygulama
        self.assertEqual(self.conf.read_text().count(f"answer: {IP}\n"), 3)
        self.assertIn(OWN, self.conf.read_text())
        self.assertEqual(self.dockers(), ["stop", "start"])   # uc ad icin DNS bir kez kesilir
        self.assertEqual([c for c in self.calls if "restart" in c], [["docker", "restart", "caddy"]])
        self.assertEqual((self.cards["jellyfin"], self.cards["samba"]), ("jellyfin.ev", ""))
        self.assertEqual({x["name"]: x["redirect"] for x in s["services"]}, {"jellyfin": False, "hlapp-paperless-ngx": True, "hlapp-custom-notlar": False})

    def test_new_name_replaces_the_old_one_and_delete_leaves_nothing(self):
        out = self.go(("add", {"items": [{"service": "jellyfin", "domain": "jellyfin.ev"}]}), ("add", {"items": [{"service": "jellyfin", "domain": "medya.ev"}]}))
        self.assertEqual([d["domain"] for d in out[-1][2]["domains"]], ["medya.ev"])
        self.assertNotIn("jellyfin.ev", self.caddy.read_text() + self.conf.read_text())
        out = self.go(("delete", {"id": out[-1][2]["domains"][0]["id"]}))
        self.assertEqual((out[0][2]["job"]["state"], out[0][2]["domains"]), ("done", []))
        self.assertEqual(self.caddy.read_text().rstrip(), TP.CADDY.rstrip())
        self.assertEqual(self.conf.read_text(), FULL)

    def test_a_manual_record_is_edited_in_place(self):
        J = {"service": "jellyfin", "domain": "jellyfin.ev"}
        out = self.go(("add", {"items": [J, {"port": 3005, "domain": "notum.ev", "label": "a"}]}))
        old = next(d["id"] for d in out[0][2]["domains"] if "port" in d)
        out = self.go(("add", {"items": [{"port": 3006, "domain": "notum.ev", "label": "b", "replace": old}]}))   # ad ayni, port degisti
        self.assertEqual([(d["domain"], d.get("port"), d["label"], d["dns"]) for d in out[0][2]["domains"]], [("jellyfin.ev", None, "", True), ("notum.ev", 3006, "b", True)])
        self.assertIn("reverse_proxy 127.0.0.1:3006", self.caddy.read_text())
        self.assertNotIn(":3005", self.caddy.read_text())
        self.assertEqual(self.conf.read_text().count("domain: notum.ev"), 1)
        self.assertEqual(self.go(("add", {"items": [{"port": 1, "domain": "x.ev", "replace": "yok"}]}))[0][0], 404)
        self.go(("delete", {"id": out[0][2]["domains"][1]["id"]}))
        self.assertNotIn("notum.ev", self.caddy.read_text() + self.conf.read_text())

    def test_all_endings_change_at_once(self):
        out = self.go(("add", {"items": [{"service": "jellyfin", "domain": "jellyfin.ev"}, {"service": "hlapp-custom-notlar", "domain": "notlar.ev"}, {"port": 3005, "domain": "x.ev"}]}))
        manual = next(d["id"] for d in out[0][2]["domains"] if "port" in d)
        self.calls.clear()
        out = self.go(("add", {"items": [{"service": "jellyfin", "domain": "jellyfin.home"}, {"service": "hlapp-custom-notlar", "domain": "notlar.home"}, {"port": 3005, "domain": "x.home", "replace": manual}]}))
        self.assertEqual([d["domain"] for d in out[0][2]["domains"]], ["jellyfin.home", "notlar.home", "x.home"])
        self.assertNotRegex(self.caddy.read_text() + self.conf.read_text(), r"(?:jellyfin|notlar|x)\.ev")
        self.assertEqual((self.dockers(), len([c for c in self.calls if "restart" in c])), (["stop", "start"], 1))   # tek kesinti

    def test_refused(self):
        J = {"service": "jellyfin", "domain": "jellyfin.ev"}
        for body, want in (({**J, "password": "yanlis"}, 401), ({**J, "domain": "x"}, 400), ({**J, "service": "samba"}, 404), ({"domain": "a.ev", "port": 0}, 400),
                           ({"items": [J, {"service": "hlapp-custom-notlar", "domain": "jellyfin.ev"}]}, 409), ({"items": "x"}, 400), ({**J, "domain": "a.local"}, 400)):
            with mock.patch.object(D.shutil, "which", lambda *_: None):
                self.assertEqual(self.go(("add", body))[0][0], want, body)
        self.assertEqual(self.calls, [])

    def test_caddy_problem_changes_nothing(self):
        self.name_ok = False
        [(_, _, s)] = self.go(("add", {"service": "jellyfin", "domain": "jellyfin.ev"}))
        self.assertEqual((s["job"]["state"], s["domains"]), ("error", []))
        self.assertEqual(self.caddy.read_text(), TP.CADDY)
        self.assertEqual((self.conf.read_text(), self.dockers()), (FULL, []))

    def test_dns_problem_restores_adguard_and_warns(self):
        self.dns_ok = False
        with mock.patch.object(D.asyncio, "sleep", mock.AsyncMock()):
            [(_, _, s)] = self.go(("add", {"service": "jellyfin", "domain": "jellyfin.ev"}))
        self.assertIn("eski ayarına dönüldü", s["job"]["warning"])
        self.assertEqual((self.conf.read_text(), self.dockers()), (FULL, ["stop", "start", "stop", "start"]))
        self.assertFalse(s["domains"][0]["dns"])

    def test_without_adguard_the_user_is_told(self):
        self.adguard = ""
        [(_, _, s)] = self.go(("add", {"service": "jellyfin", "domain": "jellyfin.ev"}))
        self.assertEqual(s["job"]["state"], "done")
        self.assertIn("kurulu değil", s["job"]["warning"])
        self.assertIn("jellyfin.ev {", self.caddy.read_text())

    def test_low_port_permission_only_when_caddy_lacks_it(self):
        for caps, want in (('null|null', False), ('["ALL"]|null', True), ('["ALL"]|["NET_BIND_SERVICE"]', False)):
            self.calls.clear()
            self.caddy_caps = caps
            asyncio.run(D.allow_low_ports("{\n\tauto_https disable_redirects\n}\n"))
            self.assertEqual(["sysctl", "-w", "net.ipv4.ip_unprivileged_port_start=443"] in self.calls, want, caps)

    def test_taken_port_is_refused(self):
        self.caddy.write_text(TP.CADDY.replace("film.ev {", "192.168.1.10:9 {"))

        async def listening():
            return {443}
        with mock.patch.object(self.C, "listening_ports", listening):
            [(_, _, s)] = self.go(("add", {"service": "jellyfin", "domain": "jellyfin.ev"}))
        self.assertIn("443", s["job"]["step"])
        self.assertFalse([c for c in self.calls if "restart" in c])

    def test_port_change_and_removal_reach_the_names(self):
        self.go(("add", {"items": [{"service": "hlapp-paperless-ngx", "domain": "belge.ev"}, {"service": "hlapp-custom-notlar", "domain": "notlar.ev"}]}))
        self.change("hlapp-paperless-ngx", 9500)
        self.assertIn("redir https://192.168.1.10:9500{uri}", self.caddy.read_text())

        async def steps(post, get):
            return await post("/api/apps/custom/notlar/remove", {"password": "dogru"})
        (self.data / "custom_apps.json").write_text(json.dumps({"notlar": {"id": "notlar", "dir": str(self.t / "yok"), "pubport": 18400, "hostport": 28400}}))
        self.assertEqual(self.run_client(steps)[0], 200)
        self.assertNotIn("notlar.ev", self.caddy.read_text() + self.conf.read_text())
        self.assertIn("belge.ev", self.caddy.read_text())


# miras alinan port testleri burada yeniden kosmasin
for _n in [n for n in dir(TP.Panel) if n.startswith("test_")]:
    if _n not in vars(Panel):
        setattr(Panel, _n, None)
del _n


if __name__ == "__main__":
    unittest.main()
