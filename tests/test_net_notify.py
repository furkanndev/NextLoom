import base64
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import net_ext
import notify
import telegram_bot


class TestNetAndNotify(unittest.TestCase):
    def test_transient_errors_are_retried(self):
        for info in ("TimeoutError", "ClientConnectorError", "HTTP 502", "HTTP 429"):
            self.assertTrue(notify.transient(info), info)
        for info in ("HTTP 401", "HTTP 400", "Adres geçersiz.", "Token ve sohbet kimliği gerekli.", "HTTP abc"):
            self.assertFalse(notify.transient(info), info)
        self.assertLessEqual(sum(notify.RETRY_WAITS), 10)              # test gonderimi uzun beklemesin

    def test_quiet_hours(self):
        cfg = {"quiet_enabled": True, "quiet_start": "23:00", "quiet_end": "08:00"}
        self.assertTrue(notify.in_quiet_hours(cfg, dt.datetime(2026, 1, 1, 23, 30)))
        self.assertTrue(notify.in_quiet_hours(cfg, dt.datetime(2026, 1, 1, 4, 15)))
        self.assertFalse(notify.in_quiet_hours(cfg, dt.datetime(2026, 1, 1, 8, 0)))
        self.assertFalse(notify.in_quiet_hours(cfg, dt.datetime(2026, 1, 1, 14, 0)))

        cfg_day = {"quiet_enabled": True, "quiet_start": "12:00", "quiet_end": "14:00"}
        self.assertTrue(notify.in_quiet_hours(cfg_day, dt.datetime(2026, 1, 1, 13, 0)))
        self.assertFalse(notify.in_quiet_hours(cfg_day, dt.datetime(2026, 1, 1, 15, 0)))

    def test_telegram_auth_and_commands(self):
        self.assertTrue(telegram_bot.is_authorized_telegram_msg({"chat": {"id": 12345}}, "12345"))
        self.assertFalse(telegram_bot.is_authorized_telegram_msg({"chat": {"id": 99999}}, "12345"))
        self.assertFalse(telegram_bot.is_authorized_telegram_msg({}, "12345"))

        self.assertEqual(telegram_bot.parse_bot_command("/durum@MyBot"), ("/durum", ""))
        self.assertEqual(telegram_bot.parse_bot_command("/yeniden_baslat jellyfin"), ("/yeniden_baslat", "jellyfin"))
        self.assertEqual(telegram_bot.parse_bot_command("hello"), ("", ""))

        log = "1700000000 host sshd[123]: Accepted publickey for homeuser from 192.168.1.50 port 51234 ssh2\n"
        parsed = telegram_bot.parse_ssh_login_lines(log)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0][1:], ("homeuser", "192.168.1.50"))

    def test_ip_neigh_and_oui(self):
        js = (
            '[{"dst":"192.168.1.10","dev":"eth0","lladdr":"B8:27:EB:11:22:33","state":["REACHABLE"]},'
            '{"dst":"192.168.1.20","dev":"docker0","lladdr":"02:42:ac:11:00:02","state":["REACHABLE"]},'
            '{"dst":"192.168.1.99","dev":"eth0","lladdr":"aa:bb:cc:dd:ee:ff","state":["FAILED"]}]'
        )
        rows = net_ext.parse_ip_neigh(js)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["mac"], "b8:27:eb:11:22:33")
        self.assertEqual(rows[0]["vendor"], "Raspberry Pi")

    def test_lan_device_delete_clear_and_unhide(self):
        live = [{"ip": "192.168.1.10", "mac": "b8:27:eb:11:22:33", "dev": "eth0", "state": "REACHABLE", "vendor": "Raspberry Pi"}]
        db = {
            "b8:27:eb:11:22:33": {"first_seen": 100, "last_seen": 100, "last_ip": "192.168.1.10", "vendor": "Raspberry Pi", "label": "Pi", "known": True},
            "aa:bb:cc:dd:ee:ff": {"first_seen": 50, "last_seen": 80, "last_ip": "192.168.1.77", "vendor": "", "label": "Eski Telefon", "known": False},
        }
        merged_db, rows, hidden_cnt = net_ext.merge_lan_devices(db, live, now=200)
        self.assertEqual(hidden_cnt, 0)
        self.assertEqual(len(rows), 2)

        # Offline device is deleted outright from db
        db2, ok_off, hid_off = net_ext.delete_lan_device(merged_db, "aa:bb:cc:dd:ee:ff", live_macs={"b8:27:eb:11:22:33"}, now=210)
        self.assertTrue(ok_off)
        self.assertFalse(hid_off)
        self.assertNotIn("aa:bb:cc:dd:ee:ff", db2)

        # Online device is hidden so merge does not re-add it on refresh
        db3, ok_on, hid_on = net_ext.delete_lan_device(db2, "B8-27-EB-11-22-33", live_macs={"b8:27:eb:11:22:33"}, now=220)
        self.assertTrue(ok_on)
        self.assertTrue(hid_on)
        db4, rows2, hidden_cnt2 = net_ext.merge_lan_devices(db3, live, now=230)
        self.assertEqual(rows2, [])
        self.assertEqual(hidden_cnt2, 1)

        # Clear offline removes only non-hidden offline devices
        db4["11:22:33:44:55:66"] = {"first_seen": 10, "last_seen": 20, "last_ip": "192.168.1.90", "label": "Eski", "known": False}
        db5, removed = net_ext.clear_offline_lan_devices(db4, live_macs={"b8:27:eb:11:22:33"})
        self.assertEqual(removed, 1)
        self.assertNotIn("11:22:33:44:55:66", db5)
        self.assertIn("b8:27:eb:11:22:33", db5)

        # Unhide allows live device to be rediscovered
        db6, restored = net_ext.unhide_lan_devices(db5)
        self.assertEqual(restored, 1)
        _, rows3, hidden_cnt3 = net_ext.merge_lan_devices(db6, live, now=240)
        self.assertEqual(hidden_cnt3, 0)
        self.assertEqual(len(rows3), 1)
        self.assertEqual(rows3[0]["mac"], "b8:27:eb:11:22:33")

    def test_ssh_pubkey_validation(self):
        fake_blob = base64.b64encode(b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20" + b"A" * 32).decode()
        line = f"ssh-ed25519 {fake_blob} laptop@home"
        err, info = net_ext.validate_ssh_pubkey(line)
        self.assertIsNone(err)
        self.assertTrue(info["fingerprint"].startswith("SHA256:"))
        keys = net_ext.parse_ssh_keys(f"# header\n{line}\n")
        self.assertEqual(len(keys), 1)
        self.assertEqual(keys[0]["comment"], "laptop@home")

        err_bad, _ = net_ext.validate_ssh_pubkey("ssh-rsa not_base64!@# bad")
        self.assertIsNotNone(err_bad)

    def test_cron_upsert_toggle_delete(self):
        base = "# existing user cron\n0 2 * * * /usr/local/bin/mine.sh\n"
        err, p = net_ext.validate_cron_entry("0 4 * * 0", "docker system prune -f", "Temizlik")
        self.assertIsNone(err)
        t1 = net_ext.upsert_nextloom_cron(base, "abcd1234", p["schedule"], p["command"], p["label"], True)
        self.assertIn("/usr/local/bin/mine.sh", t1)
        items = net_ext.parse_nextloom_crons(t1)
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["enabled"])

        t2 = net_ext.upsert_nextloom_cron(t1, "abcd1234", p["schedule"], p["command"], p["label"], False)
        items2 = net_ext.parse_nextloom_crons(t2)
        self.assertFalse(items2[0]["enabled"])

        t3 = net_ext.delete_nextloom_cron(t2, "abcd1234")
        self.assertEqual(net_ext.parse_nextloom_crons(t3), [])
        self.assertIn("/usr/local/bin/mine.sh", t3)


if __name__ == "__main__":
    unittest.main()
