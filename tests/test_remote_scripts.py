"""deploy/remote betikleri; gercek bash/GNU tar, sahte docker/sudo/systemctl/ufw/nmcli. Linux'ta calisir."""
import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

REMOTE = Path(__file__).resolve().parents[1] / "deploy" / "remote"
BASE_STUBS = {
    "id": 'case "$1" in -un) echo yeni;; -u|-g) echo 1000;; *) echo 1000;; esac',
    "getent": 'echo "yeni:x:1000:1000::/home/yeni:/bin/bash"',
    "sudo": '[ "$1" = -n ] && shift; echo "sudo $*" >> "$LOG"; [ "$1" = chown ] && exit 0; exec "$@"',
    "docker": 'echo "docker $*" >> "$LOG"; case "$*" in "ps -a --format {{.Names}}") echo caddy;; esac; exit 0',
    "systemctl": 'echo "systemctl $*" >> "$LOG"; case "$1" in is-active) exit 3;; is-enabled) exit 1;; esac',
    "ss": "true",
    "ip": 'echo "1.1.1.1 via 10.0.0.1 dev e0 src 192.168.1.10"',
    "sleep": "true",
}


@unittest.skipIf(os.name == "nt", "Linux betikleri")
class Remote(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        (self.t / "bin").mkdir()
        self.root = self.t / "root"
        self.home = self.root / "home" / "yeni"
        self.home.mkdir(parents=True)
        (self.root / "etc" / "ufw").mkdir(parents=True)
        self.log = self.t / "log"
        self.log.write_text("")
        for n, body in BASE_STUBS.items():
            self.stub(n, body)

    def stub(self, name, body):
        f = self.t / "bin" / name
        f.write_text("#!/bin/bash\n" + body + "\n")
        f.chmod(0o755)

    def run_sh(self, script, *args, **env):
        e = {**os.environ, "PATH": f"{self.t / 'bin'}:{os.environ['PATH']}", "LOG": str(self.log), "YT_ROOT": str(self.root), **env}
        return subprocess.run(["bash", str(REMOTE / script), *args], capture_output=True, text=True, env=e)

    def calls(self):
        return self.log.read_text()

    def archive(self, running=("caddy", "samba", "hlapp-gitea")):
        files = {
            "home/eski/.nextloom/apps.json": "{}",
            "home/eski/.nextloom/nextloom-manifest.json": json.dumps({"version": 1, "user": "eski", "home": "/home/eski", "ip": "192.168.1.10", "running": list(running)}),
            "home/eski/ev-sunucusu/docker-compose.yml": "services:\n  caddy:\n    image: c\n  samba:\n    image: s\n  jellyfin:\n    image: j\nvolumes:\n  x:\n",
            "home/eski/ev-sunucusu/caddy/Caddyfile": "192.168.1.10:18000 {\n}\n",
            "home/eski/ev-sunucusu/apps/gitea/docker-compose.yml": '      - "/home/eski/ev-sunucusu/apps/gitea/data:/data"\n',
        }
        p = self.t / "y.tar"
        with tarfile.open(p, "w") as tf:
            for name, text in files.items():
                info = tarfile.TarInfo(name)
                data = text.encode()
                info.size = len(data)
                info.uid = info.gid = 1000
                tf.addfile(info, io.BytesIO(data))
        return str(p)

    def test_lid_status_reports_laptop(self):
        self.assertFalse(json.loads(self.run_sh("lid.sh", "status").stdout)["laptop"])
        (self.root / "sys" / "class" / "power_supply" / "BAT0").mkdir(parents=True)
        self.assertTrue(json.loads(self.run_sh("lid.sh", "status").stdout)["laptop"])

    def test_plan_changes_nothing(self):
        r = self.run_sh("restore.sh", self.archive(), "--plan")
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = json.loads(r.stdout)
        self.assertEqual(plan["old_user"], "eski")
        self.assertEqual(plan["services"], ["caddy", "samba", "jellyfin", "hlapp-gitea"])
        self.assertEqual(plan["default_services"], ["caddy", "samba", "hlapp-gitea"])
        self.assertEqual(self.calls(), "")
        self.assertEqual(list(self.home.iterdir()), [])

    def test_apply_remaps_keeps_old_files_and_is_repeatable(self):
        (self.home / "nextloom" / "services").mkdir(parents=True)
        (self.home / "nextloom" / "services" / "docker-compose.yml").write_text("ESKI-ICERIK")
        arc = self.archive()
        for _ in range(2):
            r = self.run_sh("restore.sh", arc, "--apply", "--services", "samba,hlapp-gitea")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        compose = (self.home / "nextloom/services/apps/gitea/docker-compose.yml").read_text()
        self.assertIn("/home/yeni/nextloom/services/apps/gitea/data", compose)
        self.assertNotIn("yeni-", compose)
        self.assertIn("192.168.1.10:18000", (self.home / "nextloom/services/caddy/Caddyfile").read_text())
        kept = [p.read_text() for p in self.home.glob("nextloom/old/tasima-oncesi-*/services/docker-compose.yml")]
        self.assertIn("ESKI-ICERIK", kept)

    def test_only_selected_services_start_and_caddy_is_forced(self):
        r = self.run_sh("restore.sh", self.archive(), "--apply", "--services", "samba")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        ups = [ln for ln in self.calls().splitlines() if ln.startswith("docker compose") and " up -d" in ln]
        self.assertEqual(sorted(ln.split()[-1] for ln in ups), ["caddy", "samba"])

    def test_panel_caddy_is_kept_when_backup_has_none(self):
        arc = self.t / "p.tar"
        with tarfile.open(arc, "w") as tf:
            info = tarfile.TarInfo("home/eski/.nextloom/apps.json")
            info.size = 2
            tf.addfile(info, io.BytesIO(b"{}"))
        r = self.run_sh("restore.sh", str(arc), "--apply", "--services", "yok")
        self.assertNotIn("docker rm -f caddy", self.calls(), r.stdout + r.stderr)
        r = self.run_sh("restore.sh", str(arc), "--apply", "--services", "-")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("docker rm -f caddy", self.calls())

    def test_panel_caddy_restarts_when_backup_replaces_its_files(self):
        """Yigini olmayan sunucudan alinan yedek: caddy dosyalari gelir ama compose servisi yoktur; panelin caddy'si yeniden okumali."""
        arc = self.t / "c.tar"
        with tarfile.open(arc, "w") as tf:
            data = b"192.168.1.10:18000 {\n}\n"
            info = tarfile.TarInfo("home/eski/nextloom/services/caddy/Caddyfile")
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        r = self.run_sh("restore.sh", str(arc), "--apply", "--services", "-")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("docker restart caddy", self.calls())
        self.assertNotIn("docker rm -f caddy", self.calls())

    def test_new_layout_backup_keeps_existing_files_aside(self):
        arc = self.t / "n.tar"
        with tarfile.open(arc, "w") as tf:
            info = tarfile.TarInfo("home/eski/nextloom/config/apps.json")
            info.size = 2
            tf.addfile(info, io.BytesIO(b"{}"))
        cfg = self.home / "nextloom" / "config"
        cfg.mkdir(parents=True)
        (cfg / "apps.json").write_text("ESKI-ICERIK")
        r = self.run_sh("restore.sh", str(arc), "--apply", "--services", "-")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        kept = [p.read_text() for p in self.home.glob("nextloom/old/tasima-oncesi-*/config/apps.json")]
        self.assertEqual(kept, ["ESKI-ICERIK"])

    def test_fresh_panel_caddy_gives_way_to_the_backup_stack(self):
        """Gercek yeni sunucu yolu: panelin kurdugu caddy + kendi caddy servisini getiren yeni duzen yedek."""
        svc = "home/eski/nextloom/services/"
        arc = self.t / "s.tar"
        with tarfile.open(arc, "w") as tf:
            for name, data in ((svc + "docker-compose.yml", b"services:\n  caddy:\n    image: c\n"), (svc + "caddy/Caddyfile", b"YEDEK\n")):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
        panel = self.home / "nextloom" / "services" / "caddy"
        panel.mkdir(parents=True)
        (panel / "Caddyfile").write_text("PANEL")
        r = self.run_sh("restore.sh", str(arc), "--apply", "--services", "caddy")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((panel / "Caddyfile").read_text(), "YEDEK\n")
        kept = [p.read_text() for p in self.home.glob("nextloom/old/tasima-oncesi-*/services/caddy/Caddyfile")]
        self.assertEqual(kept, ["PANEL"])
        calls = self.calls()
        up = next(ln for ln in calls.splitlines() if ln.startswith("docker compose") and ln.endswith("up -d caddy"))
        self.assertLess(calls.index("docker rm -f caddy"), calls.index(up))
        self.assertNotIn("docker restart caddy", calls)

    def test_rerun_leaves_unselected_existing_service_alone(self):
        self.stub("docker", 'echo "docker $*" >> "$LOG"; case "$*" in "ps -a --format {{.Names}}") echo caddy; echo samba; echo hlapp-gitea;; esac')
        data = self.home / "nextloom/services/apps/gitea/data"
        data.mkdir(parents=True)
        (data / "yeni.txt").write_text("sonradan yazilan")
        r = self.run_sh("restore.sh", self.archive(), "--apply", "--services", "samba")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((data / "yeni.txt").read_text(), "sonradan yazilan")
        self.assertNotIn("docker rm -f hlapp-gitea", self.calls())
        self.assertIn("docker rm -f samba", self.calls())

    def wizard_never(self, *names):
        cfg = self.home / "nextloom" / "config"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "removed.json").write_text(json.dumps({n: {"project": "services", "never": True} for n in names}))
        return cfg / "removed.json"

    def ups(self):
        return [ln for ln in self.calls().splitlines() if ln.startswith("docker compose") and " up " in ln]

    def test_restore_starts_services_the_wizard_had_not_installed(self):
        """Sihirbazda secilmemis servis, kaydi olmayan bir yedekten geri yuklenirken atlanmaz."""
        removed = self.wizard_never("samba", "jellyfin")
        r = self.run_sh("restore.sh", self.archive(), "--apply", "--services", "samba")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue([ln for ln in self.ups() if ln.endswith("up -d samba")], self.calls())
        self.assertEqual(list(json.loads(removed.read_text())), ["jellyfin"])

    def test_restore_chosen_to_run_beats_a_never_installed_mark_in_the_backup(self):
        svc = "home/eski/nextloom/services/"
        arc = self.t / "n.tar"
        marks = json.dumps({n: {"project": "services", "never": True} for n in ("samba", "jellyfin")})
        with tarfile.open(arc, "w") as tf:
            for name, text in ((svc + "docker-compose.yml", "services:\n  samba:\n    image: s\n  jellyfin:\n    image: j\n"),
                               ("home/eski/nextloom/config/removed.json", marks)):
                info = tarfile.TarInfo(name)
                data = text.encode()
                info.size = len(data)
                info.uid = info.gid = 1000
                tf.addfile(info, io.BytesIO(data))
        r = self.run_sh("restore.sh", str(arc), "--apply", "--services", "samba", "--stopped", "jellyfin")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([ln.split(" up ")[1] for ln in self.ups()], ["-d samba"], self.calls())

    def test_run_refuses_while_another_job_runs(self):
        self.stub("systemctl", 'case "$*" in "is-active --quiet nl-update") exit 0;; *) exit 3;; esac')
        r = self.run_sh("run.sh", "start", "docker", "x.sh", NL_JOBS=str(self.t / "jobs"))
        self.assertEqual(r.returncode, 5)

    def test_services_job_and_restore_lock_each_other(self):
        for busy, wanted in (("restore", "services"), ("services", "restore")):
            self.stub("systemctl", f'case "$*" in "is-active --quiet nl-{busy}") exit 0;; *) exit 3;; esac')
            r = self.run_sh("run.sh", "start", wanted, "x.sh", NL_JOBS=str(self.t / "jobs"))
            self.assertEqual(r.returncode, 5, wanted)

    def test_stopped_services_are_created_but_not_started(self):
        r = self.run_sh("restore.sh", self.archive(), "--apply", "--services", "samba", "--stopped", "jellyfin,hlapp-gitea")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        ups = {ln.split()[-1] if "--build" not in ln else "gitea": ln for ln in self.calls().splitlines() if ln.startswith("docker compose") and " up " in ln}
        self.assertIn("--no-start", ups["jellyfin"])
        self.assertIn("--no-start", ups["gitea"])
        self.assertIn(" up -d samba", ups["samba"])

    def test_plan_marks_services_stopped_at_backup_time(self):
        plan = json.loads(self.run_sh("restore.sh", self.archive(), "--plan").stdout)
        self.assertEqual(plan["default_stopped"], ["jellyfin"])

    def test_old_backup_lands_in_new_layout(self):
        r = self.run_sh("restore.sh", self.archive(), "--apply", "--services", "samba")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        nl = self.home / "nextloom"
        self.assertTrue((nl / "config" / "apps.json").is_file())
        self.assertTrue((nl / "services" / "docker-compose.yml").is_file())
        self.assertTrue((nl / "files" / "downloads").is_dir())
        self.assertFalse((self.home / "ev-sunucusu").exists())
        self.assertFalse((self.home / ".nextloom").exists())

    def test_apply_refuses_on_unmigrated_server(self):
        (self.home / "ev-sunucusu").mkdir()
        r = self.run_sh("restore.sh", self.archive(), "--apply", "--services", "samba")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("eski klasor duzeni", r.stderr)
        self.assertNotIn("systemctl stop", self.calls())

    def test_truncated_or_encrypted_archive_stops_nothing(self):
        p = Path(self.archive())
        p.write_bytes(p.read_bytes()[:700])
        enc = self.t / "y.tar.gz.enc"
        enc.write_bytes(b"Salted__x")
        for arc in (str(p), str(enc)):
            r = self.run_sh("restore.sh", arc, "--apply", "--services", "samba")
            self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("systemctl stop", self.calls())

    def test_bad_service_list_is_rejected_before_changes(self):
        for bad in ("samba;rm -rf /", "$(id)", "yok"):
            r = self.run_sh("restore.sh", self.archive(), "--apply", "--services", bad)
            self.assertNotEqual(r.returncode, 0, bad)
        self.assertNotIn("systemctl stop", self.calls())

    def test_run_refuses_second_copy_and_reports_status(self):
        jobs = self.t / "jobs"
        r = self.run_sh("run.sh", "status", "restore", NL_JOBS=str(jobs))
        self.assertEqual(json.loads(r.stdout)["state"], "none")
        self.stub("systemctl", "exit 0")   # is-active -> suruyor
        r = self.run_sh("run.sh", "start", "restore", "x.sh", NL_JOBS=str(jobs))
        self.assertEqual(r.returncode, 3)
        self.assertEqual(json.loads(self.run_sh("run.sh", "status", "restore", NL_JOBS=str(jobs)).stdout)["state"], "running")
        r = self.run_sh("run.sh", "status", "../x", NL_JOBS=str(jobs))
        self.assertEqual(r.returncode, 2)

    # ------------------------------------------------ sabit IP
    def net_stubs(self, ping_rc=1):
        self.stub("ip", 'case "$*" in *"route show default"*) echo "default via 192.168.1.1 dev e0";; *"addr show"*) echo "2: e0    inet 192.168.1.10/24 brd x scope global e0";; esac')
        self.stub("nmcli", 'echo "nmcli $*" >> "$LOG"; case "$*" in *GENERAL.CONNECTION*) echo "Kablo 1";; *IP4.DNS*) echo 1.1.1.1;; *"-g ipv4"*) echo auto;; esac')
        self.stub("ping", f"exit {ping_rc}")
        self.stub("systemd-run", 'echo "systemd-run $*" >> "$LOG"')

    def ipenv(self):
        return {"NL_JOBS": str(self.t / "jobs")}

    def test_ip_info(self):
        self.net_stubs()
        info = json.loads(self.run_sh("staticip.sh", "info", **self.ipenv()).stdout)
        self.assertEqual((info["supported"], info["ip"], info["prefix"], info["gateway"]), (True, "192.168.1.10", 24, "192.168.1.1"))

    def test_ip_rejects_foreign_or_busy_address_without_changing(self):
        self.net_stubs(ping_rc=0)
        for args in (("10.0.0.5/24", "192.168.1.1", "1.1.1.1"), ("192.168.1.20/24", "192.168.1.1", "1.1.1.1"),
                     ("192.168.1.255/24", "192.168.1.1", "1.1.1.1"), ("192.168.1.10/24", "192.168.1.1", "$(id)")):
            r = self.run_sh("staticip.sh", "apply", *args, **self.ipenv())
            self.assertNotEqual(r.returncode, 0, args)
        self.assertNotIn("con mod", self.calls())

    def test_ip_apply_arms_rollback_first_and_confirm_stops_it(self):
        self.net_stubs()
        r = self.run_sh("staticip.sh", "apply", "192.168.1.200/24", "192.168.1.1", "1.1.1.1", **self.ipenv())
        self.assertEqual(r.returncode, 0, r.stderr)
        c = self.calls()
        self.assertLess(c.index("--on-active=90"), c.index("con mod"))
        self.stub("ping", "exit 0")
        self.stub("ip", 'case "$*" in *"route show default"*) echo "default via 192.168.1.1 dev e0";; *"addr show"*) echo "2: e0    inet 192.168.1.200/24 brd x scope global e0";; esac')
        r = self.run_sh("staticip.sh", "confirm", "192.168.1.200", **self.ipenv())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("systemctl stop nl-ipgeri.timer", self.calls())

    def test_ip_rejects_address_seen_only_by_arp(self):
        self.net_stubs()
        self.stub("ip", 'case "$*" in *"route show default"*) echo "default via 192.168.1.1 dev e0";; *"addr show"*) echo "2: e0    inet 192.168.1.10/24 brd x scope global e0";; "neigh show 192.168.1.20"*) echo "192.168.1.20 dev e0 lladdr aa:bb:cc:dd:ee:ff REACHABLE";; esac')
        r = self.run_sh("staticip.sh", "apply", "192.168.1.20/24", "192.168.1.1", "1.1.1.1", **self.ipenv())
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("con mod", self.calls())

    def test_ip_confirm_requires_new_address_and_gateway(self):
        self.net_stubs()   # ping basarisiz, komsu kaydi yok, adres hala .150
        for want in ("192.168.1.200", "192.168.1.10"):
            r = self.run_sh("staticip.sh", "confirm", want, **self.ipenv())
            self.assertNotEqual(r.returncode, 0, want)
        self.assertNotIn("systemctl stop", self.calls())

    def test_ip_unsupported_without_nmcli_connection(self):
        self.net_stubs()
        self.stub("nmcli", "exit 1")
        self.assertFalse(json.loads(self.run_sh("staticip.sh", "info", **self.ipenv()).stdout)["supported"])

    # ------------------------------------------------ guvenlik duvari
    def ufw_stub(self, rules):
        self.stub("ufw", 'echo "ufw $*" >> "$LOG"; if [ "$*" = "show added" ]; then printf "%s\\n" "Added user rules:" ' + " ".join(f'"{r}"' for r in rules) + "; fi")
        self.stub("sshd", 'echo "port 22"')

    def test_firewall_adds_ssh_and_panel_rules_before_enable(self):
        self.ufw_stub(["ufw allow from 10.9.0.0/24 to any port 22 proto tcp"])
        self.stub("ip", 'echo "2: e0    inet 192.168.1.10/24 brd x scope global e0"')
        r = self.run_sh("firewall.sh", "enable", "192.168.1.20")
        self.assertEqual(r.returncode, 0, r.stderr)
        c = self.calls()
        for port in ("22", "18000"):
            self.assertLess(c.index(f"ufw allow from 192.168.1.0/24 to any port {port} proto tcp"), c.index("ufw --force enable"))

    def test_firewall_udp_rule_is_not_ssh_coverage_and_foreign_client_gets_single_rule(self):
        self.ufw_stub(["ufw allow from 192.168.1.0/24 to any port 22 proto udp"])
        self.stub("ip", 'echo "2: e0    inet 192.168.1.10/24 brd x scope global e0"')
        self.run_sh("firewall.sh", "enable", "100.64.0.9")
        self.assertIn("ufw allow from 100.64.0.9 to any port 22 proto tcp", self.calls())

    def test_firewall_keeps_existing_coverage_and_rejects_bad_ip(self):
        self.ufw_stub(["ufw allow from 192.168.1.0/24 to any port 22 proto tcp",
                       "ufw allow from 192.168.1.0/24 to any port 18000 proto tcp comment 'NextLoom'"])
        self.run_sh("firewall.sh", "enable", "192.168.1.20")
        self.assertNotIn("ufw allow", self.calls())
        self.assertNotEqual(self.run_sh("firewall.sh", "enable", "1.1.1.1;id").returncode, 0)

    def test_firewall_opens_cockpit_port_when_cockpit_enabled(self):
        self.ufw_stub([])
        self.stub("systemctl", 'exit 0')
        self.run_sh("firewall.sh", "enable", "192.168.1.20")
        self.assertIn("to any port 9090 proto tcp", self.calls())

    # ------------------------------------------------ duzen tasima
    def old_server(self):
        e = self.home / "ev-sunucusu"
        (e / "downloads").mkdir(parents=True)
        (e / "downloads" / "film.mkv").write_text("film")
        (e / "apps" / "gitea" / "data").mkdir(parents=True)
        (e / "docker-compose.yml").write_text("services:\n  caddy:\n    image: c\n  samba:\n    volumes:\n      - ./downloads:/storage\n")
        (e / "apps" / "gitea" / "docker-compose.yml").write_text('      - "/home/yeni/ev-sunucusu/apps/gitea/data:/data"\n')
        (self.home / ".nextloom").mkdir()
        (self.home / ".nextloom" / "auth.json").write_text("{}")
        (self.home / "backups").mkdir()
        (self.home / "backups" / "b.tar.gz").write_text("b")
        (self.home / "nextloom" / "server").mkdir(parents=True)
        (self.home / "nextloom" / "server" / "app.py").write_text("eski kod")
        unit = self.root / "etc" / "systemd" / "system"
        unit.mkdir(parents=True)
        (unit / "nextloom.service").write_text("ESKI-BIRIM")
        self.docker_stub()

    def docker_stub(self, extra=()):
        h = self.home
        main = f"{h}/ev-sunucusu"
        rows = [f"/caddy|running|ev-sunucusu|caddy|{main}/docker-compose.yml|{main}|{main}/caddy/data;",
                f"/samba|exited|ev-sunucusu|samba|{main}/docker-compose.yml|{main}|{main}/downloads;",
                f"/hlapp-gitea|running|hlapp-gitea|gitea|{main}/apps/gitea/docker-compose.yml|{main}/apps/gitea|{main}/apps/gitea/data;",
                f"/gitea-yan-konteyner|running|hlapp-gitea|db|{main}/apps/gitea/docker-compose.yml|{main}/apps/gitea|/var/lib/docker/volumes/x;",
                "/baska|running|baska|b|/opt/baska/docker-compose.yml|/opt/baska|/opt/baska/data;", *extra]
        f = self.t / "inspect"
        f.write_text("\n".join(rows) + "\n")
        self.stub("docker", f'echo "docker $*" >> "$LOG"; case "$1" in ps) echo 1;; inspect) cat "{f}";; esac')

    def snapshot(self):
        return {str(p.relative_to(self.home)): p.read_text() for p in self.home.rglob("*") if p.is_file() and "nextloom/.migration" not in p.as_posix()}

    def test_migrate_plan_changes_nothing(self):
        self.old_server()
        before = self.snapshot()
        r = self.run_sh("migrate.sh", "--plan")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("nextloom/services", r.stdout)
        self.assertEqual(self.snapshot(), before)
        for word in ("docker stop", "docker rm", "docker compose", "systemctl", "sudo mv"):
            self.assertNotIn(word, self.calls())

    def test_migrate_apply_then_undo_restores_everything(self):
        self.old_server()
        before = self.snapshot()
        r = self.run_sh("migrate.sh", "--apply", YT_INSTALL="/bin/true")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        nl = self.home / "nextloom"
        self.assertEqual((nl / "files/downloads/film.mkv").read_text(), "film")
        self.assertIn("../files/downloads:/storage", (nl / "services/docker-compose.yml").read_text())
        self.assertIn("/home/yeni/nextloom/services/apps/gitea/data", (nl / "services/apps/gitea/docker-compose.yml").read_text())
        self.assertTrue((nl / "config/auth.json").is_file() and (nl / "backups/b.tar.gz").is_file())
        self.assertTrue((nl / "old/app-eski/server/app.py").is_file())
        self.assertFalse((self.home / "ev-sunucusu").exists())
        c = self.calls()
        self.assertIn("up --no-deps -d caddy", c)
        self.assertIn("up --no-deps --no-start samba", c)
        self.assertIn(f"compose -p hlapp-gitea -f {nl}/services/apps/gitea/docker-compose.yml up --no-deps -d db", c)
        self.assertNotIn("baska", c)
        self.assertLess(c.index("docker stop -t 30 caddy"), c.index("docker rm -f caddy"))
        r = self.run_sh("migrate.sh", "--undo")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        after = {k: v for k, v in self.snapshot().items()}
        self.assertEqual(after, before)

    def test_migrate_refuses_unknown_container_before_changing(self):
        self.old_server()
        self.docker_stub(extra=[f"/elle-kurulan|running|||||{self.home}/ev-sunucusu/x;"])
        before = self.snapshot()
        r = self.run_sh("migrate.sh", "--apply", YT_INSTALL="/bin/true")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("elle-kurulan", r.stdout + r.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertNotIn("docker stop", self.calls())

    def test_undo_never_nests_into_a_recreated_folder(self):
        self.old_server()
        self.assertEqual(self.run_sh("migrate.sh", "--apply", YT_INSTALL="/bin/true").returncode, 0)
        (self.home / "ev-sunucusu").mkdir()
        (self.home / "ev-sunucusu" / "yeni.txt").write_text("sonradan")
        r = self.run_sh("migrate.sh", "--undo")
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue((self.home / "nextloom/services/docker-compose.yml").is_file())
        self.assertFalse((self.home / "ev-sunucusu/services").exists())
        shutil.rmtree(self.home / "ev-sunucusu")
        self.assertEqual(self.run_sh("migrate.sh", "--undo").returncode, 0)
        self.assertTrue((self.home / "ev-sunucusu/docker-compose.yml").is_file())

    def test_undo_can_be_rerun_after_stopping_halfway(self):
        self.old_server()
        before = self.snapshot()
        self.assertEqual(self.run_sh("migrate.sh", "--apply", YT_INSTALL="/bin/true").returncode, 0)
        self.stub("mv", 'case "$*" in *"nextloom/services "*) exit 1;; esac; exec /bin/mv "$@"')
        self.assertNotEqual(self.run_sh("migrate.sh", "--undo").returncode, 0)
        (self.t / "bin" / "mv").unlink()
        r = self.run_sh("migrate.sh", "--undo")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_migrate_keeps_backup_uploaded_into_new_folder(self):
        self.old_server()
        (self.home / "nextloom" / "backups").mkdir(parents=True)
        (self.home / "nextloom" / "backups" / "yeni.tar.gz").write_text("y")
        r = self.run_sh("migrate.sh", "--apply", YT_INSTALL="/bin/true")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.home / "nextloom/backups/b.tar.gz").read_text(), "b")
        self.assertEqual((self.home / "nextloom/old/backups-onceki/yeni.tar.gz").read_text(), "y")

    def test_migrate_panel_without_stack(self):
        (self.home / ".nextloom").mkdir()
        (self.home / ".nextloom" / "auth.json").write_text("{}")
        (self.home / "nextloom-files").mkdir()
        (self.home / "nextloom-files" / "a.txt").write_text("a")
        self.stub("docker", "true")
        r = self.run_sh("migrate.sh", "--apply", YT_INSTALL="/bin/true")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.home / "nextloom/config/auth.json").is_file())
        self.assertEqual((self.home / "nextloom/files/downloads/a.txt").read_text(), "a")

    def test_failed_panel_install_still_leaves_services_started(self):
        self.old_server()
        r = self.run_sh("migrate.sh", "--apply", YT_INSTALL="/bin/false")
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("up --no-deps -d caddy", self.calls())

    def test_lid_on_and_off(self):
        self.stub("systemctl", 'echo "systemctl $*" >> "$LOG"; case "$*" in "is-enabled sleep.target") echo masked;; esac')
        conf = self.root / "etc/systemd/logind.conf.d/99-nextloom.conf"
        self.assertFalse(json.loads(self.run_sh("lid.sh", "status").stdout)["on"])
        self.assertEqual(self.run_sh("lid.sh", "on").returncode, 0)
        self.assertIn("HandleLidSwitch=ignore", conf.read_text())
        self.assertIn("systemctl mask sleep.target", self.calls())
        self.assertTrue(json.loads(self.run_sh("lid.sh", "status").stdout)["on"])
        self.run_sh("lid.sh", "off")
        self.assertFalse(conf.exists())
        self.assertIn("systemctl unmask sleep.target", self.calls())

    # ------------------------------------------------ dogrudan kablo
    def direct_env(self, default_dev="wlan0", addr="", con="Wired connection 1"):
        net = self.root / "sys/class/net"
        for name, sub in (("enp4s0", ("device",)), ("wlan0", ("device", "wireless")), ("docker0", ())):
            for d in sub:
                (net / name / d).mkdir(parents=True, exist_ok=True)
            (net / name).mkdir(parents=True, exist_ok=True)
        (net / "enp4s0" / "speed").write_text("100\n")
        state = self.t / "addr"
        state.write_text(addr)
        self.stub("ip", f'case "$*" in *"route show default"*) echo "default via 192.168.1.1 dev {default_dev}";; *"addr show scope global"*) echo "3: wlan0 inet 192.168.1.10/24 scope global"; echo "4: br0 inet 172.20.0.1/16 scope global";; *"addr show dev enp4s0"*) a=$(cat "{state}"); [ -z "$a" ] || echo "2: enp4s0 inet $a scope global";; esac')
        self.stub("nmcli", f'echo "nmcli $*" >> "$LOG"; case "$*" in *GENERAL.CONNECTION*) echo "{con}";; *"ipv4.method manual"*) echo "$*" | sed "s/.*ipv4.addresses \\([^ ]*\\).*/\\1/" > "{state}";; *"ipv4.method auto"*) : > "{state}";; esac')
        self.stub("ufw", 'echo "ufw $*" >> "$LOG"')
        self.stub("docker", 'printf "TZ=x\nUSER=eski\n"')

    def test_directlink_keeps_the_chosen_addresses(self):
        self.direct_env()
        jobs = {"NL_JOBS": str(self.t / "jobs")}
        self.assertEqual(self.run_sh("directlink.sh", "on", **jobs).returncode, 0)
        r = self.run_sh("directlink.sh", "on", "10.5.5.1", "10.5.5.2", **jobs)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        c = self.calls()
        self.assertIn("ipv4.addresses 10.5.5.1/24", c)
        self.assertIn("ufw delete allow from 10.10.10.0/24 to any port 22 proto tcp", c)
        self.assertIn("ufw allow from 10.5.5.0/24 to any port 22 proto tcp", c)
        st = json.loads(self.run_sh("directlink.sh", "status", **jobs).stdout)
        self.assertEqual((st["on"], st["ip"], st["pc"], st["custom"]), (True, "10.5.5.1", "10.5.5.2", True))
        self.assertEqual(self.run_sh("directlink.sh", "off", **jobs).returncode, 0)
        self.assertIn("ufw delete allow from 10.5.5.0/24", self.calls())
        self.run_sh("directlink.sh", "on", **jobs)   # panelden acilinca da secilen adres
        self.assertEqual(json.loads(self.run_sh("directlink.sh", "status", **jobs).stdout)["on"], True)

    def test_directlink_rejects_bad_or_used_addresses(self):
        self.direct_env()
        for pair in (("8.8.8.1", "8.8.8.2"), ("10.5.5.1", "10.5.6.2"), ("10.5.5.1", "10.5.5.1"), ("10.5.5.1",), ("x", "y"),
                     ("192.168.1.5", "192.168.1.6"), ("172.20.3.1", "172.20.3.2")):
            r = self.run_sh("directlink.sh", "on", *pair, NL_JOBS=str(self.t / "jobs"))
            self.assertNotEqual(r.returncode, 0, pair)
            self.assertIn("HATA", r.stderr)
        self.assertFalse((self.t / "jobs/dogrudan-kablo").exists())
        self.assertFalse(self.log.exists() and "con mod" in self.calls())

    def test_directlink_on_then_off(self):
        self.direct_env()
        st = json.loads(self.run_sh("directlink.sh", "status").stdout)
        self.assertEqual((st["iface"], st["on"], st["speed"], st["smb_user"]), ("enp4s0", False, 100, "eski"))
        self.assertFalse(st["depo"])
        self.stub("docker", 'case "$*" in *Destination*) printf "/storage\n/depo\n";; *) echo "USER=eski";; esac')
        self.assertTrue(json.loads(self.run_sh("directlink.sh", "status").stdout)["depo"])
        r = self.run_sh("directlink.sh", "on")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        c = self.calls()
        self.assertIn("ipv4.addresses 10.10.10.150/24", c)
        self.assertIn("ipv4.never-default yes", c)
        self.assertNotIn("con add", c)
        self.assertIn("ufw allow from 10.10.10.0/24 to any port 22 proto tcp", c)
        self.assertTrue(json.loads(self.run_sh("directlink.sh", "status").stdout)["on"])
        self.assertEqual(self.run_sh("directlink.sh", "off").returncode, 0)
        self.assertIn("ipv4.method auto", self.calls())
        self.assertIn("ufw delete allow from 10.10.10.0/24", self.calls())

    def test_directlink_keeps_the_old_default_address(self):
        self.direct_env(addr="10.10.10.1/24")   # onceki surumle kurulmus, kaydi olmayan sunucu
        st = json.loads(self.run_sh("directlink.sh", "status", NL_JOBS=str(self.t / "jobs")).stdout)
        self.assertEqual((st["on"], st["ip"]), (True, "10.10.10.1"))

    def test_directlink_refuses_the_internet_cable(self):
        self.direct_env(default_dev="enp4s0")
        r = self.run_sh("directlink.sh", "on")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("con mod", self.calls())

    def test_directlink_off_leaves_other_settings_alone(self):
        self.direct_env(addr="192.168.5.9/24")
        self.assertEqual(self.run_sh("directlink.sh", "off").returncode, 0)
        self.assertNotIn("con mod", self.calls())

    # ------------------------------------------------ uzaktan erisim kurulumu
    def test_access_installs_xrdp_for_xfce_and_opens_lan_only(self):
        (self.root / "usr/share/xsessions").mkdir(parents=True)
        (self.root / "usr/share/xsessions/xfce.desktop").write_text("")
        for n in ("apt-get", "adduser", "systemctl"):
            self.stub(n, f'echo "{n} $*" >> "$LOG"')
        self.stub("env", 'while [[ "$1" == *=* ]]; do shift; done; exec "$@"')
        self.stub("ip", 'case "$*" in *route*) echo "default via 192.168.1.1 dev wl0";; *) echo "3: wl0 inet 192.168.1.10/24 scope global";; esac')
        self.stub("ufw", 'echo "ufw $*" >> "$LOG"; [ "$1" != status ] || echo "Status: active"')
        r = self.run_sh("access.sh", "xrdp", HOME=str(self.home))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        c = self.calls()
        self.assertIn("install -y xrdp", c)
        self.assertIn("adduser xrdp ssl-cert", c)
        self.assertIn("ufw allow from 192.168.1.0/24 to any port 3389 proto tcp", c)
        self.assertEqual((self.home / ".xsession").read_text().strip(), "xfce4-session")
        self.assertNotEqual(self.run_sh("access.sh", "rm").returncode, 0)

    # ------------------------------------------------ panel parolasi
    def test_set_password_stdin(self):
        data = self.t / "data"
        app = REMOTE.parents[1] / "server" / "app.py"
        env = {**os.environ, "HLP_DATA": str(data)}
        try:
            import aiohttp  # noqa: F401
        except ImportError:
            self.skipTest("aiohttp yok")
        short = subprocess.run(["python3", str(app), "set-password", "--stdin"], input="kisa\n", capture_output=True, text=True, env=env)
        self.assertNotEqual(short.returncode, 0)
        ok = subprocess.run(["python3", str(app), "set-password", "--stdin"], input="uzun-parola-123\n", capture_output=True, text=True, env=env)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertNotIn("uzun-parola-123", (data / "auth.json").read_text())


if __name__ == "__main__":
    unittest.main()
