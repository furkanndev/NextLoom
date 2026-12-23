"""NextLoom - herkese acik durum sayfasi (/status): secilen izleme kontrolleri ve servisler.

Varsayilan kapali. Acikken /api/status-page oturumsuz okunur; yalnizca ad, durum ve calisma orani verir
(IP, hedef, surum yok). Servislerin gecmisi icin her dakika konteyner durumu ayri bir kesinti kaydina yazilir.
"""
import asyncio
import json
import time

from aiohttp import web

import features as F
from weekly import OutageLog

KINDS = ("monitor", "service")
MAX_ITEMS = 30
TITLE_MAX = 60
CACHE_SECS = 15
SAMPLE_EVERY = 60
DAY = 86400


def clean_text(s, limit: int) -> str:
    return "".join(ch for ch in str(s or "") if ch.isprintable()).strip()[:limit]


def uptime_pct(outages: list, mid: str, since: float, now: float, tracked_from: float) -> float | None:
    """[max(since, tracked_from), now] araliginda kesinti disinda gecen surenin yuzdesi; olcum yoksa None."""
    start = max(since, tracked_from)
    if now - start < 60:
        return None
    down = 0.0
    for x in outages:
        if x.get("id") != mid:
            continue
        a = max(start, x["start"])
        b = min(now, now if x["end"] is None else x["end"])
        down += max(0.0, b - a)
    return round(max(0.0, 100 * (1 - down / (now - start))), 2)


def norm_items(raw, old: list) -> list | None:
    """Ayardan gelen secimi dogrular; eski ogelerin eklenme zamani korunur. Gecersizse None."""
    if not isinstance(raw, list) or len(raw) > MAX_ITEMS:
        return None
    prev = {(x["kind"], x["id"]): x.get("added") for x in old}
    out, seen = [], set()
    now = int(time.time())
    for x in raw:
        if not isinstance(x, dict) or x.get("kind") not in KINDS or not isinstance(x.get("id"), str):
            return None
        key = (x["kind"], x["id"][:128])
        if not key[1] or key in seen:
            continue
        seen.add(key)
        out.append({"kind": key[0], "id": key[1], "added": prev.get(key) or now})
    return out


def build_public(cfg: dict, monitors: list, ps: list, labels: dict, mon_out: list, svc_out: list, now: float) -> dict:
    mons = {m.get("id"): m for m in monitors}
    by = {c.get("Names"): c for c in ps}
    items = []
    for it in cfg.get("items", []):
        added = it["added"] if isinstance(it.get("added"), (int, float)) else now
        if it["kind"] == "monitor":
            m = mons.get(it["id"])
            if not m:
                continue          # silinmis kontrol sayfada gosterilmez
            state = "maintenance" if m.get("paused") else ("unknown" if m.get("ok") is None else ("up" if m["ok"] else "down"))
            name, log, key = m.get("name") or it["id"], mon_out, it["id"]
        else:
            c = by.get(it["id"])
            state = "up" if c and c.get("State") == "running" else "down"
            name, log, key = labels.get(it["id"]) or it["id"], svc_out, "svc:" + it["id"]
        items.append({"name": clean_text(name, 80), "kind": it["kind"], "state": state,
                      "up24": uptime_pct(log, key, now - DAY, now, added), "up7": uptime_pct(log, key, now - 7 * DAY, now, added)})
    down = sum(1 for x in items if x["state"] == "down")
    return {"title": cfg.get("title") or "Durum", "updated": int(now), "items": items,
            "overall": "unknown" if not items else ("down" if down else "up"), "down": down}


