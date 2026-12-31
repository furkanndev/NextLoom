"""NextLoom - ayar surumleri: panel ayar dosyalari degistikce eski hali saklanir, fark gorulur, geri donulur.

Her dakika izlenen JSON dosyalarinin ozeti alinir; degistiyse config/versions/<dosya>/<zaman>.json olarak
kopyalanir (0600, dosya basina en fazla KEEP surum). Tarayiciya giden icerikte parola, anahtar ve token
degerleri maskelenir; geri yukleme sunucuda ham kopyayla yapilir ve once mevcut hal de saklanir.
"""
import asyncio
import difflib
import hashlib
import json
import os
import re
import time
from pathlib import Path

try:
    from aiohttp import web
except ImportError:  # Windows test ortami
    web = None  # type: ignore[assignment]

KEEP = 30
EVERY = 60
FILES = {
    "settings.json": ("Genel ayarlar ve bildirimler", "General settings and notifications"),
    "monitors.json": ("Çalışma durumu izlemeleri", "Uptime monitors"),
    "servers.json": ("Sunucular", "Servers"),
    "apps.json": ("Kurulu uygulamalar", "Installed apps"),
    "custom_apps.json": ("Özel uygulamalar", "Custom apps"),
    "domains.json": ("Yerel alan adları", "Local domains"),
    "shares.json": ("Paylaşım bağlantıları", "Share links"),
    "folders.json": ("Dosya klasörleri", "File folders"),
    "statuspage.json": ("Durum sayfası", "Status page"),
    "energy.json": ("Enerji", "Energy"),
    "widgets.json": ("Canlı bilgi (widget)", "Live info (widgets)"),
}
SECRET_RE = re.compile(r"token|pass|secret|key|hash|salt|auth|parola|sifre|şifre|anahtar|gizli", re.I)
MASK = "••••••"
ID_RE = re.compile(r"^\d{10,13}$")


def redact(v, key: str = ""):
    """Gizli gorunen anahtarlarin degeri maskelenir; yapi korunur."""
    if isinstance(v, dict):
        return {k: redact(x, k) for k, x in v.items()}
    if isinstance(v, list):
        return [redact(x, key) for x in v]
    if key and SECRET_RE.search(key) and v not in (None, "", False, True) and not isinstance(v, (int, float)):
        return MASK
    return v


def pretty(raw: bytes) -> list[str]:
    try:
        return json.dumps(redact(json.loads(raw)), indent=1, sort_keys=True, ensure_ascii=False).splitlines()
    except ValueError:
        return ["(JSON okunamadı)"]


def diff(old: bytes, new: bytes, a: str, b: str) -> list[str]:
    return list(difflib.unified_diff(pretty(old), pretty(new), a, b, n=2, lineterm=""))[:800]


class Store:
    def __init__(self, data: Path):
        self.data = data
        self.root = data / "versions"

    def dir(self, name: str) -> Path:
        return self.root / name

    def versions(self, name: str) -> list[str]:
        d = self.dir(name)
        if not d.is_dir():
            return []
        return sorted((p.stem for p in d.glob("*.json") if ID_RE.match(p.stem)), reverse=True)

    def read(self, name: str, vid: str) -> bytes | None:
        if name not in FILES or not ID_RE.match(vid):
            return None
        try:
            return (self.dir(name) / f"{vid}.json").read_bytes()
        except OSError:
            return None

    def snap(self, name: str, force: bool = False) -> str | None:
        """Dosya son kopyadan farkliysa yeni surum yazar; yazilan surumun kimligini dondurur."""
        try:
            cur = (self.data / name).read_bytes()
        except OSError:
            return None
        vs = self.versions(name)
        if vs and not force:
            last = self.read(name, vs[0])
            if last is not None and hashlib.sha256(last).digest() == hashlib.sha256(cur).digest():
                return None
        d = self.dir(name)
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        vid = str(int(time.time() * 1000))
        while (d / f"{vid}.json").exists():
            vid = str(int(vid) + 1)
        tmp = d / f"{vid}.tmp"
        tmp.write_bytes(cur)
        os.chmod(tmp, 0o600)
        tmp.replace(d / f"{vid}.json")
        for old in self.versions(name)[KEEP:]:
            (d / f"{old}.json").unlink(missing_ok=True)
        return vid

    def snap_all(self) -> int:
        return sum(1 for n in FILES if self.snap(n))


def register(app, core):
    import features as F

    r = app.router
    st = Store(core.DATA)
    core.CONFVER = st

    async def loop_ctx(app_):
        async def loop():
            while True:
                try:
                    await asyncio.get_running_loop().run_in_executor(None, st.snap_all)
                except Exception as e:  # noqa: BLE001
                    core.audit_sys("ayar.surum_hata", type(e).__name__)
                await asyncio.sleep(EVERY)
        t = asyncio.create_task(loop())
        yield
        t.cancel()

    app.cleanup_ctx.append(loop_ctx)

    async def api_list(request):
        out = []
        for name, (tr_, en) in FILES.items():
            vs = st.versions(name)
            if not vs and not (core.DATA / name).exists():
                continue
            out.append({"file": name, "label": tr_, "en": en, "versions": [int(v) // 1000 for v in vs], "ids": vs})
        return web.json_response(out)

    async def api_show(request):
        name, vid = request.match_info["file"], request.match_info["vid"]
        raw = st.read(name, vid)
        if raw is None:
            return F.bad("Sürüm bulunamadı.", 404)
        try:
            cur = (core.DATA / name).read_bytes()
        except OSError:
            cur = b"{}"
        when = time.strftime("%d.%m.%Y %H:%M", time.localtime(int(vid) // 1000))
        return web.json_response({"file": name, "id": vid, "content": "\n".join(pretty(raw)),
                                  "diff": diff(raw, cur, f"{when} sürümü", "şimdiki hali"), "same": raw == cur})

    async def api_restore(request):
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        name, vid = str(b.get("file", "")), str(b.get("id", ""))
        raw = st.read(name, vid)
        if raw is None:
            return F.bad("Sürüm bulunamadı.", 404)
        try:
            json.loads(raw)
        except ValueError:
            return F.bad("Bu sürüm bozuk, geri yüklenemez.")
        st.snap(name)   # simdiki hal kaybolmasin: geri donus de geri alinabilir
        tmp = core.DATA / (name + ".tmp")
        tmp.write_bytes(raw)
        os.chmod(tmp, 0o600)
        tmp.replace(core.DATA / name)
        st.snap(name, force=True)
        if name == "monitors.json" and hasattr(core, "MONITORS"):
            await core.MONITORS.load()
        core.audit(request, "ayar.surum_geri", f"{name} ({time.strftime('%d.%m.%Y %H:%M', time.localtime(int(vid) // 1000))})")
        return web.json_response({"ok": True})

    r.add_get("/api/confver", api_list)
    r.add_get("/api/confver/{file}/{vid}", api_show)
    r.add_post("/api/confver/restore", api_restore)
