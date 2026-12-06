"""NextLoom - servis kaldirma, geri kurma ve varsayilana sifirlama (yalnizca ana compose'daki bilinen servisler).

Hicbir veri silinmez: servisin klasoru ~/nextloom/old/<servis>-<tarih>/ altina tasinir. Neyin tasinacagi compose'dan
turetilmez (compose'larda indirilenler, /depo ve docker.sock da baglidir); asagidaki sabit tablo gecerlidir.
"""
import asyncio
import json
import os
import re
import stat
import time
from pathlib import Path

from aiohttp import ClientError, ClientSession, ClientTimeout, web

import features as F

# servis -> services/ altinda yalnizca ona ait veri klasorleri; tabloda olmayan servise (caddy dahil) dokunulmaz
DATA_DIRS = {
    "adguardhome": ("adguard-work", "adguard-conf"),
    "stremio-server": ("stremio-cache",),
    "portainer": ("portainer-data",),
    "uptime-kuma": ("uptime-kuma-data",),
    "qbittorrent": ("qbittorrent-config",),
    "jellyfin": ("jellyfin-config",),
    "vaultwarden": ("vaultwarden-data",),
    "open-webui": ("open-webui-data",),
    "syncthing": ("syncthing-data/config",),   # syncthing-data'nin geri kalani (orn. Sync/) kullanicinin esitlenen dosyalari
    "tailscale": ("tailscale-data",),
    "samba": (),
}
NO_RESET = {"vaultwarden": "Yeni üyelik kapalı olduğu için sıfırlanan kasaya kimse giremez.",
            "samba": "Samba'nın ayarları 'Samba ayarları' penceresinden değiştirilir."}
ADGUARD_USER = re.compile(r"[A-Za-z0-9_.-]{1,32}")
ADGUARD_URL = "http://127.0.0.1:3000/control/install/configure"   # compose'da ilk kurulum ekraninin portu


def old_root() -> Path:
    return F.LAYOUT.root / "old"


