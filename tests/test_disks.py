import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import disks  # noqa: E402

FSTAB = """# /etc/fstab
UUID=441e-root /               ext4    errors=remount-ro 0       1
UUID=9166-depo /depo ext4 defaults,nofail 0 2
"""


def part(name, fstype=None, uuid=None, mount=None, **extra):
    return {"name": name, "path": f"/dev/{name}", "type": "part", "fstype": fstype, "uuid": uuid, "label": None,
            "size": 1000, "mountpoint": mount, "model": None, **extra}


def disk(name, children=None, **extra):
    d = {"name": name, "path": f"/dev/{name}", "type": "disk", "fstype": None, "uuid": None, "label": None,
         "size": 2000, "mountpoint": None, "model": "Model " + name, **extra}
    if children is not None:
        d["children"] = children
    return d


TREE = {"blockdevices": [
    disk("sda", [part("sda1", "vfat", "E525-9A00", "/boot/efi"), part("sda2", "ext4", "441e-root", "/"),
                 part("sda4", "ntfs", "AAAA-SYS")]),
    disk("sdb", [part("sdb1", "ntfs", "01D9ABCD", label="Filmler"), part("sdb2", "crypto_LUKS", "1111-2222"),
                 part("sdb3", "swap", "3333-4444"), part("sdb4", "BitLocker", "5555-6666")]),
    disk("sdc", fstype="exfat", uuid="ABCD-1234"),                       # bolumlenmemis ama bicimli
    disk("sdd"),                                                         # bos disk
    disk("sde", [part("sde1", "ext4", "9166-depo")]),                    # fstab'da kayitli, su an bagli degil
    disk("sdf", [part("sdf1", "ext4", "7777-8888", "/media/x/y")]),      # zaten bagli
    {"name": "sr0", "path": "/dev/sr0", "type": "rom", "fstype": "iso9660", "uuid": "2000-01", "size": 5, "mountpoint": None},
]}


class Candidates(unittest.TestCase):
    def setUp(self):
        self.found = disks.candidates(TREE, FSTAB)

    def test_only_unmounted_foreign_partitions_are_usable(self):
        self.assertEqual([c["uuid"] for c in self.found if c["usable"]], ["01D9ABCD", "ABCD-1234"])
        first = self.found[0]
        self.assertEqual((first["fstype"], first["label"], first["model"], first["size"]), ("ntfs", "Filmler", "Model sdb", 1000))

    def test_encrypted_and_blank_are_listed_with_a_reason(self):
        reasons = {c["device"]: c["reason"] for c in self.found if not c["usable"]}
        self.assertEqual(reasons, {"/dev/sdb2": "Şifreli disk desteklenmiyor.", "/dev/sdb4": "Şifreli disk desteklenmiyor.",
                                   "/dev/sdd": "Biçimlendirilmemiş."})

    def test_only_a_completely_blank_disk_can_be_formatted(self):
        self.assertEqual([c["device"] for c in self.found if c["format_id"]], ["/dev/sdd"])

    def test_format_id_changes_with_the_disk_behind_the_path(self):
        def fid(**extra):
            return disks.candidates({"blockdevices": [disk("sdd", **{"serial": "S1", "wwn": "W1", **extra})]}, "")[0]["format_id"]
        self.assertEqual(fid(), fid())
        for other in ({"serial": "S2"}, {"size": 3000}, {"wwn": "W2"}, {"model": "Baska"}):
            self.assertNotEqual(fid(), fid(**other), other)
        self.assertEqual(fid(size=0), "")   # bos kart okuyucu yuvasi
        self.assertEqual(fid(ro=True), "")


class Names(unittest.TestCase):
    def test_rules(self):
        self.assertIsNone(disks.name_error("Filmler_2-a", []))
        for bad in ("", "a b", "çizgi", "a/b", "..", "x" * 31, "global", "depo", "NextLoom-Downloads", "homes", "printers"):
            self.assertIsNotNone(disks.name_error(bad, []), bad)
        self.assertIsNotNone(disks.name_error("filmler", ["Filmler"]))


class Fstab(unittest.TestCase):
    def test_line_for_linux_and_windows_filesystems(self):
        self.assertEqual(disks.fstab_line("1234-abcd", "Yedek", "ext4", 1000, 1001),
                         "UUID=1234-abcd /mnt/nextloom/Yedek ext4 nofail,x-systemd.device-timeout=10,nosuid,nodev 0 0")
        self.assertEqual(disks.fstab_line("01D9ABCD", "Film", "ntfs", 1000, 1001),
                         "UUID=01D9ABCD /mnt/nextloom/Film ntfs-3g nofail,x-systemd.device-timeout=10,nosuid,nodev,uid=1000,gid=1001,umask=002 0 0")
        self.assertIn(" exfat nofail", disks.fstab_line("ABCD-1234", "E", "exfat", 1, 2))

    def test_line_rejects_odd_values(self):
        for uuid, name, fstype in (("x y", "a", "ext4"), ("1234-abcd", "a b", "ext4"), ("1234-abcd", "a", "btrfs")):
            with self.assertRaises(ValueError):
                disks.fstab_line(uuid, name, fstype, 1000, 1000)

    def test_add_then_remove_gives_back_the_original(self):
        line = disks.fstab_line("1234-abcd", "Yedek", "ext4", 1000, 1000)
        added = disks.fstab_add(FSTAB, line)
        self.assertTrue(added.endswith(line + "\n"))
        self.assertEqual(disks.fstab_remove(added, "Yedek"), FSTAB)

    def test_remove_touches_only_the_exact_mount_point(self):
        text = disks.fstab_add(FSTAB, disks.fstab_line("1234-abcd", "Yedek2", "ext4", 1, 1))
        self.assertEqual(disks.fstab_remove(text, "Yedek"), text)
        self.assertEqual(disks.fstab_remove(FSTAB, "depo"), FSTAB)


if __name__ == "__main__":
    unittest.main()
