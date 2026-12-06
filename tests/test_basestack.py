"""Temel servis kurucusu: uretilen metinler (her yerde) ve apply (Linux + aiohttp, komutlar sahte)."""
import asyncio
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import basestack as B  # noqa: E402
import sambacfg  # noqa: E402

try:
    import aiohttp
except ImportError:
    aiohttp = None

IDS = ["adguardhome", "samba", "vaultwarden", "jellyfin", "qbittorrent", "syncthing", "stremio-server", "uptime-kuma", "portainer", "open-webui", "tailscale"]
PORTS = {"adguardhome": (18080, 8080), "qbittorrent": (18085, 8085), "vaultwarden": (18086, 8086), "open-webui": (18089, 8089),
         "jellyfin": (18096, 8096), "syncthing": (18384, 8384), "portainer": (19000, 9000), "uptime-kuma": (13001, 3001)}
SECRET = "gizli $parola #1"


def req(*services, **extra):
    return {"services": list(services), "samba_user": "ali", "samba_pass": SECRET, "adguard_user": "yonetici", "adguard_pass": SECRET, **extra}


class Text(unittest.TestCase):
    def setUp(self):
        self.compose = B.compose_text("10.0.0.5", 1234, 1235, "ali")

    def test_services(self):
        self.assertEqual(list(B.SERVICES), IDS)
        for sid in IDS:
            self.assertIn(f"\n  {sid}:\n", self.compose)
        self.assertNotIn("\n  caddy:", self.compose)

    def test_compose_values(self):
        for part in ("../files/downloads:/storage", "../files/downloads:/downloads", "../files/downloads:/data/media",
                     "../files/downloads:/var/syncthing/downloads", "IPADDRESS=10.0.0.5", "PUID=1234", "PGID=1235", "UID=1234",
                     "USER=ali", "PASS=${SMB_PASSWORD}", "SIGNUPS_ALLOWED=${VW_SIGNUPS:-false}", "WEBSOCKET_ENABLED=true", "$$TS_AUTHKEY"):
            self.assertIn(part, self.compose)
        for text in (self.compose, B.smb_conf("ali")):
            for personal in ("homeuser", "192.168", "K55VD", "@IP@", "@UID@", "@GID@", "@USER@"):
                self.assertNotIn(personal, text)
        try:
            import yaml
        except ImportError:
            return
        self.assertEqual(list(yaml.safe_load(self.compose)["services"]), [s for s in yaml.safe_load(self.compose)["services"]])
        self.assertEqual(sorted(yaml.safe_load(self.compose)["services"]), sorted(IDS))

    def test_panel_can_read_and_change_the_samba_config(self):
        conf = B.smb_conf("ali")
        self.assertEqual(sambacfg.state(self.compose, conf), {"user": "ali", "depo": False})
        compose, conf = sambacfg.apply(self.compose, conf, "veli", True)
        self.assertEqual(sambacfg.state(compose, conf), {"user": "veli", "depo": True})

    def test_env_keeps_password_literally(self):
        text = B.env_text(SECRET, True)
        self.assertIn(f"SMB_PASSWORD='{SECRET}'\n", text)
        self.assertIn("VW_SIGNUPS=true\n", text)

    def test_caddy_blocks(self):
        panel = "10.0.0.5:18000 {\n\treverse_proxy 127.0.0.1:8765\n}\n"
        text = B.caddy_blocks("10.0.0.5", panel)
        self.assertIn(panel, text)
        for pub, up in PORTS.values():
            self.assertIn(f"10.0.0.5:{pub} {{", text)
            self.assertIn(f"reverse_proxy 127.0.0.1:{up}", text)
        qb = text.split("10.0.0.5:18085 {")[1].split("\n10.0.0.5:")[0]
        for line in ("header_up Host {upstream_hostport}", "header_up Origin http://{upstream_hostport}", "header_up Referer http://{upstream_hostport}/"):
            self.assertIn(line, qb)
        self.assertEqual(B.caddy_blocks("10.0.0.5", text), text)

    def test_validate(self):
        self.assertEqual(B.validate(req("samba", "adguardhome"), set()), "")
        for bad in (req(), req("yok"), req("samba", samba_pass="1234567"), req("samba", samba_pass="abc'defgh"),
                    req("samba", samba_pass="abcdefgh\nx"), req("samba", samba_user="root"),
                    req("adguardhome", adguard_user="a b"), req("adguardhome", adguard_pass="kisa"), "metin", {"services": "samba"}):
            self.assertNotEqual(B.validate(bad, set()), "", bad)
        self.assertEqual(B.validate({"services": ["jellyfin"]}, set()), "")
        self.assertEqual(B.validate({"services": ["samba", "jellyfin"]}, {"samba"}), "")


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class Apply(unittest.TestCase):
    def setUp(self):
        import catalog
        import features
        import layout
        import svcmanage
        self.C, self.F, self.S = catalog, features, svcmanage
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.ev, self.data, self.down = self.t / "services", self.t / "config", self.t / "files" / "downloads"
        (self.ev / "caddy").mkdir(parents=True)
        self.caddyfile = self.ev / "caddy" / "Caddyfile"
        self.caddyfile.write_text("10.0.0.5:18000 {\n}\n")
        self.calls, self.foreign, self.fail, self.setups = [], [], set(), []
        self.ip, self.has_ufw = "10.0.0.5", False
        paths = layout.Paths(False, self.t, self.data, self.ev, self.down, self.t / "photos", self.t / "backups")

        async def caddy_apply(text):
            self.caddyfile.write_text(text)

        async def lan_ip():
            return self.ip

        async def lan_sources():
            return ["10.0.0.0/24"]

        async def setup(user, password):
            self.setups.append((user, password))
            return ""

        for target, name, value in ((features, "EV", self.ev), (features, "LAYOUT", paths), (features, "ENV_FILE", self.ev / ".env"),
                                    (features, "DOWNLOADS", self.down), (features, "sh", self.fake_sh), (catalog, "CADDYFILE", self.caddyfile),
                                    (catalog, "caddy_apply", caddy_apply), (catalog, "lan_ip", lan_ip), (catalog, "lan_sources", lan_sources),
                                    (svcmanage, "adguard_setup", setup)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    async def fake_sh(self, *cmd, timeout=20, stdin=None, sudo=False, mut=False):
        argv = list(cmd)
        self.calls.append(argv)
        if argv[:3] == ["docker", "ps", "-a"]:
            return 0, "".join(f"{n}|{wd}\n" for n, wd in self.foreign)
        if argv[:2] == ["ufw", "version"]:
            return (0, "ufw") if self.has_ufw else (1, "yok")
        if argv[:2] == ["ss", "-lnu"]:
            return 0, "UNCONN 0 0 127.0.0.53%lo:53 0.0.0.0:*\n"
        if argv[:2] == ["docker", "compose"] and "up" in argv and argv[-1] in self.fail:
            return 1, "port is already allocated"
        return 0, ""

    def apply(self, request):
        return asyncio.run(B.apply(request))

    def status(self):
        return asyncio.run(B.status())

    def ups(self):
        return [c[-1] for c in self.calls if c[:2] == ["docker", "compose"] and "up" in c]

    def removed(self):
        return json.loads((self.data / "removed.json").read_text())

    def snapshot(self):
        return {p.relative_to(self.t).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.t.rglob("*") if p.is_file()}

    def test_fresh_install_starts_only_the_selected_service(self):
        self.assertEqual(self.status()["state"], "fresh")
        self.assertEqual(self.apply(req("samba")), {"ok": ["samba"], "failed": {}})
        self.assertEqual(self.ups(), ["samba"])
        self.assertEqual((self.ev / ".env").stat().st_mode & 0o777, 0o600)
        self.assertTrue((self.ev / "samba" / "smb.conf").is_file())
        self.assertTrue(self.down.is_dir())
        for sid, info in B.SERVICES.items():
            for d in info["data_dirs"]:
                self.assertTrue((self.ev / d).is_dir(), d)
        never = {k: {"project": "services", "never": True} for k in IDS if k != "samba"}
        self.assertEqual(self.removed(), never)
        got = self.status()
        self.assertEqual(got["state"], "partial")
        self.assertEqual([s["id"] for s in got["services"] if s["installed"]], ["samba"])

    def test_data_folders_match_the_panel(self):
        for sid, info in B.SERVICES.items():
            self.assertEqual(info["data_dirs"], self.S.DATA_DIRS[sid], sid)

    def test_unselected_samba_gets_placeholder_account(self):
        self.apply(req("jellyfin"))
        self.assertIn("USER=nextloom", (self.ev / "docker-compose.yml").read_text())
        env = (self.ev / ".env").read_text()
        self.assertNotIn(SECRET, env)
        self.assertRegex(env, r"SMB_PASSWORD='[A-Za-z0-9_-]{16,}'")

    def test_existing_setup_is_never_touched(self):
        (self.ev / "docker-compose.yml").write_text("services:\n")
        before = self.snapshot()
        self.assertEqual(self.status()["state"], "existing")
        with self.assertRaises(B.Refused):
            self.apply(req("samba"))
        self.assertEqual(self.snapshot(), before)

    def test_changed_compose_counts_as_existing(self):
        self.apply(req("samba"))
        (self.ev / "docker-compose.yml").write_text("services:\n  baska:\n")
        self.assertEqual(self.status()["state"], "existing")

    def test_refuses_before_writing(self):
        before = self.snapshot()
        for setup in ("foreign", "ip", "legacy", "caddy"):
            self.foreign, self.ip = [], "10.0.0.5"
            extra = None
            if setup == "foreign":
                self.foreign = [("jellyfin", "/srv/baska")]
            elif setup == "ip":
                self.ip = "127.0.0.1"
            elif setup == "legacy":
                extra = mock.patch.object(self.F, "LAYOUT", self.F.LAYOUT._replace(legacy=True))
                extra.start()
                self.assertEqual(self.status()["state"], "existing")
            else:
                self.caddyfile.rename(self.t / "yedek")
            with self.assertRaises(B.Refused, msg=setup):
                self.apply(req("samba"))
            if extra:
                extra.stop()
            if setup == "caddy":
                (self.t / "yedek").rename(self.caddyfile)
            self.assertEqual(self.snapshot(), before, setup)
            self.assertEqual(self.ups(), [])

    def test_one_failure_does_not_stop_the_rest_and_rerun_completes(self):
        self.fail = {"jellyfin"}
        got = self.apply(req("jellyfin", "samba", "portainer"))
        self.assertEqual(sorted(got["ok"]), ["portainer", "samba"])
        self.assertIn("jellyfin", got["failed"])
        self.assertIn("jellyfin", self.removed())
        self.assertIn(["rm", "-s", "-f", "jellyfin"], [c[-4:] for c in self.calls])
        self.fail = set()
        self.assertEqual(self.apply(req("jellyfin"))["ok"], ["jellyfin"])
        self.assertNotIn("jellyfin", self.removed())

    def test_second_run_only_adds(self):
        self.apply(req("samba"))
        files = [self.ev / "docker-compose.yml", self.ev / ".env", self.ev / "samba" / "smb.conf"]
        before = [p.read_bytes() for p in files]
        self.calls.clear()
        self.assertEqual(self.apply(req("samba", "jellyfin", samba_pass="baska-parola"))["ok"], ["jellyfin"])
        self.assertEqual(self.ups(), ["jellyfin"])
        self.assertFalse([c for c in self.calls if "stop" in c or "rm" in c])
        self.assertEqual([p.read_bytes() for p in files], before)

    def test_samba_added_later_gets_the_chosen_account(self):
        self.apply(req("jellyfin"))
        (self.ev / ".env").write_text((self.ev / ".env").read_text() + "OZEL=1\n")
        self.apply(req("samba"))
        compose, conf = (self.ev / "docker-compose.yml").read_text(), (self.ev / "samba" / "smb.conf").read_text()
        self.assertEqual(sambacfg.state(compose, conf)["user"], "ali")
        env = (self.ev / ".env").read_text()
        self.assertIn(f"SMB_PASSWORD='{SECRET}'\n", env)
        self.assertIn("OZEL=1\n", env)
        self.assertEqual(env.count("SMB_PASSWORD"), 1)
        self.assertEqual(self.status()["state"], "partial")

    def test_adguard_is_prepared_only_when_selected(self):
        self.apply(req("samba"))
        self.assertEqual(self.setups, [])
        self.assertFalse([c for c in self.calls if c[:2] == ["ss", "-lnu"]])
        self.apply(req("adguardhome"))
        self.assertEqual(self.setups, [("yonetici", SECRET)])
        self.assertIn(["systemctl", "restart", "systemd-resolved"], self.calls)

    def test_adguard_port_failure_keeps_the_others(self):
        self.fail = {"adguardhome"}
        got = self.apply(req("adguardhome", "jellyfin"))
        self.assertEqual(got["ok"], ["jellyfin"])
        self.assertIn("adguardhome", got["failed"])
        self.assertIn("adguardhome", self.removed())
        self.assertEqual(self.setups, [])

    def test_firewall_rules_without_enabling(self):
        self.apply(req("samba"))
        self.assertTrue([c for c in self.calls if c[:3] == ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get"] and c[-1] == "ufw"])
        self.assertFalse([c for c in self.calls if c[:1] == ["ufw"] and "enable" in c])
        opened = {c[c.index("port") + 1] for c in self.calls if c[:2] == ["ufw", "allow"]}
        self.assertEqual(opened, {str(p) for p, _ in PORTS.values()} | {"8088", "11470", "12470"})

    def test_passwords_never_reach_a_command(self):
        self.apply(req("samba", "adguardhome"))
        self.assertNotIn(SECRET, json.dumps(self.calls))

    def test_service_added_outside_the_wizard_is_left_alone(self):
        self.apply(req("samba"))
        self.foreign = [("adguardhome", str(self.ev))]                      # panelin "Kur" dugmesiyle eklenmis
        S_removed = {k: v for k, v in self.removed().items() if k != "adguardhome"}
        S_removed["jellyfin"] = {"project": "services"}                     # once kurulmus, panelden kaldirilmis
        (self.data / "removed.json").write_text(json.dumps(S_removed))
        got = {s["id"] for s in self.status()["services"] if s["installed"]}
        self.assertEqual(got, {"samba", "adguardhome", "jellyfin"})
        self.calls.clear()
        self.fail = {"adguardhome", "jellyfin"}
        self.assertEqual(self.apply(req("adguardhome", "jellyfin", "portainer")), {"ok": ["portainer"], "failed": {}})
        self.assertEqual(self.ups(), ["portainer"])
        self.assertEqual(self.setups, [])
        self.assertFalse([c for c in self.calls if "rm" in c])
        self.assertNotIn("adguardhome", self.removed())
        self.assertEqual(self.removed()["jellyfin"], {"project": "services"})

    def forget(self, name):
        """Panelin servis listesi, konteyneri gorunce 'kurulmadi' kaydini siler."""
        data = self.removed()
        data.pop(name, None)
        (self.data / "removed.json").write_text(json.dumps(data))

    def test_failed_service_keeps_its_card_even_if_the_panel_saw_the_container(self):
        original = self.fake_sh

        async def sh(*cmd, **kw):
            if "up" in cmd and cmd[-1] == "jellyfin":
                self.forget("jellyfin")
            return await original(*cmd, **kw)

        async def setup(user, password):
            self.forget("adguardhome")
            return "olmadi"

        self.fail = {"jellyfin"}
        with mock.patch.object(self.F, "sh", sh), mock.patch.object(self.S, "adguard_setup", setup):
            got = self.apply(req("jellyfin", "adguardhome"))
        self.assertEqual(sorted(got["failed"]), ["adguardhome", "jellyfin"])
        for sid in ("jellyfin", "adguardhome"):
            self.assertEqual(self.removed().get(sid), {"project": "services", "never": True}, sid)

    def interrupted(self, request):
        """Compose yerine yazildigi anda is olur (elektrik kesildi, is durduruldu)."""
        class Killed(BaseException):
            pass
        compose = str(self.ev / "docker-compose.yml")
        real_replace, real_write = os.replace, Path.write_text

        def replace(src, dst, *a, **kw):
            real_replace(src, dst, *a, **kw)
            if str(dst) == compose:
                raise Killed

        def write_text(path, *a, **kw):
            real_write(path, *a, **kw)
            if str(path) == compose:
                raise Killed

        with mock.patch.object(os, "replace", replace), mock.patch.object(Path, "write_text", write_text), self.assertRaises(Killed):
            self.apply(request)

    def test_interrupted_first_install_can_be_run_again(self):
        self.interrupted(req("samba"))
        self.assertEqual(self.status()["state"], "partial")
        self.assertEqual(self.apply(req("samba"))["ok"], ["samba"])

    def test_interrupted_samba_addition_can_be_run_again(self):
        self.apply(req("jellyfin"))
        self.interrupted(req("samba"))
        self.assertEqual(self.status()["state"], "partial")
        self.assertEqual(self.apply(req("samba"))["ok"], ["samba"])
        compose, conf = (self.ev / "docker-compose.yml").read_text(), (self.ev / "samba" / "smb.conf").read_text()
        self.assertEqual(sambacfg.state(compose, conf)["user"], "ali")

    def test_backslash_in_a_password_is_refused(self):
        # compose .env'de ters egik cizgi kapanis tirnagini kacirabilir: butun proje okunamaz olur
        self.assertTrue(B.validate(req("samba", samba_pass="parola-123\\"), set()))
        self.assertTrue(B.validate(req("adguardhome", adguard_pass="paro\la-123"), set()))

    def test_request_file_is_private_and_removed_by_apply(self):
        with mock.patch.dict(os.environ, HLP_DATA=str(self.data)):
            B.save_request(json.dumps(req("samba")))
            path = self.data / "basestack-request.json"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(B.main(["apply"]), 0)
            self.assertFalse(path.exists())
            B.save_request(json.dumps(req("samba")))
            self.assertEqual(B.main(["drop-request"]), 0)
            self.assertFalse(path.exists())
            self.assertEqual(B.main(["apply"]), 1)


if __name__ == "__main__":
    unittest.main()
