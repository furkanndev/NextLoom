"""NextLoom - uyari esikleri ve bildirimler (ntfy, Telegram, genel webhook)."""
import asyncio
import datetime as dt
import ipaddress
import json
import re
import socket
import time
from pathlib import Path
from urllib.parse import urlparse

try:
    from aiohttp import ClientSession, ClientTimeout, TCPConnector, web
except ImportError:  # Windows test ortaminda aiohttp olmayabilir
    ClientSession = ClientTimeout = TCPConnector = web = None  # type: ignore[assignment]

DEFAULTS = {
    "disk_warn": 80, "disk_bad": 90, "temp_warn": 75, "temp_bad": 85, "mem_warn": 92,
    "bb_cpu_on": 85, "bb_io_on": 25, "bb_mem_avail_on": 8, "bb_start_after": 120, "bb_keep_days": 30,
}
RANGES = {
    "disk_warn": (50, 99), "disk_bad": (51, 100), "temp_warn": (40, 110), "temp_bad": (41, 120), "mem_warn": (50, 100),
    "bb_cpu_on": (50, 99), "bb_io_on": (15, 95), "bb_mem_avail_on": (2, 40), "bb_start_after": (30, 600), "bb_keep_days": (7, 90),
}
KINDS = ("", "ntfy", "telegram", "webhook")
COOLDOWN = 6 * 3600
_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def in_quiet_hours(cfg: dict, now: dt.datetime | None = None) -> bool:
    """Return True if quiet hours are enabled and current local time falls inside [start, end)."""
    if not cfg.get("quiet_enabled"):
        return False
    s = str(cfg.get("quiet_start") or "23:00")
    e = str(cfg.get("quiet_end") or "08:00")
    ms, me = _HHMM_RE.match(s), _HHMM_RE.match(e)
    if not ms or not me:
        return False
    cur_m = (now or dt.datetime.now()).hour * 60 + (now or dt.datetime.now()).minute
    sm = int(ms.group(1)) * 60 + int(ms.group(2))
    em = int(me.group(1)) * 60 + int(me.group(2))
    if sm == em:
        return False
    if sm < em:
        return sm <= cur_m < em
    return cur_m >= sm or cur_m < em


