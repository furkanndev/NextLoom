"""Kurulum sihirbazi: Linux sifirlaninca adini yitiren ayri disk bolumunu yeniden /depo'ya baglar. Yalnizca stdlib.

Bolumun nereye baglanacagi sistem diskindeki /etc/fstab'da yazar; sifirlama o satiri siler, bolum ve icindekiler kalir.
Bicimlendirme yapilmaz. Kullanim: depodisk.py status | attach <UUID>   (hata: cikis 1, aciklama stderr'de)
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import disks

FSTAB = Path("/etc/fstab")
DEPO = Path("/depo")
LSBLK = ("lsblk", "-J", "-b", "-o", "NAME,PATH,TYPE,FSTYPE,UUID,LABEL,SIZE,MOUNTPOINT,MODEL,TRAN")


class Refused(Exception):
    pass


def run(*argv, sudo=False) -> tuple[int, str]:
    try:
        r = subprocess.run([*(("sudo", "-n") if sudo else ()), *argv], capture_output=True, text=True, errors="replace", timeout=120, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, str(e)
    return r.returncode, r.stdout if r.returncode == 0 else r.stdout + r.stderr


def candidates(lsblk: dict, fstab: str) -> list[dict]:
    """Sunucunun icindeki, hicbir ayari olmayan Linux (ext4) bolumleri; masaustunun /media altinda actiklari dahil.
    USB diskler panelin 'Disk ekle' penceresinden baglanir."""
    out = []
    for top in lsblk.get("blockdevices") or []:
        if top.get("type") != "disk" or top.get("tran") == "usb":
            continue
        for node, model in disks._walk(top):
            mount = node.get("mountpoint") or ""
            if node.get("children") or node.get("fstype") != "ext4" or not disks.UUID_RE.fullmatch(node.get("uuid") or ""):
                continue
            if (mount and not mount.startswith(("/media/", "/run/media/"))) or disks._in_fstab(node, fstab):
                continue
            out.append({"uuid": node["uuid"], "device": node.get("path") or "", "size": node.get("size") or 0, "model": (model or "").strip(), "mount": mount})
    return out


def depo_uuid() -> str:
    """/depo'ya bagli bolumun kimligi; bagli degilse bos."""
    rc, out = run("findmnt", "-no", "UUID", "--mountpoint", str(DEPO))
    return out.strip() if rc == 0 else ""


def scan() -> list[dict]:
    rc, out = run(*LSBLK)
    try:
        return candidates(json.loads(out) if rc == 0 else {}, FSTAB.read_text(encoding="utf-8"))
    except (ValueError, OSError) as e:
        raise Refused("Diskler okunamadı.") from e


def status() -> dict:
    if depo_uuid():
        return {"mounted": True, "candidates": []}
    return {"mounted": False, "candidates": scan()}


def _users() -> list[str]:
    """/depo'yu kullanan calisan konteynerler: baglama degisince yeniden baslatilmazlarsa eski klasoru gorurler."""
    rc, out = run("docker", "ps", "--format", "{{.Names}}")
    names = out.split() if rc == 0 else []
    if not names:
        return []
    rc, out = run("docker", "inspect", "--format", "{{.Name}}{{range .Mounts}} {{.Source}}{{end}}", *names)
    rows = [ln.split() for ln in out.splitlines() if ln.split()] if rc == 0 else []
    return [r[0].lstrip("/") for r in rows if any(s == str(DEPO) or s.startswith(str(DEPO) + "/") for s in r[1:])]


def _must(message: str, *argv) -> str:
    rc, out = run(*argv, sudo=True)
    if rc != 0:
        raise Refused(f"{message} {out.strip()[-200:]}".strip())
    return out


def _install(source: str) -> None:
    _must("/etc/fstab yazılamadı.", "install", "-m", "644", "-o", "root", "-g", "root", source, str(FSTAB))
    run("systemctl", "daemon-reload", sudo=True)


def attach(uuid: str) -> None:
    if depo_uuid():
        raise Refused("/depo'ya zaten bir bölüm bağlı.")
    found = next((c for c in scan() if c["uuid"] == uuid), None)
    if not found:
        raise Refused("Bu bölüm listede yok; adımı yeniden açın.")
    old = FSTAB.read_text(encoding="utf-8")
    if any(len(f := ln.split()) >= 2 and not f[0].startswith("#") and f[1] == str(DEPO) for ln in old.splitlines()):
        raise Refused("/etc/fstab içinde /depo için zaten bir satır var; onu elle düzeltin.")
    line = f"UUID={uuid} {DEPO} ext4 defaults,nofail 0 2"   # nofail: disk acilmazsa sunucu yine de baslasin
    users, written, tmp = _users(), False, tempfile.mkdtemp()
    draft, backup = os.path.join(tmp, "fstab"), f"{FSTAB}.nextloom-{time.strftime('%Y%m%d-%H%M%S')}"
    try:
        for name in users:
            run("docker", "stop", name)
        _must("/depo klasörü açılamadı.", "install", "-d", str(DEPO))
        inside = _must("/depo okunamadı.", "ls", "-A", str(DEPO)).split("\n")
        if any(inside):   # ustune baglanirsa bu dosyalar gorunmez olurdu
            raise Refused(f"/depo klasöründe dosya var ({', '.join(x for x in inside[:3] if x)}); önce onları başka yere taşıyın.")
        _must("Ayar yedeği alınamadı.", "cp", "-p", str(FSTAB), backup)
        Path(draft).write_text(disks.fstab_add(old, line), encoding="utf-8", newline="")
        written = True
        _install(draft)
        if found["mount"]:
            _must("Bölüm şu an kullanımda; açık dosya penceresi varsa kapatıp yeniden deneyin.", "umount", found["mount"])
        _must("Bölüm bağlanamadı.", "mount", str(DEPO))
        if depo_uuid() != uuid:
            raise Refused("Bölüm bağlanamadı.")
        names = set(_must("Bölüm okunamadı.", "ls", "-A", str(DEPO)).split("\n"))
        if {"etc", "usr"} <= names:
            raise Refused("Bu bölümde başka bir Linux kurulu görünüyor; depo olarak kullanılmadı.")
        if _must("Bölüm okunamadı.", "stat", "-c", "%u", str(DEPO)).strip() == "0":   # yalniz en ust klasor
            run("chown", f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else "1000:1000", str(DEPO), sudo=True)
    except Refused:
        if depo_uuid():
            run("umount", str(DEPO), sudo=True)
        if written:
            run("install", "-m", "644", "-o", "root", "-g", "root", backup, str(FSTAB), sudo=True)
            run("systemctl", "daemon-reload", sudo=True)
        raise
    finally:
        for name in users:
            run("docker", "start", name)
        for f in Path(tmp).iterdir():
            f.unlink()
        os.rmdir(tmp)


def main(argv: list[str]) -> int:
    try:
        if argv == ["status"]:
            print(json.dumps(status()))
        elif len(argv) == 2 and argv[0] == "attach":
            attach(argv[1])
            print(json.dumps({"mounted": True}))
        else:
            print("kullanim: depodisk.py status | attach <UUID>", file=sys.stderr)
            return 2
    except Refused as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
