"""Giris ekrani: /api/me oturumsuz da surum ve derleme numarasini verir."""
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
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    TestClient = None


@unittest.skipIf(TestClient is None, "aiohttp yok")
class LoginVersion(unittest.TestCase):
    def test_me_without_session_has_version_and_build(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        with mock.patch.dict(os.environ, HLP_DATA=str(t / "data")):
            import app

            async def go():
                with mock.patch.object(app, "BUILD", "41"):
                    async with TestClient(TestServer(app.make_app())) as c:
                        r = await c.get("/api/me")
                        return r.status, await r.json()
            st, js = asyncio.run(go())
        self.assertEqual(st, 200)
        self.assertFalse(js["authenticated"])
        self.assertEqual(js["version"], app.VERSION)
        self.assertEqual(js["build"], "41")
        self.assertEqual(set(js), {"authenticated", "configured", "version", "build"})   # baska bilgi sizmasin


if __name__ == "__main__":
    unittest.main()
