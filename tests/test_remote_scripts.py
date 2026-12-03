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
    "systemctl": 'echo "systemctl $*" >> "$LOG"; case "$1" in is-active) exit 3;; esac',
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
        (self.home / "ev-sunucusu").mkdir()
        (self.home / "ev-sunucusu" / "docker-compose.yml").write_text("ESKI-ICERIK")
        arc = self.archive()
        for _ in range(2):
            r = self.run_sh("restore.sh", arc, "--apply", "--services", "samba,hlapp-gitea")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        compose = (self.home / "ev-sunucusu/apps/gitea/docker-compose.yml").read_text()
        self.assertIn("/home/yeni/ev-sunucusu/apps/gitea/data", compose)
        self.assertNotIn("yeni-", compose)
        self.assertIn("192.168.1.10:18000", (self.home / "ev-sunucusu/caddy/Caddyfile").read_text())
        kept = [p.read_text() for p in self.home.glob("tasima-oncesi-*/ev-sunucusu/docker-compose.yml")]
        self.assertIn("ESKI-ICERIK", kept)

    def test_only_selected_services_start_and_caddy_is_forced(self):
        r = self.run_sh("restore.sh", self.archive(), "--apply", "--services", "samba")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        ups = [ln for ln in self.calls().splitlines() if ln.startswith("docker compose") and " up -d" in ln]
        self.assertEqual(sorted(ln.split()[-1] for ln in ups), ["caddy", "samba"])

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
        self.run_sh("staticip.sh", "confirm", **self.ipenv())
        self.assertIn("systemctl stop nl-ipgeri.timer", self.calls())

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
        r = self.run_sh("firewall.sh", "enable", "192.168.1.20")
        self.assertEqual(r.returncode, 0, r.stderr)
        c = self.calls()
        for port in ("22", "18000"):
            self.assertLess(c.index(f"ufw allow from 192.168.1.20 to any port {port} proto tcp"), c.index("ufw --force enable"))

    def test_firewall_keeps_existing_coverage_and_rejects_bad_ip(self):
        self.ufw_stub(["ufw allow from 192.168.1.0/24 to any port 22 proto tcp",
                       "ufw allow from 192.168.1.0/24 to any port 18000 proto tcp comment 'NextLoom'"])
        self.run_sh("firewall.sh", "enable", "192.168.1.20")
        self.assertNotIn("ufw allow", self.calls())
        self.assertNotEqual(self.run_sh("firewall.sh", "enable", "1.1.1.1;id").returncode, 0)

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
