"""NextLoom - yerel hiz testi: tarayici ile sunucu arasindaki gercek hiz. Diske hicbir sey yazilmaz."""
from __future__ import annotations

import asyncio
import ipaddress
import json
import os
import time

from aiohttp import web

from hwparse import read_net

CHUNK = 1 << 18
MAX_SECS = 10
UP_MAX = 64 << 20     # tek yukleme isteginin ust siniri; tarayici sure dolana kadar art arda gonderir
STALL = 15            # sn: bu kadar ilerlemeyen istemci birakilir


def core_ticks() -> list[list[int]]:
    """Cekirdek basina [mesgul, toplam] sayaci; arayuz test oncesi ve sonrasi farkini alir."""
    out = []
    try:
        with open("/proc/stat") as f:
            for ln in f:
                p = ln.split()
                if p and p[0].startswith("cpu") and p[0] != "cpu":
                    v = [int(x) for x in p[1:9]]
                    out.append([sum(v) - v[3] - v[4], sum(v)])
    except (OSError, ValueError, IndexError):
        pass
    return out


def register(app, core) -> None:
    import features as F

    noise = os.urandom(CHUNK)   # rastgele: aradaki hicbir katman sikistiramaz
    busy = {"down": False, "up": False}

    async def api_info(request):
        nics = {n["name"]: n for n in read_net()}
        dev, kind = None, "unknown"
        try:
            ip = ipaddress.ip_address(core.client_ip(request))
        except ValueError:
            ip = None
        if ip:
            rc, out = await F.sh("ip", "-j", "route", "get", str(ip), timeout=5)
            try:
                dev = json.loads(out)[0].get("dev") if rc == 0 else None
            except (ValueError, IndexError, AttributeError):
                pass
        if dev in nics:
            kind = nics[dev]["kind"]
        elif dev == "lo":
            kind = "local"
        elif dev and dev.startswith(("tailscale", "wg", "tun")):
            kind = "vpn"
        cable = any(n["kind"] == "ethernet" and n["state"] == "up" for n in nics.values())
        return web.json_response({"dev": dev, "kind": kind, "speed": nics.get(dev, {}).get("speed"),
                                  "cable_idle": cable and kind == "wifi", "cores": core_ticks()})

    async def api_down(request):
        try:
            secs = min(MAX_SECS, max(1, int(request.query.get("s", 8))))
        except ValueError:
            return F.bad("Geçersiz istek.")
        if busy["down"]:
            return F.bad("Başka bir hız testi sürüyor.", 409)
        busy["down"] = True
        try:
            resp = web.StreamResponse(headers={"Content-Type": "application/octet-stream", "Cache-Control": "no-store"})
            await resp.prepare(request)
            end = time.monotonic() + secs
            while time.monotonic() < end:
                await asyncio.wait_for(resp.write(noise), STALL)
            await resp.write_eof()
            return resp
        except (ConnectionError, asyncio.TimeoutError):   # sekme kapandi ya da istemci dondu
            return resp
        finally:
            busy["down"] = False

    async def api_up(request):
        if busy["up"]:
            return F.bad("Başka bir hız testi sürüyor.", 409)
        busy["up"] = True
        try:
            total = 0
            while chunk := await asyncio.wait_for(request.content.readany(), STALL):
                total += len(chunk)
                if total > UP_MAX:
                    return F.bad("Test verisi çok büyük.", 413)
            return web.json_response({"bytes": total})
        except asyncio.TimeoutError:
            return F.bad("Bağlantı yanıt vermedi.", 408)
        finally:
            busy["up"] = False

    app.router.add_get("/api/network/speed", api_info)
    app.router.add_get("/api/network/speed/down", api_down)
    app.router.add_post("/api/network/speed/up", api_up)
