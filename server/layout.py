"""Sunucudaki klasor duzeni (tek kaynak). Panel, geri yukleme ve tasima betikleri yollari buradan alir.

Yeni duzen:  ~/nextloom/{app,config,services,files/downloads,backups,old,jobs}  ve varsa /depo/photos
Eski duzen:  ~/ev-sunucusu, ~/.nextloom, ~/backups  (tasima betigi calisana kadar aynen kullanilir)

Komut satiri (betikler icin):
  python3 layout.py rules <eski-kullanici> <yeni-ana-dizin> <foto-klasoru>   tar --transform ifadeleri, satir satir
  python3 layout.py rewrite <eski-kullanici> <yeni-ana-dizin> <foto-klasoru> <dosya...>   metin dosyalarindaki yollar
  python3 layout.py photos                                                    foto klasoru
"""
import json
import os
import re
import sys
from pathlib import Path
from typing import NamedTuple

DEPO = Path("/depo")


class Paths(NamedTuple):
    legacy: bool
    root: Path
    config: Path
    services: Path
    downloads: Path
    photos: Path
    backups: Path


def stremio_domain(services: Path) -> str:
    """Stremio'nun kendi sertifikasindaki ad (dosyada ozel anahtar da var: yalnizca ad alinir). Yoksa ""."""
    try:
        name = json.loads((services / "stremio-cache" / "httpsCert.json").read_text(encoding="utf-8")).get("domain", "")
    except (OSError, ValueError, AttributeError):
        return ""
    return name if isinstance(name, str) and re.fullmatch(r"[a-z0-9-]+\.[a-z0-9]+\.stremio\.rocks", name) else ""


def paths(home: Path | None = None, depo: Path = DEPO, env=None) -> Paths:
    env = os.environ if env is None else env
    home = Path(home or Path.home())
    root = home / "nextloom"
    # migrate.sh ile ayni kural: yeni duzen izi yoksa ve eski klasorlerden biri varsa eski duzen
    legacy = (not (root / "services").is_dir() and not (root / "config" / "auth.json").is_file()
              and any((home / d).is_dir() for d in ("ev-sunucusu", ".nextloom", ".homelab-panel")))
    if legacy:
        services = home / "ev-sunucusu"
        config = home / ".nextloom"
        if not config.exists() and (home / ".homelab-panel").exists():
            config = home / ".homelab-panel"
        downloads, photos, backups = services / "downloads", services / "photos", home / "backups"
        if not services.is_dir():   # yiginsiz kurulmus panel: dosyalar eski ayri klasorde
            downloads = home / ("homelab-files" if (home / "homelab-files").is_dir() else "nextloom-files")
    else:
        services, config, backups = root / "services", root / "config", root / "backups"
        downloads = root / "files" / "downloads"
        photos = depo / "photos" if depo.is_dir() else root / "files" / "photos"
    return Paths(legacy, root,
                 Path(env.get("HLP_DATA") or config),
                 Path(env.get("HLP_COMPOSE_DIR") or services),
                 downloads, photos,
                 Path(env.get("HLP_BACKUP_DIR") or backups))


def archive_rules(old: str, new_home: str, photos: str) -> list[tuple[str, str]]:
    """Arsiv uyesi on-eki -> yeni on-ek (ikisi de bastaki / olmadan). Sirayla, ilk eslesen uygulanir."""
    src, dst = f"home/{old}/", new_home.strip("/") + "/"
    ph = photos.strip("/")
    return [
        (src + "ev-sunucusu/downloads/", dst + "nextloom/files/downloads/"),
        (src + "ev-sunucusu/photos/", ph + "/"),
        (src + "ev-sunucusu/", dst + "nextloom/services/"),
        (src + ".nextloom/", dst + "nextloom/config/"),
        (src + ".homelab-panel/", dst + "nextloom/config/"),
        (src + "backups/", dst + "nextloom/backups/"),
        (src, dst),
    ]


def apply_rules(name: str, rules: list[tuple[str, str]]) -> str:
    for a, b in rules:
        if name.startswith(a):
            return b + name[len(a):]
    return name


def rewrite_text(text: str, old: str, new_home: str, photos: str, main: bool = False) -> str:
    """Ayar dosyalarindaki mutlak ve compose'a gore goreli yollari yeni duzene cevirir. Tekrar calistirmak zararsizdir."""
    h = new_home.rstrip("/")
    src = re.escape(f"/home/{old}")
    end = r"(?=[/:\"'\s,]|$)"
    for pattern, repl in (
        (rf"{src}/ev-sunucusu/downloads{end}", f"{h}/nextloom/files/downloads"),
        (rf"{src}/ev-sunucusu/photos{end}", photos.rstrip("/")),
        (rf"{src}/ev-sunucusu{end}", f"{h}/nextloom/services"),
        (rf"{src}/nextloom/files/photos{end}", photos.rstrip("/")),
        (rf"{src}/\.(?:nextloom|homelab-panel){end}", f"{h}/nextloom/config"),
        (rf"{src}/backups{end}", f"{h}/nextloom/backups"),
        (rf"{src}/", f"{h}/"),
    ):
        text = re.sub(pattern, lambda m, r=repl: r, text, flags=re.M)
    if not main:   # goreli yollar yalnizca ana compose'da anlamlidir; uygulamalarin kendi ./downloads'u olabilir
        return text
    # ana compose dosyasi: "- ./downloads:/..." artik services/ disinda
    text = re.sub(r"^(\s*-\s*[\"']?)\./downloads(?=[/:])", r"\1../files/downloads", text, flags=re.M)
    text = re.sub(r"^(\s*-\s*[\"']?)\./photos(?=[/:])", lambda m: m.group(1) + photos, text, flags=re.M)
    text = re.sub(r"^(\s*source:\s*[\"']?)\./downloads(?=[/\"'\s]|$)", r"\1../files/downloads", text, flags=re.M)
    return text


def tar_expressions(old: str, new_home: str, photos: str) -> list[str]:
    """GNU tar --transform ifadeleri; her biri ayri uygulanir, once ozel olanlar."""
    def esc(s: str) -> str:
        return re.sub(r"([.\[\]*^$|\\&])", r"\\\1", s)

    rules = archive_rules(old, new_home, photos)
    if rules[-1][0] == rules[-1][1]:
        rules = rules[:-1]
    return [f"s|^{esc(a)}|{b}|" for a, b in rules]


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    if cmd == "photos":
        print(paths().photos)
        return 0
    if cmd == "rules" and len(argv) == 4:
        print("\n".join(tar_expressions(*argv[1:4])))
        return 0
    if cmd == "rewrite" and len(argv) >= 4:
        old, new_home, photos = argv[1:4]
        for name in argv[4:]:
            f = Path(name)
            if f.is_symlink() or not f.is_file():
                continue
            before = f.read_bytes().decode("utf-8", "surrogateescape")
            main_compose = f.name == "docker-compose.yml" and f.parent.name == "services"
            after = rewrite_text(before, old, new_home, photos, main=main_compose)
            if after != before:
                f.write_bytes(after.encode("utf-8", "surrogateescape"))   # sahiplik ve izinler korunur
                print(name)
        return 0
    print("kullanim: layout.py photos | rules <eski> <ana-dizin> <foto> | rewrite <eski> <ana-dizin> <foto> <dosya...>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
