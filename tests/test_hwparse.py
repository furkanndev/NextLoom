import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from hwparse import (
    core_percents,
    cpu_model_from_cpuinfo,
    parse_cpu_stat,
    parse_dmidecode_memory,
    parse_lsblk,
    parse_lscpu,
    parse_lspci,
    parse_meminfo,
    read_dmi,
    read_net,
    read_sensors,
)

# Ev sunucusundan (ASUS K55VD) alinan gercek ciktilar, kisaltilmis
LSCPU = """Architecture:                            x86_64
CPU op-mode(s):                          32-bit, 64-bit
CPU(s):                                  4
On-line CPU(s) list:                     0-3
Vendor ID:                               GenuineIntel
Model name:                              Intel(R) Core(TM) i5-3230M CPU @ 2.60GHz
Thread(s) per core:                      2
Core(s) per socket:                      2
Socket(s):                               1
CPU max MHz:                             3200,0000
CPU min MHz:                             1200.0000
Flags:                                   fpu vme vmx aes avx
Virtualization:                          VT-x
L1d cache:                               64 KiB (2 instances)
L2 cache:                                512 KiB (2 instances)
L3 cache:                                3 MiB (1 instance)
"""

DMIDECODE = """# dmidecode 3.5
Getting SMBIOS data from sysfs.
SMBIOS 2.7 present.

Handle 0x000B, DMI type 16, 23 bytes
Physical Memory Array
\tLocation: System Board Or Motherboard
\tUse: System Memory
\tError Correction Type: None
\tMaximum Capacity: 32 GB
\tNumber Of Devices: 4

Handle 0x000D, DMI type 17, 34 bytes
Memory Device
\tSize: 4 GB
\tForm Factor: SODIMM
\tLocator: ChannelA-DIMM0
\tBank Locator: BANK 0
\tType: DDR3
\tSpeed: 1600 MT/s
\tManufacturer: Elpida
\tSerial Number: SN00A1B2
\tAsset Tag: 9876543210
\tPart Number: EBJ40UG8EFU0-GN-F
\tConfigured Memory Speed: 1600 MT/s

Handle 0x000F, DMI type 17, 34 bytes
Memory Device
\tSize: No Module Installed
\tForm Factor: DIMM
\tLocator: ChannelA-DIMM1
\tType: Unknown

Handle 0x0010, DMI type 17, 34 bytes
Memory Device
\tSize: 4 GB
\tForm Factor: SODIMM
\tLocator: ChannelB-DIMM0
\tType: DDR3
\tSpeed: 1600 MT/s
\tManufacturer: Not Specified
\tSerial Number: SN00C3D4
\tPart Number: EBJ40UG8EFU0-GN-F
\tConfigured Memory Speed: 1333 MT/s

Handle 0x0012, DMI type 17, 34 bytes
Memory Device
\tSize: No Module Installed
\tLocator: ChannelB-DIMM1
\tType: Unknown
"""

LSBLK = json.dumps({"blockdevices": [
    {"name": "sda", "type": "disk", "rota": True, "size": "465,8G", "model": "WDC WD5000LPVT-80G33T2", "vendor": "ATA     ", "tran": "sata", "rev": "01.01A01"},
    {"name": "sr0", "type": "rom", "rota": False, "size": "1024M", "model": "Slimtype DVD A DS8A9SH", "vendor": "Slimtype", "tran": "sata", "rev": "EAA1"},
    {"name": "nvme0n1", "type": "disk", "rota": False, "size": "1T", "model": "Samsung SSD 980", "vendor": None, "tran": "nvme", "rev": "1B4QFXO7"},
    {"name": "sdb", "type": "disk", "rota": "1", "size": "2T", "model": None, "vendor": "WD", "tran": "usb", "rev": None},
    {"name": "loop0", "type": "loop", "rota": False, "size": "60M", "model": None},
    {"name": "zram0", "type": "disk", "rota": False, "size": "4G", "model": None},
]})

LSPCI = """00:02.0 VGA compatible controller: Intel Corporation 3rd Gen Core processor Graphics Controller (rev 09)
00:14.0 USB controller: Intel Corporation 7 Series/C210 Series Chipset Family USB xHCI Host Controller (rev 04)
01:00.0 VGA compatible controller: NVIDIA Corporation GF119M [GeForce 610M] (rev a1)
03:00.0 Network controller: Qualcomm Atheros AR9485 Wireless Network Adapter (rev 01)
04:00.2 Ethernet controller: Realtek Semiconductor Co., Ltd. RTL8111/8168/8211/8411 PCI Express Gigabit Ethernet Controller (rev 0a)
"""


