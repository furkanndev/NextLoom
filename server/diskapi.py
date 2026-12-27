"""Panelden disk baglama/ayirma, bos diski bicimlendirme ve Samba paylasimi. fstab ve baglama sudo ile; her islem panel parolasi ister."""
import asyncio
import json
import os
import time
import uuid as uuidlib
from pathlib import Path

from aiohttp import web

import disks
import features as F
import sambacfg

FSTAB = Path("/etc/fstab")
LSBLK = ("lsblk", "-J", "-b", "-o", "NAME,PATH,TYPE,FSTYPE,UUID,LABEL,SIZE,MOUNTPOINT,MODEL,SERIAL,WWN,RO")
EMPTY_TABLES = {"gpt", "dos", "PMBR"}   # bolumu olmayan bolum tablosu veri sayilmaz


class Refused(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


async def lsblk() -> dict:
    rc, out = await F.sh(*LSBLK, timeout=20)
    try:
        return json.loads(out) if rc == 0 else {}
    except ValueError:
        return {}


def is_mounted(path: str) -> bool:
    return os.path.ismount(path)


async def root(*cmd, timeout=60):
    return await F.sh(*cmd, sudo=True, mut=True, timeout=timeout)


def register(app, core, samba_lock: asyncio.Lock):
    lock = asyncio.Lock()   # fstab ve folders.json ayni anda iki istekle degismesin

    def managed() -> dict:
        return {x["name"]: x for x in core.added_folders() if x.get("disk")}

    def save_folders(rows: list):
        core.DATA.mkdir(parents=True, exist_ok=True)
        tmp = core.DATA / "folders.tmp"
        tmp.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        tmp.replace(core.DATA / "folders.json")

    def samba_removed() -> bool:
        import svcmanage
        return "samba" in svcmanage.removed(core)

    def shared() -> list[str]:
        try:
            return sambacfg.disk_shares(F.samba_paths()[1].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    async def set_share(name: str, on: bool):
        async with samba_lock:
            try:
                old = [p.read_text(encoding="utf-8") for p in F.samba_paths()]
                new = sambacfg.set_disk_share(*old, name, on)
            except OSError:
                raise Refused("Samba ayar dosyaları okunamadı.")
            except ValueError as e:
                raise Refused(str(e))
            if list(new) == old:
                return
            if samba_removed():
                if on:
                    raise Refused("Samba kaldırılmış; önce Servisler sayfasında 'Geri kur' deyin.", 409)
                for path, text in zip(F.samba_paths(), new):   # kaldirilmis servis baslatilmaz
                    F.write_keeping_mode(path, text)
                return
            ok, out = await F.samba_write(old, new)
            if not ok:
                raise Refused("Samba yeni ayarla açılmadı; eski ayarlar geri yüklendi. " + out.strip()[-200:], 500)

    async def install_fstab(text: str, check: str = ""):
        """Eskisinin yedegi alinip yeni fstab yerine konur. check: once tek basina denetlenecek yeni satir
        (butun dosya denetlenirse takili olmayan baska bir diskin satiri islemi durdurur)."""
        core.DATA.mkdir(parents=True, exist_ok=True)
        tmp = core.DATA / "fstab.new"
        try:
            if check:
                tmp.write_text(check + "\n", encoding="utf-8", newline="")
                rc, out = await root("findmnt", "--verify", "--tab-file", str(tmp))
                if rc != 0:
                    raise Refused("Yeni disk ayarı denetimden geçmedi; hiçbir şey değişmedi. " + out.strip()[-300:], 500)
            tmp.write_text(text, encoding="utf-8", newline="")
            rc, out = await root("cp", "-p", str(FSTAB), f"{FSTAB}.nextloom-{time.strftime('%Y%m%d-%H%M%S')}")
            if rc == 0:
                rc, out = await root("install", "-m", "644", "-o", "root", "-g", "root", str(tmp), str(FSTAB))
            if rc != 0:
                raise Refused("/etc/fstab yazılamadı. " + out.strip()[-200:], 500)
        finally:
            tmp.unlink(missing_ok=True)
        await root("systemctl", "daemon-reload")

    def check_name(name: str, fstab: str) -> str:
        """Ad kullanilabilirse baglama klasorunun yolu; degilse Refused."""
        taken = [x["name"] for x in core.added_folders()] + [n for n, _ in core.ROOTS.entries()] + os.listdir(core.FILES_ROOT) + shared()
        err = disks.name_error(name, taken)
        if err:
            raise Refused(err)
        mp = disks.mount_point(name)
        if disks.fstab_remove(fstab, name) != fstab:
            raise Refused("Bu ad disk ayarlarında kullanılıyor, başka bir ad yazın.")
        if is_mounted(mp) or (os.path.isdir(mp) and os.listdir(mp)):
            raise Refused("Bu adla dolu bir klasör var, başka bir ad yazın.")
        return mp

    async def format_disk(name: str, format_id: str) -> str:
        """Yalnizca tamamen bos diski ext4 yapar ve yeni UUID'yi dondurur. Diskte herhangi bir iz varsa dokunmaz."""
        fstab = FSTAB.read_text(encoding="utf-8")
        check_name(name, fstab)   # ad sorunu, disk degismeden once anlasilsin
        found = next((c for c in disks.candidates(await lsblk(), fstab) if format_id and c["format_id"] == format_id), None)
        if not found:
            raise Refused("Bu boş disk listede yok. Pencereyi kapatıp yeniden açın.")
        dev = found["device"]
        # lsblk'nin tanimadigi izler (LVM, RAID, ZFS ...) aygitin kendisinden okunur
        rc, out = await root("wipefs", "-n", "--noheadings", "-O", "TYPE", dev)
        if rc != 0:
            raise Refused("Disk okunamadı; biçimlendirilmedi. " + out.strip()[-200:], 500)
        traces = sorted(set(out.split()) - EMPTY_TABLES)
        if traces:
            raise Refused("Disk boş değil, biçimlendirilmedi. Bulunan iz: " + ", ".join(traces)[:100], 409)
        rc, out = await root("wipefs", "-a", dev)   # eski bos bolum tablosu yeni dosya sistemini gizlemesin
        if rc != 0:
            raise Refused("Disk hazırlanamadı; biçimlendirilmedi. " + out.strip()[-200:], 500)
        uuid = str(uuidlib.uuid4())
        rc, out = await root("mkfs.ext4", "-q", "-F", "-m", "0", "-L", name[:16], "-U", uuid, dev, timeout=3600)
        if rc != 0:
            raise Refused("Disk biçimlendirilemedi. " + out.strip()[-300:], 500)
        for _ in range(10):   # yeni UUID'nin lsblk'de gorunmesi beklenir
            await root("udevadm", "settle", "--timeout=10")
            if any(c["uuid"] == uuid for c in disks.candidates(await lsblk(), fstab)):
                break
            await asyncio.sleep(1)
        return uuid

    async def attach(name: str, uuid: str, own: bool):
        old = FSTAB.read_text(encoding="utf-8")
        mp = check_name(name, old)
        found = next((c for c in disks.candidates(await lsblk(), old) if c["usable"] and c["uuid"] == uuid), None)
        if not found:
            raise Refused("Bu disk listede yok. Pencereyi kapatıp yeniden açın.")
        try:
            line = disks.fstab_line(uuid, name, found["fstype"], os.getuid(), os.getgid())
            new = disks.fstab_add(old, line)
        except ValueError as e:
            raise Refused(str(e))
        # klasor root'un ve yazmaya kapali: disk takili degilken kimse sistem diskine dosya dolduramaz
        rc, out = await root("install", "-d", "-m", "755", "-o", "root", "-g", "root", disks.ROOT, mp)
        if rc != 0:
            raise Refused("Bağlama klasörü açılamadı. " + out.strip()[-200:], 500)
        try:
            await install_fstab(new, check=line)
            rc, out = await root("mount", mp)
            if rc != 0:
                await install_fstab(old)
                raise Refused("Disk bağlanamadı; ayar eski haline döndü. " + out.strip()[-300:], 500)
        except Refused:
            await root("rmdir", mp)
            raise
        if own and found["fstype"] == "ext4":   # yalnizca diskin en ust klasoru; icindekilere dokunulmaz
            await root("chown", f"{os.getuid()}:{os.getgid()}", mp)
        save_folders(core.added_folders() + [{"name": name, "path": mp, "disk": uuid}])

    async def detach(name: str):
        mp = disks.mount_point(name)
        was_shared = name in shared()
        if was_shared:
            await set_share(name, False)
        if is_mounted(mp):
            rc, out = await root("umount", mp)
            if rc != 0:
                if was_shared:
                    await set_share(name, True)
                raise Refused("Disk şu an kullanımda, ayrılmadı. Açık dosyaları kapatıp yeniden deneyin. " + out.strip()[-200:], 409)
        old = FSTAB.read_text(encoding="utf-8")
        new = disks.fstab_remove(old, name)
        if new != old:
            await install_fstab(new)
        if os.path.isdir(mp):
            await root("rmdir", mp)   # yalnizca bossa siler
        save_folders([x for x in core.added_folders() if x["name"] != name])

    async def remount(name: str):
        mp = disks.mount_point(name)
        if is_mounted(mp):
            return
        rc, out = await root("mount", mp)
        if rc != 0:
            raise Refused("Disk bağlanamadı. Takılı olduğundan emin olun. " + out.strip()[-200:], 500)

    async def api_disks(request):
        try:
            fstab = FSTAB.read_text(encoding="utf-8")
        except OSError:
            fstab = ""
        names = shared()
        return web.json_response({
            "candidates": disks.candidates(await lsblk(), fstab),
            "managed": [{"name": n, "mounted": is_mounted(x["path"]), "shared": n in names} for n, x in managed().items()],
        })

    async def api_disks_set(request):
        try:
            b = await request.json()
        except Exception:  # noqa: BLE001
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        op, name = b.get("op"), str(b.get("name") or "").strip()
        if op not in ("attach", "format", "detach", "share", "remount"):
            return F.bad("Geçersiz istek.")
        warning = ""
        async with lock:
            try:
                if op in ("attach", "format"):
                    if op == "attach":
                        await attach(name, str(b.get("uuid") or ""), b.get("own") is True)
                    else:
                        uuid = await format_disk(name, str(b.get("format_id") or ""))
                        core.audit(request, "disk.format", f"{name}: biçimlendirildi")
                        try:
                            await attach(name, uuid, True)
                        except Refused as e:
                            raise Refused("Disk biçimlendirildi ama bağlanamadı; 'Disk ekle' penceresinden yeniden bağlayın. " + e.message, e.status)
                    if b.get("share") is True:
                        try:
                            await set_share(name, True)
                        except Refused as e:
                            warning = "Disk bağlandı ama paylaşılamadı: " + e.message
                else:
                    entry = managed().get(name)
                    if not entry or entry["path"] != disks.mount_point(name):
                        raise Refused("Bu disk panelden bağlanmamış.")
                    if op == "detach":
                        await detach(name)
                    elif op == "remount":
                        await remount(name)
                    else:
                        on = b.get("on") is True
                        if on and not is_mounted(entry["path"]):
                            raise Refused("Disk takılı değil; önce 'Yeniden bağla' deyin.")
                        await set_share(name, on)
            except Refused as e:
                core.audit(request, f"disk.{op}", f"{name}: hata")
                return F.bad(e.message, e.status)
            except (OSError, ValueError) as e:
                core.audit(request, f"disk.{op}", f"{name}: hata")
                return F.bad("İşlem tamamlanamadı: " + str(e)[:200], 500)
        core.audit(request, f"disk.{op}", f"{name}: tamam")
        return web.json_response({"ok": True, **({"warning": warning} if warning else {})})

    app.router.add_get("/api/disks", api_disks)
    app.router.add_post("/api/disks", api_disks_set)
