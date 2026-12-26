"""Uygulamanin surum ve derleme numarasi: pencere basligi ve sistem tepsisi icin. BUILD dosyasini build.py exe'ye koyar."""
from pathlib import Path


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def label(app_dir: Path) -> str:
    build = _read(Path(app_dir) / "BUILD")
    return f"NextLoom v{_read(Path(app_dir) / 'VERSION') or '?'}" + (f" build {build}" if build else "")
