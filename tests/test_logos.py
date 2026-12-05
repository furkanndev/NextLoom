"""Servis/uygulama logolari: web/logos ile icons.js uyumu ve SVG guvenligi."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
JS = (WEB / "icons.js").read_text(encoding="utf-8")


def logo_map() -> dict[str, str]:
    m = re.search(r"const LOGOS = (\{.*?\});", JS, re.S)
    return json.loads(m[1]) if m else {}


class Logos(unittest.TestCase):
    def test_map_matches_files(self):
        files = {p.name for p in (WEB / "logos").glob("*") if p.suffix in (".svg", ".png")}
        self.assertTrue(files)
        self.assertEqual(sorted(logo_map().values()), sorted(files))

    def test_keys_are_icon_keys(self):
        paths = JS.split("const SVGNS")[0]
        for key, name in logo_map().items():
            self.assertRegex(paths, rf'\n  "?{re.escape(key)}"?: "')
            self.assertEqual(Path(name).stem, key)
        self.assertNotIn("database", logo_map())
        for key in ("chartfools", "stashnode", "vault-sync"):
            self.assertIn(key, logo_map())

    def test_svg_has_no_active_or_external_content(self):
        for f in (WEB / "logos").glob("*.svg"):
            s = f.read_text(encoding="utf-8")
            with self.subTest(f.name):
                self.assertNotRegex(s, r"(?i)<script|<foreignObject|<!ENTITY|javascript:|@import")
                self.assertNotRegex(s, r"(?i)\son[a-z]+\s*=")
                self.assertNotRegex(s, r"""(?i)href\s*=\s*["'](?!#|data:image/(png|jpeg);)""")
                self.assertNotRegex(s, r"""(?i)url\(\s*["']?(?!#|data:)""")


if __name__ == "__main__":
    unittest.main()
