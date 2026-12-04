"""deploy/wifi-reconnect.sh: kopan Wi-Fi'yi yeniden baglayan betik, sahte nmcli ile."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "deploy" / "wifi-reconnect.sh"

# DEVICES: "ad:tur:durum" satirlari; PROFILES: "uuid:tur:otomatik:bagli_aygit:aktif_aygit"
FAKE = r"""#!/bin/sh
echo "$@" >> "$LOG"
case "$*" in
  "-t -f DEVICE,TYPE,STATE device") printf '%s\n' $DEVICES ;;
  "-t -f UUID,TYPE,AUTOCONNECT,DEVICE connection show") for p in $PROFILES; do echo "$p" | awk -F: '{print $1":"$2":"$3":"$5}'; done ;;
  "-g connection.interface-name connection show uuid "*) for p in $PROFILES; do echo "$p" | awk -F: -v u="$6" '$1==u{print $4}'; done ;;
  *" connection up uuid "*) exit ${UP_RC:-0} ;;
esac
"""


@unittest.skipIf(os.name == "nt", "Linux betikleri")
class WifiReconnect(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        (self.t / "nmcli").write_text(FAKE)
        (self.t / "nmcli").chmod(0o755)

    def run_sh(self, devices, profiles, **env):
        env = dict(os.environ, PATH=f"{self.t}:{os.environ['PATH']}", LOG=str(self.t / "log"), DEVICES=devices, PROFILES=profiles, **env)
        r = subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        log = (self.t / "log").read_text().splitlines() if (self.t / "log").exists() else []
        return [line for line in log if " connection up " in line]

    def test_disconnected_device_gets_its_saved_network(self):
        # dahili kart da bos: USB karta bagli profil ona denenmez
        ups = self.run_sh("wlp3s0:wifi:disconnected wlx1:wifi:disconnected", "u1:802-11-wireless:yes:wlx1:")
        self.assertEqual(ups, ["-w 30 connection up uuid u1 ifname wlx1"])

    def test_connected_or_unavailable_devices_are_left_alone(self):
        for devices in ("wlx1:wifi:connected", "wlx1:wifi:unavailable", "wlx1:wifi:unmanaged", "wlx1:wifi:connecting", "eth0:ethernet:disconnected"):
            self.assertEqual(self.run_sh(devices, "u1:802-11-wireless:yes::"), [], devices)

    def test_network_active_on_another_card_is_not_moved(self):
        self.assertEqual(self.run_sh("wlp3s0:wifi:disconnected wlx1:wifi:connected", "u1:802-11-wireless:yes::wlx1"), [])

    def test_manual_and_wired_profiles_are_ignored(self):
        self.assertEqual(self.run_sh("wlx1:wifi:disconnected", "u1:802-11-wireless:no:: u2:802-3-ethernet:yes::"), [])

    def test_failed_network_tries_the_next_one_quietly(self):
        ups = self.run_sh("wlx1:wifi:disconnected", "u1:802-11-wireless:yes:: u2:802-11-wireless:yes::", UP_RC="4")
        self.assertEqual([u.split()[5] for u in ups], ["u1", "u2"])

    def test_missing_nmcli_is_silent(self):
        env = {"PATH": str(self.t / "bos")}
        r = subprocess.run([shutil.which("sh"), str(SCRIPT)], env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
