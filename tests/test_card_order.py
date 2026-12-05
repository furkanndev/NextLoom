"""Sayfa kartlarinin sirasi: /api/cardorder (gercek aiohttp uygulamasi). Linux + aiohttp ister."""
import asyncio
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class CardOrderApi(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        env = mock.patch.dict(os.environ, HLP_DATA=str(t / "data"), HLP_DRYRUN="1", HLP_DRYLOG=str(t / "dry.log"))
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(shutil.rmtree, t, True)
        import app
        self.app = app
        p = mock.patch.object(app, "DATA", t / "data")
        p.start()
        self.addCleanup(p.stop)

    def test_save_per_page_and_reject_bad(self):
        self.app.SESSIONS.pop("t", None)

        async def run():
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                self.assertEqual((await c.get("/api/cardorder")).status, 401)
                self.app.SESSIONS["t"] = time.time() + 600
                origin = {"Origin": str(c.make_url("")).rstrip("/")}

                async def post(body):
                    return (await c.post("/api/cardorder", json=body, headers=origin)).status

                self.assertEqual(await post({"page": "system", "order": ["disks", "units"]}), 200)
                self.assertEqual(await post({"page": "stats", "order": ["Disk /depo", "CPU"]}), 200)
                for bad in ({"page": "yok", "order": []}, {"page": "system", "order": "x"}, {"page": "system", "order": [1]},
                            {"page": "system", "order": ["a" * 121]}, ["system"]):
                    self.assertEqual(await post(bad), 400, bad)
                got = (await (await c.get("/api/cardorder")).json())["orders"]
                self.assertEqual(got, {"system": ["disks", "units"], "stats": ["Disk /depo", "CPU"]})

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
