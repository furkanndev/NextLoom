#!/usr/bin/env python3
"""NextLoom sunucusu.

Yalnizca 127.0.0.1'de dinler; disariya Caddy (HTTPS) acar.
Tek bagimlilik: aiohttp. Parola ilk kurulumda `python3 app.py set-password` ile belirlenir.
"""
import asyncio
import fcntl
import getpass
import hashlib
import hmac
import json
import os
import pty
import re
import secrets
import shutil
import signal
import socket
import struct
import sys
import termios
import time
from collections import deque
from pathlib import Path
from urllib.parse import quote, urlparse

from aiohttp import WSMsgType, web

import fileroots
import layout
from advparse import parse_real_mounts

BASE = Path(__file__).resolve().parent
WEB = BASE.parent / "web"
LAYOUT = layout.paths()   # klasor duzeni: server/layout.py
DATA = LAYOUT.config
try:
    VERSION = (BASE.parent / "VERSION").read_text(encoding="utf-8").strip() or "?"
except OSError:
    VERSION = "?"
try:   # derleme numarasi yalnizca kurulum paketinden gelir; depodan kurulumda yoktur
    BUILD = (BASE.parent / "BUILD").read_text(encoding="utf-8").strip()
except OSError:
    BUILD = ""
FILES_ROOT = Path(os.environ.get("HLP_FILES") or LAYOUT.downloads).resolve()
try:
    FILES_ROOT.mkdir(parents=True, exist_ok=True)
except OSError:
    pass
# depo diski dosya yoneticisinde "Depo" klasoru olarak gorunur (HLP_FILES ile calisan testlerde yalnizca istenirse)
_DEPOT = os.environ.get("HLP_DEPO") or ("" if os.environ.get("HLP_FILES") else "/depo")
def added_folders() -> list[dict]:
    """Kullanicinin Dosyalar sayfasindan ekledigi diskler (config/folders.json)."""
    try:
        data = json.loads((DATA / "folders.json").read_text(encoding="utf-8"))
        return [x for x in data if isinstance(x, dict) and x.get("name") and x.get("path")]
    except (OSError, ValueError, TypeError):
        return []


def _mounted_folders():   # disk takili degilse klasor gorunmez: bos baglama noktasina yazilmasin
    mounted = fileroots.mounted()
    return [(x["name"], Path(x["path"])) for x in added_folders() if x["path"] in mounted]


def depot_name() -> str:
    """/depo diskinin panelde gorunen adi (config/depot.json); diskteki klasor ve Samba paylasimi bundan etkilenmez."""
    try:
        name = json.loads((DATA / "depot.json").read_text(encoding="utf-8"))["name"]
        return name if isinstance(name, str) and not fileroots.name_error(name, []) else fileroots.NAME
    except (OSError, ValueError, TypeError, KeyError):
        return fileroots.NAME


ROOTS = fileroots.Roots(FILES_ROOT, Path(_DEPOT) if _DEPOT else None, _mounted_folders, depot_name)
HOST = os.environ.get("HLP_HOST", "127.0.0.1")
PORT = int(os.environ.get("HLP_PORT", "8765"))
VNC_ADDR = ("127.0.0.1", int(os.environ.get("HLP_VNC_PORT", "5900")))
RDPVIEW_ADDR = ("127.0.0.1", int(os.environ.get("HLP_RDPVIEW_PORT", "5901")))   # xrdp oturumunu gosteren ikinci x11vnc
SESSION_TTL = 12 * 3600
SAMPLE_EVERY = 5
HISTORY_LEN = 720  # 5 sn x 720 = 1 saat

# ---------------------------------------------------------------- servis katalogu
# critical: durdurulursa paneli ya da ag erişimini etkileyen servisler (arayuz onay ister)
SERVICES = {
    "adguardhome": {"label": "AdGuard Home", "desc": "DNS ve reklam engelleme", "port": 18080, "critical": "DNS çözümlemesi durur."},
    "caddy": {"label": "Caddy", "desc": "HTTPS ters vekil (bu panel dahil)", "port": 18000, "critical": "Bu panel ve tüm web arayüzleri erişilemez olur.", "scheme": "tcp"},
    "samba": {"label": "Samba", "desc": "Windows ağ paylaşımı (NAS)", "port": 445, "critical": None, "scheme": "smb"},
    "stremio-server": {"label": "Stremio", "desc": "Medya akış motoru", "port": 8088, "critical": None},
    "jellyfin": {"label": "Jellyfin", "desc": "Kişisel medya sunucusu", "port": 18096, "critical": None},
    "qbittorrent": {"label": "qBittorrent", "desc": "İndirme merkezi", "port": 18085, "critical": None},
    "open-webui": {"label": "Open WebUI", "desc": "Yerel yapay zeka arayüzü", "port": 18089, "critical": None},
    "vaultwarden": {"label": "Vaultwarden", "desc": "Parola kasası", "port": 18086, "critical": None},
    "vault-sync": {"label": "Vault Sync", "desc": "Kasa senkronizasyon API", "port": 8787, "critical": None, "scheme": "https", "path": "/v1/health"},
    "syncthing": {"label": "Syncthing", "desc": "Dosya eşitleme", "port": 18384, "critical": None},
    "portainer": {"label": "Portainer", "desc": "Docker yönetimi", "port": 19000, "critical": None},
    "uptime-kuma": {"label": "Uptime Kuma", "desc": "Servis izleme", "port": 13001, "critical": None},
    "tailscale": {"label": "Tailscale", "desc": "Uzaktan erişim VPN", "port": None, "critical": None},
}


# ---------------------------------------------------------------- kimlik dogrulama
def _auth_file() -> Path:
    return DATA / "auth.json"


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def auth_configured() -> bool:
    return _auth_file().exists()


def check_password(password: str) -> bool:
    try:
        rec = json.loads(_auth_file().read_text())
        salt = bytes.fromhex(rec["salt"])
        want = bytes.fromhex(rec["hash"])
    except Exception:
        return False
    return hmac.compare_digest(_hash(password, salt), want)


def _viewer_file() -> Path:
    return DATA / "viewer.json"


def viewer_configured() -> bool:
    return _viewer_file().exists()


