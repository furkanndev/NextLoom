"""NextLoom - servis dosyasi surumleri: docker-compose.yml, Caddyfile ve smb.conf degistikce eski hali saklanir.

Izlenenler: temel servislerin compose dosyasi, her uygulamanin (katalog ve ozel) compose dosyasi, Caddyfile ve
Samba ayari. .env dosyalari bilerek izlenmez (parola tutar). Dakikada bir ozet alinir; degistiyse
config/versions/files/<kimlik>/<zaman>.txt olarak kopyalanir (0600, dosya basina en fazla KEEP surum).

Tarayiciya giden icerikte parola/anahtar gibi gorunen degerler ve bcrypt ozetleri maskelenir. Geri donuste:
compose once 'docker compose config' ile denetlenir, Caddyfile catalog.caddy_apply ile (dogrula, yeniden baslat,
hata olursa eski hale don) yazilir; istenirse servis yeni dosyayla yeniden baslatilir. Simdiki hal de once saklanir.
"""
import asyncio
import difflib
import hashlib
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
MAX_BYTES = 512 * 1024
ID_RE = re.compile(r"^(base-compose|caddy|samba|app-[a-z0-9][a-z0-9-]{0,62})$")
VID_RE = re.compile(r"^\d{10,13}$")
DIR_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
MASK = "••••••"
SECRET_KEY = re.compile(r"(pass|secret|token|key|salt|auth|credential|private|parola|sifre|şifre|anahtar|gizli)", re.I)
KV_RE = re.compile(r"^(\s*-?\s*[\"']?)([^\W\d][\w.-]*)([\"']?\s*[:=]\s*)(\S.*)$")   # anahtar adi Unicode harfle baslayabilir (şifre)
BCRYPT_RE = re.compile(r"\$2[aby]?\$\d\d\$[./A-Za-z0-9]{53}")


def redact_line(ln: str) -> str:
    ln = BCRYPT_RE.sub(MASK, ln)
    m = KV_RE.match(ln)
    if m and SECRET_KEY.search(m.group(2)):
        val = m.group(4).strip()
        if val.startswith("${") or val in ("''", '""', "[]", "{}"):
            return ln   # degisken atfi ya da bos: gizlenecek bir sey yok
        return m.group(1) + m.group(2) + m.group(3) + MASK
    return ln


def redact(text: str) -> list[str]:
    return [redact_line(x) for x in text.splitlines()]


def diff(old: str, new: str, a: str, b: str) -> list[str]:
    return list(difflib.unified_diff(redact(old), redact(new), a, b, n=3, lineterm=""))[:1500]


def targets(ev: Path, apps_dir: Path, caddyfile: Path, labels: dict | None = None) -> dict:
    """kimlik -> {path, kind, label, en, project, dir}. Yalniz var olan dosyalar."""
    labels = labels or {}
    out = {}
    base = ev / "docker-compose.yml"
    if base.is_file():
        out["base-compose"] = {"path": base, "kind": "compose", "label": "Temel servisler (docker-compose.yml)",
                               "en": "Core services (docker-compose.yml)", "project": "services", "dir": ev}
    if apps_dir.is_dir():
        for d in sorted(apps_dir.iterdir()):
            cf = d / "docker-compose.yml"
            if DIR_RE.match(d.name) and cf.is_file():
                name = labels.get(d.name) or d.name
                out["app-" + d.name] = {"path": cf, "kind": "compose", "label": f"{name} (docker-compose.yml)",
                                        "en": f"{name} (docker-compose.yml)", "project": f"hlapp-{d.name}", "dir": d}
    if caddyfile.is_file():
        out["caddy"] = {"path": caddyfile, "kind": "caddy", "label": "Caddy (HTTPS adresleri)", "en": "Caddy (HTTPS addresses)", "dir": caddyfile.parent}
    smb = ev / "samba" / "smb.conf"
    if smb.is_file():
        out["samba"] = {"path": smb, "kind": "samba", "label": "Samba (smb.conf)", "en": "Samba (smb.conf)", "dir": smb.parent}
    return out


