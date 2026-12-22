"""Kablo teshisi: ayristiricilar + /api/network/link (sahte ethtool ve gunluk)."""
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
import linkdiag as L

ETHTOOL = """netlink error: Operation not permitted
Settings for enp4s0f2:
\tSupported ports: [ TP\t MII ]
\tSupported link modes:   10baseT/Half 10baseT/Full
\t                        100baseT/Half 100baseT/Full
\t                        1000baseT/Full
\tSupported pause frame use: Symmetric Receive-only
\tAdvertised link modes:  10baseT/Half 10baseT/Full
\t                        1000baseT/Full
\tLink partner advertised link modes:  10baseT/Half 10baseT/Full
\t                                     100baseT/Half 100baseT/Full
\tLink partner advertised pause frame use: Symmetric Receive-only
\tSpeed: 100Mb/s
\tDuplex: Full
\tLink detected: yes
"""
LOG = """1000.5 host kernel: r8169 0000:04:00.2 enp4s0f2: Link is Down
1005.0 host kernel: r8169 0000:04:00.2 enp4s0f2: Link is Up - 1Gbps/Full - flow control rx/tx
1006.0 host kernel: r8169 0000:04:00.2 enp4s0f2: Link is Down
1010.0 host kernel: r8169 0000:04:00.2 enp4s0f2: Link is Up - 100Mbps/Full - flow control rx/tx
5000.0 host kernel: e1000e 0000:00:1f.6 eno1: NIC Link is Up 1000 Mbps Full Duplex, Flow Control: None
"""


class Parsers(unittest.TestCase):
    def test_ethtool(self):
        self.assertEqual(L.parse_ethtool(ETHTOOL), {"supported": 1000, "partner": 100, "speed": 100, "duplex": "full", "link": True})
        self.assertEqual(L.parse_ethtool("ethtool: komut bulunamadı"),
                         {"supported": None, "partner": None, "speed": None, "duplex": None, "link": None})
        down = L.parse_ethtool("Settings for x:\n\tSupported link modes: 2500baseT/Full\n\tSpeed: Unknown!\n\tLink detected: no\n")
        self.assertEqual((down["supported"], down["speed"], down["link"]), (2500, None, False))

    def test_events_of_different_drivers(self):
        ev = L.parse_link_events(LOG)
        self.assertEqual([(e["up"], e["speed"]) for e in ev["enp4s0f2"]], [(False, None), (True, 1000), (False, None), (True, 100)])
        self.assertEqual(ev["eno1"], [{"t": 5000, "up": True, "speed": 1000}])

    def test_history_shows_gigabit_that_did_not_hold(self):
        s = L.summarize(L.parse_link_events(LOG)["enp4s0f2"], now=2000)
        self.assertEqual((s["best"], s["best_held"], s["drops"]), (1000, 1, 1))
        self.assertEqual(s["last"][0], {"t": 1010, "up": True, "speed": 100})

    def test_sleeping_computer_is_not_a_drop(self):
        ev = [{"t": 0, "up": True, "speed": 10}, {"t": 5, "up": False, "speed": None}, {"t": 6, "up": True, "speed": 100}]
        self.assertEqual(L.summarize(ev, now=9)["drops"], 0)

    def test_flicker_while_the_computer_powers_down_or_wakes_is_not_a_drop(self):
        U, D = lambda t, s: {"t": t, "up": True, "speed": s}, lambda t: {"t": t, "up": False, "speed": None}  # noqa: E731
        off = [U(0, 100), D(5000), U(5002, 100), D(5003), U(5005, 10)]
        wake = [D(9000), U(9005, 1000), D(9006), U(9019, 100)]
        self.assertEqual(L.summarize(off + wake, now=20000)["drops"], 0)
        real = [D(12000), U(12005, 100), D(12006), U(12012, 100)]
        self.assertEqual(L.summarize(off + wake + real, now=20000)["drops"], 1)

    def test_verdict(self):
        v = lambda **k: L.verdict({"supported": 1000, "partner": 1000, "speed": 1000, "link": True, **k})  # noqa: E731
        self.assertEqual(v(), "ok")
        self.assertEqual(v(link=False, speed=None), "no_cable")
        self.assertEqual(v(speed=10, partner=10), "asleep")
        self.assertEqual(v(speed=100, partner=100), "partner_low")
        self.assertEqual(v(speed=100), "below_both")
        self.assertEqual(v(speed=100, partner=None), "below")
        self.assertEqual(v(speed=100, supported=100), "card_limit")
        self.assertEqual(v(speed=1000, supported=2500), "ok")
        self.assertEqual(v(speed=100, supported=None), "unknown")


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class LinkApi(unittest.TestCase):
    def test_endpoint(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        import app
        import features
        log_rc = [0]

        async def fake_sh(*cmd, **kw):
            if cmd[0] == "ethtool":
                return 0, ETHTOOL
            if cmd[0] == "journalctl" and "_TRANSPORT=kernel" in cmd:
                return log_rc[0], LOG if log_rc[0] == 0 else "No journal files were opened due to insufficient permissions."
            return 0, ""

        async def go():
            app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(app.make_app()), cookies={"hl_session": "t"}) as c:
                first = await (await c.get("/api/network/link")).json()
                log_rc[0] = 1
                return first, await (await c.get("/api/network/link")).json()
        nic = [{"name": "enp4s0f2", "kind": "ethernet", "speed": 100, "state": "up"}, {"name": "wlp3s0", "kind": "wifi", "speed": None, "state": "up"}]
        with mock.patch.object(features, "sh", fake_sh), mock.patch.object(app, "DATA", t), mock.patch.object(L, "read_net", lambda: nic):
            ok, blind = asyncio.run(go())
        self.assertEqual([x["name"] for x in ok["links"]], ["enp4s0f2"])
        self.assertEqual((ok["links"][0]["verdict"], ok["links"][0]["history"]["best"]), ("partner_low", 1000))
        self.assertIsNone(blind["links"][0]["history"])   # okunamayan gunluk "hic olmadi" demek degildir
