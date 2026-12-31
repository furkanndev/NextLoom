"""Servis kartinin ayarlar penceresi (web/svc_ui.js) ve sekmesiz sayfa duzeni (Ayarlar, Sistem, Yedekler). Node ister."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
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


CAN = {"help": True, "shell": True, "scan": True, "password": True}


def read(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


def run(name: str, *exprs: str, lang: str = "tr"):
    """Dosyanin DOM'suz ilk bolumunu yukleyip ifadeleri degerlendirir."""
    return node(i18n(lang) + "\nconst T = (a, b) => (LANG === 'en' ? b : a);\n" + read(name).split("/* ---------- DOM")[0].replace('"use strict";', "") + f"\nconsole.log(JSON.stringify([{', '.join(exprs)}]));")


def untranslated(texts):
    return node(i18n("en") + f"\nconsole.log(JSON.stringify({json.dumps(sorted(set(texts)))}.filter((x) => tr(x) === x)));")


class CardsOnOnePage(unittest.TestCase):
    """Ayarlar, Sistem ve Yedekler kartlari sekmelere bolunmez (kullanici istegi)."""

    def test_no_page_tabs(self):
        for f in [*WEB.glob("*.js"), *WEB.glob("*.css"), WEB / "index.html"]:
            self.assertNotRegex(f.read_text(encoding="utf-8"), r"pageTabs|openTab|openSetting|dataset\.tab|ptabs|tabs_ui|settings_ui", f.name)

    def test_settings_cards_open_and_close(self):
        src = read("pages.js")
        self.assertIn('makeCollapsible($("#setBody"))', src)
        self.assertIn(".sect.collapsible.open", read("pages.css"))

    @unittest.skipUnless(shutil.which("node"), "Node")
    def test_restored_texts_are_translated(self):
        texts = ["Tümünü aç", "Tümünü kapat", "Uyarı eşikleri ve bildirimler", "Donanım ve UPS pil koruması", "Sunucu kullanıcı parolası", "Boşta otomatik yeniden başlatma",
                 "Zamanlanmış işlem var: ayrıntı Ayarlar > Güç bölümünde.", "Adını değiştir", "Diskin görünen adı", "Yeni ad"]
        self.assertEqual(node(i18n("en") + f"\nconsole.log(JSON.stringify({json.dumps(texts)}.filter((x) => tr(x) === x)));"), [])


@unittest.skipUnless(shutil.which("node"), "Node")
class ServiceMenu(unittest.TestCase):
    def ids(self, svc, can=CAN):
        return [[m["id"] for m in g] for g in run("svc_ui.js", f"svcMenuItems({json.dumps(svc)}, {json.dumps(can)})")[0]]

    def test_running_compose_service_has_everything(self):
        svc = {"name": "jellyfin", "state": "running", "compose": True, "removable": True, "resettable": True}
        self.assertEqual(self.ids(svc), [["help"], ["update", "details", "password"], ["logs", "scan", "shell"], ["reset", "remove"]])

    def test_stopped_and_missing_services(self):
        self.assertEqual(self.ids({"name": "x", "state": "exited"}), [["help"], ["details", "password"], ["logs", "scan"]])
        self.assertEqual(self.ids({"name": "x", "state": "missing", "removable": True}, {}), [["remove"]])
        self.assertEqual(self.ids({"name": "x", "state": "missing"}, {}), [])   # bos pencere acilmasin: kartta simge cikmaz

    def test_samba_has_its_own_settings_and_no_password_row(self):
        got = self.ids({"name": "samba", "state": "running", "compose": True})
        self.assertEqual(got, [["help", "samba", "guide"], ["update", "details"], ["logs", "scan", "shell"]])

    def test_port_row_only_when_it_can_move(self):
        svc = {"name": "jellyfin", "state": "running", "port": 9000}
        self.assertNotIn("port", sum(self.ids(svc), []))
        self.assertIn("port", sum(self.ids({**svc, "movable": True}), []))
        self.assertNotIn("port", sum(self.ids({**svc, "movable": True, "state": "missing"}), []))

    def test_things_that_need_attention_are_marked(self):
        svc = {"name": "x", "state": "running", "compose": True, "update": "available", "signups": True}
        marked = [m["id"] for g in run("svc_ui.js", f"svcMenuItems({json.dumps(svc)}, {{}})")[0] for m in g if m.get("mark")]
        self.assertEqual(marked, ["signups", "update"])

    def test_major_update_is_critical_and_shows_version_and_notes(self):
        base = {"name": "x", "state": "running", "compose": True, "update": "available"}
        for major in (True, False):
            svc = {**base, "update_info": {"from": "1.9", "to": "2.0", "major": major, "repo": "a/b"}}
            items = {m["id"]: m for g in run("svc_ui.js", f"svcMenuItems({json.dumps(svc)}, {{}})")[0] for m in g}
            self.assertEqual(items["update"]["crit"], major)
            self.assertIn("1.9 → 2.0", items["update"]["sub"])
            self.assertIn("notes", items)
        vuln = {**base, "update_info": {"major": False, "vulns": 2}}
        up = next(m for g in run("svc_ui.js", f"svcMenuItems({json.dumps(vuln)}, {{}})")[0] for m in g if m["id"] == "update")
        self.assertTrue(up["crit"])
        self.assertIn("2 kritik güvenlik açığı", up["sub"])
        self.assertEqual(run("svc_ui.js", f"svcUpdCritical({json.dumps({**vuln, 'update': 'current'})})"), [""])
        self.assertNotIn("notes", sum(self.ids({**base, "update": "current"}), []))

    def test_every_item_runs_something_has_an_icon_and_english(self):
        src = read("svc_ui.js")
        svc = {"name": "samba", "state": "running", "compose": True, "signups": True, "removable": True, "resettable": True, "movable": True, "port": 9000,
               "update": "available", "update_info": {"to": "2.0", "major": True, "repo": "a/b"}}
        items = [m for s in (svc, {**svc, "name": "x"}) for g in run("svc_ui.js", f"svcMenuItems({json.dumps(s)}, {json.dumps({**CAN, 'widget': True})})")[0] for m in g]
        icons = dict(re.findall(r'(\w+): "([\w-]+)"', re.search(r"const SVC_MENU_ICON = \{(.*?)\};", src).group(1)))
        runs = set(re.findall(r"(\w+): \(\) =>", re.search(r"const run = \{(.*?)\n  \};", src, re.S).group(1)))
        ids = {m["id"] for m in items}
        self.assertEqual((set(icons), runs), (ids, ids))
        for icon in icons.values():
            self.assertRegex(read("icons.js"), rf'(?m)^\s*"?{re.escape(icon)}"?: "M')
        self.assertEqual(untranslated([m["label"] for m in items]), [])

class DomainNames(unittest.TestCase):
    def test_ending_is_swapped_for_every_name(self):
        got = run("svc_ui.js", 'domainBase("jellyfin.ev", "ev")', 'domainBase("a.b.home", "ev")', 'domainBase("x.ev.arpa", "ev.arpa")', 'domainBase("x.", "")', 'domainSuffix(["a.ev", "b.home", "c.home"])', "domainSuffix([])")
        self.assertEqual(got, ["jellyfin", "a.b", "x", "x", "home", "ev"])


if __name__ == "__main__":
    unittest.main()
