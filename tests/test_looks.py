"""Gorunum stilleri: app.js listesi, Ayarlar'daki secici, styles.css ve Ingilizce adlar birbirini tutmali."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


class Looks(unittest.TestCase):
    def setUp(self):
        self.styles = re.findall(r'"(\w+)"', re.search(r"const STYLES = \[(.*?)\]", read("app.js")).group(1))
        self.looks = re.findall(r'\["(\w+)", "([^"]+)"\]', re.search(r"const LOOKS = \[(.*?)\];", read("pages.js"), re.S).group(1))
        self.css = read("styles.css")

    def test_picker_lists_every_style(self):
        self.assertEqual(self.styles, [k for k, _ in self.looks])

    def test_css_knows_exactly_these_styles(self):
        used = set(re.findall(r'data-style="(\w+)"', self.css))
        self.assertEqual(used, set(self.styles))
        for key in self.styles:
            self.assertIn(f".lk-{key} ", self.css, "onizleme cizimi yok")

    def test_each_style_has_dark_palette(self):
        for key in self.styles[1:]:
            self.assertIn(f':root[data-style="{key}"][data-theme="dark"] {{', self.css)

    def test_no_stray_declarations(self):
        """Secici disinda kalan ozellik, tarayicida sonraki kurali da sessizce dusurur."""
        self.assertEqual(self.css.count("{"), self.css.count("}"))
        self.assertEqual([x for x in self.css.split("\n") if x.startswith("--") or x.lstrip().startswith("&")], [])

    def test_each_style_has_own_accent(self):
        body = re.search(r"const STYLE_ACCENTS = \{(.*?)\};", read("app.js"), re.S).group(1)
        self.assertEqual(re.findall(r"(\w+): (?:\[|ACCENTS)", body), self.styles)

    def test_version_is_visible_in_every_style(self):
        css = read("styles.css")
        hidden = {name for rule in re.findall(r"([^{}]*)\{ display: none; \}", css) for name in re.findall(r'\[data-style="(\w+)"\] \.side-foot \.ver\b', rule)}
        # yan menude gizlenen surum ya sayfanin altinda (.ver-main) ya da logonun altinda (.ver-brand) gorunmeli
        shown = {name for rule in re.findall(r"^([^{}\n]*\.ver-(?:main|brand)) \{\s*display: block;", css, re.M)
                 for name in re.findall(r'data-style="(\w+)"', rule)}
        self.assertTrue(hidden)
        self.assertLessEqual(hidden, shown)
        self.assertIn('id="verBrand"', read("index.html"))

    def test_names_have_english(self):
        i18n = "".join(read(p.name) for p in WEB.glob("i18n*.js"))
        for _, label in self.looks:
            if label not in ("Terminal", "Retro"):   # iki dilde ayni
                self.assertIn(f'"{label}": "', i18n)


if __name__ == "__main__":
    unittest.main()