def check_viewer(password: str) -> bool:
    """Salt okunur kullanicinin parolasi (ayri dosya, ayni scrypt). Bu parolayla acilan oturum hicbir islem yapamaz."""
    try:
        rec = json.loads(_viewer_file().read_text())
        salt = bytes.fromhex(rec["salt"])
        want = bytes.fromhex(rec["hash"])
    except Exception:
        return False
    return hmac.compare_digest(_hash(password, salt), want)


def set_viewer_password(password: str | None) -> None:
    """None: salt okunur kullaniciyi kaldirir. Her durumda acik izleyici oturumlari kapanir."""
    if password is None:
        _viewer_file().unlink(missing_ok=True)
    else:
        DATA.mkdir(parents=True, exist_ok=True)
        salt = secrets.token_bytes(16)
        tmp = _viewer_file().with_suffix(".tmp")
        tmp.write_text(json.dumps({"salt": salt.hex(), "hash": _hash(password, salt).hex()}))
        os.chmod(tmp, 0o600)
        tmp.replace(_viewer_file())
    for tok in [t for t, m in SESSION_META.items() if m.get("role") == "viewer"]:
        SESSIONS.pop(tok, None)
        SESSION_META.pop(tok, None)


def set_password_cli(from_stdin: bool = False) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    os.chmod(DATA, 0o700)
    p1 = sys.stdin.readline().rstrip("\r\n") if from_stdin else getpass.getpass("Yeni panel parolası (en az 10 karakter): ")
    if len(p1) < 10:
        sys.exit("Parola en az 10 karakter olmali.")
    if not from_stdin and p1 != getpass.getpass("Tekrar: "):
        sys.exit("Parolalar eslesmiyor.")
    salt = secrets.token_bytes(16)
    tmp = _auth_file().with_suffix(".tmp")
    tmp.write_text(json.dumps({"salt": salt.hex(), "hash": _hash(p1, salt).hex()}))
    os.chmod(tmp, 0o600)
    tmp.replace(_auth_file())
    print("Parola kaydedildi.")


SESSIONS: dict[str, float] = {}
SESSION_META: dict[str, dict] = {}   # jeton -> {ip, ua, t (giris), seen (son istek)}; yalnizca bellekte
FAILS: dict[str, tuple[int, float]] = {}


def audit_sys(action: str, detail: str = "", ip: str = "sistem", ua: str = "") -> None:
    """Olay gunlugu (JSON satirlari). Parola veya hassas deger yazilmaz."""
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        f = DATA / "audit.log"
        if f.exists() and f.stat().st_size > 1_000_000:
            f.replace(DATA / "audit.log.1")
        with open(f, "a") as fh:
            rec = {"t": int(time.time()), "ip": ip, "action": action, "detail": detail}
            if ua:
                rec["ua"] = ua
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        os.chmod(f, 0o600)
    except OSError:
        pass


def audit(request, action: str, detail: str = "") -> None:
    audit_sys(action, detail, client_ip(request) if request is not None else "sistem",
              request.headers.get("User-Agent", "")[:200] if request is not None else "")


def client_ip(request: web.Request) -> str:
    xff = request.headers.get("X-Forwarded-For", "")
    return (xff.split(",")[0].strip() or request.remote or "?")


def session_ok(request: web.Request) -> bool:
    tok = request.cookies.get("hl_session")
    exp = SESSIONS.get(tok or "")
    if not exp:
        return False
    if exp < time.time():
        SESSIONS.pop(tok, None)
        SESSION_META.pop(tok, None)
        return False
    m = SESSION_META.get(tok)
    if m and time.time() - m["seen"] > 30:
        m["seen"] = int(time.time())
    return True


def session_role(request: web.Request) -> str:
    """'owner' (panel parolasi) ya da 'viewer' (salt okunur). Oturum yoksa bos."""
    tok = request.cookies.get("hl_session") or ""
    if tok not in SESSIONS:
        return ""
    return (SESSION_META.get(tok) or {}).get("role", "owner")


# Salt okunur oturumun okuyabildigi uclar. Liste disindaki her sey (dosyalar, kayitlar, ayarlar, terminal,
# konteyner ortam degiskenleri, gunlukler) kapali: bunlarda parola ya da kisisel veri bulunabilir.
VIEWER_GET = ("/api/me", "/api/ping", "/api/metrics", "/api/info", "/api/services", "/api/alerts", "/api/widgets",
              "/api/monitors", "/api/servers", "/api/status-summary", "/api/system/hardware", "/api/system/cpu-live",
              "/api/system/mem-live", "/api/system/sensors", "/api/system/disk-usage", "/api/system/smart/status",
              "/api/network", "/api/network/link", "/api/network/speed", "/api/disks", "/api/energy", "/api/cardorder",
              "/api/svcorder", "/api/updates", "/api/svcupdates", "/api/secupdates", "/api/blackbox/", "/api/docker/df",
              "/api/power/hw", "/api/catalog", "/api/status-page", "/api/domains", "/api/docker/volumes")
VIEWER_GET_DENY = ("/api/widgets/", "/api/servers/my-token", "/api/status-page/settings")


def viewer_allowed(request: web.Request) -> bool:
    p = request.path
    if request.method == "POST" and p == "/api/logout":
        return True
    if request.method not in ("GET", "HEAD") or p.startswith("/ws/"):
        return False
    def hit(rules):   # "/" ile biten kural onek, digerleri tam eslesme
        return any(p.startswith(x) if x.endswith("/") else p == x for x in rules)
    return hit(VIEWER_GET) and not hit(VIEWER_GET_DENY)


def same_origin(request: web.Request) -> bool:
    origin = request.headers.get("Origin")
    if not origin:
        return request.method in ("GET", "HEAD") and request.headers.get("Upgrade", "").lower() != "websocket"
    return urlparse(origin).netloc == request.host


PUBLIC = {"/api/ping", "/api/login", "/api/me", "/api/status-summary",
          "/api/export/prometheus", "/api/export/json", "/api/status-page", "/api/mcp"}   # disa aktarma: kendi anahtarini dogrular (export.py)
TOTP_CHALLENGES: dict[str, tuple[str, float]] = {}


