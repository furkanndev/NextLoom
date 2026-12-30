"""Numarali resimli rehberler (web/help11.js): resimdeki daireler alttaki adimlarla birebir eslesmeli. Node ister."""
import json
import re
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
RUN = """
const LANG = %s, T = (a, b) => (LANG === "en" ? b : a), DIAGRAMS = {}, GUIDES = [{ id: "adguard" }, { id: "tailscale", old: true }, { id: "sertifika" }];
const sv = (tag, attrs, ...kids) => ({ tag, attrs, kids: kids.flat() }), box = (...a) => sv("g", {}, ...a.slice(4)), arrow = () => null, svgBox = (w, hh, ...k) => sv("svg", { w, hh }, ...k);
const P = (text) => ({ t: "p", text }), HH = (text) => ({ t: "h", text }), L = (items) => ({ t: "ul", items }), S = (items) => ({ t: "steps", items });
const C = (text) => ({ t: "code", text }), N = (text) => ({ t: "note", text }), W = (text) => ({ t: "warn", text }), IMG = (fn, cap) => ({ t: "img", fn, cap });
%s
const marks = (n) => (n && n.kids ? [...(n.attrs["data-n"] ? [n.attrs["data-n"]] : []), ...n.kids.flatMap(marks)] : []);
console.log(JSON.stringify({ guides: GUIDES, marks: Object.fromEntries(Object.entries(DIAGRAMS).map(([k, f]) => [k, marks(f())])) }));
"""


def load(lang):
    r = subprocess.run(["node", "-"], input=RUN % (json.dumps(lang), (WEB / "help11.js").read_text(encoding="utf-8").replace('"use strict";', "")),
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class Pictures(unittest.TestCase):
    def test_every_number_has_its_step(self):
        for lang in ("tr", "en"):
            d = load(lang)
            self.assertEqual([g["id"] for g in d["guides"]], ["adguard", "alan-adlari", "tailscale", "sertifika"])
            used = []
            for g in d["guides"][1:3]:
                for b, after in zip(g["blocks"], g["blocks"][1:]):
                    if b["t"] == "img":
                        used.append(b["fn"])
                        self.assertEqual(d["marks"][b["fn"]], list(range(1, len(after["items"]) + 1)), b["fn"])
            self.assertEqual(sorted(used), sorted(d["marks"]))

    def test_links_go_to_existing_guides_and_no_real_address_is_written(self):
        text = (WEB / "help11.js").read_text(encoding="utf-8")
        known = set(re.findall(r'(?:\bid: |add\()"([a-z0-9-]+)"', "".join(p.read_text(encoding="utf-8") for p in WEB.glob("help*.js"))))
        self.assertLessEqual({t for t in re.findall(r"\[\[([a-z0-9-]+)\|", text)}, known)
        self.assertEqual(re.findall(r"\b(?:192\.168|100\.\d+|10\.\d+)\.\d+(?:\.\d+)?\b", text), [])


if __name__ == "__main__":
    unittest.main()
