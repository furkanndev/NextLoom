"""Sihirbaz: ayri disk bolumunu yeniden /depo'ya baglama (server/depodisk.py). Komutlar sahte, fstab gecici dosya."""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "desktop")]

import depodisk  # noqa: E402
import wizard  # noqa: E402

DATA = "11112222-3333-4444-8555-666677778888"
OLD = "/media/ali/" + DATA
FSTAB = "UUID=kok-1 / ext4 errors=remount-ro 0 1\nUUID=E525-9A00 /boot/efi vfat umask=0077 0 1"   # sonda satir sonu yok


def part(name, fstype, uuid, mount=None):
    return {"name": name, "path": "/dev/" + name, "type": "part", "fstype": fstype, "uuid": uuid, "size": 1000, "mountpoint": mount}


TREE = {"blockdevices": [
    {"name": "sda", "path": "/dev/sda", "type": "disk", "tran": "sata", "model": "WDC", "children": [
        part("sda1", "vfat", "E525-9A00", "/boot/efi"), part("sda2", "ext4", "kok-1", "/"), part("sda3", "ext4", DATA, OLD),
        part("sda4", "ntfs", "AAAA-BBBB"), part("sda5", "swap", "cccc-dddd"), part("sda6", "ext4", "eeee-ffff", "/srv/veri")]},
    {"name": "sdb", "path": "/dev/sdb", "type": "disk", "tran": "usb", "children": [part("sdb1", "ext4", "1111-2222")]},
    {"name": "sdc", "path": "/dev/sdc", "type": "disk", "tran": "sata", "children": [part("sdc1", "ext4", "3333-4444")]},
]}


class Candidates(unittest.TestCase):
    def test_only_idle_internal_linux_partitions(self):
        self.assertEqual([(c["uuid"], c["mount"]) for c in depodisk.candidates(TREE, FSTAB)], [(DATA, OLD), ("3333-4444", "")])

    def test_partition_with_its_own_setting_is_left_alone(self):
        got = depodisk.candidates(TREE, FSTAB + "\nUUID=3333-4444 /mnt/x ext4 defaults 0 2\n")
        self.assertEqual([c["uuid"] for c in got], [DATA])


class Attach(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.fstab, self.depo = self.t / "fstab", self.t / "depo"
        self.fstab.write_text(FSTAB, encoding="utf-8", newline="")
        self.depo.mkdir()
        self.calls, self.broken, self.mounted, self.inside = [], None, False, []
        for p in (mock.patch.object(depodisk, "FSTAB", self.fstab), mock.patch.object(depodisk, "DEPO", self.depo), mock.patch.object(depodisk, "run", self.run_cmd)):
            p.start()
            self.addCleanup(p.stop)

    def run_cmd(self, *argv, sudo=False):
        line = " ".join(argv)
        self.calls.append(line)
        out, rc = "", 0
        if self.broken and line.startswith(self.broken):
            return 1, "olmadi"
        if argv[0] == "lsblk":
            tree = copy.deepcopy(TREE)
            out = json.dumps(tree)
        elif line.startswith("docker ps"):
            out = "samba\nbaska\n"
        elif line.startswith("docker inspect"):
            out = f"/samba {self.depo} /x \n/baska /y \n"
        elif argv[0] == "cp":
            shutil.copy(argv[-2], argv[-1])
        elif argv[0] == "install" and argv[-1] == str(self.fstab):
            shutil.copy(argv[-2], argv[-1])
        elif line == f"mount {self.depo}":
            self.mounted = True
        elif line == f"umount {self.depo}":
            self.mounted = False
        elif argv[0] == "findmnt" and "-no" in argv:
            out, rc = (DATA, 0) if self.mounted else ("", 1)
        elif argv[0] == "ls":
            out = "\n".join(self.inside if self.mounted else os.listdir(self.depo))
        elif argv[0] == "stat":
            out = "0"
        return rc, out

    def at(self, start):
        return next(i for i, c in enumerate(self.calls) if c.startswith(start))

    def test_attach_writes_one_line_and_restarts_only_users_of_depo(self):
        depodisk.attach(DATA)
        self.assertEqual(self.fstab.read_text(encoding="utf-8"), FSTAB + f"\nUUID={DATA} {self.depo} ext4 defaults,nofail 0 2\n")
        self.assertLess(self.at("docker stop samba"), self.at("umount " + OLD))
        self.assertLess(self.at("umount " + OLD), self.at(f"mount {self.depo}"))
        self.assertLess(self.at(f"mount {self.depo}"), self.at("docker start samba"))
        self.assertFalse([c for c in self.calls if c.startswith("docker st") and "baska" in c])
        self.assertTrue([c for c in self.calls if c.startswith("chown")])   # kokun sahibi root ise panel yazabilsin
        self.assertFalse([c for c in self.calls if "mkfs" in c or "chown -R" in c])

    def test_failure_restores_everything(self):
        self.broken = f"mount {self.depo}"
        with self.assertRaises(depodisk.Refused):
            depodisk.attach(DATA)
        self.assertEqual(self.fstab.read_text(encoding="utf-8"), FSTAB)
        self.assertIn("docker start samba", self.calls)

    def test_another_linux_is_not_used_as_data(self):
        self.inside = ["etc", "usr", "home"]
        with self.assertRaisesRegex(depodisk.Refused, "Linux"):
            depodisk.attach(DATA)
        self.assertFalse(self.mounted)
        self.assertEqual(self.fstab.read_text(encoding="utf-8"), FSTAB)

    def test_files_in_the_plain_folder_are_never_hidden(self):
        (self.depo / "dosya.txt").write_text("x")
        with self.assertRaisesRegex(depodisk.Refused, "dosya.txt"):
            depodisk.attach(DATA)
        self.assertEqual(self.fstab.read_text(encoding="utf-8"), FSTAB)
        self.assertIn("docker start samba", self.calls)

    def test_unknown_partition_and_existing_setting_are_refused(self):
        for uuid in ("kok-1", "AAAA-BBBB", "x; rm"):
            with self.assertRaises(depodisk.Refused):
                depodisk.attach(uuid)
        self.fstab.write_text(FSTAB + f"\nUUID=yok-1 {self.depo} ext4 defaults 0 2\n", encoding="utf-8")
        with self.assertRaises(depodisk.Refused):
            depodisk.attach(DATA)
        self.assertFalse([c for c in self.calls if c.startswith(("mount", "umount", "docker stop"))])

    def test_status(self):
        st = depodisk.status()
        self.assertEqual((st["mounted"], [c["uuid"] for c in st["candidates"]]), (False, [DATA, "3333-4444"]))
        self.mounted = True
        self.assertEqual(depodisk.status(), {"mounted": True, "candidates": []})


class WizardSide(unittest.TestCase):
    def test_wizard_calls(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        w = wizard.Wizard(Path(d), None)
        ok = subprocess.CompletedProcess([], 0, '{"mounted": false, "candidates": []}\n', "")
        with mock.patch.object(w, "_ssh", return_value=ok) as ssh:
            self.assertEqual(w.depo_status(), {"ok": True, "mounted": False, "candidates": []})
            self.assertTrue(w.depo_attach(DATA)["ok"])
            self.assertEqual(ssh.call_args.args[0][-2:], ["attach", DATA])
        with mock.patch.object(w, "_ssh") as ssh:
            self.assertFalse(w.depo_attach("x; rm")["ok"])
        ssh.assert_not_called()


if __name__ == "__main__":
    unittest.main()
