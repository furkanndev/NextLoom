"""NextLoom - sistem sayfasi, uzak ekran (x11vnc) sihirbazi, canli loglar ve uptime izleme."""
import asyncio
import json
import os
import re
import shutil
import socket
import ssl
import sys
import time
from collections import deque
from pathlib import Path

from aiohttp import ClientSession, ClientTimeout, TCPConnector, WSMsgType, web

import features as F
from weekly import OutageLog
from procparse import (
    parse_crontab_lines,
    parse_du_bytes,
    parse_systemd_timers,
    safe_browse_dir,
    validate_timer_unit,
)

VNC_PASS = Path("/etc/x11vnc.pass")
VNC_UNIT = Path("/etc/systemd/system/x11vnc.service")
AUTOLOGIN = Path("/etc/lightdm/lightdm.conf.d/50-autologin.conf")
FULL = ("start", "stop", "restart", "enable", "disable")
UNITS = {  # sistem servisleri: (etiket, uyari, izin verilen eylemler)
    # ssh/docker/panel durdurulursa panelden geri acilamaz; bu yuzden yalniz yeniden baslatilabilir.
    "ssh": ("SSH sunucusu", "Yeniden başlatınca açık SSH oturumları kopmaz ama yeni bağlantılar kısa süre bekler.", ("restart",)),
    "xrdp": ("Uzak Masaüstü (xrdp)", "Açık RDP oturumları kopabilir.", FULL),
    "cockpit.socket": ("Cockpit web konsolu", None, FULL),
    "x11vnc": ("Ekran paylaşımı (x11vnc)", "Uzak Ekran bağlantısı kısa süre kesilir.", FULL),
    "docker": ("Docker motoru", "Tüm konteynerler kısa süre yeniden başlar (Caddy ve bu panelin erişimi dahil).", ("restart",)),
    "nextloom": ("NextLoom", "Panel kısa süre kapanır, terminal oturumları kesilir ve yeniden giriş gerekir.", ("restart",)),
}
NEEDS_PW = ("stop", "disable")  # kesinti yaratan eylemler panel parolasi ister
INSTALLABLE = {"cockpit.socket": "cockpit", "xrdp": "xrdp"}   # access.sh ile kurulanlar (x11vnc'nin kendi sihirbazi var)
SELF_CUTTING = ("nextloom", "docker")   # paneli/Caddy'yi keser: yanit gittikten sonra calistirilir
ACCESS_SH = Path(__file__).resolve().parent.parent / "deploy" / "remote" / "access.sh"


def vnc_service_text(mode: str) -> str:
    auth = "-rfbauth /etc/x11vnc.pass" if mode == "password" else "-nopw"
    cond = "ConditionPathExists=/etc/x11vnc.pass\n" if mode == "password" else ""
    return ("[Unit]\nDescription=x11vnc ekran paylasimi (yalnizca localhost, panel koprusu)\nAfter=lightdm.service network.target\n" + cond +
            "\n[Service]\nExecStart=/usr/bin/x11vnc -display :0 -auth guess -localhost " + auth +
            " -forever -shared -repeat -nowf -nocursorshape -wait 10 -defer 10 -rfbport 5900 -loop -o /var/log/x11vnc.log\n"
            "Restart=on-failure\nRestartSec=3\n\n[Install]\nWantedBy=multi-user.target\n")


