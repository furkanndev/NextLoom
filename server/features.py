"""NextLoom - ek ozellikler: hesap ayarlari, yedekler, guvenlik, ag, uyarilar, olay gunlugu, Docker bakim.

app.py tarafindan `register(app, core)` ile baglanir. `core` = app modulu (run, check_password, DATA, ...).
Hicbir parola/deger gunluge yazilmaz.
"""
import asyncio
import hashlib
import json
import os
import pwd
import re
import secrets
import shutil
import time
from pathlib import Path

from aiohttp import web

import layout

import sambacfg
from advparse import (
    can_delete_ufw_rule,
    parse_established_conns,
    parse_fail2ban_status,
    parse_ufw_numbered,
    validate_ban_ip,
    validate_ufw_rule_input,
)

HOME = Path.home()
LAYOUT = layout.paths(HOME)
EV = LAYOUT.services
ENV_FILE = Path(os.environ.get("HLP_ENV", str(EV / ".env")))
BACKUP_DIR = LAYOUT.backups
DOWNLOADS = LAYOUT.downloads
PHOTOS = LAYOUT.photos
DEPO = Path(os.environ.get("HLP_DEPO", str(layout.DEPO)))
DRYRUN = bool(os.environ.get("HLP_DRYRUN"))
SUDO = ["sudo", "-n"]
BK_SUDO = [] if os.environ.get("HLP_NO_SUDO") else SUDO
USER = pwd.getpwuid(os.getuid()).pw_name
NAME_RE = re.compile(r"^(?:nextloom|homelab)-\d{8}-\d{6}\.tar\.gz(?:\.enc)?$")   # homelab-: eski yedekler, .enc: sifreli yedekler
# calisirken kopyalanabilen duz ayar dosyalari; veritabani tutan servisler DB_SERVICES'te
DEFAULT_ITEMS = [EV / "adguard-conf", EV / "caddy", EV / "docker-compose.yml", EV / ".env",
                 EV / "samba", EV / "qbittorrent-config", EV / "tailscale-data"]
# Verisi yedek sirasinda durdurularak kopyalanan temel servisler -> yedege girmeyen (kendiliginden yeniden olusan) alt klasorler.
# Klasorler svcmanage.DATA_DIRS'ten gelir. Caddy, AdGuard, Samba ve Tailscale asla durdurulmaz: panele ve aga erisim kesilir.
DB_SERVICES = {
    "vaultwarden": (), "uptime-kuma": (), "syncthing": (), "portainer": (),
    "jellyfin": ("cache", "log", "data/transcodes"),
    "open-webui": ("cache/embedding", "cache/whisper"),   # cache/image uretilen resimlerdir, yedege girer
}
SYSTEM_ITEMS = [Path("/etc/ufw/user.rules"), Path("/etc/ufw/user6.rules")]   # panelin ekledigi guvenlik duvari kurallari
PANEL_FILES = ("auth.json", "totp.json", "monitors.json", "servers.json", "settings.json", "apps.json", "custom_apps.json", "domains.json", "shares.json", "folders.json", "removed.json", "statuspage.json", "energy.json", "nextloom-manifest.json")   # apps.json: kurulu uygulamalar + portlari
CRITICAL = ("caddy", "samba", "adguardhome")


def main_items(core):
    """Elle kurulmus servislerin ayarlari + panel ayarlari (uygulamalar haric; onlar app_plan ile gelir)."""
    extra = os.environ.get("HLP_BACKUP_ITEMS")
    base = [Path(p) for p in extra.split(os.pathsep) if p] if extra else DEFAULT_ITEMS + [core.DATA / n for n in PANEL_FILES] + SYSTEM_ITEMS
    return [p for p in base if p.exists() or p.is_symlink()]


def app_plan(core):
    """Katalogdan kurulu uygulamalarin yedek plani (catalog.backup_plan). catalog bu modulu ithal ettigi icin gec ithal edilir."""
    if os.environ.get("HLP_BACKUP_ITEMS"):
        return []
    import catalog
    return catalog.backup_plan(core)


def base_plan(core) -> list:
    """Veritabani tutan temel servislerin yedek plani (app_plan ile ayni bicim; "container": ana compose'daki konteyner adi)."""
    if os.environ.get("HLP_BACKUP_ITEMS"):
        return []
    import svcmanage   # bu modulu ithal ettigi icin gec
    out = []
    for name, caches in DB_SERVICES.items():
        paths = [EV / d for d in svcmanage.DATA_DIRS[name] if os.path.isdir(EV / d)]   # os.path: izin hatasinda False doner
        if paths:
            skip = [p / c for p in paths for c in caches]
            out.append({"id": name, "name": core.SERVICES[name]["label"], "container": name, "dir": EV, "paths": paths, "extra": [],
                        "exclude": skip, "skipped": [str(p) for p in skip if os.path.exists(p)], "stop": True})
    return out


def plan_commands(a: dict) -> tuple[str, list, list, list]:
    """Plan girdisinin (anahtar, calisiyor mu sorgusu, durdurma, baslatma) komutlari."""
    if a.get("container"):
        c = a["container"]
        return c, ["docker", "ps", "-q", "--filter", f"name=^/{c}$"], ["docker", "stop", "-t", "30", c], ["docker", "start", c]
    proj = f"hlapp-{a['id']}"
    compose = ["docker", "compose", "-p", proj, "-f", str(a["dir"] / "docker-compose.yml")]
    return proj, ["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={proj}"], [*compose, "stop"], [*compose, "start"]


def missing_members(expected: list[str], listing: list[str]) -> list[str]:
    """Arsivde hic izi olmayan yollar. tar --ignore-failed-read okuyamadigini sessizce atlar; bu denetim onu yakalar."""
    have = {x.rstrip("/") for x in listing}
    return [p for p in expected if p.rstrip("/") not in have]


def auto_backup_due(auto_hour: int, hour: int, now: float, last_ok: float | None, last_fail: float | None) -> bool:
    """Otomatik yedek zamani mi. Basarisiz denemeden sonra yarim saat beklenir: her deneme servisleri durdurur."""
    if hour != auto_hour or (last_ok and now - last_ok <= 20 * 3600):
        return False
    return not last_fail or now - last_fail >= 1800


def not_in_backup(core, plan) -> list:
    """Yedege bilerek girmeyenler (arayuzde 'bu yedekte neler yok' listesi)."""
    out = []
    if any(a["id"] == "immich" for a in plan) or PHOTOS.exists():
        out.append({"path": str(PHOTOS), "why": "Immich fotoğraf ve video kütüphanesi (çok büyük olduğu için)"})
    out.append({"path": str(DOWNLOADS), "why": "İndirilenler ve medya: filmler, müzik, kitaplar, Samba'ya koyduğunuz dosyalar"})
    for d, why in (("adguard-work", "AdGuard sorgu günlüğü ve istatistikleri (ayarları yedektedir)"),
                   ("stremio-cache", "Stremio önbelleği (kendiliğinden yeniden oluşur)"),
                   ("syncthing-data", "Syncthing'in kendi klasöründe eşitlenen dosyalar (yalnızca ayarları yedektedir)")):
        if os.path.isdir(EV / d):
            out.append({"path": str(EV / d), "why": why})
    out.append({"path": str(BACKUP_DIR), "why": "Önceki yedekler (bu klasör de aynı diskte durur)"})
    out.append({"path": "Docker imajları", "why": "Yeni sunucuda internetten yeniden indirilir"})
    out.append({"path": "Linux ve kurulu paketler", "why": "Yeni sunucuda kurulum betiğiyle yeniden kurulur"})
    return out


# ---------------------------------------------------------------- ayarlar dosyasi
def settings(core) -> dict:
    s = {"auto_backup": False, "retention": 7, "auto_hour": 4}
    try:
        s.update(json.loads((core.DATA / "settings.json").read_text()))
    except (OSError, ValueError):
        pass
    return s


def save_settings(core, s: dict):
    core.DATA.mkdir(parents=True, exist_ok=True)
    tmp = core.DATA / "settings.json.tmp"
    tmp.write_text(json.dumps(s))
    os.chmod(tmp, 0o600)
    tmp.replace(core.DATA / "settings.json")


