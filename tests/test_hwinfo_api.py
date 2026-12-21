"""Donanim uclari: giris ister, komutlar yokken de 200 doner, sudo dmidecode onbellekten gelir. Linux + aiohttp ister."""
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

from test_hwparse import DMIDECODE, LSBLK, LSCPU, LSPCI  # noqa: E402

PATHS = ["/api/system/hardware", "/api/system/cpu-live", "/api/system/mem-live", "/api/system/sensors"]


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class Api(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(t / "data"))
        env.start()
        self.addCleanup(env.stop)
        import app
        import features
        self.app = app
        self.calls, self.fail = [], False

        async def fake_sh(*cmd, timeout=20, stdin=None, sudo=False, mut=False):
            self.calls.append((sudo, list(cmd)))
            if self.fail:
                return 127, f"{cmd[0]}: komut bulunamadı"
            return {"lscpu": (0, LSCPU), "dmidecode": (0, DMIDECODE), "lspci": (0, LSPCI), "lsblk": (0, LSBLK)}.get(cmd[0], (0, ""))

        p = mock.patch.object(features, "sh", fake_sh)
        p.start()
        self.addCleanup(p.stop)

    def get(self, *paths, login=True):
        async def go():
            if login:
                self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"} if login else None) as c:
                out = []
                for p in paths:
                    r = await c.get(p)
                    out.append((r.status, json.loads(await r.text() or "null")))
                return out
        return asyncio.run(go())

    def test_requires_login(self):
        self.app.SESSIONS.pop("t", None)
        for st, _ in self.get(*PATHS, login=False):
            self.assertEqual(st, 401)

    def test_hardware(self):
        [(st, js)] = self.get("/api/system/hardware")
        self.assertEqual(st, 200)
        self.assertEqual(js["cpu"]["model"], "Intel(R) Core(TM) i5-3230M CPU @ 2.60GHz")
        self.assertEqual(len(js["memory"]["modules"]), 2)
        self.assertGreater(js["memory"]["total"], 0)
        self.assertEqual([d["name"] for d in js["disks"]], ["sda", "sr0", "nvme0n1", "sdb"])
        self.assertEqual(len(js["gpus"]), 2)
        self.assertNotIn("pci_nics", js)
        self.assertIsInstance(js["net"], list)
        self.assertIn(["dmidecode", "-t", "memory"], [c for s, c in self.calls if s])
        self.assertNotIn("Serial", json.dumps(js))
        self.assertNotIn("SN00A1B2", json.dumps(js))

    def test_slow_commands_are_cached(self):
        self.get("/api/system/hardware", "/api/system/hardware", "/api/system/hardware")
        self.assertEqual(sum(1 for _, c in self.calls if c[0] == "dmidecode"), 1)
        self.assertEqual(sum(1 for _, c in self.calls if c[0] == "lsblk"), 1)

    def test_no_tools_still_ok(self):
        self.fail = True
        [(st, js)] = self.get("/api/system/hardware")
        self.assertEqual(st, 200)
        self.assertEqual(js["memory"]["modules"], [])
        self.assertEqual(js["disks"], [])
        self.assertEqual(js["gpus"], [])
        self.assertTrue(js["cpu"]["threads"])

    def test_live_endpoints(self):
        (s1, cpu), (s2, mem), (s3, sens) = self.get("/api/system/cpu-live", "/api/system/mem-live", "/api/system/sensors")
        self.assertEqual((s1, s2, s3), (200, 200, 200))
        self.assertEqual(len(cpu["cores"]), cpu["ncpu"])
        self.assertTrue(all(0 <= v <= 100 for v in cpu["cores"]))
        self.assertEqual(len(cpu["mhz"]), cpu["ncpu"])
        self.assertGreater(mem["total"], 0)
        self.assertLessEqual(mem["used"], mem["total"])
        self.assertIsInstance(sens["sensors"], list)


if __name__ == "__main__":
    unittest.main()