class Store:
    def __init__(self, data: Path):
        self.root = data / "versions" / "files"

    def dir(self, tid: str) -> Path:
        return self.root / tid

    def versions(self, tid: str) -> list[str]:
        d = self.dir(tid)
        if not ID_RE.match(tid) or not d.is_dir():
            return []
        return sorted((p.stem for p in d.glob("*.txt") if VID_RE.match(p.stem)), reverse=True)

    def read(self, tid: str, vid: str) -> bytes | None:
        if not ID_RE.match(tid) or not VID_RE.match(vid):
            return None
        try:
            return (self.dir(tid) / f"{vid}.txt").read_bytes()
        except OSError:
            return None

    def snap(self, tid: str, path: Path, force: bool = False) -> str | None:
        """Dosya son kopyadan farkliysa yeni surum yazar; yazilan surumun kimligini dondurur."""
        if not ID_RE.match(tid):
            return None
        try:
            if path.stat().st_size > MAX_BYTES:
                return None
            cur = path.read_bytes()
        except OSError:
            return None
        vs = self.versions(tid)
        if vs and not force:
            last = self.read(tid, vs[0])
            if last is not None and hashlib.sha256(last).digest() == hashlib.sha256(cur).digest():
                return None
        d = self.dir(tid)
        d.mkdir(parents=True, exist_ok=True)
        for p in (self.root.parent, self.root, d):
            os.chmod(p, 0o700)
        vid = str(int(time.time() * 1000))
        while (d / f"{vid}.txt").exists():
            vid = str(int(vid) + 1)
        tmp = d / f"{vid}.tmp"
        tmp.write_bytes(cur)
        os.chmod(tmp, 0o600)
        tmp.replace(d / f"{vid}.txt")
        for old in self.versions(tid)[KEEP:]:
            (d / f"{old}.txt").unlink(missing_ok=True)
        return vid

    def snap_all(self, tg: dict) -> int:
        return sum(1 for tid, t in tg.items() if self.snap(tid, t["path"]))


def write_keeping_mode(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".nl-tmp")
    tmp.write_bytes(data)
    os.chmod(tmp, path.stat().st_mode & 0o777)
    tmp.replace(path)