def read_json(f: Path, default):
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def write_json(f: Path, data):
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(f)


# ---------------------------------------------------------------- samba ayarlari
def samba_paths() -> tuple[Path, Path]:
    return EV / "docker-compose.yml", EV / "samba" / "smb.conf"


def write_keeping_mode(path: Path, text: str):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="")
    os.chmod(tmp, path.stat().st_mode & 0o777)
    tmp.replace(path)


async def recreate_samba():
    return await sh("docker", "compose", "--project-directory", str(EV), "up", "-d", "--force-recreate", "--no-deps", "samba", timeout=120, mut=True)


async def samba_running() -> bool:
    """compose 'up' konteyner hemen cokse de basarili doner: birkac saniye sonra ayakta mi diye bakilir."""
    if DRYRUN:
        return True
    await asyncio.sleep(5)
    rc, out = await sh("docker", "inspect", "-f", "{{.State.Running}} {{.RestartCount}}", "samba", timeout=15)
    return rc == 0 and out.split() == ["true", "0"]


async def samba_write(old, new) -> tuple[bool, str]:
    """compose + smb.conf yazilir, Samba yeniden olusturulur; acilmazsa ikisi de eski haline doner."""
    try:
        for path, text in zip(samba_paths(), new):
            write_keeping_mode(path, text)
        rc, out = await recreate_samba()
        ok = rc == 0 and await samba_running()
    except OSError as e:
        ok, out = False, str(e)
    if not ok:
        for path, text in zip(samba_paths(), old):
            write_keeping_mode(path, text)
        await recreate_samba()
    return ok, out


