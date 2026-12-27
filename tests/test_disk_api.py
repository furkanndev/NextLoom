"""Panelden disk baglama uclari. Komutlar sahte, fstab gecici dosya. Linux + aiohttp ister."""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

from test_sambacfg import COMPOSE, CONF  # noqa: E402

FSTAB = "UUID=root-uuid / ext4 defaults 0 1\n"
LSBLK = {"blockdevices": [{"name": "sdb", "path": "/dev/sdb", "type": "disk", "model": "WD", "mountpoint": None, "fstype": None, "children": [
    {"name": "sdb1", "path": "/dev/sdb1", "type": "part", "fstype": "ext4", "uuid": "1234-abcd", "label": "Veri", "size": 1000, "mountpoint": None}]}]}


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class DiskApi(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(self.t / "data"))
        env.start()
        self.addCleanup(env.stop)
        import app
        import diskapi
        import disks
        import features
        import fileroots
        self.app, self.D, self.F = app, diskapi, features
        ev = self.t / "services"
        (ev / "samba").mkdir(parents=True)
        (ev / "docker-compose.yml").write_text(COMPOSE)
        (ev / "samba" / "smb.conf").write_text(CONF)
        self.ev = ev
        self.fstab = self.t / "fstab"
        self.fstab.write_text(FSTAB)
        (self.t / "data").mkdir()
        files = self.t / "files"   # baska testlerin sildigi indirme klasorune bagimli kalinmasin
        files.mkdir()
        self.mounted, self.calls, self.broken, self.checked = set(), [], set(), []
        self.tree, self.signatures = LSBLK, ""
        self.blank = {"name": "sdc", "path": "/dev/sdc", "type": "disk", "model": "Yeni", "serial": "S1", "size": 5000, "mountpoint": None, "fstype": None}

        async def sh(*cmd, timeout=20, stdin=None, sudo=False, mut=False):
            self.calls.append(list(cmd))
            word = "verify" if "--verify" in cmd else cmd[0]
            if word == "verify":
                self.checked.append(Path(cmd[-1]).read_text())
            if word in self.broken:
                return 1, word + " hata"
            if cmd[0] == "wipefs" and "-n" in cmd:
                return 0, self.signatures
            if cmd[0] == "mkfs.ext4":
                self.blank.update(fstype="ext4", uuid=cmd[cmd.index("-U") + 1])
            if cmd[0] == "install" and "-d" in cmd:
                for d in cmd[cmd.index("-d") + 1:]:
                    if d.startswith(str(self.t)):
                        Path(d).mkdir(parents=True, exist_ok=True)
            elif cmd[0] == "install":
                shutil.copyfile(cmd[-2], cmd[-1])
            elif cmd[0] == "mount":
                self.mounted.add(cmd[-1])
            elif cmd[0] == "umount":
                self.mounted.discard(cmd[-1])
            elif cmd[0] == "rmdir":
                os.rmdir(cmd[-1])
            return 0, ""

        async def running():
            return True

        async def lsblk():
            return self.tree

        for p in (mock.patch.object(features, "EV", ev), mock.patch.object(features, "sh", sh), mock.patch.object(features, "samba_running", running),
                  mock.patch.object(diskapi, "FSTAB", self.fstab), mock.patch.object(diskapi, "lsblk", lsblk),
                  mock.patch.object(diskapi, "is_mounted", lambda p: p in self.mounted), mock.patch.object(disks, "ROOT", str(self.t / "mnt")),
                  mock.patch.object(app, "check_password", lambda pw: pw == "dogru"), mock.patch.object(app, "DATA", self.t / "data"),
                  mock.patch.object(app, "FILES_ROOT", files), mock.patch.object(app, "ROOTS", fileroots.Roots(files, None, app._mounted_folders))):
            p.start()
            self.addCleanup(p.stop)
        app.FAILS.clear()
        self.mp = str(self.t / "mnt") + "/Film"

    def call(self, method, path, body=None):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                c.session.headers.update({"Origin": f"http://{c.host}:{c.port}"})
                r = await c.request(method, path, json=body)
                return r.status, await r.json()
        return asyncio.run(go())

    def post(self, **body):
        return self.call("POST", "/api/disks", {"password": "dogru", "name": "Film", **body})

    def attach(self, **extra):
        return self.post(op="attach", uuid="1234-abcd", **extra)

    def folders(self):
        f = self.t / "data" / "folders.json"
        return json.loads(f.read_text()) if f.exists() else []

    def ran(self, word):
        return [c for c in self.calls if c[0] == word]

    def conf(self):
        return (self.ev / "samba" / "smb.conf").read_text()

    def test_attach_writes_fstab_mounts_and_records(self):
        status, body = self.attach()
        self.assertEqual((status, body), (200, {"ok": True}))
        self.assertIn(f"UUID=1234-abcd {self.mp} ext4 nofail", self.fstab.read_text())
        self.assertEqual(self.mounted, {self.mp})
        self.assertEqual(self.folders(), [{"name": "Film", "path": self.mp, "disk": "1234-abcd"}])
        self.assertEqual(self.ran("chown"), [])
        self.assertTrue(any(c[0] == "cp" and c[-2] == str(self.fstab) for c in self.calls), "fstab yedegi")
        self.assertNotIn("[Film]", self.conf())
        status, body = self.call("GET", "/api/disks")
        self.assertEqual(body["managed"], [{"name": "Film", "mounted": True, "shared": False}])
        self.assertEqual(body["candidates"], [])   # artik fstab'da

    def test_only_the_new_line_is_checked(self):
        # takili olmayan baska bir diskin satiri findmnt denetimini dusurur; yalnizca yeni satir denetlenmeli
        self.fstab.write_text(FSTAB + "UUID=gone-0000 /mnt/baska ext4 nofail 0 0\n")
        self.assertEqual(self.attach()[0], 200)
        self.assertEqual(len(self.checked), 1)
        self.assertEqual(self.checked[0].count("UUID="), 1)
        self.assertIn("UUID=1234-abcd", self.checked[0])
        self.assertIn("UUID=gone-0000", self.fstab.read_text())

    def test_name_already_used_in_fstab_is_refused(self):
        text = FSTAB + f"UUID=gone-0000 {self.mp} ext4 nofail 0 0\n"
        self.fstab.write_text(text)
        self.assertEqual(self.attach()[0], 400)
        self.assertEqual(self.fstab.read_text(), text)

    def format(self, **extra):
        """Bos disk takili; kimligi panelin gosterdigi listeden alinir."""
        self.tree = {"blockdevices": [*LSBLK["blockdevices"], self.blank]}
        found = next(c for c in self.call("GET", "/api/disks")[1]["candidates"] if c["device"] == "/dev/sdc")
        return self.post(**{"op": "format", "format_id": found["format_id"], **extra})

    def test_format_makes_ext4_then_attaches_writable(self):
        self.assertEqual(self.format(name="Depo-2", share=True), (200, {"ok": True}))
        uuid, mp = self.blank["uuid"], str(self.t / "mnt") + "/Depo-2"
        self.assertEqual(self.ran("mkfs.ext4"), [["mkfs.ext4", "-q", "-F", "-m", "0", "-L", "Depo-2", "-U", uuid, "/dev/sdc"]])
        self.assertIn(f"UUID={uuid} {mp} ext4 nofail", self.fstab.read_text())
        self.assertEqual(self.mounted, {mp})
        self.assertEqual(self.ran("chown"), [["chown", f"{os.getuid()}:{os.getgid()}", mp]])
        self.assertIn("[Depo-2]", self.conf())

    def untouched(self):
        self.assertEqual(self.ran("mkfs.ext4"), [])
        self.assertEqual([c for c in self.ran("wipefs") if "-a" in c], [])
        self.assertEqual((self.fstab.read_text(), self.folders()), (FSTAB, []))

    def test_format_refuses_bad_requests_without_touching_the_disk(self):
        for body in ({"password": "yanlis"}, {"name": "a b"}, {"name": "Depo"}, {"format_id": ""}, {"format_id": "/dev/sdb"}, {"format_id": None}):
            self.assertIn(self.format(**body)[0], (400, 401), body)
            self.app.FAILS.clear()
        self.untouched()

    def test_format_refuses_when_another_disk_took_the_path(self):
        self.tree = {"blockdevices": [self.blank]}
        fid = self.call("GET", "/api/disks")[1]["candidates"][0]["format_id"]
        self.blank["serial"] = "S2"
        self.assertEqual(self.post(op="format", format_id=fid)[0], 400)
        self.untouched()

    def test_format_refuses_leftover_data_signatures(self):
        self.signatures = "LVM2_member\n"
        status, body = self.format()
        self.assertEqual(status, 409)
        self.assertIn("LVM2_member", body["error"])
        self.untouched()

    def test_format_accepts_an_empty_partition_table(self):
        self.signatures = "gpt\ngpt\nPMBR\n"
        self.assertEqual(self.format()[0], 200)

    def test_failed_format_does_not_attach(self):
        self.broken = {"mkfs.ext4"}
        self.assertEqual(self.format()[0], 500)
        self.assertEqual((self.fstab.read_text(), self.folders(), self.mounted), (FSTAB, [], set()))

    def test_format_that_cannot_be_mounted_says_so(self):
        self.broken = {"mount"}
        status, body = self.format()
        self.assertEqual(status, 500)
        self.assertIn("biçimlendirildi ama bağlanamadı", body["error"])
        self.assertEqual(self.fstab.read_text(), FSTAB)

    def test_attach_with_share_and_own(self):
        self.assertEqual(self.attach(share=True, own=True)[0], 200)
        self.assertIn("[Film]", self.conf())
        self.assertIn("/mnt/nextloom:/disks:rslave", (self.ev / "docker-compose.yml").read_text())
        self.assertEqual(self.ran("chown"), [["chown", f"{os.getuid()}:{os.getgid()}", self.mp]])
        self.assertEqual(self.call("GET", "/api/settings/samba")[1]["disks"], ["Film"])

    def test_bad_input_changes_nothing(self):
        for body in ({"password": "yanlis"}, {"name": "a b"}, {"uuid": "yok-0000"}, {"name": "Depo"}):
            status, _ = self.post(op="attach", **{"uuid": "1234-abcd", **body})
            self.assertIn(status, (400, 401), body)
        self.assertEqual(self.fstab.read_text(), FSTAB)
        self.assertEqual((self.folders(), self.mounted), ([], set()))

    def test_failed_check_or_mount_leaves_fstab_alone(self):
        for word in ("verify", "mount"):
            self.broken = {word}
            self.assertEqual(self.attach()[0], 500, word)
            self.assertEqual(self.fstab.read_text(), FSTAB, word)
            self.assertEqual(self.folders(), [])
            self.assertFalse(Path(self.mp).exists())

    def test_detach_unshares_unmounts_and_cleans_up(self):
        self.attach(share=True)
        self.assertEqual(self.post(op="detach")[0], 200)
        self.assertEqual(self.fstab.read_text(), FSTAB)
        self.assertEqual((self.folders(), self.mounted), ([], set()))
        self.assertEqual(self.conf(), CONF)
        self.assertFalse(Path(self.mp).exists())

    def test_busy_disk_keeps_everything(self):
        self.attach(share=True)
        before = self.fstab.read_text()
        self.broken = {"umount"}
        status, body = self.post(op="detach")
        self.assertEqual(status, 409)
        self.assertIn("kullanımda", body["error"])
        self.assertEqual(self.fstab.read_text(), before)
        self.assertEqual(len(self.folders()), 1)
        self.assertIn("[Film]", self.conf())

    def test_record_without_fstab_line_can_be_detached(self):
        (self.t / "data" / "folders.json").write_text(json.dumps([{"name": "Film", "path": self.mp, "disk": "1234-abcd"}]))
        self.assertEqual(self.post(op="detach")[0], 200)
        self.assertEqual((self.folders(), self.fstab.read_text()), ([], FSTAB))

    def test_share_toggle_and_remount(self):
        self.attach()
        self.mounted.clear()
        self.assertEqual(self.post(op="share", on=True)[0], 400)   # takili degil
        self.assertEqual(self.post(op="remount")[0], 200)
        self.assertEqual(self.mounted, {self.mp})
        self.assertEqual(self.post(op="share", on=True)[0], 200)
        self.assertIn("[Film]", self.conf())
        self.assertEqual(self.post(op="share", on=False)[0], 200)
        self.assertEqual(self.conf(), CONF)

    def test_removed_samba_still_attaches_but_does_not_share(self):
        (self.t / "data" / "removed.json").write_text(json.dumps({"samba": {}}))
        status, body = self.attach(share=True)
        self.assertEqual(status, 200)
        self.assertIn("Geri kur", body["warning"])
        self.assertEqual(self.conf(), CONF)
        self.assertEqual(self.post(op="share", on=True)[0], 409)

    def test_old_folder_remove_refuses_a_mounted_by_panel_disk(self):
        self.attach()
        status, body = self.call("POST", "/api/files/folders", {"password": "dogru", "op": "remove", "name": "Film"})
        self.assertEqual(status, 400)
        self.assertIn("Ayır", body["error"])
        self.assertEqual(len(self.folders()), 1)

    def test_manual_folder_cannot_be_detached_or_shared(self):
        (self.t / "data" / "folders.json").write_text(json.dumps([{"name": "Film", "path": "/media/x"}]))
        for body in ({"op": "detach"}, {"op": "share", "on": True}, {"op": "remount"}):
            self.assertEqual(self.post(**body)[0], 400, body)


if __name__ == "__main__":
    unittest.main()
