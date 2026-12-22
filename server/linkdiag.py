"""NextLoom - kablo ve baglanti teshisi: kablolu hat neden beklenen hizda degil?

Yalnizca okur (ethtool + cekirdek gunlugu). Sonuc kod ve sayi olarak doner; cumleleri arayuz kurar.
"""
from __future__ import annotations

import re
import time

try:
    from aiohttp import web
except ImportError:
    web = None  # type: ignore[assignment]

from hwparse import read_net

DAYS = 7
SHORT_UP = 60      # sn: bundan kisa suren baglanti tutunamamis sayilir
_EVENT = re.compile(r"^(\d+)(?:\.\d+)? .*?(\S+?):? (?:NIC )?Link is (up|down)(?:\D*?(\d+) ?([GM])bps)?", re.I)


def parse_ethtool(text: str) -> dict:
    """Okunamayan alan None kalir: "bilinmiyor" ile "desteklemiyor" karismaz."""
    out: dict = {"supported": None, "partner": None, "speed": None, "duplex": None, "link": None}
    key = ""
    for ln in text.splitlines():
        m = re.match(r"^\t(\S[^:]*):\s*(.*)$", ln)
        if m:
            key, val = m.group(1).strip().lower(), m.group(2)
        else:
            val = ln
        field = {"supported link modes": "supported", "link partner advertised link modes": "partner"}.get(key)
        if field:
            for n in re.findall(r"\b(\d+)base", val):
                out[field] = max(out[field] or 0, int(n))
        elif m and key == "speed" and (s := re.match(r"(\d+)Mb/s", val)):
            out["speed"] = int(s.group(1))
        elif m and key == "duplex" and val.lower() in ("full", "half"):
            out["duplex"] = val.lower()
        elif m and key == "link detected":
            out["link"] = val.strip() == "yes"
    return out


def parse_link_events(text: str) -> dict[str, list[dict]]:
    """`journalctl -o short-unix` satirlari -> arayuz adi: [{t, up, speed}] (eskiden yeniye)."""
    out: dict[str, list[dict]] = {}
    for ln in text.splitlines():
        m = _EVENT.match(ln)
        if m:
            up = m.group(3).lower() == "up"
            speed = int(m.group(4)) * (1000 if m.group(5).upper() == "G" else 1) if up and m.group(4) else None
            out.setdefault(m.group(2), []).append({"t": int(m.group(1)), "up": up, "speed": speed})
    return out


def _power_change(events: list[dict], i: int) -> bool:
    """i. olay, karsi bilgisayarin kapanma/uyanma aninin parcasi mi: 10 Mbps'e arka arkaya olaylarla bagli."""
    for step in (1, -1):
        j = i
        while 0 <= j + step < len(events):
            gap = abs(events[j + step]["t"] - events[j]["t"])
            j += step
            if events[j]["up"] and events[j]["speed"] == 10:
                # geriye giderken 10 Mbps saatlerce surmus olabilir; onemli olan hemen ardindan gelen kopma
                return True
            if gap >= SHORT_UP:
                break
    return False


def summarize(events: list[dict], now: float) -> dict:
    """best: kurulan en yuksek hiz, best_held: o hizda en uzun kalinan sure (sn), drops: tutunamayan baglanti sayisi."""
    best = held = drops = 0
    for i, e in enumerate(events):
        if not e["up"] or not e["speed"]:
            continue
        ended = i + 1 < len(events)
        secs = int((events[i + 1]["t"] if ended else now) - e["t"])
        if e["speed"] > best:
            best, held = e["speed"], secs
        elif e["speed"] == best:
            held = max(held, secs)
        if ended and secs < SHORT_UP and e["speed"] > 10 and not _power_change(events, i):
            drops += 1
    return {"best": best or None, "best_held": held, "drops": drops, "last": events[::-1][:6]}


def verdict(i: dict) -> str:
    if i["link"] is False:
        return "no_cable"
    if not i["speed"] or not i["supported"]:
        return "unknown"
    if i["speed"] == 10 and i["supported"] > 10:
        return "asleep"
    if i["speed"] >= 1000:
        return "ok"
    if i["speed"] >= i["supported"]:
        return "card_limit"
    if i["partner"] is None:
        return "below"
    return "partner_low" if i["partner"] < i["supported"] else "below_both"


def register(app, core) -> None:
    import features as F

    async def events() -> dict | None:
        """None: gunluk okunamadi. `-k` kullanilmaz (yalnizca son acilisi gosterir); `-q` izin uyarisini gizler."""
        rc, out = await F.sh("journalctl", "_TRANSPORT=kernel", "-g", "Link is (up|down)", "--case-sensitive=false",
                             "--since", f"{DAYS} days ago", "-o", "short-unix", "--no-pager", timeout=15)
        if re.search(r"insufficient permissions|not seeing messages", out):
            return None
        if rc != 0 and out.strip() and "No entries" not in out:
            return None
        return parse_link_events(out)

    async def api_link(request):
        nics = [n["name"] for n in read_net() if n["kind"] == "ethernet"]
        log = await events() if nics else {}
        links = []
        for name in nics:
            _, out = await F.sh("ethtool", name, timeout=8)
            info = parse_ethtool(out)
            links.append({"name": name, **info, "verdict": verdict(info),
                          "history": None if log is None else summarize(log.get(name, []), time.time())})
        return web.json_response({"links": links, "days": DAYS})

    app.router.add_get("/api/network/link", api_link)