def _safe_url(url: str) -> bool:
    """Bildirim adresi http(s) olmali; loopback ve link-local (bulut meta veri) adreslerine gonderim engellenir."""
    try:
        u = urlparse(url)
        if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
            return False
        for info in socket.getaddrinfo(u.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast:
                return False
        return True
    except (OSError, ValueError):
        return False


def _lan_target(url: str) -> bool:
    """Ev agindaki (ozel adresli) kendi ntfy/webhook sunucusu Caddy'nin ozel CA'siyle imzalidir; yalnizca bu durumda sertifika dogrulamasi atlanir."""
    try:
        return all(ipaddress.ip_address(i[4][0]).is_private for i in socket.getaddrinfo(urlparse(url).hostname, None))
    except (OSError, ValueError):
        return False


def register(app, core):
    import features as F

    r = app.router
    DATA = core.DATA
    sent: dict[str, float] = {}

    def load() -> dict:
        try:
            return json.loads((DATA / "settings.json").read_text())
        except (OSError, ValueError):
            return {}

    def save(d: dict) -> None:
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = DATA / "settings.json.tmp"
        tmp.write_text(json.dumps(d))
        tmp.chmod(0o600)   # Telegram token'i icerebilir
        tmp.replace(DATA / "settings.json")

    def thresholds() -> dict:
        t = {**DEFAULTS, **load().get("thresholds", {})}
        return t

    core.thresholds = thresholds

    async def send(cfg: dict, title: str, text: str) -> tuple[bool, str]:
        kind = cfg.get("kind", "")
        if not kind:
            return False, "Bildirim kanalı seçilmedi."
        try:
            lan = kind in ("ntfy", "webhook") and _lan_target(cfg.get("url", ""))
            async with ClientSession(timeout=ClientTimeout(total=10), connector=TCPConnector(ssl=False) if lan else None) as s:
                if kind == "ntfy":
                    if not _safe_url(cfg.get("url", "")):
                        return False, "Adres geçersiz."
                    async with s.post(cfg["url"], data=text.encode(), headers={"Title": title.encode("ascii", "replace").decode()}) as resp:
                        return resp.status < 300, f"HTTP {resp.status}"
                if kind == "telegram":
                    tok, chat = cfg.get("token", ""), cfg.get("chat", "")
                    if not tok or not chat:
                        return False, "Token ve sohbet kimliği gerekli."
                    async with s.post(f"https://api.telegram.org/bot{tok}/sendMessage", json={"chat_id": chat, "text": f"{title}\n{text}"}) as resp:
                        return resp.status < 300, f"HTTP {resp.status}"
                if kind == "webhook":
                    if not _safe_url(cfg.get("url", "")):
                        return False, "Adres geçersiz."
                    async with s.post(cfg["url"], json={"title": title, "text": text}) as resp:
                        return resp.status < 300, f"HTTP {resp.status}"
        except Exception as e:  # noqa: BLE001
            return False, type(e).__name__
        return False, "Bilinmeyen kanal."

    async def notify_loop(app_):
        async def loop():
            await asyncio.sleep(90)
            while True:
                try:
                    cfg = load().get("notify") or {}
                    if cfg.get("kind"):
                        alerts = await core.compute_alerts()
                        quiet = in_quiet_hours(cfg)
                        now = time.time()
                        keys = set()
                        for a in alerts:
                            k = a["title"]
                            keys.add(k)
                            if quiet and a.get("level") != "bad":
                                continue
                            if now - sent.get(k, 0) > COOLDOWN:
                                ok, _ = await send(cfg, f"{core.socket.gethostname()}: {a['title']}", a["detail"] or a["title"])
                                if ok:
                                    sent[k] = now
                        for k in list(sent):
                            if k not in keys:
                                sent.pop(k)   # sorun gecti; tekrar olursa yeniden bildirilir
                except Exception as e:  # noqa: BLE001
                    core.audit_sys("bildirim.hata", type(e).__name__)
                await asyncio.sleep(120)

        t = asyncio.create_task(loop())
        yield
        t.cancel()

    app.cleanup_ctx.append(notify_loop)

    async def api_get(request):
        d = load()
        n = d.get("notify") or {}
        return web.json_response({
            "thresholds": thresholds(),
            "kind": n.get("kind", ""),
            "url": n.get("url", ""),
            "chat": n.get("chat", ""),
            "token_set": bool(n.get("token")),
            "bot_enabled": bool(n.get("bot_enabled", False)),
            "quiet_enabled": bool(n.get("quiet_enabled", False)),
            "quiet_start": n.get("quiet_start", "23:00"),
            "quiet_end": n.get("quiet_end", "08:00"),
            "notify_login": bool(n.get("notify_login", False)),
            "weekly_enabled": bool(n.get("weekly_enabled", False)),
            "weekly_day": int(n.get("weekly_day", 6)),
            "weekly_hour": int(n.get("weekly_hour", 20)),
        })

    async def api_set(request):
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        d = load()
        th = {}
        for k, (lo, hi) in RANGES.items():
            try:
                v = int(b.get("thresholds", {}).get(k, DEFAULTS[k]))
            except (TypeError, ValueError):
                return F.bad("Eşik değerleri sayı olmalı.")
            if not lo <= v <= hi:
                return F.bad(f"{k}: {lo} ile {hi} arasında olmalı.")
            th[k] = v
        if th["disk_warn"] >= th["disk_bad"] or th["temp_warn"] >= th["temp_bad"]:
            return F.bad("Uyarı eşiği kritik eşikten küçük olmalı.")
        kind = b.get("kind", "")
        if kind not in KINDS:
            return F.bad("Geçersiz kanal.")
        qs = str(b.get("quiet_start") or "23:00").strip()
        qe = str(b.get("quiet_end") or "08:00").strip()
        if not _HHMM_RE.match(qs) or not _HHMM_RE.match(qe):
            return F.bad("Sessiz saat biçimi SS:DD olmalı (örn. 23:00).")
        try:
            wday = int(b.get("weekly_day", 6))
            whour = int(b.get("weekly_hour", 20))
        except (TypeError, ValueError):
            return F.bad("Haftalık özet gün/saati geçersiz.")
        if not 0 <= wday <= 6 or not 0 <= whour <= 23:
            return F.bad("Haftalık özet günü 0-6, saati 0-23 arasında olmalı.")
        old = d.get("notify") or {}
        n = {
            "kind": kind,
            "url": str(b.get("url", ""))[:300],
            "chat": str(b.get("chat", ""))[:60],
            "token": str(b.get("token", "")).strip()[:200] or old.get("token", ""),
            "bot_enabled": bool(b.get("bot_enabled", False)),
            "quiet_enabled": bool(b.get("quiet_enabled", False)),
            "quiet_start": qs,
            "quiet_end": qe,
            "notify_login": bool(b.get("notify_login", False)),
            "weekly_enabled": bool(b.get("weekly_enabled", False)),
            "weekly_day": wday,
            "weekly_hour": whour,
        }
        if kind in ("ntfy", "webhook") and not _safe_url(n["url"]):
            return F.bad("Adres http(s):// ile başlamalı ve geçerli olmalı.")
        d["thresholds"], d["notify"] = th, n
        save(d)
        core.audit(request, "ayar.bildirim", kind or "kapalı")
        return web.json_response({"ok": True})

    async def notify_send(title: str, text: str, urgent: bool = False) -> bool:
        """Diger modullerin (otomatik guncelleme ...) bildirim gondermesi; kanal secili degilse sessizce gecer."""
        cfg = load().get("notify") or {}
        if not cfg.get("kind"):
            return False
        if not urgent and in_quiet_hours(cfg):
            return False
        ok, info = await send(cfg, f"{core.socket.gethostname()}: {title}", text)
        if not ok:
            core.audit_sys("bildirim.hata", info)
        return ok

    core.notify_send = notify_send

    async def api_test(request):
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        ok, info = await send(load().get("notify") or {}, "NextLoom", "Test bildirimi: kanal çalışıyor.")
        return web.json_response({"ok": ok, "info": info})

    r.add_get("/api/settings/notify", api_get)
    r.add_post("/api/settings/notify", api_set)
    r.add_post("/api/settings/notify/test", api_test)
