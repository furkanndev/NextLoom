"""NextLoom - Homepage'den ice aktarma: services.yaml icindeki adresler Calisma Durumu izlemesi olur.

Yalnizca dosya bicimi okunur (Homepage'in kodu kullanilmaz). Tam bir YAML okuyucu degildir: Homepage'in
"- Grup: / - Servis: / href: ..." duzenini satir satir cozer, digerlerini yok sayar. Hicbir sey
calistirilmaz; sablon degiskeni ({{HOMEPAGE_VAR_...}}) iceren adresler atlanir.
"""
import asyncio
import re
import time

try:
    from aiohttp import web
except ImportError:  # Windows test ortami
    web = None  # type: ignore[assignment]

ITEM_RE = re.compile(r"^(\s*)-\s+(.+?):\s*$")
PROP_RE = re.compile(r"^(\s*)([A-Za-z][A-Za-z0-9_]*):\s*(.*?)\s*$")
URL_RE = re.compile(r"^https?://[^\s{}<>\"']{1,190}$")
MAX_TEXT = 200_000
MAX_MONITORS = 30


def _val(v: str) -> str:
    v = v.split(" #", 1)[0].strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        v = v[1:-1]
    return v.strip()


def parse(text: str) -> list[dict]:
    """[{group, name, url, description}] — url: siteMonitor varsa o, yoksa href."""
    stack: list[tuple[int, dict]] = []   # (girinti, ogeler)
    items: list[dict] = []
    for raw in text.splitlines()[:5000]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        line = raw.replace("\t", "    ")
        m = ITEM_RE.match(line)
        if m:
            ind = len(m.group(1))
            while stack and stack[-1][0] >= ind:
                stack.pop()
            node = {"name": _val(m.group(2)), "props": {}, "indent": ind, "parent": stack[-1][1] if stack else None}
            stack.append((ind, node))
            items.append(node)
            continue
        m = PROP_RE.match(line)
        if m and stack:
            ind = len(m.group(1))
            node = next((n for i, n in reversed(stack) if i < ind), None)
            if node is not None and m.group(3):
                node["props"].setdefault(m.group(2), _val(m.group(3)))
    out = []
    for n in items:
        p = n["props"]
        url = p.get("siteMonitor") or p.get("href") or ""
        if not url:
            continue
        grp = n["parent"]["name"] if n["parent"] else ""
        out.append({"group": grp[:40], "name": n["name"][:40], "url": url, "description": p.get("description", "")[:120],
                    "ok": bool(URL_RE.match(url))})
    return out


def register(app, core):
    import features as F

    async def api_import(request):
        b = await request.json()
        text = b.get("text", "")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
            return F.bad("services.yaml içeriğini yapıştırın (en çok 200 KB).")
        found = parse(text)
        mon = getattr(core, "MONITORS", None)
        if mon is None:
            return F.bad("İzleme modülü hazır değil.", 503)
        have = {m.get("target") for m in mon.items}
        for x in found:
            x["exists"] = x["url"] in have
        if not b.get("apply"):
            return web.json_response({"ok": True, "items": found, "room": max(0, MAX_MONITORS - len(mon.items))})
        pick = b.get("pick")
        if not isinstance(pick, list) or not all(isinstance(i, int) for i in pick):
            return F.bad("Seçim geçersiz.")
        added = []
        for i in pick:
            if not 0 <= i < len(found):
                continue
            x = found[i]
            if not x["ok"] or x["url"] in have:
                continue
            if len(mon.items) >= MAX_MONITORS:
                break
            mid = "m" + str(int(time.time() * 1000)) + str(len(added))
            mon.items.append({"id": mid, "name": x["name"] or x["url"][:40], "type": "http", "target": x["url"]})
            have.add(x["url"])
            added.append(x["name"])
        if added:
            mon.save()
            asyncio.create_task(mon.run_all())
            core.audit(request, "izleme.ice_aktar", f"Homepage: {len(added)} izleme")
        return web.json_response({"ok": True, "added": len(added), "full": len(mon.items) >= MAX_MONITORS})

    app.router.add_post("/api/monitors/import-homepage", api_import)
