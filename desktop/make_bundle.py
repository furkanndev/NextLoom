"""NextLoom kurulum paketi uretici.

Sunucu kodunu (server/, web/, deploy/, VERSION) tek dosyaya toplar:
  dist/linux/nextloom-<surum>.run  Ubuntu/Debian'da `bash nextloom-<surum>.run` ile kendini acar ve kurulumu yapar
                             (`--extract` yalnizca acar; baska secenekler install.sh'a aktarilir, hic verilmezse `--sudo --caddy`)
Bu dosya masaustu uygulamasina (NextLoom.exe) da gomulur; proje klasoru kaybolsa bile exe'den yeniden cikarilabilir.
Kullanim: python desktop/make_bundle.py
"""
import io
import re
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
OUT = ROOT / "dist" / "linux" / f"nextloom-{VERSION}.run"
PARTS = ["server", "web", "deploy"]
TEXT_EXT = {".py", ".sh", ".js", ".css", ".html", ".in", ".snippet", ".txt", ".md", ".json", ".svg"}

HEADER = r'''#!/bin/bash
# NextLoom __VERSION__ - kendi kendine acilan kurulum dosyasi (Ubuntu / Debian).
#   bash nextloom-__VERSION__.run              dosyalari ~/nextloom/app altina acar ve kurar (--sudo --caddy)
#   bash nextloom-__VERSION__.run --extract    yalnizca ~/nextloom/app altina acar
#   bash nextloom-__VERSION__.run <secenekler> install.sh secenekleri (ornek: --sudo --caddyfile YOL)
set -euo pipefail
[ "$(id -u)" = "0" ] && { echo "Root olarak degil, normal kullanicinizla calistirin (gerektiginde sudo ister)."; exit 1; }
command -v tar >/dev/null || { echo "tar gerekli: sudo apt install -y tar"; exit 1; }
DEST="$HOME/nextloom/app"
START="$(awk '/^__PAYLOAD__$/ { print NR + 1; exit }' "$0")"
mkdir -p "$DEST"
tail -n +"$START" "$0" | tar xz -C "$HOME"
chmod +x "$DEST/deploy/install.sh"
echo "Dosyalar acildi: $DEST"
if [ "${1:-}" = "--extract" ]; then echo "Kurmak icin: bash $DEST/deploy/install.sh --sudo --caddy"; exit 0; fi
[ $# -eq 0 ] && set -- --sudo --caddy
bash "$DEST/deploy/install.sh" "$@"
exit $?
__PAYLOAD__
'''


def next_build(version: str, folder: Path) -> int:
    """Ayni surumun sonraki derleme numarasi; eski adli NextLoom-<surum>.exe birinci derleme sayilir."""
    name = re.compile(rf"NextLoom-{re.escape(version)}(?:-build(\d+))?\.exe")
    found = [int(m[1] or 1) for f in Path(folder).glob("NextLoom-*.exe") if (m := name.fullmatch(f.name))]
    return max(found, default=0) + 1


def build(number: int | None = None) -> Path:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", compresslevel=9) as tar:
        for part in PARTS + ["VERSION"]:
            src = ROOT / part
            files = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.is_file())
            for f in files:
                if "__pycache__" in f.parts or f.suffix == ".pyc":
                    continue
                data = f.read_bytes()
                if f.suffix in TEXT_EXT or f.name == "VERSION":
                    data = data.replace(b"\r\n", b"\n")   # Windows satir sonu Linux betiklerini bozmasin
                info = tarfile.TarInfo("nextloom/app/" + f.relative_to(ROOT).as_posix())
                info.size = len(data)
                info.mode = 0o755 if f.suffix == ".sh" else 0o644
                info.mtime = int(f.stat().st_mtime)
                info.uname = info.gname = ""
                tar.addfile(info, io.BytesIO(data))
        data = str(number or "").encode()   # derleme numarasi: panel surumun yaninda gosterir
        info = tarfile.TarInfo("nextloom/app/BUILD")
        info.size, info.mode = len(data), 0o644
        tar.addfile(info, io.BytesIO(data))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(HEADER.replace("__VERSION__", VERSION).replace("\r\n", "\n").encode("utf-8") + buf.getvalue())
    return OUT


if __name__ == "__main__":
    p = build()
    print(f"{p}  ({p.stat().st_size / 1024:.0f} KB)")
    sys.exit(0)
