import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from procparse import (
    classify_cgroup,
    cpu_percent,
    is_protected,
    parse_io_stat,
    parse_psi,
    parse_stat,
    parse_status,
    parse_vmstat_swap,
)


class TestProcParse(unittest.TestCase):
    def test_parse_stat_comm_with_spaces_and_parens(self):
        s = parse_stat("4121 (a) b c) S 1 4121 4121 0 -1 4194560 0 0 0 0 250 50 0 0 20 10 1 0 98765 0 0")
        self.assertEqual((s["pid"], s["comm"], s["state"], s["ppid"], s["nice"]), (4121, "a) b c", "S", 1, 10))
        self.assertEqual((s["utime"], s["stime"], s["starttime"]), (250, 50, 98765))

    def test_parse_status(self):
        st = parse_status("Name:\tffmpeg\nUid:\t0\t0\t0\t0\nThreads:\t7\nVmRSS:\t  410000 kB\n")
        self.assertEqual(st, {"uid": 0, "rss_kb": 410000, "threads": 7})
        self.assertEqual(parse_status("Name:\tkthreadd\nUid:\t0\t0\t0\t0\nThreads:\t1\n")["rss_kb"], 0)

    def test_classify_cgroup(self):
        cid = "a" * 64
        self.assertEqual(classify_cgroup(f"0::/system.slice/docker-{cid}.scope\n"), ("docker", cid))
        self.assertEqual(classify_cgroup(f"0::/docker/{cid}\n"), ("docker", cid))
        self.assertEqual(classify_cgroup("0::/system.slice/nextloom.service\n"), ("service", "nextloom.service"))
        self.assertEqual(classify_cgroup("0::/user.slice/user-1000.slice/session-3.scope\n"), ("session", "session"))
        self.assertEqual(
            classify_cgroup("0::/user.slice/user-1000.slice/user@1000.service/app.slice/x.scope\n"),
            ("session", "session"),
        )
        self.assertEqual(classify_cgroup("0::/\n"), ("system", "system"))
        # cgroup v1: cok satir
        self.assertEqual(classify_cgroup(f"12:cpu:/docker/{cid}\n1:name=systemd:/docker/{cid}\n"), ("docker", cid))

    def test_parse_io_stat_sums_devices(self):
        self.assertEqual(
            parse_io_stat("8:0 rbytes=100 wbytes=200 rios=1 wios=2\n179:0 rbytes=5 wbytes=7 rios=0 wios=0\n"),
            (105, 207),
        )
        self.assertEqual(parse_io_stat(""), (0, 0))

    def test_parse_psi(self):
        self.assertEqual(
            parse_psi("some avg10=12.50 avg60=3.00 avg300=1.00 total=1\nfull avg10=1.00 avg60=0 avg300=0 total=1\n"),
            12.5,
        )
        self.assertIsNone(parse_psi(""))

    def test_parse_vmstat_swap(self):
        self.assertEqual(parse_vmstat_swap("nr_free_pages 1\npswpin 40\npswpout 9\n"), (40, 9))

    def test_cpu_percent(self):
        self.assertAlmostEqual(cpu_percent(1000, 1500, 5.0), 100.0)
        self.assertEqual(cpu_percent(1500, 1000, 5.0), 0.0)

    def test_is_protected(self):
        self.assertTrue(is_protected(1, "systemd", "system", "system", set(), False))
        self.assertTrue(is_protected(50, "kworker/0:1", "system", "system", set(), True))
        self.assertTrue(is_protected(900, "python3", "service", "nextloom.service", {900}, False))
        self.assertTrue(is_protected(901, "sshd", "service", "ssh.service", set(), False))
        self.assertTrue(is_protected(902, "dockerd", "service", "docker.service", set(), False))
        self.assertFalse(is_protected(4121, "ffmpeg", "docker", "a" * 64, set(), False))


if __name__ == "__main__":
    unittest.main()
