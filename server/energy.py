"""NextLoom - guc tuketimi ve elektrik maliyeti (tahmini).

Islemcinin kendi enerji sayaci (Intel RAPL, /sys/class/powercap/intel-rapl:0/energy_uj) dakikada bir okunur.
Sayac yalnizca islemci paketini olcer; ekran, disk ve kart icin ayarlanabilir sabit bir taban (W) eklenir.
Gunluk Wh toplamlari energy.json'da tutulur; kWh fiyati girilirse maliyet hesaplanir.
"""
import asyncio
import calendar
import os
import time
from pathlib import Path

from aiohttp import web

import features as F

SAMPLE_EVERY = 60
SAVE_EVERY = 10          # orneklemde bir diske yazilir (ve gun degisince)
MAX_GAP = 3600           # sn: daha uzun bosluk (panel kapaliydi) tahmin edilmez
MAX_CPU_W = 400          # bundan buyuk okuma sayac hatasi sayilir
KEEP_DAYS = 400
DEFAULTS = {"base_w": 10.0, "price": None, "currency": "TL"}


def cpu_watts(prev: tuple, cur: tuple, max_range: int | None) -> float | None:
    """(t, uj) iki okumadan ortalama islemci gucu; sayac sarmasi duzeltilir, gecersizse None."""
    dt = cur[0] - prev[0]
    if dt <= 0 or dt > MAX_GAP:
        return None
    d = cur[1] - prev[1]
    if d < 0:
        if not max_range:
            return None
        d += max_range
    w = d / dt / 1e6
    return round(w, 2) if 0 <= w <= MAX_CPU_W else None


def day_key(t: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(t))


def month_summary(days: dict, now: float) -> dict:
    """Bu ayin kWh'i ve ay sonu tahmini (olculen gunlerin ortalamasina gore)."""
    lt = time.localtime(now)
    prefix = time.strftime("%Y-%m-", lt)
    mine = {k: v for k, v in days.items() if k.startswith(prefix)}
    kwh = sum(mine.values()) / 1000
    total_days = calendar.monthrange(lt.tm_year, lt.tm_mon)[1]
    if not mine:
        return {"kwh": 0.0, "est_kwh": None}
    first = min(mine)
    start = time.mktime(time.strptime(first, "%Y-%m-%d"))
    elapsed = max((now - start) / 86400, 1 / 24)
    if elapsed < 0.25:        # ilk birkac saatlik olcumden ay tahmini yapilmaz
        return {"kwh": round(kwh, 3), "est_kwh": None}
    return {"kwh": round(kwh, 3), "est_kwh": round(kwh / elapsed * total_days if elapsed < total_days else kwh, 2)}


def norm_cfg(b: dict) -> dict | str:
    try:
        base = float(b.get("base_w", DEFAULTS["base_w"]))
    except (TypeError, ValueError):
        return "Taban güç bir sayı olmalı."
    if not 0 <= base <= 300:
        return "Taban güç 0 ile 300 W arasında olmalı."
    price = b.get("price")
    if price in (None, ""):
        price = None
    else:
        try:
            price = float(price)
        except (TypeError, ValueError):
            return "Fiyat bir sayı olmalı."
        if not 0 <= price <= 1000:
            return "Fiyat 0 ile 1000 arasında olmalı."
    cur = "".join(ch for ch in str(b.get("currency") or "TL") if ch.isprintable()).strip()[:5] or "TL"
    return {"base_w": round(base, 1), "price": None if price is None else round(price, 4), "currency": cur}


