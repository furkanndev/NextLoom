"""NextLoom - disa aktarma: Prometheus (metin) ve Home Assistant (JSON) icin salt okunur uclar.

Varsayilan kapali. Acinca ayri bir anahtar uretilir (export_token.txt, 0600); uclar oturum cerezi degil
`Authorization: Bearer <anahtar>` ister. Yalnizca anlik degerler verilir, hicbir islem yapilamaz.
"""
import asyncio
import hmac
import json
import os
import secrets
import time

from aiohttp import web

import features as F

APT_EVERY = 600          # sn: bekleyen apt guncellemeleri bu siklikla arka planda sayilir
APT_DELAY = 30           # sn: panel acildiktan sonra ilk sayim (testte 0)
ACTIONS = ("enable", "disable", "rotate")
MB, GB = 1024 * 1024, 1_000_000_000      # METRICS: bellek MiB, disk GB (1e9) cinsinden


def _pct(used, total):
    return round(100 * used / total, 1) if used is not None and total else None


def _monitors(items: list) -> dict:
    """Ada gore; ayni ad ikinci kez gelirse kimligi eklenir, biri digerini ezmez."""
    out = {}
    for x in items:
        if not x.get("name"):
            continue
        key = x["name"] if x["name"] not in out else f"{x['name']} ({x.get('id')})"
        out[key] = {"up": None if x.get("paused") or x.get("ok") is None else bool(x["ok"]), "ms": x.get("ms")}
    return out


def snapshot(raw: dict) -> dict:
    """Ham panel verisinden HA icin duz JSON; bilinmeyen deger None."""
    m = raw.get("m") or {}
    ps = raw.get("ps") or []
    apt = raw.get("apt")
    load = m.get("load") or [None, None, None]
    at = raw.get("backup_at")
    return {
        "hostname": raw.get("hostname"), "version": raw.get("version"),
        "cpu": m.get("cpu"), "iowait": m.get("iowait"),
        "mem_pct": _pct(m.get("mem_used"), m.get("mem_total")), "mem_used_mb": m.get("mem_used"),
        "swap_pct": _pct(m.get("swap_used"), m.get("swap_total")),
        "disk_pct": _pct(m.get("disk_used"), m.get("disk_total")),
        "disk_free_gb": round(m["disk_total"] - m["disk_used"], 1) if m.get("disk_total") else None,
        "temp": m.get("temp"),
        "net_rx_kbs": round(m["rx"] / 1000, 1) if m.get("rx") is not None else None,
        "net_tx_kbs": round(m["tx"] / 1000, 1) if m.get("tx") is not None else None,
        "load1": load[0], "uptime_h": round(m["uptime"] / 3600, 1) if m.get("uptime") is not None else None,
        "containers_running": sum(1 for c in ps if c.get("State") == "running"), "containers_total": len(ps),
        "containers": {c.get("Names"): c.get("State") for c in ps if c.get("Names")},
        "monitors": _monitors(raw.get("monitors") or []),
        "updates_apt": apt[0] if apt else None, "updates_security": apt[1] if apt else None,
        "updates_containers": sum(1 for v in (raw.get("svc_updates") or {}).values() if v.get("state") == "available"),
        "backup_ok": raw.get("backup_ok"),
        "backup_age_h": round((raw.get("now", time.time()) - at) / 3600, 1) if at else None,
        "alerts": raw.get("alerts"),
        "power_w": (raw.get("energy") or {}).get("watts"),
        "energy_today_kwh": (raw.get("energy") or {}).get("today_kwh"),
    }


def _esc(v) -> str:
    return str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _num(v) -> str:
    if isinstance(v, bool):
        return "1" if v else "0"
    return repr(round(v, 3)) if isinstance(v, float) else str(int(v))


