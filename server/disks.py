"""Panelden disk baglama: lsblk ciktisindan aday diskler ve /etc/fstab metin donusumleri. Dosyaya dokunmaz; yalnizca stdlib.

fstab'da yalnizca baglama noktasi /mnt/nextloom/<Ad> olan satirlar eklenir ve silinir.
"""
import re

ROOT = "/mnt/nextloom"
NAME_RE = re.compile(r"[A-Za-z0-9_-]{1,30}")
UUID_RE = re.compile(r"[A-Za-z0-9-]{4,40}")
RESERVED = {"global", "depo", "nextloom-downloads", "homes", "printers"}   # smb.conf'ta ozel anlami olan ya da dolu adlar
BASE_OPTS = "nofail,x-systemd.device-timeout=10,nosuid,nodev"
FSTYPES = {"ext4": ("ext4", False), "ntfs": ("ntfs-3g", True), "exfat": ("exfat", True), "vfat": ("vfat", True)}   # tur: (fstab turu, sahip secenekli mi)
ENCRYPTED = {"crypto_LUKS", "BitLocker"}


def _walk(node, model=None):
    yield node, model or node.get("model")
    for child in node.get("children") or []:
        yield from _walk(child, model or node.get("model"))


def _in_fstab(node, fstab: str) -> bool:
    keys = {f"UUID={node.get('uuid')}", f"LABEL={node.get('label')}", node.get("path"), f"/dev/disk/by-uuid/{node.get('uuid')}"}
    return any(ln.split() and ln.split()[0].strip("\"'") in keys for ln in fstab.splitlines())


def _format_id(node) -> str:
    """Bos diskin kimligi; bicimlendirmeden hemen once yeniden karsilastirilir, cunku /dev/sdX adi, disk
    cikarilip takilinca baska diske gecebilir. Bicimlendirilemeyen (yuvasi bos, salt okunur) aygitta bos metin."""
    if not node.get("size") or node.get("ro") in (True, "1"):
        return ""
    return "|".join(str(node.get(k) or "").strip() for k in ("path", "size", "serial", "wwn", "model"))


def candidates(lsblk: dict, fstab: str) -> list[dict]:
    """Takili ama bagli olmayan veri diskleri. usable=False olanlar nedeniyle birlikte gosterilir."""
    out = []
    for top in lsblk.get("blockdevices") or []:
        if top.get("type") != "disk":
            continue
        nodes = list(_walk(top))
        if any(n.get("mountpoint") in ("/", "/boot", "/boot/efi") for n, _ in nodes):   # sistem diski
            continue
        for node, model in nodes:
            fstype = node.get("fstype")
            if node.get("mountpoint") or node.get("children"):
                continue
            if _in_fstab(node, fstab):
                continue
            if fstype in ENCRYPTED:
                reason = "Şifreli disk desteklenmiyor."
            elif not fstype and node is top:
                reason = "Biçimlendirilmemiş."
            elif fstype in FSTYPES and UUID_RE.fullmatch(node.get("uuid") or ""):
                reason = ""
            else:
                continue
            out.append({"device": node.get("path"), "uuid": node.get("uuid") or "", "fstype": fstype or "", "label": node.get("label") or "",
                        "model": (model or "").strip(), "size": node.get("size") or 0, "usable": not reason, "reason": reason,
                        "format_id": _format_id(node) if node is top and not fstype else ""})
    return out


def name_error(name: str, taken: list[str]) -> str | None:
    if not NAME_RE.fullmatch(name or ""):
        return "Disk adı 1-30 karakter olmalı: İngilizce harf, rakam, - ve _ (boşluk ve Türkçe harf yok)."
    if name.casefold() in RESERVED or name.casefold() in {t.casefold() for t in taken}:
        return "Bu ad kullanılıyor, başka bir ad yazın."
    return None


def mount_point(name: str) -> str:
    if not NAME_RE.fullmatch(name or ""):
        raise ValueError("Disk adı geçersiz.")
    return f"{ROOT}/{name}"


def fstab_line(uuid: str, name: str, fstype: str, uid: int, gid: int) -> str:
    if not UUID_RE.fullmatch(uuid or "") or fstype not in FSTYPES:
        raise ValueError("Bu disk türü desteklenmiyor.")
    kind, owned = FSTYPES[fstype]
    opts = BASE_OPTS + (f",uid={int(uid)},gid={int(gid)},umask=002" if owned else "")
    return f"UUID={uuid} {mount_point(name)} {kind} {opts} 0 0"


def fstab_add(text: str, line: str) -> str:
    return (text if not text or text.endswith("\n") else text + "\n") + line + "\n"


def fstab_remove(text: str, name: str) -> str:
    target = mount_point(name)
    return "".join(ln for ln in text.splitlines(keepends=True)
                   if not (len(f := ln.split()) >= 2 and not f[0].startswith("#") and f[1] == target))
