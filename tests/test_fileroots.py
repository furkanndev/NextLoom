"""Dosya yoneticisinin iki koku: indirilenler ve (varsa) "Depo" adiyla gorunen depo diski."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import fileroots


class FileRoots(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.main, self.depo = self.t / "downloads", self.t / "depo"
        (self.main / "a").mkdir(parents=True)
        (self.depo / "photos").mkdir(parents=True)
        self.r = fileroots.Roots(self.main, self.depo)

    def test_paths_resolve_into_the_right_root_and_back(self):
        for rel, want in (("", self.main), ("a/x.txt", self.main / "a" / "x.txt"), ("/a", self.main / "a"),
                          ("Depo", self.depo), ("Depo/photos/y.jpg", self.depo / "photos" / "y.jpg")):
            self.assertEqual(self.r.safe(rel), want, rel)
            self.assertEqual(self.r.rel(want), rel.lstrip("/"))
        self.assertEqual(self.r.base(self.depo / "photos"), self.depo)
        self.assertEqual(self.r.base(self.main / "a"), self.main)
        self.assertTrue(self.r.is_root(self.main) and self.r.is_root(self.depo))
        self.assertFalse(self.r.is_root(self.depo / "photos"))

    def test_escapes_are_refused_in_both_roots(self):
        for rel in ("..", "../x", "a/../../x", "Depo/..", "Depo/../downloads", "Depo/photos/../../x"):
            self.assertIsNone(self.r.safe(rel), rel)
        # silme/ad degistirme yolu: son parca ".." ise kok klasorun kendisi hedeflenebilirdi
        for rel in ("a/..", "Depo/photos/..", "", "Depo"):
            self.assertIsNone(self.r.safe(rel, parent_only=True), rel)

    @unittest.skipIf(os.name == "nt", "sembolik baglanti")
    def test_symlink_cannot_leave_its_root(self):
        os.symlink(self.t, self.depo / "disari")
        os.symlink(self.depo, self.main / "depoya")
        self.assertIsNone(self.r.safe("Depo/disari/x"))
        self.assertIsNone(self.r.safe("depoya/photos"))

    def test_without_a_depot_disk_the_name_is_an_ordinary_folder(self):
        for depo in (None, self.t / "yok"):
            r = fileroots.Roots(self.main, depo)
            self.assertIsNone(r.depot())
            self.assertEqual(r.safe("Depo"), self.main / "Depo")

    def test_a_real_folder_with_the_same_name_is_not_hidden(self):
        (self.main / "Depo").mkdir()
        self.assertIsNone(self.r.depot())
        self.assertEqual(self.r.safe("Depo"), self.main / "Depo")

    def test_added_folders_appear_by_name_only_while_mounted(self):
        usb = self.t / "usb"
        (usb / "film").mkdir(parents=True)
        mounted = [True]
        r = fileroots.Roots(self.main, None, lambda: [("Yedek Disk", usb)] if mounted[0] else [])
        self.assertEqual(r.safe("Yedek Disk/film"), usb / "film")
        self.assertEqual(r.rel(usb / "film"), "Yedek Disk/film")
        self.assertEqual((r.base(usb / "film"), r.is_root(usb)), (usb, True))
        self.assertIsNone(r.safe("Yedek Disk/.."))
        mounted[0] = False
        self.assertEqual(r.safe("Yedek Disk"), self.main / "Yedek Disk")

    def test_depot_can_have_another_name(self):
        name = ["Arşiv"]
        r = fileroots.Roots(self.main, self.depo, name=lambda: name[0])
        self.assertEqual(r.safe("Arşiv/photos"), self.depo / "photos")
        self.assertEqual(r.rel(self.depo / "photos"), "Arşiv/photos")
        self.assertEqual(r.safe("Depo"), self.main / "Depo")
        (self.main / "Arşiv").mkdir()   # gercek klasor golgelenmez
        self.assertIsNone(r.depot())

    def test_folder_names(self):
        for good in ("Depo2", "Yedek Disk", "Filmler"):
            self.assertIsNone(fileroots.name_error(good, []), good)
        for bad in ("", " ", ".", "..", ".gizli", "a/b", "a" + chr(92) + "b", "x" * 31, "Depo", "depo", "lost+found"):
            self.assertTrue(fileroots.name_error(bad, ["Depo"]), repr(bad))

    def test_candidates_are_data_disks_only(self):
        mounts = "\n".join(f"/dev/sd{i} {m} ext4 rw 0 0" for i, m in enumerate(
            ["/", "/boot/efi", "/home", "/var", "/depo", "/mnt/arsiv", "/media/u/USB\\040BELLEK", "/run/media/u/disk", "/srv/veri", "/var/lib/docker/x"]))
        mounts += "\ntmpfs /mnt/ram tmpfs rw 0 0\n/dev/loop1 /snap/x squashfs ro 0 0"
        self.assertEqual(fileroots.disk_candidates(mounts), ["/depo", "/mnt/arsiv", "/media/u/USB BELLEK", "/run/media/u/disk", "/srv/veri"])


class DiskKind(unittest.TestCase):
    """Dosyalar sayfasi diskin ne oldugunu soyler: sistem diskinin bolumu, USB ya da ek disk."""
    MOUNTS = ("/dev/sda2 / ext4 rw 0 0\n/dev/sda3 /depo ext4 rw 0 0\n"
              "/dev/sdb1 /mnt/nextloom/USB fuseblk rw 0 0\n/dev/sdc1 /mnt/veri ext4 rw 0 0\n")
    SYS = {"sda2": "/sys/devices/pci/ata1/host0/block/sda/sda2", "sda3": "/sys/devices/pci/ata1/host0/block/sda/sda3",
           "sdb1": "/sys/devices/pci/usb2/2-1/host4/block/sdb/sdb1", "sdc1": "/sys/devices/pci/ata2/host1/block/sdc/sdc1"}

    def kind(self, path):
        return fileroots.disk_kind(path, self.MOUNTS, lambda name: self.SYS.get(name, ""))

    def test_kinds(self):
        self.assertEqual([self.kind(p) for p in ("/depo", "/mnt/nextloom/USB", "/mnt/veri", "/yok")], ["system", "usb", "internal", ""])


if __name__ == "__main__":
    unittest.main()
