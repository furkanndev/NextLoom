"""Secilen rengin butun arayuzu boyamasi (web/tint.js). Node ister."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
SRC = (WEB / "tint.js").read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "Node")
class Tint(unittest.TestCase):
    def js(self, expr):
        r = subprocess.run(["node", "-"], input=SRC + f"\nconsole.log(JSON.stringify({expr}));", capture_output=True, text=True, encoding="utf-8", check=True)
        return json.loads(r.stdout)

    def test_lightness_kept_and_hue_moves(self):
        old, new, want = self.js('["#6a2a36", TINT.css("#6a2a36", "#f7a3c0", "#34d399"), "#34d399"].map(TINT.lch)')
        self.assertAlmostEqual(old["L"], new["L"], delta=0.015)
        self.assertLess(abs(new["H"] - want["H"]), 40)

    def test_neutral_surface_gets_a_tint(self):
        c = self.js('TINT.lch(TINT.css("#1f1f1e", "#e8e8e5", "#f472b6"))')
        self.assertGreater(c["C"], 0.02)

    def test_gray_removes_color(self):
        self.assertLess(self.js('TINT.lch(TINT.css("#f9c0bd", "#96305f", "#525252")).C'), 0.01)

    def test_gradient_and_rgba_keep_their_form(self):
        self.assertRegex(self.js('TINT.css("linear-gradient(135deg, #ffe0c4, #dcaed3 48%)", "#96305f", "#15803d")'), r"^linear-gradient\(135deg, #[0-9a-f]{6}, #[0-9a-f]{6} 48%\)$")
        self.assertRegex(self.js('TINT.css("rgba(62, 34, 50, .58)", "#f5a3cf", "#34d399")'), r"^rgba\(\d+, \d+, \d+, \.58\)$")
        self.assertIsNone(self.js('TINT.css("color-mix(in srgb, #2f6b4f 62%, #17130c)", "#2f6b4f", "#34d399")'))

    def test_own_color_is_readable_in_both_themes(self):
        for color in ("#ffff00", "#000080", "#ffffff", "#000000"):
            light, dark = self.js(f'TINT.pair("{color}").map(TINT.lch)')
            self.assertLessEqual(light["L"], 0.51)
            self.assertGreaterEqual(dark["L"], 0.79)

    def test_status_colors_never_change(self):
        self.assertFalse({"--ok", "--warn", "--bad"} & set(self.js("TINT_VARS")))

    def test_loaded_before_app(self):
        order = re.findall(r'<script src="/(\w+)\.js">', (WEB / "index.html").read_text(encoding="utf-8"))
        self.assertLess(order.index("tint"), order.index("app"))


if __name__ == "__main__":
    unittest.main()
