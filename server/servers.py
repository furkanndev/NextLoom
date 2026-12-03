"""NextLoom - baska sunuculardaki panellerin listesi ve durum yoklamasi.
Her sunucu kendi panelini calistirir; burada yalnizca adres defteri tutulur ve /api/ping ile erisilebilirlik olculur.
Baska panelin parolasi veya oturumu burada SAKLANMAZ; 'Ac' dugmesi o panelin kendi giris sayfasini acar."""
import asyncio
import hmac
import ipaddress
import json
import os
import secrets
import socket
import ssl
import time
from pathlib import Path
from urllib.parse import urlparse

try:
    from aiohttp import ClientSession, ClientTimeout, TCPConnector, web
except ImportError:
    ClientSession = ClientTimeout = TCPConnector = web = None  # type: ignore[assignment]

import features as F

MAX_SERVERS = 20


def _private_host(host: str) -> bool:
    """Yalnizca ozel/ev agi, Tailscale (CGNAT) ve link-local adreslere yoklama yapilir; loopback ve internet adresleri reddedilir."""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        cgnat = ip in ipaddress.ip_network("100.64.0.0/10")
        if ip.is_loopback or ip.is_unspecified or ip.is_multicast:
            return False
        if not (ip.is_private or ip.is_link_local or cgnat):
            return False
    return True


def normalize(url: str) -> str | None:
    try:
        u = urlparse(url.strip())
    except ValueError:
        return None
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password or u.path not in ("", "/"):
        return None
    try:
        port = u.port
    except ValueError:
        return None
    return f"{u.scheme}://{u.hostname}" + (f":{port}" if port else "")


