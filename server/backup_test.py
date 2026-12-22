"""NextLoom - yedek denemesi: son yedek gecici bir klasore gercekten acilir, dosyalar ve veritabanlari denetlenir.

Yetkisiz calisir ve calisan servislere dokunmaz. Uygulamalari baslatmaz: dosyalarin saglam oldugunu gosterir.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
import time
import zlib
from pathlib import Path

from aiohttp import web

EVERY, RETRY = 30 * 86400, 7 * 86400
FRESH = 3 * 3600             # yalnizca yeni alinmis (gece) yedegin ardindan calisir
RESERVE = 1 << 30            # acarken diskte her zaman bos kalacak yer
PREFIX = ".yedek-deneme-"
MAX_PROBLEMS = 20
REASONS = {
    "space": "Diskte yedeği açacak kadar boş yer yok; deneme yapılamadı.",
    "key": "Şifreli yedek kayıtlı anahtarla açılamadı.",
    "archive": "Yedek arşivi açılamadı; dosya bozuk olabilir.",
    "content": "Yedeğin içinde bozuk dosya var.",
}


def due(now: float, last: dict, newest: float | None) -> bool:
    if newest is None or now - newest > FRESH:
        return False
    return not last.get("at") or now - last["at"] >= (EVERY if last.get("ok") else RETRY)


def free_bytes(p: Path) -> int:
    return shutil.disk_usage(p).free


def unpacked_size(path: Path) -> int:
    with tarfile.open(path, "r:*") as tf:
        return sum(m.size for m in tf if m.isfile())


def _sqlite_error(p: Path) -> str | None:
    """Bozuksa aciklama. Eklenti gerektiren semalar (OperationalError) bozuk sayilmaz."""
    try:
        con = sqlite3.connect(p)
        try:
            res = con.execute("PRAGMA integrity_check(1)").fetchone()
        finally:
            con.close()
        return None if res and res[0] == "ok" else str(res[0] if res else "yanıt yok")[:150]
    except sqlite3.OperationalError:
        return None
    except sqlite3.DatabaseError as e:
        return str(e)[:150]


def check_archive(path: Path, dest: Path, panel_dir: str, panel_files) -> dict:
    """Arsivi dest altina acar ve denetler. Bozuk arsivde istisna firlatir. Baglar ve aygitlar yazilmaz."""
    root = dest.resolve()
    files, dbs, problems, written = 0, 0, [], []

    def problem(kind, name, detail=""):
        if len(problems) < MAX_PROBLEMS:
            problems.append({"kind": kind, "path": name, "detail": detail})

    with tarfile.open(path, "r:*") as tf:
        for m in tf:
            if not m.isfile():
                continue
            files += 1
            out = (root / m.name.lstrip("/")).resolve()
            if root not in out.parents:
                problem("path", m.name)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            with tf.extractfile(m) as src, open(out, "wb") as f:   # izinler tasinmaz, dosya bize ait olur
                shutil.copyfileobj(src, f, 1 << 20)
            if out.stat().st_size != m.size:
                problem("size", m.name)
            with open(out, "rb") as f:
                written.append((m.name, out, f.read(16)))
    for name, p, head in written:   # -wal dosyalari da yerine geldikten sonra; SQLite kapanirken onlari siler
        if head == b"SQLite format 3\0":
            dbs += 1
            if err := _sqlite_error(p):
                problem("db", name, err)
        elif name.lstrip("/").rsplit("/", 1)[0] == panel_dir and p.name in panel_files:
            try:
                json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                problem("json", name)
    return {"files": files, "dbs": dbs, "problems": problems}


def register(app, core) -> None:
    import features as F

    state = {"running": False}
    tasks: set = set()

    def state_file() -> Path:
        return core.DATA / "backup-test.json"

    def last() -> dict:
        return F.read_json(state_file(), {})

    def enabled() -> bool:
        return bool((F.settings(core).get("backup_test") or {}).get("enabled", True))

    def newest() -> dict | None:
        items = core.list_backups()
        return items[0] if items else None

    def busy() -> bool:
        return core.backup_running() or core.backup_busy()

    def clean_leftovers():
        """Panel deneme ortasinda kapandiysa kalan klasor; yalnizca bu modulun on ekini tasiyanlar."""
        if F.BACKUP_DIR.is_dir():
            for p in F.BACKUP_DIR.glob(PREFIX + "*"):
                if p.is_dir() and not p.is_symlink():
                    shutil.rmtree(p, ignore_errors=True)

    async def inspect(name: str) -> dict:
        loop, src, plain, work = asyncio.get_running_loop(), F.BACKUP_DIR / name, None, None
        try:
            if name.endswith(".enc"):
                if free_bytes(Path(tempfile.gettempdir())) < src.stat().st_size + RESERVE // 4:
                    return {"ok": False, "reason": "space"}
                try:
                    plain = await core.backup_decrypt(src)
                except RuntimeError:
                    return {"ok": False, "reason": "key"}
            try:
                need = await loop.run_in_executor(None, unpacked_size, plain or src)
                if free_bytes(F.BACKUP_DIR) < need + RESERVE:
                    return {"ok": False, "reason": "space"}
                work = Path(tempfile.mkdtemp(prefix=PREFIX, dir=F.BACKUP_DIR))
                panel = str(core.DATA).lstrip("/")
                res = await loop.run_in_executor(None, check_archive, plain or src, work, panel, F.PANEL_FILES)
            except (tarfile.TarError, OSError, EOFError, ValueError, zlib.error) as e:
                return {"ok": False, "reason": "archive", "detail": str(e)[:200]}
            return {**res, "ok": not res["problems"], "reason": "content" if res["problems"] else None}
        finally:
            if plain:
                plain.unlink(missing_ok=True)
            if work:
                await loop.run_in_executor(None, lambda: shutil.rmtree(work, ignore_errors=True))

    async def run(name: str):
        t0 = time.time()
        try:
            res = await inspect(name)
            F.write_json(state_file(), {**res, "name": name, "at": int(t0), "secs": round(time.time() - t0)})
            core.audit_sys("yedek.deneme", f"{name}: {'saglam' if res['ok'] else res['reason']}")
            if not res["ok"] and hasattr(core, "notify_send"):
                bad = ", ".join(p["path"] for p in res.get("problems", [])[:3])
                await core.notify_send("Yedek denemesi başarısız", f"{name}: {REASONS[res['reason']]}" + (f" ({bad})" if bad else ""), urgent=True)
        except Exception as e:  # noqa: BLE001
            core.audit_sys("yedek.deneme_hata", str(e)[:200])
        finally:
            state["running"] = False

    def start(name: str):
        state["running"] = True
        t = asyncio.create_task(run(name))
        tasks.add(t)
        t.add_done_callback(tasks.discard)

    core.backup_test_last = last

    async def scheduler(app_):
        async def loop():
            await asyncio.get_running_loop().run_in_executor(None, clean_leftovers)
            while True:
                await asyncio.sleep(300)
                try:
                    b = newest()
                    if enabled() and b and not state["running"] and not busy() and due(time.time(), last(), b["mtime"]):
                        start(b["name"])
                except Exception as e:  # noqa: BLE001
                    core.audit_sys("yedek.deneme_hata", str(e)[:200])

        t = asyncio.create_task(loop())
        yield
        t.cancel()

    app.cleanup_ctx.append(scheduler)

    async def api_get(request):
        return web.json_response({"running": state["running"], "enabled": enabled(), "last": last() or None, "every_days": EVERY // 86400})

    async def api_run(request):
        if state["running"] or busy():
            return F.bad("Yedekleme, geri yükleme ya da deneme sürüyor; bitince yeniden deneyin.", 409)
        b = newest()
        if not b:
            return F.bad("Denenecek yedek yok.", 404)
        core.audit(request, "yedek.deneme_basladi", b["name"])
        start(b["name"])
        return web.json_response({"ok": True})

    async def api_settings(request):
        on = (await request.json()).get("enabled")
        if not isinstance(on, bool):
            return F.bad("Geçersiz istek.")
        s = F.settings(core)
        s["backup_test"] = {"enabled": on}
        F.save_settings(core, s)
        core.audit(request, "yedek.deneme_ayar", "acik" if on else "kapali")
        return web.json_response({"ok": True})

    app.router.add_get("/api/backups/test", api_get)
    app.router.add_post("/api/backups/test/run", api_run)
    app.router.add_post("/api/backups/test/settings", api_settings)
