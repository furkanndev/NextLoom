import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from advparse import (
    can_delete_ufw_rule,
    filter_log_lines,
    inspect_tar_units,
    is_secret_env_key,
    mask_env_list,
    merge_dotenv,
    parse_dotenv,
    parse_established_conns,
    parse_fail2ban_status,
    parse_findmnt_drives,
    parse_ufw_numbered,
    safe_compose_file,
    sanitize_docker_inspect,
    validate_ban_ip,
    validate_remote_backup,
    validate_tar_restore_paths,
    validate_ufw_rule_input,
)


class TestAdvParse(unittest.TestCase):
    def test_parse_findmnt_drives_filters_root_and_tmpfs(self):
        js = """{
          "filesystems": [
            {"target": "/", "source": "/dev/sda2", "fstype": "ext4", "uuid": "root-uuid", "avail": "20G", "size": "100G"},
            {"target": "/boot/efi", "source": "/dev/sda1", "fstype": "vfat", "uuid": "boot-uuid", "avail": "400M", "size": "500M"},
            {"target": "/run/user/1000", "source": "tmpfs", "fstype": "tmpfs", "uuid": "tmp-uuid", "avail": "1G", "size": "1G"},
            {"target": "/mnt/usb", "source": "/dev/sdb1", "fstype": "ext4", "uuid": "usb-1234", "avail": "500G", "size": "1T"}
          ]
        }"""
        drives = parse_findmnt_drives(js)
        self.assertEqual(len(drives), 1)
        self.assertEqual(drives[0]["target"], "/mnt/usb")
        self.assertEqual(drives[0]["uuid"], "usb-1234")

    def test_validate_remote_backup(self):
        err, cfg = validate_remote_backup({"mode": "usb", "uuid": "usb-1234", "subdir": "nextloom/backups", "retention": 7})
        self.assertIsNone(err)
        self.assertEqual(cfg["subdir"], "nextloom/backups")

        err, _ = validate_remote_backup({"mode": "usb", "uuid": "usb-1234", "subdir": "../escape"})
        self.assertIsNotNone(err)

        err, cfg = validate_remote_backup({"mode": "sftp", "host": "nas.local", "port": 22, "user": "backup", "remote_dir": "/volume1/nextloom", "retention": 14})
        self.assertIsNone(err)
        self.assertEqual(cfg["host"], "nas.local")

        err, _ = validate_remote_backup({"mode": "sftp", "host": "bad host;rm", "user": "backup", "remote_dir": "/bk"})
        self.assertIsNotNone(err)
        err, _ = validate_remote_backup({"mode": "sftp", "host": "nas.local", "user": "backup", "remote_dir": "-oProxyCommand=x"})
        self.assertIsNotNone(err)

    def test_inspect_tar_units_and_restore_safety(self):
        units = [
            {"id": "vaultwarden", "label": "Vaultwarden", "prefixes": ["home/homeuser/ev-sunucusu/vaultwarden-data"], "service": "vaultwarden"},
            {"id": "hlapp-memos", "label": "Memos", "prefixes": ["home/homeuser/ev-sunucusu/apps/memos"], "service": "hlapp-memos"},
        ]
        members = [
            {"name": "home/homeuser/ev-sunucusu/vaultwarden-data/db.sqlite3", "size": 4096, "type": "reg"},
            {"name": "home/homeuser/ev-sunucusu/apps/memos/memos_prod.db", "size": 2048, "type": "reg"},
        ]
        summary = inspect_tar_units(members, units)
        self.assertEqual(len(summary), 2)
        self.assertEqual(summary[0]["bytes"], 4096)

        safe_m = [
            {"name": "home/homeuser/ev-sunucusu/apps/memos/a", "type": "reg"},
            {"name": "home/homeuser/ev-sunucusu/apps/memos/link", "type": "symlink", "linkname": "a"},
        ]
        sel, errs = validate_tar_restore_paths(safe_m, ["home/homeuser/ev-sunucusu/apps/memos"])
        self.assertEqual(len(sel), 2)
        self.assertEqual(errs, [])

        bad_m = [
            {"name": "home/homeuser/ev-sunucusu/apps/memos/../../etc/passwd", "type": "reg"},
            {"name": "home/homeuser/ev-sunucusu/apps/memos/evil", "type": "symlink", "linkname": "/etc/shadow"},
        ]
        _, errs2 = validate_tar_restore_paths(bad_m, ["home/homeuser/ev-sunucusu/apps/memos"])
        self.assertEqual(len(errs2), 2)

    def test_ufw_numbered_and_anti_lockout(self):
        txt = """Status: active
Default: deny (incoming), allow (outgoing), disabled (routed)
     To                         Action      From
     --                         ------      ----
[ 1] 22/tcp                     ALLOW IN    192.168.1.0/24             # SSH
[ 2] 18000/tcp                  ALLOW IN    Anywhere                   # NextLoom
[ 3] 18000/tcp (v6)             ALLOW IN    Anywhere (v6)
"""
        res = parse_ufw_numbered(txt)
        self.assertTrue(res["active"])
        self.assertEqual(res["default_in"], "deny")
        self.assertEqual(len(res["rules"]), 3)
        self.assertEqual(len(res["open_any"]), 1)

        # Cannot delete sole SSH or Panel rule
        self.assertIsNotNone(can_delete_ufw_rule(res["rules"], True, 1, 22, 18000))
        self.assertIsNotNone(can_delete_ufw_rule(res["rules"], True, 2, 22, 18000))
        # Can delete v6 rule if v4 exists (v6 not blocked by v4-only rule check)
        self.assertIsNone(can_delete_ufw_rule(res["rules"], True, 3, 22, 18000))

    def test_fail2ban_conns_and_validators(self):
        jails = "Status\n|- Number of jail:\t1\n`- Jail list:\tsshd\n"
        jout = {"sshd": "Status for the jail: sshd\n|- Currently banned:\t2\n|- Total banned:\t9\n`- Banned IP list:\t1.2.3.4 5.6.7.8\n"}
        f2b = parse_fail2ban_status(jails, jout)
        self.assertEqual(f2b[0]["banned_ips"], ["1.2.3.4", "5.6.7.8"])

        ss_out = 'ESTAB 0 0 192.168.1.10:445 192.168.1.20:51234 users:(("smbd",pid=900,fd=12))\n'
        conns = parse_established_conns(ss_out)
        self.assertEqual(conns, [{"port": 445, "local": "192.168.1.10", "peer": "192.168.1.20", "proc": "smbd"}])

        err, rule = validate_ufw_rule_input("8080", "tcp", "allow", "cidr", "192.168.1.50/24", "Web")
        self.assertIsNone(err)
        self.assertEqual(rule["cidr"], "192.168.1.0/24")

        self.assertIsNotNone(validate_ban_ip("127.0.0.1"))
        self.assertIsNotNone(validate_ban_ip("192.168.1.20", client_ip="192.168.1.20"))
        self.assertIsNone(validate_ban_ip("203.0.113.10", client_ip="192.168.1.20"))

    def test_docker_env_masking_merge_and_logs(self):
        self.assertTrue(is_secret_env_key("DB_PASSWORD"))
        self.assertTrue(is_secret_env_key("API_TOKEN"))
        self.assertFalse(is_secret_env_key("TZ"))

        masked = mask_env_list(["TZ=Europe/Istanbul", "DB_PASSWORD=supersecret"])
        self.assertEqual(masked, [
            {"key": "TZ", "value": "Europe/Istanbul", "masked": False},
            {"key": "DB_PASSWORD", "value": "", "masked": True},
        ])

        orig = "# comment\nTZ=Europe/Istanbul\nDB_PASSWORD=supersecret\n"
        parsed = parse_dotenv(orig)
        self.assertEqual(parsed[1]["masked"], True)

        # Updating TZ while leaving masked DB_PASSWORD blank preserves secret
        err, new_txt, changed = merge_dotenv(orig, [
            {"key": "TZ", "value": "UTC"},
            {"key": "DB_PASSWORD", "value": ""},
        ])
        self.assertIsNone(err)
        self.assertEqual(changed, ["TZ"])
        self.assertIn("DB_PASSWORD=supersecret", new_txt)
        self.assertIn("TZ=UTC", new_txt)

        insp = sanitize_docker_inspect({
            "Image": "sha256:1234567890abcdef",
            "RestartCount": 2,
            "Config": {"Image": "nginx:latest", "Env": ["SECRET_KEY=abc", "PORT=80"]},
            "HostConfig": {"RestartPolicy": {"Name": "unless-stopped"}},
            "State": {"OOMKilled": True, "ExitCode": 137},
            "Mounts": [{"Type": "bind", "Source": "/a", "Destination": "/b", "RW": True}],
            "NetworkSettings": {"Networks": {"bridge": {"IPAddress": "172.17.0.2", "Gateway": "172.17.0.1"}}, "Ports": {}},
        })
        self.assertTrue(insp["oom_killed"])
        self.assertEqual(insp["env"][0], {"key": "SECRET_KEY", "value": "", "masked": True})

        logs = "INFO ok\nERROR failed to connect\nWARN slow disk\n"
        self.assertEqual(filter_log_lines(logs, errors_only=True), "ERROR failed to connect\nWARN slow disk")
        self.assertEqual(filter_log_lines(logs, query="slow"), "WARN slow disk")

        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            wd = home / "apps" / "memos"
            wd.mkdir(parents=True)
            f = wd / "docker-compose.yml"
            f.write_text("services: {}\n")
            self.assertEqual(safe_compose_file(str(f), str(wd), str(home)), f.resolve())
            self.assertIsNone(safe_compose_file(str(home / "other"), str(wd), str(home)))

    def test_version_extraction(self):
        from advparse import extract_container_version, image_tag

        self.assertEqual(image_tag("ghcr.io/immich-app/immich-server:v3@sha256:abc"), "v3")
        self.assertEqual(image_tag("localhost:5000/myapp"), None)
        self.assertEqual(image_tag("caddy:2"), "2")

        self.assertEqual(
            extract_container_version({
                "Image": "ghcr.io/immich-app/immich-server:v3",
                "Labels": "org.opencontainers.image.title=immich,org.opencontainers.image.version=v3.4.1",
            }),
            "v3.4.1",
        )
        self.assertEqual(
            extract_container_version({
                "Image": "lscr.io/linuxserver/jellyfin:latest",
                "Labels": "build_version=Linuxserver.io version:- 10.10.3ubu2404-ls45 Build-date:- 2026-01-01",
            }),
            "10.10.3ubu2404-ls45",
        )
        self.assertEqual(
            extract_container_version({
                "Image": "caddy:2",
                "Labels": "com.docker.compose.service=caddy,version=",
            }),
            "2",
        )


if __name__ == "__main__":
    unittest.main()
