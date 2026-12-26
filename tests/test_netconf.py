"""NetworkManager'siz sunucularda ag ayari (deploy/remote/netconf.py): netplan (Ubuntu Server) ve /etc/network/interfaces (Debian)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REMOTE = Path(__file__).resolve().parents[1] / "deploy" / "remote"
sys.path.insert(0, str(REMOTE))

import netconf  # noqa: E402

try:
    import yaml
except ImportError:
    yaml = None

DHCP = """# This is the network config written by 'subiquity'
network:
  ethernets:
    enp1s0:
      dhcp4: true
  wifis:
    wlp2s0:
      dhcp4: true
      access-points:
        "Ev Agi":
          password: "cok-gizli"
  version: 2
"""
STATIC = """network:
  version: 2
  ethernets:
    lan0:
      match: {macaddress: "aa:bb:cc:dd:ee:ff"}
      set-name: enp1s0
      addresses: [192.168.1.9/24]
      nameservers: {addresses: [9.9.9.9]}
      routes:
        - {to: default, via: 192.168.1.1}
        - {to: 10.8.0.0/24, via: 192.168.1.2}
"""
DEBIAN = """# This file describes the network interfaces available on your system
source /etc/network/interfaces.d/*

auto lo
iface lo inet loopback

# The primary network interface
allow-hotplug enp1s0
iface enp1s0 inet dhcp
# This is an autoconfigured IPv6 interface
iface enp1s0 inet6 auto

allow-hotplug wlp2s0
iface wlp2s0 inet dhcp
\twpa-ssid Ev Agi
\twpa-psk  cok-gizli
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        p = mock.patch.object(netconf, "ETC", self.t / "etc")
        p.start()
        self.addCleanup(p.stop)
        for d in ("etc/netplan", "etc/network/interfaces.d"):
            (self.t / d).mkdir(parents=True)

    def write(self, rel, text):
        f = self.t / "etc" / rel
        f.write_text(text, encoding="utf-8", newline="\n")
        return f

    def apply(self, plan):
        for path, text in plan["new"].items():
            if text is None:
                Path(path).unlink(missing_ok=True)
            else:
                Path(path).write_text(text, encoding="utf-8", newline="\n")


@unittest.skipUnless(yaml, "PyYAML")
class Netplan(Base):
    def merged(self):
        """Gercek netplan birlestirmesi gibi: sozlukler ic ice, listeler ard arda."""
        def join(a, b):
            for k, v in b.items():
                if isinstance(v, dict) and isinstance(a.get(k), dict):
                    join(a[k], v)
                elif isinstance(v, list) and isinstance(a.get(k), list):
                    a[k] = a[k] + v
                else:
                    a[k] = v
            return a
        out = {}
        for f in sorted((self.t / "etc/netplan").glob("*.yaml")):
            join(out, yaml.safe_load(f.read_text(encoding="utf-8"))["network"])
        return out

    def test_static_address_over_dhcp(self):
        base = self.write("netplan/50-cloud-init.yaml", DHCP)
        self.apply(netconf.plan("netplan", "enp1s0", "192.168.1.20/24", "192.168.1.1", ["1.1.1.1", "8.8.8.8"]))
        d = self.merged()["ethernets"]["enp1s0"]
        self.assertEqual((d["dhcp4"], d["addresses"], d["routes"], d["nameservers"]["addresses"]),
                         (False, ["192.168.1.20/24"], [{"to": "default", "via": "192.168.1.1"}], ["1.1.1.1", "8.8.8.8"]))
        self.assertEqual(base.read_text(encoding="utf-8"), DHCP)   # gerekmedikce kurulumun dosyasina dokunulmaz

    def test_wifi_keeps_its_network(self):
        self.write("netplan/50-cloud-init.yaml", DHCP)
        self.apply(netconf.plan("netplan", "wlp2s0", "192.168.1.20/24", "192.168.1.1", ["1.1.1.1"]))
        d = self.merged()["wifis"]["wlp2s0"]
        self.assertEqual((d["dhcp4"], list(d["access-points"])), (False, ["Ev Agi"]))

    def test_old_static_address_is_replaced_not_added(self):
        self.write("netplan/00-installer.yaml", STATIC)
        self.apply(netconf.plan("netplan", "enp1s0", "192.168.1.20/24", "192.168.1.1", ["1.1.1.1"]))
        d = self.merged()["ethernets"]["lan0"]
        self.assertEqual((d["addresses"], d["nameservers"]["addresses"], d["set-name"]), (["192.168.1.20/24"], ["1.1.1.1"], "enp1s0"))
        self.assertEqual(sorted(r["to"] for r in d["routes"]), ["10.8.0.0/24", "default"])

    def test_cable_has_no_gateway_and_can_be_turned_off(self):
        self.write("netplan/50-cloud-init.yaml", DHCP)
        self.apply(netconf.plan("netplan", "enp1s0", "10.10.10.1/24"))
        d = self.merged()["ethernets"]["enp1s0"]
        self.assertEqual((d["dhcp4"], d["addresses"], d["optional"]), (False, ["10.10.10.1/24"], True))
        self.assertNotIn("routes", d)
        self.apply(netconf.plan("netplan", "enp1s0", None))
        self.assertEqual(self.merged()["ethernets"]["enp1s0"], {"dhcp4": True})

    def test_card_without_any_setting(self):
        self.write("netplan/50-cloud-init.yaml", "network: {version: 2}\n")
        self.apply(netconf.plan("netplan", "enp9s0", "10.10.10.1/24"))
        self.assertEqual(self.merged()["ethernets"]["enp9s0"]["addresses"], ["10.10.10.1/24"])
        self.apply(netconf.plan("netplan", "enp9s0", None))   # kapatinca otomatik adres
        self.assertEqual(self.merged()["ethernets"]["enp9s0"]["dhcp4"], True)

    def test_shared_setting_is_refused(self):
        self.write("netplan/01.yaml", "network: {version: 2, ethernets: {hepsi: {match: {name: 'en*'}, dhcp4: true}}}\n")
        with self.assertRaises(netconf.Refused):
            netconf.plan("netplan", "enp1s0", "10.10.10.1/24")

    @unittest.skipIf(os.name == "nt" or not shutil.which("netplan"), "gercek netplan")
    def test_real_netplan_accepts_the_files(self):
        for name, text, iface in (("50-cloud-init.yaml", DHCP, "enp1s0"), ("50-cloud-init.yaml", DHCP, "wlp2s0"), ("00-installer.yaml", STATIC, "enp1s0")):
            shutil.rmtree(self.t / "etc/netplan")
            (self.t / "etc/netplan").mkdir()
            self.write("netplan/" + name, text).chmod(0o600)
            for args in (("192.168.1.20/24", "192.168.1.1", ["1.1.1.1"]), ("10.10.10.1/24",)):
                self.apply(netconf.plan("netplan", iface, *args))
                shutil.rmtree(self.t / "run", True)
                r = subprocess.run(["netplan", "generate", "--root-dir", str(self.t)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                made = "".join(f.read_text() for f in (self.t / "run/systemd/network").glob("*.network") if iface in f.read_text())
                self.assertEqual([ln for ln in made.splitlines() if ln.startswith("Address=")], ["Address=" + args[0]], made)
                self.assertNotIn("DHCP=ipv4", made)
                self.assertEqual("Gateway=192.168.1.1" in made, len(args) == 3, made)


class Interfaces(Base):
    def setUp(self):
        super().setUp()
        self.f = self.write("network/interfaces", DEBIAN)

    def test_static_address(self):
        self.apply(netconf.plan("ifupdown", "enp1s0", "192.168.1.20/24", "192.168.1.1", ["1.1.1.1"]))
        text = self.f.read_text(encoding="utf-8")
        self.assertIn("iface enp1s0 inet static\n    address 192.168.1.20/24\n    gateway 192.168.1.1\n    dns-nameservers 1.1.1.1\n", text)
        self.assertIn("iface enp1s0 inet6 auto", text)
        self.assertNotIn("iface enp1s0 inet dhcp", text)

    def test_wifi_keeps_its_network(self):
        self.apply(netconf.plan("ifupdown", "wlp2s0", "192.168.1.20/24", "192.168.1.1", ["1.1.1.1"]))
        text = self.f.read_text(encoding="utf-8")
        self.assertIn("iface wlp2s0 inet static\n    address 192.168.1.20/24", text)
        self.assertIn("\twpa-ssid Ev Agi\n\twpa-psk  cok-gizli\n", text)

    def test_change_again_and_go_back_to_automatic(self):
        for ip in ("192.168.1.20/24", "192.168.1.21/24"):
            self.apply(netconf.plan("ifupdown", "enp1s0", ip, "192.168.1.1", ["1.1.1.1"]))
        self.assertEqual(self.f.read_text(encoding="utf-8").count("address "), 1)
        self.apply(netconf.plan("ifupdown", "enp1s0", None))
        self.assertEqual(self.f.read_text(encoding="utf-8"), DEBIAN)

    def test_cable_card_without_a_setting_is_added(self):
        self.apply(netconf.plan("ifupdown", "enp9s0", "10.10.10.1/24"))
        text = self.f.read_text(encoding="utf-8")
        self.assertTrue(text.endswith("\nallow-hotplug enp9s0\niface enp9s0 inet static\n    address 10.10.10.1/24\n"))
        self.assertNotIn("gateway", text)

    def test_setting_in_the_d_folder(self):
        f = self.write("network/interfaces.d/kablo", "auto enp5s0\niface enp5s0 inet dhcp\n")
        self.apply(netconf.plan("ifupdown", "enp5s0", "10.10.10.1/24"))
        self.assertIn("address 10.10.10.1/24", f.read_text(encoding="utf-8"))
        self.assertEqual(self.f.read_text(encoding="utf-8"), DEBIAN)


class Switch(Base):
    def test_plan_file_is_private_and_can_be_undone(self):
        f = self.write("network/interfaces", DEBIAN)
        save = self.t / "plan.json"
        calls = []
        with mock.patch.object(netconf, "run", lambda *a: calls.append(a) or (0, "")), mock.patch.object(netconf, "backend", lambda i: "ifupdown"):
            netconf.main(["prepare", str(save), "enp1s0", "192.168.1.20/24", "192.168.1.1", "1.1.1.1"])
            self.assertEqual(f.read_text(encoding="utf-8"), DEBIAN)   # hazirlik bir sey degistirmez
            if os.name != "nt":
                self.assertEqual(save.stat().st_mode & 0o777, 0o600)
            netconf.main(["switch", str(save), "new"])
            self.assertIn("192.168.1.20/24", f.read_text(encoding="utf-8"))
            names = [c[0] for c in calls]
            self.assertLess(names.index("ifdown"), names.index("ifup"))
            netconf.main(["switch", str(save), "old"])
        self.assertEqual(f.read_text(encoding="utf-8"), DEBIAN)

    @unittest.skipUnless(yaml, "PyYAML")
    def test_refused_netplan_setting_is_rolled_back(self):
        f = self.write("netplan/50-cloud-init.yaml", DHCP)
        save = self.t / "plan.json"
        with mock.patch.object(netconf, "run", lambda *a: (1, "hata") if a[:2] == ("netplan", "generate") else (0, "")), mock.patch.object(netconf, "backend", lambda i: "netplan"):
            netconf.main(["prepare", str(save), "enp1s0", "192.168.1.20/24", "192.168.1.1", "1.1.1.1"])
            self.assertEqual(netconf.main(["switch", str(save), "new"]), 1)
        self.assertEqual([p.name for p in f.parent.iterdir()], [f.name])


@unittest.skipIf(os.name == "nt", "Linux betikleri")
class Scripts(unittest.TestCase):
    """staticip.sh ve directlink.sh NetworkManager yokken netconf.py'yi kullanir."""

    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        (self.t / "bin").mkdir()
        self.log = self.t / "log"
        self.log.write_text("")
        for n, d in (("eth0", "device"), ("wlan0", "device"), ("wlan0", "wireless")):
            (self.t / "root/sys/class/net" / n / d).mkdir(parents=True)
        net = self.t / "etc/network"
        net.mkdir(parents=True)
        self.f = net / "interfaces"
        self.f.write_text("allow-hotplug wlan0\niface wlan0 inet dhcp\n\twpa-ssid Ev\nallow-hotplug eth0\niface eth0 inet dhcp\n")
        self.stub("sudo", '[ "$1" = -n ] && shift; echo "sudo $*" >> "$LOG"; exec "$@"')
        self.stub("ip", 'case "$*" in *"route show default"*) echo "default via 192.168.1.1 dev wlan0";; *"dev wlan0"*) echo "3: wlan0 inet 192.168.1.10/24 scope global";; *"dev eth0"*) grep -q "address 10" "$NL_ETC/network/interfaces" && echo "2: eth0 inet 10.10.10.150/24 scope global";; *"addr show scope global"*) echo "3: wlan0 inet 192.168.1.10/24 scope global";; esac; true')
        for n in ("systemd-run", "systemctl", "ifup", "ifdown", "ufw", "ping", "docker"):
            self.stub(n, f'echo "{n} $*" >> "$LOG"; [ {n} != ping ]')

    def stub(self, name, body):
        f = self.t / "bin" / name
        f.write_text("#!/bin/bash\n" + body + "\n")
        f.chmod(0o755)

    def sh(self, script, *args):
        env = {**os.environ, "PATH": f"{self.t / 'bin'}:/usr/bin:/bin", "LOG": str(self.log), "YT_ROOT": str(self.t / "root"), "NL_ETC": str(self.t / "etc"), "NL_JOBS": str(self.t / "jobs"), "NL_BACKEND": "ifupdown"}
        return subprocess.run(["bash", str(REMOTE / script), *args], capture_output=True, text=True, env=env)

    def test_static_ip_is_prepared_with_a_way_back(self):
        info = json.loads(self.sh("staticip.sh", "info").stdout)
        self.assertEqual((info["supported"], info["iface"], info["ip"]), (True, "wlan0", "192.168.1.10"))
        r = self.sh("staticip.sh", "apply", "192.168.1.20/24", "192.168.1.1", "1.1.1.1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("inet dhcp", self.f.read_text())   # SSH kapandiktan sonra uygulanir
        runs = [ln for ln in self.log.read_text().splitlines() if ln.startswith("systemd-run")]
        self.assertIn("--on-active=90", runs[0])
        self.assertRegex(runs[0], r"switch .* old$")
        self.assertRegex(runs[1], r"switch .* new$")

    def test_direct_cable_on_and_off(self):
        before = self.f.read_text()
        r = self.sh("directlink.sh", "on")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("iface eth0 inet static\n    address 10.10.10.150/24\n", self.f.read_text())
        self.assertIn("ufw allow from 10.10.10.0/24", self.log.read_text())
        self.assertTrue(json.loads(self.sh("directlink.sh", "status").stdout)["on"])
        self.assertEqual(self.sh("directlink.sh", "off").returncode, 0)
        self.assertEqual(self.f.read_text(), before)


if __name__ == "__main__":
    unittest.main()