@web.middleware
async def guard(request: web.Request, handler):
    path = request.path
    api = path.startswith("/api/") or path.startswith("/ws/")
    # MCP istemcileri cerez degil Bearer anahtari kullanir ve Origin gondermez; Origin gelirse yine denetlenir.
    if api and not same_origin(request) and not (path == "/api/mcp" and "Origin" not in request.headers):
        return web.json_response({"error": "origin"}, status=403)
    if api and path not in PUBLIC and not session_ok(request):
        return web.json_response({"error": "auth"}, status=401)
    if api and path not in PUBLIC and session_role(request) == "viewer" and not viewer_allowed(request):
        return web.json_response({"error": "readonly", "message": "Salt okunur oturum: bu işlem için panel parolasıyla girin."}, status=403)
    resp = await handler(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; media-src 'self' blob:; frame-src 'self'; connect-src 'self' wss: ws:; frame-ancestors 'none'",
    )
    if path.startswith("/logos/") and resp.status == 200:
        resp.headers["Cache-Control"] = "max-age=86400"   # kartlar birkac saniyede bir yeniden cizilir; logo her seferinde sorulmasin
    if api:
        resp.headers["Cache-Control"] = "no-store"
    else:
        resp.headers.setdefault("Cache-Control", "no-cache")
    return resp


async def api_ping(request):
    return web.json_response({"ok": True})


async def api_me(request):
    # surum ve derleme numarasi giris ekraninda gosterilir; oturum gerekmez
    ok = session_ok(request)
    out = {"authenticated": ok, "configured": auth_configured(), "version": VERSION, "build": BUILD}
    if ok:
        out["role"] = session_role(request)
    if getattr(sys.modules[__name__], "DEMO", False):
        out["demo"] = True   # giris ekrani demo oldugunu soyler
    return web.json_response(out)


async def api_login(request):
    if not auth_configured():
        return web.json_response({"error": "Parola henüz belirlenmedi (sunucuda set-password çalıştırın)."}, status=503)
    ip = client_ip(request)
    cnt, until = FAILS.get(ip, (0, 0.0))
    if until > time.time():
        return web.json_response({"error": f"Çok fazla deneme. {int(until - time.time())} sn bekleyin."}, status=429)
    try:
        body = await request.json()
        pw = str(body.get("password", ""))
        chal = str(body.get("challenge", ""))
        totp_code = str(body.get("totp_code", "")).strip()
    except Exception:
        return web.json_response({"error": "geçersiz istek"}, status=400)

    now_t = time.time()
    for k in [k for k, (_, exp) in TOTP_CHALLENGES.items() if exp < now_t]:
        TOTP_CHALLENGES.pop(k, None)

    core_mod = sys.modules[__name__]
    totp_on = hasattr(core_mod, "totp_enabled") and core_mod.totp_enabled()

    if chal:
        c_rec = TOTP_CHALLENGES.get(chal)
        if not c_rec or c_rec[0] != ip or c_rec[1] < now_t:
            return web.json_response({"error": "Doğrulama süresi doldu; parolayı tekrar girin."}, status=401)
        ok_2fa, kind_2fa = core_mod.totp_verify(totp_code) if totp_on else (True, "")
        if not ok_2fa:
            cnt += 1
            FAILS[ip] = (cnt, time.time() + (300 if cnt >= 5 else 0))
            audit(request, "giris.2fa_basarisiz", f"deneme {cnt}")
            await asyncio.sleep(1)
            return web.json_response({"error": "2FA doğrulama kodu hatalı."}, status=401)
        TOTP_CHALLENGES.pop(chal, None)
        if kind_2fa == "recovery":
            audit(request, "giris.kurtarma_kodu")
    else:
        ok = await asyncio.get_running_loop().run_in_executor(None, check_password, pw)
        if not ok and pw and viewer_configured() and await asyncio.get_running_loop().run_in_executor(None, check_viewer, pw):
            FAILS.pop(ip, None)
            audit(request, "giris.izleyici")
            return _start_session(request, ip, "viewer")
        if not ok:
            cnt += 1
            FAILS[ip] = (cnt, time.time() + (300 if cnt >= 5 else 0))
            audit(request, "giris.basarisiz", f"deneme {cnt}")
            await asyncio.sleep(1)
            return web.json_response({"error": "Parola hatalı."}, status=401)
        if totp_on:
            if not totp_code:
                chal_tok = secrets.token_urlsafe(24)
                TOTP_CHALLENGES[chal_tok] = (ip, now_t + 180)
                return web.json_response({"ok": False, "totp_required": True, "challenge": chal_tok})
            ok_2fa, kind_2fa = core_mod.totp_verify(totp_code)
            if not ok_2fa:
                cnt += 1
                FAILS[ip] = (cnt, time.time() + (300 if cnt >= 5 else 0))
                audit(request, "giris.2fa_basarisiz", f"deneme {cnt}")
                await asyncio.sleep(1)
                return web.json_response({"error": "2FA doğrulama kodu hatalı."}, status=401)
            if kind_2fa == "recovery":
                audit(request, "giris.kurtarma_kodu")

    FAILS.pop(ip, None)
    audit(request, "giris.basarili")
    return _start_session(request, ip, "owner")


def _start_session(request, ip: str, role: str):
    core_mod = sys.modules[__name__]
    tok = secrets.token_urlsafe(32)
    SESSIONS[tok] = time.time() + SESSION_TTL
    now = int(time.time())
    ua = request.headers.get("User-Agent", "")[:300]
    SESSION_META[tok] = {"ip": ip, "ua": ua, "t": now, "seen": now, "role": role}
    for old in [k for k, e in SESSIONS.items() if e < time.time()]:   # suresi dolanlari temizle
        SESSIONS.pop(old, None)
    for k in [k for k in SESSION_META if k not in SESSIONS]:
        SESSION_META.pop(k, None)
    if hasattr(core_mod, "notify_panel_login"):
        asyncio.create_task(core_mod.notify_panel_login(ip, ua[:80]))
    resp = web.json_response({"ok": True, "role": role})
    resp.set_cookie("hl_session", tok, max_age=SESSION_TTL, httponly=True, secure=True, samesite="Strict", path="/")
    return resp


async def api_logout(request):
    audit(request, "cikis")
    SESSIONS.pop(request.cookies.get("hl_session", ""), None)
    SESSION_META.pop(request.cookies.get("hl_session", ""), None)
    resp = web.json_response({"ok": True})
    resp.del_cookie("hl_session", path="/")
    return resp


