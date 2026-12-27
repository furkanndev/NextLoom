"""NextLoom - sistem guncellemeleri (apt), konteyner imaji guncelleme ve zamanli otomatik guncelleme.

Konteyner guncelleme denetimi imaji indirmez: kayit defterine (Docker Hub, ghcr.io ...) once HEAD istegi
gider ve etiketin guncel ozeti (digest), konteynerin calistirdigi imajin ozetleriyle karsilastirilir.
Yeni surum varsa, surum notu icin yeni imajin yapilandirmasi (birkac KB) GET ile okunur; Docker Hub bunu
girissiz cekme kotasindan sayar, bu yuzden ayni ozet icin bir kez okunur (relnotes.py).
Otomatik guncelleme, otomatik yeniden baslatma gibi secilen gun/saatte "beklemeye" alinir ve sunucu
bosta kalinca calisir. Konteynerler yalnizca kullanici tek tek isaretlediyse otomatik guncellenir.
"""
import asyncio
import datetime as dt
import json
import platform
import re
import time
from pathlib import Path

from aiohttp import ClientSession, ClientTimeout, web

import autoreboot as AR
import features as F
import relnotes as RN

ENV = ("env", "DEBIAN_FRONTEND=noninteractive")
CHECK_EVERY = 12 * 3600                     # sn: arka planda guncelleme denetimi sikligi
TICK = 30
AU_DEFAULTS = {"enabled": False, "days": [6], "time": "03:00", "idle_minutes": 10, "apt": True, "containers": []}
ACCEPT = ", ".join(("application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json",
                    "application/vnd.docker.distribution.manifest.v2+json", "application/vnd.oci.image.manifest.v1+json"))
HOST_RE = re.compile(r"^[A-Za-z0-9.-]+(:\d+)?$")
REPO_RE = re.compile(r"^[a-z0-9]+(?:[._/-]+[a-z0-9]+)*$")
TAG_RE = re.compile(r"^\w[\w.-]{0,127}$")
ARCH = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64", "armv7l": "arm"}.get(platform.machine().lower(), "amd64")


def parse_ref(ref: str):
    """'nginx', 'lscr.io/linuxserver/x:latest' -> (kayit_defteri, depo, etiket). Ozetle sabitlenmis ya da yerel imaj: None."""
    if not ref or "@" in ref or ref.startswith("sha256:"):
        return None
    name, tag = ref, "latest"
    if ":" in ref.rsplit("/", 1)[-1]:
        name, tag = ref.rsplit(":", 1)
    parts = name.split("/")
    if len(parts) > 1 and ("." in parts[0] or ":" in parts[0] or parts[0] == "localhost"):
        reg, repo = parts[0], "/".join(parts[1:])
    else:
        reg, repo = "docker.io", name
    if reg in ("docker.io", "index.docker.io"):
        reg = "registry-1.docker.io"
        if "/" not in repo:
            repo = "library/" + repo
    if reg.split(":")[0] in ("localhost", "127.0.0.1") or not HOST_RE.match(reg) or not REPO_RE.match(repo) or not TAG_RE.match(tag):
        return None
    return reg, repo, tag