def to_prometheus(raw: dict) -> str:
    """Prometheus metin bicimi (0.0.4); bilinmeyen deger satiri yazilmaz."""
    m = raw.get("m") or {}
    out: list[str] = []

    def g(name: str, help_: str, samples):
        rows = [(lab, v) for lab, v in samples if v is not None]
        if not rows:
            return
        out.append(f"# HELP {name} {help_}")
        out.append(f"# TYPE {name} gauge")
        for lab, v in rows:
            ls = "{" + ",".join(f'{k}="{_esc(x)}"' for k, x in lab.items()) + "}" if lab else ""
            out.append(f"{name}{ls} {_num(v)}")

    def mul(v, k):
        return v * k if v is not None else None

    one = lambda v: [({}, v)]  # noqa: E731
    g("nextloom_info", "Panel surumu ve sunucu adi.", [({"hostname": raw.get("hostname") or "", "version": raw.get("version") or ""}, 1)])
    g("nextloom_cpu_percent", "CPU kullanimi.", one(m.get("cpu")))
    g("nextloom_iowait_percent", "Disk bekleme orani.", one(m.get("iowait")))
    g("nextloom_memory_used_bytes", "Kullanilan RAM.", one(mul(m.get("mem_used"), MB)))
    g("nextloom_memory_total_bytes", "Toplam RAM.", one(mul(m.get("mem_total"), MB)))
    g("nextloom_swap_used_bytes", "Kullanilan takas alani.", one(mul(m.get("swap_used"), MB)))
    g("nextloom_swap_total_bytes", "Toplam takas alani.", one(mul(m.get("swap_total"), MB)))
    g("nextloom_disk_used_bytes", "Sistem diskinde kullanilan alan.", one(round(m["disk_used"] * GB) if m.get("disk_used") is not None else None))
    g("nextloom_disk_total_bytes", "Sistem diskinin boyutu.", one(round(m["disk_total"] * GB) if m.get("disk_total") is not None else None))
    g("nextloom_temperature_celsius", "Islemci sicakligi.", one(m.get("temp")))
    g("nextloom_network_receive_bytes_per_second", "Varsayilan arayuzde gelen trafik.", one(m.get("rx")))
    g("nextloom_network_transmit_bytes_per_second", "Varsayilan arayuzde giden trafik.", one(m.get("tx")))
    load = m.get("load") or []
    g("nextloom_load", "Sistem yuku.", [({"period": p}, v) for p, v in zip(("1m", "5m", "15m"), load)])
    g("nextloom_uptime_seconds", "Sunucunun acik kaldigi sure.", one(m.get("uptime")))
    ps = raw.get("ps") or []
    g("nextloom_container_up", "Konteyner calisiyor mu (1/0).", [({"name": c["Names"]}, c.get("State") == "running") for c in ps if c.get("Names")])
    upd = raw.get("svc_updates") or {}
    g("nextloom_container_update_available", "Konteynerde yeni surum var.", [({"name": n}, 1) for n, v in sorted(upd.items()) if v.get("state") == "available"])
    mons = [x for x in raw.get("monitors") or [] if x.get("name") and not x.get("paused")]
    lab = lambda x: {"id": x.get("id") or x["name"], "name": x["name"], "type": x.get("type", "")}  # noqa: E731  (ayni adli iki kontrol ayri seri kalir)
    g("nextloom_monitor_up", "Kesinti kontrolu basarili mi (1/0).", [(lab(x), None if x.get("ok") is None else bool(x["ok"])) for x in mons])
    g("nextloom_monitor_response_ms", "Kesinti kontrolunun son yanit suresi.", [(lab(x), x.get("ms")) for x in mons])
    apt = raw.get("apt")
    g("nextloom_updates_pending", "Bekleyen sistem guncellemeleri.", [({"kind": "apt"}, apt[0]), ({"kind": "security"}, apt[1])] if apt else [])
    g("nextloom_backup_last_success", "Son yedekleme basarili mi (1/0).", one(raw.get("backup_ok")))
    g("nextloom_backup_last_timestamp_seconds", "En yeni yedegin zamani.", one(raw.get("backup_at")))
    g("nextloom_alerts", "Panelde acik uyari sayisi.", one(raw.get("alerts")))
    en = raw.get("energy") or {}
    g("nextloom_power_watts", "Tahmini guc tuketimi (islemci olcumu + sabit taban).", one(en.get("watts")))
    g("nextloom_energy_today_kwh", "Bugun tuketilen tahmini enerji.", one(en.get("today_kwh")))
    return "\n".join(out) + "\n"