# ---------------------------------------------------------------- izleme (uptime)
class Monitors:
    def __init__(self, core):
        self.core = core
        self.hist: dict[str, deque] = {}
        self.items: list[dict] = []
        self.outages = OutageLog(lambda: core.DATA / "outages.json")

    def file(self) -> Path:
        return self.core.DATA / "monitors.json"

    async def load(self):
        try:
            self.items = json.loads(self.file().read_text())
            return
        except (OSError, ValueError):
            pass
        rc, out = await F.sh("ip", "route", "show", "default", timeout=5)
        m = re.search(r"default via (\S+)", out)
        self.items = [{"id": "router", "name": "Router", "type": "ping", "target": m.group(1) if m else "192.168.1.1"},
                      {"id": "internet", "name": "İnternet (1.1.1.1)", "type": "ping", "target": "1.1.1.1"},
                      {"id": "dns", "name": "DNS çözümleme", "type": "dns", "target": "example.com"}]
        self.save()

    def save(self):
        self.core.DATA.mkdir(parents=True, exist_ok=True)
        tmp = self.file().with_suffix(".tmp")
        tmp.write_text(json.dumps(self.items))
        os.chmod(tmp, 0o600)
        tmp.replace(self.file())

    async def check(self, m: dict):
        t0 = time.time()
        ok, ms = False, None
        try:
            if m["type"] == "ping":
                rc, out = await F.sh("ping", "-c", "1", "-W", "2", m["target"], timeout=6)
                mm = re.search(r"time=([\d.]+)", out)
                ok, ms = rc == 0, float(mm.group(1)) if mm else None
            elif m["type"] == "tcp":
                host, _, port = m["target"].rpartition(":")
                r, w = await asyncio.wait_for(asyncio.open_connection(host, int(port)), 4)
                w.close()
                ok, ms = True, (time.time() - t0) * 1000
            elif m["type"] == "dns":
                await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(m["target"], 80), 4)
                ok, ms = True, (time.time() - t0) * 1000
            elif m["type"] == "http":
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                async with ClientSession(timeout=ClientTimeout(total=6), connector=TCPConnector(ssl=ctx)) as s:
                    async with s.get(m["target"], allow_redirects=False) as r:
                        ok, ms = r.status < 500, (time.time() - t0) * 1000
        except Exception:  # noqa: BLE001
            ok = False
        self.hist.setdefault(m["id"], deque(maxlen=120)).append((int(t0), ok, round(ms, 1) if ms else None))
        if m in self.items and not m.get("paused"):   # olcum surerken silinmis ya da duraklatilmis olabilir
            self.outages.note(m["id"], m["name"], ok, int(t0))

    async def run_all(self):
        await asyncio.gather(*(self.check(m) for m in list(self.items) if not m.get("paused")))

    def snapshot(self):
        out = []
        for m in self.items:
            h = list(self.hist.get(m["id"], []))
            last = h[-1] if h else None
            up = [x for x in h if x[1]]
            out.append({**m, "ok": last[1] if last else None, "ms": last[2] if last else None, "uptime": round(100 * len(up) / len(h), 1) if h else None,
                        "avg": round(sum(x[2] for x in up if x[2]) / max(1, len([x for x in up if x[2]])), 1) if up else None, "bars": [1 if x[1] else 0 for x in h[-40:]]})
        return out

    def down(self):
        return [m for m in self.snapshot() if m["ok"] is False and not m.get("paused")]


