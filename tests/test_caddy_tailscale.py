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

    async def _sync(self, text, lan="192.168.1.77", local=("192.168.1.77", "10.10.10.1")):
        import tempfile
        cf = Path(tempfile.mkdtemp()) / "Caddyfile"
        cf.write_text(text)
        applied, ufw = [], []

        async def apply(t):
            applied.append(t)
            cf.write_text(t)

        async def ts():
            return TS

        async def lan_ip():
            return lan

        async def local_ips():
            return set(local)

        async def lan_sources():
            return ["192.168.1.0/24"]

        async def sh(*a, **k):
            ufw.append(a)
            return 0, ""
        with mock.patch.object(catalog, "CADDYFILE", cf), mock.patch.object(catalog, "caddy_apply", apply), mock.patch.object(catalog, "tailscale_ip", ts),                 mock.patch.object(catalog, "lan_ip", lan_ip), mock.patch.object(catalog, "local_ips", local_ips),                 mock.patch.object(catalog, "lan_sources", lan_sources), mock.patch.object(catalog.F, "sh", sh):
            first = await catalog.sync_addresses()
            second = await catalog.sync_addresses()
        return first, second, applied, ufw

    async def test_sync_only_restarts_when_changed(self):
        first, second, applied, ufw = await self._sync(BLOCK, lan="192.168.1.10", local=("192.168.1.10",))
        self.assertTrue(first)
        self.assertFalse(second)
        self.assertEqual(len(applied), 1)
        self.assertEqual(ufw, [])   # LAN adresi ayni: guvenlik duvarina dokunulmaz

    async def test_sync_rewrites_stale_lan_ip_and_opens_firewall(self):
        first, second, applied, ufw = await self._sync(BLOCK)
        self.assertTrue(first and not second)
        self.assertIn(f"192.168.1.77:18200, {TS}:18200 {{", applied[0])
        self.assertNotIn("192.168.1.10", applied[0])
        self.assertTrue(any(a[:6] == ("ufw", "allow", "from", "192.168.1.0/24", "to", "any") and "18200" in a for a in ufw))


class FixLanIp(unittest.TestCase):
    def test_keeps_addresses_still_on_machine(self):
        text = "10.10.10.1:18000 {\n}\n"
        self.assertEqual(catalog.fix_lan_ip(text, "192.168.1.77", {"10.10.10.1", "192.168.1.77"}), text)

    def test_keeps_tailscale_part_and_ignores_loopback_fallback(self):
        text = f"192.168.1.10:18200, {TS}:18200 {{\n}}\n"
        self.assertEqual(catalog.fix_lan_ip(text, "192.168.1.77", {"192.168.1.77"}), f"192.168.1.77:18200, {TS}:18200 {{\n}}\n")
        self.assertEqual(catalog.fix_lan_ip(text, "127.0.0.1", set()), text)

    def test_skips_public_and_domain(self):
        text = "8.8.8.8:443 {\n}\njellyfin.ev {\n}\n"
        self.assertEqual(catalog.fix_lan_ip(text, "192.168.1.77", set()), text)


if __name__ == "__main__":
    unittest.main()