def register(app, core):
    r = app.router
    base_dir = Path(os.environ.get("HLP_RAPL", "/sys/class/powercap/intel-rapl:0"))
    file = core.DATA / "energy.json"
    st = {"prev": None, "cpu_w": None, "max_range": None, "n": 0, "available": None}

    def load() -> dict:
        d = F.read_json(file, {})
        cfg = {**DEFAULTS, **(d.get("cfg") if isinstance(d.get("cfg"), dict) else {})}
        days = {k: float(v) for k, v in (d.get("days") or {}).items() if isinstance(k, str) and isinstance(v, (int, float))} if isinstance(d.get("days"), dict) else {}
        return {"cfg": cfg, "days": days}

    data = load()

    def save():
        keep = sorted(data["days"])[-KEEP_DAYS:]
        data["days"] = {k: data["days"][k] for k in keep}
        try:
            F.write_json(file, data)
        except OSError:
            pass

    async def read_int(name: str) -> int | None:
        p = base_dir / name
        try:
            return int(p.read_text().strip())
        except PermissionError:      # energy_uj yalnizca root'a acik (guvenlik: guc yan kanali)
            rc, out = await F.sh("cat", str(p), sudo=True, timeout=5)
            try:
                return int(out.strip()) if rc == 0 else None
            except ValueError:
                return None
        except (OSError, ValueError):
            return None

    async def sample():
        uj = await read_int("energy_uj")
        if uj is None:
            st["available"] = False
            return
        st["available"] = True
        if st["max_range"] is None:
            st["max_range"] = await read_int("max_energy_range_uj") or 0
        now = time.time()
        cur = (now, uj)
        prev, st["prev"] = st["prev"], cur
        if prev is None:
            return
        w = cpu_watts(prev, cur, st["max_range"])
        if w is None:
            return
        st["cpu_w"] = w
        total = w + data["cfg"]["base_w"]
        k = day_key(now)
        new_day = k not in data["days"]
        data["days"][k] = round(data["days"].get(k, 0.0) + total * (now - prev[0]) / 3600, 4)
        st["n"] += 1
        if new_day or st["n"] % SAVE_EVERY == 0:
            save()

    def now_info() -> dict:
        cfg = data["cfg"]
        watts = None if st["cpu_w"] is None else round(st["cpu_w"] + cfg["base_w"], 1)
        today = data["days"].get(day_key(time.time()))
        return {"watts": watts, "cpu_w": st["cpu_w"], "today_kwh": None if today is None else round(today / 1000, 3)}

    core.energy_now = now_info

    async def api_get(request):
        cfg, now = data["cfg"], time.time()
        m = month_summary(data["days"], now)
        price = cfg["price"]
        cost = (lambda kwh: None if price is None or kwh is None else round(kwh * price, 2))
        last = [{"d": day_key(now - i * 86400), "kwh": None} for i in range(29, -1, -1)]
        for x in last:
            v = data["days"].get(x["d"])
            x["kwh"] = None if v is None else round(v / 1000, 3)
        info = now_info()
        return web.json_response({"available": st["available"], **info, **cfg,
                                  "today_cost": cost(info["today_kwh"]), "month_kwh": m["kwh"], "month_cost": cost(m["kwh"]),
                                  "month_est_kwh": m["est_kwh"], "month_est_cost": cost(m["est_kwh"]), "days": last})

    async def api_set(request):
        try:
            b = await request.json()
        except ValueError:
            return F.bad("Geçersiz istek.")
        cfg = norm_cfg(b if isinstance(b, dict) else {})
        if isinstance(cfg, str):
            return F.bad(cfg)
        data["cfg"] = cfg
        save()
        core.audit(request, "enerji.ayar", f"taban {cfg['base_w']} W, fiyat {cfg['price']} {cfg['currency']}")
        return web.json_response({"ok": True, **cfg})

    r.add_get("/api/energy", api_get)
    r.add_post("/api/energy/settings", api_set)

    async def loop_ctx(app_):
        async def loop():
            while True:
                try:
                    await sample()
                except Exception:  # noqa: BLE001
                    pass
                await asyncio.sleep(SAMPLE_EVERY)
        t = asyncio.create_task(loop())
        yield
        t.cancel()
        save()

    app.cleanup_ctx.append(loop_ctx)