def register(app, core):
    r = app.router
    audit = core.audit
    mon = Monitors(core)
    app["monitors"] = mon
    core.MONITORS = mon

    async def monitor_loop(app_):
        await mon.load()

        async def loop():
            while True:
                try:
                    await mon.run_all()
                except Exception as e:  # noqa: BLE001
                    core.audit_sys("izleme.hata", str(e)[:150])
                await asyncio.sleep(30)

        t = asyncio.create_task(loop())
        yield
        t.cancel()

    app.cleanup_ctx.append(monitor_loop)

    async def api_monitors(request):
        return web.json_response(mon.snapshot())

    def validate(name, typ, target):
        if not name or typ not in ("ping", "tcp", "http", "dns") or not target:
            return "Ad, tür ve hedef gerekli."
        if typ == "ping" and not re.fullmatch(r"[A-Za-z0-9.\-:]+", target):
            return "Geçersiz adres."
        if typ == "dns" and not re.fullmatch(r"[A-Za-z0-9.\-]+", target):
            return "Geçersiz alan adı."
        if typ == "tcp" and not re.fullmatch(r"[A-Za-z0-9.\-]+:\d{1,5}", target):
            return "TCP hedefi 'adres:port' olmalı."
        if typ == "http" and not re.match(r"^https?://", target):
            return "Adres http:// veya https:// ile başlamalı."
        return None

    async def api_monitor_edit(request):
        b = await request.json()
        name, typ, target = str(b.get("name", "")).strip()[:40], b.get("type"), str(b.get("target", "")).strip()[:200]
        err = validate(name, typ, target)
        if err:
            return F.bad(err)
        for m in mon.items:
            if m["id"] == b.get("id"):
                m.update(name=name, type=typ, target=target)
                mon.hist.pop(m["id"], None)   # hedef degisti; eski gecmis anlamsiz
                mon.outages.close(m["id"], int(time.time()))
                mon.save()
                asyncio.create_task(mon.check(m))
                audit(request, "izleme.duzenlendi", f"{name} ({typ})")
                return web.json_response({"ok": True})
        return F.bad("Bulunamadı.", 404)

    async def api_monitor_add(request):
        b = await request.json()
        name, typ, target = str(b.get("name", "")).strip()[:40], b.get("type"), str(b.get("target", "")).strip()[:200]
        err = validate(name, typ, target)
        if err:
            return F.bad(err)
        if len(mon.items) >= 30:
            return F.bad("En fazla 30 izleme.")
        mid = "m" + str(int(time.time() * 1000))
        mon.items.append({"id": mid, "name": name, "type": typ, "target": target})
        mon.save()
        asyncio.create_task(mon.check(mon.items[-1]))
        audit(request, "izleme.eklendi", f"{name} ({typ})")
        return web.json_response({"ok": True})

    async def api_monitor_del(request):
        mid = (await request.json()).get("id")
        mon.items = [m for m in mon.items if m["id"] != mid]
        mon.hist.pop(mid, None)
        mon.outages.close(str(mid), int(time.time()))
        mon.save()
        audit(request, "izleme.silindi", str(mid))
        return web.json_response({"ok": True})

    r.add_get("/api/monitors", api_monitors)
    async def api_monitor_pause(request):
        b = await request.json()
        for m in mon.items:
            if m["id"] == b.get("id"):
                m["paused"] = bool(b.get("paused"))
                if m["paused"]:
                    mon.outages.close(m["id"], int(time.time()))
                mon.save()
                audit(request, "izleme.duraklat" if m["paused"] else "izleme.surdur", m["name"])
                return web.json_response({"ok": True})
        return F.bad("Bulunamadı.", 404)

    r.add_post("/api/monitors/pause", api_monitor_pause)
    r.add_post("/api/monitors/edit", api_monitor_edit)
    r.add_post("/api/monitors/add", api_monitor_add)
    r.add_post("/api/monitors/delete", api_monitor_del)

    # ------------------------------------------------------------ sistem
    async def api_system(request):
        res = {}
        units = []
        for u, (label, warn, acts) in UNITS.items():
            rc, out = await F.sh("systemctl", "is-active", u, timeout=5)
            rc2, en = await F.sh("systemctl", "is-enabled", u, timeout=5)
            rc3, _ = await F.sh("systemctl", "cat", u, timeout=5)
            units.append({"unit": u, "label": label, "state": out.strip(), "warn": warn, "enabled": en.strip() == "enabled", "actions": list(acts),
                          "installed": rc3 == 0, "installable": u in INSTALLABLE})
        res["units"] = units
        res["reboot_required"] = Path("/var/run/reboot-required").exists()
        bat = []
        try:
            for p in sorted(Path("/sys/class/power_supply").iterdir()):
                kind = (p / "type").read_text().strip()
                if kind == "Battery":
                    cap = (p / "capacity").read_text().strip()
                    bat.append({"kind": "battery", "pct": int(cap), "status": (p / "status").read_text().strip()})
                elif kind == "Mains":
                    bat.append({"kind": "ac", "online": (p / "online").read_text().strip() == "1"})
        except (OSError, ValueError):
            pass
        res["power"] = bat
        try:
            sch = Path("/run/systemd/shutdown/scheduled")
            res["scheduled"] = sch.read_text()[:200] if sch.exists() else None
        except OSError:
            res["scheduled"] = None
        rc, out = await F.sh("systemctl", "--failed", "--no-legend", "--plain", timeout=8)
        res["failed"] = [ln.split()[0] for ln in out.splitlines() if ln.strip() and ln.split()[0] != "casper-md5check.service"][:12]  # canli-USB kalintisi, zararsiz
        rc, out = await F.sh("df", "-h", "-T", "-x", "tmpfs", "-x", "devtmpfs", "-x", "squashfs", "-x", "overlay", "-x", "efivarfs", timeout=8)
        disks = []
        for ln in out.splitlines()[1:]:
            c = ln.split()
            if len(c) >= 7:
                disks.append({"dev": c[0], "type": c[1], "size": c[2], "used": c[3], "avail": c[4], "pct": c[5], "mount": c[6]})
        res["disks"] = disks
        rc, out = await F.sh("lsblk", "-d", "-n", "-o", "NAME,TYPE,ROTA,SIZE,MODEL", timeout=8)
        res["drives"] = [{"name": c[0], "rota": c[2] == "1", "size": c[3], "model": " ".join(c[4:])} for c in (ln.split() for ln in out.splitlines()) if len(c) >= 4 and c[1] == "disk"]
        rc, out = await F.sh("which", "smartctl", timeout=4)
        smart = {"installed": rc == 0, "drives": []}
        if rc == 0:
            for d in res["drives"][:3]:
                rc2, o2 = await F.sh("smartctl", "-H", "-A", f"/dev/{d['name']}", sudo=True, timeout=25)
                health = re.search(r"overall-health.*?: (\w+)", o2)
                realloc = re.search(r"Reallocated_Sector_Ct.*?(\d+)\s*$", o2, re.M)
                hours = re.search(r"Power_On_Hours.*?(\d+)\s*$", o2, re.M)
                temp = re.search(r"Temperature_Celsius.*?(\d+)(?: \(.*\))?\s*$", o2, re.M)
                smart["drives"].append({"name": d["name"], "health": health.group(1) if health else "bilinmiyor", "realloc": int(realloc.group(1)) if realloc else None,
                                        "hours": int(hours.group(1)) if hours else None, "temp": int(temp.group(1)) if temp else None})
        res["smart"] = smart
        try:
            res["os"] = re.search(r'PRETTY_NAME="([^"]+)"', Path("/etc/os-release").read_text()).group(1)
        except Exception:  # noqa: BLE001
            res["os"] = "-"
        res["kernel"] = os.uname().release
        rc, out = await F.sh("last", "-x", "-n", "8", "reboot", "shutdown", timeout=6)
        res["boots"] = [ln.strip()[:90] for ln in out.splitlines() if ln.strip() and not ln.startswith("wtmp")][:6]
        return web.json_response(res)

    async def api_unit(request):
        b = await request.json()
        u, act = b.get("unit"), b.get("action", "restart")
        if u not in UNITS:
            return F.bad("Geçersiz servis.")
        if act == "install" and u in INSTALLABLE:
            await F.reauth(core, request, str(b.get("password", "")))
            rc, out = await F.sh("bash", str(ACCESS_SH), INSTALLABLE[u], timeout=900, mut=True)
            audit(request, "sistem.kur", f"{u}: {'tamam' if rc == 0 else 'hata'}")
            return web.json_response({"ok": True}) if rc == 0 else F.bad("Kurulamadı: " + out.strip()[-300:], 500)
        if act not in UNITS[u][2]:
            return F.bad("Bu servis için bu işlem kapalı.")
        if act in NEEDS_PW:
            await F.reauth(core, request, str(b.get("password", "")))
        args = ["systemctl", act, u]   # enable/disable yalnizca acilis ayaridir; servisi hemen baslatmaz/durdurmaz
        if u in SELF_CUTTING:
            asyncio.get_running_loop().call_later(0.5, lambda: asyncio.create_task(F.sh(*args, sudo=True, timeout=60, mut=True)))
            audit(request, "sistem." + act, u)
            return web.json_response({"ok": True})
        if (await F.sh("systemctl", "cat", u, timeout=5))[0] != 0:
            return F.bad(f"{UNITS[u][0]} sunucuda kurulu değil.")
        rc, out = await F.sh(*args, sudo=True, timeout=60, mut=True)
        audit(request, "sistem." + act, u + ("" if rc == 0 else ": hata"))
        return web.json_response({"ok": True}) if rc == 0 else F.bad((out.strip()[-300:] or "Komut başarısız.") + " (Ayrıntı: Günlük düğmesi)", 500)

    async def api_journal(request):
        u = request.query.get("unit", "")
        if u not in UNITS:
            return F.bad("Geçersiz servis.")
        rc, out = await F.sh("journalctl", "-u", u, "-n", "150", "--no-pager", "-o", "short", sudo=True, timeout=15)
        return web.json_response({"log": out[-30000:]})

    async def api_ports(request):
        rc, out = await F.sh("ss", "-H", "-tlnp", sudo=True, timeout=8)
        rows, seen = [], set()
        for ln in out.splitlines():
            c = ln.split()
            if len(c) < 5:
                continue
            addr = c[3]
            host, _, port = addr.rpartition(":")
            proc = re.search(r'\("([^"]+)"', c[-1]) if "users:" in c[-1] else None
            key = (host, port)
            if key in seen or not port.isdigit():
                continue
            seen.add(key)
            rows.append({"host": host.strip("[]"), "port": int(port), "proc": proc.group(1) if proc else "",
                         "public": host not in ("127.0.0.1", "[::1]", "::1") and not host.startswith("127.")})
        rows.sort(key=lambda x: x["port"])
        return web.json_response(rows[:80])

    async def api_power_schedule(request):
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        mode = b.get("mode")
        if mode == "cancel":
            await F.sh("shutdown", "-c", sudo=True, timeout=10, mut=True)
            audit(request, "guc.zamanlama_iptal")
            return web.json_response({"ok": True})
        try:
            mins = int(b.get("minutes"))
        except (TypeError, ValueError):
            return F.bad("Dakika sayısı geçersiz.")
        if mode not in ("poweroff", "reboot") or not 1 <= mins <= 1440:
            return F.bad("1 ile 1440 dakika arasında bir süre girin.")
        await F.sh("shutdown", "-c", sudo=True, timeout=10, mut=True)
        flag = "-h" if mode == "poweroff" else "-r"
        await F.sh("shutdown", flag, f"+{mins}", sudo=True, timeout=10, mut=True)
        audit(request, "guc.zamanla", f"{mode} {mins} dk")
        return web.json_response({"ok": True})

    r.add_get("/api/system", api_system)
    r.add_post("/api/system/unit", api_unit)
    r.add_get("/api/system/journal", api_journal)
    r.add_get("/api/system/ports", api_ports)
    r.add_post("/api/powersched", api_power_schedule)  # /api/power/{action} ile cakismasin

    # ------------------------------------------------------------ disk alan analizi ve zamanlayicilar
    du_cache: dict[str, tuple[float, dict]] = {}
    du_locks: dict[str, asyncio.Lock] = {}
    _CRIT_TIMERS = ("apt-daily", "fstrim", "logrotate", "systemd-tmpfiles", "dpkg-db-backup")

    async def api_disk_usage(request):
        raw_path = request.query.get("path", "/")
        norm = safe_browse_dir(raw_path)
        if norm is None:
            return F.bad("Geçersiz veya erişilemeyen klasör.")
        try:
            if Path(norm).exists() and not Path(norm).is_dir():
                return F.bad("Bu yol bir klasör değil.")
        except OSError:
            pass
        refresh = request.query.get("refresh") == "1"
        cached_only = request.query.get("cached") == "1"
        lock = du_locks.setdefault(norm, asyncio.Lock())
        async with lock:
            now_t = time.time()
            cached = du_cache.get(norm)
            if not refresh and cached and now_t - cached[0] < 600:
                return web.json_response(cached[1])
            if cached_only:
                return web.json_response({"path": norm, "items": None, "fs": {}, "partial": False})
            rc, out = await F.sh(
                "nice", "-n", "19", "ionice", "-c", "3", "timeout", "45",
                "du", "-x", "-B1", "--max-depth=1", "--", norm,
                sudo=True, timeout=50,
            )
            if rc == 127 or ("sudo:" in out and rc != 0):
                rc, out = await F.sh("timeout", "45", "du", "-x", "-B1", "--max-depth=1", "--", norm, timeout=50)
            items = parse_du_bytes(out, norm)
            if rc not in (0, 1, 124) and not items:
                return F.bad("Disk taraması zaman aşımına uğradı veya başarısız oldu.")
            if rc == 124 and not items:
                return F.bad("Bu klasör çok büyük; alt klasörlerden (/home veya /var) taramayı deneyin.")
            fs = {}
            try:
                st = os.statvfs(norm)
                fs = {
                    "total": st.f_blocks * st.f_frsize,
                    "used": (st.f_blocks - st.f_bfree) * st.f_frsize,
                    "avail": st.f_bavail * st.f_frsize,
                }
            except OSError:
                pass
            payload = {"path": norm, "items": items[:40], "fs": fs, "partial": rc in (1, 124)}
            du_cache[norm] = (time.time(), payload)
            return web.json_response(payload)

    async def _discover_timers() -> list[dict]:
        rc1, out1 = await F.sh("systemctl", "list-timers", "--all", "--output=json", "--no-pager", timeout=8)
        rc2, out2 = await F.sh("systemctl", "list-unit-files", "--type=timer", "--output=json", "--no-pager", timeout=8)
        timers = parse_systemd_timers(out1 if rc1 == 0 else "[]", out2 if rc2 == 0 else "[]")
        for t in timers:
            u = t["unit"]
            st = t.get("state", "")
            t["can_toggle"] = st in ("enabled", "disabled", "enabled-runtime")
            t["critical"] = any(u.startswith(p) for p in _CRIT_TIMERS)
        return timers

    async def api_timers(request):
        timers = await _discover_timers()
        crons: list[dict] = []
        rc, out = await F.sh("crontab", "-l", timeout=5)
        if rc == 0:
            crons.extend(parse_crontab_lines(out, source=os.environ.get("USER", "kullanıcı"), has_user_col=False))
        rc_r, out_r = await F.sh("crontab", "-l", "-u", "root", sudo=True, timeout=5)
        if rc_r == 0:
            crons.extend(parse_crontab_lines(out_r, source="root", has_user_col=False))
        try:
            crons.extend(parse_crontab_lines(Path("/etc/crontab").read_text(errors="replace"), source="/etc/crontab", has_user_col=True))
        except OSError:
            pass
        cron_d = Path("/etc/cron.d")
        if cron_d.is_dir():
            for p in sorted(cron_d.iterdir()):
                if p.name.startswith(".") or ".dpkg-" in p.name or not p.is_file():
                    continue
                try:
                    txt = p.read_text(errors="replace")
                except OSError:
                    rc_c, txt = await F.sh("cat", str(p), sudo=True, timeout=4)
                    if rc_c != 0:
                        continue
                crons.extend(parse_crontab_lines(txt, source=f"/etc/cron.d/{p.name}", has_user_col=True))
        return web.json_response({"timers": timers, "crons": crons})

    async def api_timer_action(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        unit = str(b.get("unit", ""))
        action = str(b.get("action", ""))
        if not validate_timer_unit(unit):
            return F.bad("Geçersiz zamanlayıcı adı.")
        if action not in ("enable", "disable", "start"):
            return F.bad("Geçersiz eylem.")
        await F.reauth(core, request, str(b.get("password", "")))

        timers = await _discover_timers()
        found = next((t for t in timers if t["unit"] == unit), None)
        if not found:
            return F.bad("Zamanlayıcı bulunamadı.", 404)
        if action in ("enable", "disable") and not found["can_toggle"]:
            return F.bad("Bu zamanlayıcı açılıp kapatılamaz (statik/üretilmiş).")

        if action == "enable":
            args = ["systemctl", "enable", "--now", unit]
        elif action == "disable":
            args = ["systemctl", "disable", "--now", unit]
        else:
            args = ["systemctl", "start", unit]
        rc, out = await F.sh(*args, sudo=True, timeout=20, mut=True)
        if rc != 0:
            return F.bad(out.strip()[:200] or "Komut başarısız oldu.")
        audit(request, "zamanlayici." + action, unit)
        return web.json_response({"ok": True})

    r.add_get("/api/system/disk-usage", api_disk_usage)
    r.add_get("/api/system/timers", api_timers)
    r.add_post("/api/system/timer", api_timer_action)

    # ------------------------------------------------------------ canli loglar
    async def ws_logs(request):
        name = request.match_info["name"]
        if not await core.known_container(name):
            raise web.HTTPNotFound()
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        proc = await asyncio.create_subprocess_exec("docker", "logs", "-f", "--tail", "100", "--timestamps", name, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)

        async def pump():
            while True:
                ln = await proc.stdout.readline()
                if not ln:
                    break
                await ws.send_str(ln.decode(errors="replace"))
            await ws.close()

        task = asyncio.create_task(pump())
        try:
            async for msg in ws:
                if msg.type in (WSMsgType.CLOSE, WSMsgType.ERROR):
                    break
        finally:
            task.cancel()
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()
        return ws

    r.add_get("/ws/logs/{name}", ws_logs)

    # ------------------------------------------------------------ uzak ekran sihirbazi
    async def screen_status(request):
        res = {}
        rc, out = await F.sh("which", "x11vnc", timeout=4)
        res["installed"] = rc == 0
        rc, out = await F.sh("systemctl", "is-active", "x11vnc", timeout=5)
        res["active"] = out.strip() == "active"
        rc, out = await F.sh("systemctl", "is-enabled", "x11vnc", timeout=5)
        res["enabled"] = out.strip() == "enabled"
        rc, out = await F.sh("test", "-f", str(VNC_PASS), sudo=True, timeout=5)
        res["password_file"] = rc == 0
        try:
            unit = VNC_UNIT.read_text()
            res["mode"] = "none" if "-nopw" in unit else "password"
        except OSError:
            res["mode"] = None
        try:
            with socket.create_connection(("127.0.0.1", core.VNC_ADDR[1]), timeout=0.6):
                res["port"] = True
        except OSError:
            res["port"] = False
        rc, out = await F.sh("loginctl", "list-sessions", "--no-legend", timeout=6)
        monitor = False
        for ln in out.splitlines():
            sid = ln.split()[0] if ln.split() else None
            if not sid:
                continue
            rc2, o2 = await F.sh("loginctl", "show-session", sid, "-p", "Seat", "-p", "Class", "-p", "Display", "-p", "Name", timeout=5)
            kv = dict(x.split("=", 1) for x in o2.splitlines() if "=" in x)
            if kv.get("Seat") == "seat0" and kv.get("Class") == "user" and kv.get("Display") == ":0":
                monitor = True
        res["monitor_session"] = monitor
        res["autologin"] = AUTOLOGIN.exists()
        res["user"] = F.USER
        try:
            lines = Path("/var/log/x11vnc.log").read_text(errors="replace").splitlines()
            res["log_tail"] = [x for x in lines[-200:] if re.search(r"error|fail|cannot|denied|XOpenDisplay|authentication", x, re.I) and "webSocketsHandshake" not in x][-5:]
        except OSError:
            res["log_tail"] = []
        return web.json_response(res)

    async def screen_setup(request):
        b = await request.json()
        await F.reauth(core, request, b.get("panel_password", ""))
        mode = b.get("mode")
        if mode not in ("password", "none"):
            return F.bad("Geçersiz mod.")
        steps = []

        async def step(name, *cmd, **kw):
            rc, out = await F.sh(*cmd, **kw)
            steps.append({"step": name, "ok": rc == 0, "detail": out.strip()[-160:] if rc != 0 else ""})
            return rc == 0

        rc, _ = await F.sh("which", "x11vnc", timeout=4)
        if rc != 0:
            if not await step("x11vnc kuruluyor", "env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "x11vnc", sudo=True, timeout=400, mut=True):
                return web.json_response({"ok": False, "steps": steps}, status=500)
        if mode == "password":
            pw = b.get("vnc_password") or ""
            if pw:
                if not (1 <= len(pw) <= 8) or not re.fullmatch(r"[\x21-\x7e]+", pw):
                    return F.bad("VNC parolası 1-8 karakter olmalı ve boşluk/Türkçe harf içermemeli.")
                if not await step("VNC parolası kaydediliyor", "x11vnc", "-storepasswd", pw, str(VNC_PASS), sudo=True, mut=True):
                    return web.json_response({"ok": False, "steps": steps}, status=500)
                await F.sh("chmod", "600", str(VNC_PASS), sudo=True, mut=True)
            else:
                rc, _ = await F.sh("test", "-f", str(VNC_PASS), sudo=True, timeout=5)
                if rc != 0:
                    return F.bad("Parola modu için bir VNC parolası girin.")
        ok = await step("Servis dosyası yazılıyor", "tee", str(VNC_UNIT), stdin=vnc_service_text(mode), sudo=True, mut=True)
        ok = ok and await step("systemd yenileniyor", "systemctl", "daemon-reload", sudo=True, mut=True)
        ok = ok and await step("Açılışta başlatma etkinleştiriliyor", "systemctl", "enable", "x11vnc", sudo=True, mut=True)
        ok = ok and await step("Servis (yeniden) başlatılıyor", "systemctl", "restart", "x11vnc", sudo=True, timeout=30, mut=True)
        await asyncio.sleep(2.5)
        listening = False
        try:
            with socket.create_connection(("127.0.0.1", core.VNC_ADDR[1]), timeout=1):
                listening = True
        except OSError:
            pass
        steps.append({"step": "Port 5900 dinleniyor mu", "ok": listening or F.DRYRUN, "detail": "" if listening else "Servis başladı ama port yanıt vermiyor; monitörde oturum açık mı?"})
        audit(request, "ekran.kurulum", f"mod={mode}")
        return web.json_response({"ok": ok and (listening or F.DRYRUN), "steps": steps})

    async def screen_service(request):
        b = await request.json()
        act = b.get("action")
        if act not in ("start", "stop", "restart"):
            return F.bad("Geçersiz işlem.")
        rc, out = await F.sh("systemctl", act, "x11vnc", sudo=True, timeout=30, mut=True)
        audit(request, "ekran.servis", act)
        return web.json_response({"ok": rc == 0, "output": out.strip()[-200:]}, status=200 if rc == 0 else 500)

    async def screen_autologin(request):
        b = await request.json()
        await F.reauth(core, request, b.get("panel_password", ""))
        if b.get("enable"):
            txt = f"[Seat:*]\nautologin-user={F.USER}\nautologin-user-timeout=0\nautologin-session=xfce\n"
            rc, out = await F.sh("tee", str(AUTOLOGIN), stdin=txt, sudo=True, mut=True)
        else:
            rc, out = await F.sh("rm", "-f", str(AUTOLOGIN), sudo=True, mut=True)
        audit(request, "ekran.otomatik_giris", "açık" if b.get("enable") else "kapalı")
        return web.json_response({"ok": rc == 0, "note": "Değişiklik sunucu yeniden başlayınca (ya da monitörde oturum kapatılıp açılınca) geçerli olur."})

    # ------------------------------------------------------------ grafik arayuz (lightdm/XFCE) ac/kapat
    # Kapatinca display-manager durur ve acilis hedefi multi-user (yalniz terminal) olur; RAM/CPU bosalir.
    # Acinca graphical hedefe donulur ve display-manager baslar. xrdp oturumlari bundan etkilenmez.
    async def gui_state():
        rc, out = await F.sh("systemctl", "is-active", "display-manager", timeout=5)
        active = out.strip() == "active"
        rc, out = await F.sh("systemctl", "get-default", timeout=5)
        return {"active": active, "default": out.strip(), "boot_gui": out.strip() == "graphical.target"}

    async def gui_status(request):
        rc, _ = await F.sh("systemctl", "cat", "display-manager", timeout=5)
        return web.json_response({**await gui_state(), "installed": rc == 0})

    async def gui_toggle(request):
        b = await request.json()
        enable = bool(b.get("enable"))
        if not enable:   # oturumdaki acik pencereler kapanir: panel parolasi ister
            await F.reauth(core, request, b.get("panel_password", ""))
        if enable:
            rc1, o1 = await F.sh("systemctl", "set-default", "graphical.target", sudo=True, timeout=15, mut=True)
            rc2, o2 = await F.sh("systemctl", "start", "display-manager", sudo=True, timeout=40, mut=True)
            rc, _ = await F.sh("systemctl", "is-enabled", "x11vnc", timeout=5)
            if rc == 0:   # ekran paylasimi kuruluysa yeni oturuma tekrar baglansin
                await asyncio.sleep(3)
                await F.sh("systemctl", "restart", "x11vnc", sudo=True, timeout=30, mut=True)
        else:
            await F.sh("systemctl", "stop", "x11vnc", sudo=True, timeout=30, mut=True)
            rc2, o2 = await F.sh("systemctl", "stop", "display-manager", sudo=True, timeout=40, mut=True)
            rc1, o1 = await F.sh("systemctl", "set-default", "multi-user.target", sudo=True, timeout=15, mut=True)
        audit(request, "ekran.grafik_arayuz", "açık" if enable else "kapalı")
        ok = rc1 == 0 and rc2 == 0
        return web.json_response({"ok": ok, **await gui_state(), "output": (o1 + o2).strip()[-200:] if not ok else ""},
                                 status=200 if ok else 500)

    r.add_get("/api/screen/gui", gui_status)
    r.add_post("/api/screen/gui", gui_toggle)

    # ------------------------------------------------------------ RDP (xrdp) oturumunu tarayicida gosterme
    # xrdp oturumu (Xorg :1x) ayri bir x11vnc ile yalnizca 127.0.0.1'e acilir; panel bunu /ws/vnc?src=rdp ile kopruler.
    rdp = {"proc": None, "display": None}

    async def rdp_display():
        rc, out = await F.sh("ps", "-eo", "user=,args=", timeout=6)
        for ln in out.splitlines():
            m = re.match(r"^(\S+)\s+\S*Xorg\s+(:1\d+)\b.*xrdp", ln)
            if m and m.group(1) == F.USER:
                return m.group(2)
        print("rdp_display: oturum bulunamadi; kullanici=%r rc=%s Xorg satirlari=%r" % (F.USER, rc, [l[:120] for l in out.splitlines() if "Xorg" in l]), file=sys.stderr, flush=True)
        return None

    def rdp_running():
        p = rdp["proc"]
        return p is not None and p.returncode is None

    def rdp_port_up():
        try:
            with socket.create_connection(core.RDPVIEW_ADDR, timeout=0.5):
                return True
        except OSError:
            return False

    async def rdp_status(request):
        disp = await rdp_display()
        rc, _ = await F.sh("which", "x11vnc", timeout=4)
        return web.json_response({"session": disp, "running": rdp_running() and rdp_port_up(), "installed": rc == 0})

    async def rdp_start(request):
        disp = await rdp_display()
        if not disp:
            return F.bad("Açık bir RDP oturumu yok. Önce bir cihazdan Uzak Masaüstü (RDP) ile bağlanın.", 409)
        if rdp_running() and rdp["display"] == disp and rdp_port_up():
            return web.json_response({"ok": True, "display": disp})
        if rdp_running():
            rdp["proc"].kill()
            await rdp["proc"].wait()
        if not shutil.which("x11vnc"):
            return F.bad("x11vnc kurulu değil (Uzak Ekran sayfasındaki 'Kurulum / onarım' ile kurun).", 409)
        try:
            rdp["proc"] = await asyncio.create_subprocess_exec(
                "x11vnc", "-display", disp, "-auth", str(Path.home() / ".Xauthority"), "-localhost", "-rfbport", str(core.RDPVIEW_ADDR[1]),
                "-forever", "-shared", "-nopw", "-noxdamage", "-quiet", stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        except OSError as e:
            return F.bad("x11vnc başlatılamadı: " + str(e), 500)
        rdp["display"] = disp
        for _ in range(25):
            if rdp_port_up():
                core.audit(request, "ekran.rdp_goruntule", disp)
                return web.json_response({"ok": True, "display": disp})
            if rdp["proc"].returncode is not None:
                break
            await asyncio.sleep(0.2)
        print("rdp_start: x11vnc %s icin acilmadi (kod=%s)" % (disp, rdp["proc"].returncode), file=sys.stderr, flush=True)
        return F.bad("RDP oturumuna bağlanılamadı (oturum kapanmış olabilir).", 500)

    async def rdp_stop(request):
        if rdp_running():
            rdp["proc"].kill()
            await rdp["proc"].wait()
        return web.json_response({"ok": True})

    async def rdp_cleanup(app_):
        if rdp_running():
            rdp["proc"].kill()

    app.on_cleanup.append(rdp_cleanup)
    r.add_get("/api/screen/rdp", rdp_status)
    r.add_post("/api/screen/rdp/start", rdp_start)
    r.add_post("/api/screen/rdp/stop", rdp_stop)

    r.add_get("/api/screen/status", screen_status)
    r.add_post("/api/screen/setup", screen_setup)
    r.add_post("/api/screen/service", screen_service)
    r.add_post("/api/screen/autologin", screen_autologin)