# ---------------------------------------------------------------- sistem metrikleri
class Metrics:
    def __init__(self):
        self.hist: deque = deque(maxlen=HISTORY_LEN)
        self.latest: dict = {}
        self._cpu = None
        self._net = None
        self.ncpu = os.cpu_count() or 1

    @staticmethod
    def _cpu_times():
        with open("/proc/stat") as f:
            parts = [int(x) for x in f.readline().split()[1:]]
        idle = parts[3]
        iowait = parts[4] if len(parts) > 4 else 0
        return sum(parts), idle, iowait

    def _disks(self) -> list:
        """Bagli her disk bolumunun doluluk bilgisi (GB)."""
        out = []
        try:
            with open("/proc/mounts") as f:
                mounts = parse_real_mounts(f.read())
        except OSError:
            return out
        for m in mounts:
            try:
                v = os.statvfs(m)
            except OSError:
                continue
            total = v.f_blocks * v.f_frsize / 1e9
            if total:
                out.append({"mount": m, "used": round((v.f_blocks - v.f_bfree) * v.f_frsize / 1e9, 1), "total": round(total, 1)})
        return out

    @staticmethod
    def _default_iface():
        try:
            with open("/proc/net/route") as f:
                next(f)
                for line in f:
                    c = line.split()
                    if c[1] == "00000000":
                        return c[0]
        except Exception:
            pass
        return None

    @staticmethod
    def _temp():
        best = None
        base = Path("/sys/class/hwmon")
        try:
            for h in base.iterdir():
                name = (h / "name").read_text().strip() if (h / "name").exists() else ""
                if name in ("coretemp", "k10temp", "cpu_thermal"):
                    return int((h / "temp1_input").read_text()) / 1000
        except Exception:
            pass
        try:
            best = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
        except Exception:
            pass
        return best

    @staticmethod
    def _wifi(iface):
        try:
            with open("/proc/net/wireless") as f:
                for line in f.readlines()[2:]:
                    if line.split(":")[0].strip() == iface:
                        return float(line.split()[3].rstrip("."))
        except Exception:
            pass
        return None

    def sample(self):
        now = time.time()
        total, idle, iow = self._cpu_times()
        cpu = iowait = 0.0
        if self._cpu:
            dt = total - self._cpu[0]
            if dt > 0:
                cpu = 100 * (1 - (idle - self._cpu[1]) / dt)
                iowait = 100 * (iow - self._cpu[2]) / dt
        self._cpu = (total, idle, iow)

        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":")
                mem[k] = int(v.split()[0])
        mem_total = mem["MemTotal"] / 1024
        mem_used = (mem["MemTotal"] - mem["MemAvailable"]) / 1024
        swap_total = mem.get("SwapTotal", 0) / 1024
        swap_used = (mem.get("SwapTotal", 0) - mem.get("SwapFree", 0)) / 1024

        iface = self._default_iface()
        rx = tx = 0.0
        if iface:
            with open("/proc/net/dev") as f:
                for line in f:
                    if line.strip().startswith(iface + ":"):
                        c = line.split(":")[1].split()
                        crx, ctx = int(c[0]), int(c[8])
                        if self._net and self._net[0] == iface and now > self._net[3]:
                            d = now - self._net[3]
                            rx, tx = (crx - self._net[1]) / d, (ctx - self._net[2]) / d
                        self._net = (iface, crx, ctx, now)
                        break

        st = os.statvfs("/")   # sistem diski; diger bolumler "disks" icinde
        disk_total = st.f_blocks * st.f_frsize / 1e9
        disk_used = (st.f_blocks - st.f_bfree) * st.f_frsize / 1e9
        with open("/proc/uptime") as f:
            up = float(f.read().split()[0])
        load = os.getloadavg()
        s = {
            "t": int(now),
            "cpu": round(max(0.0, min(100.0, cpu)), 1),
            "iowait": round(max(0.0, iowait), 1),
            "mem_used": round(mem_used), "mem_total": round(mem_total),
            "swap_used": round(swap_used), "swap_total": round(swap_total),
            "rx": round(max(rx, 0)), "tx": round(max(tx, 0)), "iface": iface,
            "temp": self._temp(), "wifi_dbm": self._wifi(iface) if iface else None,
            "disk_used": round(disk_used, 1), "disk_total": round(disk_total, 1), "disks": self._disks(),
            "uptime": int(up), "load": [round(x, 2) for x in load], "ncpu": self.ncpu,
        }
        self.latest = s
        self.hist.append([s["t"], s["cpu"], round(100 * mem_used / mem_total, 1), s["rx"], s["tx"], s["temp"], s["iowait"]])


METRICS = Metrics()


async def sampler(app):
    async def loop():
        while True:
            try:
                METRICS.sample()
            except Exception as e:  # sampler hicbir zaman dusmemeli
                print("sampler:", e, file=sys.stderr)
            await asyncio.sleep(SAMPLE_EVERY)

    app["sampler"] = asyncio.create_task(loop())
    yield
    app["sampler"].cancel()


async def code_watch(app):
    """Sunucu kodu (server/*.py, VERSION) diskte degisirse paneli kendiliginden yeniden baslatir.
    Servis/uygulama adlari kodda durdugu icin, dosyalar kopyalaninca eski surec eski adi gostermeye devam ederdi.
    Cikis kodu sifirdan farkli: systemd (Restart=on-failure) sureci yeniden acar."""
    def snap():
        files = list(Path(__file__).resolve().parent.glob("*.py")) + [BASE.parent / "VERSION", BASE.parent / "BUILD"]
        out = {}
        for f in files:
            try:
                out[str(f)] = f.stat().st_mtime_ns
            except OSError:
                pass
        return out

    async def loop():
        base = snap()
        while True:
            await asyncio.sleep(5)
            cur = snap()
            if cur == base:
                continue
            await asyncio.sleep(3)  # kopyalama bitsin (yarim dosya okunmasin)
            if snap() != cur:
                continue
            print("Sunucu kodu degisti, panel yeniden baslatiliyor.", file=sys.stderr, flush=True)
            os._exit(75)

    if os.environ.get("HLP_NO_AUTORELOAD") == "1":
        yield
        return
    app["code_watch"] = asyncio.create_task(loop())
    yield
    app["code_watch"].cancel()


async def api_metrics(request):
    return web.json_response({"latest": METRICS.latest, "history": list(METRICS.hist),
                              "cols": ["t", "cpu", "mem", "rx", "tx", "temp", "iowait"]})


# ---------------------------------------------------------------- docker
async def run(*cmd, timeout=20):
    try:
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    except (FileNotFoundError, PermissionError):   # ornegin bu sunucuda docker kurulu degil
        return 127, f"{cmd[0]}: komut bulunamadı"
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 124, "zaman aşımı"
    return proc.returncode, out.decode(errors="replace")


