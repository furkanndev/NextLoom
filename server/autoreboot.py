"""NextLoom - bosta otomatik yeniden baslatma.

Secilen gun ve saatte yeniden baslatma "beklemeye" alinir. Sunucu kullanimdaysa beklenir;
kesintisiz `idle_minutes` dakika bosta kalinca sunucu yeniden baslatilir (en yakin bos zaman).
Kullanim: acik terminal/SSH/RDP/VNC/Samba baglantisi, yogun islemci, ag trafigi, yedek ya da apt islemi.
"""
import asyncio
import datetime as dt
import json
import os
import time
from pathlib import Path

from aiohttp import web

import features as F

DEFAULTS = {"enabled": False, "days": [6], "time": "04:00", "only_if_required": False, "idle_minutes": 5}
TICK = 30                                   # sn: bosta mi diye bakma sikligi
BUSY_PORTS = {22: "SSH", 3389: "Uzak Masaüstü (RDP)", 5900: "Uzak Ekran (VNC)"}   # Samba konteynerde (köprü ağı): ayrıca smbstatus ile bakılır
NET_BUSY = 200_000                          # B/sn (1 dk ortalamasi): indirme / akis varsa mesgul
SHELLS = {"bash", "sh", "zsh", "fish", "dash"}
APT_PROCS = {"apt", "apt-get", "dpkg", "aptitude", "unattended-upgr", "unattended-upgrade"}
REBOOT_FLAG = Path("/var/run/reboot-required")
SCHEDULED = Path("/run/systemd/shutdown/scheduled")


def valid_time(s) -> bool:
    try:
        h, m = str(s).split(":")
        return len(h) == 2 and len(m) == 2 and 0 <= int(h) <= 23 and 0 <= int(m) <= 59
    except ValueError:
        return False


def hhmm(s: str) -> tuple[int, int]:
    h, m = s.split(":")
    return int(h), int(m)


def next_run(cfg: dict, now: dt.datetime) -> int | None:
    """Ayardaki bir sonraki zamanlanmis aninin unix zamani."""
    if not cfg["enabled"] or not cfg["days"]:
        return None
    h, m = hhmm(cfg["time"])
    for i in range(8):
        d = (now + dt.timedelta(days=i)).replace(hour=h, minute=m, second=0, microsecond=0)
        if d.weekday() in cfg["days"] and d > now:
            return int(d.timestamp())
    return None


def boot_time() -> float:
    try:
        return time.time() - float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError):
        return 0.0


def _procs():
    """/proc'tan (pid, ppid, comm) uretir; alt surec calistirmaz."""
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            raw = (p / "stat").read_text()
            comm = raw[raw.index("(") + 1:raw.rindex(")")]
            ppid = int(raw[raw.rindex(")") + 2:].split()[1])
            yield int(p.name), ppid, comm
        except (OSError, ValueError, IndexError):
            continue


def _established() -> dict[int, int]:
    """Yerel porta gelen ESTABLISHED baglanti sayisi (yalnizca ilgilendigimiz portlar)."""
    cnt: dict[int, int] = {}
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            lines = Path(f).read_text().splitlines()[1:]
        except OSError:
            continue
        for ln in lines:
            c = ln.split()
            if len(c) > 3 and c[3] == "01":
                port = int(c[1].rsplit(":", 1)[1], 16)
                if port in BUSY_PORTS:
                    cnt[port] = cnt.get(port, 0) + 1
    return cnt


