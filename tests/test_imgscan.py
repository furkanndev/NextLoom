"""Imaj taramasi: Trivy ciktisini ayiklama/ozetleme ve uclar (Linux + aiohttp)."""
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

import imgscan as I  # noqa: E402

try:
    import aiohttp  # noqa: F401
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

REPORT = {"SchemaVersion": 2, "Results": [
    {"Target": "jellyfin (debian 12.8)", "Vulnerabilities": [
        {"VulnerabilityID": "CVE-2024-1", "PkgName": "openssl", "InstalledVersion": "3.0.1", "FixedVersion": "3.0.2", "Severity": "HIGH", "Title": "ssl hatasi"},
        {"VulnerabilityID": "CVE-2024-2", "PkgName": "zlib", "InstalledVersion": "1.2", "FixedVersion": "", "Severity": "CRITICAL", "Title": "z"},
        {"VulnerabilityID": "CVE-2024-3", "PkgName": "curl", "InstalledVersion": "8.0", "FixedVersion": "8.1", "Severity": "CRITICAL"},
        {"VulnerabilityID": "CVE-2024-3", "PkgName": "curl", "InstalledVersion": "8.0", "FixedVersion": "8.1", "Severity": "CRITICAL"},
        {"VulnerabilityID": "CVE-2024-4", "PkgName": "x", "InstalledVersion": "1", "Severity": "LOW"}]},
    {"Target": "app/x.dll", "Vulnerabilities": None}]}


class Pure(unittest.TestCase):
    def test_extract_json_with_noise(self):
        out = "2026-12-23T10:00Z WARN {not json}\nUnable to find image locally\n" + json.dumps(REPORT) + "\ntrailing"
        self.assertEqual(I.extract_json(out)["SchemaVersion"], 2)
        self.assertIsNone(I.extract_json("Error: no such image"))
        self.assertIsNone(I.extract_json('{"a": 1}'))

    def test_summarize(self):
        s = I.summarize(REPORT)
        self.assertEqual(s["counts"], {"critical": 2, "high": 1})
        self.assertEqual((s["total"], s["fixable"]), (3, 2))
        self.assertEqual([v["id"] for v in s["vulns"]], ["CVE-2024-3", "CVE-2024-2", "CVE-2024-1"])   # kritik + duzeltmesi olan once
        self.assertIsNone(s["vulns"][1]["fixed"])
        self.assertEqual(I.summarize({"Results": None})["total"], 0)

    def test_critical_fixable_only_for_scanned_image(self):
        rec = {"ok": True, "image_id": "sha256:a", **I.summarize(REPORT)}
        self.assertEqual(I.critical_fixable(rec, "sha256:a"), 1)
        self.assertEqual(I.critical_fixable(rec, "sha256:b"), 0)      # tarama eski imaja ait
        self.assertEqual(I.critical_fixable({**rec, "image_id": None}, None), 0)
        self.assertEqual(I.critical_fixable(None, "sha256:a"), 0)

    def test_cmd_pins_version(self):
        cmd = I.scan_cmd("jellyfin/jellyfin:latest")
        self.assertIn(I.TRIVY_IMAGE, cmd)
        self.assertNotIn("latest", I.TRIVY_IMAGE)
        self.assertEqual(cmd[-1], "jellyfin/jellyfin:latest")
        self.assertIn("CRITICAL,HIGH", cmd)


@unittest.skipIf(aiohttp is None, "aiohttp yok")
class Api(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(t / "data"))
        env.start()
        self.addCleanup(env.stop)
        import app
        self.app = app
        self.calls = []
        self.gate = None

        async def fake_run(*cmd, timeout=20):
            self.calls.append(cmd)
            if cmd[:2] == ("docker", "run"):
                if self.gate:
                    await self.gate.wait()
                return self.reply
            if cmd[:3] == ("docker", "image", "inspect"):
                return 0, "sha256:a\n"
            return 0, ""

        async def fake_ps():
            return [{"Names": "jellyfin", "State": "running", "Image": "jellyfin/jellyfin:latest"}]

        async def fake_state():
            return await fake_ps(), {}

        async def known(n):
            return n == "jellyfin"

        for p in [mock.patch.object(app, "run", fake_run), mock.patch.object(app, "docker_ps", fake_ps), mock.patch.object(app, "docker_state", fake_state), mock.patch.object(app, "known_container", known)]:
            p.start()
            self.addCleanup(p.stop)
        (app.DATA / "imgscan.json").unlink(missing_ok=True)

    def go(self, body):
        async def runner():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                origin = {"Origin": f"http://{c.host}:{c.port}"}
                return await body(c, origin)
        return asyncio.run(runner())

    def test_scan_and_result(self):
        self.reply = (0, "noise\n" + json.dumps(REPORT))

        async def body(c, origin):
            self.gate = asyncio.Event()
            bad = await c.post("/api/svcscan/yok", headers=origin)
            ok = await c.post("/api/svcscan/jellyfin", headers=origin)
            again = await c.post("/api/svcscan/jellyfin", headers=origin)
            during = await (await c.get("/api/svcscan/jellyfin")).json()
            self.gate.set()
            for _ in range(50):
                d = await (await c.get("/api/svcscan/jellyfin")).json()
                if not d["running"]:
                    break
                await asyncio.sleep(0.02)
            upd = {"jellyfin": {"state": "available", "image_id": "sha256:a"}}
            with mock.patch.dict(self.app.SVC_UPDATES, upd, clear=True):
                svcs = await (await c.get("/api/services")).json()
            self.info = next(x for x in svcs if x["name"] == "jellyfin")["update_info"]
            return bad.status, ok.status, again.status, during, d
        bad, ok, again, during, done = self.go(body)
        self.assertEqual((bad, ok, again), (400, 200, 409))
        self.assertTrue(during["running"])
        self.assertTrue(done["result"]["ok"])
        self.assertEqual(done["result"]["counts"], {"critical": 2, "high": 1})
        self.assertEqual(done["result"]["image"], "jellyfin/jellyfin:latest")
        self.assertEqual(next(x for x in self.calls if x[:2] == ("docker", "run"))[-1], "jellyfin/jellyfin:latest")
        self.assertEqual(self.info["vulns"], 1)

    def test_failure_recorded_and_container_removed(self):
        self.reply = (1, "FATAL unable to initialize: docker daemon")

        async def body(c, origin):
            await c.post("/api/svcscan/jellyfin", headers=origin)
            for _ in range(50):
                d = await (await c.get("/api/svcscan/jellyfin")).json()
                if not d["running"]:
                    return d
                await asyncio.sleep(0.02)
        d = self.go(body)
        self.assertFalse(d["result"]["ok"])
        self.assertIn("docker daemon", d["result"]["error"])
        self.assertIn(("docker", "rm", "-f", I.RUN_NAME), [tuple(x) for x in self.calls])


if __name__ == "__main__":
    unittest.main()