def register(app, core):
    r = app.router
    tok_file = core.DATA / "export_token.txt"
    apt = {"val": None, "at": 0.0, "task": None}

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

    async def count_apt():
        try:
            pk = await core.pending_apt() if hasattr(core, "pending_apt") else None
            apt["val"] = None if pk is None else (len(pk), sum(1 for p in pk if p.get("security")))
        except Exception:  # noqa: BLE001  (apt kilitli vb.: eski deger kalir)
            pass
        apt["at"] = time.time()

    def apt_value():
        """Okumayi bekletmez: eskiyse arka planda yeniden sayar, son bilineni dondurur."""
        stale = time.time() - apt["at"] > APT_EVERY
        if stale and (apt["task"] is None or apt["task"].done()):
            apt["task"] = asyncio.create_task(count_apt())
        return apt["val"]

    async def raw() -> dict:
        ps = await core.docker_ps()
        items = core.list_backups() if hasattr(core, "list_backups") else []
        last = core.backup_last() if hasattr(core, "backup_last") else {}
        mons = core.MONITORS.snapshot() if hasattr(core, "MONITORS") else []
        try:
            alerts = len(await core.compute_alerts()) if hasattr(core, "compute_alerts") else None
        except Exception:  # noqa: BLE001
            alerts = None
        return {"hostname": core.socket.gethostname(), "version": core.VERSION, "m": core.METRICS.latest or {}, "ps": ps,
                "monitors": mons, "apt": apt_value(), "svc_updates": dict(core.SVC_UPDATES),
                "backup_ok": last.get("ok") if last.get("at") else None, "backup_at": items[0]["mtime"] if items else None,
                "alerts": alerts, "now": time.time(),
                "energy": core.energy_now() if hasattr(core, "energy_now") else None}

    core.export_raw = raw   # mcp.py ayni anlik veriyi kullanir

    def authorized(request) -> bool | None:
        want = token()
        if not want:
            return None
        got = request.headers.get("Authorization", "")
        return got[:7] == "Bearer " and hmac.compare_digest(got[7:].strip().encode(), want.encode())

    async def guard(request):
        ok = authorized(request)
        if ok is None:
            raise web.HTTPNotFound(text=json.dumps({"error": "Dışa aktarma kapalı."}), content_type="application/json")
        if not ok:
            raise web.HTTPUnauthorized(text=json.dumps({"error": "auth"}), content_type="application/json",
                                       headers={"WWW-Authenticate": 'Bearer realm="nextloom"'})

    async def api_prom(request):
        await guard(request)
        return web.Response(body=to_prometheus(await raw()).encode("utf-8"),
                            headers={"Content-Type": "text/plain; version=0.0.4; charset=utf-8"})

    async def api_json(request):
        await guard(request)
        return web.json_response(snapshot(await raw()))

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
            core.audit(request, "disa_aktarma.kapat")
            return web.json_response({"ok": True, "enabled": False, "token": None})
        t = new_token()
        core.audit(request, "disa_aktarma.ac" if act == "enable" else "disa_aktarma.anahtar_yenile")
        return web.json_response({"ok": True, "enabled": True, "token": t})

    r.add_get("/api/export/prometheus", api_prom)
    r.add_get("/api/export/json", api_json)
    r.add_get("/api/export/settings", api_settings_get)
    r.add_post("/api/export/settings", api_settings_set)

    async def warm(app_):
        async def first():
            await asyncio.sleep(APT_DELAY)
            if token():
                apt_value()
        t = asyncio.create_task(first())
        yield
        t.cancel()
        if apt["task"]:
            apt["task"].cancel()

    app.cleanup_ctx.append(warm)