# ---------------------------------------------------------------- yardimcilar
async def sh(*cmd, timeout=20, stdin: str | None = None, sudo=False, mut=False):
    """Komut calistirir. DRYRUN'da yalnizca kaydeder (testler icin)."""
    argv = ([*SUDO] if sudo else []) + list(cmd)
    if DRYRUN and mut:
        with open(os.environ.get("HLP_DRYLOG", "/tmp/nextloom-dryrun.log"), "a") as f:
            f.write(json.dumps({"argv": argv, "stdin": stdin}) + "\n")
        return 0, "(dry-run)"
    try:
        proc = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.PIPE if stdin is not None else None,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                                                    env={**os.environ, "LC_ALL": "C"})
    except (FileNotFoundError, PermissionError):   # komut bu sunucuda yok
        return 127, f"{cmd[0]}: komut bulunamadı"
    try:
        out, _ = await asyncio.wait_for(proc.communicate(stdin.encode() if stdin is not None else None), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 124, "zaman aşımı"
    return proc.returncode, out.decode(errors="replace")


async def reauth(core, request, pw: str):
    """Hassas islemler icin panel parolasini yeniden dogrular (ayni kilit sayaci)."""
    ip = core.client_ip(request)
    cnt, until = core.FAILS.get(ip, (0, 0.0))
    if until > time.time():
        raise web.HTTPTooManyRequests(text=json.dumps({"error": "Çok fazla deneme."}), content_type="application/json")
    if not pw:   # bos alan parola denemesi sayilmaz
        raise web.HTTPBadRequest(text=json.dumps({"error": "Panel parolasını girin."}), content_type="application/json")
    ok = await asyncio.get_running_loop().run_in_executor(None, core.check_password, pw)
    if not ok:
        cnt += 1
        core.FAILS[ip] = (cnt, time.time() + (300 if cnt >= 5 else 0))
        raise web.HTTPUnauthorized(text=json.dumps({"error": "Panel parolası hatalı."}), content_type="application/json")
    core.FAILS.pop(ip, None)


def bad(msg, status=400):
    return web.json_response({"error": msg}, status=status)


def valid_new_password(p: str, minlen=8):
    if not isinstance(p, str) or len(p) < minlen:
        return f"Parola en az {minlen} karakter olmalı."
    if len(p) > 128 or "\n" in p or "\r" in p or "\x00" in p:
        return "Parolada satır sonu karakteri olamaz (en çok 128 karakter)."
    return None


# ---------------------------------------------------------------- hesap ayarlari
def register(app, core):
    r = app.router
    audit = core.audit

    def device_name(ua: str) -> str:
        """User-Agent'tan okunabilir cihaz/tarayici adi."""
        u = ua or ""
        if "NextLoom" in u or "pywebview" in u.lower():
            os_ = "Masaüstü uygulaması"
        elif "iPhone" in u:
            os_ = "iPhone"
        elif "iPad" in u:
            os_ = "iPad"
        elif "Android" in u:
            os_ = "Android"
        elif "Windows" in u:
            os_ = "Windows"
        elif "Mac OS X" in u or "Macintosh" in u:
            os_ = "Mac"
        elif "CrOS" in u:
            os_ = "ChromeOS"
        elif "Linux" in u:
            os_ = "Linux"
        else:
            os_ = "Bilinmeyen cihaz"
        for key, name in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("CriOS", "Chrome"), ("FxiOS", "Firefox"), ("Chrome/", "Chrome"), ("Safari/", "Safari")):
            if key in u:
                return f"{os_} · {name}"
        return os_

    def session_list(request):
        mine = request.cookies.get("hl_session")
        now = time.time()
        out = []
        for tok, exp in list(core.SESSIONS.items()):
            if exp <= now:
                continue
            m = core.SESSION_META.get(tok) or {}
            out.append({"id": hashlib.sha256(tok.encode()).hexdigest()[:12], "current": tok == mine, "ip": m.get("ip", "?"),
                        "device": device_name(m.get("ua", "")), "login": m.get("t"), "seen": m.get("seen"), "expires": int(exp)})
        out.sort(key=lambda x: (not x["current"], -(x["seen"] or 0)))
        return out

    samba_lock = asyncio.Lock()   # iki kayit ayni dosyalarin ustune yazmasin

    async def settings_info(request):
        s = settings(core)
        return web.json_response({"linux_user": USER, "sessions": len([1 for e in core.SESSIONS.values() if e > time.time()]),
                                  "session_list": session_list(request),
                                  "env_file": ENV_FILE.exists(), "compose_dir": str(EV), "auto_backup": s["auto_backup"],
                                  "retention": s["retention"]})

    async def set_panel_password(request):
        b = await request.json()
        await reauth(core, request, b.get("current", ""))
        err = valid_new_password(b.get("new", ""), 10)
        if err:
            return bad(err)
        if hasattr(core, "check_viewer") and core.viewer_configured() and \
                await asyncio.get_running_loop().run_in_executor(None, core.check_viewer, b["new"]):
            return bad("Panel parolası salt okunur kullanıcının parolasıyla aynı olamaz.")
        salt = secrets.token_bytes(16)
        core.DATA.mkdir(parents=True, exist_ok=True)
        tmp = core.DATA / "auth.json.tmp"
        tmp.write_text(json.dumps({"salt": salt.hex(), "hash": core._hash(b["new"], salt).hex()}))
        os.chmod(tmp, 0o600)
        tmp.replace(core.DATA / "auth.json")
        mine = request.cookies.get("hl_session")
        for t in list(core.SESSIONS):
            if t != mine:
                core.SESSIONS.pop(t, None)
                core.SESSION_META.pop(t, None)
        audit(request, "ayar.panel_parolasi", "değiştirildi; diğer oturumlar kapatıldı")
        return web.json_response({"ok": True})

    async def set_linux_password(request):
        b = await request.json()
        await reauth(core, request, b.get("panel_password", ""))
        err = valid_new_password(b.get("new", ""), 8)
        if err:
            return bad(err)
        if ":" in USER:
            return bad("Geçersiz kullanıcı.")
        rc, out = await sh("chpasswd", stdin=f"{USER}:{b['new']}\n", sudo=True, mut=True)
        audit(request, "ayar.linux_parolasi", f"kullanıcı {USER}: {'tamam' if rc == 0 else 'hata'}")
        if rc != 0:
            return bad("Parola değiştirilemedi: " + out.strip()[:200], 500)
        return web.json_response({"ok": True})

    def samba_removed():
        import svcmanage   # gec ithal: svcmanage bu modulu ithal eder
        return "samba" in svcmanage.removed(core)

    async def set_samba_password(request):
        b = await request.json()
        await reauth(core, request, b.get("panel_password", ""))
        if samba_removed():
            return bad("Samba kaldırılmış; önce Servisler sayfasında 'Geri kur' deyin.", 409)
        new = b.get("new", "")
        err = valid_new_password(new, 8)
        if err:
            return bad(err)
        if "'" in new:
            return bad("Samba parolasında tek tırnak (') kullanılamaz.")
        lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
        out, done = [], False
        for ln in lines:
            if re.match(r"^\s*SMB_PASSWORD\s*=", ln):
                out.append(f"SMB_PASSWORD='{new}'")
                done = True
            else:
                out.append(ln)
        if not done:
            out.append(f"SMB_PASSWORD='{new}'")
        tmp = ENV_FILE.with_name(ENV_FILE.name + ".tmp")
        tmp.write_text("\n".join(out) + "\n")
        os.chmod(tmp, 0o600)
        tmp.replace(ENV_FILE)
        rc, o = await sh("docker", "compose", "--project-directory", str(EV), "up", "-d", "--force-recreate", "--no-deps", "samba", timeout=120, mut=True)
        audit(request, "ayar.samba_parolasi", "tamam" if rc == 0 else "hata")
        if rc != 0:
            return bad("Samba yeniden oluşturulamadı: " + o.strip()[-200:], 500)
        return web.json_response({"ok": True})

    def samba_texts():
        return [p.read_text(encoding="utf-8") for p in samba_paths()]

    async def samba_info(request):
        try:
            current = sambacfg.state(*samba_texts())
        except (OSError, ValueError):
            current = None
        shared = sambacfg.disk_shares(samba_texts()[1]) if current is not None else []
        return web.json_response({"available": current is not None, **(current or {"user": "", "depo": False}), "depo_available": DEPO.is_dir(), "disks": shared})

    async def set_samba(request):
        b = await request.json()
        await reauth(core, request, str(b.get("panel_password", "")))
        if samba_removed():
            return bad("Samba kaldırılmış; önce Servisler sayfasında 'Geri kur' deyin.", 409)
        user, depo = b.get("user"), b.get("depo") is True
        if depo and not DEPO.is_dir():
            return bad("Bu sunucuda /depo diski yok.")
        async with samba_lock:
            try:
                old = samba_texts()
                new = sambacfg.apply(*old, user, depo)
            except OSError:
                return bad("Samba ayar dosyaları okunamadı.")
            except ValueError as e:
                return bad(str(e))
            ok, out = await samba_write(old, new)
        audit(request, "ayar.samba", f"kullanıcı {user}, depo {'açık' if depo else 'kapalı'}: {'tamam' if ok else 'hata'}")
        if not ok:
            return bad("Samba yeni ayarla açılmadı; eski ayarlar geri yüklendi. " + out.strip()[-200:], 500)
        return web.json_response({"ok": True})

    async def revoke_sessions(request):
        mine = request.cookies.get("hl_session")
        n = 0
        for t in list(core.SESSIONS):
            if t != mine:
                core.SESSIONS.pop(t, None)
                core.SESSION_META.pop(t, None)
                n += 1
        audit(request, "ayar.oturumlar_kapatildi", f"{n} oturum")
        return web.json_response({"ok": True, "closed": n})

    async def revoke_one(request):
        b = await request.json()
        sid = str(b.get("id", ""))
        mine = request.cookies.get("hl_session")
        for t in list(core.SESSIONS):
            if hashlib.sha256(t.encode()).hexdigest()[:12] == sid:
                if t == mine:
                    return bad("Kendi oturumunuzu kapatmak için Çıkış düğmesini kullanın.")
                core.SESSIONS.pop(t, None)
                core.SESSION_META.pop(t, None)
                audit(request, "ayar.oturum_kapatildi", "tek oturum")
                return web.json_response({"ok": True})
        return bad("Oturum bulunamadı.", 404)

    r.add_post("/api/settings/revoke-session", revoke_one)
    r.add_get("/api/settings/info", settings_info)
    r.add_post("/api/settings/panel-password", set_panel_password)
    r.add_post("/api/settings/linux-password", set_linux_password)
    r.add_post("/api/settings/samba-password", set_samba_password)
    r.add_get("/api/settings/samba", samba_info)
    r.add_post("/api/settings/samba", set_samba)
    import diskapi   # gec ithal: diskapi bu modulu ithal eder
    diskapi.register(app, core, samba_lock)
    r.add_post("/api/settings/revoke-sessions", revoke_sessions)

    # ------------------------------------------------------------ olay gunlugu
    async def api_audit(request):
        """Olay gunlugu. q: ayrinti/islem/IP icinde arama, cat: islem onegi (servis, yedek ...),
        since: bu zamandan (unix sn) sonrasi. Aramada arsivlenmis audit.log.1 de okunur."""
        q = request.query
        try:
            lim = max(10, min(1000, int(q.get("limit", "200"))))
            since = int(q.get("since", "0") or 0)
        except ValueError:
            lim, since = 200, 0
        needle = q.get("q", "").strip().casefold()[:80]
        cat = q.get("cat", "").strip()[:30]
        filtered = bool(needle or cat or since)
        lines = []
        for f in ((core.DATA / "audit.log.1", core.DATA / "audit.log") if filtered else (core.DATA / "audit.log",)):
            if f.exists():
                lines += f.read_text(errors="replace").splitlines()
        rows = []
        for ln in reversed(lines):
            if len(rows) >= lim:
                break
            try:
                row = json.loads(ln)
            except ValueError:
                continue
            if since and row.get("t", 0) < since:
                continue
            act = str(row.get("action", ""))
            if cat and act.split(".")[0] != cat:
                continue
            if needle and needle not in " ".join((act, str(row.get("detail", "")), str(row.get("ip", "")))).casefold():
                continue
            ua = row.pop("ua", "")
            row["device"] = device_name(ua) if ua else ""
            dev = row["device"]
            where = (dev + " cihazından, " if dev else "") + f"{row.get('ip', '?')} adresinden"
            act = row.get("action", "")
            if act == "giris.basarili" and not row.get("detail"):
                row["detail"] = f"Panele {where} giriş yapıldı"
            elif act == "giris.basarisiz":
                row["detail"] = f"Panele {where} hatalı parola denendi ({row.get('detail', '')})".replace(" ()", "")
            elif act == "giris.izleyici":
                row["detail"] = f"Salt okunur kullanıcı {where} giriş yaptı"
            rows.append(row)
        return web.json_response(rows)

    r.add_get("/api/audit", api_audit)

    # ------------------------------------------------------------ yedekler
    job = {"state": "idle", "name": None, "started": 0, "error": None, "warnings": [], "step": None}
    tokens: dict[str, tuple[str, float]] = {}
    status_file = core.DATA / "backup-status.json"     # son yedegin sonucu: panel yeniden baslasa da uyari kaybolmasin
    stopped_file = core.DATA / "backup-stopped.json"   # yedek icin durdurulanlar: panel yarida kapanirsa acilista geri baslatilir

    def save_status(ok: bool, error: str | None = None, warnings=()):
        last.clear()
        last.update(ok=ok, error=error, warnings=list(warnings), at=int(time.time()))
        try:
            write_json(status_file, last)
        except OSError:   # disk dolu olabilir: uyari bellekteki sonuctan yine cikar
            pass

    def mark_stopped(key: str, on: bool):
        left = [k for k in read_json(stopped_file, []) if k != key] + ([key] if on else [])
        if left:
            write_json(stopped_file, left)
        else:
            stopped_file.unlink(missing_ok=True)

    last = read_json(status_file, {})   # son yedegin sonucu
    if last:
        job.update(state="idle" if last.get("ok") else "error", error=last.get("error"), warnings=last.get("warnings") or [])
    core.backup_running = lambda: job["state"] == "running"

    def list_backups():
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(BACKUP_DIR, 0o700)
        out = []
        for p in BACKUP_DIR.iterdir():
            if NAME_RE.match(p.name):
                st = p.stat()
                out.append({"name": p.name, "size": st.st_size, "mtime": int(st.st_mtime)})
        out.sort(key=lambda x: x["mtime"], reverse=True)
        return out

    core.list_backups = list_backups
    core.backup_last = lambda: dict(last)   # son yedek denemesinin sonucu: ok, error, warnings, at

    def prune_old():
        keep = max(1, int(settings(core)["retention"]))
        for b in list_backups()[keep:]:
            try:
                (BACKUP_DIR / b["name"]).unlink()
            except OSError:
                pass

    async def write_manifest():
        """Baska sunucuya tasirken gereken bilgiler: kullanici, ana dizin, IP, o an calisan konteynerler."""
        rc, out = await sh("docker", "ps", "--format", "{{.Names}}", timeout=15)
        running = [x.strip() for x in out.splitlines() if re.match(r"^[A-Za-z0-9_.-]+$", x.strip())] if rc == 0 else []
        rc, out = await sh("ip", "route", "get", "1.1.1.1", timeout=8)
        m = re.search(r"\bsrc (\d+\.\d+\.\d+\.\d+)", out) if rc == 0 else None
        core.DATA.mkdir(parents=True, exist_ok=True)
        f = core.DATA / "nextloom-manifest.json"
        f.write_text(json.dumps({"version": 1, "user": USER, "home": str(HOME), "ip": m.group(1) if m else "", "running": running}))
        os.chmod(f, 0o600)

    async def do_backup(reason: str, request=None):
        """Arsiv dort adimda olusur: (1) servis/panel ayarlari, uygulamalar calisirken; (2) veritabani tutan her temel servisin ve
        kurulu uygulamanin verisi, birkac saniye durdurulmus halde (tar -r ile ekleme); (3) gzip; (4) denetim: sikistirma
        saglam mi, planlanan her yol arsivde mi.

        Neden durdurma? Katalog uygulamalarinin neredeyse hepsi SQLite (ChartFools portfolio.db, Memos, Gitea...) ya da Postgres
        (Immich) kullanir. Calisan bir veritabani dosyasini tar ile kopyalamak yarim yazilmis sayfalar ve -wal dosyasiyla
        uyumsuz bir kopya uretebilir. Alternatifler: `sqlite3 .backup` icin CLI sunucuda kurulu olmayabilir ve her uygulamanin veritabani
        adini bilmeyi gerektirir; Immich icin pg_dumpall ise geri yuklemeyi elle psql adimina cevirir. Kisa durdurma tek ve
        genel yontemdir: tum veri tipleri (SQLite, Postgres, JSON, Git depolari) tutarli kopyalanir, geri yukleme "arsivi ac,
        compose up" kadar basittir (Immich'in Postgres imaji sabit surume baglidir, veri klasoru aynen calisir).
        Kesinti uygulama basina genelde birkac saniyedir ve gece otomatik yedekte fark edilmez.
        """
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(BACKUP_DIR, 0o700)
        name = time.strftime("nextloom-%Y%m%d-%H%M%S.tar.gz")
        tarp = BACKUP_DIR / (name + ".part.tar")
        gz = BACKUP_DIR / (name + ".part.tar.gz")
        job.update(state="running", name=name, started=int(time.time()), error=None, warnings=[], step="Ayarlar arşivleniyor...")
        low = ["nice", "-n", "19", "ionice", "-c", "3", *BK_SUDO]

        def rel(paths):
            return [str(p.relative_to("/")) if p.is_absolute() else str(p) for p in paths]

        async def tar(mode, paths, excludes=()):
            files = rel(paths) or ["-T", "/dev/null"]   # bos arsiv de gecerli olsun
            rc, out = await sh(*low, "tar", mode, str(tarp), "--ignore-failed-read", "--warning=no-file-changed",
                               *[f"--exclude={x}" for x in excludes], "-C", "/", *files, timeout=1800, mut=True)
            if not DRYRUN and rc not in (0, 1):  # tar 1 = dosya degisti uyarisi
                raise RuntimeError(out.strip()[-300:] or f"tar kodu {rc}")

        try:
            await write_manifest()
            main, plan = main_items(core), base_plan(core) + app_plan(core)
            extra = [p for a in plan for p in a["extra"]]   # derleme kaynaklari: bagimlilik/derleme ciktilari yeniden uretilir
            await tar("-cf", main + extra, [f"{x}/{d}" for x in rel(extra) for d in ("node_modules", ".next")])
            for a in plan:
                key, ps_cmd, stop_cmd, start_cmd = plan_commands(a)
                was = False
                if a["stop"]:
                    rc, out = await sh(*ps_cmd, timeout=15)
                    was = DRYRUN or (rc == 0 and bool(out.strip()))
                    if rc != 0 and not DRYRUN:
                        job["warnings"].append(f"{a['name']} durumu okunamadı; verisi durdurulmadan kopyalandı.")
                try:
                    if was:
                        job.update(step=f"{a['name']} kısa süreliğine durduruldu, verisi kopyalanıyor...")
                        mark_stopped(key, True)
                        rc, out = await sh(*stop_cmd, timeout=180, mut=True)
                        if rc != 0:
                            raise RuntimeError(f"{a['name']} durdurulamadı, verisi tutarlı kopyalanamaz: " + out.strip()[-200:])
                    else:
                        job.update(step=f"{a['name']} verisi kopyalanıyor...")
                    await tar("-rf", a["paths"], rel(a.get("exclude", [])))
                finally:
                    if was:
                        rc, out = await sh(*start_cmd, timeout=300, mut=True)
                        mark_stopped(key, False)
                        if rc != 0:
                            job["warnings"].append(f"{a['name']} yedekten sonra yeniden başlatılamadı; Servisler sayfasından başlatın.")
                            core.audit_sys("yedek.uyari", f"{a['id']} yeniden baslatilamadi")
            job.update(step="Sıkıştırılıyor...")
            rc, out = await sh(*low, "gzip", "-f", str(tarp), timeout=1800, mut=True)
            if DRYRUN:
                gz.write_bytes(b"dry-run")
            elif rc != 0:
                raise RuntimeError("gzip: " + (out.strip()[-300:] or f"kod {rc}"))
            if BK_SUDO and not DRYRUN:
                await sh("chown", f"{USER}:{USER}", str(gz), sudo=True, mut=True)
            os.chmod(gz, 0o600)
            if not DRYRUN:
                job.update(step="Arşiv denetleniyor...")
                rc, out = await sh(*low, "gzip", "-t", str(gz), timeout=1800)
                rc_l, listing = await sh(*low, "tar", "--quoting-style=literal", "-tf", str(gz), timeout=1800)
                if rc != 0 or rc_l != 0:
                    raise RuntimeError("Arşiv denetimden geçmedi: " + ((out if rc else listing).strip()[-200:] or "dosya bozuk"))
                for p in missing_members(rel(main + extra + [p for a in plan for p in a["paths"]]), listing.splitlines()):
                    job["warnings"].append(f"Yedeğe girmedi (okunamadı): /{p}")
            enc_cfg = settings(core).get("backup_encrypt") or {}
            key_file = core.DATA / "backup.key"
            final_name = name
            final_src = gz
            if enc_cfg.get("enabled") and key_file.is_file():
                job.update(step="Yedek şifreleniyor...")
                enc_p = BACKUP_DIR / (name + ".part.enc")
                if DRYRUN:
                    enc_p.write_bytes(b"dry-run-enc")
                else:
                    rc_e, out_e = await sh(
                        "openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "100000", "-salt",
                        "-in", str(gz), "-out", str(enc_p), "-pass", f"file:{key_file}",
                        timeout=1800, mut=True,
                    )
                    if rc_e != 0:
                        raise RuntimeError("Şifreleme başarısız: " + (out_e.strip()[-200:] or f"kod {rc_e}"))
                    rc_e, out_e = await sh(   # sifreli dosya anahtarla geri acilabiliyor mu
                        "bash", "-c", 'set -o pipefail; openssl enc -d -aes-256-cbc -pbkdf2 -iter 100000 -in "$1" -pass "file:$2" | gzip -t',
                        "denetim", str(enc_p), str(key_file), timeout=1800)
                    if rc_e != 0:
                        raise RuntimeError("Şifreli yedek geri açılamadı: " + (out_e.strip()[-200:] or f"kod {rc_e}"))
                gz.unlink(missing_ok=True)
                os.chmod(enc_p, 0o600)
                final_name = name + ".enc"
                final_src = enc_p
            final_src.replace(BACKUP_DIR / final_name)
            prune_old()
            job.update(state="done", step=None)
            save_status(True, warnings=job["warnings"])
            core.audit(request, "yedek.olusturuldu", f"{final_name} ({reason})") if request else core.audit_sys("yedek.olusturuldu", f"{final_name} ({reason})")
            if getattr(core, "backup_post_hook", None):
                await core.backup_post_hook()
        except Exception as e:  # noqa: BLE001
            job.update(state="error", error=str(e)[:300], step=None)
            for p in (tarp, gz, BACKUP_DIR / (name + ".part.enc")):
                try:
                    p.unlink()
                except OSError:
                    pass
            core.audit_sys("yedek.hata", str(e)[:200])
            save_status(False, job["error"] or type(e).__name__, job["warnings"])

    async def backups_get(request):
        s = settings(core)
        plan = app_plan(core)

        def shown(items):
            return [{"id": a["id"], "name": a["name"], "paths": [str(p) for p in a["extra"] + a["paths"]],
                     "skipped": a["skipped"], "stop": a["stop"]} for a in items]
        total = sum(b["size"] for b in list_backups())
        return web.json_response({"items": list_backups(), "job": job, "auto_backup": s["auto_backup"], "retention": s["retention"],
                                  "auto_hour": s["auto_hour"], "dir": str(BACKUP_DIR), "total": total,
                                  "encrypt_enabled": bool((s.get("backup_encrypt") or {}).get("enabled")),
                                  "encrypt_key_set": (core.DATA / "backup.key").is_file(),
                                  "remote": s.get("backup_remote") or {"mode": "", "retention": 7},
                                  "sync": getattr(core, "backup_sync_state", {"state": "idle"}),
                                  "includes": [str(p) for p in main_items(core)],
                                  "services": shown(base_plan(core)),
                                  "apps": shown(plan),
                                  "excludes": not_in_backup(core, plan)})

    async def backups_run(request):
        if job["state"] == "running":
            return bad("Yedekleme zaten sürüyor.", 409)
        asyncio.create_task(do_backup("elle", request))
        await asyncio.sleep(0.2)
        return web.json_response({"ok": True})

    async def trigger_backup(reason: str = "telegram") -> tuple[bool, str]:
        if job["state"] == "running":
            return False, "Yedekleme zaten sürüyor."
        asyncio.create_task(do_backup(reason, None))
        return True, "Yedekleme başlatıldı."

    core.trigger_backup = trigger_backup

    async def backups_settings(request):
        b = await request.json()
        s = settings(core)
        if "auto_backup" in b:
            s["auto_backup"] = bool(b["auto_backup"])
        if "retention" in b:
            s["retention"] = max(1, min(60, int(b["retention"])))
        if "auto_hour" in b:
            try:
                s["auto_hour"] = int(b["auto_hour"])
            except (TypeError, ValueError):
                return bad("Saat 0-23 arasında olmalı.")
            if not 0 <= s["auto_hour"] <= 23:
                return bad("Saat 0-23 arasında olmalı.")
        save_settings(core, s)
        audit(request, "yedek.ayar", f"otomatik={s['auto_backup']} saklama={s['retention']} saat={s['auto_hour']}")
        return web.json_response({"ok": True})

    async def backups_token(request):
        b = await request.json()
        name = b.get("name", "")
        if not NAME_RE.match(name) or not (BACKUP_DIR / name).is_file():
            return bad("Yedek bulunamadı.", 404)
        await reauth(core, request, b.get("password", ""))
        tok = secrets.token_urlsafe(24)
        tokens[tok] = (name, time.time() + 60)
        audit(request, "yedek.indirme_izni", name)
        return web.json_response({"token": tok})

    async def backups_download(request):
        tok = request.query.get("token", "")
        name, exp = tokens.pop(tok, (None, 0))
        if not name or exp < time.time():
            raise web.HTTPForbidden()
        # FileResponse .gz dosyasina "Content-Encoding: gzip" ekler; tarayici da acip duz tar'i .tar.gz adiyla kaydeder.
        path = BACKUP_DIR / name
        resp = web.StreamResponse(headers={"Content-Type": "application/octet-stream", "Content-Disposition": f'attachment; filename="{name}"'})
        resp.content_length = path.stat().st_size
        await resp.prepare(request)
        with open(path, "rb") as f:
            while chunk := await asyncio.get_running_loop().run_in_executor(None, f.read, 1 << 20):
                await resp.write(chunk)
        await resp.write_eof()
        return resp

    async def backups_delete(request):
        b = await request.json()
        name = b.get("name", "")
        if not NAME_RE.match(name):
            return bad("Geçersiz ad.")
        try:
            (BACKUP_DIR / name).unlink()
        except FileNotFoundError:
            return bad("Yedek bulunamadı.", 404)
        audit(request, "yedek.silindi", name)
        return web.json_response({"ok": True})

    r.add_get("/api/backups", backups_get)
    r.add_post("/api/backups/run", backups_run)
    r.add_post("/api/backups/settings", backups_settings)
    r.add_post("/api/backups/token", backups_token)
    r.add_get("/api/backups/download", backups_download)
    r.add_post("/api/backups/delete", backups_delete)

    def clear_interrupted():
        """Panel yedek sirasinda kapandiysa yarim dosyalar diski doldurmasin, kullanici da haberdar olsun."""
        left = list(BACKUP_DIR.glob("nextloom-*.part.*")) if BACKUP_DIR.is_dir() else []
        for p in left:
            p.unlink(missing_ok=True)
        if left:
            job.update(state="error", error="Yedek yarıda kaldı: panel ya da sunucu yeniden başladı.", warnings=[])
            save_status(False, job["error"])

    async def restart_stopped():
        """Yarida kalan yedegin durdurdugu servisleri geri baslatir (acilista Docker hazir olmayabilir: birkac kez denenir)."""
        n = 0
        while keys := read_json(stopped_file, []):
            if job["state"] == "running":   # suren yedegin durdurduklarina karisma, bitince bak
                await asyncio.sleep(30)
                continue
            n += 1
            starts = {k: start for k, _, _, start in map(plan_commands, base_plan(core) + app_plan(core))}
            for k in keys:
                rc = (await sh(*starts[k], timeout=300, mut=True))[0] if k in starts else 0
                if rc == 0 or n >= 10:
                    mark_stopped(k, False)
                    core.audit_sys("yedek.uyari", f"{k}: yarıda kalan yedekten sonra " + ("yeniden başlatıldı" if rc == 0 else "başlatılamadı"))
            if stopped_file.exists():
                await asyncio.sleep(30)

    async def scheduler(app_):
        clear_interrupted()

        async def loop():
            try:
                await restart_stopped()
            except Exception as e:  # noqa: BLE001
                core.audit_sys("yedek.zamanlayici_hata", str(e)[:200])
            while True:
                await asyncio.sleep(60)
                try:
                    s = settings(core)
                    if not s["auto_backup"] or job["state"] == "running":
                        continue
                    done = list_backups()
                    if auto_backup_due(int(s["auto_hour"]), time.localtime().tm_hour, time.time(),
                                       done[0]["mtime"] if done else None, None if last.get("ok", True) else last.get("at")):
                        await do_backup("otomatik")
                except Exception as e:  # noqa: BLE001
                    core.audit_sys("yedek.zamanlayici_hata", str(e)[:200])

        t = asyncio.create_task(loop())
        yield
        t.cancel()

    app.cleanup_ctx.append(scheduler)

    # ------------------------------------------------------------ guvenlik
    sec_cache = {"t": 0.0, "data": None}

    async def collect_security():
        res = {}
        # guncellemeler
        rc, out = await sh("apt", "list", "--upgradable", timeout=40)
        lines = [ln for ln in out.splitlines() if "/" in ln and "upgradable" in ln]
        res["updates"] = len(lines)
        res["security_updates"] = len([ln for ln in lines if "security" in ln.lower()])
        res["reboot_required"] = Path("/var/run/reboot-required").exists()
        # ufw
        rc, out_num = await sh("ufw", "status", "numbered", sudo=True)
        _, out_verb = await sh("ufw", "status", "verbose", sudo=True)
        ufw_num = parse_ufw_numbered(out_num)
        ufw_verb = parse_ufw_numbered(out_verb)
        res["ufw_sudo_ok"] = rc == 0
        res["ufw_active"] = ufw_num["active"] or ufw_verb["active"]
        res["ufw_default_in"] = ufw_verb["default_in"]
        res["ufw_rules"] = ufw_num["rules"]
        res["ufw_open_any"] = ufw_num["open_any"]
        # sshd
        rc, out = await sh("sshd", "-T", sudo=True)
        ssh = {}
        for ln in out.splitlines():
            k, _, v = ln.partition(" ")
            if k in ("passwordauthentication", "permitrootlogin", "pubkeyauthentication", "port"):
                ssh[k] = v
        res["ssh"] = ssh
        # sudo
        rc, out = await sh("sudo", "-n", "-l", timeout=8)
        res["sudo_nopasswd_all"] = "NOPASSWD: ALL" in out
        # fail2ban
        rc, out = await sh("systemctl", "is-active", "fail2ban", timeout=5)
        res["fail2ban"] = out.strip() == "active"
        f2b_jails = []
        if res["fail2ban"] and shutil.which("fail2ban-client"):
            rc_j, out_j = await sh("fail2ban-client", "status", sudo=True, timeout=6)
            if rc_j == 0:
                parsed_base = parse_fail2ban_status(out_j, {})
                jouts = {}
                for j in parsed_base:
                    rc_x, out_x = await sh("fail2ban-client", "status", j["jail"], sudo=True, timeout=6)
                    if rc_x == 0:
                        jouts[j["jail"]] = out_x
                f2b_jails = parse_fail2ban_status(out_j, jouts)
        res["fail2ban_jails"] = f2b_jails
        # aktif baglantilar
        rc_c, out_c = await sh("ss", "-H", "-tnp", "state", "established", sudo=True, timeout=6)
        if rc_c != 0:
            rc_c, out_c = await sh("ss", "-H", "-tn", "state", "established", timeout=6)
        res["connections"] = parse_established_conns(out_c) if rc_c == 0 else []
        # basarisiz girisler
        rc, out = await sh("journalctl", "-u", "ssh", "-u", "sshd", "--since", "7 days ago", "--no-pager", "-q", timeout=20)
        fails = [ln for ln in out.splitlines() if "Failed password" in ln or "Invalid user" in ln]
        ips: dict[str, int] = {}
        for ln in fails:
            m = re.search(r"from (\S+)", ln)
            if m:
                ips[m.group(1)] = ips.get(m.group(1), 0) + 1
        res["failed_logins"] = len(fails)
        res["failed_ips"] = sorted(ips.items(), key=lambda x: -x[1])[:8]
        # dinleyen portlar
        rc, out = await sh("ss", "-tlnH", timeout=8)
        ports = {}
        for ln in out.splitlines():
            c = ln.split()
            if len(c) >= 4:
                addr, _, port = c[3].rpartition(":")
                local = addr.startswith("127.") or addr in ("[::1]", "::1")
                ports.setdefault(port, local)
                ports[port] = ports[port] and local
        res["ports"] = sorted(({"port": int(p), "local": v} for p, v in ports.items() if p.isdigit()), key=lambda x: x["port"])
        rc, out = await sh("who", timeout=5)
        sess = []
        for ln in out.splitlines():
            c = ln.split()
            if len(c) < 2:
                continue
            m = re.search(r"\(([^)]*)\)\s*$", ln)
            kind = "SSH" if c[1].startswith("pts/") else "Yerel ekran" if c[1].startswith(("tty", ":")) else c[1]
            sess.append({"user": c[0], "tty": c[1], "kind": kind, "from": m.group(1) if m else "", "since": " ".join(c[2:4])})
        res["sessions"] = sess[:15]
        res["t"] = int(time.time())
        return res

    async def security_get(request):
        force = request.query.get("force") == "1"
        if force or not sec_cache["data"] or time.time() - sec_cache["t"] > 300:
            sec_cache["data"] = await collect_security()
            sec_cache["t"] = time.time()
        return web.json_response(sec_cache["data"])

    async def _ssh_and_panel_ports() -> tuple[int, int]:
        ssh_p = 22
        rc, out = await sh("sshd", "-T", sudo=True, timeout=6)
        if rc == 0:
            for ln in out.splitlines():
                if ln.startswith("port "):
                    p = ln.split()[1]
                    if p.isdigit():
                        ssh_p = int(p)
                        break
        pub_p = int(os.environ.get("HLP_PUBPORT", "18000"))
        return ssh_p, pub_p

    async def _ensure_lan_access() -> None:
        import catalog
        ssh_p, pub_p = await _ssh_and_panel_ports()
        srcs = await catalog.lan_sources()
        for port, cmt in ((ssh_p, "SSH-NextLoom"), (pub_p, "NextLoom")):
            for src in srcs:
                await sh("ufw", "allow", "from", src, "to", "any", "port", str(port), "proto", "tcp", "comment", cmt, sudo=True, timeout=10, mut=True)

    async def api_ufw_toggle(request):
        try:
            b = await request.json()
        except Exception:
            return bad("Geçersiz istek.")
        enable = bool(b.get("enable"))
        await reauth(core, request, str(b.get("password", "")))
        if enable:
            await _ensure_lan_access()
            rc, out = await sh("ufw", "--force", "enable", sudo=True, timeout=15, mut=True)
        else:
            rc, out = await sh("ufw", "disable", sudo=True, timeout=15, mut=True)
        if rc != 0:
            return bad(out.strip()[:200] or "UFW komutu başarısız.", 403)
        sec_cache["data"] = None
        audit(request, "guvenlik.ufw", "etkin" if enable else "kapalı")
        return web.json_response({"ok": True})

    async def api_ufw_rule(request):
        try:
            b = await request.json()
        except Exception:
            return bad("Geçersiz istek.")
        op = str(b.get("op") or "")
        if op not in ("add", "delete", "restrict_lan"):
            return bad("Geçersiz işlem.")

        if op == "add":
            err, parsed = validate_ufw_rule_input(
                b.get("port", ""), b.get("proto", "tcp"), b.get("action", "allow"),
                b.get("scope", "lan"), b.get("cidr", ""), b.get("comment", ""),
            )
            if err:
                return bad(err)
            await reauth(core, request, str(b.get("password", "")))
            import catalog
            sources = await catalog.lan_sources() if parsed["scope"] == "lan" else ([parsed["cidr"]] if parsed["scope"] == "cidr" else [None])
            for src in sources:
                args = ["ufw", parsed["action"]]
                if src:
                    args += ["from", src]
                args += ["to", "any", "port", parsed["port"], "proto", parsed["proto"]]
                if parsed["comment"]:
                    args += ["comment", parsed["comment"]]
                rc, out = await sh(*args, sudo=True, timeout=10, mut=True)
                if rc != 0:
                    return bad(out.strip()[:200] or "Kural eklenemedi.", 403)
            sec_cache["data"] = None
            audit(request, "guvenlik.ufw_ekle", f"{parsed['action']} {parsed['port']}/{parsed['proto']} ({parsed['scope']})")
            return web.json_response({"ok": True})

        try:
            num = int(b.get("num"))
        except (TypeError, ValueError):
            return bad("Geçersiz kural numarası.")
        exp_to = str(b.get("to") or "")
        exp_act = str(b.get("action") or "")
        exp_from = str(b.get("from") or "")
        await reauth(core, request, str(b.get("password", "")))

        rc_u, out_u = await sh("ufw", "status", "numbered", sudo=True, timeout=8)
        if rc_u != 0:
            return bad("UFW durumu okunamadı (sudo yetkisi gerekir).", 403)
        st = parse_ufw_numbered(out_u)
        cur_rule = next((r for r in st["rules"] if r["num"] == num), None)
        if not cur_rule or cur_rule["to"] != exp_to or cur_rule["action"] != exp_act or cur_rule["from"] != exp_from:
            return bad("UFW kural listesi değişmiş; sayfayı yenileyip tekrar deneyin.", 409)

        if op == "delete":
            ssh_p, pub_p = await _ssh_and_panel_ports()
            err = can_delete_ufw_rule(st["rules"], st["active"], num, ssh_p, pub_p)
            if err:
                return bad(err)
            rc_d, out_d = await sh("ufw", "--force", "delete", str(num), sudo=True, timeout=10, mut=True)
            if rc_d != 0:
                return bad(out_d.strip()[:200] or "Kural silinemedi.", 403)
            sec_cache["data"] = None
            audit(request, "guvenlik.ufw_sil", f"{exp_to} {exp_from}")
            return web.json_response({"ok": True})

        # restrict_lan
        import catalog
        base_to = cur_rule["to"].split(" ", 1)[0]
        port_s, _, proto_s = base_to.partition("/")
        proto_s = proto_s if proto_s in ("tcp", "udp") else "tcp"
        if not re.match(r"^\d+(?::\d+)?$", port_s):
            return bad("Bu kural otomatik olarak ev ağına daraltılamıyor; yeni kural ekleyip eskisini silin.")
        for src in await catalog.lan_sources():
            args = ["ufw", "allow", "from", src, "to", "any", "port", port_s, "proto", proto_s]
            if cur_rule["note"]:
                args += ["comment", cur_rule["note"][:40]]
            await sh(*args, sudo=True, timeout=10, mut=True)
        # Re-read numbered rules before deleting old Anywhere rule
        rc_u2, out_u2 = await sh("ufw", "status", "numbered", sudo=True, timeout=8)
        if rc_u2 == 0:
            st2 = parse_ufw_numbered(out_u2)
            match2 = next((r for r in st2["rules"] if r["to"] == exp_to and r["action"] == exp_act and r["from"] == exp_from), None)
            if match2:
                await sh("ufw", "--force", "delete", str(match2["num"]), sudo=True, timeout=10, mut=True)
        sec_cache["data"] = None
        audit(request, "guvenlik.ufw_daralt", f"{port_s}/{proto_s}")
        return web.json_response({"ok": True})

    async def api_fail2ban_op(request):
        try:
            b = await request.json()
        except Exception:
            return bad("Geçersiz istek.")
        op = str(b.get("op") or "")
        ip_s = str(b.get("ip") or "").strip()
        jail = str(b.get("jail") or "").strip()
        if op not in ("ban", "unban"):
            return bad("Geçersiz işlem.")
        srv_ips = set()
        rc_i, out_i = await sh("hostname", "-I", timeout=4)
        if rc_i == 0:
            srv_ips.update(out_i.split())
        err = validate_ban_ip(ip_s, client_ip=core.client_ip(request), server_ips=srv_ips)
        if err and op == "ban":
            return bad(err)
        if op == "unban":
            err_u = validate_ban_ip(ip_s)
            if err_u:
                return bad(err_u)
        await reauth(core, request, str(b.get("password", "")))

        if jail:
            rc_j, out_j = await sh("fail2ban-client", "status", sudo=True, timeout=6)
            jails = [j["jail"] for j in parse_fail2ban_status(out_j, {})] if rc_j == 0 else []
            if jail not in jails:
                return bad("Geçersiz fail2ban bölümü (jail).", 404)
            sub = "banip" if op == "ban" else "unbanip"
            rc_f, out_f = await sh("fail2ban-client", "set", jail, sub, ip_s, sudo=True, timeout=8, mut=True)
            if rc_f != 0:
                return bad(out_f.strip()[:200] or "fail2ban komutu başarısız.", 403)
        else:
            if op != "ban":
                return bad("Bölüm (jail) gerekli.")
            rc_f, out_f = await sh("ufw", "insert", "1", "deny", "from", ip_s, "comment", "NextLoom-ban", sudo=True, timeout=8, mut=True)
            if rc_f != 0:
                return bad(out_f.strip()[:200] or "IP engellenemedi.", 403)

        sec_cache["data"] = None
        audit(request, "guvenlik." + ("ip_engelle" if op == "ban" else "ip_ac"), f"{ip_s} ({jail or 'ufw'})")
        return web.json_response({"ok": True})

    r.add_get("/api/security", security_get)
    r.add_post("/api/security/ufw/toggle", api_ufw_toggle)
    r.add_post("/api/security/ufw/rule", api_ufw_rule)
    r.add_post("/api/security/fail2ban", api_fail2ban_op)

    # ------------------------------------------------------------ ag
    async def network_get(request):
        res = {}
        rc, out = await sh("ip", "-j", "addr", timeout=6)
        ifaces = []
        try:
            for i in json.loads(out):
                name = i.get("ifname")
                if name in ("lo",) or name.startswith(("veth", "br-", "docker")):
                    continue
                spd = None
                try:
                    spd = int(Path(f"/sys/class/net/{name}/speed").read_text())
                except (OSError, ValueError):
                    pass
                ifaces.append({"name": name, "state": i.get("operstate"), "speed": spd if spd and spd > 0 else None,
                               "addrs": [a["local"] for a in i.get("addr_info", []) if a.get("family") == "inet"]})
        except ValueError:
            pass
        res["ifaces"] = ifaces
        rc, out = await sh("ip", "route", "show", "default", timeout=5)
        m = re.search(r"default via (\S+) dev (\S+)", out)
        gw, dev = (m.group(1), m.group(2)) if m else (None, None)
        res["gateway"], res["default_dev"] = gw, dev
        if gw:
            rc, out = await sh("ping", "-c", "5", "-i", "0.2", "-W", "1", gw, timeout=15)
            loss = re.search(r"([\d.]+)% packet loss", out)
            rtt = re.search(r"= ([\d.]+)/([\d.]+)/([\d.]+)", out)
            res["ping"] = {"loss": float(loss.group(1)) if loss else None, "avg": float(rtt.group(2)) if rtt else None,
                           "max": float(rtt.group(3)) if rtt else None}
        # wifi
        if dev:
            rc, out = await sh("iwconfig", dev, timeout=5)
            if "ESSID" in out:
                w = {}
                for key, rx in (("essid", r'ESSID:"([^"]*)"'), ("freq", r"Frequency[:=]([\d.]+) GHz"), ("rate", r"Bit Rate[:=]([\d.]+) Mb/s"),
                                ("signal", r"Signal level[=:](-?\d+) dBm")):
                    mm = re.search(rx, out)
                    if mm:
                        w[key] = mm.group(1)
                if "freq" in w:
                    mhz = float(w["freq"]) * 1000
                    w["dfs"] = 5250 <= mhz <= 5730
                res["wifi"] = w
        rc, out = await sh("journalctl", "-u", "wpa_supplicant", "--since", "7 days ago", "--no-pager", "-q", timeout=20)
        ev = [ln for ln in out.splitlines() if re.search(r"BEACON-LOSS|DISCONNECTED|CHANNEL_SWITCH|FREQ_CONFLICT", ln)]
        counts = {"beacon_loss": sum("BEACON-LOSS" in x for x in ev), "disconnect": sum("DISCONNECTED" in x for x in ev),
                  "channel_switch": sum("CHANNEL_SWITCH" in x for x in ev)}
        res["wifi_events"] = {"counts": counts, "last": [re.sub(r"^\S+ \S+ \S+ ", "", x)[:140] for x in ev[-8:]]}
        # dns
        t0 = time.time()
        try:
            await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo("example.com", 80), 5)
            res["dns"] = {"ok": True, "ms": round((time.time() - t0) * 1000)}
        except Exception:  # noqa: BLE001
            res["dns"] = {"ok": False, "ms": None}
        # tailscale
        ps, _ = await core.docker_state()
        ts = next((c for c in ps if c.get("Names") == "tailscale"), None)
        res["tailscale"] = {"state": (ts or {}).get("State", "missing"), "status": ""}
        if ts and ts.get("State") == "running":
            rc, out = await sh("docker", "exec", "tailscale", "tailscale", "status", timeout=8)
            res["tailscale"]["status"] = out.strip()[:600]
        return web.json_response(res)

    r.add_get("/api/network", network_get)

    # ------------------------------------------------------------ uyarilar
    host_cache = {"t": 0.0, "v": set()}

    async def local_hosts() -> set:
        """Bu sunucunun adlari ve adresleri (izleme hedefi 'yerel mi' karari icin); 5 dakika onbellek. Komut calistirmaz."""
        if time.time() - host_cache["t"] > 300:
            import rootcause
            host_cache["v"] = await asyncio.get_running_loop().run_in_executor(None, rootcause.own_hosts)
            host_cache["t"] = time.time()
        return host_cache["v"]

    async def alerts_compute():
        m = core.METRICS.latest
        out = []
        th = core.thresholds() if hasattr(core, "thresholds") else {"disk_warn": 80, "disk_bad": 90, "temp_warn": 75, "temp_bad": 85, "mem_warn": 92}

        import fixes

        def add(level, title, detail, view=None, fix=None, **meta):
            st = fixes.steps(fix)
            out.append({"level": level, "title": title, "detail": detail, "view": view, "key": fix,
                        "fix": [{"tr": a, "en": b} for a, b in st] if st else None, **({"_meta": meta} if meta else {})})

        if m:
            dp = 100 * m["disk_used"] / m["disk_total"] if m["disk_total"] else 0
            if dp > th["disk_bad"]:
                add("bad", "Disk dolmak üzere", f"%{dp:.0f} dolu", "services", "disk")
            elif dp > th["disk_warn"]:
                add("warn", "Disk doluluğu yüksek", f"%{dp:.0f} dolu", "services", "disk")
            if m.get("temp") and m["temp"] > th["temp_bad"]:
                add("bad", "Sıcaklık çok yüksek", f"{m['temp']:.0f} °C", None, "temp")
            elif m.get("temp") and m["temp"] > th["temp_warn"]:
                add("warn", "Sıcaklık yüksek", f"{m['temp']:.0f} °C", None, "temp")
            if m["swap_total"] and 100 * m["swap_used"] / m["swap_total"] > 70:
                add("warn", "Swap yoğun kullanılıyor", f"{m['swap_used']} / {m['swap_total']} MB (bellek yetersiz olabilir)", None, "swap")
            if 100 * m["mem_used"] / m["mem_total"] > th["mem_warn"]:
                add("warn", "Bellek neredeyse dolu", f"{m['mem_used']} / {m['mem_total']} MB", None, "mem")
        ps, _ = await core.docker_state()
        by = {c.get("Names"): c.get("State") for c in ps}
        for n in CRITICAL:
            if n in by and by.get(n) != "running":   # bu sunucuda hic kurulmamis servis icin uyari verilmez
                add("bad", f"{core.SERVICES[n]['label']} çalışmıyor", core.SERVICES[n]["critical"] or "", "services", "service_down", service=n)
        import svcmanage
        if "vaultwarden" in by and svcmanage.signups_open():
            add("warn", "Vaultwarden üyeliği açık", "Ağınızdaki herkes hesap açabilir. Kendi hesabınızı açtıktan sonra kartından üyeliği kapatın.", "services", "vaultwarden_signups")
        mons = getattr(core, "MONITORS", None)
        if mons:
            for m in mons.down():
                add("bad", f"İzleme: {m['name']} yanıt vermiyor", f"{m['type']} {m['target']}", "monitors", "monitor_down",
                    monitor={"type": m.get("type"), "target": m.get("target")})
        bl = list_backups()
        if not bl:
            add("warn", "Hiç yedek alınmamış", "Yedekler sayfasından ilk yedeği alın.", "backups", "no_backup")
        elif time.time() - bl[0]["mtime"] > 7 * 86400:
            add("warn", "Son yedek eski", f"{int((time.time() - bl[0]['mtime']) / 86400)} gün önce", "backups", "old_backup")
        if last and not last.get("ok"):
            add("warn", "Son yedek başarısız", last.get("error") or "", "backups", "backup_failed")
        elif last.get("warnings"):
            add("warn", "Son yedek uyarıları", "; ".join(last["warnings"])[:300], "backups", "backup_warnings")
        sync_st = getattr(core, "backup_sync_state", {})
        if (settings(core).get("backup_remote") or {}).get("mode") and sync_st.get("state") == "error":
            add("warn", "Uzak yedek eşitlemesi başarısız", sync_st.get("error") or "", "backups", "remote_backup")
        sd = sec_cache["data"]
        if sd:
            if sd["security_updates"]:
                add("warn", "Güvenlik güncellemeleri bekliyor", f"{sd['security_updates']} güvenlik, toplam {sd['updates']} güncelleme", "security", "security_updates")
            if sd["reboot_required"]:
                add("warn", "Yeniden başlatma gerekiyor", "Güncellemeler için sunucu yeniden başlatılmalı", "security", "reboot")
        fc_fn = getattr(core, "disk_forecast", None)
        if fc_fn:
            fc = fc_fn()
            if fc and fc.get("days_left") is not None and fc["days_left"] <= 14:
                lvl = "bad" if fc["days_left"] <= 3 else "warn"
                add(lvl, "Disk yakında dolabilir", f"Bu hızla yaklaşık {fc['days_left']} gün sonra dolacak", "system", "disk_forecast")
        cn = getattr(core, "changes_notable", None)
        if cn:
            import changes
            kinds: dict = {}
            for e in cn():
                kinds.setdefault(changes.notable(e), []).append(e)
            names = lambda k, f: ", ".join(sorted({f(e) for e in kinds[k]}))[:240]   # noqa: E731
            if "firewall" in kinds:
                add("bad", "Güvenlik duvarı kapatıldı", "Panelden yapılmadı. Sunucudaki değişiklikler: Etkinlik sayfası", "audit", "firewall_off")
            if "port" in kinds:
                add("warn", "Ev ağına yeni port açıldı", names("port", lambda e: e["key"].split()[1] + "/" + e["key"].split()[0] + (f" ({e['new']})" if e.get("new") else "")),
                    "audit", "new_port")
            if "admin" in kinds:
                add("bad", "Yönetici grubuna yeni üye eklendi", names("admin", lambda e: e["key"].split()[-1]), "audit", "new_admin")
            if "user" in kinds:
                add("warn", "Sunucuya yeni kullanıcı eklendi", names("user", lambda e: e["key"].split()[-1]), "audit", "new_user")
        import rootcause
        active = len([x for x in mons.snapshot() if not x.get("paused")]) if mons else 0
        ports = {n: [core.SERVICES[n]["port"]] for n in CRITICAL if n in core.SERVICES and core.SERVICES[n].get("port")}
        return rootcause.group(out, await local_hosts(), ports, active)

    async def alerts_get(request):
        return web.json_response(await alerts_compute())

    core.compute_alerts = alerts_compute
    r.add_get("/api/alerts", alerts_get)

    # ------------------------------------------------------------ docker bakim
    async def docker_df(request):
        rc, out = await sh("docker", "system", "df", "--format", "{{json .}}", timeout=30)
        rows = []
        for ln in out.splitlines():
            try:
                rows.append(json.loads(ln))
            except ValueError:
                pass
        return web.json_response(rows)

    async def docker_prune(request):
        kind = (await request.json()).get("kind")
        cmds = {"builder": ["docker", "builder", "prune", "-f"], "dangling": ["docker", "image", "prune", "-f"],
                "images": ["docker", "image", "prune", "-a", "-f"]}
        if kind not in cmds:
            return bad("Geçersiz tür.")
        rc, out = await sh(*cmds[kind], timeout=300, mut=True)
        audit(request, "docker.temizlik", kind)
        return web.json_response({"ok": rc == 0, "output": out.strip()[-400:]})

    r.add_get("/api/docker/df", docker_df)
    r.add_post("/api/docker/prune", docker_prune)
