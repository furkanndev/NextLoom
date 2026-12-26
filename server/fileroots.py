"""Dosya yoneticisinin kokleri: indirilenler klasoru ve onun icinde adiyla gorunen diskler (/depo, kullanicinin ekledikleri).

Arayuz tek bir goreli yol kullanir ("a/b", "Depo/photos"); hangi diske gittigine burada karar verilir.
"""
from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath

NAME = "Depo"   # /depo diskinin varsayilan gorunen adi; kullanici Dosyalar > Diskler'den degistirebilir
_SYSTEM = ("/boot", "/home", "/var", "/usr", "/etc", "/opt", "/root", "/tmp", "/snap", "/proc", "/sys", "/dev", "/run", "/recovery")


def disk_candidates(mounts_text: str) -> list[str]:
    """/proc/mounts icinden eklenebilecek veri diskleri: gercek aygitlar, sistem baglama noktalari haric."""
    out, seen = [], set()
    for line in mounts_text.splitlines():
        c = line.split()
        if len(c) < 3 or not c[0].startswith("/dev/") or c[0].startswith("/dev/loop") or c[2] == "squashfs" or c[0] in seen:
            continue
        m = re.sub(r"\\([0-7]{3})", lambda x: chr(int(x.group(1), 8)), c[1])   # bosluk \040 olarak yazilir
        if m == "/" or (not m.startswith("/run/media/") and any(m == s or m.startswith(s + "/") for s in _SYSTEM)):
            continue
        seen.add(c[0])
        out.append(m)
    return out


def mounted() -> list[str]:
    try:
        return disk_candidates(Path("/proc/mounts").read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return []


def disk_kind(path: str, mounts_text: str, syspath=lambda name: os.path.realpath(f"/sys/class/block/{name}")) -> str:
    """Baglama noktasindaki diskin ne oldugu: "system" (Linux'un diskinin baska bolumu), "usb", "internal"; bagli degilse ""."""
    sources = {}
    for line in mounts_text.splitlines():
        c = line.split()
        if len(c) >= 2 and c[0].startswith("/dev/"):
            sources[re.sub(r"\\([0-7]{3})", lambda x: chr(int(x.group(1), 8)), c[1])] = c[0]
    if path not in sources:
        return ""
    device, system = (syspath(os.path.basename(os.path.realpath(d))) if d else "" for d in (sources[path], sources.get("/")))
    if "/usb" in device:
        return "usb"
    return "system" if device and system and os.path.dirname(device) == os.path.dirname(system) else "internal"


def name_error(name: str, taken: list[str]) -> str | None:
    n = (name or "").strip()
    if not n or len(n) > 30 or n.startswith(".") or "/" in n or "\\" in n or not n.isprintable():
        return "Ad 1-30 karakter olmalı; nokta ile başlayamaz, / içeremez."
    if n.casefold() == "lost+found" or n.casefold() in {t.casefold() for t in taken}:
        return "Bu ad kullanılıyor, başka bir ad yazın."
    return None


class Roots:
    def __init__(self, main: Path, depot: Path | None, folders=lambda: [], name=lambda: NAME):
        self.main = Path(main)
        self._depot = Path(depot).resolve() if depot else None
        self._folders = folders   # kullanicinin ekledigi, su an takili diskler: [(ad, yol)]
        self.name = name          # depo diskinin gorunen adi

    def depot(self) -> Path | None:
        """Depo koku; disk yoksa ya da indirilenlerde ayni adli gercek bir klasor varsa None."""
        d = self._depot
        return d if d and d.is_dir() and not (self.main / self.name()).exists() else None

    def entries(self) -> list[tuple[str, Path]]:
        """Indirilenlerin icinde gorunen kokler (gercek bir klasorun adini golgelemezler)."""
        out = [(self.name(), self.depot())] if self.depot() else []
        out += [(n, Path(p)) for n, p in self._folders() if Path(p).is_dir() and not (self.main / n).exists()]
        return out

    def join(self, rel: str) -> tuple[Path, Path]:
        """(kok, yol) - denetimsiz; guvenli kullanim icin once safe() cagrilir."""
        parts = PurePosixPath((rel or "").lstrip("/")).parts
        for name, root in self.entries():
            if parts[:1] == (name,):
                return root, root.joinpath(*parts[1:])
        return self.main, self.main.joinpath(*parts)

    def safe(self, rel: str, *, parent_only: bool = False) -> Path | None:
        """Yol kendi kokunun disina cikiyorsa None. parent_only: son parca sembolik baglanti olabilir (silme/tasima)."""
        base, p = self.join(rel)
        if parent_only and p.name == "..":
            return None
        real = Path(os.path.realpath(p.parent if parent_only else p))
        top = Path(os.path.realpath(base))
        return p if real == top or top in real.parents else None

    def _entry(self, p: Path) -> tuple[str, Path] | None:
        found = [(n, r) for n, r in self.entries() if p == r or r in p.parents]
        return max(found, key=lambda x: len(x[1].parts), default=None)   # ic ice disklerde en derin olan

    def base(self, p: Path) -> Path:
        e = self._entry(p)
        return e[1] if e else self.main

    def rel(self, p: Path) -> str:
        e = self._entry(p)
        tail = p.relative_to(e[1] if e else self.main).as_posix()
        tail = "" if tail == "." else tail
        if not e:
            return tail
        return f"{e[0]}/{tail}" if tail else e[0]

    def is_root(self, p: Path) -> bool:
        return p == self.main or any(p == r for _, r in self.entries())