_cache = {"ps": (0.0, []), "stats": (0.0, {})}
HIDDEN_CONTAINERS = {"nextloom-trivy"}   # panelin kendi gecici konteynerleri (imgscan.RUN_NAME): servis/uyari listelerine girmez
scan_results = dict   # imgscan.register gercek okuyucuyu baglar
SVC_UPDATES: dict[str, dict] = {}   # konteyner adi -> {"state": available|current|unknown, ...}; updates.py doldurur
_cache_lock = asyncio.Lock()


async def _refresh_ps(now: float):
    if now - _cache["ps"][0] > 3:
        rc, out = await run("docker", "ps", "-a", "--format", "{{json .}}")
        items = []
        if rc == 0:
            for line in out.splitlines():
                try:
                    items.append(json.loads(line))
                except ValueError:
                    pass
        items = [c for c in items if c.get("Names") not in HIDDEN_CONTAINERS]
        _cache["ps"] = (now, items)


async def docker_ps():
    """Yalnizca konteyner listesi: 'docker stats' (birkac saniye surer) calistirilmaz; disa aktarma icin."""
    async with _cache_lock:
        await _refresh_ps(time.time())
        return _cache["ps"][1]


async def docker_state():
    async with _cache_lock:
        now = time.time()
        await _refresh_ps(now)
        if now - _cache["stats"][0] > 10:
            rc, out = await run("docker", "stats", "--no-stream", "--format", "{{json .}}", timeout=25)
            stats = {}
            if rc == 0:
                for line in out.splitlines():
                    try:
                        d = json.loads(line)
                        stats[d["Name"]] = d
                    except (ValueError, KeyError):
                        pass
            _cache["stats"] = (now, stats)
        return _cache["ps"][1], _cache["stats"][1]


CONTAINER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


async def known_container(name: str) -> bool:
    """Eylem ve log istekleri yalnizca sunucuda gercekten var olan konteynerler icin kabul edilir."""
    if not CONTAINER_RE.match(name or ""):
        return False
    ps, _ = await docker_state()
    return any(c.get("Names") == name for c in ps)


def discovered_meta(c: dict) -> dict:
    """Bilinmeyen konteynerler icin ad, aciklama ve (varsa) ev agina acik port."""
    port = None
    for m in re.finditer(r"(?:0\.0\.0\.0|\[::\]|(?!127\.)\d+\.\d+\.\d+\.\d+):(\d+)->", c.get("Ports") or ""):
        port = int(m.group(1))
        break
    img = (c.get("Image") or "").split("/")[-1].split("@")[0]
    return {"label": c.get("Names"), "desc": img or "Docker konteyneri", "port": port, "critical": None, "scheme": "http"}


async def api_services(request):
    ps, stats = await docker_state()
    by = {c.get("Names"): c for c in ps}
    import svcmanage
    left = svcmanage.forget_returned(sys.modules[__name__], by)
    gone = [n for n in left if n in SERVICES]
    names = [n for n in SERVICES if n in by or n in gone] + sorted(n for n in by if n not in SERVICES)
    out = []
    stremio = layout.stremio_domain(LAYOUT.services)
    import domains
    import imgscan
    import svcports
    names_of = domains.by_service(sys.modules[__name__])
    scans = scan_results()
    sites = svcports.targets(sys.modules[__name__])
    ch = globals().get("CHANGES")
    lastc = ch.last_containers() if ch is not None else {}
    for name in names:
        c = by.get(name) or {"State": "removed"}
        meta = SERVICES.get(name) or discovered_meta(c)
        st = stats.get(name, {})
        from advparse import extract_container_version
        out.append({
            "name": name, **{k: meta[k] for k in ("label", "desc", "port", "critical")},
            **({"port": sites[name]["port"]} if name in sites else {}), "movable": name in sites, "domain": names_of.get(name, ""),
            "scheme": meta.get("scheme", "https"), "path": meta.get("path", ""),
            "state": c.get("State", "missing"),
            "status": c.get("Status", ""), "compose": "com.docker.compose.project.working_dir=" in (c.get("Labels") or ""),
            "version": extract_container_version(c),
            "image": (c.get("Image") or "").split("@", 1)[0] or None,
            "cpu": st.get("CPUPerc"), "mem": (st.get("MemUsage") or "").split("/")[0].strip() or None,
            "net_io": st.get("NetIO"), "block_io": st.get("BlockIO"), "pids": st.get("PIDs"),
            "update": SVC_UPDATES.get(name, {}).get("state"),
            "update_info": {**{k: SVC_UPDATES[name].get(k) for k in ("from", "to", "major", "repo")},
                            "vulns": imgscan.critical_fixable(scans.get(name), SVC_UPDATES[name].get("image_id"))} if SVC_UPDATES.get(name, {}).get("state") == "available" else None,
            **svcmanage.flags(c),
            "never": isinstance(left.get(name), dict) and bool(left[name].get("never")),
            "signups": name == "vaultwarden" and name in by and svcmanage.signups_open(),
            **({"host": stremio} if name == "stremio-server" and stremio else {}),
            **({"last_change": lastc[name]} if name in lastc else {}),
        })
    return web.json_response(out)


async def api_service_action(request):
    name, action = request.match_info["name"], request.match_info["action"]
    if action not in ("start", "stop", "restart") or not await known_container(name):
        return web.json_response({"error": "geçersiz"}, status=400)
    rc, out = await run("docker", action, name, timeout=90)
    audit(request, "servis." + action, f"{name}: {'tamam' if rc == 0 else 'hata'}")
    _cache["ps"] = (0.0, _cache["ps"][1])
    return web.json_response({"ok": rc == 0, "output": out.strip()[-500:]}, status=200 if rc == 0 else 500)


async def api_service_logs(request):
    name = request.match_info["name"]
    if not await known_container(name):
        return web.json_response({"error": "geçersiz"}, status=400)
    try:
        tail = max(10, min(2000, int(request.query.get("tail", "200"))))
    except ValueError:
        tail = 200
    rc, out = await run("docker", "logs", "--tail", str(tail), "--timestamps", name, timeout=20)
    q = request.query.get("q", "").strip()
    errs = request.query.get("errors") == "1"
    if q or errs:
        from advparse import filter_log_lines
        out = filter_log_lines(out, query=q, errors_only=errs)
    if request.query.get("download") == "1":
        return web.Response(
            text=out,
            headers={
                "Content-Disposition": f'attachment; filename="{name}-logs.txt"',
                "Content-Type": "text/plain; charset=utf-8",
            },
        )
    return web.json_response({"ok": rc == 0, "log": out[-200000:]})