def register(app, core):
    r = app.router
    cfg_file = core.DATA / "statuspage.json"
    svc_log = OutageLog(lambda: core.DATA / "status_outages.json")
    cache = {"at": 0.0, "body": None}

    def load() -> dict:
        d = F.read_json(cfg_file, {})
        if not isinstance(d, dict):
            d = {}
        items = d.get("items") if isinstance(d.get("items"), list) else []
        items = [x for x in items if isinstance(x, dict) and x.get("kind") in KINDS and isinstance(x.get("id"), str)]
        return {"enabled": bool(d.get("enabled")), "title": clean_text(d.get("title"), TITLE_MAX), "items": items}

    def labels() -> dict:
        return {k: v.get("label") for k, v in core.SERVICES.items()}

    async def sample():
        cfg = load()
        svcs = [x["id"] for x in cfg["items"] if x["kind"] == "service"]
        if not cfg["enabled"] or not svcs:
            return
        ps = await core.docker_ps()
        by = {c.get("Names"): c for c in ps}
        t = int(time.time())
        for sid in svcs:
            c = by.get(sid)
            svc_log.note("svc:" + sid, labels().get(sid) or sid, bool(c and c.get("State") == "running"), t)

    async def api_public(request):
        cfg = load()
        if not cfg["enabled"]:
            return web.json_response({"error": "off"}, status=404)
        now = time.time()
        if cache["body"] is None or now - cache["at"] > CACHE_SECS:
            mons = core.MONITORS.snapshot() if hasattr(core, "MONITORS") else []
            mon_out = core.MONITORS.outages.items if hasattr(core, "MONITORS") else []
            ps = await core.docker_ps()
            cache["body"] = build_public(cfg, mons, ps, labels(), mon_out, svc_log.items, now)
            cache["at"] = now
        return web.json_response(cache["body"])

    async def api_settings_get(request):
        cfg = load()
        mons = core.MONITORS.snapshot() if hasattr(core, "MONITORS") else []
        ps = await core.docker_ps()
        lab = labels()
        return web.json_response({**cfg, "available": {
            "monitor": [{"id": m["id"], "name": m.get("name") or m["id"]} for m in mons if m.get("id")],
            "service": [{"id": c["Names"], "name": lab.get(c["Names"]) or c["Names"]} for c in ps if c.get("Names")]}})

    async def api_settings_set(request):
        try:
            b = await request.json()
        except ValueError:
            return F.bad("Geçersiz istek.")
        if not isinstance(b, dict):
            return F.bad("Geçersiz istek.")
        old = load()
        items = norm_items(b.get("items", []), old["items"])
        if items is None:
            return F.bad(f"Geçersiz seçim (en fazla {MAX_ITEMS} öğe).")
        await F.reauth(core, request, str(b.get("password", "")))
        cfg = {"enabled": bool(b.get("enabled")), "title": clean_text(b.get("title"), TITLE_MAX), "items": items}
        keep = {x["id"] for x in items if x["kind"] == "service"} if cfg["enabled"] else set()
        t = int(time.time())
        for x in old["items"]:          # artik olculmeyen serviste acik kalan kesinti, kapali sure boyunca uzamasin
            if x["kind"] == "service" and x["id"] not in keep:
                svc_log.close("svc:" + x["id"], t)
        F.write_json(cfg_file, cfg)
        cache["body"] = None
        core.audit(request, "durum_sayfasi.kaydet", f"{'açık' if cfg['enabled'] else 'kapalı'}, {len(items)} öğe")
        return web.json_response({"ok": True, **cfg})

    async def page(request):
        return web.FileResponse(core.WEB / "status.html", headers={"Cache-Control": "no-cache"})

    r.add_get("/status", page)
    r.add_get("/api/status-page", api_public)
    r.add_get("/api/status-page/settings", api_settings_get)
    r.add_post("/api/status-page/settings", api_settings_set)

    async def loop_ctx(app_):
        async def loop():
            while True:
                await asyncio.sleep(SAMPLE_EVERY)
                try:
                    await sample()
                except Exception:  # noqa: BLE001  (docker yanit vermedi: bir sonraki turda yeniden)
                    pass
        t = asyncio.create_task(loop())
        yield
        t.cancel()

    app.cleanup_ctx.append(loop_ctx)
