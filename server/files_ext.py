"""NextLoom - Gelismis dosya yoneticisi: onizleme/medya akisi, metin duzenleme, tasima/kopyalama/zip/arsiv acma, arama ve paylasim baglantilari."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import html
import json
import os
import posixpath
import secrets
import shutil
import stat
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.parse import quote

try:
    from aiohttp import web
except ImportError:  # Windows test ortaminda aiohttp olmayabilir
    web = None  # type: ignore[assignment]

import qr as QR

_SAFE_INLINE_MIMES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".ico": "image/x-icon",
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".pdf": "application/pdf",
}

_TEXT_EXTS = {
    ".txt", ".md", ".log", ".json", ".yml", ".yaml", ".toml", ".ini", ".conf", ".cfg",
    ".env", ".sh", ".bash", ".py", ".js", ".css", ".html", ".htm", ".xml", ".svg",
    ".csv", ".tsv", ".sql", ".service", ".timer", ".gitignore", ".dockerignore",
}


def clean_relpath(rel) -> str | None:
    """Yukleme icin goreli alt klasor yolunu temizler. Guvensizse None doner."""
    if rel is None:
        return ""
    if not isinstance(rel, str) or "\x00" in rel or "\\" in rel or rel.startswith("/"):
        return None
    rel = rel.rstrip("/")
    if not rel:
        return ""
    parts = rel.split("/")
    if len(parts) > 32:
        return None
    for part in parts:
        if part in ("", ".", "..") or len(part.encode("utf-8", "surrogatepass")) > 255:
            return None
    return "/".join(parts)


def unique_name(directory: Path, name: str) -> str:
    """Hedefte yoksa name; varsa 'ad (1).uzanti', 'ad (2).uzanti' ... (.tar.gz tek uzanti)."""
    if not (directory / name).exists():
        return name
    low = name.lower()
    if low.endswith(".tar.gz") and len(name) > 7:
        stem, ext = name[:-7], name[-7:]
    else:
        i = name.rfind(".")
        stem, ext = (name[:i], name[i:]) if i > 0 else (name, "")
    n = 1
    while (directory / f"{stem} ({n}){ext}").exists():
        n += 1
    return f"{stem} ({n}){ext}"


def validate_zip_members(names: list[str]) -> tuple[list[str], list[str]]:
    """Reject path traversal / absolute paths in zip member names."""
    ok: list[str] = []
    errs: list[str] = []
    for raw in names:
        s = str(raw or "").replace("\\", "/")
        parts = s.split("/")
        norm = posixpath.normpath(s.lstrip("/"))
        if not s or s.startswith("/") or ".." in parts or norm in ("", ".") or "\x00" in s:
            errs.append(f"Güvensiz arşiv yolu: {raw}")
            continue
        ok.append(raw)
    return ok, errs


def is_text_candidate(path: Path, sample: bytes) -> bool:
    if b"\x00" in sample:
        return False
    if path.suffix.lower() in _TEXT_EXTS:
        return True
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def _zip_paths_sync(sources: list[tuple[Path, str]], out_zip: Path, max_bytes: int = 2 * 1024 * 1024 * 1024) -> int:
    written = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for src, arc_base in sources:
            if src.is_file():
                written += src.stat().st_size
                if written > max_bytes:
                    raise ValueError("Zip boyutu 2 GB sınırını aşıyor.")
                zf.write(src, arc_base)
            elif src.is_dir():
                for root, dirs, files in os.walk(src, followlinks=False):
                    dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
                    rel_root = Path(root).relative_to(src)
                    if not files and not dirs:
                        zf.writestr(str((Path(arc_base) / rel_root).as_posix()) + "/", b"")
                    for fn in files:
                        fp = Path(root) / fn
                        if fp.is_symlink():
                            continue
                        written += fp.stat().st_size
                        if written > max_bytes:
                            raise ValueError("Zip boyutu 2 GB sınırını aşıyor.")
                        arc = (Path(arc_base) / rel_root / fn).as_posix()
                        zf.write(fp, arc)
    return written


def _extract_archive_sync(archive: Path, dest_dir: Path) -> int:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_real = Path(os.path.realpath(dest_dir))
    name_l = archive.name.lower()
    count = 0

    if name_l.endswith(".zip"):
        with zipfile.ZipFile(archive, "r") as zf:
            infos = zf.infolist()
            _, errs = validate_zip_members([i.filename for i in infos])
            if errs:
                raise ValueError(errs[0])
            for info in infos:
                if info.is_dir():
                    continue
                # Reject zip symlinks (Unix mode 0120000)
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise ValueError(f"Güvenlik: arşivdeki sembolik bağlantı reddedildi ({info.filename}).")
                rel = info.filename.lstrip("/")
                target = dest_real / rel
                target_real = Path(os.path.realpath(target.parent))
                if target_real != dest_real and dest_real not in target_real.parents:
                    raise ValueError(f"Hedef klasör dışına çıkıyor: {info.filename}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as fin, open(target, "wb") as fout:
                    shutil.copyfileobj(fin, fout, 1024 * 256)
                count += 1
        return count

    if name_l.endswith((".tar.gz", ".tgz", ".tar")):
        mode = "r:gz" if name_l.endswith((".tar.gz", ".tgz")) else "r:"
        with tarfile.open(archive, mode) as tf:
            members = tf.getmembers()
            safe_m = []
            for m in members:
                if m.issym() or m.islnk() or m.isdev():
                    raise ValueError(f"Güvenlik: arşivdeki özel öğe/bağlantı reddedildi ({m.name}).")
                parts = m.name.replace("\\", "/").split("/")
                norm = posixpath.normpath(m.name.lstrip("/"))
                if m.name.startswith("/") or ".." in parts or norm.startswith(".."):
                    raise ValueError(f"Güvensiz arşiv yolu: {m.name}")
                if m.isdir():
                    continue
                safe_m.append(m)
            for m in safe_m:
                rel = m.name.lstrip("./")
                if not rel:
                    continue
                target = dest_real / rel
                target_real = Path(os.path.realpath(target.parent))
                if target_real != dest_real and dest_real not in target_real.parents:
                    raise ValueError(f"Hedef klasör dışına çıkıyor: {m.name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                src_f = tf.extractfile(m)
                if src_f is not None:
                    with src_f, open(target, "wb") as fout:
                        shutil.copyfileobj(src_f, fout, 1024 * 256)
                    count += 1
        return count

    raise ValueError("Desteklenmeyen arşiv türü (yalnızca .zip, .tar.gz, .tgz, .tar).")


def _share_pw_hash(pw: str, salt_hex: str) -> str:
    return hashlib.scrypt(pw.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=2 ** 13, r=8, p=1, dklen=32).hex()


def _share_html(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang='tr'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{html.escape(title)} — NextLoom</title>"
        "<style>body{font-family:system-ui,sans-serif;background:#0f141c;color:#e6edf5;display:grid;place-items:center;min-height:100vh;margin:0;padding:16px}"
        ".card{background:#171f2b;border:1px solid #283446;border-radius:14px;padding:24px;max-width:400px;width:100%;box-sizing:border-box}"
        "h2{margin:0 0 8px;font-size:18px}p{color:#9aa8bd;font-size:14px;line-height:1.5}"
        "input{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:8px;border:1px solid #2f3d52;background:#0f141c;color:#fff;margin:12px 0}"
        "button{width:100%;padding:10px;border:0;border-radius:8px;background:#2563eb;color:#fff;font-weight:600;cursor:pointer}"
        ".err{color:#f87171;font-size:13px}</style></head><body><div class='card'>"
        f"{body}</div></body></html>"
    )


def register(app, core) -> None:
    import features as F

    r = app.router
    shares_file: Path = core.DATA / "shares.json"
    zip_tokens: dict[str, tuple[list[Path], float]] = {}

    def load_shares() -> dict[str, dict]:
        try:
            d = json.loads(shares_file.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                now = int(time.time())
                return {k: v for k, v in d.items() if isinstance(v, dict) and v.get("expires", 0) > now}
        except (OSError, ValueError):
            pass
        return {}

    def save_shares(d: dict[str, dict]) -> None:
        core.DATA.mkdir(parents=True, exist_ok=True)
        tmp = shares_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(shares_file)

    async def api_view(request):
        rel = request.query.get("path", "")
        p = core.safe(rel)
        if not p.is_file():
            return F.bad("Dosya bulunamadı.", 404)
        ext = p.suffix.lower()
        mime = _SAFE_INLINE_MIMES.get(ext)
        if not mime:
            # SVG, HTML vb. aktif tipler asla HTML/SVG olarak sunulmaz
            try:
                head = p.read_bytes()[:4096]
            except OSError:
                return F.bad("Dosya okunamadı.", 500)
            if is_text_candidate(p, head):
                mime = "text/plain; charset=utf-8"
            else:
                return F.bad("Bu dosya türü tarayıcıda önizlenemiyor.", 415)
        resp = web.FileResponse(p, headers={
            "Content-Type": mime,
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(p.name)}",
        })
        if ext == ".pdf":
            resp.headers["X-Frame-Options"] = "SAMEORIGIN"
        return resp

    async def api_text_get(request):
        rel = request.query.get("path", "")
        p = core.safe(rel)
        if not p.is_file():
            return F.bad("Dosya bulunamadı.", 404)
        st = p.stat()
        if st.st_size > 2 * 1024 * 1024:
            return F.bad("Dosya düzenleme için çok büyük (en fazla 2 MB).", 413)
        raw = p.read_bytes()
        if not is_text_candidate(p, raw[:8192]):
            return F.bad("Bu dosya metin dosyası değil.", 415)
        return web.json_response({
            "path": core.ROOTS.rel(p),
            "name": p.name,
            "size": st.st_size,
            "mtime": int(st.st_mtime),
            "content": raw.decode("utf-8", errors="replace"),
        })

    async def api_text_post(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        rel = str(b.get("path", ""))
        content = b.get("content")
        if not isinstance(content, str) or len(content.encode("utf-8")) > 2 * 1024 * 1024:
            return F.bad("Metin içeriği geçersiz veya 2 MB sınırını aşıyor.")
        p = core.safe(rel, parent_only=True)
        if p.exists() and not p.is_file():
            return F.bad("Hedef bir dosya değil.")
        mode = (p.stat().st_mode & 0o777) if p.exists() else 0o644
        tmp = p.with_name(p.name + ".tmp-nextloom")
        tmp.write_text(content, encoding="utf-8")
        os.chmod(tmp, mode)
        os.replace(tmp, p)
        core.audit(request, "dosya.duzenle", rel)
        return web.json_response({"ok": True, "size": p.stat().st_size})

    async def api_batch(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        op = str(b.get("op") or "")
        if op in ("move", "copy"):
            raw_paths = b.get("paths") or []
            dest_rel = str(b.get("dest_dir", ""))
            mode = str(b.get("on_conflict") or "fail")
            if mode not in ("fail", "skip", "rename", "overwrite"):
                return F.bad("Geçersiz çakışma seçeneği.")
            if not isinstance(raw_paths, list) or not raw_paths:
                return F.bad("Hiç öğe seçilmedi.")
            if len(raw_paths) > 200:
                return F.bad("En fazla 200 öğe.")
            dest = core.safe(dest_rel)
            if not dest.is_dir():
                return F.bad("Hedef klasör bulunamadı.", 404)
            # 1. gecis: hicbir sey degismeden once her ogeyi denetle
            plan: list[tuple[Path, Path]] = []
            conflicts: list[str] = []
            seen: set[str] = set()
            sources: set[Path] = set()
            for rel in raw_paths:
                src = core.safe(str(rel))
                if not src.exists() or core.ROOTS.is_root(src):
                    continue
                if src in sources:
                    continue
                sources.add(src)
                dst = dest / src.name
                if src == dst:
                    continue
                if src.is_dir() and (dest == src or src in dest.parents):
                    return F.bad("Bir klasör kendi içine taşınamaz/kopyalanamaz.")
                if src.name in seen or dst.exists() or dst.is_symlink():   # ayni adli iki kaynak da cakismadir
                    conflicts.append(src.name)
                seen.add(src.name)
                plan.append((src, dst))
            if conflicts and mode == "fail":
                return web.json_response({"error": "Hedefte aynı adlı öğeler var.", "conflicts": conflicts}, status=409)
            # 2. gecis: islem
            moved = 0
            skipped: list[str] = []
            placed: set[Path] = set()   # bu istekte yazilanlarin uzerine yazilmaz
            for src, dst in plan:
                replacing = False
                if dst.exists() or dst.is_symlink():
                    if mode in ("skip", "fail"):   # fail: denetimden sonra beliren hedef
                        skipped.append(src.name)
                        continue
                    if mode == "rename":
                        dst = dest / unique_name(dest, src.name)
                    elif mode == "overwrite":
                        if src.is_dir() or dst.is_dir() or dst in placed:
                            skipped.append(src.name)
                            continue
                        replacing = True
                # uzerine yazarken once gecici ada: islem yarida kalirsa eski dosya kaybolmaz
                out = dest / f".nextloom-{secrets.token_hex(6)}.tmp" if replacing else dst
                try:
                    if op == "move":
                        await asyncio.to_thread(shutil.move, str(src), str(out))   # diskler arasi buyuk dosya paneli dondurmasin
                    elif src.is_dir():
                        await asyncio.to_thread(shutil.copytree, src, out, symlinks=False)
                    else:
                        await asyncio.to_thread(shutil.copy2, src, out)
                    if replacing:
                        os.replace(out, dst)
                except OSError:
                    if replacing and src.exists():
                        out.unlink(missing_ok=True)
                    raise
                placed.add(dst)
                moved += 1
            core.audit(request, f"dosya.{op}", f"{moved} öğe -> {dest_rel or '/'}")
            return web.json_response({"ok": True, "count": moved, "skipped": skipped})

        if op == "delete":
            raw_paths = b.get("paths") or []
            if not isinstance(raw_paths, list) or not raw_paths:
                return F.bad("Hiç öğe seçilmedi.")
            deleted = 0
            for rel in raw_paths[:200]:
                t = core.safe(str(rel), parent_only=True)
                if core.ROOTS.is_root(t) or not t.exists():
                    continue
                if t.is_symlink() or t.is_file():
                    t.unlink()
                elif t.is_dir():
                    shutil.rmtree(t)
                deleted += 1
            core.audit(request, "dosya.toplu_sil", f"{deleted} öğe")
            return web.json_response({"ok": True, "count": deleted})

        if op == "extract":
            rel = str(b.get("path", ""))
            src = core.safe(rel)
            if not src.is_file():
                return F.bad("Arşiv dosyası bulunamadı.", 404)
            stem = src.name
            for suf in (".tar.gz", ".tgz", ".zip", ".tar"):
                if stem.lower().endswith(suf):
                    stem = stem[:-len(suf)]
                    break
            dest_rel = str(b.get("dest_dir") or "").strip()
            if dest_rel:
                dest = core.safe(dest_rel)
            else:
                dest = src.parent / (stem or "arsiv")
                core.safe(core.ROOTS.rel(dest), parent_only=True)
            loop = asyncio.get_running_loop()
            try:
                cnt = await loop.run_in_executor(None, _extract_archive_sync, src, dest)
            except (ValueError, zipfile.BadZipFile, tarfile.TarError) as e:
                return F.bad(str(e)[:240], 400)
            core.audit(request, "dosya.arsiv_ac", f"{rel} ({cnt} dosya)")
            return web.json_response({"ok": True, "count": cnt, "dest": core.ROOTS.rel(dest)})

        return F.bad("Geçersiz dosya işlemi.")

    async def api_zip_token(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        raw_paths = b.get("paths") or []
        if not isinstance(raw_paths, list) or not raw_paths:
            return F.bad("Hiç öğe seçilmedi.")
        resolved: list[Path] = []
        for rel in raw_paths[:200]:
            p = core.safe(str(rel))
            if p.exists() and not core.ROOTS.is_root(p):
                resolved.append(p)
        if not resolved:
            return F.bad("Geçerli öğe bulunamadı.", 404)
        tok = secrets.token_urlsafe(20)
        zip_tokens[tok] = (resolved, time.time() + 120)
        return web.json_response({"token": tok})

    async def api_zip_download(request):
        tok = request.query.get("token", "")
        entry = zip_tokens.pop(tok, None)
        if not entry or entry[1] < time.time():
            raise web.HTTPForbidden()
        paths = entry[0]
        fd, tmp_name = tempfile.mkstemp(prefix="nextloom-dl-", suffix=".zip")
        os.close(fd)
        tmp_path = Path(tmp_name)
        sources = [(p, p.name) for p in paths]
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(None, _zip_paths_sync, sources, tmp_path)
            data = tmp_path.read_bytes()
        except ValueError as e:
            tmp_path.unlink(missing_ok=True)
            return F.bad(str(e), 413)
        finally:
            tmp_path.unlink(missing_ok=True)
        fname = f"{paths[0].name}.zip" if len(paths) == 1 else "nextloom-dosyalar.zip"
        return web.Response(
            body=data,
            content_type="application/zip",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"},
        )

    async def api_search(request):
        q = request.query.get("q", "").strip().lower()
        base_rel = request.query.get("path", "")
        if len(q) < 2:
            return F.bad("Arama için en az 2 karakter yazın.")
        base = core.safe(base_rel)
        if not base.is_dir():
            return F.bad("Klasör bulunamadı.", 404)
        hits = []
        base_depth = len(base.parts)
        for root, dirs, files in os.walk(base, followlinks=False):
            cur_p = Path(root)
            if len(cur_p.parts) - base_depth >= 5:
                dirs[:] = []
            dirs[:] = [d for d in dirs if not (cur_p / d).is_symlink()]
            for d in dirs:
                if q in d.lower():
                    dp = cur_p / d
                    hits.append({"name": d, "path": core.ROOTS.rel(dp), "dir": True, "size": 0, "mtime": int(dp.stat().st_mtime)})
            for fn in files:
                if q in fn.lower():
                    fp = cur_p / fn
                    if fp.is_symlink():
                        continue
                    st = fp.stat()
                    hits.append({"name": fn, "path": core.ROOTS.rel(fp), "dir": False, "size": st.st_size, "mtime": int(st.st_mtime)})
            if len(hits) >= 150:
                break
        return web.json_response({"items": hits[:150]})

    # ---- Paylasim baglantilari
    async def api_shares_list(request):
        sh = load_shares()
        save_shares(sh)
        items = [
            {
                "token": tok,
                "path": v["path"],
                "dir": bool(v.get("dir")),
                "expires": v["expires"],
                "downloads": v.get("downloads", 0),
                "max_downloads": v.get("max_downloads", 0),
                "protected": bool(v.get("pw_hash")),
            }
            for tok, v in sh.items()
        ]
        items.sort(key=lambda x: x["expires"], reverse=True)
        return web.json_response({"shares": items})

    async def api_shares_create(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        rel = str(b.get("path", ""))
        p = core.safe(rel)
        if not p.exists() or core.ROOTS.is_root(p):
            return F.bad("Öğe bulunamadı.", 404)
        try:
            hours = int(b.get("hours", 24))
            max_dl = int(b.get("max_downloads", 0))
        except (TypeError, ValueError):
            return F.bad("Süre veya indirme sayısı geçersiz.")
        if not 1 <= hours <= 720:
            return F.bad("Süre 1 ile 720 saat arasında olmalı.")
        if not 0 <= max_dl <= 1000:
            return F.bad("İndirme sınırı 0 ile 1000 arasında olmalı.")
        pw = str(b.get("password") or "")
        if pw and len(pw) > 128:
            return F.bad("Paylaşım parolası en çok 128 karakter olabilir.")

        tok = secrets.token_urlsafe(16)
        rec = {
            "path": core.ROOTS.rel(p),
            "dir": p.is_dir(),
            "created": int(time.time()),
            "expires": int(time.time()) + hours * 3600,
            "max_downloads": max_dl,
            "downloads": 0,
        }
        if pw:
            salt = secrets.token_hex(16)
            rec["pw_salt"] = salt
            rec["pw_hash"] = _share_pw_hash(pw, salt)
        sh = load_shares()
        sh[tok] = rec
        save_shares(sh)
        core.audit(request, "dosya.paylas", f"{rec['path']} ({hours} sa)")
        scheme = "https" if request.headers.get("X-Forwarded-Proto") == "https" else request.scheme
        host_url = f"{scheme}://{request.host}/s/{tok}"
        return web.json_response({
            "ok": True,
            "token": tok,
            "url": f"/s/{tok}",
            "qr_uri": QR.make_svg_data_uri(host_url, scale=4, quiet=3, label="Share QR"),
        })

    async def api_shares_delete(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        tok = str(b.get("token", ""))
        sh = load_shares()
        if tok not in sh:
            return F.bad("Paylaşım bulunamadı.", 404)
        sh.pop(tok)
        save_shares(sh)
        core.audit(request, "dosya.paylas_iptal", tok[:8])
        return web.json_response({"ok": True})

    async def _serve_share_download(sh: dict, tok: str, rec: dict):
        target = core.safe(rec["path"])
        if not target.exists():
            return web.Response(text=_share_html("Bulunamadı", "<h2>Dosya silinmiş</h2><p>Paylaşılan öğe artık sunucuda yok.</p>"), content_type="text/html", status=404)
        rec["downloads"] = rec.get("downloads", 0) + 1
        if rec.get("max_downloads") and rec["downloads"] >= rec["max_downloads"]:
            sh.pop(tok, None)
        save_shares(sh)
        core.audit_sys("dosya.paylasim_indir", rec["path"])
        if target.is_file():
            return web.FileResponse(target, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(target.name)}"})
        fd, tmp_name = tempfile.mkstemp(prefix="nextloom-share-", suffix=".zip")
        os.close(fd)
        tmp_path = Path(tmp_name)
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(None, _zip_paths_sync, [(target, target.name)], tmp_path)
            data = tmp_path.read_bytes()
        finally:
            tmp_path.unlink(missing_ok=True)
        return web.Response(
            body=data,
            content_type="application/zip",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(target.name + '.zip')}"},
        )

    async def public_share(request):
        tok = request.match_info["token"]
        sh = load_shares()
        rec = sh.get(tok)
        if not rec or rec.get("expires", 0) <= time.time():
            return web.Response(text=_share_html("Süresi doldu", "<h2>Bağlantı geçersiz veya süresi dolmuş</h2><p>Dosya sahibinden yeni bağlantı isteyin.</p>"), content_type="text/html", status=410)
        if rec.get("max_downloads") and rec.get("downloads", 0) >= rec["max_downloads"]:
            return web.Response(text=_share_html("Sınır doldu", "<h2>İndirme sınırına ulaşıldı</h2>"), content_type="text/html", status=410)

        fname = Path(rec["path"]).name
        if request.method == "GET":
            if rec.get("pw_hash"):
                body = (
                    f"<h2>{html.escape(fname)}</h2>"
                    "<p>Bu paylaşım parolayla korunuyor. İndirmek için parolayı girin.</p>"
                    "<form method='post'>"
                    "<input type='password' name='password' placeholder='Paylaşım parolası' required autofocus>"
                    "<button type='submit'>İndir</button></form>"
                )
                return web.Response(text=_share_html(fname, body), content_type="text/html")
            return await _serve_share_download(sh, tok, rec)

        # POST: parola kontrolu
        form = await request.post()
        pw = str(form.get("password") or "")
        if rec.get("pw_hash"):
            want = rec["pw_hash"]
            got = _share_pw_hash(pw, rec["pw_salt"])
            if not hmac.compare_digest(got, want):
                body = (
                    f"<h2>{html.escape(fname)}</h2>"
                    "<p class='err'>Parola hatalı.</p>"
                    "<form method='post'>"
                    "<input type='password' name='password' placeholder='Paylaşım parolası' required autofocus>"
                    "<button type='submit'>İndir</button></form>"
                )
                return web.Response(text=_share_html(fname, body), content_type="text/html", status=401)
        return await _serve_share_download(sh, tok, rec)

    r.add_get("/api/files/view", api_view)
    r.add_get("/api/files/text", api_text_get)
    r.add_post("/api/files/text", api_text_post)
    r.add_post("/api/files/batch", api_batch)
    r.add_post("/api/files/zip-token", api_zip_token)
    r.add_get("/api/files/zip", api_zip_download)
    r.add_get("/api/files/search", api_search)
    r.add_get("/api/shares", api_shares_list)
    r.add_post("/api/shares/create", api_shares_create)
    r.add_post("/api/shares/delete", api_shares_delete)
    r.add_get("/s/{token}", public_share)
    r.add_post("/s/{token}", public_share)
