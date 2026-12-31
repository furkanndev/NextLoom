"""NextLoom - MCP sunucusu (salt okunur): yapay zeka araclari sunucunun durumunu sorgulayabilir.

Model Context Protocol, Streamable HTTP tasimasi: POST /api/mcp (JSON-RPC 2.0). Varsayilan kapali; acilinca
ayri bir anahtar uretilir (mcp_token.txt, 0600) ve istek `Authorization: Bearer <anahtar>` ister. Araclarin
hepsi okur; hicbiri servis durdurmaz, dosya okumaz ya da ayar degistirmez.
"""
import hmac
import json
import os
import secrets
import time

try:
    from aiohttp import web
except ImportError:  # Windows test ortami
    web = None  # type: ignore[assignment]

PROTOCOL = "2025-06-18"
KNOWN_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18")
ACTIONS = ("enable", "disable", "rotate")


def _schema(props: dict | None = None) -> dict:
    return {"type": "object", "properties": props or {}, "additionalProperties": False}


TOOLS = [
    {"name": "get_status", "description": "Server health right now: CPU, memory, disk, temperature, network, uptime, "
     "container counts, pending updates, last backup result and alert count.", "inputSchema": _schema()},
    {"name": "list_services", "description": "All Docker containers on the server with their state, image and status text.",
     "inputSchema": _schema()},
    {"name": "get_alerts", "description": "Current problems the panel shows (disk full, service down, old backup...) "
     "with step-by-step fix suggestions.", "inputSchema": _schema()},
    {"name": "list_monitors", "description": "Uptime checks (ping/http/tcp/dns): target, up or down, latency and uptime percent.",
     "inputSchema": _schema()},
    {"name": "recent_activity", "description": "Most recent entries of the panel's activity log (who did what, when).",
     "inputSchema": _schema({"limit": {"type": "integer", "minimum": 1, "maximum": 100, "description": "How many entries (default 20)."}})},
    {"name": "recent_changes", "description": "What changed on the server itself (not only via the panel): containers added, removed "
     "or given a new image, listening ports, firewall rules, boot services, packages and users. Newest first.",
     "inputSchema": _schema({"days": {"type": "integer", "minimum": 1, "maximum": 90, "description": "How many days back (default 7)."}})},
]
TOOL_NAMES = {t["name"] for t in TOOLS}


def rpc_error(rid, code: int, msg: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": msg}}


def rpc_result(rid, result) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "result": result}