def register(app, core):
    r = app.router
    job = {"state": "idle", "started": 0, "kind": "", "left": 0, "total": 0}
    svc_jobs: dict[str, dict] = {}
    label_cache: dict[str, dict] = {}       # uzak ozet -> yeni imajin etiketleri; ayni surum icin kota harcanmaz
    chk = {"running": False, "at": 0, "apt_at": 0}
    au = {"pending_since": 0, "last_fire": "", "idle_since": 0.0, "reasons": [], "running": False, "last_result": "", "last_at": 0, "notified": {}}
    au_file = core.DATA / "autoupdate.json"

    def logfile() -> Path:
        return core.DATA / "update.log"

    def tail() -> str:
        try:
            return logfile().read_text(errors="replace")[-12000:]
        except OSError:
            return ""

    async def listing():
        rc, out = await F.sh("apt", "list", "--upgradable", timeout=30)
        pk = []
        for ln in out.splitlines():
            m = re.match(r"^([^/\s]+)/(\S+)\s+(\S+)", ln)
            if m:
                pk.append({"name": m.group(1), "version": m.group(3), "security": "-security" in m.group(2)})
        return pk

    async def pending_apt() -> list[dict] | None:
        """Haftalik ozet icin; apt yoksa None (bilinmiyor)."""
        return await listing() if core.shutil.which("apt-get") else None

    core.pending_apt = pending_apt

    async def api_updates(request):
        if not core.shutil.which("apt-get"):
            return F.bad("Bu sunucuda apt yok.", 404)
        pk = await listing()
        return web.json_response({"packages": pk[:300], "count": len(pk), "security": sum(1 for p in pk if p["security"]),
                                  "reboot_required": Path("/var/run/reboot-required").exists(), "job": job, "log": tail()})

    async def run_job(kind: str):
        job.update(state="running", started=int(time.time()), kind=kind, left=0, total=0)
        logfile().write_text(f"[{time.strftime('%H:%M:%S')}] {kind} başladı\n")
        core.os.chmod(logfile(), 0o600)
        # --with-new-pkgs: `apt-get upgrade` yeni paket isteyen guncellemeleri (orn. cekirdek) hata vermeden atlar.
        # full-upgrade bilerek kullanilmaz: paket kaldirabilir.
        steps = [("apt-get", "update", "-q")] + ([("apt-get", "-y", "-q", "-o", "Dpkg::Options::=--force-confold", "--with-new-pkgs", "upgrade")] if kind == "upgrade" else [])
        ok = True
        for st in steps:
            if "upgrade" in st:
                job["total"] = len(await listing())     # liste yenilendikten sonra bekleyen paket sayisi
            rc, out = await F.sh(*ENV, *st, sudo=True, timeout=3300, mut=True)
            with open(logfile(), "a") as f:
                f.write(f"\n$ {' '.join(st)}\n{out[-6000:]}\n")
            if rc != 0:
                ok = False
                break
        if ok and kind == "upgrade":
            job["left"] = len(await listing())
        job["state"] = "done" if ok else "error"
        core.audit_sys("guncelleme." + kind, job["state"])

    async def start(request, kind: str, need_pw: bool):
        if job["state"] == "running":
            return F.bad("Zaten bir işlem çalışıyor.", 409)
        if not core.shutil.which("apt-get"):
            return F.bad("Bu sunucuda apt yok.", 404)
        if need_pw:
            b = await request.json()
            await F.reauth(core, request, str(b.get("password", "")))
        core.audit(request, "guncelleme." + kind + ".basla")
        asyncio.create_task(run_job(kind))
        return web.json_response({"ok": True})

    async def trigger_upgrade(source: str) -> tuple[bool, str]:
        """Panel disindan (Telegram) sistem paketi guncellemesi; sonuc bildirim kanalina gonderilir."""
        if not core.shutil.which("apt-get"):
            return False, "Bu sunucuda apt yok."
        if core.update_running():
            return False, "Başka bir güncelleme sürüyor; bitince yeniden deneyin."
        if core.backup_running() or core.backup_busy():
            return False, "Yedekleme sürüyor; bitince yeniden deneyin."
        if AR.SCHEDULED.exists():
            return False, "Sunucunun kapatılması veya yeniden başlatılması zamanlanmış; güncelleme başlatılmadı."
        core.audit_sys("guncelleme.upgrade.basla", source)
        job["state"] = "running"                 # gorev baslayana kadar ikinci istek araya girmesin
        asyncio.create_task(upgrade_and_report())
        return True, "Sistem güncellemesi başlatıldı. Bitince sonucu yazacağım."

    async def upgrade_and_report():
        try:
            await run_job("upgrade")
        except Exception as e:  # noqa: BLE001
            job["state"] = "error"
            core.audit_sys("guncelleme.hata", type(e).__name__)
        if job["state"] != "done":
            title, text = "Sistem güncellemesi başarısız", "Ayrıntı için paneldeki Güncellemeler sayfasında günlüğe bakın."
        else:
            n = max(0, job["total"] - job["left"])
            title, text = "Sistem güncellemesi tamamlandı", f"{n} paket güncellendi." if n else "Güncellenen paket yok."
            if job["left"]:
                text += f"\n{job['left']} paket bekliyor."
        if AR.REBOOT_FLAG.exists():
            text += "\nSunucunun yeniden başlatılması gerekiyor."
        await core.notify_send(title, text, urgent=True)

    core.trigger_upgrade = trigger_upgrade

    async def api_check(request):
        return await start(request, "check", False)

    async def api_upgrade(request):
        return await start(request, "upgrade", True)

    # ---- konteyner imaji
    async def compose_ref(name: str):
        """Konteyneri olusturan compose komutunun ayni proje adi (-p) ve dosyalariyla (-f) yeniden kurulmasi icin argumanlar.
        Uygulamalar `-p hlapp-<id> -f ...` ile kurulur; yalnizca --project-directory verilirse yinelenen konteyner olusabilir."""
        keys = ("project", "project.working_dir", "project.config_files", "service")
        fmt = "\x1f".join('{{index .Config.Labels "com.docker.compose.%s"}}' % k for k in keys)
        rc, out = await F.sh("docker", "inspect", "-f", fmt, name, timeout=10)
        vals = out.strip().split("\x1f")
        if rc != 0 or len(vals) != 4:
            return None
        proj, d, files, s = [("" if v == "<no value>" else v) for v in vals]
        if not proj or not d or not s:
            return None
        base = ["docker", "compose", "-p", proj, "--project-directory", d]
        for f in (x for x in files.split(",") if x):
            if Path(f).exists():
                base += ["-f", f]
        return base, s

    async def svc_update_job(name: str, base: list, s: str, recheck=True) -> bool:
        j = svc_jobs[name] = {"state": "running", "out": ""}
        if hasattr(core, "record_rollback_snapshot"):
            await core.record_rollback_snapshot(name)
        rc, out = await F.sh(*base, "pull", s, timeout=1800, mut=True)
        if rc == 0:
            rc, out2 = await F.sh(*base, "up", "-d", "--no-deps", s, timeout=600, mut=True)
            out += "\n" + out2
        j.update(state="done" if rc == 0 else "error", out=out.strip()[-600:])
        core.audit_sys("servis.imaj_guncelle", f"{name}: {j['state']}")
        core._cache["ps"] = (0.0, core._cache["ps"][1])
        if rc == 0 and recheck:
            await check_containers([name])
        return rc == 0

    async def api_svc_update(request):
        name = request.match_info["name"]
        if not await core.known_container(name):
            return F.bad("Geçersiz servis.")
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        ref = await compose_ref(name)
        if not ref:
            return F.bad("Bu konteyner docker compose ile yönetilmiyor; panelden güncellenemez.")
        if svc_jobs.get(name, {}).get("state") == "running":
            return F.bad("Güncelleme zaten sürüyor.", 409)
        core.audit(request, "servis.imaj_guncelle.basla", name)
        asyncio.create_task(svc_update_job(name, *ref))
        return web.json_response({"ok": True})

    async def api_svc_update_state(request):
        return web.json_response(svc_jobs.get(request.match_info["name"], {"state": "idle", "out": ""}))

    # ---- konteyner guncelleme denetimi (imaj indirmeden)
    async def remote_digest(s: ClientSession, reg: str, repo: str, tag: str) -> str | None:
        url = f"https://{reg}/v2/{repo}/manifests/{tag}"
        hdr = {"Accept": ACCEPT}
        async with s.head(url, headers=hdr, allow_redirects=True) as resp:
            final = str(resp.url)
            if resp.status == 200:
                return resp.headers.get("Docker-Content-Digest")
            if resp.status != 401:
                return None
            auth = resp.headers.get("WWW-Authenticate", "")
        if not auth.lower().startswith("bearer "):
            return None
        p = dict(re.findall(r'(\w+)="([^"]*)"', auth))
        if not p.get("realm", "").startswith("https://"):
            return None
        q = {"scope": p.get("scope") or f"repository:{repo}:pull"}
        if p.get("service"):
            q["service"] = p["service"]
        async with s.get(p["realm"], params=q) as resp:
            if resp.status != 200:
                return None
            tj = await resp.json(content_type=None)
        tok = tj.get("token") or tj.get("access_token")
        if not tok:
            return None
        # yonlendirme varsa (orn. lscr.io -> ghcr.io) son adrese dogrudan sorulur; Authorization baska alan adina tasinmaz
        async with s.head(final, headers={**hdr, "Authorization": "Bearer " + tok}, allow_redirects=False) as resp:
            return resp.headers.get("Docker-Content-Digest") if resp.status == 200 else None

    async def check_containers(only: list[str] | None = None):
        if chk["running"] or not core.shutil.which("docker"):
            return
        chk["running"] = True
        try:
            ps, _ = await core.docker_state()
            names = [c.get("Names") for c in ps if c.get("Names") and (only is None or c.get("Names") in only)]
            if not names:
                return
            rc, out = await F.sh("docker", "inspect", "--format", "{{.Name}}|{{.Image}}|{{.Config.Image}}", *names, timeout=30)
            info = {}
            for ln in out.splitlines():
                n, _, rest = ln.strip().lstrip("/").partition("|")
                iid, _, ref = rest.partition("|")
                if n and iid.startswith("sha256:"):
                    info[n] = (iid, ref)
            ids = sorted({v[0] for v in info.values()})
            digs: dict[str, set] = {}
            labels: dict[str, dict] = {}
            if ids:
                rc, out = await F.sh("docker", "image", "inspect", "--format", '{{.Id}}|{{join .RepoDigests ","}}|{{json .Config.Labels}}', *ids, timeout=30)
                for ln in out.splitlines():
                    iid, rd, lab = (ln.strip().split("|", 2) + ["", ""])[:3]
                    digs[iid] = {x.rsplit("@", 1)[-1] for x in rd.split(",") if "@" in x}
                    try:
                        labels[iid] = json.loads(lab) or {}
                    except ValueError:
                        labels[iid] = {}
            refs = {n: parse_ref(ref) for n, (iid, ref) in info.items()}
            remote: dict[tuple, str | None] = {}
            sem = asyncio.Semaphore(4)

            async def fetch(key, s):
                async with sem:
                    try:
                        remote[key] = await remote_digest(s, *key)
                    except Exception:  # noqa: BLE001  (ag hatasi, zaman asimi ...)
                        remote[key] = None

            async with ClientSession(timeout=ClientTimeout(total=20)) as s:
                await asyncio.gather(*(fetch(k, s) for k in {v for v in refs.values() if v}))
            res = {}
            for n in names:
                if n not in info:
                    res[n] = {"state": "unknown", "why": "Bilgi alınamadı"}
                    continue
                iid, ref = info[n]
                key, local = refs.get(n), digs.get(iid, set())
                if not key:
                    res[n] = {"state": "unknown", "image": ref, "why": "Yerel ya da sürümü sabitlenmiş imaj"}
                elif not local:
                    res[n] = {"state": "unknown", "image": ref, "why": "Yerelde derlenmiş imaj"}
                elif not remote.get(key):
                    res[n] = {"state": "unknown", "image": ref, "why": "Kayıt defterine ulaşılamadı"}
                else:
                    res[n] = {"state": "current" if remote[key] in local else "available", "image": ref, "remote": remote[key]}
            # yeni surumu olanlar icin surum ve kaynak deposu, yeni imajin etiketlerinden (indirmeden)
            avail = {refs[n] for n in names if res[n].get("state") == "available" and res[n]["remote"] not in label_cache}

            async def labels_of(key, s):
                async with sem:
                    try:
                        lab = await RN.remote_labels(s, *key, arch=ARCH)
                    except Exception:  # noqa: BLE001
                        lab = None
                    if lab is not None:          # basarisiz okuma saklanmaz, sonraki denetimde yeniden denenir
                        label_cache[remote[key]] = lab

            if avail:
                async with ClientSession(timeout=ClientTimeout(total=20)) as s:
                    await asyncio.gather(*(labels_of(k, s) for k in avail))
            for n in names:
                if res[n].get("state") == "available":
                    old, new = labels.get(info[n][0], {}), label_cache.get(res[n]["remote"]) or {}
                    res[n].update(info_fields(old, new), image_id=info[n][0])
            if only is None:
                for d in set(label_cache) - {v.get("remote") for v in res.values()}:
                    label_cache.pop(d, None)
            if only is None:
                core.SVC_UPDATES.clear()
                chk["at"] = int(time.time())
            core.SVC_UPDATES.update(res)
            await notify_new()
        finally:
            chk["running"] = False

    def info_fields(old: dict, new: dict) -> dict:
        a, b = RN.version_of(old), RN.version_of(new)
        return {"from": a, "to": b if b != a else None, "major": RN.is_major(a, b), "repo": RN.source_repo(new) or RN.source_repo(old)}

    core.update_info_fields = info_fields     # testler icin
    core.check_containers = check_containers
    notes_file = core.DATA / "relnotes.json"

    async def api_svc_notes(request):
        name = request.match_info["name"]
        if not await core.known_container(name):
            return F.bad("Geçersiz servis.")
        v = core.SVC_UPDATES.get(name, {})
        repo, ver = v.get("repo"), v.get("to")
        if v.get("state") != "available" or not repo or not ver:
            return web.json_response({"found": False, "title": "", "body": "", "url": f"https://github.com/{repo}/releases" if repo else ""})
        cache = F.read_json(notes_file, {})
        key, now = f"{repo}@{ver}", int(time.time())
        hit = cache.get(key)
        if isinstance(hit, dict) and now - int(hit.get("at", 0)) < int(hit.get("ttl", RN.NOTES_TTL)):
            return web.json_response(hit["notes"])
        try:
            async with ClientSession(timeout=ClientTimeout(total=15)) as s:
                notes = await RN.fetch_notes(s, repo, ver)
        except Exception:  # noqa: BLE001  (ag hatasi: onbellege yazilmaz, sonra yeniden denenir)
            return web.json_response({"found": False, "title": "", "body": "", "url": f"https://github.com/{repo}/releases", "offline": True})
        if notes.get("limited"):             # GitHub sorgu siniri: saklanmaz, sinir kalkinca yeniden denenir
            return web.json_response(notes)
        cache = {k: c for k, c in cache.items() if isinstance(c, dict) and now - int(c.get("at", 0)) < int(c.get("ttl", RN.NOTES_TTL))}
        cache[key] = {"at": now, "ttl": RN.NOTES_TTL if notes.get("found") else RN.MISS_TTL, "notes": notes}
        F.write_json(notes_file, cache)
        return web.json_response(notes)

    async def notify_new():
        """Yeni bulunan konteyner guncellemelerini (her surum icin bir kez) bildirim kanalina gonderir."""
        new = [n for n, v in core.SVC_UPDATES.items() if v.get("state") == "available" and au["notified"].get(n) != v.get("remote")]
        for n, v in core.SVC_UPDATES.items():
            if v.get("state") == "available":
                au["notified"][n] = v.get("remote")
            elif v.get("state") == "current":
                au["notified"].pop(n, None)
        save_au()
        if new and hasattr(core, "notify_send"):
            await core.notify_send("Servis güncellemesi var", f"{len(new)} serviste yeni sürüm var: {', '.join(new)}. Servisler sayfasından güncelleyebilirsiniz.")

    def update_running() -> bool:
        return job["state"] == "running" or au["running"] or any(j.get("state") == "running" for j in svc_jobs.values())

    core.update_running = update_running
    # otomatik yeniden baslatma "yalnizca gerekiyorsa" kararini, bekleyen/suren otomatik guncelleme bitene kadar erteler
    core.autoupdate_pending = lambda: bool(au["pending_since"] or au["running"])

    # ---- yalnizca isaretli ve yeni surumu olan servisler, tek tek guncellenir
    async def update_containers(names: list[str]) -> tuple[list[str], list[str]]:
        ps, _ = await core.docker_state()
        running = {c.get("Names") for c in ps if c.get("State") == "running"}   # kullanicinin durdurdugu servis baslatilmaz
        ok, bad = [], []
        for n in names:
            if n not in running:
                continue
            ref = await compose_ref(n)
            if not ref:
                bad.append(n)
                continue
            (ok if await svc_update_job(n, *ref, recheck=False) else bad).append(n)
        return ok, bad

    # ---- zamanli otomatik guncelleme
    def save_au():
        try:
            tmp = au_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({k: au[k] for k in ("pending_since", "last_fire", "last_result", "last_at", "notified")}))
            tmp.replace(au_file)
        except OSError:
            pass

    def load_au():
        try:
            d = json.loads(au_file.read_text())
            au.update({k: d[k] for k in ("pending_since", "last_fire", "last_result", "last_at", "notified") if k in d})
        except (OSError, ValueError):
            pass

    def au_config() -> dict:
        c = {**AU_DEFAULTS, **(F.settings(core).get("autoupdate") or {})}
        c["days"] = sorted({int(d) for d in c["days"] if str(d).isdigit() and 0 <= int(d) <= 6})
        if not AR.valid_time(c["time"]):
            c["time"] = AU_DEFAULTS["time"]
        c["idle_minutes"] = max(1, min(120, int(c.get("idle_minutes") or 10)))
        c["containers"] = [n for n in c.get("containers") or [] if isinstance(n, str) and core.CONTAINER_RE.match(n)]
        return c

    async def run_auto(cfg: dict):
        au["running"] = True
        parts = []
        try:
            core.audit_sys("otomatik_guncelleme.basla", f"apt={'evet' if cfg['apt'] else 'hayır'} servis={len(cfg['containers'])}")
            if cfg["apt"] and core.shutil.which("apt-get"):
                if job["state"] == "running":
                    parts.append("Sistem paketleri: başka bir işlem sürdüğü için atlandı")
                else:
                    await run_job("upgrade")
                    parts.append("Sistem paketleri: " + ("güncellendi" if job["state"] == "done" else "HATA (Güncellemeler sayfasındaki günlüğe bakın)"))
            if cfg["containers"]:
                await check_containers()
                want = [n for n in cfg["containers"] if core.SVC_UPDATES.get(n, {}).get("state") == "available"]
                if want:
                    ok, bad = await update_containers(want)
                    if ok:
                        parts.append("Güncellenen servisler: " + ", ".join(ok))
                    if bad:
                        parts.append("HATA veren servisler: " + ", ".join(bad))
                    await check_containers()
                else:
                    parts.append("Seçili servislerde yeni sürüm yok")
            if AR.REBOOT_FLAG.exists():
                parts.append("Sunucunun yeniden başlatılması gerekiyor")
        finally:
            au["running"] = False
            au["last_result"] = "; ".join(parts) or "Yapılacak bir şey yoktu"
            au["last_at"] = int(time.time())
            save_au()
            core.audit_sys("otomatik_guncelleme.bitti", au["last_result"][:300])
        if hasattr(core, "notify_send"):
            await core.notify_send("Otomatik güncelleme tamamlandı", au["last_result"])

    async def au_tick():
        cfg = au_config()
        now = dt.datetime.now()
        if not cfg["enabled"] or not (cfg["apt"] or cfg["containers"]):
            if au["pending_since"]:
                au.update(pending_since=0, idle_since=0.0)
                save_au()
            au["reasons"] = []
            return
        h, m = AR.hhmm(cfg["time"])
        due = now.replace(hour=h, minute=m, second=0, microsecond=0)
        today = now.strftime("%Y-%m-%d")
        if now.weekday() in cfg["days"] and now >= due and au["last_fire"] != today and not au["pending_since"]:
            au.update(last_fire=today, pending_since=int(time.time()), idle_since=0.0)
            save_au()
            core.audit_sys("otomatik_guncelleme.bekliyor", f"zaman geldi ({cfg['time']}); sunucu boşalınca güncellenecek")
        if not au["pending_since"] or au["running"]:
            return
        reasons = list(await core.busy_reasons()) if hasattr(core, "busy_reasons") else []
        if AR.SCHEDULED.exists():
            reasons.append("Kapatma / yeniden başlatma zamanlanmış")
        if update_running() and not reasons:
            reasons.append("Başka bir güncelleme sürüyor")
        au["reasons"] = reasons
        if reasons:
            au["idle_since"] = 0.0
            return
        if not au["idle_since"]:
            au["idle_since"] = time.time()
        if time.time() - au["idle_since"] >= cfg["idle_minutes"] * 60:
            au.update(pending_since=0, idle_since=0.0, reasons=[])
            save_au()
            await run_auto(cfg)

    async def refresh_apt():
        """Arka planda `apt-get update`: bekleyen paket listesi tazelenir. Son islem gunlugune (update.log) dokunmaz,
        boylece gece hata veren bir guncellemenin gunlugu kaybolmaz. Kilit icin job 'running' gosterilir."""
        prev = dict(job)
        job.update(state="running", kind="check")
        try:
            await F.sh(*ENV, "apt-get", "update", "-q", sudo=True, timeout=600, mut=True)
        finally:
            job.update(prev)

    async def runner(app_):
        load_au()

        async def checker():
            await asyncio.sleep(120)
            while True:
                try:
                    if job["state"] != "running" and core.shutil.which("apt-get") and time.time() - chk["apt_at"] > CHECK_EVERY:
                        chk["apt_at"] = time.time()
                        await refresh_apt()
                    if time.time() - chk["at"] > CHECK_EVERY:
                        await check_containers()
                except Exception as e:  # noqa: BLE001
                    core.audit_sys("guncelleme_denetimi.hata", type(e).__name__)
                await asyncio.sleep(600)

        async def scheduler():
            await asyncio.sleep(60)
            while True:
                try:
                    await au_tick()
                except Exception as e:  # noqa: BLE001
                    au["running"] = False
                    core.audit_sys("otomatik_guncelleme.hata", type(e).__name__)
                await asyncio.sleep(TICK)

        tasks = [asyncio.create_task(checker()), asyncio.create_task(scheduler())]
        yield
        for t in tasks:
            t.cancel()

    app.cleanup_ctx.append(runner)
    core.autoupdate_tick = au_tick                # testler icin

    async def api_svc_updates(request):
        return web.json_response({"checked_at": chk["at"], "checking": chk["running"], "items": core.SVC_UPDATES})

    async def api_svc_updates_check(request):
        if chk["running"]:
            return F.bad("Denetim zaten sürüyor.", 409)
        core.audit(request, "servis.guncelleme_denetle")
        asyncio.create_task(check_containers())
        return web.json_response({"ok": True})

    async def api_au_get(request):
        cfg = au_config()
        ps, _ = await core.docker_state()
        comp = sorted(c.get("Names") for c in ps if "com.docker.compose.project.working_dir=" in (c.get("Labels") or ""))
        return web.json_response({**cfg, "next": AR.next_run(cfg, dt.datetime.now()), "pending_since": au["pending_since"],
                                  "running": au["running"], "reasons": au["reasons"], "last_result": au["last_result"], "last_at": au["last_at"],
                                  "idle_for": int(time.time() - au["idle_since"]) if au["idle_since"] else 0,
                                  "compose": comp, "updates": {n: v.get("state") for n, v in core.SVC_UPDATES.items()},
                                  "has_apt": bool(core.shutil.which("apt-get"))})

    async def api_au_set(request):
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        if b.get("cancel"):
            au.update(pending_since=0, idle_since=0.0, reasons=[])
            save_au()
            core.audit(request, "otomatik_guncelleme.bekleyen_iptal")
            return web.json_response({"ok": True})
        days = b.get("days", [])
        if not isinstance(days, list) or not all(isinstance(d, int) and 0 <= d <= 6 for d in days):
            return F.bad("Günler 0-6 arasında olmalı.")
        if not AR.valid_time(b.get("time", "")):
            return F.bad("Saat SS:DD biçiminde olmalı (örn. 03:00).")
        try:
            idle = int(b.get("idle_minutes", 10))
        except (TypeError, ValueError):
            return F.bad("Boşta kalma süresi sayı olmalı.")
        if not 1 <= idle <= 120:
            return F.bad("Boşta kalma süresi 1-120 dakika olmalı.")
        cons = b.get("containers", [])
        if not isinstance(cons, list) or not all(isinstance(n, str) and core.CONTAINER_RE.match(n) for n in cons):
            return F.bad("Geçersiz servis listesi.")
        enabled, apt = bool(b.get("enabled")), bool(b.get("apt"))
        if enabled and not days:
            return F.bad("En az bir gün seçin.")
        if enabled and not apt and not cons:
            return F.bad("Sistem paketlerini ya da en az bir servisi seçin.")
        s = F.settings(core)
        s["autoupdate"] = {"enabled": enabled, "days": sorted(set(days)), "time": b["time"], "idle_minutes": idle, "apt": apt, "containers": sorted(set(cons))}
        F.save_settings(core, s)
        h, m = AR.hhmm(b["time"])
        now = dt.datetime.now()
        au.update(pending_since=0, idle_since=0.0, reasons=[],
                  last_fire=now.strftime("%Y-%m-%d") if now >= now.replace(hour=h, minute=m, second=0, microsecond=0) else "")
        save_au()
        core.audit(request, "otomatik_guncelleme.ayar", f"{'açık' if enabled else 'kapalı'} {b['time']} günler={sorted(set(days))} apt={apt} servisler={sorted(set(cons))}")
        return web.json_response({"ok": True})

    r.add_get("/api/svcupdates", api_svc_updates)
    r.add_post("/api/svcupdates/check", api_svc_updates_check)
    r.add_get("/api/autoupdate", api_au_get)
    r.add_post("/api/autoupdate", api_au_set)
    r.add_get("/api/updates", api_updates)
    r.add_post("/api/updates/check", api_check)
    r.add_post("/api/updates/upgrade", api_upgrade)
    r.add_post("/api/svcupdate/{name}", api_svc_update)
    r.add_get("/api/svcupdate/{name}", api_svc_update_state)
    r.add_get("/api/svcupdate/{name}/notes", api_svc_notes)
