import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from procparse import (
    BlackboxStore,
    EventDetector,
    estimate_disk_full,
    parse_crontab_lines,
    parse_du_bytes,
    parse_oom_lines,
    parse_systemd_timers,
    safe_browse_dir,
    validate_timer_unit,
)


class TestPhase2Parsers(unittest.TestCase):
    def test_parse_oom_lines_handles_parens_and_dedups_pairs(self):
        log = (
            "1700000100.123456 host kernel: oom-kill:constraint=CONSTRAINT_NONE,nodemask=(null),cpuset=/,mems_allowed=0,global_oom,task_memcg=/system.slice/docker-abc.scope,task=ffmpeg,pid=4121,uid=0\n"
            "1700000101.000100 host kernel: Out of memory: Killed process 4121 (a) b c) total-vm:2048000kB, anon-rss:1024000kB, file-rss:0kB, shmem-rss:0kB, UID:0 pgtables:2048kB oom_score_adj:0\n"
            "1700000500.000000 host kernel: Out of memory: Killed process 5000 (node) total-vm:1000kB, anon-rss:500kB, file-rss:0kB\n"
        )
        evs = parse_oom_lines(log)
        self.assertEqual(len(evs), 2)
        self.assertEqual(evs[0]["kind"], "oom")
        self.assertEqual(evs[0]["pid"], 4121)
        self.assertEqual(evs[0]["comm"], "a) b c")
        self.assertEqual(evs[0]["start"], 1700000101)
        self.assertEqual(evs[0]["end"], 1700000101)
        self.assertEqual(evs[1]["pid"], 5000)

    def test_estimate_disk_full_growing_and_flat(self):
        day = 86400
        # 10 GB/day growth, currently at 80/100 GB -> 2 days left
        growing = [{"t": i * 3600, "used_gb": 70.0 + (10.0 * i / 24.0)} for i in range(25)]
        fc = estimate_disk_full(growing, total_gb=100.0, avail_gb=20.0)
        self.assertIsNotNone(fc)
        self.assertAlmostEqual(fc["gb_per_day"], 10.0, places=1)
        self.assertAlmostEqual(fc["days_left"], 2.0, places=1)

        # Flat usage -> days_left None
        flat = [{"t": i * 3600, "used_gb": 50.0} for i in range(10)]
        fc_flat = estimate_disk_full(flat, total_gb=100.0, avail_gb=50.0)
        self.assertIsNotNone(fc_flat)
        self.assertIsNone(fc_flat["days_left"])

        # Too few points -> None
        self.assertIsNone(estimate_disk_full([{"t": 0, "used_gb": 10}, {"t": day, "used_gb": 20}], total_gb=100.0, avail_gb=80.0))

    def test_parse_du_bytes_and_safe_browse_dir(self):
        out = (
            "du: cannot read directory '/var/lib/private': Permission denied\n"
            "5000\t/var/log\n"
            "12000\t/var/lib\n"
            "17000\t/var\n"
        )
        items = parse_du_bytes(out, "/var")
        self.assertEqual([x["name"] for x in items], ["lib", "log"])
        self.assertEqual(items[0]["bytes"], 12000)

        self.assertIsNone(safe_browse_dir("/proc"))
        self.assertIsNone(safe_browse_dir("/sys/fs"))
        self.assertIsNone(safe_browse_dir("/dev"))
        self.assertIsNone(safe_browse_dir("relative/path"))
        self.assertIsNone(safe_browse_dir("/var\x00/log"))
        self.assertEqual(safe_browse_dir("/var/log/../lib"), "/var/lib")

    def test_parse_systemd_timers_and_validate(self):
        timers_json = '[{"next":1700003600000000,"left":3600000000,"last":1700000000000000,"passed":0,"unit":"apt-daily.timer","activates":"apt-daily.service"}]'
        files_json = '[{"unit_file":"apt-daily.timer","state":"enabled","preset":"enabled"},{"unit_file":"fstrim.timer","state":"disabled","preset":"enabled"},{"unit_file":"static.timer","state":"static","preset":null}]'
        res = parse_systemd_timers(timers_json, files_json)
        by = {t["unit"]: t for t in res}
        self.assertEqual(by["apt-daily.timer"]["next"], 1700003600)
        self.assertEqual(by["apt-daily.timer"]["state"], "enabled")
        self.assertEqual(by["fstrim.timer"]["state"], "disabled")
        self.assertIsNone(by["fstrim.timer"]["next"])

        self.assertTrue(validate_timer_unit("apt-daily.timer"))
        self.assertFalse(validate_timer_unit("-bad.timer"))
        self.assertFalse(validate_timer_unit("foo..bar.timer"))
        self.assertFalse(validate_timer_unit("foo@.timer"))
        self.assertFalse(validate_timer_unit("apt-daily.service"))

    def test_parse_crontab_lines(self):
        user_cron = (
            "# comment\n"
            "PATH=/usr/bin:/bin\n"
            "0 3 * * * /usr/local/bin/backup.sh\n"
            "@daily /usr/bin/cleanup\n"
        )
        rows = parse_crontab_lines(user_cron, source="homeuser", has_user_col=False)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["schedule"], "0 3 * * *")
        self.assertEqual(rows[0]["cmd"], "/usr/local/bin/backup.sh")
        self.assertEqual(rows[1]["schedule"], "@daily")

        sys_cron = "15 4 * * 0 root /sbin/fstrim -a\n@reboot root /usr/local/bin/init.sh\n"
        srows = parse_crontab_lines(sys_cron, source="/etc/cron.d/trim", has_user_col=True)
        self.assertEqual(len(srows), 2)
        self.assertEqual(srows[0]["user"], "root")
        self.assertEqual(srows[0]["cmd"], "/sbin/fstrim -a")
        self.assertEqual(srows[1]["schedule"], "@reboot")
        self.assertEqual(srows[1]["cmd"], "/usr/local/bin/init.sh")

    def test_threshold_hysteresis_and_disk_prune(self):
        import tempfile

        det = EventDetector()
        det.update_thresholds({"bb_cpu_on": 65, "bb_io_on": 15, "bb_start_after": 60})
        self.assertEqual(det.th["cpu_on"], 65)
        self.assertEqual(det.th["cpu_off"], 50)
        self.assertEqual(det.th["io_off"], 5)

        with tempfile.TemporaryDirectory() as td:
            st = BlackboxStore(Path(td))
            day = 86400
            st.append_disk({"t": 1 * day, "used_gb": 10.0})
            st.append_disk({"t": 5 * day, "used_gb": 12.0})
            st.prune(now=8 * day, keep_days=3)
            # Disk samples keep at least 7 days for regression even when keep_days=3
            self.assertEqual([r["t"] for r in st.disk_samples(0)], [1 * day, 5 * day])


if __name__ == "__main__":
    unittest.main()