async def handle(msg, tools: dict):
    """Tek JSON-RPC mesaji. Bildirim (id yok) icin None doner. tools: ad -> async fn(args) -> veri."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return rpc_error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid Request")
    rid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
    if "id" not in msg:
        return None   # notifications/initialized vb.
    if method == "initialize":
        want = params.get("protocolVersion") if isinstance(params, dict) else None
        return rpc_result(rid, {"protocolVersion": want if want in KNOWN_PROTOCOLS else PROTOCOL,
                                "capabilities": {"tools": {"listChanged": False}},
                                "serverInfo": {"name": "nextloom", "title": "NextLoom (read-only)", "version": "1"},
                                "instructions": "Read-only view of a home server managed by NextLoom. No tool changes anything."})
    if method == "ping":
        return rpc_result(rid, {})
    if method == "tools/list":
        return rpc_result(rid, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name") if isinstance(params, dict) else None
        if name not in TOOL_NAMES:
            return rpc_error(rid, -32602, f"Unknown tool: {name}")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return rpc_error(rid, -32602, "arguments must be an object")
        try:
            data = await tools[name](args)
        except Exception as e:  # noqa: BLE001
            return rpc_result(rid, {"content": [{"type": "text", "text": f"Error: {type(e).__name__}"}], "isError": True})
        return rpc_result(rid, {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, default=str)}],
                                "isError": False})
    return rpc_error(rid, -32601, f"Method not found: {method}")


def register(app, core):
    import export
    import features as F

    r = app.router
    tok_file = core.DATA / "mcp_token.txt"

    def token() -> str | None:
        try:
            t = tok_file.read_text(encoding="utf-8").strip()
            return t if len(t) >= 32 else None
        except OSError:
            return None

    def new_token() -> str:
        core.DATA.mkdir(parents=True, exist_ok=True)
        t = secrets.token_urlsafe(32)
        tmp = tok_file.with_suffix(".tmp")
        tmp.write_text(t, encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(tok_file)
        return t

    async def t_status(_):
        raw = await core.export_raw() if hasattr(core, "export_raw") else {}
        return export.snapshot(raw)

    async def t_services(_):
        return [{"name": c.get("Names"), "state": c.get("State"), "image": c.get("Image"), "status": c.get("Status")}
                for c in await core.docker_ps()]

    async def t_alerts(_):
        out = []
        for a in await core.compute_alerts():
            out.append({"level": a.get("level"), "title": a.get("title"), "detail": a.get("detail"),
                        "how_to_fix": [s.get("en") for s in (a.get("fix") or [])],
                        **({"probably_caused": [{"title": c.get("title"), "detail": c.get("detail")} for c in a["caused"]]} if a.get("caused") else {})})
        return out

    async def t_monitors(_):
        if not hasattr(core, "MONITORS"):
            return []
        return [{k: m.get(k) for k in ("name", "type", "target", "ok", "ms", "uptime", "paused")} for m in core.MONITORS.snapshot()]

    async def t_changes(args):
        import changes
        try:
            days = max(1, min(90, int(args.get("days", 7))))
        except (TypeError, ValueError):
            days = 7
        st = getattr(core, "CHANGES", None)
        if st is None:
            return []
        out = []
        for e in reversed(st.events(time.time() - days * 86400)):
            if e.get("cat") == "baseline":
                continue
            out.append({"time": time.strftime("%Y-%m-%d %H:%M", time.localtime(e.get("t", 0))), "kind": e.get("cat"),
                        "change": changes.describe(e), "via_panel": e.get("via") == "panel",
                        **({"items": e["items"][:30]} if e.get("items") else {})})
        return out[:200]

    async def t_activity(args):
        try:
            lim = max(1, min(100, int(args.get("limit", 20))))
        except (TypeError, ValueError):
            lim = 20
        f = core.DATA / "audit.log"
        rows = []
        if f.exists():
            for ln in f.read_text(errors="replace").splitlines()[-lim:]:
                try:
                    x = json.loads(ln)
                except ValueError:
                    continue
                rows.append({"time": time.strftime("%Y-%m-%d %H:%M", time.localtime(x.get("t", 0))),
                             "action": x.get("action"), "detail": x.get("detail"), "ip": x.get("ip")})
        return rows[::-1]

    tools = {"get_status": t_status, "list_services": t_services, "get_alerts": t_alerts,
             "list_monitors": t_monitors, "recent_activity": t_activity, "recent_changes": t_changes}

    def authorized(request) -> bool | None:
        want = token()
        if not want:
            return None
        got = request.headers.get("Authorization", "")
        return got[:7] == "Bearer " and hmac.compare_digest(got[7:].strip().encode(), want.encode())

    async def api_mcp(request):
        ok = authorized(request)
        if ok is None:
            return web.json_response({"error": "MCP kapalı."}, status=404)
        if not ok:
            return web.json_response({"error": "auth"}, status=401, headers={"WWW-Authenticate": 'Bearer realm="nextloom"'})
        if request.method != "POST":
            return web.Response(status=405, headers={"Allow": "POST"})
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return web.json_response(rpc_error(None, -32700, "Parse error"), status=400)
        if isinstance(body, list):
            if not body or len(body) > 20:
                return web.json_response(rpc_error(None, -32600, "Invalid Request"), status=400)
            out = [x for x in [await handle(m, tools) for m in body] if x is not None]
            return web.json_response(out) if out else web.Response(status=202)
        res = await handle(body, tools)
        return web.json_response(res) if res is not None else web.Response(status=202)

    async def api_settings_get(request):
        t = token()
        return web.json_response({"enabled": bool(t), "token": t})

    async def api_settings_set(request):
        b = await request.json()
        act = b.get("action")
        if act not in ACTIONS:
            return F.bad("Geçersiz işlem.")
        await F.reauth(core, request, str(b.get("password", "")))
        if act == "disable":
            tok_file.unlink(missing_ok=True)
            core.audit(request, "mcp.kapat")
            return web.json_response({"ok": True, "enabled": False, "token": None})
        t = new_token()
        core.audit(request, "mcp.ac" if act == "enable" else "mcp.anahtar_yenile")
        return web.json_response({"ok": True, "enabled": True, "token": t})

    r.add_route("*", "/api/mcp", api_mcp)
    r.add_get("/api/mcp/settings", api_settings_get)
    r.add_post("/api/mcp/settings", api_settings_set)
