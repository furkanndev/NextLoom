"""NextLoom - sunucu klasorleri: panelin kullanicisinin ev klasorunu SALT OKUNUR gezme (Dosyalar > Sunucu klasorleri).

Yalnizca GET var: silme, yazma, yukleme, tasima yoktur. Her istekte yol gercek konumuna cozulur ve su kurallardan
biri bozulursa reddedilir ya da listede hic gorunmez:
  - ev klasorunun disina cikan yol ve sembolik baglanti
  - nokta ile baslayan her sey (.ssh, .env, .docker, .bash_history ...)
  - panelin ayar klasoru, yedekler, onceki surum yedekleri (old) ve gonderim isleri (jobs)
  - adinda parola/anahtar gecen ve *.pem, *.key, *.p12 gibi uzantili dosyalar
Onizlemede parola/anahtar gibi gorunen degerler maskelenir (filever.redact_line); bu tur degerler tasiyan kucuk metin
dosyalari indirilemez. Viewer (salt okunur kullanici) bu uclara erisemez: app.py VIEWER_GET listesinde yoktur.
"""
import os
import re
import stat
from pathlib import Path
from urllib.parse import quote

try:
    from aiohttp import web
except ImportError:  # Windows test ortami
    web = None  # type: ignore[assignment]

MAX_ENTRIES = 3000
MAX_TEXT = 1_000_000          # onizlemede okunan en cok bayt
MAX_SCAN = 2_000_000          # indirme oncesi gizli deger taramasi icin en cok bayt
SECRET_NAME = re.compile(
    r"(^\.)|(\.env($|\.))|(^id_(rsa|dsa|ecdsa|ed25519))|(\.(pem|key|p12|pfx|kdbx|keystore|jks|gpg|asc|db|sqlite3?|sqlite-wal|sqlite-shm|state)$)|(^htpasswd$)|(passw|parola|sifre|şifre|secret|gizli|token|credential|private|anahtar)",
    re.I)
IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp"}


def home_root() -> Path:
    return Path(os.environ.get("HLP_SRV_ROOT") or Path.home())


def name_hidden(name: str) -> bool:
    return bool(SECRET_NAME.search(name))


def inside(path: Path, base: Path) -> bool:
    return path == base or base in path.parents


def parts_of(rel: str) -> list[str] | None:
    """Goreli yolun parcalari; '..', bos parca, NUL ya da cok uzun yol gecersizdir (None)."""
    if not isinstance(rel, str) or "\x00" in rel or len(rel) > 1024:
        return None
    parts = [p for p in rel.replace("\\", "/").split("/") if p not in ("", ".")]
    return None if ".." in parts else parts


def resolve(root: Path, blocked: list, rel: str) -> Path | None:
    """rel'i gercek yola cozer; kurallardan biri bozuluyorsa None. Donen yol sembolik baglanti icermez."""
    parts = parts_of(rel)
    if parts is None or any(name_hidden(p) for p in parts):
        return None
    real_root = Path(os.path.realpath(root))
    real = Path(os.path.realpath(real_root.joinpath(*parts)))
    if not inside(real, real_root):
        return None
    if any(name_hidden(p) for p in real.relative_to(real_root).parts):      # sembolik baglanti gizli bir yere cikiyor
        return None
    if any(inside(real, b) for b in blocked):
        return None
    return real


def rel_of(root: Path, real: Path) -> str:
    r = real.relative_to(Path(os.path.realpath(root))).as_posix()
    return "" if r == "." else r


def listing(root: Path, blocked: list, rel: str) -> dict | None:
    """Klasor icerigi: {items, hidden, truncated}. Gizlenenler yalnizca sayilir."""
    real = resolve(root, blocked, rel)
    if real is None or not real.is_dir():
        return None
    items, hidden, truncated = [], 0, False
    try:
        names = sorted(os.listdir(real), key=str.casefold)
    except PermissionError:
        raise
    for name in names:
        if name_hidden(name):
            hidden += 1
            continue
        p = real / name
        try:
            target = resolve(root, blocked, rel_of(root, real) + "/" + name if rel_of(root, real) else name)
            if target is None:              # engelli klasore ya da dis yola giden sembolik baglanti dahil
                hidden += 1
                continue
            st = os.stat(target)
        except OSError:
            continue                        # kirik baglanti ya da okunamayan oge
        is_dir = stat.S_ISDIR(st.st_mode)
        if not is_dir and not stat.S_ISREG(st.st_mode):
            continue                        # aygit, soket, FIFO: gosterilmez
        if len(items) >= MAX_ENTRIES:
            truncated = True
            break
        items.append({"name": name, "dir": is_dir, "size": 0 if is_dir else st.st_size, "mtime": int(st.st_mtime), "link": p.is_symlink()})
    items.sort(key=lambda x: (not x["dir"], x["name"].casefold()))
    return {"items": items, "hidden": hidden, "truncated": truncated}


