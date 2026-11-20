"""Homelab Panel - baska sunuculardaki panellerin listesi ve durum yoklamasi.
Her sunucu kendi panelini calistirir; burada yalnizca adres defteri tutulur ve /api/ping ile erisilebilirlik olculur.
Baska panelin parolasi veya oturumu burada SAKLANMAZ; 'Ac' dugmesi o panelin kendi giris sayfasini acar."""
import asyncio
import ipaddress
import json
import secrets
import socket
import ssl
import time
from pathlib import Path
from urllib.parse import urlparse

from aiohttp import ClientSession, ClientTimeout, TCPConnector, web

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

    async def probe(session: ClientSession, item: dict) -> dict:
        res = {**item, "ok": False, "ms": None}
        host = urlparse(item["url"]).hostname
        loop = asyncio.get_running_loop()
        if not await loop.run_in_executor(None, _private_host, host):
            res["error"] = "Adres özel ağda değil"
            return res
        t = time.perf_counter()
        try:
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
        ctx.verify_mode = ssl.CERT_NONE   # panel Caddy'nin ozel CA'siyle imzali; yalnizca /api/ping (govdesiz) yoklanir
        async with ClientSession(timeout=ClientTimeout(total=4), connector=TCPConnector(ssl=ctx)) as s:
            probed = await asyncio.gather(*[probe(s, i) for i in items])
        return web.json_response({"servers": probed})

    async def api_add(request):
        b = await request.json()
        name = str(b.get("name", "")).strip()[:40]
        url = normalize(str(b.get("url", "")))
        if not name or not url:
            return F.bad("Ad ve geçerli bir adres girin (örn. https://192.168.1.20:18000).")
        host = urlparse(url).hostname
        if not await asyncio.get_running_loop().run_in_executor(None, _private_host, host):
            return F.bad("Yalnızca ev ağı, Tailscale veya yerel ağ adresleri eklenebilir.")
        items = load()
        if len(items) >= MAX_SERVERS or any(i["url"] == url for i in items):
            return F.bad("Bu adres zaten ekli ya da liste dolu.")
        items.append({"id": secrets.token_hex(4), "name": name, "url": url})
        save(items)
        core.audit(request, "sunucu.ekle", f"{name} {url}")
        return web.json_response({"ok": True})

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
    r.add_post("/api/servers/delete", api_del)