def port_listening(port: int) -> bool:
    """/proc/net/tcp okunur; x11vnc'ye bos baglanti acip log kirletmez."""
    hexp = f"{port:04X}"
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            for ln in open(f).read().splitlines()[1:]:
                c = ln.split()
                if c[3] == "0A" and c[1].endswith(":" + hexp):
                    return True
        except OSError:
            pass
    return False


async def api_info(request):
    import svcports
    ps, _ = await docker_state()
    vnc = port_listening(VNC_ADDR[1])
    kernel = os.uname()
    names = {c.get("Names") for c in ps}
    have = shutil.which
    try:
        osname = re.search(r'PRETTY_NAME="([^"]+)"', Path("/etc/os-release").read_text()).group(1)
    except Exception:  # noqa: BLE001
        osname = kernel.sysname
    lan = "-"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        lan = s.getsockname()[0]
        s.close()
    except OSError:
        pass
    caps = {  # arayuz, bu sunucuda olmayan ozellikleri gizler
        "docker": bool(have("docker")),
        "caddy": "caddy" in names,
        "samba": "samba" in names,
        "apt": bool(have("apt-get")),
        "ufw": bool(have("ufw")),
        "xrdp": Path("/usr/sbin/xrdp").exists(),
        "desktop": vnc or any(have(x) for x in ("lightdm", "gdm3", "sddm", "lxdm", "x11vnc", "Xorg")) or Path("/usr/sbin/lightdm").exists(),
    }
    return web.json_response({
        "hostname": socket.gethostname(), "version": VERSION, "build": BUILD, "kernel": kernel.release, "vnc": vnc, "os": osname, "ip": lan, "user": os.environ.get("USER") or Path.home().name,
        "stremio": layout.stremio_domain(LAYOUT.services), "ports": {n: t["port"] for n, t in svcports.targets(sys.modules[__name__]).items()},   # yardim metinleri
        "containers": len(ps), "running": sum(1 for c in ps if c.get("State") == "running"), "caps": caps,
    })


async def api_power(request):
    action = request.match_info["action"]
    if action not in ("reboot", "poweroff"):
        return web.json_response({"error": "geçersiz"}, status=400)
    try:
        pw = str((await request.json()).get("password", ""))
    except Exception:
        pw = ""
    if not await asyncio.get_running_loop().run_in_executor(None, check_password, pw):
        return web.json_response({"error": "Parola hatalı."}, status=401)
    audit(request, "guc." + action)
    asyncio.get_running_loop().call_later(1.0, lambda: asyncio.create_task(run("sudo", "-n", "systemctl", action)))
    return web.json_response({"ok": True})


# ---------------------------------------------------------------- terminal
async def ws_terminal(request):
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    pid, fd = pty.fork()
    if pid == 0:
        os.environ.update(TERM="xterm-256color", LANG=os.environ.get("LANG", "C.UTF-8"))
        os.chdir(str(Path.home()))
        os.execvp("bash", ["bash", "-l"])
    loop = asyncio.get_running_loop()
    q: asyncio.Queue = asyncio.Queue()

    def on_read():
        try:
            data = os.read(fd, 65536)
        except OSError:
            data = b""
        q.put_nowait(data)
        if not data:
            loop.remove_reader(fd)

    loop.add_reader(fd, on_read)

    async def pump():
        while True:
            data = await q.get()
            if not data:
                await ws.close()
                return
            await ws.send_bytes(data)

    task = asyncio.create_task(pump())
    try:
        async for msg in ws:
            if msg.type == WSMsgType.BINARY:
                os.write(fd, msg.data)
            elif msg.type == WSMsgType.TEXT:
                try:
                    r = json.loads(msg.data).get("resize")
                    if r:
                        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", int(r[1]), int(r[0]), 0, 0))
                except Exception:
                    pass
    finally:
        task.cancel()
        try:
            loop.remove_reader(fd)
        except Exception:
            pass
        try:
            os.kill(pid, signal.SIGHUP)
        except ProcessLookupError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass
        await asyncio.get_running_loop().run_in_executor(None, lambda: os.waitpid(pid, 0))
    return ws


# ---------------------------------------------------------------- uzak ekran (VNC koprusu)
async def ws_vnc(request):
    ws = web.WebSocketResponse(protocols=("binary",), heartbeat=20)
    await ws.prepare(request)
    try:
        reader, writer = await asyncio.open_connection(*(RDPVIEW_ADDR if request.query.get("src") == "rdp" else VNC_ADDR))
    except OSError:
        await ws.close(code=1011, message=b"vnc kapali")
        return ws

    async def tcp2ws():
        try:
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                await ws.send_bytes(data)
        finally:
            await ws.close()

    task = asyncio.create_task(tcp2ws())
    try:
        async for msg in ws:
            if msg.type == WSMsgType.BINARY:
                writer.write(msg.data)
                await writer.drain()
    finally:
        task.cancel()
        writer.close()
    return ws


# ---------------------------------------------------------------- dosya yoneticisi
def safe(rel: str, *, parent_only=False) -> Path:
    p = ROOTS.safe(rel, parent_only=parent_only)
    if p is None:
        raise web.HTTPForbidden(text="yol dışında")
    return p


def disk_info(path: Path) -> dict:
    """Dosyalar sayfasindaki disk kutusu: tur ve doluluk."""
    try:
        mounts = Path("/proc/mounts").read_text(encoding="utf-8", errors="replace")
    except OSError:
        mounts = ""
    du = shutil.disk_usage(path)
    return {"kind": fileroots.disk_kind(str(path), mounts), "free": du.free, "total": du.total}


