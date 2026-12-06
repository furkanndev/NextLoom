"""NextLoom - otomatik guvenlik guncellemeleri (unattended-upgrades).

Panel ayri bir zamanlayici yazmaz: Debian/Ubuntu'nun kendi `unattended-upgrades` paketini kurar ve
`/etc/apt/apt.conf.d/52nextloom-security` dosyasiyla YALNIZCA guvenlik deposundan gelen paketleri
her gun kurmasini saglar. Dosya paketin varsayilan ayarindan sonra okunur ve izin listesini sifirlar;
boylece Linux Mint gibi turev dagitimlarda (kimligi "Linuxmint", kod adi "zena") izin listesinin hic
eslesmemesi ya da gereginden genis olmasi onlenir; izinli depo, dagitimin ana (Ubuntu/Debian) kod adindan uretilir.
Otomatik yeniden baslatma kapali birakilir: gerekirse "Otomatik yeniden baslatma" ayari karar verir.
"""
import asyncio
import re
import time
from pathlib import Path

from aiohttp import web

import features as F

CONF = Path("/etc/apt/apt.conf.d/52nextloom-security")
LOG = Path("/var/log/unattended-upgrades/unattended-upgrades.log")
OS_RELEASE = Path("/etc/os-release")
PKG = "unattended-upgrades"
TIMERS = ("apt-daily.timer", "apt-daily-upgrade.timer")
ENV = ("env", "DEBIAN_FRONTEND=noninteractive")
CODENAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")


def read_release(text: str) -> dict:
    out = {}
    for ln in text.splitlines():
        k, sep, v = ln.partition("=")
        if sep and k.strip():
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def security_origins(rel: dict) -> list[str] | None:
    """Dagitimin ana (upstream) guvenlik deposunu gosteren izin listesi girdileri; taninmayan dagitim: None."""
    ids = {rel.get("ID", "").lower(), *rel.get("ID_LIKE", "").lower().split()}
    ubuntu_base = rel.get("UBUNTU_CODENAME", "")
    if ubuntu_base and CODENAME_RE.match(ubuntu_base) and ("ubuntu" in ids):
        return [f"origin=Ubuntu,archive={ubuntu_base}-security"]
    code = rel.get("VERSION_CODENAME", "")
    if not CODENAME_RE.match(code):
        return None
    if rel.get("ID", "").lower() == "ubuntu":
        return [f"origin=Ubuntu,archive={code}-security"]
    if "debian" in ids and "ubuntu" not in ids:
        base = rel.get("DEBIAN_CODENAME") or code
        if not CODENAME_RE.match(base):
            return None
        return [f"origin=Debian,codename={base}-security,label=Debian-Security",
                f"origin=Debian,codename={base},label=Debian-Security"]
    return None


def conf_text(enabled: bool, origins: list[str]) -> str:
    lines = ["// NextLoom: otomatik guvenlik guncellemeleri (panelden yonetilir; elle degistirmeyin)",
             'APT::Periodic::Update-Package-Lists "1";',
             f'APT::Periodic::Unattended-Upgrade "{1 if enabled else 0}";',
             "#clear Unattended-Upgrade::Allowed-Origins;",
             "#clear Unattended-Upgrade::Origins-Pattern;",
             "Unattended-Upgrade::Allowed-Origins {"]
    lines += [f'    "{o}";' for o in origins]
    lines += ["};",
              'Unattended-Upgrade::Automatic-Reboot "false";',
              'Unattended-Upgrade::Remove-Unused-Dependencies "false";',
              'Unattended-Upgrade::AutoFixInterruptedDpkg "true";',
              'Dpkg::Options { "--force-confold"; };', ""]
    return "\n".join(lines)


def conf_enabled(text: str) -> bool:
    return bool(re.search(r'^APT::Periodic::Unattended-Upgrade\s+"1"\s*;', text, re.M))


def recent_log(text: str, n: int = 10) -> list[str]:
    """Gunlugun son anlamli satirlari (kurulan paketler, hatalar)."""
    keep = [ln.strip() for ln in text.splitlines()
            if re.search(r"(Packages that will be upgraded|All upgrades installed|No packages found|ERROR|WARNING|Installing|Packages with upgradable)", ln)]
    return keep[-n:]


