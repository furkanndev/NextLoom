"""Kok nedene gore uyari gruplama."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import fixes  # noqa: E402
import rootcause as R  # noqa: E402

LOCAL = {"homeserver", "192.168.1.10", "10.10.10.5"}


def a(level, title, key, **meta):
    x = {"level": level, "title": title, "detail": "", "view": None, "key": key, "fix": [{"tr": "x", "en": "x"}]}
    if meta:
        x["_meta"] = meta
    return x


def mon(name, typ, target):
    return a("bad", f"İzleme: {name} yanıt vermiyor", "monitor_down", monitor={"type": typ, "target": target})


class Group(unittest.TestCase):
    def test_disk_full_takes_services_monitors_and_backup(self):
        al = [a("bad", "Disk dolmak üzere", "disk"), a("bad", "Caddy çalışmıyor", "service_down", service="caddy"),
              mon("Jellyfin", "http", "https://192.168.1.10:18096"), a("warn", "Son yedek başarısız", "backup_failed"),
              a("warn", "Güvenlik güncellemeleri bekliyor", "security_updates"), mon("Dis site", "http", "https://example.com")]
        out = R.group(al, LOCAL, {"caddy": [443]}, 5)
        self.assertEqual([x["title"] for x in out], ["Disk dolmak üzere", "Güvenlik güncellemeleri bekliyor", "İzleme: Dis site yanıt vermiyor"])
        self.assertEqual([c["title"] for c in out[0]["caused"]], ["Caddy çalışmıyor", "İzleme: Jellyfin yanıt vermiyor", "Son yedek başarısız"])
        self.assertTrue(all("_meta" not in x and "fix" not in x for x in out[0]["caused"]))
        self.assertNotIn("caused", al[0])          # girdi degismez
        self.assertIn("_meta", al[1])

    def test_disk_warning_is_not_a_root_cause(self):
        al = [a("warn", "Disk doluluğu yüksek", "disk"), a("bad", "Samba çalışmıyor", "service_down", service="samba")]
        self.assertEqual(len(R.group(al, LOCAL, {}, 0)), 2)

    def test_memory_takes_services_and_raises_level(self):
        al = [a("warn", "Bellek neredeyse dolu", "mem"), a("bad", "AdGuard Home çalışmıyor", "service_down", service="adguardhome")]
        out = R.group(al, LOCAL, {}, 0)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["level"], "bad")

    def test_caddy_takes_only_local_https_monitors(self):
        al = [a("bad", "Caddy çalışmıyor", "service_down", service="caddy"),
              mon("Panel", "http", "https://192.168.1.10:18000"), mon("Gitea", "http", "https://gitea.home"),
              mon("Dis site", "http", "https://example.com"), mon("Yerel tcp", "tcp", "192.168.1.10:22")]
        out = R.group(al, LOCAL, {"caddy": [443]}, 10)
        self.assertEqual([c["title"] for c in out[0]["caused"]], ["İzleme: Panel yanıt vermiyor", "İzleme: Gitea yanıt vermiyor"])
        self.assertEqual(len(out), 3)

    def test_adguard_takes_dns_and_service_port(self):
        al = [a("bad", "AdGuard Home çalışmıyor", "service_down", service="adguardhome"), mon("DNS", "dns", "example.com"),
              a("bad", "Samba çalışmıyor", "service_down", service="samba"), mon("SMB", "tcp", "homeserver:445"), mon("SMB dis", "tcp", "nas.example.com:445")]
        out = R.group(al, LOCAL, {"samba": [445]}, 10)
        self.assertEqual([c["title"] for c in out[0]["caused"]], ["İzleme: DNS yanıt vermiyor"])
        self.assertEqual([c["title"] for c in out[1]["caused"]], ["İzleme: SMB yanıt vermiyor"])
        self.assertEqual(out[2]["title"], "İzleme: SMB dis yanıt vermiyor")

    def test_many_monitors_down_means_network(self):
        al = [a("warn", "Son yedek eski", "old_backup")] + [mon(f"S{i}", "http", f"https://site{i}.example.com") for i in range(4)]
        out = R.group(al, LOCAL, {}, 5)
        self.assertEqual([x["title"] for x in out], ["Son yedek eski", R.NETWORK["title"]])
        self.assertEqual(len(out[1]["caused"]), 4)
        self.assertTrue(fixes.steps("network_many"))
        few = R.group(al[:3], LOCAL, {}, 5)        # 2 izleme: ag sayilmaz
        self.assertEqual(len(few), 3)
        share = R.group(al, LOCAL, {}, 20)          # 4/20 dusuk oran: ag sayilmaz
        self.assertEqual(len(share), 5)

    def test_nothing_to_group_passes_through(self):
        al = [a("warn", "Swap yoğun kullanılıyor", "swap"), mon("Tek", "ping", "1.1.1.1")]
        out = R.group(al, LOCAL, {}, 3)
        self.assertEqual([x["title"] for x in out], [x["title"] for x in al])
        self.assertTrue(all("_meta" not in x and "caused" not in x for x in out))
        self.assertEqual(R.group([], LOCAL, {}, 0), [])

    def test_own_hosts_has_loopback_and_names(self):
        hosts = R.own_hosts()
        self.assertTrue(any(h for h in hosts if not h[0].isdigit()))       # makine adi
        if sys.platform.startswith("linux"):
            self.assertIn("127.0.0.1", R.iface_ipv4())                     # butun kartlar okunur (lo dahil)

    def test_host_and_port_parsing(self):
        self.assertEqual(R.host_of("https://Gitea.home:3000/x"), "gitea.home")
        self.assertEqual(R.host_of("192.168.1.10:22"), "192.168.1.10")
        self.assertEqual(R.host_of("[::1]:80"), "::1")
        self.assertEqual(R.port_of("https://a.b"), 443)
        self.assertEqual(R.port_of("h:445"), 445)
        self.assertIsNone(R.port_of("h:abc"))
        self.assertTrue(R.is_local("http://127.0.0.1:8765", set()))
        self.assertFalse(R.is_local("https://example.com", LOCAL))


if __name__ == "__main__":
    unittest.main()
