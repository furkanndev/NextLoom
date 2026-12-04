"""Her sabit adresli rota kendi isleyicisine ulasmali; onceki bir {degisken} rotasi onu golgelememeli."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1] / "server"

# Ayri surecte calisir: app modulu ortam degiskenlerini import aninda okur, diger testleri etkilememeli.
CHECK = """
import asyncio
from aiohttp.test_utils import make_mocked_request
import app

async def go():
    application = app.make_app()
    for route in application.router.routes():
        path = route.resource.canonical if route.resource else ""
        if "{" in path or route.method in ("HEAD", "*") or not path.startswith("/api/"):
            continue
        found = await application.router.resolve(make_mocked_request(route.method, path))
        if found.handler is not route.handler:
            print("GOLGELENEN", route.method, path)
    for name in ("reboot", "poweroff", "baska"):
        found = await application.router.resolve(make_mocked_request("POST", "/api/power/" + name))
        if (found.handler is app.api_power) != (name != "baska"):
            print("GOLGELENEN", "guc", name)

asyncio.run(go())
"""


class Routes(unittest.TestCase):
    def test_no_route_is_shadowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, "-B", "-c", CHECK], cwd=SERVER, env={**os.environ, "HLP_DATA": tmp},
                               capture_output=True, text=True, timeout=60)
        if "ModuleNotFoundError" in r.stderr:   # aiohttp ya da yalnizca Linux'ta bulunan modul yok
            self.skipTest(r.stderr.strip().splitlines()[-1])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("GOLGELENEN", r.stdout)


if __name__ == "__main__":
    unittest.main()