def _w(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


class TestCpu(unittest.TestCase):
    def test_lscpu(self):
        c = parse_lscpu(LSCPU)
        self.assertEqual(c["model"], "Intel(R) Core(TM) i5-3230M CPU @ 2.60GHz")
        self.assertEqual((c["threads"], c["cores"], c["sockets"]), (4, 2, 1))
        self.assertEqual((c["max_mhz"], c["min_mhz"]), (3200, 1200))
        self.assertEqual(c["virt"], "VT-x")
        self.assertEqual(c["arch"], "x86_64")
        self.assertEqual(c["vendor"], "GenuineIntel")
        self.assertEqual(c["cache"], {"L1d": "64 KiB", "L2": "512 KiB", "L3": "3 MiB"})

    def test_lscpu_empty(self):
        self.assertEqual(parse_lscpu(""), {})

    def test_cpuinfo_model(self):
        self.assertEqual(cpu_model_from_cpuinfo("processor\t: 0\nmodel name\t: AMD Ryzen 5\n"), "AMD Ryzen 5")
        self.assertEqual(cpu_model_from_cpuinfo("processor\t: 0\nHardware\t: BCM2835\nModel\t: Raspberry Pi 4 Model B\n"), "Raspberry Pi 4 Model B")
        self.assertIsNone(cpu_model_from_cpuinfo(""))

    def test_core_percents(self):
        prev = parse_cpu_stat("cpu  10 0 10 80 0 0 0 0 0 0\ncpu0 5 0 5 40 0 0 0 0 0 0\ncpu1 5 0 5 40 0 0 0 0 0 0\nintr 1\n")
        cur = parse_cpu_stat("cpu  40 0 10 150 0 0 0 0 0 0\ncpu0 35 0 5 60 0 0 0 0 0 0\ncpu1 5 0 5 90 0 0 0 0 0 0\n")
        self.assertEqual(sorted(prev), [0, 1])
        self.assertEqual(core_percents(prev, cur), [60.0, 0.0])

    def test_core_percents_counter_reset_and_new_core(self):
        prev = {0: (1000, 500)}
        cur = {0: (100, 50), 1: (200, 100)}
        self.assertEqual(core_percents(prev, cur), [0.0, 0.0])
        self.assertEqual(core_percents({}, cur), [0.0, 0.0])


class TestMemory(unittest.TestCase):
    def test_dmidecode(self):
        m = parse_dmidecode_memory(DMIDECODE)
        self.assertEqual(m["max_capacity"], "32 GB")
        self.assertEqual(m["slots"], 4)
        self.assertEqual(m["ecc"], None)
        self.assertEqual(len(m["modules"]), 2)
        a, b = m["modules"]
        self.assertEqual(a, {"locator": "ChannelA-DIMM0", "size": "4 GB", "type": "DDR3", "form": "SODIMM",
                             "speed": "1600 MT/s", "configured_speed": "1600 MT/s", "manufacturer": "Elpida",
                             "part": "EBJ40UG8EFU0-GN-F"})
        self.assertIsNone(b["manufacturer"])
        self.assertEqual(b["configured_speed"], "1333 MT/s")
        for mod in m["modules"]:
            self.assertNotIn("serial", mod)

    def test_dmidecode_unavailable(self):
        self.assertEqual(parse_dmidecode_memory("sudo: a password is required\n"), {"max_capacity": None, "slots": None, "ecc": None, "modules": []})
        self.assertEqual(parse_dmidecode_memory("# No SMBIOS nor DMI entry point found, sorry.\n")["modules"], [])

    def test_dmidecode_placeholders(self):
        txt = ("Handle 0x1, DMI type 17\nMemory Device\n\tSize: 8192 MB\n\tLocator: DIMM 0\n\tType: DDR4\n"
               "\tManufacturer: To Be Filled By O.E.M.\n\tPart Number: Unknown\n\tSpeed: Unknown\n")
        mod = parse_dmidecode_memory(txt)["modules"][0]
        self.assertEqual(mod["size"], "8 GB")
        self.assertIsNone(mod["manufacturer"])
        self.assertIsNone(mod["part"])
        self.assertIsNone(mod["speed"])

    def test_meminfo(self):
        txt = ("MemTotal:        8000000 kB\nMemFree:          500000 kB\nMemAvailable:    3000000 kB\nBuffers:          100000 kB\n"
               "Cached:          2000000 kB\nSwapCached:            0 kB\nShmem:            200000 kB\nSReclaimable:     300000 kB\n"
               "SwapTotal:       2000000 kB\nSwapFree:        1500000 kB\nDirty:              1024 kB\n")
        m = parse_meminfo(txt)
        self.assertEqual(m["total"], 8000000 * 1024)
        self.assertEqual(m["used"], (8000000 - 3000000) * 1024)
        self.assertEqual(m["cache"], (2000000 + 300000) * 1024)
        self.assertEqual(m["buffers"], 100000 * 1024)
        self.assertEqual(m["shared"], 200000 * 1024)
        self.assertEqual(m["free"], 500000 * 1024)
        self.assertEqual(m["available"], 3000000 * 1024)
        self.assertEqual((m["swap_total"], m["swap_used"]), (2000000 * 1024, 500000 * 1024))


class TestDisksPci(unittest.TestCase):
    def test_lsblk(self):
        d = parse_lsblk(LSBLK)
        self.assertEqual([x["name"] for x in d], ["sda", "sr0", "nvme0n1", "sdb"])
        sda, sr0, nvme, usb = d
        self.assertEqual(sda, {"name": "sda", "model": "WDC WD5000LPVT-80G33T2", "vendor": None, "size": "465.8G",
                               "kind": "HDD", "tran": "sata", "rev": "01.01A01"})
        self.assertEqual(sr0["kind"], "DVD")
        self.assertEqual(nvme["kind"], "NVMe SSD")
        self.assertEqual(usb["kind"], "USB HDD")
        self.assertEqual(usb["vendor"], "WD")

    def test_lsblk_bad(self):
        self.assertEqual(parse_lsblk("lsblk: komut bulunamadı"), [])
        self.assertEqual(parse_lsblk("{}"), [])

    def test_lspci(self):
        p = parse_lspci(LSPCI)
        self.assertEqual(p["gpus"], ["Intel Corporation 3rd Gen Core processor Graphics Controller", "NVIDIA Corporation GF119M [GeForce 610M]"])
        self.assertEqual(p["nics"], {
            "03:00.0": "Qualcomm Atheros AR9485 Wireless Network Adapter",
            "04:00.2": "Realtek Semiconductor Co., Ltd. RTL8111/8168/8211/8411 PCI Express Gigabit Ethernet Controller",
        })
        self.assertEqual(parse_lspci(""), {"gpus": [], "nics": {}})


class TestSysfs(unittest.TestCase):
    def test_read_dmi(self):
        with tempfile.TemporaryDirectory() as t:
            r = Path(t)
            for k, v in {"sys_vendor": "ASUSTeK COMPUTER INC.\n", "product_name": "K55VD\n", "product_version": "1.0       \n",
                         "board_vendor": "ASUSTeK COMPUTER INC.\n", "board_name": "K55VD\n", "bios_vendor": "American Megatrends Inc.\n",
                         "bios_version": "K55VD.406\n", "bios_date": "11/09/2012\n", "chassis_type": "10\n"}.items():
                _w(r / k, v)
            d = read_dmi(r)
            self.assertEqual(d["vendor"], "ASUSTeK COMPUTER INC.")
            self.assertEqual(d["product"], "K55VD")
            self.assertEqual(d["version"], "1.0")
            self.assertEqual(d["bios"], "American Megatrends Inc. K55VD.406 (11/09/2012)")
            self.assertEqual(d["chassis"], "laptop")

    def test_read_dmi_missing_and_placeholder(self):
        with tempfile.TemporaryDirectory() as t:
            r = Path(t)
            _w(r / "sys_vendor", "System manufacturer\n")
            _w(r / "product_name", "To Be Filled By O.E.M.\n")
            d = read_dmi(r)
            self.assertIsNone(d["vendor"])
            self.assertIsNone(d["product"])
            self.assertIsNone(d["bios"])
            self.assertIsNone(d["chassis"])
        self.assertEqual(read_dmi(Path("/yok/boyle/bir/yer"))["product"], None)

    def test_read_sensors(self):
        with tempfile.TemporaryDirectory() as t:
            r = Path(t)
            _w(r / "hwmon0" / "name", "acpitz\n")
            _w(r / "hwmon0" / "temp1_input", "52000\n")
            _w(r / "hwmon1" / "name", "coretemp\n")
            _w(r / "hwmon1" / "temp1_label", "Package id 0\n")
            _w(r / "hwmon1" / "temp1_input", "61000\n")
            _w(r / "hwmon1" / "temp2_label", "Core 0\n")
            _w(r / "hwmon1" / "temp2_input", "58500\n")
            _w(r / "hwmon2" / "name", "asus\n")
            _w(r / "hwmon2" / "fan1_label", "cpu_fan\n")
            _w(r / "hwmon2" / "fan1_input", "2900\n")
            _w(r / "hwmon3" / "name", "bozuk\n")
            _w(r / "hwmon3" / "temp1_input", "xx\n")
            s = read_sensors(r)
            self.assertIn({"chip": "acpitz", "label": "temp1", "kind": "temp", "value": 52.0}, s)
            self.assertIn({"chip": "coretemp", "label": "Package id 0", "kind": "temp", "value": 61.0}, s)
            self.assertIn({"chip": "coretemp", "label": "Core 0", "kind": "temp", "value": 58.5}, s)
            self.assertIn({"chip": "asus", "label": "cpu_fan", "kind": "fan", "value": 2900}, s)
            self.assertFalse([x for x in s if x["chip"] == "bozuk"])
        self.assertEqual(read_sensors(Path("/yok/boyle")), [])

    @unittest.skipIf(os.name == "nt", "sysfs taklidi ':' iceren ad ve sembolik baglanti ister (Linux)")
    def test_read_net(self):
        with tempfile.TemporaryDirectory() as t:
            r = Path(t) / "net"
            drv = Path(t) / "drivers"
            (drv / "r8169").mkdir(parents=True)
            (drv / "rtw88_8821au").mkdir(parents=True)
            # fiziksel kablo karti (PCI)
            pci = Path(t) / "devices" / "0000:04:00.2"
            pci.mkdir(parents=True)
            (pci / "driver").symlink_to(drv / "r8169")
            (r / "enp4s0f2").mkdir(parents=True)
            (r / "enp4s0f2" / "device").symlink_to(pci)
            _w(r / "enp4s0f2" / "speed", "100\n")
            _w(r / "enp4s0f2" / "operstate", "up\n")
            _w(r / "enp4s0f2" / "address", "aa:bb:cc:dd:ee:ff\n")
            # USB Wi-Fi
            usb = Path(t) / "devices" / "usb1" / "1-1" / "1-1:1.0"
            usb.mkdir(parents=True)
            (usb / "driver").symlink_to(drv / "rtw88_8821au")
            _w(usb.parent / "product", "802.11ac NIC\n")
            _w(usb.parent / "manufacturer", "Realtek\n")
            (r / "wlx01").mkdir(parents=True)
            (r / "wlx01" / "device").symlink_to(usb)
            (r / "wlx01" / "wireless").mkdir()
            _w(r / "wlx01" / "speed", "")
            _w(r / "wlx01" / "operstate", "up\n")
            # sanal arayuzler elenir
            (r / "docker0").mkdir()
            _w(r / "docker0" / "operstate", "down\n")
            (r / "lo").mkdir()
            n = read_net(r, pci_names={"04:00.2": "Realtek RTL8111"})
            self.assertEqual([x["name"] for x in n], ["enp4s0f2", "wlx01"])
            eth, wl = n
            self.assertEqual(eth, {"name": "enp4s0f2", "kind": "ethernet", "driver": "r8169", "speed": 100,
                                   "state": "up", "model": "Realtek RTL8111", "bus": "pci"})
            self.assertEqual(wl["kind"], "wifi")
            self.assertEqual(wl["driver"], "rtw88_8821au")
            self.assertIsNone(wl["speed"])
            self.assertEqual(wl["model"], "Realtek 802.11ac NIC")
            self.assertEqual(wl["bus"], "usb")
            self.assertNotIn("address", eth)


if __name__ == "__main__":
    unittest.main()
