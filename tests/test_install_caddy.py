"""deploy/install.sh --caddy: panelin kurdugu Caddy, Uygulamalar'in okudugu klasorde olmali. Linux + aiohttp ister."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
import layout  # noqa: E402

try:
    import aiohttp
except ImportError:
    aiohttp = None

STUBS = {
    "getent": 'echo "yeni:x:1000:1000::$FAKE_HOME:/bin/bash"',
    # docker disindaki root komutlari yalnizca yutulur: test /etc'ye dokunmaz
    # borudan gelen veri okunmali: okunmazsa betikteki sed ara sira SIGPIPE (141) alir ve pipefail kurulumu durdurur
    "sudo": '[ "$1" = -n ] && shift; case "$1" in docker) shift; exec docker "$@";; tee) cat >/dev/null;; install) case " $* " in *" /dev/stdin "*) cat >/dev/null;; esac;; esac; exit 0',
    "docker": 'echo "docker $*" >> "$LOG"; exit 0',
    "systemctl": "exit 0",
    "ip": 'echo "1.1.1.1 via 10.0.0.1 dev e0 src 192.168.1.50"',
    "ufw": "exit 0",
    "nmcli": "exit 0",
    "sleep": "exit 0",
}


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class InstallCaddy(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.home = self.t / "home"
        self.home.mkdir()
        (self.t / "bin").mkdir()
        self.log = self.t / "log"
        self.log.write_text("")
        for name, body in STUBS.items():
            f = self.t / "bin" / name
            f.write_text("#!/bin/bash\n" + body + "\n")
            f.chmod(0o755)
        app = self.home / "nextloom" / "app"
        for part in ("deploy", "server"):
            shutil.copytree(ROOT / part, app / part, ignore=shutil.ignore_patterns("__pycache__"))
        for f in (app / "deploy").rglob("*"):
            if f.is_file():
                f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n"))
        self.app = app
        self.caddy = layout.paths(self.home, depo=self.t / "yok", env={}).services / "caddy"

    def install(self):
        env = {**os.environ, "PATH": f"{self.t / 'bin'}:{os.environ['PATH']}", "LOG": str(self.log),
               "FAKE_HOME": str(self.home), "HOME": str(self.home), "USER": "yeni"}
        env.pop("SUDO_USER", None)
        r = subprocess.run(["bash", str(self.app / "deploy" / "install.sh"), "--caddy", "--skip-password"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return self.log.read_text()

    def test_fresh_server_puts_caddy_where_apps_look(self):
        calls = self.install()
        self.assertIn("192.168.1.50:18000", (self.caddy / "Caddyfile").read_text())
        run = next(ln for ln in calls.splitlines() if ln.startswith("docker run"))
        self.assertIn(f"{self.caddy}/Caddyfile:/etc/caddy/Caddyfile:ro", run)
        self.assertIn(f"{self.caddy}/data:/data", run)
        self.assertIn(f"--user {os.getuid()}:{os.getgid()}", run)   # panel kok sertifikayi okuyabilsin
        self.assertTrue((self.caddy / "data").is_dir() and (self.caddy / "config").is_dir())

    def test_existing_caddyfile_is_not_overwritten(self):
        self.caddy.mkdir(parents=True)
        (self.caddy / "Caddyfile").write_text("# BEGIN nextloom-app gitea\n:18200 {\n}\n# END nextloom-app gitea\n")
        self.install()
        text = (self.caddy / "Caddyfile").read_text()
        self.assertIn("nextloom-app gitea", text)
        self.assertEqual(text.count("192.168.1.50:18000 {"), 1)


if __name__ == "__main__":
    unittest.main()
