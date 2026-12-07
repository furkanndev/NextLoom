import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))

try:
    import aiohttp  # noqa: F401
    import catalog
except ImportError:   # aiohttp yoksa (Windows) atla
    catalog = None

TS = "100.101.102.103"
BLOCK = "192.168.1.10:18200 {\n\ttls internal {\n\t}\n}\n"


@unittest.skipIf(catalog is None, "aiohttp gerekir")
class AddTailscale(unittest.TestCase):
    def test_adds_address_to_lan_block(self):
        self.assertIn(f"192.168.1.10:18200, {TS}:18200 {{", catalog.add_tailscale(BLOCK, TS))

    def test_idempotent(self):
        once = catalog.add_tailscale(BLOCK, TS)
        self.assertEqual(catalog.add_tailscale(once, TS), once)

    def test_no_tailscale_leaves_text(self):
        self.assertEqual(catalog.add_tailscale(BLOCK, ""), BLOCK)

    def test_updates_stale_tailscale_address(self):
        old = catalog.add_tailscale(BLOCK, "100.64.0.9")
        new = catalog.add_tailscale(old, TS)
        self.assertIn(f"192.168.1.10:18200, {TS}:18200 {{", new)
        self.assertNotIn("100.64.0.9", new)

    def test_domain_and_other_lines_untouched(self):
        text = "jellyfin.ev {\n\treverse_proxy 127.0.0.1:8096\n}\n:18200 {\n}\n"
        self.assertEqual(catalog.add_tailscale(text, TS), text)

    def test_every_block(self):
        out = catalog.add_tailscale(BLOCK + BLOCK.replace("18200", "18201"), TS)
        self.assertIn(f"{TS}:18200", out)
        self.assertIn(f"{TS}:18201", out)


@unittest.skipIf(catalog is None, "aiohttp gerekir")
class TailscaleIp(unittest.IsolatedAsyncioTestCase):
    async def test_parses_tailscale0(self):
        async def sh(*a, **k):
            return 0, f"5: tailscale0    inet {TS}/32 scope global tailscale0\n"
        with mock.patch.object(catalog.F, "sh", sh):
            self.assertEqual(await catalog.tailscale_ip(), TS)

    async def test_missing_interface_gives_empty(self):
        async def sh(*a, **k):
            return 1, 'Device "tailscale0" does not exist.'
        with mock.patch.object(catalog.F, "sh", sh):
            self.assertEqual(await catalog.tailscale_ip(), "")

    async def test_non_tailscale_range_ignored(self):
        async def sh(*a, **k):
            return 0, "5: tailscale0    inet 10.1.2.3/32 scope global tailscale0\n"
        with mock.patch.object(catalog.F, "sh", sh):
            self.assertEqual(await catalog.tailscale_ip(), "")

    async def test_sync_only_restarts_when_changed(self):
        import tempfile
        cf = Path(tempfile.mkdtemp()) / "Caddyfile"
        cf.write_text(BLOCK)
        applied = []

        async def apply(text):
            applied.append(text)
            cf.write_text(text)

        async def ts():
            return TS
        with mock.patch.object(catalog, "CADDYFILE", cf), mock.patch.object(catalog, "caddy_apply", apply), mock.patch.object(catalog, "tailscale_ip", ts):
            self.assertTrue(await catalog.sync_tailscale())
            self.assertFalse(await catalog.sync_tailscale())
        self.assertEqual(len(applied), 1)


if __name__ == "__main__":
    unittest.main()