LOOSE = None


def _loose():
    """Anahtar adinda ters bolu gibi karakterler olan satirlar da (WebUI\\Password_PBKDF2=...) maskelensin."""
    global LOOSE
    if LOOSE is None:
        import filever
        LOOSE = re.compile(r"^(?P<k>[^=:#\n]{0,120}?(?:" + filever.SECRET_KEY.pattern + r")[^=:\n]{0,80}[=:]\s*)(?P<v>\S.*)$", re.I)
    return LOOSE


def redact_text(text: str) -> tuple[str, int]:
    import filever
    loose = _loose()
    out, n = [], 0
    for ln in text.splitlines():
        r = filever.redact_line(ln)
        if r == ln:
            m = loose.match(ln)
            if m and not m.group("v").startswith("${") and m.group("v").strip() not in ("''", '""', "[]", "{}"):
                r = m.group("k") + filever.MASK
        n += r != ln
        out.append(r)
    return "\n".join(out), n


def has_secret_values(path: Path) -> bool:
    """Kucuk bir metin dosyasi parola/anahtar gibi deger tasiyorsa True (indirmeye izin verilmez)."""
    try:
        if path.stat().st_size > MAX_SCAN:
            return False
        data = path.read_bytes()
    except OSError:
        return False
    if b"\x00" in data[:4096]:
        return False
    return redact_text(data.decode("utf-8", "replace"))[1] > 0


def register(app, core):
    import features as F

    r = app.router

    def blocked_dirs() -> list:
        root = Path(os.path.realpath(home_root()))
        out = {Path(os.path.realpath(p)) for p in (core.DATA, F.LAYOUT.config, F.BACKUP_DIR, F.LAYOUT.backups, F.LAYOUT.root / "old", F.LAYOUT.root / "jobs")}
        return [p for p in out if p != root]

    def target(request) -> tuple[Path, Path] | None:
        root = home_root()
        real = resolve(root, blocked_dirs(), request.query.get("path", ""))
        return (root, real) if real is not None else None

    async def api_list(request):
        t = target(request)
        if t is None:
            return F.bad("Bu klasör gösterilmiyor.", 403)
        root, real = t
        try:
            res = listing(root, blocked_dirs(), rel_of(root, real))
        except PermissionError:
            return F.bad("Bu klasörü okuma izni yok.", 403)
        if res is None:
            return F.bad("Klasör bulunamadı.", 404)
        rel = rel_of(root, real)
        res.update(path=rel, parent=None if not rel else rel.rpartition("/")[0], root=str(Path(os.path.realpath(root))))
        return web.json_response(res)

    def regular_file(request):
        t = target(request)
        if t is None:
            return None, F.bad("Bu dosya gösterilmiyor.", 403)
        real = t[1]
        try:
            if not stat.S_ISREG(real.stat().st_mode):
                return None, F.bad("Dosya bulunamadı.", 404)
        except OSError:
            return None, F.bad("Dosya bulunamadı.", 404)
        return real, None

    async def api_text(request):
        import files_ext
        real, err = regular_file(request)
        if err is not None:
            return err
        try:
            with open(real, "rb") as fh:
                head = fh.read(MAX_TEXT + 1)
        except PermissionError:
            return F.bad("Bu dosyayı okuma izni yok.", 403)
        except OSError:
            return F.bad("Dosya okunamadı.", 500)
        if not files_ext.is_text_candidate(real, head[:4096]):
            return F.bad("Bu dosya metin değil; indirerek açabilirsiniz.", 415)
        size = real.stat().st_size
        text, masked = redact_text(head[:MAX_TEXT].decode("utf-8", "replace"))
        return web.json_response({"name": real.name, "size": size, "content": text, "masked": masked, "truncated": size > MAX_TEXT})

    async def api_file(request):
        real, err = regular_file(request)
        if err is not None:
            return err
        headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"}
        if request.query.get("dl") == "1":
            if has_secret_values(real):
                return F.bad("Bu dosyada parola ya da anahtar gibi değerler var; buradan indirilemez. Önizlemede gizli görünür, tamamı için Terminal'i kullanın.", 403)
            core.audit(request, "dosya.sunucu_indir", rel_of(home_root(), real))
            headers.update({"Content-Type": "application/octet-stream", "Content-Disposition": f"attachment; filename*=UTF-8''{quote(real.name)}"})
            return web.FileResponse(real, headers=headers)
        mime = IMAGES.get(real.suffix.lower())
        if not mime:
            return F.bad("Bu dosya türü tarayıcıda önizlenemiyor.", 415)
        headers.update({"Content-Type": mime, "Content-Disposition": f"inline; filename*=UTF-8''{quote(real.name)}"})
        return web.FileResponse(real, headers=headers)

    r.add_get("/api/srv/list", api_list)
    r.add_get("/api/srv/text", api_text)
    r.add_get("/api/srv/file", api_file)
