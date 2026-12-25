"""Kurulum sihirbazinin gonderdigi projeler: gelen zip'i dogru yere koyar, panelden kurulmayi bekletir.

Ustteki islevler yalnizca stdlib + projects.py kullanir. Komut satiri kismi katalogu gec ithal eder (aiohttp ister; Panel adimi kurar).

  python3 incoming.py receive <yuklenen.part>    kunye JSON'u stdin'den; tek satir JSON yazar, yuklenen dosyayi siler
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path

import layout
import projects as P

INBOX = layout.paths().root / "inbox"
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,22}[a-z0-9]")
BUILD_FILES = {"stashnode": "app/BUILD"}   # deploy.ps1 ile ayni: sunucuda .git yok, uygulama derleme numarasini buradan okur


def _load(path: Path) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _check(archive: Path) -> None:
    """Kuruluma kadar bekleyecek zip simdiden denetlenir; hata sihirbazda gorunsun."""
    try:
        with zipfile.ZipFile(archive) as z:
            infos = z.infolist()
    except zipfile.BadZipFile:
        raise ValueError("Dosya geçerli bir zip değil.") from None
    if any((i.external_attr >> 16) & 0o170000 == 0o120000 for i in infos):
        raise ValueError("Projede sembolik bağlantı var; bunlar kurulamıyor. Bağlantı yerine dosyanın kendisini commit edin.")
    if sum(i.file_size for i in infos) > P.MAX_UNPACKED:
        raise ValueError("Proje açıldığında 2 GB'tan büyük.")
    if not any(re.fullmatch(r"(?:[^/]+/)?Dockerfile", i.filename) for i in infos):
        raise ValueError("Projenin ana klasöründe Dockerfile yok.")


def receive(upload: Path, meta: dict, inbox: Path, services: Path, config: Path, catalog_ids, source_ids) -> dict:
    """{"id", "where": "catalog" | "inbox"}. Kurulu uygulamaya dokunmaz. Hata: ValueError. upload her durumda tasinir ya da silinir."""
    try:
        name = str(meta.get("name") or "").strip()[:40]
        aid = P.slug(name)
        if not aid:
            raise ValueError("Klasör adında en az iki harf ya da rakam olmalı.")
        if aid in _load(config / "apps.json") or aid in _load(config / "custom_apps.json"):
            raise ValueError("Bu uygulama sunucuda zaten kurulu; dokunulmadı. Yeni sürümü panelden ya da kendi betiğinizle gönderin.")
        if aid in catalog_ids and aid not in source_ids:
            raise ValueError("Katalogda bu adda başka bir uygulama var; klasörün adını değiştirin.")
        _check(upload)
        build = meta.get("build")
        if aid in source_ids:
            src = services / "sources" / aid
            new, old, archive = src.with_name(aid + ".yeni"), src.with_name(aid + ".onceki"), upload.with_name(f".{aid}.zip")
            src.parent.mkdir(parents=True, exist_ok=True)
            upload.replace(archive)   # unpack .zip uzantisi ister
            try:
                P.unpack(archive, new)
            finally:
                archive.unlink(missing_ok=True)
            if aid in BUILD_FILES and isinstance(build, int) and (new / BUILD_FILES[aid]).parent.is_dir():
                (new / BUILD_FILES[aid]).write_text(str(build), encoding="utf-8")
            shutil.rmtree(old, ignore_errors=True)
            if src.exists():
                src.rename(old)
            new.rename(src)
            return {"id": aid, "where": "catalog"}
        port = meta.get("port")
        info = {"id": aid, "name": name, "port": port if isinstance(port, int) and 1 <= port <= 65535 else None,
                "commit": str(meta.get("commit") or "")[:12], "date": str(meta.get("date") or "")[:10], "sent": int(time.time())}
        inbox.mkdir(parents=True, exist_ok=True)
        upload.replace(inbox / f"{aid}.zip")
        tmp = inbox / f".{aid}.json"
        tmp.write_text(json.dumps(info), encoding="utf-8")
        tmp.replace(inbox / f"{aid}.json")   # kunye en son yazilir: yarim kalan proje panelde gorunmez
        return {"id": aid, "where": "inbox"}
    finally:
        upload.unlink(missing_ok=True)


def pending(inbox: Path) -> list:
    out = []
    for f in sorted(inbox.glob("*.json")) if inbox.is_dir() else []:
        info = _load(f)
        if ID_RE.fullmatch(f.stem) and info.get("id") == f.stem and (inbox / f"{f.stem}.zip").is_file():
            out.append(info)
    return out


def drop(inbox: Path, aid: str) -> None:
    if ID_RE.fullmatch(aid):
        (inbox / f"{aid}.json").unlink(missing_ok=True)
        (inbox / f"{aid}.zip").unlink(missing_ok=True)


def main(argv: list) -> int:
    if len(argv) != 2 or argv[0] != "receive":
        print("kullanim: incoming.py receive <dosya>", file=sys.stderr)
        return 2
    upload = INBOX / Path(argv[1]).name
    try:
        meta = json.loads(sys.stdin.read())
        try:
            import catalog as C
        except ImportError:
            raise ValueError("Panel henüz kurulu değil; önce Panel adımını tamamlayın.") from None
        where = layout.paths()
        os.umask(0o022)
        res = receive(upload, meta if isinstance(meta, dict) else {}, INBOX, where.services, where.config, set(C.BY_ID), set(C.SOURCE_APPS))
    except (ValueError, OSError) as e:
        upload.unlink(missing_ok=True)
        print(str(e), file=sys.stderr)
        return 1
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
