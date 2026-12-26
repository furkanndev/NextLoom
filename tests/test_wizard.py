import io
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))

import make_bundle  # noqa: E402
import wizard  # noqa: E402


def done(rc=0, out="", err=""):
    return subprocess.CompletedProcess([], rc, out, err)


class TestWizard(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.w = wizard.Wizard(self.dir, bundle=None)

    def test_password_status(self):
        self.w.target = wizard.Target("h", "u")
        for res, want in ((done(0, "YES\n"), (True, True)), (done(0, "NO\n"), (True, False)), (done(255, "", "x"), (False, False))):
            with mock.patch.object(wizard.subprocess, "run", return_value=res) as run:
                got = self.w.password_status()
            self.assertEqual((got["ok"], got["set"]), want)
        remote = run.call_args.args[0][-1]
        self.assertIn("layout", remote)
        self.assertNotIn(".nextloom", remote)

    def services_run(self, start_rc=0, state="none", request_rc=0):
        """services_start'i sahte ssh ile calistirir: (sonuc, [(uzak komut, stdin)])."""
        self.w.target = wizard.Target("h", "u")
        seen = []

        def fake(argv, **kw):
            remote = argv[-1]
            seen.append((remote, kw.get("input")))
            if "run.sh status" in remote:
                return done(0, json.dumps({"state": state, "rc": None, "log": ""}) + "\n")
            if "run.sh start" in remote:
                return done(start_rc, "", "is zaten suruyor" if start_rc == 3 else "baska adim")
            return done(request_rc, "", "x")
        with mock.patch.object(wizard.subprocess, "run", side_effect=fake):
            res = self.w.services_start({"services": ["samba"], "samba_user": "ali", "samba_pass": "cok-gizli-parola"})
        return res, seen

    def test_services_request_travels_only_on_stdin(self):
        res, seen = self.services_run()
        self.assertEqual((res["ok"], res["running"]), (True, True))
        self.assertEqual([r.split()[-1] if "basestack" in r else r.split()[2] for r, _ in seen], ["status", "request", "start"])
        for remote, _ in seen:
            self.assertNotIn("cok-gizli-parola", remote)
        sent = [i for _, i in seen if i]
        self.assertEqual(json.loads(sent[0])["samba_pass"], "cok-gizli-parola")
        self.w.save()
        self.assertNotIn("cok-gizli-parola", (self.dir / "wizard.json").read_text())

    def test_services_job_is_not_started_without_a_request(self):
        res, seen = self.services_run(request_rc=1)
        self.assertFalse(res["ok"])
        self.assertFalse([r for r, _ in seen if "run.sh start" in r])

    def test_services_request_is_dropped_when_the_job_cannot_start(self):
        res, seen = self.services_run(start_rc=5)
        self.assertEqual((res["ok"], res["running"]), (False, False))
        self.assertTrue(seen[-1][0].endswith("basestack.py drop-request"))

    def test_running_services_job_keeps_its_request(self):
        res, seen = self.services_run(state="running")
        self.assertEqual((res["ok"], res["running"]), (False, True))
        self.assertEqual(len(seen), 1)
        res, seen = self.services_run(start_rc=3)
        self.assertEqual((res["ok"], res["running"]), (False, True))
        self.assertFalse([r for r, _ in seen if "drop-request" in r])

    def test_services_status_reads_the_server(self):
        self.w.target = wizard.Target("h", "u")
        with mock.patch.object(wizard.subprocess, "run", return_value=done(0, '{"state": "fresh", "services": []}\n')):
            self.assertEqual(self.w.services_status(), {"ok": True, "state": "fresh", "services": []})
        with mock.patch.object(wizard.subprocess, "run", return_value=done(1, "", "yok")):
            self.assertFalse(self.w.services_status()["ok"])
        self.assertEqual(wizard.STEPS.index("services"), wizard.STEPS.index("projects") - 1)
        self.assertEqual(wizard.STEPS.index("projects"), wizard.STEPS.index("firewall") - 1)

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
        self.assertEqual([c.kwargs["input"] for c in run.call_args_list if c.kwargs.get("input")], [b"cok-gizli-parola\n"])
        self.w.save()
        self.assertNotIn("cok-gizli-parola", (self.dir / "wizard.json").read_text())

    def test_direct_pc_never_guesses_the_adapter(self):
        for names in ("", "Ethernet\nEthernet 2\n", "x'; calc\n"):
            with mock.patch.object(wizard.subprocess, "run", return_value=done(0, names)) as run:
                self.assertFalse(self.w.direct_pc()["ok"], names)
            self.assertEqual(run.call_count, 1, names)   # netsh'e hic gidilmez
        with mock.patch.object(wizard.subprocess, "run", side_effect=[done(0, "Ethernet\n"), done(0, "169.254.1.1\n"), done(), done(0, "10.10.10.2\n")]) as run:
            self.assertTrue(self.w.direct_pc()["ok"])
        self.assertIn('name="Ethernet" static 10.10.10.2', run.call_args_list[2].args[0][-1])

    def test_direct_pc_does_not_ask_again_when_the_address_is_set(self):
        with mock.patch.object(self.w, "_powershell", side_effect=[done(0, "Ethernet\n"), done(0, "10.10.10.2\n")]) as ps:
            self.assertTrue(self.w.direct_pc()["ok"])
        self.assertFalse([c for c in ps.call_args_list if "RunAs" in c.args[0]])

    def test_direct_both_sets_server_then_this_computer(self):
        calls = []
        with mock.patch.object(self.w, "direct_set", side_effect=lambda *a: calls.append(a) or {"ok": True}), \
                mock.patch.object(self.w, "direct_pc", side_effect=lambda ip: calls.append(ip) or {"ok": True, "adapter": "Ethernet"}):
            self.assertEqual(self.w.direct_both("10.5.5.1", "10.5.5.2"), {"ok": True, "server": True})
        self.assertEqual(calls, [(True, "10.5.5.1", "10.5.5.2"), "10.5.5.2"])

    def test_direct_addresses_are_checked(self):
        self.assertEqual(wizard.direct_error("10.5.5.1", "10.5.5.2", "192.168.1.10/24"), "")
        for ip, pc, lan in (("x", "10.5.5.2", ""), ("8.8.8.1", "8.8.8.2", ""), ("10.5.5.1", "10.5.6.2", ""), ("10.5.5.1", "10.5.5.1", ""),
                            ("10.5.5.0", "10.5.5.2", ""), ("10.5.5.1", "10.5.5.255", ""), ("192.168.1.5", "192.168.1.6", "192.168.1.10/24")):
            self.assertTrue(wizard.direct_error(ip, pc, lan), (ip, pc, lan))

    def test_direct_set_sends_chosen_addresses_only_to_a_script_that_knows_them(self):
        for status, sent in (({"custom": True, "ip": "10.10.10.1", "pc": "10.10.10.2"}, True), ({"ip": "10.10.10.1", "pc": "10.10.10.2"}, False)):
            with mock.patch.object(self.w, "direct_status", return_value=status), mock.patch.object(self.w, "_ssh", return_value=done()) as ssh:
                self.assertEqual(self.w.direct_set(True, "10.5.5.1", "10.5.5.2")["ok"], sent)
            self.assertEqual(ssh.called, sent)
        self.assertFalse(self.w.direct_set(True, "10.5.5.1; reboot", "10.5.5.2")["ok"])

    def test_direct_pc_uses_the_chosen_address_and_rejects_text(self):
        with mock.patch.object(self.w, "_powershell", side_effect=[done(0, "Ethernet\n"), done(), done(), done(0, "10.5.5.2\n")]) as ps:
            self.assertTrue(self.w.direct_pc("10.5.5.2")["ok"])
        self.assertIn("static 10.5.5.2 255.255.255.0", ps.call_args_list[2].args[0])
        with mock.patch.object(self.w, "_powershell") as ps:
            self.assertFalse(self.w.direct_pc("10.5.5.2' & calc")["ok"])
        ps.assert_not_called()

    def test_direct_mount_uses_the_servers_cable_address(self):
        for ip, ok in (("10.5.5.1", True), ("10.5.5.1 & calc", False)):
            with mock.patch.object(self.w, "direct_status", return_value={"ok": True, "smb_user": "u", "ip": ip}), mock.patch.object(wizard.subprocess, "Popen") as popen:
                self.assertEqual(self.w.direct_mount("T", "NextLoom-Downloads")["ok"], ok)
            self.assertEqual(popen.called, ok)
            if ok:
                self.assertIn(chr(92) * 2 + "10.5.5.1" + chr(92), popen.call_args.args[0][-1])

    def test_direct_both_says_which_end_failed(self):
        with mock.patch.object(self.w, "direct_set", return_value={"ok": False, "error": "x"}), mock.patch.object(self.w, "direct_pc") as pc:
            self.assertEqual(self.w.direct_both(), {"ok": False, "server": False, "error": "x"})
        pc.assert_not_called()
        with mock.patch.object(self.w, "direct_set", return_value={"ok": True}), mock.patch.object(self.w, "direct_pc", return_value={"ok": False, "error": "y"}):
            self.assertEqual(self.w.direct_both(), {"ok": False, "server": True, "error": "y"})

    def test_direct_mount_rejects_shell_text_from_server(self):
        for user in ("", "a & calc", "x|y"):
            with mock.patch.object(self.w, "direct_status", return_value={"ok": True, "smb_user": user}),                     mock.patch.object(wizard.subprocess, "Popen") as popen:
                self.assertFalse(self.w.direct_mount("T", "NextLoom-Downloads")["ok"], user)
            popen.assert_not_called()
        with mock.patch.object(self.w, "direct_status", return_value={"ok": True, "smb_user": "homeuser"}),                 mock.patch.object(wizard.subprocess, "Popen") as popen:
            self.assertTrue(self.w.direct_mount("T", "NextLoom-Downloads")["ok"])
        self.assertIn("net use T: " + chr(92) * 2 + "10.10.10.1" + chr(92) + "NextLoom-Downloads * /user:homeuser", popen.call_args.args[0][-1])

    def test_net_use_console_does_not_go_through_start(self):
        # 'start SMB cmd.exe ...': Python SMB'yi tirnaksiz gecirir, start da onu program adi sanir ("Windows cannot find 'SMB'")
        with mock.patch.object(self.w, "direct_status", return_value={"ok": True, "smb_user": "homeuser"}),                 mock.patch.object(wizard.subprocess, "Popen") as popen:
            self.w.direct_mount("T", "NextLoom-Downloads")
        self.assertEqual(popen.call_args.args[0][:2], ["cmd.exe", "/k"])
        self.assertEqual(popen.call_args.kwargs["creationflags"], wizard.NEW_CONSOLE)

    def test_mount_without_cable_uses_the_samba_user(self):
        # Samba kullanicisi SSH kullanicisindan farklidir; sunucudan okunamazsa ya da guvensizse SSH kullanicisina dusulur
        self.w.target = wizard.Target("192.168.1.10", "homeuser-server")
        for host, status, user in (("192.168.1.10", {"on": False, "smb_user": "homeuser"}, "homeuser"),
                                   ("192.168.1.10", {"on": False, "smb_user": "a & calc"}, "homeuser-server"),
                                   ("192.168.1.10", {"on": False}, "homeuser-server"),
                                   ("10.0.0.9", {"on": False, "smb_user": "homeuser"}, "homeuser-server")):   # baska sunucu profili
            with mock.patch.object(self.w, "direct_status", return_value=status), mock.patch.object(wizard.subprocess, "Popen") as popen:
                self.assertTrue(self.w.mount(host, "T", "NextLoom-Downloads", "homeuser-server"))
            command = popen.call_args.args[0][-1]
            self.assertIn(chr(92) * 2 + host + chr(92) + "NextLoom-Downloads * /user:" + user + " /persistent", command)
            self.assertNotIn("calc", command)

    def test_mount_says_what_happened_and_opens_the_drive(self):
        with mock.patch.object(wizard.subprocess, "Popen") as popen:
            self.w.mount("10.0.0.9", "T", "NextLoom-Downloads", "homeuser")
        command = popen.call_args.args[0][-1]
        self.assertIn("/persistent:yes && (explorer T:" + chr(92) + " & echo BAGLANDI", command)
        self.assertIn(") || echo BAGLANAMADI", command)

    def depo_command(self, free, drive="T"):
        self.w.target = wizard.Target("10.0.0.9", "u")
        with mock.patch.object(self.w, "direct_status", return_value={"ok": True, "on": False, "smb_user": "homeuser", "depo": True}), \
                mock.patch.object(self.w, "_depo_letter_free", return_value=free), mock.patch.object(wizard.subprocess, "Popen") as popen:
            self.w.mount("10.0.0.9", drive, "NextLoom-Downloads", "homeuser")
        return popen.call_args.args[0][-1]

    def test_depo_is_mapped_after_downloads(self):
        command = self.depo_command(free=True)
        self.assertIn(r"net use P: \\10.0.0.9\Depo /persistent:yes", command)
        self.assertEqual(command.count(" * /user:"), 1)
        # P: eski kullaniciyla bagliyken ayni sunucuya yeni adla baglanilamaz (Windows 1219): once o da ayrilir
        self.assertLess(command.index("net use P: /delete"), command.index(" * /user:"))
        self.assertLess(command.index(r"\NextLoom-Downloads"), command.index(r"\Depo"))

    def test_depo_letter_in_use_is_left_alone(self):
        for command in (self.depo_command(free=False), self.depo_command(free=True, drive="P")):
            self.assertNotIn(r"\Depo", command)
            self.assertNotIn("Depo /persistent", command)
            self.assertIn("P: harfi dolu", command)
        self.assertNotIn("net use P:", self.depo_command(free=False))

    def test_depo_letter_ownership(self):
        self.w.target = wizard.Target("192.168.1.10", "u")
        ours = "Local name        P:\nRemote name       \\\\10.10.10.1\\Depo\n"
        other = "Local name        P:\nRemote name       \\\\nas\\Depo\n"
        for rc, out, exists, free in ((0, ours, True, True), (0, other, True, False), (2, "", False, True), (2, "", True, False)):
            with mock.patch.object(wizard.subprocess, "run", return_value=done(rc, out)), mock.patch.object(wizard.os.path, "exists", return_value=exists):
                self.assertEqual(self.w._depo_letter_free("192.168.1.10"), free, (rc, out, exists))

    def test_next_build(self):
        self.assertEqual(make_bundle.next_build("1.7.2", self.dir), 1)
        for name in ("NextLoom-1.7.1-build9.exe", "NextLoom-1.7.20.exe"):
            (self.dir / name).write_text("")
        self.assertEqual(make_bundle.next_build("1.7.2", self.dir), 1)
        (self.dir / "NextLoom-1.7.2.exe").write_text("")
        self.assertEqual(make_bundle.next_build("1.7.2", self.dir), 2)
        (self.dir / "NextLoom-1.7.2-build5.exe").write_text("")
        self.assertEqual(make_bundle.next_build("1.7.2", self.dir), 6)

    def test_bundle_carries_the_build_number(self):
        # numarasiz paket de BUILD yazar (bos): sunucuda onceki derlemenin numarasi kalmasin
        for number, text in ((4, b"4"), (None, b"")):
            with mock.patch.object(make_bundle, "OUT", self.dir / "x.run"):
                data = make_bundle.build(number).read_bytes()
            with tarfile.open(fileobj=io.BytesIO(data[data.index(b"\n__PAYLOAD__\n") + 13:]), mode="r:gz") as tar:
                self.assertEqual(tar.extractfile("nextloom/app/BUILD").read(), text)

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

    def test_password_before_panel_install_gives_plain_message(self):
        self.w.target = wizard.Target("h", "u")
        with mock.patch.object(wizard.subprocess, "run", return_value=done(0, "YOK\n")) as run:
            r = self.w.set_panel_password("cok-gizli-parola")
        self.assertFalse(r["ok"])
        self.assertIn("Paneli kur", r["error"])
        self.assertEqual(run.call_count, 1)

    def test_upload_is_written_aside_then_renamed(self):
        self.w.target = wizard.Target("h", "u")
        src = self.dir / "nextloom-20260101-000000.tar.gz"
        src.write_bytes(b"x")
        proc = mock.MagicMock(returncode=0)
        proc.communicate.return_value = (b"", b"")
        with mock.patch.object(wizard.subprocess, "run", return_value=done(0, "1\n")) as run, \
                mock.patch.object(wizard.subprocess, "Popen", return_value=proc) as popen:
            self.assertTrue(self.w.upload_backup(str(src))["ok"])
        self.assertIn("nextloom/backups/.nextloom-20260101-000000.tar.gz.part", popen.call_args.args[0][-1])
        proc.stdin.write.assert_called_once_with(b"x")
        self.assertEqual(self.w.upload_progress(), {"sent": 1, "total": 1})
        cmds = [" ".join(c.args[0]) for c in run.call_args_list]
        self.assertTrue(cmds[-1].endswith("mv -f nextloom/backups/.nextloom-20260101-000000.tar.gz.part nextloom/backups/nextloom-20260101-000000.tar.gz"), cmds)

    def test_connect_script_has_root_fallback_and_valid_shell(self):
        script = wizard.connect_script(wizard.Target("h", "u"), Path("k.pub"))
        remote = [ln for ln in script.split("\r\n") if " -t u@h " in ln][0].split(' -t u@h "', 1)[1][:-1]
        self.assertIn("su -c", remote)
        self.assertNotIn('"', remote)

    def test_incomplete_upload_is_not_moved_into_place(self):
        self.w.target = wizard.Target("h", "u")
        src = self.dir / "nextloom-20260101-000000.tar.gz"
        src.write_bytes(b"xyz")
        proc = mock.MagicMock(returncode=0)
        proc.communicate.return_value = (b"", b"")
        with mock.patch.object(wizard.subprocess, "run", return_value=done(0, "1\n")) as run, mock.patch.object(wizard.subprocess, "Popen", return_value=proc):
            self.assertFalse(self.w.upload_backup(str(src))["ok"])
        self.assertFalse(any(" mv " in " ".join(c.args[0]) for c in run.call_args_list))

    def test_restore_passes_stopped_services(self):
        args = self.w._job_args("restore", {"name": "nextloom-20260101-000000.tar.gz", "services": ["a"], "stopped": ["b", "c"]})
        self.assertEqual(args[-4:], ["--services", "a", "--stopped", "b,c"])
        self.assertIsNone(self.w._job_args("restore", {"name": "nextloom-20260101-000000.tar.gz", "services": ["a"], "stopped": ["b;id"]}))

    def test_lid_setting_uses_script(self):
        self.w.target = wizard.Target("h", "u")
        with mock.patch.object(wizard.subprocess, "run", return_value=done(0, '{"on": true}\n')) as run:
            self.assertEqual(self.w.lid_status(), {"ok": True, "on": True})
            self.assertTrue(self.w.lid_set(False)["ok"])
        self.assertTrue(run.call_args.args[0][-1].endswith("lid.sh off"))

    def test_state_survives_restart(self):
        self.w.target = wizard.Target("h", "u")
        self.w.mark("docker")
        again = wizard.Wizard(self.dir, bundle=None)
        st = again.state()
        self.assertEqual((st["host"], st["user"], st["done"]), ("h", "u", ["docker"]))
        json.dumps(st)

    # ---- Projelerim adimi: gercek gecici git deposuyla
    def repo(self, name="Şarkı Listem", dockerfile="FROM a\nEXPOSE 1\nFROM b\nEXPOSE 8000/tcp\n", commit=True):
        d = self.dir / name
        d.mkdir()
        git = lambda *a: subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)   # noqa: E731
        git("init", "-q")
        (d / "main.txt").write_bytes(b"bir\n")
        if dockerfile:
            (d / "Dockerfile").write_text(dockerfile)
        if commit:
            git("add", ".")
            git("commit", "-qm", "ilk")
        return d

    def send(self, d, size=None, receive=None):
        """project_send'i sahte ssh ile calistirir; (sonuc, giden zip, incoming.py'nin stdin'i, uzak komutlar)."""
        self.w.target = wizard.Target("h", "u")
        got, real = {"remote": []}, subprocess.run

        def upload(src, dest):
            got["zip"], got["dest"] = src.read_bytes(), dest
            return done()

        def run(argv, **kw):
            if "ssh" not in Path(argv[0]).name:
                return real(argv, **kw)
            got["remote"].append(argv[-1])
            if "stat -c" in argv[-1]:
                return done(0, f"{len(got['zip']) if size is None else size}\n")
            if "incoming.py" in argv[-1]:
                got["meta"] = json.loads(kw["input"])
                return receive or done(0, '{"id": "x", "where": "inbox"}\n')
            return done()
        with mock.patch.object(wizard.subprocess, "run", side_effect=run), mock.patch.object(self.w, "_send_file", side_effect=upload):
            return self.w.project_send(str(d)), got

    def test_project_sends_only_the_last_commit(self):
        d = self.repo()
        self.assertTrue(self.w.project_add(str(d))["ok"])
        (d / "gizli.env").write_text("PAROLA=1")
        (d / "main.txt").write_text("iki")
        [p] = self.w.projects()
        self.assertEqual((p["ok"], p["port"], p["dirty"], p["name"]), (True, 8000, 2, "Şarkı Listem"))
        res, got = self.send(d)
        self.assertEqual((res["ok"], res["where"]), (True, "inbox"))
        with zipfile.ZipFile(io.BytesIO(got["zip"])) as z:
            self.assertEqual(sorted(n for n in z.namelist() if not n.endswith("/")), ["proje/Dockerfile", "proje/main.txt"])
            self.assertEqual(z.read("proje/main.txt"), b"bir\n")
        self.assertEqual((got["meta"]["name"], got["meta"]["port"], got["meta"]["build"]), ("Şarkı Listem", 8000, 1))
        self.assertFalse([r for r in got["remote"] if "Listem" in r])   # ad kabuk komutuna girmez

    def test_incomplete_project_upload_is_not_received(self):
        d = self.repo()
        self.w.project_add(str(d))
        res, got = self.send(d, size=1)
        self.assertFalse(res["ok"])
        self.assertNotIn("meta", got)

    def test_server_refusal_is_shown(self):
        d = self.repo()
        self.w.project_add(str(d))
        res, _ = self.send(d, receive=done(1, "", "Bu uygulama sunucuda zaten kurulu"))
        self.assertEqual((res["ok"], res["error"]), (False, "Bu uygulama sunucuda zaten kurulu"))

    def test_project_needs_commit_dockerfile_and_port(self):
        plain = self.dir / "duz"
        plain.mkdir()
        for d, want in ((plain, "commit"), (self.repo("bos", commit=False), "commit"), (self.repo("dosyasiz", dockerfile=""), "Dockerfile yok")):
            got = self.w.project_add(str(d))
            self.assertFalse(got["ok"])
            self.assertIn(want, got["error"])
        d = self.repo("portsuz", dockerfile="FROM x\n")
        self.assertTrue(self.w.project_add(str(d))["ok"])
        self.assertIn("portunu", self.send(d)[0]["error"])
        for bad in ("0", "70000", "abc"):
            self.assertFalse(self.w.project_port(str(d), bad)["ok"])
        self.assertTrue(self.w.project_port(str(d), "5000")["ok"])
        self.assertEqual(self.send(d)[1]["meta"]["port"], 5000)

    def test_project_list_survives_restart_reset_and_missing_folders(self):
        d = self.repo("Listem")
        self.w.project_add(str(d))
        (self.dir / "alt").mkdir()
        twin = self.dir / "alt" / "listem"
        self.repo("kopya").rename(twin)
        self.assertIn("zaten var", self.w.project_add(str(twin))["error"])
        self.w.reset()
        d.rename(self.dir / "tasindi")
        again = wizard.Wizard(self.dir, bundle=None)
        self.assertIsNone(again.target)
        [p] = again.projects()
        self.assertEqual((p["ok"], p["name"]), (False, "Listem"))
        self.assertIn("bulunamadı", p["error"])
        again.project_remove(str(d))
        self.assertEqual(again.projects(), [])


if __name__ == "__main__":
    unittest.main()
