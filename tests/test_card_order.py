"""Sayfa kartlarinin sirasi: /api/cardorder (gercek aiohttp uygulamasi). Linux + aiohttp ister."""
import asyncio
import json
import os
import re
import shutil
import subprocess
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
                for page in ("svcextra", "apps", "customapps", "incoming", "updates", "backups", "security", "settings", "tasks"):
                    self.assertEqual(await post({"page": page, "order": []}), 200, page)
                self.assertEqual(await post({"page": "services", "hidden": ["jellyfin"]}), 200)
                self.assertEqual(await post({"page": "system", "hidden": ["units"]}), 200)   # sira degismemeli
                for bad in ({"page": "system"}, {"page": "system", "hidden": "x"}, {"page": "system", "order": [], "hidden": [1]}, {"page": "yok", "hidden": []}):
                    self.assertEqual(await post(bad), 400, bad)
                for bad in ({"page": "yok", "order": []}, {"page": "system", "order": "x"}, {"page": "system", "order": [1]},
                            {"page": "system", "order": ["a" * 121]}, ["system"]):
                    self.assertEqual(await post(bad), 400, bad)
                body = await (await c.get("/api/cardorder")).json()
                self.assertEqual(body["hidden"], {"services": ["jellyfin"], "system": ["units"]})
                got = body["orders"]
                self.assertEqual({k: v for k, v in got.items() if v}, {"system": ["disks", "units"], "stats": ["Disk /depo", "CPU"]})

        asyncio.run(run())


WEB = Path(__file__).resolve().parents[1] / "web"


class CardOrderPages(unittest.TestCase):
    """Sayfalarda kullanilan her sira adi sunucuda da taninmali; yoksa surukleme kaydedilmez."""

    def test_every_page_name_is_accepted(self):
        used = set()
        for f in [*WEB.glob("*.js"), WEB / "index.html"]:
            used |= set(re.findall(r'data-reorder"?(?:: |=)"([a-z]+)"', f.read_text(encoding="utf-8")))
        src = (WEB.parent / "server" / "credentials.py").read_text(encoding="utf-8")
        pages = set(re.findall(r'"([a-z]+)"', re.search(r"pages = \((.*?)\)", src, re.S).group(1)))
        self.assertEqual((used - {"sayfa"}) | {"services"}, pages)

    @unittest.skipUnless(shutil.which("node"), "Node")
    def test_absent_cards_keep_their_place(self):
        code = ("globalThis.window = {}; globalThis.document = { addEventListener() {} };\n" + (WEB / "card_order.js").read_text(encoding="utf-8")
                + "\nconst m = window.cardOrder.merge; console.log(JSON.stringify([m(['a','b','c'], ['c','a']), m(['x','a'], ['a','b']), m([], ['a'])]));")
        r = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.stderr, "")
        self.assertEqual(json.loads(r.stdout), [["c", "a", "b"], ["x", "a", "b"], ["a"]])

    def test_hide_buttons_only_in_edit_mode(self):
        css = (WEB / "pages.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"(?m)^\.card-x \{[^}]*display: none;")
        self.assertIn(".cards-edit .card-x { display: grid; }", css)
        self.assertIn("cardOrder.edit(false)", (WEB / "app.js").read_text(encoding="utf-8"))   # sekme degisince kapanir


if __name__ == "__main__":
    unittest.main()
