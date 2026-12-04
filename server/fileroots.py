"""Dosya yoneticisinin kokleri: indirilenler klasoru ve (varsa) onun icinde "Depo" adiyla gorunen depo diski.

Arayuz tek bir goreli yol kullanir ("a/b", "Depo/photos"); hangi diske gittigine burada karar verilir.
"""
from __future__ import annotations

import os
from pathlib import Path, PurePosixPath

NAME = "Depo"


class Roots:
    def __init__(self, main: Path, depot: Path | None):
        self.main = Path(main)
        self._depot = Path(depot).resolve() if depot else None

    def depot(self) -> Path | None:
        """Depo koku; disk yoksa ya da indirilenlerde ayni adli gercek bir klasor varsa None."""
        d = self._depot
        return d if d and d.is_dir() and not (self.main / NAME).exists() else None

    def join(self, rel: str) -> tuple[Path, Path]:
        """(kok, yol) - denetimsiz; guvenli kullanim icin once safe() cagrilir."""
        parts = PurePosixPath((rel or "").lstrip("/")).parts
        depot = self.depot()
        if depot and parts[:1] == (NAME,):
            return depot, depot.joinpath(*parts[1:])
        return self.main, self.main.joinpath(*parts)

    def safe(self, rel: str, *, parent_only: bool = False) -> Path | None:
        """Yol kendi kokunun disina cikiyorsa None. parent_only: son parca sembolik baglanti olabilir (silme/tasima)."""
        base, p = self.join(rel)
        if parent_only and p.name == "..":
            return None
        real = Path(os.path.realpath(p.parent if parent_only else p))
        top = Path(os.path.realpath(base))
        return p if real == top or top in real.parents else None

    def base(self, p: Path) -> Path:
        depot = self.depot()
        return depot if depot and (p == depot or depot in p.parents) else self.main

    def rel(self, p: Path) -> str:
        base = self.base(p)
        tail = p.relative_to(base).as_posix()
        tail = "" if tail == "." else tail
        if base == self.main:
            return tail
        return f"{NAME}/{tail}" if tail else NAME

    def is_root(self, p: Path) -> bool:
        return p == self.main or p == self.depot()
