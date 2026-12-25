"""Sayfa sekmeleri (web/tabs_ui.js) ve servis kartinin ayarlar penceresi (web/svc_ui.js): DOM'suz bolumler, kart-sekme eslesmesi, Ingilizce. Node ister."""
import json
import re
import shutil
import unittest

from test_settings_ui import WEB, i18n, node

CAN = {"help": True, "shell": True, "scan": True, "password": True}


def read(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


def run(name: str, *exprs: str, lang: str = "tr"):
    """Dosyanin DOM'suz ilk bolumunu yukleyip ifadeleri degerlendirir."""
    return node(i18n(lang) + "\nconst T = (a, b) => (LANG === 'en' ? b : a);\n" + read(name).split("/* ---------- DOM")[0].replace('"use strict";', "") + f"\nconsole.log(JSON.stringify([{', '.join(exprs)}]));")


def untranslated(texts):
    return node(i18n("en") + f"\nconsole.log(JSON.stringify({json.dumps(sorted(set(texts)))}.filter((x) => tr(x) === x)));")


@unittest.skipUnless(shutil.which("node"), "Node")
class PageTabs(unittest.TestCase):
    def test_first_valid_choice_wins(self):
        got = run("tabs_ui.js", "tabPick(['a','b','c'], 'b', 'c')", "tabPick(['a','b','c'], undefined, 'c')", "tabPick(['a','b'], 'eski', null)", "tabPick([], 'a')")
        self.assertEqual(got, ["b", "c", "a", None])

    def tabs(self, name, const):
        block = re.search(rf"const {const} = \[\n(.*?)\n\];", read(name), re.S).group(1)
        return re.findall(r'id: "([\w-]+)", title: "([^"]+)", icon: "([\w-]+)"', block)

    def test_every_system_card_has_a_tab(self):
        src = read("pages2.js")
        ids = [i for i, _, _ in self.tabs("pages2.js", "SYS_TABS")]
        where = dict(re.findall(r'(\w+): "(\w+)"', re.search(r"const SYS_CARD_TAB = \{(.*?)\};", src).group(1)))
        self.assertEqual(set(re.findall(r'^\s+ord\("(\w+)"', src, re.M)), set(where))   # sekmesiz kart her sekmede gorunurdu
        self.assertEqual(set(where.values()), set(ids))

    def test_every_backup_card_has_a_tab(self):
        ids = {i for i, _, _ in self.tabs("pages.js", "BK_TABS")}
        self.assertEqual(set(re.findall(r'bkIn\("(\w+)"', read("pages.js"))), ids)
        self.assertEqual(set(re.findall(r'Card\.dataset\.tab = "(\w+)"', read("pages5.js"))) - ids, set())
        main = re.search(r'\$\("#bkMain"\)\.replaceChildren\((.*?)\n  bkTabs\.apply', read("pages.js"), re.S).group(1)
        self.assertEqual([l for l in main.splitlines() if re.match(r"    (card|bk\w*Card|trial|inc)\b", l)], [])

    def test_titles_and_icons(self):
        tabs = self.tabs("pages2.js", "SYS_TABS") + self.tabs("pages.js", "BK_TABS")
        self.assertEqual(len(tabs), 9)
        for _, _, icon in tabs:   # olmayan ad sessizce "services" simgesine duser
            self.assertRegex(read("icons.js"), rf'(?m)^\s*"?{re.escape(icon)}"?: "M')
        self.assertEqual(untranslated([t for _, t, _ in tabs] + ["Sistem sekmeleri", "Yedek sekmeleri"]), [])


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
        items = [m for s in (svc, {**svc, "name": "x"}) for g in run("svc_ui.js", f"svcMenuItems({json.dumps(s)}, {json.dumps(CAN)})")[0] for m in g]
        icons = dict(re.findall(r'(\w+): "([\w-]+)"', re.search(r"const SVC_MENU_ICON = \{(.*?)\};", src).group(1)))
        runs = set(re.findall(r"(\w+): \(\) =>", re.search(r"const run = \{(.*?)\n  \};", src, re.S).group(1)))
        ids = {m["id"] for m in items}
        self.assertEqual((set(icons), runs), (ids, ids))
        for icon in icons.values():
            self.assertRegex(read("icons.js"), rf'(?m)^\s*"?{re.escape(icon)}"?: "M')
        self.assertEqual(untranslated([m["label"] for m in items]), [])


if __name__ == "__main__":
    unittest.main()
