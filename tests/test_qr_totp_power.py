import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import qr
import totp
import power_ext


class TestQrTotpPower(unittest.TestCase):
    def test_qr_matrix_and_svg(self):
        # Version 1 test
        mat1 = qr.make_matrix("HELLO WORLD")
        self.assertEqual(len(mat1), 21)
        # Top-left finder corners
        self.assertEqual(mat1[0][0], 1)
        self.assertEqual(mat1[0][6], 1)
        self.assertEqual(mat1[6][0], 1)
        self.assertEqual(mat1[3][3], 1)
        self.assertEqual(mat1[1][1], 0)
        # Dark module at (size - 8, 8) = (13, 8)
        self.assertEqual(mat1[13][8], 1)

        # Version >= 7 (otpauth URI ~100 chars -> Version 5..7)
        uri = totp.otpauth_uri("JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP", "homeserver-long-name", "NextLoom")
        svg = qr.make_svg(uri)
        self.assertIn("<svg", svg)
        self.assertIn("</svg>", svg)
        data_uri = qr.make_svg_data_uri(uri)
        self.assertTrue(data_uri.startswith("data:image/svg+xml;base64,"))

        # Version 7+ explicit test (long string ~160 bytes)
        mat_big = qr.make_matrix("https://192.168.1.10:18000/?" + "a" * 130)
        self.assertGreaterEqual(len(mat_big), 45)

    def test_totp_rfc6238_and_replay(self):
        # RFC 6238 test vector for SHA1 secret "12345678901234567890" -> Base32 GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ
        secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
        # At T=59 -> step=1 -> 94287082 -> last 6 digits 287082
        code = totp.hotp_code(secret, 1)
        self.assertEqual(code, "287082")

        ok, step_used = totp.verify_totp_code(secret, code, now=59)
        self.assertTrue(ok)
        self.assertEqual(step_used, 1)

        # Replay at same step rejected
        ok2, _ = totp.verify_totp_code(secret, code, now=59, last_step=1)
        self.assertFalse(ok2)

        # Recovery codes
        codes = totp.generate_recovery_codes(4)
        self.assertEqual(len(codes), 4)
        salt = "00112233445566778899aabbccddeeff"
        hashes = [totp.hash_recovery_code(c, salt) for c in codes]
        matched, rem = totp.consume_recovery_code(hashes, salt, codes[1].lower().replace("-", ""))
        self.assertTrue(matched)
        self.assertEqual(len(rem), 3)
        matched_again, _ = totp.consume_recovery_code(rem, salt, codes[1])
        self.assertFalse(matched_again)

    def test_ups_policy_state_machine(self):
        err, cfg = power_ext.validate_ups_cfg({
            "enabled": True,
            "warn_on_ac_loss": True,
            "stop_containers": True,
            "stop_containers_pct": 30,
            "shutdown_pct": 15,
            "grace_sec": 60,
        })
        self.assertIsNone(err)

        err_bad, _ = power_ext.validate_ups_cfg({"stop_containers_pct": 15, "shutdown_pct": 20})
        self.assertIsNotNone(err_bad)

        st = {"ac_lost_at": 0.0, "shutdown_at": 0.0, "shutdown_fired": False, "containers_stopped": False, "cancelled_cycle": False}
        # AC drops at bat 50%
        self.assertEqual(power_ext.eval_ups_step(cfg, False, 50, "Discharging", st, 1000.0), ["ac_lost"])
        # Drops to 28% -> stop containers
        self.assertEqual(power_ext.eval_ups_step(cfg, False, 28, "Discharging", st, 1020.0), ["stop_containers"])
        # Drops to 14% -> arm shutdown
        self.assertEqual(power_ext.eval_ups_step(cfg, False, 14, "Discharging", st, 1040.0), ["shutdown_armed"])
        # Before grace -> nothing
        self.assertEqual(power_ext.eval_ups_step(cfg, False, 13, "Discharging", st, 1099.0), [])
        # Past grace -> shutdown_now
        self.assertEqual(power_ext.eval_ups_step(cfg, False, 12, "Discharging", st, 1101.0), ["shutdown_now"])
        # AC restored -> reset
        self.assertEqual(power_ext.eval_ups_step(cfg, True, 12, "Charging", st, 1120.0), ["ac_restored"])
        self.assertFalse(st["shutdown_fired"])

    def test_smart_and_sysfs_parsers(self):
        ata = (
            "SMART overall-health self-assessment test result: PASSED\n"
            "  5 Reallocated_Sector_Ct   0x0033   100   100   010    Pre-fail  Always       -       2\n"
            "  9 Power_On_Hours          0x0032   095   095   000    Old_age   Always       -       4321\n"
            "194 Temperature_Celsius     0x0022   065   048   000    Old_age   Always       -       35 (Min/Max 22/52)\n"
            "Self-test execution status:      ( 249) Self-test routine in progress... 40% of test remaining.\n"
            "# 1  Short offline       Completed without error       00%      4300         -\n"
        )
        d = power_ext.parse_smart_details(ata)
        self.assertEqual(d["health"], "PASSED")
        self.assertEqual(d["realloc"], 2)
        self.assertEqual(d["hours"], 4321)
        self.assertEqual(d["temp"], 35)
        self.assertEqual(d["test_remaining_pct"], 40)
        self.assertIn("Short offline", d["last_test"])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ac = root / "AC"
            ac.mkdir()
            (ac / "type").write_text("Mains\n")
            (ac / "online").write_text("0\n")
            bat = root / "BAT0"
            bat.mkdir()
            (bat / "type").write_text("Battery\n")
            (bat / "capacity").write_text("74\n")
            (bat / "status").write_text("Discharging\n")
            (bat / "charge_control_end_threshold").write_text("80\n")

            ac_on, pct, st_txt, lim = power_ext.read_power_sysfs(root)
            self.assertFalse(ac_on)
            self.assertEqual(pct, 74)
            self.assertEqual(st_txt, "Discharging")
            self.assertTrue(lim["supported"])
            self.assertEqual(lim["current"], 80)


if __name__ == "__main__":
    unittest.main()