def removed(core) -> dict:
    try:
        data = json.loads((core.DATA / "removed.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_removed(core, data: dict):
    core.DATA.mkdir(parents=True, exist_ok=True)
    tmp = core.DATA / "removed.json.tmp"
    tmp.write_text(json.dumps(data))
    os.chmod(tmp, 0o600)
    tmp.replace(core.DATA / "removed.json")


def signups_open() -> bool:
    """Sihirbaz Vaultwarden'i ilk hesap acilabilsin diye uyelige acik kurar."""
    try:
        return "VW_SIGNUPS=true" in F.ENV_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False


def flags(container: dict) -> dict:
    """Servis kartinda hangi dugmeler cikacak."""
    name = container.get("Names")
    mine = f"com.docker.compose.project.working_dir={F.EV}" in (container.get("Labels") or "").split(",")
    ok = mine and name in DATA_DIRS
    return {"removable": ok, "resettable": ok and name not in NO_RESET}


def forget_returned(core, existing) -> dict:
    """Baska yoldan (Portainer, terminal) geri gelmis servisler artik 'kaldirilmis' sayilmaz; kalanlari dondurur."""
    gone = removed(core)
    left = {k: v for k, v in gone.items() if k not in existing}
    if left != gone:
        save_removed(core, left)
    return left


async def up_all_args(core, base: list, working_dir: str) -> list | None:
    """Compose projesinin tamamini ayaga kaldirirken kaldirilmis servisler geri gelmesin. None: liste alinamadi."""
    gone = removed(core)
    if not gone or Path(working_dir) != F.EV:
        return ["up", "-d"]
    rc, out = await F.sh(*base, "config", "--services", timeout=20)
    keep = [s for s in (ln.strip() for ln in out.splitlines()) if s and s not in gone]
    if rc != 0 or not keep:
        return None
    return ["up", "-d", "--no-deps", *keep]


def compose(project: str, *args: str) -> list:
    return ["docker", "compose", "-p", project, "--project-directory", str(F.EV), *args]


async def project_of(name: str) -> str | None:
    """Konteyner bizim ana compose'dan baslatildiysa proje adi."""
    fmt = "\x1f".join('{{index .Config.Labels "com.docker.compose.%s"}}' % k for k in ("project", "project.working_dir"))
    rc, out = await F.sh("docker", "inspect", "-f", fmt, name, timeout=10)
    vals = out.strip().split("\x1f")
    return vals[0] if rc == 0 and len(vals) == 2 and vals[0] and Path(vals[1]) == F.EV else None


async def move_data(name: str) -> tuple[str, str]:
    """(tasinan klasorun yolu, hata). Yerine ayni sahip ve izinle bos klasor birakilir."""
    found = [(F.EV / d) for d in DATA_DIRS[name] if (F.EV / d).is_dir()]
    if any(p.is_symlink() for p in found):
        return "", "Veri klasörü bir kısayol (symlink); elle taşıyın."
    if not found:
        return "", ""
    dest = old_root() / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}"
    while dest.exists():
        dest = dest.with_name(dest.name + "-2")
    dest.mkdir(parents=True)
    os.chmod(dest, 0o700)
    for src in found:
        st = src.stat()
        rc, out = await F.sh("mv", "-n", "--", str(src), str(dest / src.name), sudo=True, timeout=600, mut=True)
        if rc != 0:
            return str(dest), "Veri taşınamadı: " + out.strip()[-200:]
        rc, out = await F.sh("install", "-d", "-o", str(st.st_uid), "-g", str(st.st_gid), "-m", format(stat.S_IMODE(st.st_mode), "o"),
                             str(src), sudo=True, mut=True)
        if rc != 0:
            return str(dest), "Boş veri klasörü oluşturulamadı: " + out.strip()[-200:]
    return str(dest), ""


async def adguard_setup(user: str, password: str) -> str:
    """Sifirlanan AdGuard'in ilk kurulumunu tamamlar (kurulum ekrani disaridan erisilemeyen portta). Hata metni dondurur."""
    body = {"web": {"ip": "0.0.0.0", "port": 80}, "dns": {"ip": "0.0.0.0", "port": 53}, "username": user, "password": password}
    last = "yanıt yok"
    async with ClientSession(timeout=ClientTimeout(total=15)) as s:
        for _ in range(30):
            try:
                async with s.post(ADGUARD_URL, json=body) as r:
                    if r.status == 200:
                        return ""
                    last = (await r.text()).strip()[:200] or str(r.status)
                    if r.status == 400:
                        break
            except (ClientError, asyncio.TimeoutError, OSError) as e:
                last = str(e)[:200]
            await asyncio.sleep(2)
    return last


def register(app, core):
    r = app.router
    lock = asyncio.Lock()

    async def start(project: str, name: str, timeout: int = 900) -> tuple[bool, str]:
        rc, out = await F.sh(*compose(project, "up", "-d", "--no-deps", name), timeout=timeout, mut=True)
        return rc == 0, out.strip()[-300:]

    async def remove(name: str, wipe: bool):
        project = await project_of(name)
        if not project:
            return F.bad("Bu servis panelin ana kurulumunda bulunamadı.", 404)
        rc, out = await F.sh(*compose(project, "rm", "-s", "-f", name), timeout=180, mut=True)
        if rc != 0:
            return F.bad("Servis kaldırılamadı: " + out.strip()[-300:], 500)
        save_removed(core, {**removed(core), name: {"project": project}})
        moved, error = await move_data(name) if wipe else ("", "")
        if error:
            return F.bad(f"Servis kaldırıldı ama veriler taşınamadı. {error}", 500)
        return web.json_response({"ok": True, "moved": moved})

    async def reinstall(name: str, user: str, password: str):
        gone = removed(core)
        if name not in gone:
            return F.bad("Bu servis kaldırılmış görünmüyor.", 409)
        never = bool(gone[name].get("never"))   # sihirbazda secilmemis: ilk kez kuruluyor
        first_adguard = never and name == "adguardhome"
        if first_adguard:
            if not (ADGUARD_USER.fullmatch(user) and len(password) >= 8):
                return F.bad("AdGuard için yeni kullanıcı adı (harf, rakam) ve en az 8 karakterlik parola girin.")
            import basestack
            await basestack.prepare_adguard()
        ok, out = await start(gone[name]["project"], name, 1800 if never else 900)
        error = "" if ok else out
        if ok and first_adguard:
            error = await adguard_setup(user, password)
        if error:
            if never:   # yarim konteyner kalirsa kart "kurulu" gorunur
                await F.sh(*compose(gone[name]["project"], "rm", "-s", "-f", name), timeout=180, mut=True)
                save_removed(core, {**removed(core), name: gone[name]})   # liste yenilenirken silinmis olabilir
            return F.bad("Servis kurulamadı: " + error, 500)
        save_removed(core, {k: v for k, v in removed(core).items() if k != name})
        return web.json_response({"ok": True})

    async def reset(name: str, user: str, password: str):
        if name in NO_RESET:
            return F.bad(NO_RESET[name], 409)
        if name == "adguardhome" and not (ADGUARD_USER.fullmatch(user) and len(password) >= 8):
            return F.bad("AdGuard için yeni kullanıcı adı (harf, rakam) ve en az 8 karakterlik parola girin.")
        project = await project_of(name)
        if not project:
            return F.bad("Bu servis panelin ana kurulumunda bulunamadı.", 404)
        rc, out = await F.sh(*compose(project, "rm", "-s", "-f", name), timeout=180, mut=True)
        if rc != 0:
            return F.bad("Servis durdurulamadı: " + out.strip()[-300:], 500)
        moved, error = await move_data(name)
        ok, out = await start(project, name)
        if not ok:
            save_removed(core, {**removed(core), name: {"project": project}})
            return F.bad(f"Servis yeniden başlatılamadı ('Geri kur' ile deneyin). Eski veriler: {moved or 'yerinde'}. {out}", 500)
        if error:
            return F.bad(f"Sıfırlanamadı; servis yeniden başlatıldı. {error}", 500)
        if name == "adguardhome":
            error = await adguard_setup(user, password)
            if error:
                return F.bad(f"AdGuard sıfırlandı ama ilk kurulumu tamamlanamadı: {error}. Eski veriler: {moved}", 500)
        return web.json_response({"ok": True, "moved": moved})

    async def close_signups():
        project = await project_of("vaultwarden")
        if not project:
            return F.bad("Bu servis panelin ana kurulumunda bulunamadı.", 404)
        if not signups_open():
            return web.json_response({"ok": True})
        lines = F.ENV_FILE.read_text(encoding="utf-8").split("\n")
        F.write_keeping_mode(F.ENV_FILE, "\n".join("VW_SIGNUPS=false" if ln.rstrip("\r") == "VW_SIGNUPS=true" else ln for ln in lines))
        ok, out = await start(project, "vaultwarden")
        if not ok:
            F.write_keeping_mode(F.ENV_FILE, "\n".join(lines))   # uyari kaybolmasin: uyelik hala acik
            return F.bad("Üyelik kapatılamadı: " + out, 500)
        return web.json_response({"ok": True})

    async def api_manage(request):
        name, op = request.match_info["name"], request.match_info["op"]
        try:
            b = await request.json()
        except ValueError:
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        closing = (name, op) == ("vaultwarden", "close-signups")
        if name not in DATA_DIRS or not (closing or op in ("remove", "reinstall", "reset")):
            return F.bad("Bu servis kaldırılamaz ya da sıfırlanamaz.", 404)
        if lock.locked():
            return F.bad("Başka bir servis işlemi sürüyor; bitmesini bekleyin.", 409)
        async with lock:
            if closing:
                res = await close_signups()
            elif op == "remove":
                res = await remove(name, b.get("wipe") is True)
            elif op == "reinstall":
                res = await reinstall(name, str(b.get("user", "")).strip(), str(b.get("new", "")))
            else:
                res = await reset(name, str(b.get("user", "")).strip(), str(b.get("new", "")))
        core._cache["ps"] = (0.0, core._cache["ps"][1])
        action = {"remove": "servis.kaldir", "reinstall": "servis.geri_kur", "reset": "servis.sifirla", "close-signups": "servis.uyelik_kapat"}[op]
        core.audit(request, action, f"{name}{' (veriler tasindi)' if op == 'remove' and b.get('wipe') is True else ''}: {'tamam' if res.status == 200 else 'hata'}")
        return res

    r.add_post("/api/svcmanage/{name}/{op}", api_manage)