def register(app, core):
    r = app.router
    DATA = core.DATA
    state_file = DATA / "autoreboot.json"
    st = {"pending_since": 0, "last_fire": "", "firing": False, "idle_since": 0.0, "reasons": []}

    def load_state():
        try:
            st.update({k: v for k, v in json.loads(state_file.read_text()).items() if k in ("pending_since", "last_fire")})
        except (OSError, ValueError):
            pass

    def save_state():
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            tmp = state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"pending_since": st["pending_since"], "last_fire": st["last_fire"]}))
            tmp.replace(state_file)
        except OSError:
            pass

    def config() -> dict:
        c = {**DEFAULTS, **(F.settings(core).get("autoreboot") or {})}
        c["days"] = sorted({int(d) for d in c["days"] if str(d).isdigit() and 0 <= int(d) <= 6})
        if not valid_time(c["time"]):
            c["time"] = DEFAULTS["time"]
        c["idle_minutes"] = max(1, min(120, int(c.get("idle_minutes") or 5)))
        return c

    async def samba_open_files() -> bool:
        """Samba konteynerinde acik (kilitli) dosya var mi. Bos duran bir ag surucusu baglantisi sayilmaz."""
        rc, txt = await F.sh("docker", "exec", "samba", "smbstatus", "-L", timeout=8)
        if rc != 0 or "No locked files" in txt:
            return False
        return any(ln.strip()[:1].isdigit() for ln in txt.splitlines())

    async def busy_reasons() -> list[str]:
        out = []
        me = os.getpid()
        names = {}
        shells = 0
        for pid, ppid, comm in _procs():
            if ppid == me and comm in SHELLS:
                shells += 1                      # panel terminali (pty alt sureci)
            if comm in APT_PROCS:
                names[comm] = 1
        if shells:
            out.append("Panel terminali açık")
        for port, n in _established().items():
            out.append(f"{BUSY_PORTS[port]} bağlantısı ({n})")
        if names:
            out.append("Paket güncellemesi (apt) çalışıyor")
        if getattr(core, "update_running", None) and core.update_running():
            out.append("Güncelleme sürüyor (panel)")      # docker pull vb.; yeniden baslatma yarida kesmesin
        if await samba_open_files():
            out.append("Samba'da açık dosya var")
        try:
            if F.BACKUP_DIR.exists() and any(F.BACKUP_DIR.glob("*.part")):
                out.append("Yedekleme sürüyor")
        except OSError:
            pass
        if getattr(core, "backup_busy", None) and core.backup_busy():
            out.append("Uzak yedek eşitlemesi veya geri yükleme sürüyor")
        try:
            ncpu = core.METRICS.ncpu
            if os.getloadavg()[0] > 0.6 * ncpu:
                out.append("İşlemci yoğun")
        except OSError:
            pass
        h = list(core.METRICS.hist)[-12:]
        if h:
            avg = sum(x[3] + x[4] for x in h) / len(h)
            if avg > NET_BUSY:
                out.append(f"Ağ trafiği yüksek ({int(avg / 1000)} KB/sn)")
        return out

    async def reboot_now():
        rc, out = await F.sh("shutdown", "-r", "+1", "NextLoom: otomatik yeniden başlatma", sudo=True, timeout=10, mut=True)
        if rc != 0:                               # ornegin parolasiz sudo yok: sonsuza kadar "basliyor" gorunmesin
            st["idle_since"] = 0.0
            core.audit_sys("otomatik_yeniden_baslat.hata", ("shutdown başarısız: " + out.strip())[:200])
            return
        st["firing"] = True
        core.audit_sys("otomatik_yeniden_baslat.baslat", "sunucu boşta, 1 dk sonra yeniden başlıyor")

    async def cancel_firing(why: str):
        await F.sh("shutdown", "-c", sudo=True, timeout=10, mut=True)
        st["firing"] = False
        st["idle_since"] = 0.0
        core.audit_sys("otomatik_yeniden_baslat.iptal", why)

    async def tick():
        cfg = config()
        now = dt.datetime.now()
        # sunucu zaten yeniden basladiysa bekleyeni temizle
        if st["pending_since"] and boot_time() > st["pending_since"]:
            st.update(pending_since=0, firing=False, idle_since=0.0)
            save_state()
        if not cfg["enabled"]:
            if st["pending_since"]:
                st.update(pending_since=0, firing=False, idle_since=0.0)
                save_state()
            st["reasons"] = []
            return
        # zamanlanan an geldi mi? (sunucu o andan sonra zaten yeniden basladiysa gerekmez)
        h, m = hhmm(cfg["time"])
        due = now.replace(hour=h, minute=m, second=0, microsecond=0)
        today = now.strftime("%Y-%m-%d")
        # otomatik guncelleme bekliyor/suruyorsa karar ertelenir: once guncelleme biter, "yeniden baslatma gerekli" isareti ondan sonra okunur
        upd_wait = getattr(core, "autoupdate_pending", None) and core.autoupdate_pending()
        if now.weekday() in cfg["days"] and now >= due and st["last_fire"] != today and not st["pending_since"] and not upd_wait:
            st["last_fire"] = today
            if boot_time() >= due.timestamp():
                pass                              # o saatten sonra zaten acilmis
            elif cfg["only_if_required"] and not REBOOT_FLAG.exists():
                core.audit_sys("otomatik_yeniden_baslat.atlandi", "yeniden başlatma gerekmiyor")
            else:
                st["pending_since"] = int(time.time())
                core.audit_sys("otomatik_yeniden_baslat.bekliyor", f"zaman geldi ({cfg['time']}); sunucu boşalınca yeniden başlayacak")
            save_state()
        if not st["pending_since"]:
            st["reasons"] = []
            return
        dry = getattr(F, "DRYRUN", False)
        if st["firing"] and not SCHEDULED.exists() and not dry:
            st.update(firing=False, idle_since=0.0)   # geri sayim disaridan iptal edildi (ornegin Güç kartı)
            core.audit_sys("otomatik_yeniden_baslat.iptal", "geri sayım dışarıdan iptal edildi")
        if SCHEDULED.exists() and not st["firing"]:
            return                                # baska bir kapatma zamanlanmis; karismayalim
        reasons = await busy_reasons()
        st["reasons"] = reasons
        if reasons:
            if st["firing"]:
                await cancel_firing("kullanım başladı: " + ", ".join(reasons))
            st["idle_since"] = 0.0
            return
        if st["firing"]:
            return                                # geri sayim suruyor
        if not st["idle_since"]:
            st["idle_since"] = time.time()
        if time.time() - st["idle_since"] >= cfg["idle_minutes"] * 60:
            await reboot_now()

    async def runner(app_):
        load_state()

        async def loop():
            await asyncio.sleep(45)
            while True:
                try:
                    await tick()
                except Exception as e:  # noqa: BLE001
                    core.audit_sys("otomatik_yeniden_baslat.hata", type(e).__name__)
                await asyncio.sleep(TICK)

        t = asyncio.create_task(loop())
        yield
        t.cancel()

    core.autoreboot_tick = tick                   # testler icin
    core.busy_reasons = busy_reasons              # otomatik guncelleme de ayni "bosta mi" olcutunu kullanir
    app.cleanup_ctx.append(runner)

    async def api_get(request):
        cfg = config()
        up = time.time() - boot_time()
        return web.json_response({
            **cfg,
            "next": next_run(cfg, dt.datetime.now()),
            "pending_since": st["pending_since"], "firing": st["firing"], "reasons": st["reasons"],
            "idle_for": int(time.time() - st["idle_since"]) if st["idle_since"] else 0,
            "reboot_required": REBOOT_FLAG.exists(), "uptime": int(up),
        })

    async def api_set(request):
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        if b.get("cancel"):
            if st["firing"]:
                await cancel_firing("elle iptal edildi")
            st.update(pending_since=0, idle_since=0.0, reasons=[])
            save_state()
            core.audit(request, "otomatik_yeniden_baslat.bekleyen_iptal")
            return web.json_response({"ok": True})
        days = b.get("days", [])
        if not isinstance(days, list) or not all(isinstance(d, int) and 0 <= d <= 6 for d in days):
            return F.bad("Günler 0-6 arasında olmalı.")
        if not valid_time(b.get("time", "")):
            return F.bad("Saat SS:DD biçiminde olmalı (örn. 04:00).")
        try:
            idle = int(b.get("idle_minutes", 5))
        except (TypeError, ValueError):
            return F.bad("Boşta kalma süresi sayı olmalı.")
        if not 1 <= idle <= 120:
            return F.bad("Boşta kalma süresi 1-120 dakika olmalı.")
        enabled = bool(b.get("enabled"))
        if enabled and not days:
            return F.bad("En az bir gün seçin.")
        s = F.settings(core)
        s["autoreboot"] = {"enabled": enabled, "days": sorted(set(days)), "time": b["time"], "only_if_required": bool(b.get("only_if_required")), "idle_minutes": idle}
        F.save_settings(core, s)
        if st["firing"] and not enabled:
            await cancel_firing("özellik kapatıldı")
        st.update(pending_since=0, idle_since=0.0, reasons=[])   # ayar degisince bekleyen sifirlanir
        # ayar kaydedildiginde saati bugun zaten gecmisse hemen tetiklenmesin; gecmediyse bugun calissin
        h, m = hhmm(b["time"])
        now = dt.datetime.now()
        st["last_fire"] = now.strftime("%Y-%m-%d") if now >= now.replace(hour=h, minute=m, second=0, microsecond=0) else ""
        save_state()
        core.audit(request, "otomatik_yeniden_baslat.ayar", f"{'açık' if enabled else 'kapalı'} {b['time']} günler={sorted(set(days))} boşta={idle}dk")
        return web.json_response({"ok": True})

    r.add_get("/api/autoreboot", api_get)
    r.add_post("/api/autoreboot", api_set)
