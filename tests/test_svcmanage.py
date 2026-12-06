"""Servis kaldirma / geri kurma / sifirlama uclari (gercek aiohttp uygulamasi, komutlar sahte). Linux + aiohttp ister."""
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

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class SvcManage(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        env = mock.patch.dict(os.environ, HLP_DATA=str(self.t / "data"))
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(shutil.rmtree, self.t, True)
        import app
        import features
        import svcmanage
        self.app, self.F, self.S = app, features, svcmanage
        self.ev = self.t / "services"
        for dirs in svcmanage.DATA_DIRS.values():
            for d in dirs:
                (self.ev / d).mkdir(parents=True)
        (self.ev / "jellyfin-config" / "ayar.txt").write_text("x")
        (self.ev / "docker-compose.yml").write_text("services:\n")
        self.containers = {n: str(self.ev) for n in (*svcmanage.DATA_DIRS, "caddy")}
        self.calls, self.fail, self.setups = [], "", []
        (self.t / "data").mkdir()
        self.data = self.t / "data"
        for p in (mock.patch.object(features, "EV", self.ev), mock.patch.object(app, "DATA", self.data),
                  mock.patch.object(features, "sh", self.fake_sh), mock.patch.object(svcmanage, "old_root", lambda: self.t / "old"),
                  mock.patch.object(svcmanage, "adguard_setup", self.fake_setup),
                  mock.patch.object(app, "docker_state", self.fake_state), mock.patch.object(app, "check_password", lambda pw: pw == "dogru")):
            p.start()
            self.addCleanup(p.stop)
        app.FAILS.clear()

    async def fake_sh(self, *cmd, sudo=False, **kw):
        argv = list(cmd)
        if argv[:2] == ["docker", "inspect"]:
            name = argv[-1]
            if name not in self.containers:
                return 1, ""
            return 0, f"services\x1f{self.containers[name]}\n"
        self.calls.append(argv)
        if self.fail and self.fail in argv:
            return 1, "bozuk"
        if argv[0] == "mv":
            shutil.move(argv[-2], argv[-1])
        elif argv[0] == "install":
            Path(argv[-1]).mkdir()
        elif argv[:2] == ["docker", "compose"] and "rm" in argv:
            self.containers.pop(argv[-1], None)
        elif argv[:2] == ["docker", "compose"] and "up" in argv:
            self.containers[argv[-1]] = str(self.ev)
        return 0, ""

    async def fake_state(self):
        return [{"Names": n, "State": "running", "Status": "Up", "Image": "x", "Ports": "",
                 "Labels": f"com.docker.compose.project.working_dir={wd},a=b"} for n, wd in self.containers.items()], {}

    async def fake_setup(self, user, password):
        self.setups.append((user, password))
        return ""

    def call(self, name, op, body=None):
        async def go():
            webapp = self.app.make_app()
            webapp.on_startup.clear()
            async with TestClient(TestServer(webapp)) as c:
                self.app.SESSIONS["tok"] = time.time() + 3600
                c.session.cookie_jar.update_cookies({"hl_session": "tok"})
                if op is None:
                    return 200, await (await c.get("/api/services")).json()
                r = await c.post(f"/api/svcmanage/{name}/{op}", json={"password": "dogru", **(body or {})},
                                 headers={"Origin": f"http://{c.host}:{c.port}"})
                return r.status, await r.json()
        return asyncio.run(go())

    def card(self, name):
        return next((x for x in self.call("", None)[1] if x["name"] == name), None)

    def old(self):
        """old/<servis>-<tarih>/ altindaki yollar"""
        root = self.t / "old"
        return sorted("/".join(p.relative_to(root).parts[1:]) for p in root.rglob("*") if len(p.relative_to(root).parts) > 1) if root.exists() else []

    def test_cards_offer_buttons_only_for_known_services_of_the_main_compose(self):
        self.containers["jellyfin"] = "/baska/klasor"
        self.containers["hlapp-x"] = str(self.ev)
        self.assertEqual((self.card("adguardhome")["removable"], self.card("adguardhome")["resettable"]), (True, True))
        for name in ("vaultwarden", "samba"):
            self.assertEqual((self.card(name)["removable"], self.card(name)["resettable"]), (True, False), name)
        for name in ("caddy", "jellyfin", "hlapp-x"):
            self.assertEqual((self.card(name)["removable"], self.card(name)["resettable"]), (False, False), name)

    def test_remove_keeps_data_and_leaves_a_removed_card_that_can_be_reinstalled(self):
        status, body = self.call("jellyfin", "remove")
        self.assertEqual(status, 200, body)
        self.assertEqual(self.calls, [["docker", "compose", "-p", "services", "--project-directory", str(self.ev), "rm", "-s", "-f", "jellyfin"]])
        self.assertTrue((self.ev / "jellyfin-config" / "ayar.txt").exists())
        self.assertEqual(self.card("jellyfin")["state"], "removed")
        status, body = self.call("jellyfin", "reinstall")
        self.assertEqual(status, 200, body)
        self.assertEqual(self.calls[-1], ["docker", "compose", "-p", "services", "--project-directory", str(self.ev), "up", "-d", "--no-deps", "jellyfin"])
        self.assertEqual(self.card("jellyfin")["state"], "running")
        self.assertEqual(json.loads((self.data / "removed.json").read_text()), {})

    def test_remove_with_wipe_moves_data_to_old_and_leaves_an_empty_folder(self):
        status, body = self.call("jellyfin", "remove", {"wipe": True})
        self.assertEqual(status, 200, body)
        self.assertEqual(self.old(), ["jellyfin-config", "jellyfin-config/ayar.txt"])
        self.assertEqual(list((self.ev / "jellyfin-config").iterdir()), [])
        self.assertIn(str(self.t / "old"), body["moved"])

    def test_reset_moves_data_then_starts_the_service_again(self):
        status, body = self.call("jellyfin", "reset")
        self.assertEqual(status, 200, body)
        self.assertEqual([c[0] if c[0] != "docker" else c[6] for c in self.calls], ["rm", "mv", "install", "up"])
        self.assertEqual(self.card("jellyfin")["state"], "running")

    def test_no_command_ever_touches_shared_folders(self):
        for name in self.S.DATA_DIRS:
            self.call(name, "remove", {"wipe": True})
            self.call(name, "reinstall")
        moved = [a for c in self.calls if c[0] in ("mv", "install", "rm") for a in c]
        self.assertTrue(moved)
        for arg in moved:
            for bad in ("downloads", "/depo", "/apps", "/sources", "caddy", "docker.sock"):
                self.assertNotIn(bad, arg.replace(str(self.t), ""))

    def test_wrong_password_runs_nothing(self):
        status, body = self.call("jellyfin", "reset", {"password": "yanlis"})
        self.assertEqual((status, self.calls, self.old()), (401, [], []))

    def test_protected_services_are_refused(self):
        for name, op in (("caddy", "remove"), ("caddy", "reset"), ("vaultwarden", "reset"), ("samba", "reset"), ("hlapp-x", "remove"), ("jellyfin", "reinstall")):
            self.containers["hlapp-x"] = str(self.ev)
            status, _ = self.call(name, op)
            self.assertIn(status, (400, 404, 409), (name, op))
        self.assertEqual(self.calls, [])

    def test_a_container_started_from_elsewhere_is_never_touched(self):
        self.containers["jellyfin"] = "/baska/klasor"
        status, _ = self.call("jellyfin", "reset")
        self.assertEqual((status, self.calls), (404, []))

    def test_adguard_reset_needs_a_new_account_before_anything_happens(self):
        for body in ({}, {"user": "yonetici", "new": "kisa"}, {"user": "a b", "new": "yeterince-uzun"}):
            status, _ = self.call("adguardhome", "reset", body)
            self.assertEqual((status, self.calls), (400, []), body)
        status, body = self.call("adguardhome", "reset", {"user": "yonetici", "new": "yeterince-uzun"})
        self.assertEqual(status, 200, body)
        self.assertEqual(self.setups, [("yonetici", "yeterince-uzun")])
        self.assertNotIn("yeterince-uzun", (self.data / "audit.log").read_text() if (self.data / "audit.log").exists() else "")

    def test_failed_move_brings_the_service_back_and_reports(self):
        self.fail = "mv"
        status, body = self.call("jellyfin", "reset")
        self.assertEqual(status, 500, body)
        self.assertEqual(self.calls[-1][6], "up")
        self.assertTrue((self.ev / "jellyfin-config" / "ayar.txt").exists())

    def test_removed_services_are_left_out_of_apply_all(self):
        self.call("jellyfin", "remove")

        async def sh(*cmd, **kw):
            return (0, "caddy\njellyfin\nportainer\n") if "--services" in cmd else (0, "")

        with mock.patch.object(self.F, "sh", sh):
            args = asyncio.run(self.S.up_all_args(self.app, ["docker", "compose"], str(self.ev)))
            other = asyncio.run(self.S.up_all_args(self.app, ["docker", "compose"], "/baska/klasor"))
        self.assertEqual(args, ["up", "-d", "--no-deps", "caddy", "portainer"])
        self.assertEqual(other, ["up", "-d"])

    def alerts(self):
        async def go():
            webapp = self.app.make_app()
            webapp.on_startup.clear()
            async with TestClient(TestServer(webapp)) as c:
                self.app.SESSIONS["tok"] = time.time() + 3600
                c.session.cookie_jar.update_cookies({"hl_session": "tok"})
                return [a["title"] for a in await (await c.get("/api/alerts")).json()]
        return asyncio.run(go())

    def env_file(self, text):
        env = self.ev / ".env"
        env.write_text(text)
        env.chmod(0o600)
        p = mock.patch.object(self.F, "ENV_FILE", env)
        p.start()
        self.addCleanup(p.stop)
        return env

    def test_open_vaultwarden_signups_warn_until_closed(self):
        env = self.env_file("SMB_PASSWORD='a $b'\nVW_SIGNUPS=true\nOZEL=1\n")
        self.assertIn("Vaultwarden üyeliği açık", self.alerts())
        self.assertEqual(self.card("vaultwarden")["signups"], True)
        self.assertEqual(self.card("jellyfin")["signups"], False)
        status, _ = self.call("vaultwarden", "close-signups", {"password": "yanlis"})
        self.assertEqual((status, self.calls), (401, []))
        self.assertIn("VW_SIGNUPS=true", env.read_text())
        status, body = self.call("vaultwarden", "close-signups")
        self.assertEqual(status, 200, body)
        self.assertEqual(env.read_text(), "SMB_PASSWORD='a $b'\nVW_SIGNUPS=false\nOZEL=1\n")
        self.assertEqual(env.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.calls, [["docker", "compose", "-p", "services", "--project-directory", str(self.ev), "up", "-d", "--no-deps", "vaultwarden"]])
        self.assertNotIn("Vaultwarden üyeliği açık", self.alerts())
        self.assertEqual(self.card("vaultwarden")["signups"], False)

    def test_no_signup_warning_without_the_setting_or_the_service(self):
        env = self.env_file("SMB_PASSWORD='x'\n")
        self.assertNotIn("Vaultwarden üyeliği açık", self.alerts())
        env.write_text("VW_SIGNUPS=true\n")
        del self.containers["vaultwarden"]
        self.assertNotIn("Vaultwarden üyeliği açık", self.alerts())
        status, _ = self.call("vaultwarden", "close-signups")
        self.assertEqual((status, self.calls), (404, []))
        status, _ = self.call("jellyfin", "close-signups")
        self.assertEqual((status, self.calls), (404, []))
        self.assertEqual(env.read_text(), "VW_SIGNUPS=true\n")

    def test_failed_first_install_keeps_its_card_even_if_the_list_was_refreshed(self):
        self.never_installed("jellyfin")
        original = self.fake_sh

        async def sh(*cmd, **kw):
            if "up" in cmd:
                (self.data / "removed.json").write_text("{}")   # liste yenilendi: konteyner gorulunce kayit silinir
                return 1, "olmadi"
            return await original(*cmd, **kw)

        with mock.patch.object(self.F, "sh", sh):
            status, _ = self.call("jellyfin", "reinstall")
        self.assertTrue(status == 500, status)
        card = self.card("jellyfin")
        self.assertTrue(card is not None and card["never"], card)

    def never_installed(self, name):
        del self.containers[name]
        (self.data / "removed.json").write_text(json.dumps({name: {"project": "services", "never": True}}))

    def test_a_never_installed_service_is_marked_and_can_be_installed(self):
        self.never_installed("jellyfin")
        card = self.card("jellyfin")
        self.assertEqual((card["state"], card["never"]), ("removed", True))
        status, body = self.call("jellyfin", "reinstall")
        self.assertEqual(status, 200, body)
        self.assertEqual(self.calls[-1], ["docker", "compose", "-p", "services", "--project-directory", str(self.ev), "up", "-d", "--no-deps", "jellyfin"])
        self.assertEqual(self.card("jellyfin")["never"], False)
        self.call("jellyfin", "remove")
        self.assertEqual(self.card("jellyfin")["never"], False)

    def test_first_adguard_install_needs_an_account_and_sets_it_up(self):
        import basestack

        async def prepare():
            self.calls.append(["prepare"])

        async def setup(user, password):
            self.calls.append(["setup", user])
            return self.setup_error

        self.setup_error = ""
        self.never_installed("adguardhome")
        with mock.patch.object(basestack, "prepare_adguard", prepare), mock.patch.object(self.S, "adguard_setup", setup):
            for body in ({}, {"user": "yonetici", "new": "kisa"}, {"user": "a b", "new": "yeterince-uzun"}):
                status, _ = self.call("adguardhome", "reinstall", body)
                self.assertEqual((status, self.calls), (400, []), body)
            self.setup_error = "olmadi"
            status, _ = self.call("adguardhome", "reinstall", {"user": "yonetici", "new": "yeterince-uzun"})
            self.assertEqual(status, 500)
            self.assertEqual([c[0] if c[0] != "docker" else c[6] for c in self.calls], ["prepare", "up", "setup", "rm"])
            self.assertEqual(self.card("adguardhome")["never"], True)
            self.setup_error, self.calls = "", []
            status, body = self.call("adguardhome", "reinstall", {"user": "yonetici", "new": "yeterince-uzun"})
            self.assertEqual(status, 200, body)
            self.assertEqual([c[0] if c[0] != "docker" else c[6] for c in self.calls], ["prepare", "up", "setup"])
            self.call("adguardhome", "remove")   # kurulmus olan artik bilgisiz geri kurulur
            self.calls = []
            status, body = self.call("adguardhome", "reinstall")
            self.assertEqual(status, 200, body)
            self.assertEqual([c[6] for c in self.calls], ["up"])

    def test_syncthing_reset_moves_only_its_settings_not_the_synced_folder(self):
        (self.ev / "syncthing-data" / "Sync").mkdir()
        (self.ev / "syncthing-data" / "Sync" / "foto.jpg").write_text("x")
        status, body = self.call("syncthing", "reset")
        self.assertEqual(status, 200, body)
        self.assertTrue((self.ev / "syncthing-data" / "Sync" / "foto.jpg").exists())
        self.assertEqual(self.old(), ["config"])

    def test_a_container_that_came_back_another_way_is_no_longer_marked_removed(self):
        self.call("samba", "remove")
        self.containers["samba"] = str(self.ev)
        self.assertEqual(self.card("samba")["state"], "running")
        self.assertEqual(json.loads((self.data / "removed.json").read_text()), {})

    def test_apply_all_reports_an_unreadable_service_list_as_no_arguments(self):
        self.call("jellyfin", "remove")

        async def sh(*cmd, **kw):
            return 1, "hata"

        with mock.patch.object(self.F, "sh", sh):
            self.assertIsNone(asyncio.run(self.S.up_all_args(self.app, ["docker", "compose"], str(self.ev))))

    def test_samba_settings_do_not_resurrect_a_removed_samba(self):
        self.call("samba", "remove")
        self.calls.clear()

        async def go():
            webapp = self.app.make_app()
            webapp.on_startup.clear()
            async with TestClient(TestServer(webapp)) as c:
                self.app.SESSIONS["tok"] = time.time() + 3600
                c.session.cookie_jar.update_cookies({"hl_session": "tok"})
                h = {"Origin": f"http://{c.host}:{c.port}"}
                a = await c.post("/api/settings/samba", json={"panel_password": "dogru", "user": "ali", "depo": False}, headers=h)
                b = await c.post("/api/settings/samba-password", json={"panel_password": "dogru", "new": "yeterince-uzun"}, headers=h)
                return a.status, b.status

        self.assertEqual(asyncio.run(go()), (409, 409))
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
