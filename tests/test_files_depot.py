"""Dosya uclari depo kokuyle uctan uca. app modulu pwd ister: yalnizca Linux."""
import asyncio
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
        with mock.patch.dict(os.environ, {"HLP_FILES": str(main), "HOME": str(t)}):
            import app as core
        import files_ext
        import fileroots
        patches = [mock.patch.object(core, "FILES_ROOT", main), mock.patch.object(core, "ROOTS", fileroots.Roots(main, depo)),
                   mock.patch.object(core, "DATA", t / "config"), mock.patch.object(core, "audit", lambda *a, **k: None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        async def run():
            application = web.Application()
            r = application.router
            r.add_get("/api/files", core.api_files)
            r.add_post("/api/files/op", core.api_file_op)
            files_ext.register(application, core)
            async with TestClient(TestServer(application)) as c:
                root = await (await c.get("/api/files")).json()
                self.assertEqual([(i["name"], i.get("root")) for i in root["items"]], [("Depo", True)])
                self.assertEqual(root["path"], "")
                inside = await (await c.get("/api/files", params={"path": "Depo"})).json()
                self.assertEqual(([i["name"] for i in inside["items"]], inside["path"]), (["photos"], "Depo"))

                self.assertEqual((await c.post("/api/files/text", json={"path": "Depo/photos/n.txt", "content": "x"})).status, 200)
                got = await (await c.get("/api/files/text", params={"path": "Depo/photos/n.txt"})).json()
                self.assertEqual(got["path"], "Depo/photos/n.txt")
                hits = await (await c.get("/api/files/search", params={"path": "Depo", "q": "n.txt"})).json()
                self.assertEqual([h["path"] for h in hits["items"]], ["Depo/photos/n.txt"])
                moved = await c.post("/api/files/batch", json={"op": "move", "paths": ["Depo/photos/n.txt"], "dest_dir": ""})
                self.assertEqual((await moved.json())["count"], 1)
                self.assertEqual((main / "n.txt").read_text(), "x")

                for body in ({"op": "delete", "path": "Depo"}, {"op": "delete", "path": "Depo/photos/.."},
                             {"op": "rename", "path": "Depo", "to": "baska"}):
                    self.assertIn((await c.post("/api/files/op", json=body)).status, (403, 404), body)
                await c.post("/api/files/batch", json={"op": "delete", "paths": ["Depo"]})
                self.assertTrue((depo / "photos").is_dir())

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