def register(app, core):
    r = app.router
    DATA = core.DATA

    def load() -> list:
        try:
            return json.loads((DATA / "servers.json").read_text())
        except (OSError, ValueError):
            return []

    def save(items: list) -> None:
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = DATA / "servers.json.tmp"
        tmp.write_text(json.dumps(items, ensure_ascii=False))
        tmp.chmod(0o600)
        tmp.replace(DATA / "servers.json")

    status_token_file = DATA / "status_token.txt"

    def get_my_status_token() -> str:
        try:
            t = status_token_file.read_text(encoding="utf-8").strip()
            if len(t) >= 16:
                return t
        except OSError:
            pass
        DATA.mkdir(parents=True, exist_ok=True)
        t = secrets.token_urlsafe(24)
        tmp = status_token_file.with_suffix(".tmp")
        tmp.write_text(t, encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(status_token_file)
        return t

    async def probe(session: ClientSession, item: dict) -> dict:
        tok = item.get("token") or ""
        res = {k: v for k, v in item.items() if k != "token"}
        res.update({"ok": False, "ms": None, "has_token": bool(tok), "summary": None})
        host = urlparse(item["url"]).hostname
        loop = asyncio.get_running_loop()
        if not await loop.run_in_executor(None, _private_host, host):
            res["error"] = "Adres özel ağda değil"
            return res
        t = time.perf_counter()
        try:
            if tok:
                async with session.get(item["url"] + "/api/status-summary", headers={"Authorization": "Bearer " + tok}, allow_redirects=False) as resp:
                    res["ms"] = round((time.perf_counter() - t) * 1000)
                    if resp.status == 200:
                        res["ok"] = True
                        res["summary"] = await resp.json(content_type=None)
                        return res
                    if resp.status == 401:
                        res["ok"] = True
                        res["error"] = "Durum anahtarı geçersiz"
                        return res
            async with session.get(item["url"] + "/api/ping", allow_redirects=False) as resp:
                res["ok"] = resp.status == 200
                res["ms"] = round((time.perf_counter() - t) * 1000)
        except Exception:  # noqa: BLE001
            res["error"] = "Yanıt yok"
        return res

    async def api_servers(request):
        items = load()
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE   # panel Caddy'nin ozel CA'siyle imzali; yalnizca ozel ag yoklanir
        async with ClientSession(timeout=ClientTimeout(total=4), connector=TCPConnector(ssl=ctx)) as s:
            probed = await asyncio.gather(*[probe(s, i) for i in items])
        return web.json_response({"servers": probed})

    async def api_add(request):
        b = await request.json()
        name = str(b.get("name", "")).strip()[:40]
        url = normalize(str(b.get("url", "")))
        tok = str(b.get("token") or "").strip()[:120]
        if not name or not url:
            return F.bad("Ad ve geçerli bir adres girin (örn. https://192.168.1.20:18000).")
        host = urlparse(url).hostname
        if not await asyncio.get_running_loop().run_in_executor(None, _private_host, host):
            return F.bad("Yalnızca ev ağı, Tailscale veya yerel ağ adresleri eklenebilir.")
        items = load()
        if len(items) >= MAX_SERVERS or any(i["url"] == url for i in items):
            return F.bad("Bu adres zaten ekli ya da liste dolu.")
        rec = {"id": secrets.token_hex(4), "name": name, "url": url}
        if tok:
            rec["token"] = tok
        items.append(rec)
        save(items)
        core.audit(request, "sunucu.ekle", f"{name} {url}")
        return web.json_response({"ok": True})

    async def api_set_token(request):
        b = await request.json()
        sid = str(b.get("id") or "")
        tok = str(b.get("token") or "").strip()[:120]
        items = load()
        found = next((i for i in items if i["id"] == sid), None)
        if not found:
            return F.bad("Bulunamadı.", 404)
        if tok:
            found["token"] = tok
        else:
            found.pop("token", None)
        save(items)
        core.audit(request, "sunucu.anahtar", found.get("name", sid))
        return web.json_response({"ok": True})

    async def api_my_token(request):
        return web.json_response({"token": get_my_status_token()})

    async def api_my_token_rotate(request):
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        DATA.mkdir(parents=True, exist_ok=True)
        t = secrets.token_urlsafe(24)
        tmp = status_token_file.with_suffix(".tmp")
        tmp.write_text(t, encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(status_token_file)
        core.audit(request, "ayar.durum_anahtari_yenile")
        return web.json_response({"ok": True, "token": t})

    async def api_status_summary(request):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return web.json_response({"error": "auth"}, status=401)
        got = auth[7:].strip()
        want = get_my_status_token()
        if not hmac.compare_digest(got, want):
            return web.json_response({"error": "auth"}, status=401)
        m = core.METRICS.latest or {}
        ps, _ = await core.docker_state()
        alerts = await core.compute_alerts() if hasattr(core, "compute_alerts") else []
        mem_pct = round(100 * m["mem_used"] / m["mem_total"], 1) if m.get("mem_total") else None
        disk_pct = round(100 * m["disk_used"] / m["disk_total"], 1) if m.get("disk_total") else None
        return web.json_response({
            "hostname": core.socket.gethostname(),
            "version": core.VERSION,
            "cpu": m.get("cpu"),
            "mem_pct": mem_pct,
            "disk_pct": disk_pct,
            "temp": m.get("temp"),
            "uptime": m.get("uptime"),
            "alerts_count": len(alerts),
            "containers_running": sum(1 for c in ps if c.get("State") == "running"),
            "containers_total": len(ps),
        })

    async def api_del(request):
        b = await request.json()
        items = load()
        keep = [i for i in items if i["id"] != b.get("id")]
        if len(keep) == len(items):
            return F.bad("Bulunamadı.", 404)
        save(keep)
        core.audit(request, "sunucu.sil", str(b.get("id")))
        return web.json_response({"ok": True})

    r.add_get("/api/servers", api_servers)
    r.add_post("/api/servers/add", api_add)
    r.add_post("/api/servers/token", api_set_token)
    r.add_get("/api/servers/my-token", api_my_token)
    r.add_post("/api/servers/my-token/rotate", api_my_token_rotate)
    r.add_get("/api/status-summary", api_status_summary)
    r.add_post("/api/servers/delete", api_del)