async def api_files(request):
    p = safe(request.query.get("path", ""))
    if not p.is_dir():
        raise web.HTTPNotFound()
    items = []
    entries = ROOTS.entries()
    disk_top = p != FILES_ROOT and ROOTS.is_root(p)
    try:
        found = list(os.scandir(p))
    except PermissionError:
        return web.json_response({"error": "Bu klasörü okuma izni yok."}, status=403)
    for e in found:
        if disk_top and e.name == "lost+found":   # yalnizca root okuyabilir
            continue
        try:
            s = e.stat()
            items.append({"name": e.name, "dir": e.is_dir(), "size": s.st_size, "mtime": int(s.st_mtime)})
        except OSError:
            pass
    items.sort(key=lambda x: (not x["dir"], x["name"].lower()))
    if p == FILES_ROOT:
        items[:0] = [{"name": n, "dir": True, "size": 0, "mtime": int(r.stat().st_mtime), "root": True} for n, r in entries]
    # disk kutulari her klasorde gelir (hizli gecis); ilki indirmelerin durdugu ana bolum
    disks = [{"name": "", **disk_info(FILES_ROOT), "kind": "main"}] + [{"name": n, **disk_info(r)} for n, r in entries] if entries else []
    du = shutil.disk_usage(ROOTS.base(p))
    return web.json_response({"path": ROOTS.rel(p), "items": items, "disks": disks,
                              "free": du.free, "total": du.total})


async def api_folders(request):
    entries = ROOTS.entries()
    added = {x["name"]: x["path"] for x in added_folders()}
    auto = ROOTS.depot()
    shown = [{"name": ROOTS.name(), "path": str(auto), "auto": True, "mounted": True}] if auto else []
    managed = {x["name"] for x in added_folders() if x.get("disk")}   # panelin bagladiklari "Ayir" ile cikarilir
    shown += [{"name": n, "path": p, "auto": False, "managed": n in managed, "mounted": any(n == e for e, _ in entries)} for n, p in added.items()]
    taken = {x["path"] for x in shown}
    candidates = []
    for m in fileroots.mounted():
        if m in taken or Path(m) == FILES_ROOT or Path(m) in FILES_ROOT.parents:
            continue
        try:
            du = shutil.disk_usage(m)
        except OSError:
            continue
        candidates.append({"path": m, "total": du.total, "free": du.free, "writable": os.access(m, os.W_OK)})
    return web.json_response({"added": shown, "candidates": candidates})


def _write_json(name: str, data) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = DATA / (name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(DATA / name)


def _move_share_links(old: str, new: str) -> None:
    """Diskin gorunen adi degisince daha once verilmis paylasim baglantilari calismaya devam etsin."""
    try:
        links = json.loads((DATA / "shares.json").read_text(encoding="utf-8"))
        hit = [x for x in links.values() if str(x.get("path", "")).startswith(old + "/")]
    except (OSError, ValueError, AttributeError):
        return
    for x in hit:
        x["path"] = new + x["path"][len(old):]
    if hit:
        _write_json("shares.json", links)


async def api_folders_set(request):
    import features as F
    try:
        b = await request.json()
    except Exception:
        return F.bad("Geçersiz istek.")
    op, name = b.get("op"), str(b.get("name") or "").strip()
    await F.reauth(sys.modules[__name__], request, str(b.get("password", "")))
    added = added_folders()
    if op == "add":
        path = str(b.get("path") or "")
        listed = json.loads((await api_folders(request)).text)["candidates"]
        if path not in {c["path"] for c in listed}:
            return F.bad("Bu disk listede yok.")
        taken = [x["name"] for x in added] + [n for n, _ in ROOTS.entries()] + os.listdir(FILES_ROOT)
        err = fileroots.name_error(name, taken)
        if err:
            return F.bad(err)
        added.append({"name": name, "path": path})
    elif op == "remove":
        if name not in [x["name"] for x in added]:
            return F.bad("Bu klasör kaldırılamaz.")
        if any(x["name"] == name and x.get("disk") for x in added):
            return F.bad("Bu diski panel bağladı; 'Disk ekle' penceresinde 'Ayır' deyin.")
        added = [x for x in added if x["name"] != name]
    elif op == "rename":
        new, auto = str(b.get("to") or "").strip(), ROOTS.depot() is not None and name == ROOTS.name()
        row = next((x for x in added if x["name"] == name), None)
        if not auto and not row:
            return F.bad("Bu disk listede yok.")
        if not auto and row.get("disk"):   # ad, baglama klasorunun ve Samba paylasiminin da adi
            return F.bad("Bu diski panel bağladı; adını değiştirmek için 'Ayır' deyip yeni adla bağlayın.")
        taken = [x["name"] for x in added] + [n for n, _ in ROOTS.entries()]
        err = fileroots.name_error(new, [n for n in taken if n != name] + os.listdir(FILES_ROOT))
        if err:
            return F.bad(err)
        if auto:
            _write_json("depot.json", {"name": new})
        else:
            row["name"] = new
        _move_share_links(name, new)
        audit(request, "dosya.disk_ad", f"{name} -> {new}")
    else:
        return F.bad("Geçersiz istek.")
    _write_json("folders.json", added)
    if op != "rename":
        audit(request, f"dosya.disk_{'ekle' if op == 'add' else 'kaldir'}", name)
    return web.json_response({"ok": True})


async def api_download(request):
    p = safe(request.query.get("path", ""))
    if not p.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(p, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(p.name)}"})


async def api_upload(request):
    import files_ext
    d = safe(request.query.get("path", ""))
    if not d.is_dir():
        raise web.HTTPNotFound()
    rel = files_ext.clean_relpath(request.query.get("rel", ""))
    if rel is None:
        return web.json_response({"error": "Geçersiz klasör yolu."}, status=400)
    mode = request.query.get("on_conflict", "overwrite")
    if mode not in ("overwrite", "skip", "rename"):
        return web.json_response({"error": "Geçersiz çakışma seçeneği."}, status=400)
    if rel:
        cur = d
        for part in rel.split("/"):   # her basamak guvenlik denetiminden gecer
            cur = cur / part
            safe(ROOTS.rel(cur), parent_only=True)
            if cur.exists() and not cur.is_dir():
                return web.json_response({"error": f"Yolda aynı adlı dosya var: {part}"}, status=409)
            cur.mkdir(exist_ok=True)
        d = cur
        safe(ROOTS.rel(d))
    reader = await request.multipart()
    saved, skipped = [], []
    async for part in reader:
        if part.filename:
            name = os.path.basename(part.filename.replace("\\", "/"))
            if not name or name in (".", ".."):
                continue
            dest = d / name
            safe(ROOTS.rel(dest), parent_only=True)
            if dest.is_dir() or (dest.exists() and mode == "skip"):   # klasorun uzerine asla yazilmaz
                while await part.read_chunk(1 << 20):
                    pass
                skipped.append(name)
                continue
            if dest.exists() and mode == "rename":
                name = files_ext.unique_name(d, name)
                dest = d / name
            tmp = dest.with_name(dest.name + ".part")
            with open(tmp, "wb") as f:
                while chunk := await part.read_chunk(1 << 20):
                    f.write(chunk)
            tmp.replace(dest)
            saved.append(name)
            audit(request, "dosya.yukle", ROOTS.rel(dest))
    return web.json_response({"ok": True, "saved": saved, "skipped": skipped})


async def api_file_op(request):
    body = await request.json()
    op, rel = body.get("op"), body.get("path", "")
    if op in ("mkdir", "delete", "rename"):
        audit(request, "dosya." + op, rel)
    if op == "mkdir":
        p = safe(rel, parent_only=True)
        safe(rel).mkdir(exist_ok=False)
    elif op == "delete":
        p = safe(rel, parent_only=True)
        t = ROOTS.join(rel)[1]
        if ROOTS.is_root(t):
            raise web.HTTPForbidden()
        if t.is_symlink() or t.is_file():
            t.unlink()
        elif t.is_dir():
            shutil.rmtree(t)
        else:
            raise web.HTTPNotFound()
    elif op == "rename":
        safe(rel, parent_only=True)
        new = os.path.basename(body.get("to", ""))
        if not new or new in (".", ".."):
            raise web.HTTPBadRequest()
        src = ROOTS.join(rel)[1]
        if not src.exists() or ROOTS.is_root(src):
            raise web.HTTPNotFound()
        dst = src.with_name(new)
        if dst.exists():
            return web.json_response({"error": "aynı isimde öğe var"}, status=409)
        src.rename(dst)
    else:
        raise web.HTTPBadRequest()
    return web.json_response({"ok": True})


# ---------------------------------------------------------------- statik
async def index(request):
    return web.FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})


