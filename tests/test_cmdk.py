"""Ctrl+K komut paletinin aramasi (web/cmdk.js'in DOM'suz bolumu). Node ister."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / "web" / "cmdk.js").read_text(encoding="utf-8").split("/* ---------- pencere")[0]
ITEMS = [
    {"label": "Genel Bakış", "action": "Sayfaya git", "keys": ["overview"], "top": True},
    {"label": "Çalışma Durumu", "action": "Sayfaya git", "keys": ["monitors"], "top": True},
    {"label": "İzleme", "action": "Sayfaya git", "top": True},
    {"label": "Jellyfin", "action": "Aç", "keys": ["jellyfin"], "top": True},
    {"label": "Jellyfin", "action": "Restart", "keys": ["jellyfin", "Yeniden başlat"]},
    {"label": "Jellyfin", "action": "Stop", "keys": ["jellyfin", "Durdur"]},
    {"label": "Samba", "action": "Stop", "keys": ["samba", "Durdur"]},
]


@unittest.skipUnless(shutil.which("node"), "Node")
class CommandSearch(unittest.TestCase):
    def find(self, query):
        code = SRC + f"\nconsole.log(JSON.stringify(cmdkFilter({json.dumps(ITEMS)}, {json.dumps(query)}).map((x) => x.label + '/' + x.action)));"
        r = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8", check=True)
        return json.loads(r.stdout)

    def test_empty_query_lists_only_safe_top_items(self):
        self.assertEqual(self.find("  "), ["Genel Bakış/Sayfaya git", "Çalışma Durumu/Sayfaya git", "İzleme/Sayfaya git", "Jellyfin/Aç"])

    def test_turkish_letters_and_case(self):
        for q in ("çalışma", "calisma", "ÇALIŞMA"):
            self.assertEqual(self.find(q), ["Çalışma Durumu/Sayfaya git"], q)
        for q in ("izleme", "İZLEME", "IZLEME"):
            self.assertEqual(self.find(q), ["İzleme/Sayfaya git"], q)

    def test_service_and_action_in_both_languages(self):
        for q in ("jellyfin yeniden", "yeniden jelly", "jelly restart"):
            self.assertEqual(self.find(q), ["Jellyfin/Restart"], q)
        self.assertEqual(self.find("samba durdur"), ["Samba/Stop"])

    def test_name_prefix_ranks_first_and_no_match(self):
        self.assertEqual(self.find("s")[0], "Samba/Stop")
        self.assertEqual(self.find("jellyfin yok"), [])


if __name__ == "__main__":
    unittest.main()
