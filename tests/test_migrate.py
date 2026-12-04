import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from advparse import detect_home_user, remap_members, upload_backup_name  # noqa: E402

NAME = r"^(?:nextloom|homelab)-\d{8}-\d{6}\.tar\.gz(?:\.enc)?$"


class TestMigrate(unittest.TestCase):
    def test_detect_home_user(self):
        self.assertEqual(detect_home_user(["etc/ufw/user.rules", "home/homeuser/x"]), "homeuser")
        self.assertIsNone(detect_home_user(["etc/ufw/user.rules"]))

    def test_remap_is_anchored_and_idempotent(self):
        m = [{"name": "home/homeuser/ev-sunucusu/.env", "type": "reg"}]
        once = remap_members(m, "homeuser", "/home/homeuser-server")
        self.assertEqual(once[0]["name"], "home/homeuser-server/ev-sunucusu/.env")
        self.assertEqual(once[0]["source"], "home/homeuser/ev-sunucusu/.env")
        twice = remap_members(once, "homeuser", "/home/homeuser-server")
        self.assertEqual(twice[0]["name"], once[0]["name"])
        self.assertEqual(twice[0]["source"], "home/homeuser/ev-sunucusu/.env")

    def test_remap_hardlink_target_and_other_paths(self):
        out = remap_members([{"name": "home/a/l", "type": "hardlink", "linkname": "home/a/t"},
                             {"name": "etc/ufw/user.rules", "type": "reg"}], "a", "/home/b")
        self.assertEqual(out[0]["linkname"], "home/b/t")
        self.assertEqual(out[1]["name"], "etc/ufw/user.rules")

    def test_upload_backup_name(self):
        good = "nextloom-20261203-040026.tar.gz"
        self.assertEqual(upload_backup_name(good, 0), good)
        for bad in ("nextloom-20261203-040026 (1).tar.gz", "../../x", "", "a.tar.gz.enc"):
            out = upload_backup_name(bad, 0)
            self.assertRegex(out, NAME)
            self.assertNotIn("/", out)
        self.assertTrue(upload_backup_name("a.tar.gz.enc", 0).endswith(".enc"))


if __name__ == "__main__":
    unittest.main()


class TestMounts(unittest.TestCase):
    def test_real_mounts_only(self):
        from advparse import parse_real_mounts
        text = ("/dev/sda2 / ext4 rw 0 0\n/dev/sda1 /boot/efi vfat rw 0 0\n/dev/sda3 /depo ext4 rw 0 0\n"
                "tmpfs /run tmpfs rw 0 0\n/dev/loop0 /snap/x squashfs ro 0 0\n/dev/sdb1 /media/u/Yedek\\040Disk ntfs3 rw 0 0\n/dev/sda2 /var/lib/docker/x ext4 rw 0 0\n")
        self.assertEqual(parse_real_mounts(text), ["/", "/depo", "/media/u/Yedek Disk"])