def make_app():
    import features
    app = web.Application(middlewares=[guard], client_max_size=1024 ** 4)
    r = app.router
    r.add_get("/api/ping", api_ping)
    r.add_get("/api/me", api_me)
    r.add_post("/api/login", api_login)
    r.add_post("/api/logout", api_logout)
    r.add_get("/api/metrics", api_metrics)
    r.add_get("/api/info", api_info)
    r.add_get("/api/services", api_services)
    r.add_post("/api/services/{name}/{action}", api_service_action)
    r.add_get("/api/services/{name}/logs", api_service_logs)
    r.add_post("/api/power/{action:reboot|poweroff}", api_power)   # sinirsiz {action}, /api/power/lid gibi rotalari yutuyordu
    r.add_get("/api/files", api_files)
    r.add_get("/api/files/folders", api_folders)
    r.add_post("/api/files/folders", api_folders_set)
    r.add_get("/api/files/download", api_download)
    r.add_post("/api/files/upload", api_upload)
    r.add_post("/api/files/op", api_file_op)
    r.add_get("/ws/terminal", ws_terminal)
    r.add_get("/ws/vnc", ws_vnc)
    import catalog
    import system
    import servers
    import notify
    import updates
    import secupdates
    import autoreboot
    import backups_ext
    import credentials
    import docker_ext
    import svcmanage
    import svcports
    import domains
    import procs
    import totp
    import power_ext
    import files_ext
    import docker_adv
    import net_ext
    import telegram_bot
    import hwinfo
    import linkdiag
    import speedtest
    import backup_test
    import backup_inc
    import weekly
    import export
    import statuspage
    import energy
    import imgscan
    import widgets
    import access
    import confver
    import drdoc
    import mcp
    import homepage_import
    import changes
    import filever
    import srvbrowse
    import demo
    if demo.enabled():
        demo.apply(sys.modules[__name__])
        demo.register(app, sys.modules[__name__])   # widgets'tan once: ilk rota kazanir
    features.register(app, sys.modules[__name__])
    backups_ext.register(app, sys.modules[__name__])
    catalog.register(app, sys.modules[__name__])
    system.register(app, sys.modules[__name__])
    servers.register(app, sys.modules[__name__])
    notify.register(app, sys.modules[__name__])
    updates.register(app, sys.modules[__name__])
    secupdates.register(app, sys.modules[__name__])
    autoreboot.register(app, sys.modules[__name__])
    credentials.register(app, sys.modules[__name__])
    procs.register(app, sys.modules[__name__])
    docker_ext.register(app, sys.modules[__name__])
    svcmanage.register(app, sys.modules[__name__])
    svcports.register(app, sys.modules[__name__])
    domains.register(app, sys.modules[__name__])
    totp.register(app, sys.modules[__name__])
    power_ext.register(app, sys.modules[__name__])
    files_ext.register(app, sys.modules[__name__])
    docker_adv.register(app, sys.modules[__name__])
    net_ext.register(app, sys.modules[__name__])
    telegram_bot.register(app, sys.modules[__name__])
    hwinfo.register(app, sys.modules[__name__])
    linkdiag.register(app, sys.modules[__name__])
    speedtest.register(app, sys.modules[__name__])
    backup_inc.register(app, sys.modules[__name__])
    backup_test.register(app, sys.modules[__name__])
    weekly.register(app, sys.modules[__name__])
    export.register(app, sys.modules[__name__])
    statuspage.register(app, sys.modules[__name__])
    energy.register(app, sys.modules[__name__])
    imgscan.register(app, sys.modules[__name__])
    widgets.register(app, sys.modules[__name__])
    access.register(app, sys.modules[__name__])
    confver.register(app, sys.modules[__name__])
    drdoc.register(app, sys.modules[__name__])
    mcp.register(app, sys.modules[__name__])
    homepage_import.register(app, sys.modules[__name__])
    changes.register(app, sys.modules[__name__])
    filever.register(app, sys.modules[__name__])
    srvbrowse.register(app, sys.modules[__name__])
    r.add_get("/", index)
    r.add_static("/", WEB, follow_symlinks=False)
    app.cleanup_ctx.append(sampler)
    app.cleanup_ctx.append(code_watch)
    return app


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "set-password":
        set_password_cli(from_stdin="--stdin" in sys.argv[2:])
    else:
        FILES_ROOT.mkdir(parents=True, exist_ok=True)
        web.run_app(make_app(), host=HOST, port=PORT, print=lambda *_: None)
