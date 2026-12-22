"""NextLoom - artimli yedek: gece yedeginin icerigi (istenirse fotograflar ve indirilenler) USB diskteki sifreli restic deposuna yazilir.

Yerel yedegin yerine gecmez, ikinci kopyadir. Anahtar (config/restic.key) hicbir gunluge ve komut satirina yazilmaz.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import shutil
import time
from pathlib import Path

from aiohttp import web

RESTIC = os.environ.get("HLP_RESTIC", "restic")
HOST, STREAM = "nextloom", "nextloom.tar"      # sabit: saklama kurali kopyalari makine adi + yola gore gruplar
KEEP = ("--keep-daily", "7", "--keep-weekly", "4", "--keep-monthly", "6")
CHECK_EVERY = 30 * 86400
FULL_CHECK = 20 * 10**9                        # bundan kucuk depo her ay bastan sona okunur
RENOTIFY = 7 * 86400
RESERVE = 1 << 30
LONG = 24 * 3600                               # ilk kopya buyuk klasorlerde saatler surebilir
SUBDIR = "nextloom-artimli"
RESTORED = "_geri-alinan"
PART = ".geri"
SOURCES = ("photos", "downloads")


def archive_time(name: str) -> str | None:
    """nextloom-20261222-040000.tar.gz -> restic --time bicimi."""
    m = re.match(r"^[a-z]+-(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)\.", name)
    return "{}-{}-{} {}:{}:{}".format(*m.groups()) if m else None


def summary(out: str) -> dict:
    """restic --json ciktisindaki ozet satiri (stderr uyarilari araya karisabilir)."""
    for ln in reversed(out.splitlines()):
        if ln.startswith("{"):
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            if d.get("message_type") == "summary":
                return d
    return {}


def json_part(out: str, opening: str):
    """Ciktinin JSON satiri; yoksa None."""
    for ln in reversed(out.splitlines()):
        if ln.startswith(opening):
            try:
                return json.loads(ln)
            except ValueError:
                pass
    return None


def parse_snapshots(rows, folders: dict[str, str]) -> list[dict]:
    """restic snapshots --json -> arayuz listesi, yeniden eskiye. folders: yol -> kaynak adi."""
    out = []
    for r in rows or []:
        tags, paths = r.get("tags") or [], r.get("paths") or []
        name = next((t for t in tags if t.startswith(("nextloom-", "homelab-"))), None)
        kind = "backup" if "yedek" in tags and name else next((folders[p] for p in paths if p in folders), None)
        if not kind:   # tasinan sunucuda klasor yolu degismis olabilir: etiket kaynagi soyler
            kind = next((t for t in tags if t in SOURCES), None)
        if kind and re.fullmatch(r"[0-9a-f]{64}", str(r.get("id"))):
            out.append({"id": r["id"], "kind": kind, "name": name, "time": str(r.get("time", ""))[:19]})
    return sorted(out, key=lambda x: x["time"], reverse=True)


def explain(out: str) -> str:
    """restic hatasinin kullaniciya gosterilecek hali."""
    low = out.lower()
    if "wrong password" in low or "no key found" in low:
        return "Depo bu anahtarla açılamadı."
    if "unable to open config" in low or "repository does not exist" in low:
        return "Yedek deposu diskte bulunamadı. Disk biçimlendirildiyse kurulumu yeniden yapın."
    if "no space left" in low:
        return "USB diskte yer kalmadı."
    if "already locked" in low:
        return "Yedek deposu başka bir işlem tarafından kullanılıyor."
    return out.strip()[-200:] or "bilinmeyen hata"


def check_due(now: float, check: dict) -> bool:
    return not check.get("at") or now - check["at"] >= CHECK_EVERY


def should_notify(now: float, error: str, prev: dict) -> bool:
    """Disk gunlerce takili olmayabilir: ayni hata haftada bir bildirilir."""
    return prev.get("error") != error or now - (prev.get("notified") or 0) >= RENOTIFY


def register(app, core) -> None:
    import features as F

    lock = asyncio.Lock()
    job = {"state": "idle", "kind": None, "step": None, "error": None, "result": None}
    key_tokens: dict[str, float] = {}
    tasks: set = set()

    def key_file() -> Path:
        return core.DATA / "restic.key"

    def state_file() -> Path:
        return core.DATA / "backup-inc.json"

    def last() -> dict:
        return F.read_json(state_file(), {})

    def config() -> dict:
        c = F.settings(core).get("backup_inc")
        return c if isinstance(c, dict) else {}

    def save_config(c: dict):
        s = F.settings(core)
        s["backup_inc"] = c
        F.save_settings(core, s)

    def ready() -> bool:
        c = config()
        return bool(c.get("uuid") and c.get("key_saved") and key_file().is_file())

    def folders() -> dict[str, Path]:
        return {"photos": F.PHOTOS, "downloads": F.DOWNLOADS}

    low = lambda: ["nice", "-n", "19", "ionice", "-c", "3"]   # noqa: E731

    def restic(repo: Path, *args, key: Path | None = None) -> list[str]:
        # sudo: konteynerlerin yazdigi dosyalar okunabilsin, kok olarak bagli diske yazilabilsin. sudo ortami siler: ayarlar bayrakla.
        return [*F.BK_SUDO, RESTIC, "-r", str(repo), "--no-cache", "--password-file", str(key or key_file()), *args]

    async def run(repo: Path, *args, key: Path | None = None, timeout=LONG, ok=(0,)) -> str:
        rc, out = await F.sh(*low(), *restic(repo, *args, key=key), timeout=timeout)
        if rc not in ok:
            raise RuntimeError(explain(out))
        return out

    async def find_repo(uuid: str, subdir: str) -> tuple[Path, Path]:
        drv = next((d for d in await core.backup_drives() if d["uuid"] == uuid), None)
        if not drv or drv["target"] == "/":
            raise RuntimeError("Seçili USB disk şu an bağlı değil.")
        root = Path(drv["target"])
        repo = root / subdir
        if not repo.resolve().is_relative_to(root.resolve()):   # diskteki bag baska yere goturmesin (komutlar sudo ile calisir)
            raise RuntimeError("Alt klasör seçilen diskin dışına çıkıyor.")
        return root, repo

    async def refresh(repo: Path) -> dict:
        rows = json_part(await run(repo, "snapshots", "--json", timeout=600), "[")
        if rows is None:
            raise RuntimeError("Kopya listesi okunamadı.")
        size = json_part(await run(repo, "stats", "--mode", "raw-data", "--json", timeout=1800), "{") or {}
        return {"snapshots": parse_snapshots(rows, {str(p): k for k, p in folders().items()}), "size": size.get("total_size")}

    # ------------------------------------------------------------ kopya alma
    async def copy_archive(repo: Path, src: Path):
        """Arsivi acip akitir. pipefail: acma yarida kalirsa restic eksik akisi tamam sanir, o kopya silinir."""
        job["step"] = "Gece yedeği aktarılıyor..."
        producer = 'openssl enc -d -aes-256-cbc -pbkdf2 -iter 100000 -in "$1" -pass "file:$2" | gzip -dc' if src.name.endswith(".enc") else 'gzip -dc "$1"'
        when = archive_time(src.name)
        cmd = restic(repo, "backup", "--quiet", "--json", "--stdin", "--stdin-filename", STREAM, "--host", HOST,
                     "--tag", "yedek", "--tag", src.name, *(["--time", when] if when else []))
        rc, out = await F.sh(*low(), "bash", "-c", f'set -o pipefail; {producer} | "${{@:3}}"', "aktar", str(src), str(core.DATA / "backup.key"), *cmd, timeout=LONG)
        done = summary(out).get("snapshot_id")
        if rc != 0 or not done:
            if done:
                await run(repo, "forget", done, timeout=600)
            raise RuntimeError("Gece yedeği aktarılamadı: " + explain(out))

    async def copy_folder(repo: Path, name: str, path: Path, warnings: list):
        if not path.is_dir() or not any(path.iterdir()):
            warnings.append(f"{name}: klasör boş ya da yok, atlandı.")
            return
        job["step"] = f"{name} kopyalanıyor..."
        # tek dosya sistemi: klasorun altina baglanmis diskler (deponun kendisi dahil) kopyaya girmesin. 3: bazi dosyalar okunamadi, kopya yine alindi
        rc, out = await F.sh(*low(), *restic(repo, "backup", "--quiet", "--json", "--one-file-system", "--host", HOST, "--tag", name,
                                             "--exclude", str(F.DOWNLOADS / RESTORED), "--exclude", str(repo), str(path)), timeout=LONG)
        if rc == 3:
            warnings.append(f"{name}: bazı dosyalar okunamadı, kopyaya girmedi.")
        elif rc != 0:
            raise RuntimeError(f"{name} kopyalanamadı: " + explain(out))

    async def do_run(reason: str):
        prev, cfg, now = last(), config(), time.time()
        res = {k: prev[k] for k in ("snapshots", "size", "check", "ok_at") if k in prev}
        warnings: list[str] = []
        try:
            root, repo = await find_repo(cfg["uuid"], cfg["subdir"])
            job["step"] = "Depo açılıyor..."
            await run(repo, "unlock", "--quiet", timeout=300)   # yalnizca sahibi olmayan (yarida kalmis) kilitler kalkar
            info = await refresh(repo)
            items = core.list_backups()
            if not items:
                warnings.append("Sunucuda henüz gece yedeği yok; önce 'Şimdi yedekle' deyin.")
            elif not any(s["name"] == items[0]["name"] for s in info["snapshots"]):
                await copy_archive(repo, F.BACKUP_DIR / items[0]["name"])
            for name in cfg.get("sources") or []:
                await copy_folder(repo, name, folders()[name], warnings)
            job["step"] = "Eski kopyalar ayıklanıyor..."
            await run(repo, "forget", "--host", HOST, "--group-by", "host,paths", *KEEP, "--prune", "--quiet")
            res.update(await refresh(repo), free=shutil.disk_usage(root).free)
            if check_due(now, res.get("check") or {}):
                job["step"] = "Bütünlük denetleniyor..."
                part = "--read-data" if (res["size"] or 0) < FULL_CHECK else f"--read-data-subset={time.localtime(now).tm_mon}/12"
                rc, out = await F.sh(*low(), *restic(repo, "check", "--quiet", part), timeout=LONG)
                res["check"] = {"at": int(now), "ok": rc == 0}
                if rc != 0:
                    raise RuntimeError("Bütünlük denetimi hata buldu: " + explain(out))
            if (res.get("check") or {}).get("ok") is False:   # bozuk depo, bir sonraki gece "tamam" gorunmesin
                res["check"] = {}
                raise RuntimeError("Son bütünlük denetimi hata bulmuştu; sonraki çalışmada yeniden denetlenecek.")
            res.update(ok=True, error=None, ok_at=int(time.time()))
            core.audit_sys("yedek.artimli", f"tamam ({reason})")
        except Exception as e:  # noqa: BLE001
            err = str(e)[:300] or type(e).__name__
            res.update(ok=False, error=err, notified=prev.get("notified"))
            core.audit_sys("yedek.artimli_hata", err[:200])
            if should_notify(now, err, prev) and hasattr(core, "notify_send"):
                res["notified"] = int(now)
                await core.notify_send("Artımlı yedek alınamadı", err, urgent=True)
        res.update(at=int(now), warnings=warnings)
        F.write_json(state_file(), res)
        if not res["ok"]:
            raise RuntimeError(res["error"])

    # ------------------------------------------------------------ kurulum
    def write_key(path: Path, text: str):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            f.write(text)

    async def do_setup(uuid: str, subdir: str, sources: list[str], given: str):
        if not shutil.which(RESTIC):
            job["step"] = "restic kuruluyor..."
            rc, out = await F.sh("env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "-o", "DPkg::Lock::Timeout=300", "install", "-y", "-q", "restic", sudo=True, timeout=900, mut=True)
            if rc != 0 or not shutil.which(RESTIC):
                raise RuntimeError("restic kurulamadı: " + out.strip()[-200:])
        job["step"] = "Disk hazırlanıyor..."
        root, repo = await find_repo(uuid, subdir)
        old = config()
        new_key = core.DATA / "restic.key.yeni"
        same = key_file().is_file() and (not given or given == key_file().read_text(encoding="utf-8").strip())
        write_key(new_key, given or (key_file().read_text(encoding="utf-8") if same else secrets.token_urlsafe(32)))
        try:
            rc, _ = await F.sh(*F.BK_SUDO, "test", "-f", str(repo / "config"), timeout=30)
            if rc == 0:
                try:
                    await run(repo, "cat", "config", key=new_key, timeout=300)
                except RuntimeError as e:
                    if "anahtarla" in str(e):
                        raise RuntimeError("Bu diskte başka bir anahtarla alınmış yedekler var. O yedeklerin kurtarma anahtarını girin ya da başka bir alt klasör seçin.") from None
                    raise
            else:
                await run(repo, "init", key=new_key, timeout=600)
            new_key.replace(key_file())
        finally:
            new_key.unlink(missing_ok=True)
        save_config({"uuid": uuid, "subdir": subdir, "sources": sources, "key_saved": bool(given) or (same and bool(old.get("key_saved")))})
        moved = (old.get("uuid"), old.get("subdir")) != (uuid, subdir)
        F.write_json(state_file(), {**({} if moved else last()), **await refresh(repo), "free": shutil.disk_usage(root).free})

    # ------------------------------------------------------------ geri alma
    async def do_restore(snap: dict):
        cfg = config()
        _, repo = await find_repo(cfg["uuid"], cfg["subdir"])
        size = (json_part(await run(repo, "stats", snap["id"], "--mode", "restore-size", "--json", timeout=1800), "{") or {}).get("total_size") or 0
        dest = F.BACKUP_DIR if snap["kind"] == "backup" else F.DOWNLOADS
        dest.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(dest).free < size + RESERVE:
            raise RuntimeError("Sunucunun diskinde bu kopyayı açacak kadar boş yer yok.")
        if snap["kind"] != "backup":
            job["step"] = "Klasör geri alınıyor..."
            target = dest / RESTORED / f"{snap['kind']}-{re.sub(r'[^0-9]', '', snap['time'])}-{secrets.token_hex(2)}"
            target.mkdir(parents=True)
            await run(repo, "restore", snap["id"], "--target", str(target), "--quiet")
            return str(target)
        job["step"] = "Yedek dosyası çıkarılıyor..."
        name = snap["name"].removesuffix(".enc")
        final, tmp = dest / name, dest / (name + PART)
        if final.exists() or (dest / (name + ".enc")).exists():
            raise RuntimeError("Bu yedek zaten sunucuda duruyor; yukarıdaki listeden açabilirsiniz.")
        try:
            rc, out = await F.sh(*low(), "bash", "-c", 'set -o pipefail; umask 077; "${@:2}" | gzip > "$1"', "cikar", str(tmp), *restic(repo, "dump", snap["id"], STREAM), timeout=LONG)
            if rc == 0:
                rc, out = await F.sh(*low(), "bash", "-c", 'tar -tzf "$1" > /dev/null', "denetim", str(tmp), timeout=LONG)
            if rc != 0:
                raise RuntimeError("Yedek dosyası çıkarılamadı: " + explain(out))
            made = time.mktime(time.strptime(archive_time(name), "%Y-%m-%d %H:%M:%S"))
            os.utime(tmp, (made, made))   # bugunun tarihi kalsaydi zamanlayici bu gecenin yedegini alinmis sanirdi
            tmp.replace(final)
        finally:
            tmp.unlink(missing_ok=True)
        return name

    # ------------------------------------------------------------ is yonetimi
    async def guarded(kind: str, coro_fn, *args):
        async with lock:
            job.update(state="running", kind=kind, step=None, error=None, result=None)
            try:
                job.update(result=await coro_fn(*args), state="done")
            except Exception as e:  # noqa: BLE001
                job.update(state="error", error=str(e)[:300] or type(e).__name__)
            finally:
                job["step"] = None

    def start(kind: str, coro_fn, *args):
        t = asyncio.create_task(guarded(kind, coro_fn, *args))
        tasks.add(t)
        t.add_done_callback(tasks.discard)

    def busy() -> bool:
        return lock.locked() or core.backup_running()

    prev_hook, prev_busy = getattr(core, "backup_post_hook", None), core.backup_busy

    async def post_hook():
        try:
            if prev_hook:
                await prev_hook()
        finally:
            if ready():
                await guarded("run", do_run, "gece yedeği")

    core.backup_post_hook = post_hook
    core.backup_busy = lambda: prev_busy() or lock.locked()

    async def clean(app_):
        if F.BACKUP_DIR.is_dir():   # panel geri alma ortasinda kapandiysa
            for p in F.BACKUP_DIR.glob("*" + PART):
                p.unlink(missing_ok=True)
        yield

    app.cleanup_ctx.append(clean)

    # ------------------------------------------------------------ uclar
    BUSY = "Yedekleme ya da geri yükleme sürüyor; bitince yeniden deneyin."

    async def body(request) -> dict:
        try:
            b = await request.json()
        except ValueError:
            b = None
        if not isinstance(b, dict):
            raise web.HTTPBadRequest(text=json.dumps({"error": "Geçersiz istek."}), content_type="application/json")
        return b

    async def api_get(request):
        c = config()
        return web.json_response({"uuid": c.get("uuid", ""), "subdir": c.get("subdir", SUBDIR), "sources": c.get("sources", []),
                                  "key_set": key_file().is_file(), "key_saved": bool(c.get("key_saved")), "ready": ready(),
                                  "job": job, "last": last()})

    async def api_setup(request):
        b = await body(request)
        uuid, subdir, given = str(b.get("uuid") or "").strip(), str(b.get("subdir") or SUBDIR).strip().strip("/"), str(b.get("key") or "").strip()
        wanted = b.get("sources") if isinstance(b.get("sources"), list) else []
        if uuid and not re.fullmatch(r"[A-Za-z0-9._-]{4,64}", uuid):
            return F.bad("Geçersiz disk UUID değeri.")
        if ".." in subdir or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,120}", subdir):
            return F.bad("Alt klasör adı geçersiz.")
        if given and (not 10 <= len(given) <= 200 or not given.isprintable()):
            return F.bad("Kurtarma anahtarı geçersiz.")
        await F.reauth(core, request, str(b.get("password", "")))
        if busy():
            return F.bad(BUSY, 409)
        if not uuid:   # kapat: diskteki kopyalar ve anahtar yerinde kalir
            save_config({})
            core.audit(request, "yedek.artimli_ayar", "kapatıldı")
            return web.json_response({"ok": True})
        core.audit(request, "yedek.artimli_ayar", f"disk {uuid}, klasör {subdir}")
        start("setup", do_setup, uuid, subdir, [s for s in SOURCES if s in wanted], given)
        await asyncio.sleep(0)
        return web.json_response({"ok": True})

    async def api_run(request):
        if not ready():
            return F.bad("Önce diski ayarlayın ve kurtarma anahtarını indirin.")
        if busy():
            return F.bad(BUSY, 409)
        core.audit(request, "yedek.artimli_basladi", "elle")
        start("run", do_run, "elle")
        await asyncio.sleep(0)
        return web.json_response({"ok": True})

    async def api_restore(request):
        b = await body(request)
        snap = next((s for s in last().get("snapshots") or [] if s["id"] == b.get("id")), None)
        if not snap:
            return F.bad("Kopya bulunamadı.", 404)
        await F.reauth(core, request, str(b.get("password", "")))
        if not config().get("uuid") or not key_file().is_file():
            return F.bad("Önce diski ayarlayın ve kurtarma anahtarını indirin.")
        if busy():
            return F.bad(BUSY, 409)
        core.audit(request, "yedek.artimli_geri", f"{snap['kind']} {snap['time']}")
        start("restore", do_restore, snap)
        await asyncio.sleep(0)
        return web.json_response({"ok": True})

    async def api_key_token(request):
        b = await body(request)
        await F.reauth(core, request, str(b.get("password", "")))
        if not key_file().is_file():
            return F.bad("Henüz yedek anahtarı oluşturulmamış.", 404)
        tok = secrets.token_urlsafe(24)
        key_tokens[tok] = time.time() + 60
        return web.json_response({"token": tok})

    async def api_key(request):
        if key_tokens.pop(request.query.get("token", ""), 0.0) < time.time() or not key_file().is_file():
            raise web.HTTPForbidden()
        c = config()
        if c.get("uuid") and not c.get("key_saved"):
            save_config({**c, "key_saved": True})
        core.audit(request, "yedek.artimli_anahtar", "indirildi")
        return web.Response(text=key_file().read_text(encoding="utf-8"), content_type="text/plain",
                            headers={"Content-Disposition": 'attachment; filename="nextloom-kurtarma-anahtari.txt"', "Cache-Control": "no-store"})

    r = app.router
    r.add_get("/api/backups/inc", api_get)
    r.add_post("/api/backups/inc/setup", api_setup)
    r.add_post("/api/backups/inc/run", api_run)
    r.add_post("/api/backups/inc/recover", api_restore)   # "restore" olsaydi backups_ext'teki {name}/restore yakalardi
    r.add_post("/api/backups/inc/key-token", api_key_token)
    r.add_get("/api/backups/inc/key", api_key)
