import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))

import wizard  # noqa: E402


def done(rc=0, out="", err=""):
    return subprocess.CompletedProcess([], rc, out, err)


class TestWizard(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.w = wizard.Wizard(self.dir, bundle=None)

    def test_target_rejects_shell_text(self):
        for host, user in (("192.168.1.10; rm -rf /", "a"), ("h", "a b"), ("h", "$(x)"), ("-oProxyCommand=x", "a"), ("h", "root")):
            with self.assertRaises(ValueError, msg=(host, user)):
                wizard.Target(host, user)
        wizard.Target("192.168.1.10", "homeuser-server")

    def test_remote_args_are_quoted(self):
        argv = wizard.ssh_argv(wizard.Target("h", "u"), ["echo", "a'b;c"])
        self.assertIn("BatchMode=yes", argv)
        self.assertEqual(argv[-1], "echo 'a'\"'\"'b;c'")

    def test_password_only_travels_on_stdin_and_is_not_saved(self):
        self.w.target = wizard.Target("h", "u")
        with mock.patch.object(wizard.subprocess, "run", return_value=done()) as run:
            self.assertTrue(self.w.set_panel_password("cok-gizli-parola")["ok"])
        for call in run.call_args_list:
            self.assertNotIn("cok-gizli-parola", " ".join(call.args[0]))
        self.assertEqual(run.call_args_list[0].kwargs["input"], b"cok-gizli-parola\n")
        self.w.save()
        self.assertNotIn("cok-gizli-parola", (self.dir / "wizard.json").read_text())

    def test_connect_check_reports_reason(self):
        self.w.target = wizard.Target("h", "u")
        for err, reason in (("WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!", "hostkey"),
                            ("Permission denied (publickey,password).", "auth"),
                            ("ssh: connect to host h port 22: Connection timed out", "offline")):
            with mock.patch.object(wizard.subprocess, "run", return_value=done(255, "", err)):
                self.assertEqual(self.w.connect_check()["reason"], reason)
        with mock.patch.object(wizard.subprocess, "run", return_value=done(0, "NOSUDO\n")):
            self.assertEqual(self.w.connect_check()["reason"], "sudo")

    def test_start_rejects_unknown_step_and_bad_params(self):
        self.w.target = wizard.Target("h", "u")
        with mock.patch.object(wizard.subprocess, "run", return_value=done()) as run:
            self.assertFalse(self.w.start("rm", {})["ok"])
            self.assertFalse(self.w.start("restore", {"name": "../x", "services": ["a"]})["ok"])
            self.assertFalse(self.w.start("restore", {"name": "nextloom-20260101-000000.tar.gz", "services": ["a;b"]})["ok"])
        run.assert_not_called()

    def test_second_start_while_running_is_reported(self):
        self.w.target = wizard.Target("h", "u")
        with mock.patch.object(wizard.subprocess, "run", return_value=done(3, "", "is zaten suruyor")):
            r = self.w.start("update", {})
        self.assertEqual((r["ok"], r["running"]), (False, True))

    def test_ip_change_trusts_current_host_keys_for_new_address(self):
        self.w.target = wizard.Target("192.168.1.37", "u")
        hosts = self.dir / "known_hosts"
        hosts.write_text("192.168.1.10 ssh-ed25519 ESKIANAHTAR\n192.168.1.9 ssh-ed25519 BASKA\n")
        self.w.known_hosts = hosts

        def fake(argv, **kw):
            if "-R" in argv:
                keep = [ln for ln in hosts.read_text().splitlines() if not ln.startswith(argv[argv.index("-R") + 1] + " ")]
                hosts.write_text("".join(ln + "\n" for ln in keep))
                return done()
            return done(0, "ssh-ed25519 YENIANAHTAR root@s\n" if "ssh_host_" in argv[-1] else "")
        with mock.patch.object(wizard.subprocess, "run", side_effect=fake), mock.patch.object(wizard.time, "sleep"):
            self.assertTrue(self.w.ip_apply("192.168.1.10", "24", "192.168.1.1", "1.1.1.1")["ok"])
        text = hosts.read_text()
        self.assertIn("192.168.1.10 ssh-ed25519 YENIANAHTAR", text)
        self.assertNotIn("ESKIANAHTAR", text)
        self.assertIn("BASKA", text)

    def test_upload_is_written_aside_then_renamed(self):
        self.w.target = wizard.Target("h", "u")
        src = self.dir / "nextloom-20260101-000000.tar.gz"
        src.write_bytes(b"x")
        with mock.patch.object(wizard.subprocess, "run", return_value=done()) as run:
            self.assertTrue(self.w.upload_backup(str(src))["ok"])
        cmds = [" ".join(c.args[0]) for c in run.call_args_list]
        self.assertTrue(any(c.endswith("backups/.nextloom-20260101-000000.tar.gz.part") for c in cmds), cmds)
        self.assertTrue(cmds[-1].endswith("mv -f backups/.nextloom-20260101-000000.tar.gz.part backups/nextloom-20260101-000000.tar.gz"), cmds)

    def test_connect_script_has_root_fallback_and_valid_shell(self):
        script = wizard.connect_script(wizard.Target("h", "u"), Path("k.pub"))
        remote = [ln for ln in script.split("\r\n") if " -t u@h " in ln][0].split(' -t u@h "', 1)[1][:-1]
        self.assertIn("su -c", remote)
        self.assertNotIn('"', remote)

    def test_state_survives_restart(self):
        self.w.target = wizard.Target("h", "u")
        self.w.mark("docker")
        again = wizard.Wizard(self.dir, bundle=None)
        st = again.state()
        self.assertEqual((st["host"], st["user"], st["done"]), ("h", "u", ["docker"]))
        json.dumps(st)


if __name__ == "__main__":
    unittest.main()
