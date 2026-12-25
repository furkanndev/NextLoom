"""Zip ile yuklenen kullanici projesi: dosya islemleri ve compose metni (Docker adimlari docker_adv.py'de)."""
from __future__ import annotations

import re
import shutil
import unicodedata
import zipfile
from pathlib import Path

import files_ext

SETTLE = 5   # saniye: compose 'up' konteyner hemen cokse de basarili doner
MAX_ZIP = 500 * 1024 * 1024
MAX_UNPACKED = 2 * 1024 ** 3
JUNK = {".git", "node_modules", ".venv", "venv", "__pycache__", "__MACOSX", ".next"}   # sunucuda yeniden uretilir ya da gereksiz


def slug(name: str) -> str:
    """Gorunen addan klasor/konteyner kimligi; kullanilabilir bir sey cikmiyorsa bos."""
    s = (name or "").replace("ı", "i").replace("İ", "i").replace("'", "").replace("’", "")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:24].rstrip("-")
    return s if len(s) >= 2 else ""


def pick_port(dockerfile: str, given) -> int:
    """Uygulamanin konteyner icinde dinledigi port: formdaki deger, yoksa son asamadaki EXPOSE."""
    if given not in (None, ""):
        found = str(given).strip()
    else:
        stage = re.split(r"(?im)^\s*FROM\s", dockerfile)[-1]
        m = re.search(r"(?im)^\s*EXPOSE\s+(\d+)", stage)
        if not m:
            raise ValueError("Port bulunamadı: Dockerfile'da EXPOSE satırı yok. Port kutusuna uygulamanızın portunu yazın.")
        found = m[1]
    if not found.isdigit() or not 1 <= int(found) <= 65535:
        raise ValueError("Port 1 ile 65535 arasında bir sayı olmalı.")
    return int(found)


def unpack(archive: Path, dest: Path) -> None:
    """Zip'i dest'e acar. Tek ust klasor varsa soyulur (Windows 'Sikistir' boyle yapar). Hata: dest birakilmaz."""
    dest = Path(dest)
    raw = dest.with_name(dest.name + ".ham")
    shutil.rmtree(raw, ignore_errors=True)
    shutil.rmtree(dest, ignore_errors=True)
    try:
        try:
            with zipfile.ZipFile(archive) as z:
                if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
                    raise ValueError("Proje açıldığında 2 GB'tan büyük.")
                runnable = [i.filename for i in z.infolist() if i.create_system == 3 and i.external_attr >> 16 & 0o111 and not i.is_dir()]
            files_ext._extract_archive_sync(Path(archive), raw)   # arsiv adi .zip ile bitmeli
            for name in runnable:   # git arsivindeki calistirma izni: Dockerfile'daki betikler icin gerekli
                (raw / name).chmod(0o755)
        except zipfile.BadZipFile:
            raise ValueError("Dosya geçerli bir zip değil.") from None
        for p in sorted(raw.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if p.name in JUNK and p.is_dir():
                shutil.rmtree(p)
        top = list(raw.iterdir())
        root = top[0] if len(top) == 1 and top[0].is_dir() else raw
        if not (root / "Dockerfile").is_file():
            raise ValueError("Zip içinde Dockerfile yok. Dockerfile proje klasörünün en üstünde olmalı.")
        root.rename(dest)
    finally:
        shutil.rmtree(raw, ignore_errors=True)


def compose(key: str, source: Path, hostport: int, port: int) -> str:
    """key = custom-<id>; proje adi ve klasorler yedek/geri yukleme duzeniyle ayni."""
    return ("services:\n"
            "  app:\n"
            f"    container_name: hlapp-{key}\n"
            f"    build:\n      context: {source.as_posix()}\n"
            f"    image: nextloom-{key}:latest\n"
            "    env_file: .env\n"
            "    environment:\n      - TZ=Europe/Istanbul\n"
            "    volumes:\n      - ./data:/data\n"
            f'    ports:\n      - "127.0.0.1:{hostport}:{port}"\n'
            "    restart: unless-stopped\n"
            '    logging:\n      driver: json-file\n      options:\n        max-size: "10m"\n        max-file: "3"\n')
