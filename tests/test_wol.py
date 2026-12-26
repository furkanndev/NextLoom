"""Uyandirma: paket her ag kartindan cikar, sihirbaz kablolu kartin MAC'ini kaydeder, dugme sonucu dogru soyler."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))

import wizard  # noqa: E402
import wol  # noqa: E402

MAC = "02:00:5e:10:20:30"


class FakeSocket:
    sent = []
    broken = ()

    def __init__(self, *a):
        self.src = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def setsockopt(self, *a):
        pass

    def bind(self, addr):
        if addr[0] in self.broken:
            raise OSError("adres yok")
        self.src = addr[0]

    def sendto(self, data, addr):
        FakeSocket.sent.append((self.src, addr[0], data))


class TestWol(unittest.TestCase):
    def send(self, addresses, broken=()):
        FakeSocket.sent, FakeSocket.broken = [], broken
        with mock.patch.object(wol, "local_addresses", return_value=addresses), mock.patch.object(wol.socket, "socket", FakeSocket):
            ok = wol.send(MAC, "192.168.1.150")
        return ok, FakeSocket.sent

    def test_packet_leaves_from_every_card(self):
        ok, sent = self.send(["192.168.1.5", "10.10.10.2"])
        self.assertTrue(ok)
        routes = {(s, d) for s, d, _ in sent}
        self.assertIn(("10.10.10.2", "255.255.255.255"), routes)
        self.assertIn(("192.168.1.5", "255.255.255.255"), routes)
        self.assertIn((None, "192.168.1.255"), routes)
        self.assertEqual({p for _, _, p in sent}, {b"\xff" * 6 + bytes.fromhex("02005e102030") * 16})

    def test_one_broken_card_does_not_stop_the_others(self):
        ok, sent = self.send(["169.254.1.1", "10.10.10.2"], broken=("169.254.1.1",))
        self.assertTrue(ok)
        self.assertIn("10.10.10.2", [s for s, _, _ in sent])

    def test_reports_failure_when_nothing_was_sent(self):
        with mock.patch.object(wol, "local_addresses", return_value=[]), mock.patch.object(wol.socket, "socket", side_effect=OSError):
            self.assertFalse(wol.send(MAC))


class TestWiredMac(unittest.TestCase):
    def lookup(self, rc, out):
        w = wizard.Wizard(Path(tempfile.mkdtemp()), bundle=None)
        w.target = wizard.Target("h", "u")
        with mock.patch.object(wizard.subprocess, "run", return_value=subprocess.CompletedProcess([], rc, out, "")):
            return w.wired_mac()

    def test_reads_address(self):
        self.assertEqual(self.lookup(0, MAC + "\n"), MAC.upper())

    def test_failure_is_empty_and_never_raises(self):
        for rc, out in ((0, ""), (255, ""), (0, "sacma"), (0, "00:00:00:00:00:00\n")):
            self.assertEqual(self.lookup(rc, out), "")

    @unittest.skipIf(sys.platform == "win32", "sembolik baglanti ve sh gerekir")
    def test_script_skips_wifi_usb_and_virtual_cards(self):
        net = Path(tempfile.mkdtemp())
        cards = (("br-1", None, False, "1", "02:00:00:00:00:01"), ("enp4s0", "pci0/a", False, "0", "02:00:00:00:00:02"),
                 ("enp5s0", "pci0/b", False, "1", "02:00:00:00:00:03"), ("enxusb", "pci0/usb1/c", False, "1", "02:00:00:00:00:04"),
                 ("wlp3s0", "pci0/d", True, "1", "02:00:00:00:00:05"))
        for name, dev, wifi, carrier, mac in cards:
            d = net / "net" / name
            d.mkdir(parents=True)
            (d / "address").write_text(mac + "\n")
            (d / "carrier").write_text(carrier + "\n")
            if wifi:
                (d / "wireless").mkdir()
            if dev:
                (net / dev).mkdir(parents=True)
                (d / "device").symlink_to(net / dev)

        def run():
            script = wizard.WIRED_MAC_SH.replace("/sys/class/net", str(net / "net"))
            return subprocess.run(["sh", "-c", script], capture_output=True, text=True).stdout.strip()
        self.assertEqual(run(), "02:00:00:00:00:03")   # kablosu takili olan once
        (net / "net/enp5s0/carrier").write_text("0\n")
        self.assertEqual(run(), "02:00:00:00:00:02")   # takili kablo yoksa ilk kablolu kart


class TestWiring(unittest.TestCase):
    """shell.py webview ister ve gercek ayari yukler; burada ice aktarilmaz, yalnizca okunur."""

    def test_wizard_finish_saves_the_mac(self):
        self.assertIn('"mac": w.wired_mac()', (ROOT / "desktop/shell.py").read_text(encoding="utf-8"))

    def test_panel_button_reports_a_missing_mac(self):
        js = (ROOT / "web/app.js").read_text(encoding="utf-8")
        text = "Uyandırılamadı: bu sunucunun MAC adresi kayıtlı değil."
        self.assertIn(text, js)
        self.assertIn(f'"{text}"', (ROOT / "web/i18n2.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
