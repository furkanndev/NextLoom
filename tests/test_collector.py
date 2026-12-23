import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from procparse import BlackboxStore

try:
    from procs import Collector, check_signal
except ImportError:
    Collector = None
    check_signal = None

CID = "a" * 64
METRICS = {"cpu": 10.0, "iowait": 1.0, "mem_used": 1000, "mem_total": 4000, "temp": 45.0}
TH = {"temp_warn": 75.0, "temp_bad": 85.0}


def make_proc(root: Path, pid: int, comm: str = "proc", utime: int = 0, stime: int = 0, starttime: int = 100, ppid: int = 1, uid: int = 0, rss_kb: int = 1024, cg: str = "0::/\n", cmdline: str = ""):
    pdir = root / str(pid)
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "stat").write_text(
        f"{pid} ({comm}) S {ppid} {pid} {pid} 0 -1 0 0 0 0 0 {utime} {stime} 0 0 20 0 1 0 {starttime} 0 0\n",
        encoding="utf-8",
    )
    (pdir / "status").write_text(
        f"Name:\t{comm}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\nThreads:\t1\nVmRSS:\t{rss_kb} kB\n",
        encoding="utf-8",
    )
    (pdir / "cgroup").write_text(cg, encoding="utf-8")
    (pdir / "cmdline").write_bytes((cmdline or comm).encode("utf-8") + b"\x00")


def bump_utime(root: Path, pid: int, utime: int):
    stat_p = root / str(pid) / "stat"
    parts = stat_p.read_text(encoding="utf-8").split()
    # comm has no spaces in test helper
    parts[13] = str(utime)
    stat_p.write_text(" ".join(parts) + "\n", encoding="utf-8")


def write_io(cg: Path, rel: str, r: int, w: int):
    d = cg / rel
    d.mkdir(parents=True, exist_ok=True)
    (d / "io.stat").write_text(f"8:0 rbytes={r} wbytes={w} rios=1 wios=1\n", encoding="utf-8")


@unittest.skipIf(Collector is None, "aiohttp not installed")
class TestCollector(unittest.TestCase):
    def test_sample_groups_and_cpu(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            root, cg, store = td_p / "proc", td_p / "cg", BlackboxStore(td_p / "bb")
            make_proc(root, 4121, comm="ffmpeg", utime=0, cg=f"0::/system.slice/docker-{CID}.scope\n")
            c = Collector(proc_root=root, cg_root=cg, store=store, hz=100)
            c.names = {CID: "immich_server"}
            c.sample_once(0.0, METRICS, TH)
            bump_utime(root, 4121, 500)
            c.sample_once(5.0, METRICS, TH)
            g = {x["label"]: x for x in c.groups()}
            self.assertAlmostEqual(g["immich_server (Docker)"]["cpu"], 100.0)

    def test_full_list_names_container(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            root, cg, store = td_p / "proc", td_p / "cg", BlackboxStore(td_p / "bb")
            make_proc(root, 4121, comm="jellyfin", cg=f"0::/system.slice/docker-{CID}.scope\n")
            make_proc(root, 4200, comm="sshd", cg="0::/system.slice/ssh.service\n")
            make_proc(root, 4300, comm="ffmpeg", cg="0::/system.slice/docker-" + "b" * 64 + ".scope\n")
            c = Collector(proc_root=root, cg_root=cg, store=store, hz=100)
            c.names = {CID: "jellyfin"}
            by = {p["pid"]: p for p in c.full_list()}
            self.assertEqual(by[4121]["container"], "jellyfin")
            self.assertIsNone(by[4200]["container"])
            self.assertIsNone(by[4300]["container"])     # adi bilinmeyen konteyner: tahmin edilmez

    def test_detail_reports_zombie_state(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            root = td_p / "proc"
            make_proc(root, 4400, comm="olu")
            st = root / "4400" / "stat"
            st.write_text(st.read_text(encoding="utf-8").replace(" S ", " Z ", 1), encoding="utf-8")
            c = Collector(proc_root=root, cg_root=td_p / "cg", store=BlackboxStore(td_p / "bb"), hz=100)
            self.assertEqual(c.proc_detail(4400)["state"], "Z")

    def test_sample_tolerates_vanished_pid(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            root, cg, store = td_p / "proc", td_p / "cg", BlackboxStore(td_p / "bb")
            make_proc(root, 10, comm="x", cg="0::/\n")
            (root / "10" / "stat").unlink()
            Collector(proc_root=root, cg_root=cg, store=store).sample_once(0.0, METRICS, TH)

    def test_io_rate_from_cgroup(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            root, cg, store = td_p / "proc", td_p / "cg", BlackboxStore(td_p / "bb")
            make_proc(root, 4121, comm="ffmpeg", utime=0, cg=f"0::/system.slice/docker-{CID}.scope\n")
            c = Collector(proc_root=root, cg_root=cg, store=store, hz=100)
            c.names = {CID: "immich_server"}
            write_io(cg, f"system.slice/docker-{CID}.scope", r=0, w=0)
            c.sample_once(0.0, METRICS, TH)
            write_io(cg, f"system.slice/docker-{CID}.scope", r=0, w=5_000_000)
            c.sample_once(5.0, METRICS, TH)
            g = {x["label"]: x for x in c.groups()}
            self.assertEqual(g["immich_server (Docker)"]["write_bps"], 1_000_000)

    def test_hourly_written_on_hour_change(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            root, cg, store = td_p / "proc", td_p / "cg", BlackboxStore(td_p / "bb")
            make_proc(root, 4121, comm="ffmpeg", utime=0, cg="0::/\n")
            c = Collector(proc_root=root, cg_root=cg, store=store, hz=100)
            c.sample_once(3599.0, METRICS, TH)
            c.sample_once(3604.0, METRICS, TH)
            self.assertEqual(len(store.hourly(0, 7200)), 1)

    def test_check_signal_rejects_reused_pid(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_proc(root, 4121, comm="ffmpeg", starttime=500)
            self.assertEqual(check_signal(root, 4121, 499, set()), "İşlem artık yok ya da değişti.")

    def test_check_signal_rejects_protected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_proc(root, 77, comm="sshd", starttime=100, cg="0::/system.slice/ssh.service\n")
            self.assertEqual(check_signal(root, 77, 100, set()), "Bu işlem korumalı; sonlandırılamaz.")

    def test_check_signal_ok(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_proc(root, 4121, comm="ffmpeg", starttime=500)
            self.assertIsNone(check_signal(root, 4121, 500, set()))
            self.assertEqual(check_signal(root, 0, 500, set()), "Geçersiz PID.")

    def test_ingest_oom_dedup_across_restart(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            root, cg, store = td_p / "proc", td_p / "cg", BlackboxStore(td_p / "bb")
            log = "1700000100.0 host kernel: Out of memory: Killed process 4121 (ffmpeg) total-vm:100kB, anon-rss:50kB\n"
            c1 = Collector(proc_root=root, cg_root=cg, store=store, hz=100)
            self.assertEqual(len(c1.ingest_oom_text(log)), 1)
            self.assertEqual(len(c1.ingest_oom_text(log)), 0)
            # Simulate panel restart with seeded store
            c2 = Collector(proc_root=root, cg_root=cg, store=store, hz=100)
            c2._seen_ooms = [(1700000100, 4121, "ffmpeg")]
            self.assertEqual(len(c2.ingest_oom_text(log)), 0)


if __name__ == "__main__":
    unittest.main()
