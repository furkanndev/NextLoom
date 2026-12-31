"""NextLoom - salt okunur kullanici (izleyici) ayari.

Ikinci bir parola: bununla acilan oturum yalnizca durum ekranlarini okur (app.VIEWER_GET). Dosya, kayit,
ayar, terminal ve hicbir islem acik degildir. Parola viewer.json'da scrypt ozetiyle (0600) durur.
"""
import asyncio
import time

from aiohttp import web

import features as F


def register(app, core):
    r = app.router

    def viewer_sessions() -> int:
        now = time.time()
        return sum(1 for t, m in core.SESSION_META.items() if m.get("role") == "viewer" and core.SESSIONS.get(t, 0) > now)

    async def api_get(request):
        return web.json_response({"enabled": core.viewer_configured(), "sessions": viewer_sessions()})

    async def api_set(request):
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        if b.get("remove"):
            core.set_viewer_password(None)
            core.audit(request, "ayar.izleyici_kaldir")
            return web.json_response({"ok": True, "enabled": False})
        new = b.get("new", "")
        err = F.valid_new_password(new, 10)
        if err:
            return F.bad(err)
        same = await asyncio.get_running_loop().run_in_executor(None, core.check_password, new)
        if same:
            return F.bad("Salt okunur parola panel parolasından farklı olmalı.")
        await asyncio.get_running_loop().run_in_executor(None, core.set_viewer_password, new)
        core.audit(request, "ayar.izleyici_parola")
        return web.json_response({"ok": True, "enabled": True})

    r.add_get("/api/settings/viewer", api_get)
    r.add_post("/api/settings/viewer", api_set)
