"""Masaustu uygulamasini derler: once sunucu kurulum dosyasini (dist/linux/nextloom-<surum>.run) uretir, sonra exe'ye gomer.
Kullanim (proje klasorunden): python desktop/build.py"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_bundle  # noqa: E402

run = make_bundle.build()
print("Kurulum dosyasi:", run)
ver = make_bundle.VERSION
cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed", "--name", f"NextLoom-{ver}", "--icon", "desktop/icon.ico",
       "--add-data", "desktop/offline.html;.", "--add-data", "desktop/wizard.html;.", "--add-data", "desktop/icon.ico;.", "--add-data", "VERSION;.", "--add-data", f"{run.relative_to(ROOT)};.", "--distpath", "dist/windows", "desktop/shell.py"]
sys.exit(subprocess.call(cmd, cwd=ROOT))
