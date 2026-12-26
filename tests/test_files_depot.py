"""Dosya uclari depo kokuyle uctan uca. app modulu pwd ister: yalnizca Linux."""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

try:
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    web = None


@unittest.skipIf(os.name == "nt" or web is None, "Linux + aiohttp")
class DepotFiles(unittest.TestCase):
    def test_depot_is_listed_browsed_and_protected(self):
        t = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, t, True)
        main, depo = t / "downloads", t / "depo"
        main.mkdir()
        (depo / "lost+found").mkdir(parents=True)
        (depo / "photos").mkdir()
        usb = t / "usb"
        usb.mkdir()
        (usb / "film.txt").write_text("f")
        with mock.patch.dict(os.environ, {"HLP_FILES": str(main), "HOME": str(t)}):
            import app as core
        import files_ext
        import fileroots
        patches = [mock.patch.object(fileroots, "mounted", lambda: [str(depo), str(usb)]),
                   mock.patch.object(core, "check_password", lambda pw: pw == "dogru"),
                   mock.patch.object(core, "FILES_ROOT", main), mock.patch.object(core, "ROOTS", fileroots.Roots(main, depo, core._mounted_folders, core.depot_name)),
                   mock.patch.object(core, "DATA", t / "config"), mock.patch.object(core, "audit", lambda *a, **k: None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        async def run():
            application = web.Application()
            r = application.router
            r.add_get("/api/files", core.api_files)
            r.add_get("/api/files/folders", core.api_folders)
            r.add_post("/api/files/folders", core.api_folders_set)
            r.add_post("/api/files/op", core.api_file_op)
            files_ext.register(application, core)
            async with TestClient(TestServer(application)) as c:
                root = await (await c.get("/api/files")).json()
                self.assertEqual([(i["name"], i.get("root")) for i in root["items"]], [("Depo", True)])
                self.assertEqual(root["path"], "")
                inside = await (await c.get("/api/files", params={"path": "Depo"})).json()
                self.assertEqual(([i["name"] for i in inside["items"]], inside["path"]), (["photos"], "Depo"))
                # disk kutulari her klasorde gelir; ilki indirmelerin durdugu ana bolum
                for got in (root, inside):
                    self.assertEqual([(d["name"], d["total"] > 0) for d in got["disks"]], [("", True), ("Depo", True)])
                    self.assertEqual(got["disks"][0]["kind"], "main")

                self.assertEqual((await c.post("/api/files/text", json={"path": "Depo/photos/n.txt", "content": "x"})).status, 200)
                got = await (await c.get("/api/files/text", params={"path": "Depo/photos/n.txt"})).json()
                self.assertEqual(got["path"], "Depo/photos/n.txt")
                hits = await (await c.get("/api/files/search", params={"path": "Depo", "q": "n.txt"})).json()
                self.assertEqual([h["path"] for h in hits["items"]], ["Depo/photos/n.txt"])
                moved = await c.post("/api/files/batch", json={"op": "move", "paths": ["Depo/photos/n.txt"], "dest_dir": ""})
                self.assertEqual((await moved.json())["count"], 1)
                self.assertEqual((main / "n.txt").read_text(), "x")
                for op in ("copy", "move"):   # disk kutusuna girip "Buraya ..." demek
                    body = {"op": op, "paths": ["n.txt"], "dest_dir": "Depo" if op == "copy" else "Depo/photos"}
                    self.assertEqual((await (await c.post("/api/files/batch", json=body)).json())["count"], 1, op)
                self.assertEqual(((depo / "n.txt").read_text(), (depo / "photos" / "n.txt").read_text()), ("x", "x"))
                self.assertEqual((await c.post("/api/files/batch", json={"op": "copy", "paths": ["Depo/n.txt"], "dest_dir": "Depo/photos"})).status, 409)

                for body in ({"op": "delete", "path": "Depo"}, {"op": "delete", "path": "Depo/photos/.."},
                             {"op": "rename", "path": "Depo", "to": "baska"}):
                    self.assertIn((await c.post("/api/files/op", json=body)).status, (403, 404), body)
                await c.post("/api/files/batch", json={"op": "delete", "paths": ["Depo"]})
                self.assertTrue((depo / "photos").is_dir())

                # disk ekle / kaldir: yalnizca listelenen diskler, panel parolasiyla
                async def folders(**body):
                    r = await c.post("/api/files/folders", json=body)
                    return r.status
                listed = await (await c.get("/api/files/folders")).json()
                self.assertEqual([x["path"] for x in listed["candidates"]], [str(usb)])
                self.assertEqual(await folders(op="add", path=str(usb), name="USB", password="yanlis"), 401)
                self.assertEqual(await folders(op="add", path=str(t), name="Her sey", password="dogru"), 400)
                self.assertEqual(await folders(op="add", path=str(usb), name="Depo", password="dogru"), 400)
                self.assertEqual(await folders(op="add", path=str(usb), name="USB", password="dogru"), 200)
                root = await (await c.get("/api/files")).json()
                self.assertEqual([i["name"] for i in root["items"] if i.get("root")], ["Depo", "USB"])
                self.assertEqual([d["name"] for d in root["disks"]], ["", "Depo", "USB"])
                listed = await (await c.get("/api/files/folders")).json()
                self.assertEqual((listed["candidates"], [(x["name"], x["auto"]) for x in listed["added"]]), ([], [("Depo", True), ("USB", False)]))
                self.assertEqual(await folders(op="remove", name="Depo", password="dogru"), 400)
                self.assertEqual(await folders(op="remove", name="USB", password="dogru"), 200)
                self.assertTrue((usb / "film.txt").exists())
                # gorunen adi degistirme: diskteki klasor ve Samba degismez, eski paylasim baglantilari calisir
                self.assertEqual(await folders(op="add", path=str(usb), name="USB", password="dogru"), 200)
                shares = t / "config" / "shares.json"
                shares.write_text(json.dumps({"a": {"path": "Depo/photos"}, "b": {"path": "Depolar/x"}, "c": {"path": "USB/film.txt"}}))
                self.assertEqual(await folders(op="rename", name="Depo", to="Arşiv", password="yanlis"), 401)
                for bad in ("", "a/b", "USB", "x" * 31):
                    self.assertEqual(await folders(op="rename", name="Depo", to=bad, password="dogru"), 400)
                self.assertEqual(await folders(op="rename", name="yok", to="Yeni", password="dogru"), 400)
                self.assertEqual(await folders(op="rename", name="Depo", to="Arşiv", password="dogru"), 200)
                self.assertEqual(await folders(op="rename", name="USB", to="Bellek", password="dogru"), 200)
                root = await (await c.get("/api/files")).json()
                self.assertEqual([d["name"] for d in root["disks"]], ["", "Arşiv", "Bellek"])
                inside = await (await c.get("/api/files", params={"path": "Arşiv"})).json()
                self.assertIn("photos", [i["name"] for i in inside["items"]])
                self.assertEqual({k: v["path"] for k, v in json.loads(shares.read_text()).items()}, {"a": "Arşiv/photos", "b": "Depolar/x", "c": "Bellek/film.txt"})
                listed = await (await c.get("/api/files/folders")).json()
                self.assertEqual([(x["name"], x["path"]) for x in listed["added"]], [("Arşiv", str(depo)), ("Bellek", str(usb))])
                self.assertEqual(await folders(op="rename", name="Arşiv", to="arşiv", password="dogru"), 200)   # yalniz harf buyuklugu
                (t / "config" / "folders.json").write_text(json.dumps([{"name": "Bagli", "path": str(usb), "disk": "u-1"}]))
                self.assertEqual(await folders(op="rename", name="Bagli", to="Baska", password="dogru"), 400)

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
