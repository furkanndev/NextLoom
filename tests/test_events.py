import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from procparse import EventDetector, Sample, Usage, diagnose


def feed_into(det: EventDetector, **series):
    keys = ["cpu", "iowait", "psi_cpu", "psi_io", "mem_avail_pct", "swapin_bps", "temp", "temp_warn", "temp_bad"]
    defaults = {
        "cpu": 5,
        "iowait": 1,
        "psi_cpu": None,
        "psi_io": None,
        "mem_avail_pct": 50,
        "swapin_bps": 0,
        "temp": 40,
        "temp_warn": 75,
        "temp_bad": 85,
    }
    length = 0
    for k in keys:
        v = series.get(k)
        if isinstance(v, list):
            length = max(length, len(v))
    u = Usage(
        cpu=series.get("usage_cpu", {}),
        io=series.get("usage_io", {}),
        mem=series.get("usage_mem", {}),
    )
    closed = []
    for i in range(length):
        kwargs = {"t": i * 5}
        for k in keys:
            v = series.get(k, defaults[k])
            kwargs[k] = v[i] if isinstance(v, list) else v
        closed.extend(det.feed(Sample(**kwargs), u))
    return closed


def feed_series(**series):
    return feed_into(EventDetector(), **series)


class TestEvents(unittest.TestCase):
    def test_sustained_cpu_opens_and_closes(self):
        # 130 sn %90, sonra 70 sn %10, sonra 310 sn %10 (birlestirme penceresi dolsun)
        evs = feed_series(cpu=[90] * 26 + [10] * 76, usage_cpu={"immich_server (Docker)": 4.0, "Sistem": 1.0})
        self.assertEqual(len(evs), 1)
        e = evs[0]
        self.assertEqual(e["kind"], "cpu")
        self.assertEqual(e["culprits"][0], {"label": "immich_server (Docker)", "share": 80.0})
        self.assertEqual(e["peak"], 90)

    def test_short_spike_ignored(self):
        self.assertEqual(feed_series(cpu=[95] * 20 + [5] * 100), [])  # 100 sn < 120 sn

    def test_flapping_does_not_open(self):
        self.assertEqual(feed_series(cpu=[86, 84] * 40 + [5] * 100), [])

    def test_psi_alone_opens_io(self):
        evs = feed_series(iowait=[5] * 30 + [1] * 80, psi_io=[35] * 30 + [0] * 80)
        self.assertEqual([e["kind"] for e in evs], ["io"])

    def test_missing_psi_uses_iowait_only(self):
        evs = feed_series(iowait=[30] * 30 + [1] * 80, psi_io=[None] * 110)
        self.assertEqual([e["kind"] for e in evs], ["io"])

    def test_merge_within_five_minutes(self):
        evs = feed_series(cpu=[90] * 26 + [10] * 20 + [90] * 26 + [10] * 80)  # 100 sn ara < 300 sn
        self.assertEqual(len(evs), 1)

    def test_temp_uses_thresholds_from_sample(self):
        evs = feed_series(temp=[86] * 26 + [60] * 80, temp_warn=75, temp_bad=85)
        self.assertEqual([e["kind"] for e in evs], ["temp"])

    def test_open_events_reports_running(self):
        det = EventDetector()
        feed_into(det, cpu=[90] * 30, usage_cpu={"ffmpeg": 3.0, "node": 1.0})
        self.assertEqual([e["kind"] for e in det.open_events(150)], ["cpu"])
        opened = det.pop_opened()
        self.assertEqual(len(opened), 1)
        self.assertEqual(opened[0]["culprits"][0], {"label": "ffmpeg", "share": 75.0})
        # Second pop is empty; resuming within merge window does not re-notify
        self.assertEqual(det.pop_opened(), [])

    def test_diagnose_copy(self):
        self.assertEqual(
            diagnose("io", 840, [{"label": "immich_server (Docker)", "share": 78.0}]),
            "Disk darboğazı, 14 dk. En büyük pay: immich_server (Docker) %78.",
        )
        self.assertEqual(
            diagnose("cpu", 120, [{"label": "a", "share": 35.0}, {"label": "b", "share": 30.0}, {"label": "c", "share": 20.0}]),
            "İşlemci yükü, 2 dk. Birden fazla servis: a, b, c.",
        )
        self.assertEqual(diagnose("mem", 60, []), "Bellek sıkışması, 1 dk.")


if __name__ == "__main__":
    unittest.main()
