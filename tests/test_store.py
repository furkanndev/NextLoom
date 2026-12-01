import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from procparse import BlackboxStore, Ring


class TestStoreAndRing(unittest.TestCase):
    def test_events_roundtrip_newest_first(self):
        with tempfile.TemporaryDirectory() as td:
            st = BlackboxStore(Path(td))
            st.append_event({"start": 100, "end": 200, "kind": "cpu"})
            st.append_event({"start": 300, "end": 400, "kind": "io"})
            self.assertEqual([e["kind"] for e in st.events(0)], ["io", "cpu"])
            self.assertEqual([e["kind"] for e in st.events(250)], ["io"])

    def test_corrupt_line_skipped(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            st = BlackboxStore(root)
            st.append_event({"start": 1, "end": 2, "kind": "cpu"})
            with open(root / "events.jsonl", "a", encoding="utf-8") as f:
                f.write('{"start": 5, "en')
            self.assertEqual(len(st.events(0)), 1)

    def test_prune_keeps_30_days(self):
        with tempfile.TemporaryDirectory() as td:
            st = BlackboxStore(Path(td))
            day = 86400
            st.append_hourly({"t": 0})
            st.append_hourly({"t": 31 * day})
            st.prune(now=31 * day + 10)
            self.assertEqual([r["t"] for r in st.hourly(0, 40 * day)], [31 * day])

    def test_ring_nearest_within_10s(self):
        r = Ring(3)
        r.push(100, [{"pid": 1}], [])
        r.push(105, [{"pid": 2}], [])
        self.assertEqual(r.at(104)["procs"], [{"pid": 2}])
        self.assertIsNone(r.at(200))


if __name__ == "__main__":
    unittest.main()
