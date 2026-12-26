"""Kabloyla baglan akisi: deploy/remote/wifi.sh (Linux, sahte nmcli/ip) ve sihirbazin Windows tarafi (sahte ssh/powershell)."""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))

import winwifi  # noqa: E402
import wizard  # noqa: E402

PASSWORD = "cok gizli;parola\\1"
HEX = "Şarkı: Evi".encode().hex()


def done(rc=0, out="", err=""):
    return subprocess.CompletedProcess([], rc, out, err)


@unittest.skipIf(os.name == "nt", "Linux betigi")
class WifiScript(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        (self.t / "bin").mkdir()
        self.log = self.t / "log"
        self.log.write_text("")
        self.root = self.t / "root"
        for d in ("eth0/device", "wlan0/device", "wlan0/wireless", "docker0"):
            (self.root / "sys/class/net" / d).mkdir(parents=True)
        self.profiles = self.root / "etc/NetworkManager/system-connections"
        self.profiles.mkdir(parents=True)
        self.wired = self.t / "wired"       # varsa kablodan varsayilan yol var
        self.wired.touch()
        self.wifi_ip = self.t / "wifi_ip"   # varsa Wi-Fi bagli
        self.stub("sudo", '[ "$1" = -n ] && shift; echo "sudo $*" >> "$LOG"; exec "$@"')
        self.stub("sleep", "true")
        self.stub("ip", f'''echo "ip $*" >> "$LOG"
case "$*" in
  *"route del default dev eth0"*) [ -e "{self.wired}" ] && rm "{self.wired}";;
  *"route show default"*) [ ! -e "{self.wired}" ] || echo "default via 192.168.137.1 dev eth0 metric 100"; [ ! -e "{self.wifi_ip}" ] || echo "default via 192.168.1.1 dev wlan0 metric 600";;
  *"route get"*) if [ -e "{self.wired}" ]; then echo "1.1.1.1 via 192.168.137.1 dev eth0 src 192.168.137.5"; else echo "1.1.1.1 via 192.168.1.1 dev wlan0 src 192.168.1.11"; fi;;
  *"addr show dev wlan0"*) [ ! -e "{self.wifi_ip}" ] || echo "3: wlan0 inet 192.168.1.11/24 scope global";;
esac''')
        self.nmcli()

    def stub(self, name, body):
        f = self.t / "bin" / name
        f.write_text("#!/bin/bash\n" + body + "\n")
        f.chmod(0o755)

    def nmcli(self, up=None, state="100 (connected)", old=""):
        up = up or f'touch "{self.wifi_ip}"'
        self.stub("nmcli", f'''echo "nmcli $*" >> "$LOG"
case "$*" in
  *"SIGNAL,SECURITY,SSID-HEX"*) printf '%s\\n' "40:WPA2:{HEX}" "80:WPA1 WPA2:{HEX}" "55::4d697361666972" "60:WPA3:4142" "50:WPA2 802.1X:4344" "30:WPA2:" ;;
  *"con up"*) {up} ;;
  *GENERAL.STATE*) echo "{state}" ;;
  *"device modify eth0"*) rm -f "{self.wired}" ;;
  *"UUID,NAME,DEVICE con show"*) printf '%s\\n' "{old}" ;;
esac''')

    def sh(self, *args, stdin=None, **env):
        e = {**os.environ, "PATH": f"{self.t / 'bin'}:{os.environ['PATH']}", "LOG": str(self.log), "YT_ROOT": str(self.root), "SSH_CONNECTION": "192.168.137.1 5 192.168.137.5 22", **env}
        return subprocess.run(["bash", str(ROOT / "deploy/remote/wifi.sh"), *args], capture_output=True, text=True, env=e, input=stdin or "")

    def join(self, **kw):
        req = {"hex": HEX, "security": "wpa", "password": PASSWORD, "hidden": False, **kw}
        return self.sh("connect", stdin=json.dumps(req))

    def calls(self):
        return self.log.read_text()

    def test_status_finds_the_wireless_card(self):
        st = json.loads(self.sh("status").stdout)
        self.assertEqual((st["iface"], st["nm"], st["ip"], st["over_wifi"]), ("wlan0", True, "", False))

    def test_status_without_wireless_card(self):
        shutil.rmtree(self.root / "sys/class/net/wlan0")
        self.assertEqual(json.loads(self.sh("status").stdout)["iface"], "")

    def test_list_keeps_the_strongest_and_names_the_security(self):
        r = self.sh("list")
        self.assertEqual(r.returncode, 0, r.stderr)
        nets = json.loads(r.stdout)["networks"]
        self.assertEqual([(n["ssid"], n["signal"], n["security"]) for n in nets],
                         [("Şarkı: Evi", 80, "wpa"), ("AB", 60, "sae"), ("Misafir", 55, "open"), ("CD", 50, "enterprise")])

    def test_connect_keeps_the_password_out_of_commands(self):
        r = self.join()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout.splitlines()[-1]), {"ip": "192.168.1.11"})
        self.assertNotIn("gizli", self.calls() + r.stdout + r.stderr)
        f, = self.profiles.iterdir()
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        text = f.read_text()
        self.assertIn("psk=cok\\sgizli;parola\\\\1\n", text)
        self.assertIn("key-mgmt=wpa-psk\n", text)
        self.assertIn("ssid=" + "".join(f"{b};" for b in bytes.fromhex(HEX)) + "\n", text)
        self.assertNotIn("hidden", text)

    def test_connect_open_and_hidden(self):
        self.assertEqual(self.join(security="open", password="", hidden=True).returncode, 0)
        text = next(self.profiles.iterdir()).read_text()
        self.assertIn("hidden=true", text)
        self.assertNotIn("wifi-security", text)

    def test_connect_replaces_our_older_profile_only(self):
        self.nmcli(old="aaaa-1:nextloom-wifi:\nbbbb-2:Ev:")
        self.assertEqual(self.join().returncode, 0)
        self.assertIn("con delete uuid aaaa-1", self.calls())
        self.assertNotIn("bbbb-2", self.calls())

    def test_wrong_password_leaves_nothing_behind(self):
        self.nmcli(up='echo "Error: Secrets were required, but not provided" >&2; exit 4', old="aaaa-1:nextloom-wifi:")
        r = self.join()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("parola", r.stderr.lower())
        self.assertNotIn("con delete uuid aaaa-1", self.calls())
        self.assertRegex(self.calls(), r"con delete uuid [0-9a-f-]{36}")

    def test_connect_rejects_bad_requests(self):
        for bad in ({"hex": ""}, {"hex": "zz"}, {"hex": "41" * 33}, {"password": "kisa"}, {"password": "a\nb" * 5}, {"security": "enterprise"}):
            self.assertNotEqual(self.join(**bad).returncode, 0, bad)
        self.assertEqual(list(self.profiles.iterdir()), [])

    def test_connect_refuses_when_the_session_runs_over_wifi(self):
        self.wifi_ip.touch()
        r = self.sh("connect", stdin=json.dumps({"hex": HEX, "security": "wpa", "password": PASSWORD}), SSH_CONNECTION="192.168.1.5 5 192.168.1.11 22")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(list(self.profiles.iterdir()), [])

    def test_release_moves_the_internet_to_wifi(self):
        self.wifi_ip.touch()
        r = self.sh("release")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("device modify eth0 ipv4.never-default yes ipv4.ignore-auto-dns yes", self.calls())
        self.assertNotIn("con mod", self.calls())   # kalici degil: kablo sonra modeme takilirsa internet verebilsin

    def test_release_without_networkmanager_on_the_cable(self):
        self.wifi_ip.touch()
        self.nmcli(state="10 (unmanaged)")
        self.assertEqual(self.sh("release").returncode, 0)
        self.assertIn("ip route del default dev eth0", self.calls())
        self.assertFalse(self.wired.exists())

    # ------------------------------------------------ iki Wi-Fi karti (dahili + USB)
    def second_card(self, old="", session="wlan0"):
        """wlan0 dahili ve bagli (192.168.1.11), wlxusb USB; oturum istenen karttan."""
        net = self.root / "sys/class/net/wlxusb"
        (net / "wireless").mkdir(parents=True)
        (self.root / "sys/devices/usb2/2-2").mkdir(parents=True)
        (net / "device").symlink_to(self.root / "sys/devices/usb2/2-2")
        self.wired.unlink()
        usb = self.t / "usb_ip"
        first = self.t / "first"
        first.touch()
        self.stub("ip", f'''echo "ip $*" >> "$LOG"
case "$*" in
  *"route show default"*) [ ! -e "{first}" ] || echo "default via 192.168.1.1 dev wlan0"; [ ! -e "{usb}" ] || echo "default via 192.168.1.1 dev wlxusb";;
  *"route get"*) if [ -e "{first}" ]; then echo "1.1.1.1 dev wlan0"; else echo "1.1.1.1 dev wlxusb"; fi;;
  *"addr show dev wlan0"*) [ ! -e "{first}" ] || echo "3: wlan0 inet 192.168.1.11/24 scope global";;
  *"addr show dev wlxusb"*) [ ! -e "{usb}" ] || echo "4: wlxusb inet 192.168.1.12/24 scope global";;
esac''')
        self.stub("nmcli", f'''echo "nmcli $*" >> "$LOG"
case "$*" in
  *"con up"*) touch "{usb}" ;;
  *"device disconnect wlan0"*) rm -f "{first}" ;;
  *"UUID,NAME,DEVICE con show"*) printf '%s\\n' "{old}" ;;
esac''')
        self.stub("networkctl", f'''echo "networkctl $*" >> "$LOG"; case "$*" in status*) echo "Network File: /run/systemd/network/zzzz-dracut-default.network";; esac''')
        self.stub("systemctl", 'exit 0')
        (self.root / "etc/systemd/network").mkdir(parents=True)
        if session == "usb":
            usb.touch()
        return {"SSH_CONNECTION": "192.168.1.5 5 192.168.1.1%d 22" % (2 if session == "usb" else 1)}

    def test_both_cards_are_listed(self):
        env = self.second_card()
        cards = json.loads(self.sh("status", **env).stdout)["cards"]
        self.assertEqual([(c["iface"], c["usb"], c["ip"], c["session"]) for c in cards], [("wlan0", False, "192.168.1.11", True), ("wlxusb", True, "", False)])

    def test_other_card_joins_without_cutting_the_session(self):
        env = self.second_card(old="aaaa-1:nextloom-wifi:wlan0\nbbbb-2:nextloom-wifi:")
        r = self.sh("connect", "wlxusb", stdin=json.dumps({"hex": HEX, "security": "wpa", "password": PASSWORD}), **env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.splitlines()[-1]), {"ip": "192.168.1.12"})
        self.assertIn("ifname wlxusb", self.calls())
        self.assertIn("interface-name=wlxusb\n", next(self.profiles.iterdir()).read_text())
        self.assertIn("con delete uuid bbbb-2", self.calls())
        self.assertNotIn("con delete uuid aaaa-1", self.calls())   # oturum o karttan suruyor
        self.assertNotEqual(self.sh("connect", "wlan0", stdin=json.dumps({"hex": HEX, "security": "wpa", "password": PASSWORD}), **env).returncode, 0)

    def test_release_retires_the_other_card(self):
        env = self.second_card(old="aaaa-1:nextloom-wifi:wlan0\ncccc-3:nextloom-wifi:wlxusb", session="usb")
        r = self.sh("release", "wlxusb", **env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("device disconnect wlan0", self.calls())
        self.assertIn("con delete uuid aaaa-1", self.calls())
        self.assertNotIn("con delete uuid cccc-3", self.calls())

    def test_release_refuses_while_the_session_uses_the_other_card(self):
        env = self.second_card()
        self.assertNotEqual(self.sh("release", "wlxusb", **env).returncode, 0)
        self.assertNotIn("disconnect", self.calls())

    def test_networkd_leaves_the_wifi_cards_alone(self):
        env = self.second_card()
        r = self.sh("prepare", "wlxusb", **env)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = self.root / "etc/systemd/network"
        self.assertEqual([f.name for f in d.iterdir()], ["05-nextloom-wlxusb.network"])   # oturumun kartina simdilik dokunulmaz
        self.assertIn("Unmanaged=yes", (d / "05-nextloom-wlxusb.network").read_text())
        self.stub("networkctl", 'echo "Network File: /run/systemd/network/10-netplan-wlxusb.network"')
        (d / "05-nextloom-wlxusb.network").unlink()
        self.sh("prepare", "wlxusb", **env)
        self.assertEqual(list(d.iterdir()), [])   # netplan'in kendi Wi-Fi ayari bozulmaz

    def test_unknown_card_is_refused(self):
        self.assertNotEqual(self.sh("list", "eth0").returncode, 0)
        self.assertNotEqual(self.sh("list", "../x").returncode, 0)

    def test_release_never_cuts_the_only_internet(self):
        self.assertNotEqual(self.sh("release").returncode, 0)
        self.assertTrue(self.wired.exists())


class CableWizard(unittest.TestCase):
    ADAPTERS = {"cable": [{"name": "Ethernet", "guid": "{11111111-1111-1111-1111-111111111111}", "index": 6, "ips": [["10.10.10.2", 24, "Manual"]]}],
                "net": [{"name": "Wi-Fi", "guid": "{22222222-2222-2222-2222-222222222222}"}]}

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.w = wizard.Wizard(self.dir, bundle=None)
        self.w.known_hosts = self.dir / "known_hosts"

    def shared(self, on=True):
        a = json.loads(json.dumps(self.ADAPTERS))
        if on:
            a["cable"][0]["ips"] = [["192.168.137.1", 24, "Manual"]]
        return done(0, json.dumps(a))

    @staticmethod
    def script(call):
        """Yonetici olarak calisacak betigin acik hali."""
        return base64.b64decode(call.args[0].split("-EncodedCommand','")[1].split("'")[0]).decode("utf-16-le")

    def test_share_turns_on_and_remembers_the_old_address(self):
        with mock.patch.object(self.w, "_powershell", side_effect=[self.shared(False), done(), self.shared()]) as ps:
            self.assertTrue(self.w.cable_share()["ok"])
        text = self.script(ps.call_args_list[1])
        self.assertIn("EnableSharing(0)", text)
        self.assertIn(self.ADAPTERS["cable"][0]["guid"], text)
        self.assertEqual(wizard.Wizard(self.dir, None).data["cable"]["old"], ["10.10.10.2", 24])
        self.w.reset()
        self.assertEqual(self.w.data["cable"]["old"], ["10.10.10.2", 24])

    def test_share_does_not_ask_again_when_already_on(self):
        with mock.patch.object(self.w, "_powershell", return_value=self.shared()) as ps:
            self.assertTrue(self.w.cable_share()["ok"])
        self.assertEqual(ps.call_count, 1)

    def test_share_never_guesses_the_adapter(self):
        none = {"cable": [], "net": self.ADAPTERS["net"]}
        two = {"cable": self.ADAPTERS["cable"] * 2, "net": self.ADAPTERS["net"]}
        offline = {"cable": self.ADAPTERS["cable"], "net": []}
        evil = {"cable": [{"name": "x", "guid": "'; calc; '", "ips": []}], "net": self.ADAPTERS["net"]}
        for a in (none, two, offline, evil):
            with mock.patch.object(self.w, "_powershell", return_value=done(0, json.dumps(a))) as ps:
                r = self.w.cable_share()
            self.assertFalse(r["ok"])
            self.assertTrue(r["error"])
            self.assertEqual(ps.call_count, 1)

    def test_share_failure_is_reported(self):
        with mock.patch.object(self.w, "_powershell", side_effect=[self.shared(False), done(1), self.shared(False), self.shared(False)]), \
                mock.patch.object(wizard.time, "sleep"), mock.patch.object(wizard.time, "monotonic", side_effect=[0, 1, 99]):
            r = self.w.cable_share()
        self.assertFalse(r["ok"])
        self.assertTrue(r["manual"])

    def test_unshare_restores_the_old_address(self):
        self.w.data["cable"] = {"guid": self.ADAPTERS["cable"][0]["guid"], "old": ["10.10.10.2", 24]}
        with mock.patch.object(self.w, "_powershell", side_effect=[done(), self.shared(False)]) as ps:
            self.assertTrue(self.w.cable_unshare()["ok"])
        text = self.script(ps.call_args_list[0])
        self.assertIn("DisableSharing", text)
        self.assertIn("10.10.10.2", text)
        self.assertIsNone(self.w.data["cable"])

    def test_unshare_leaves_sharing_we_did_not_start(self):
        with mock.patch.object(self.w, "_powershell") as ps:
            self.assertTrue(self.w.cable_unshare()["ok"])
        ps.assert_not_called()

    def test_declined_unshare_is_remembered(self):
        self.w.data["cable"] = {"guid": self.ADAPTERS["cable"][0]["guid"], "old": None}
        with mock.patch.object(self.w, "_powershell", side_effect=[done(1), self.shared()]):
            self.assertFalse(self.w.cable_unshare()["ok"])
        self.assertTrue(self.w.data["cable"])

    def test_find_scans_the_cable_network_only(self):
        seen = []

        def probe(ip):
            seen.append(ip)
            return ip == "192.168.137.77"
        with mock.patch.object(self.w, "_powershell", return_value=self.shared()), mock.patch.object(wizard, "ssh_open", side_effect=probe):
            r = self.w.cable_find()
        self.assertEqual((r["ok"], r["hosts"]), (True, ["192.168.137.77"]))
        self.assertEqual(len(seen), 253)
        self.assertNotIn("192.168.137.1", seen)

    def test_find_tells_ssh_is_missing(self):
        with mock.patch.object(self.w, "_powershell", side_effect=[self.shared(), done(0, "192.168.137.9\n")]), \
                mock.patch.object(wizard, "ssh_open", return_value=False):
            r = self.w.cable_find()
        self.assertFalse(r["ok"])
        self.assertIn("192.168.137.9", r["error"])
        self.assertIn("SSH", r["error"])

    V6 = "fe80::211:22ff:fe33:4455 00-11-22-33-44-55\n"

    def find_v6(self, out, reach=True):
        with mock.patch.object(self.w, "_powershell", side_effect=[self.shared(), done(0, out)]), \
                mock.patch.object(wizard, "ssh_open", side_effect=lambda ip: reach and ip.startswith("fe80")):
            return self.w.cable_find()

    def test_server_without_an_ipv4_address_is_still_found(self):
        r = self.find_v6(self.V6)
        self.assertEqual((r["ok"], r["fix"]), (False, True))
        self.assertIn("adres istemiyor", r["error"])
        self.assertFalse(self.find_v6(self.V6, reach=False).get("fix"))
        self.assertFalse(self.find_v6("fe80::1 & calc 00-11-22-33-44-55\n2001:db8::1 00-11-22-33-44-55\n").get("fix"))

    def test_fix_opens_a_console_and_asks_for_dhcp(self):
        self.assertFalse(self.w.cable_fix("ali")["ok"])   # once bulunmali
        self.find_v6(self.V6)
        with mock.patch.object(wizard.subprocess, "Popen") as popen:
            self.assertFalse(self.w.cable_fix("ali & calc")["ok"])
            popen.assert_not_called()
            self.assertTrue(self.w.cable_fix("ali")["ok"])
        text = Path(popen.call_args.args[0][-1]).read_text(encoding="utf-8")
        self.assertIn("ali@fe80::211:22ff:fe33:4455%%6 ", text)   # .cmd dosyasinda % iki kez yazilir
        self.assertIn("00:11:22:33:44:55", text)

    @unittest.skipIf(os.name == "nt", "sh")
    def test_fix_commands_on_each_kind_of_server(self):
        cases = {"netplan": (["netplan"], "netplan set ethernets.eth0.dhcp4=true"), "nm": (["netplan", "nmcli"], "nmcli con up nextloom-kablo-oto"), "debian": (["ifup"], "ifup --force eth0")}
        for name, (tools, want) in cases.items():
            t = Path(tempfile.mkdtemp())
            self.addCleanup(shutil.rmtree, t, True)
            (t / "bin").mkdir()
            (t / "net/eth0").mkdir(parents=True)
            (t / "net/eth0/address").write_text("00:11:22:33:44:55\n")
            (t / "interfaces").write_text("auto lo\n")
            for x in ("sleep", "ip", *tools):
                (t / "bin" / x).write_text(f'#!/bin/sh\necho "{x} $*" >> {t}/log\n')
                (t / "bin" / x).chmod(0o755)
            for x in ("grep", "cut", "echo"):
                os.symlink(shutil.which(x), t / "bin" / x)
            code = wizard.DHCP_SH.replace("@MAC@", "00:11:22:33:44:55").replace("/sys/class/net/", f"{t}/net/").replace("cut -d/ -f5", f"cut -d/ -f{len(t.parts) + 2}").replace("/etc/network/interfaces", f"{t}/interfaces")
            self.assertNotRegex(wizard.DHCP_SH, "[\"'%\n]")   # cmd icinde tirnak icine girer
            r = subprocess.run([shutil.which("sh"), "-c", code], env={"PATH": str(t / "bin")}, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, name + r.stderr)
            self.assertIn(want, (t / "log").read_text(), name)
            self.assertEqual("iface eth0 inet dhcp" in (t / "interfaces").read_text(), name == "debian")

    # ------------------------------------------------ Wi-Fi
    def join(self, reach=True, release=0, saved=None, **kw):
        self.w.target = wizard.Target("192.168.137.5", "ali")
        self.w.data["done"] = ["connect"]
        seen = []

        def fake(argv, **k):
            seen.append((argv, k.get("input")))
            line = argv[-1]
            if "wifi.sh connect" in line:
                return done(0, '{"ip": "192.168.1.11"}\n')
            if "wifi.sh release" in line:
                return done(release, "", "x")
            if "ssh_host" in line:
                return done(0, "ssh-ed25519 AAAA root@x\n")
            if line == "true":
                return done(0 if reach else 255)
            return done()
        args = {"ssid_hex": HEX, "security": "wpa", "password": PASSWORD, "hidden": False, "use_saved": False, **kw}
        with mock.patch.object(wizard.subprocess, "run", side_effect=fake), mock.patch.object(wizard.time, "sleep"), \
                mock.patch.object(wizard.time, "monotonic", side_effect=range(0, 9000, 10)), mock.patch.object(winwifi, "password", return_value=saved):
            return self.w.wifi_join(**args), seen

    def test_join_switches_to_the_wifi_address(self):
        r, seen = self.join()
        self.assertEqual((r["ok"], r["host"]), (True, "192.168.1.11"))
        again = wizard.Wizard(self.dir, None)
        self.assertEqual((again.target.host, again.data["done"]), ("192.168.1.11", ["connect"]))
        lines = [a[-1] for a, _ in seen]
        release = next(i for i, x in enumerate(lines) if "wifi.sh release" in x)
        self.assertLess(lines.index("true"), release)   # once yeni adres kanitlanir
        self.assertIn("ali@192.168.1.11", seen[release][0])
        self.assertIn("192.168.1.11 ssh-ed25519 AAAA", self.w.known_hosts.read_text())

    def test_password_only_travels_on_stdin(self):
        _, seen = self.join()
        self.assertFalse([a for a, _ in seen if "gizli" in " ".join(a)])
        self.assertEqual(json.loads(next(i for a, i in seen if "wifi.sh connect" in a[-1]))["password"], PASSWORD)
        self.assertNotIn("gizli", (self.dir / "wizard.json").read_text())

    def test_join_uses_the_password_saved_in_windows(self):
        _, seen = self.join(saved="windowstaki", password="", use_saved=True)
        self.assertEqual(json.loads(next(i for a, i in seen if "wifi.sh connect" in a[-1]))["password"], "windowstaki")
        r, seen = self.join(saved=None, password="", use_saved=True)
        self.assertEqual((r["ok"], r["ask_password"], seen), (False, True, []))

    def test_unreachable_wifi_address_keeps_the_cable(self):
        r, seen = self.join(reach=False)
        self.assertFalse(r["ok"])
        self.assertEqual(self.w.target.host, "192.168.137.5")
        self.assertFalse([a for a, _ in seen if "wifi.sh release" in a[-1]])

    def test_join_warns_when_internet_stays_on_the_cable(self):
        r, _ = self.join(release=1)
        self.assertEqual((r["ok"], bool(r["warning"])), (True, True))

    def test_scan_installs_networkmanager_when_missing(self):
        self.w.target = wizard.Target("192.168.137.5", "ali")
        nets = json.dumps({"networks": [{"hex": HEX, "ssid": "Şarkı: Evi", "signal": 80, "security": "wpa"}]})
        with mock.patch.object(self.w, "_ssh", side_effect=[done(0, '{"iface": "wlan0", "nm": false, "ip": ""}'), done(), done(0, nets)]) as ssh, \
                mock.patch.object(winwifi, "saved", return_value={HEX}):
            r = self.w.wifi_scan()
        self.assertEqual([c.args[0][2] for c in ssh.call_args_list], ["status", "prepare", "list"])
        self.assertTrue(r["networks"][0]["saved"])

    CARDS = [{"iface": "wlp3s0", "usb": False, "ip": "192.168.1.9", "session": True}, {"iface": "wlxusb", "usb": True, "ip": "", "session": False}]

    def scan_two(self, card=""):
        self.w.target = wizard.Target("192.168.1.9", "ali")
        status = json.dumps({"iface": "wlp3s0", "nm": True, "ip": "192.168.1.9", "over_wifi": True, "cards": self.CARDS})
        with mock.patch.object(self.w, "_ssh", side_effect=[done(0, status), done(), done(0, '{"networks": []}')]) as ssh, mock.patch.object(winwifi, "saved", return_value=set()):
            return self.w.wifi_scan(card), [c.args[0][2:] for c in ssh.call_args_list]

    def test_scan_offers_the_card_that_is_not_in_use(self):
        r, calls = self.scan_two()
        self.assertEqual((r["ok"], r["card"], len(r["cards"])), (True, "wlxusb", 2))
        self.assertEqual(calls, [["status"], ["prepare", "wlxusb"], ["list", "wlxusb"]])
        r, calls = self.scan_two("wlp3s0")
        self.assertEqual((r["ok"], r["card"], len(r["cards"]), calls), (False, "wlp3s0", 2, [["status"]]))

    def test_join_passes_the_card(self):
        _, seen = self.join(card="wlxusb")
        self.assertTrue([a for a, _ in seen if a[-1].endswith("wifi.sh connect wlxusb")])
        self.assertTrue([a for a, _ in seen if a[-1].endswith("wifi.sh release wlxusb")])
        r, seen = self.join(card="x; rm")
        self.assertEqual((r["ok"], seen), (False, []))

    def test_scan_says_when_there_is_no_card(self):
        self.w.target = wizard.Target("192.168.137.5", "ali")
        with mock.patch.object(self.w, "_ssh", return_value=done(0, '{"iface": "", "nm": true, "ip": ""}')):
            r = self.w.wifi_scan()
        self.assertFalse(r["ok"])
        self.assertIn("Wi-Fi kartı", r["error"])


class WindowsProfile(unittest.TestCase):
    XML = ('<?xml version="1.0"?><WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1"><name>Ev 2</name>'
           '<SSIDConfig><SSID>{ssid}</SSID></SSIDConfig><MSM><security><sharedKey><keyType>passPhrase</keyType>'
           '<protected>{prot}</protected><keyMaterial>ornek&amp;parola</keyMaterial></sharedKey></security></MSM></WLANProfile>')

    def test_profile_is_matched_by_ssid_not_by_name(self):
        xml = self.XML.format(ssid=f"<hex>{HEX.upper()}</hex><name>x</name>", prot="false")
        self.assertEqual(winwifi.parse(xml), (HEX, "ornek&parola"))
        self.assertEqual(winwifi.parse(self.XML.format(ssid="<name>Ş</name>", prot="false"))[0], "Ş".encode().hex())

    def test_encrypted_key_is_not_a_password(self):
        self.assertIsNone(winwifi.parse(self.XML.format(ssid="<name>a</name>", prot="true"))[1])

    def test_broken_profile_is_skipped(self):
        self.assertEqual(winwifi.parse("<bozuk"), ("", None))


if __name__ == "__main__":
    unittest.main()