def register(app, core):
    r = app.router
    job = {"state": "idle", "started": 0, "msg": ""}

    async def installed() -> bool:
        rc, out = await F.sh("dpkg-query", "-W", "-f=${Status}", PKG, timeout=10)
        return rc == 0 and "install ok installed" in out

    def read(p: Path) -> str:
        try:
            return p.read_text(errors="replace")
        except OSError:
            return ""

    async def api_get(request):
        has_apt = bool(core.shutil.which("apt-get"))
        origins = security_origins(read_release(read(OS_RELEASE)))
        inst = await installed() if has_apt else False
        cfg = read(CONF)
        timers_on = True
        if has_apt:
            for t in TIMERS:
                rc, out = await F.sh("systemctl", "is-enabled", t, timeout=5)
                if rc != 0:
                    timers_on = False
        return web.json_response({"has_apt": has_apt, "supported": origins is not None, "installed": inst,
                                  "enabled": inst and conf_enabled(cfg), "timers": timers_on,
                                  "job": job, "log": recent_log(read(LOG)) if inst else [],
                                  "reboot_required": Path("/var/run/reboot-required").exists()})

    async def apply(enabled: bool, origins: list[str]):
        job.update(state="running", started=int(time.time()), msg="Kuruluyor" if enabled else "Kapatılıyor")
        try:
            if enabled and not await installed():
                rc, out = await F.sh(*ENV, "apt-get", "install", "-y", "-q", PKG, sudo=True, timeout=900, mut=True)
                if rc != 0:
                    job.update(state="error", msg="Paket kurulamadı: " + out.strip()[-300:])
                    return
            rc, out = await F.sh("tee", str(CONF), stdin=conf_text(enabled, origins), sudo=True, mut=True)
            if rc != 0:
                job.update(state="error", msg="Ayar dosyası yazılamadı: " + out.strip()[-300:])
                return
            if enabled:
                rc, out = await F.sh("apt-config", "dump", "Unattended-Upgrade::Allowed-Origins", timeout=10)
                # izin listesi yalnizca bizim guvenlik girdilerinden olusmali (dagitimin varsayilan girdileri silinmis olmali)
                if not F.DRYRUN and (rc != 0 or "${distro_id}" in out or not all(o in out for o in origins)):
                    job.update(state="error", msg="İzin listesi beklenen gibi oluşmadı; güvenlik güncellemesi etkin değil. Ayrıntı: apt-config dump Unattended-Upgrade")
                    rc, out = await F.sh("tee", str(CONF), stdin=conf_text(False, origins), sudo=True, mut=True)
                    return
                await F.sh("systemctl", "enable", "--now", *TIMERS, sudo=True, timeout=30, mut=True)
            job.update(state="done", msg="Açıldı" if enabled else "Kapatıldı")
        except Exception as e:  # noqa: BLE001
            job.update(state="error", msg=type(e).__name__)
        finally:
            core.audit_sys("guvenlik_guncellemesi." + ("ac" if enabled else "kapat"), job["state"])

    async def api_set(request):
        if not core.shutil.which("apt-get"):
            return F.bad("Bu sunucuda apt yok.", 404)
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        enabled = bool(b.get("enabled"))
        origins = security_origins(read_release(read(OS_RELEASE)))
        if enabled and not origins:
            return F.bad("Bu dağıtım tanınmadı; güvenlik deposu belirlenemedi.")
        if job["state"] == "running" or (hasattr(core, "update_running") and core.update_running()):
            return F.bad("Başka bir güncelleme işlemi sürüyor; bitince tekrar deneyin.", 409)
        origins = origins or []
        core.audit(request, "guvenlik_guncellemesi.ayar", "açık" if enabled else "kapalı")
        asyncio.create_task(apply(enabled, origins))
        return web.json_response({"ok": True})

    r.add_get("/api/secupdates", api_get)
    r.add_post("/api/secupdates", api_set)
