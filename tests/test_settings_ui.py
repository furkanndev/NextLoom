"""Ayarlar sekmeleri ve zamanlama ozeti (web/settings_ui.js'in DOM'suz bolumu), kart listesi, simgeler ve Ingilizce metinler. Node ister."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
UI = WEB / "settings_ui.js"
PAGE = "/* ---------- sayfa"
STUB = """
globalThis.localStorage = { getItem: () => %s, setItem() {} };
globalThis.document = { documentElement: {} };
globalThis.Node = class {};
Object.defineProperty(Node.prototype, "textContent", { get() {}, set() {}, configurable: true });
"""


def node(code: str):
    r = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def i18n(lang: str) -> str:
    files = ["i18n.js"] + [f"i18n{n}.js" for n in range(2, 7)]
    return STUB % json.dumps(lang) + "\n".join((WEB / f).read_text(encoding="utf-8").replace('"use strict";', "") for f in files)


def ui(*exprs: str, lang: str = "tr"):
    """Ifadeleri tek Node surecinde degerlendirir; sonuclar ayni sirada doner."""
    return node(i18n(lang) + UI.read_text(encoding="utf-8").split(PAGE)[0].replace('"use strict";', "") + f"\nconsole.log(JSON.stringify([{', '.join(exprs)}]));")


@unittest.skipUnless(shutil.which("node"), "Node")
class SettingsTabs(unittest.TestCase):
    ITEMS = [{"tab": "power", "id": "power", "node": 1}, {"tab": "power", "id": "ups", "node": 1}, {"tab": "general", "id": "look", "node": 1},
             {"tab": "general", "id": "cert", "node": None}, {"tab": "links", "id": "export", "node": None}]

    def test_missing_cards_and_empty_tabs_disappear(self):
        got = ui(f"setLayout({json.dumps(self.ITEMS)}, null, null)", "setLayout([], null, null)")
        self.assertEqual({t["id"]: [x["id"] for x in t["items"]] for t in got[0]["tabs"]}, {"general": ["look"], "power": ["power", "ups"]})
        self.assertEqual(got[1], {"tabs": [], "active": None})

    def test_which_tab_opens(self):
        cases = [(None, None, "general"), ("power", None, "power"), ("links", None, "general"), ("eski", None, "general"),
                 ("general", "ups", "power"), ("power", "yok", "power"), ("power", "cert", "power")]
        got = ui(*(f"setLayout({json.dumps(self.ITEMS)}, {json.dumps(s)}, {json.dumps(w)}).active" for s, w, _ in cases))
        self.assertEqual(got, [want for _, _, want in cases])

    def test_schedule_label(self):
        cases = {"false, [6], '03:00'": "Kapalı", "true, [], '03:00'": "Kapalı", "true, [6, 4], '03:00'": "Cum, Paz 03:00",
                 "true, [0,1,2,3,4,5,6], '04:30'": "Her gün 04:30", "true, [0,1,2,3,4], '03:00'": "Haftada 5 gün 03:00"}
        self.assertEqual(dict(zip(cases, ui(*(f"schedLabel({args})" for args in cases)))), cases)
        self.assertEqual(ui("schedLabel(true, [6, 4], '03:00')", "schedLabel(true, [0,1,2,3,4], '03:00')", lang="en"), ["Fri, Sun 03:00", "5 days a week 03:00"])


@unittest.skipUnless(shutil.which("node"), "Node")
class SettingsEnglish(unittest.TestCase):
    """h() ve card() ile yazilan Turkce metinlerin Ingilizcesi olmali."""

    def missing(self, texts):
        return node(i18n("en") + f"\nconsole.log(JSON.stringify({json.dumps(sorted(set(texts)))}.filter((x) => tr(x) === x)));")

    def test_every_setting_has_a_tab_title_and_english(self):
        cards = re.findall(r'\{ tab: "([\w-]+)", id: "([\w-]+)", node: .*?, title: "([^"]+)" \}', UI.read_text(encoding="utf-8"))
        tabs = ui("SET_TABS")[0]
        self.assertEqual(sorted(i for _, i, _ in cards), sorted(["look", "password", "totp", "sessions", "notify", "power", "ups", "update", "reboot", "linux", "cert", "status", "export"]))
        self.assertEqual({t for t, _, _ in cards}, {t["id"] for t in tabs})
        icons = (WEB / "icons.js").read_text(encoding="utf-8")
        for t in tabs:   # olmayan ad sessizce "services" simgesine duser
            self.assertRegex(icons, rf'(?m)^\s*"?{re.escape(t["icon"])}"?: "M')
        self.assertEqual(self.missing([t["title"] for t in tabs] + [title for _, _, title in cards]), [])

    def test_links_from_other_pages_open_a_real_card(self):
        ids = set(re.findall(r'\{ tab: "[\w-]+", id: "([\w-]+)"', UI.read_text(encoding="utf-8")))
        used = [i for f in WEB.glob("*.js") for i in re.findall(r'openSetting\("([^"]*)"', f.read_text(encoding="utf-8"))]
        self.assertTrue(used)
        self.assertLessEqual(set(used), ids)

    def test_every_turkish_text_in_the_new_files(self):
        src = UI.read_text(encoding="utf-8")
        notify = re.search(r"async function notifyCard\(\).*?\n}\n", (WEB / "pages3.js").read_text(encoding="utf-8"), re.S).group(0)
        texts = []
        for code in (src, notify):
            code = re.sub(r"/\*.*?\*/|(?<!:)//[^\n]*", "", code, flags=re.S)
            code = re.sub(r'\bT\("(?:[^"\\]|\\.)*", "(?:[^"\\]|\\.)*"\)', "", code)   # T(tr, en) kendi cevirisini tasir
            texts += [t.strip() for t in re.findall(r'"((?:[^"\\]|\\.)*)"', code)]
        turkish = [t for t in texts if re.search(r"[çğıöşüÇĞİÖŞÜ]", t)]
        self.assertGreater(len(turkish), 20)
        self.assertEqual(self.missing(turkish), [])


if __name__ == "__main__":
    unittest.main()