def register(app, core):
    import catalog as C
    import features as F

    r = app.router
    st = Store(core.DATA)
    core.FILEVER = st
    lock = asyncio.Lock()

    def current() -> dict:
        labels = {aid: a.get("name") for aid, a in getattr(C, "BY_ID", {}).items() if isinstance(a, dict)}
        try:
            import json
            customs = json.loads((core.DATA / "custom_apps.json").read_text(encoding="utf-8"))
            labels.update({f"custom-{k}": v.get("name") for k, v in customs.items() if isinstance(v, dict)})
        except (OSError, ValueError):
            pass
        return targets(F.EV, C.APPS_DIR, C.CADDYFILE, {k: v for k, v in labels.items() if v})

    async def loop_ctx(app_):
        async def loop():
            while True:
                try:
                    await asyncio.get_running_loop().run_in_executor(None, lambda: st.snap_all(current()))
                except Exception as e:  # noqa: BLE001
                    core.audit_sys("ayar.dosya_surum_hata", type(e).__name__)
                await asyncio.sleep(EVERY)
        task = asyncio.create_task(loop())
        yield
        task.cancel()

    app.cleanup_ctx.append(loop_ctx)

    async def api_list(request):
        out = []
        for tid, t in current().items():
            vs = st.versions(tid)
            out.append({"id": tid, "label": t["label"], "en": t["en"], "kind": t["kind"],
                        "versions": [int(v) // 1000 for v in vs], "ids": vs})
        return web.json_response(out)

    async def api_show(request):
        tid, vid = request.match_info["id"], request.match_info["vid"]
        t = current().get(tid)
        raw = st.read(tid, vid)
        if raw is None or t is None:
            return F.bad("Sürüm bulunamadı.", 404)
        try:
            cur = t["path"].read_bytes()
        except OSError:
            cur = b""
        when = time.strftime("%d.%m.%Y %H:%M", time.localtime(int(vid) // 1000))
        old_s, cur_s = raw.decode("utf-8", "replace"), cur.decode("utf-8", "replace")
        return web.json_response({"id": tid, "vid": vid, "kind": t["kind"], "same": raw == cur,
                                  "diff": diff(old_s, cur_s, f"{when} sürümü", "şimdiki hali")})

    async def validate_compose(t: dict, data: bytes) -> str | None:
        chk = t["dir"] / ".nl-check-compose.yml"
        try:
            chk.write_bytes(data)
            os.chmod(chk, 0o600)
            rc, out = await F.sh("docker", "compose", "-p", t["project"], "--project-directory", str(t["dir"]), "-f", str(chk), "config", "-q", timeout=30)
        finally:
            chk.unlink(missing_ok=True)
        if rc != 0 and not F.DRYRUN:
            return "Bu sürüm Docker Compose denetiminden geçmedi: " + out.strip()[-300:]
        return None

    async def apply_compose(t: dict) -> tuple[bool, str]:
        base = ["docker", "compose", "-p", t["project"], "--project-directory", str(t["dir"]), "-f", str(t["path"])]
        args = ["up", "-d"]
        if t["project"] == "services":
            import svcmanage
            args = await svcmanage.up_all_args(core, base, str(t["dir"]))
            if args is None:
                return False, "Servis listesi okunamadı; dosya yazıldı ama servisler yeniden başlatılmadı."
        rc, out = await F.sh(*base, *args, timeout=900, mut=True)
        core._cache["ps"] = (0.0, core._cache["ps"][1])
        return rc == 0, out.strip()[-400:]

    async def api_restore(request):
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        tid, vid, apply = str(b.get("id", "")), str(b.get("vid", "")), bool(b.get("apply", True))
        async with lock:
            t = current().get(tid)
            raw = st.read(tid, vid)
            if raw is None or t is None:
                return F.bad("Sürüm bulunamadı.", 404)
            try:
                old = t["path"].read_bytes()
            except OSError:
                return F.bad("Dosya okunamadı.", 500)
            if raw == old:
                return F.bad("Bu sürüm şimdiki halle aynı.")
            when = time.strftime("%d.%m.%Y %H:%M", time.localtime(int(vid) // 1000))
            if t["kind"] == "compose":
                err = await validate_compose(t, raw)
                if err:
                    return F.bad(err)
            st.snap(tid, t["path"])   # simdiki hal kaybolmasin: geri donus de geri alinabilir
            note = ""
            ok = True
            try:
                if t["kind"] == "caddy":
                    await C.caddy_apply(raw.decode("utf-8"))   # dogrular, yeniden baslatir, hatada eski hale doner
                else:
                    write_keeping_mode(t["path"], raw)
                    if apply and t["kind"] == "compose":
                        ok, note = await apply_compose(t)
                    elif apply and t["kind"] == "samba":
                        rc, note = await F.recreate_samba()
                        ok = rc == 0
            except PermissionError:
                return F.bad("Dosyaya yazma izni yok (sahibi root olabilir).", 500)
            except (RuntimeError, UnicodeDecodeError) as e:
                return F.bad(str(e)[:300], 500)
            st.snap(tid, t["path"], force=True)
            core.audit(request, "ayar.dosya_geri", f"{tid} ({when})" + ("" if ok else " uygulama hatasi"))
            return web.json_response({"ok": True, "applied": ok, "output": note if not ok else ""})

    r.add_get("/api/filever", api_list)
    r.add_get("/api/filever/{id}/{vid}", api_show)
    r.add_post("/api/filever/restore", api_restore)
