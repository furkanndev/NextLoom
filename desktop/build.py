"""Masaustu uygulamasini derler: once sunucu kurulum dosyasini (dist/linux/nextloom-<surum>.run) uretir, sonra exe'ye gomer.
Kullanim (proje klasorunden): python desktop/build.py"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_bundle  # noqa: E402

ver = make_bundle.VERSION
number = make_bundle.next_build(ver, ROOT / "dist" / "windows")
run = make_bundle.build(number)
print("Kurulum dosyasi:", run)
stamp = ROOT / "build" / "BUILD"   # pencere basliginda ve tepside gorunur
stamp.parent.mkdir(exist_ok=True)
stamp.write_text(str(number), encoding="utf-8")
name = f"NextLoom-{ver}-build{number}"
cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed", "--name", name, "--icon", "desktop/icon.ico",
       "--add-data", "desktop/offline.html;.", "--add-data", "desktop/wizard.html;.", "--add-data", "desktop/icon.ico;.", "--add-data", "VERSION;.", "--add-data", "build/BUILD;.", "--add-data", f"{run.relative_to(ROOT)};.", "--distpath", "dist/windows", "desktop/shell.py"]
sys.exit(subprocess.call(cmd, cwd=ROOT))
