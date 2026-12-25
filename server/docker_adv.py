"""NextLoom - Gelismis Docker ozellikleri: konteyner kabugu (exec), ozel Compose sihirbazi, volume gezgini, imaj geri alma (rollback) ve yerel alan adlari."""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import shutil
import signal
import struct
import tempfile
import time
from pathlib import Path

try:
    import fcntl
    import pty
    import termios
except ImportError:  # Windows test ortaminda yok
    fcntl = pty = termios = None  # type: ignore[assignment]

try:
    from aiohttp import WSMsgType, web
except ImportError:
    WSMsgType = web = None  # type: ignore[assignment]

_APP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,28}$")
_VOL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_DOMAIN_RE = re.compile(r"^(?=.{3,120}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")
_DOM_MARK = "nextloom-domain"


def validate_custom_app(
    app_id: str,
    name: str,
    yaml_txt: str,
    expose_https: bool,
    target_port: int | None,
    builtin_ids: set[str],
) -> tuple[str | None, dict]:
    aid = str(app_id or "").strip().lower()
    nm = str(name or "").strip()[:40]
    if not _APP_ID_RE.match(aid):
        return "Uygulama kimliği 2–29 karakter olmalı; yalnızca küçük harf, rakam ve tire (-) içermeli.", {}
    if aid in builtin_ids or aid.startswith("custom-"):
        return "Bu kimlik yerleşik bir uygulamayla çakışıyor.", {}
    if not nm:
        return "Uygulama adı gerekli.", {}
    if not isinstance(yaml_txt, str) or not yaml_txt.strip() or len(yaml_txt) > 65536 or "\x00" in yaml_txt:
        return "Compose YAML geçersiz veya 64 KB sınırını aşıyor.", {}
    if "services:" not in yaml_txt:
        return "Compose YAML içinde 'services:' bölümü bulunamadı.", {}
    tport = None
    if expose_https:
        if target_port is not None:
            try:
                tport = int(target_port)
            except (TypeError, ValueError):
                return "Hedef yerel port geçersiz.", {}
            if not 1 <= tport <= 65535:
                return "Hedef yerel port 1–65535 arasında olmalı.", {}
    return None, {"id": aid, "name": nm, "yaml": yaml_txt, "expose_https": bool(expose_https), "target_port": tport}


def validate_volume_name(name: str) -> bool:
    return bool(_VOL_NAME_RE.match(str(name or "")))


def parse_docker_volumes(vol_ls_json_lines: str, df_v_json_lines: str, ps_mounts_json_lines: str) -> list[dict]:
    """Combine docker volume ls, docker system df -v, and container mounts."""
    vols: dict[str, dict] = {}
    for ln in (vol_ls_json_lines or "").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            v = json.loads(ln)
        except ValueError:
            continue
        name = str(v.get("Name") or "")
        if not name:
            continue
        vols[name] = {
            "name": name,
            "driver": str(v.get("Driver") or "local"),
            "mountpoint": str(v.get("Mountpoint") or ""),
            "size": "",
            "links": 0,
            "used_by": [],
        }

    # docker system df -v --format json -> may output {"Volumes":[...]} or one object per line
    if df_v_json_lines:
        for ln in df_v_json_lines.splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except ValueError:
                continue
            items = obj.get("Volumes") if isinstance(obj, dict) and "Volumes" in obj else ([obj] if isinstance(obj, dict) else [])
            for it in items or []:
                if not isinstance(it, dict):
                    continue
                vn = str(it.get("Name") or "")
                if vn in vols:
                    vols[vn]["size"] = str(it.get("Size") or "")
                    try:
                        vols[vn]["links"] = int(it.get("Links") or 0)
                    except (TypeError, ValueError):
                        pass

    for ln in (ps_mounts_json_lines or "").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            c = json.loads(ln)
        except ValueError:
            continue
        cname = str(c.get("Name") or "").lstrip("/")
        for m in c.get("Mounts") or []:
            if m.get("Type") == "volume":
                vn = str(m.get("Name") or "")
                if vn in vols and cname and cname not in vols[vn]["used_by"]:
                    vols[vn]["used_by"].append(cname)

    out = list(vols.values())
    for v in out:
        v["used_by"].sort()
    out.sort(key=lambda x: (bool(x["used_by"]), x["name"]))
    return out


def validate_domain_entry(domain: str, target_port: int) -> tuple[str | None, dict]:
    dom = str(domain or "").strip().lower().rstrip(".")
    if not _DOMAIN_RE.match(dom):
        return "Geçersiz yerel alan adı (örn. jellyfin.ev veya medya.local).", {}
    try:
        port = int(target_port)
    except (TypeError, ValueError):
        return "Port geçersiz.", {}
    if isinstance(target_port, bool) or not 1 <= port <= 65535:
        return "Port 1–65535 arasında olmalı.", {}
    return None, {"domain": dom, "port": port}


def caddy_domain_block(dom_id: str, domain: str, target_port: int) -> str:
    return (
        f"# BEGIN {_DOM_MARK} {dom_id}\n"
        f"{domain} {{\n"
        f"\ttls internal {{\n\t\tprotocols tls1.2 tls1.3\n\t}}\n"
        f"\treverse_proxy 127.0.0.1:{target_port}\n"
        f"\theader {{\n\t\tStrict-Transport-Security \"max-age=31536000\"\n\t\t-Server\n\t}}\n"
        f"}}\n"
        f"# END {_DOM_MARK} {dom_id}\n"
    )


def strip_domain_block(text: str, dom_id: str) -> str:
    return re.sub(rf"\n?# BEGIN {_DOM_MARK} {re.escape(dom_id)}\n.*?# END {_DOM_MARK} {re.escape(dom_id)}\n", "\n", text, flags=re.S)


def register(app, core) -> None:
    import catalog as C
    import features as F
    import incoming as IN
    import projects as P

    r = app.router
    custom_file: Path = core.DATA / "custom_apps.json"
    rollback_file: Path = core.DATA / "rollback.json"
    domains_file: Path = core.DATA / "domains.json"
    avahi_procs: dict[str, asyncio.subprocess.Process] = {}

    def _load_json(p: Path, default):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default

    def _save_json(p: Path, data) -> None:
        core.DATA.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(p)

    # ---- Rollback snapshot hook for updates.py
    async def record_rollback_snapshot(name: str) -> None:
        rc, out = await F.sh("docker", "inspect", "-f", "{{.Image}}|{{.Config.Image}}", name, timeout=10)
        if rc != 0:
            return
        iid, _, ref = out.strip().partition("|")
        if not iid or not ref:
            return
        db = _load_json(rollback_file, {})
        db[name] = {"prev_id": iid, "prev_ref": ref, "at": int(time.time())}
        _save_json(rollback_file, db)

    core.record_rollback_snapshot = record_rollback_snapshot

    async def api_rollback_list(request):
        db = _load_json(rollback_file, {})
        out = {}
        for name, rec in db.items():
            rc, _ = await F.sh("docker", "image", "inspect", rec.get("prev_id", ""), timeout=5)
            out[name] = {**rec, "available": rc == 0 or F.DRYRUN}
        return web.json_response({"items": out})

    async def api_rollback_run(request):
        name = request.match_info["name"]
        if not await core.known_container(name):
            return F.bad("Geçersiz servis.", 404)
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        db = _load_json(rollback_file, {})
        rec = db.get(name)
        if not rec:
            return F.bad("Bu servis için geri alma kaydı yok.", 404)
        prev_id, prev_ref = rec.get("prev_id", ""), rec.get("prev_ref", "")
        rc_i, _ = await F.sh("docker", "image", "inspect", prev_id, timeout=8)
        if rc_i != 0 and not F.DRYRUN:
            return F.bad("Önceki imaj yerel önbellekten temizlenmiş; geri alınamıyor.", 404)
        rc_t, out_t = await F.sh("docker", "tag", prev_id, prev_ref, timeout=15, mut=True)
        if rc_t != 0:
            return F.bad("İmaj etiketlenemedi: " + out_t.strip()[-200:], 500)

        # Compose bilgisi varsa compose ile yeniden olustur
        keys = ("project", "project.working_dir", "project.config_files", "service")
        fmt = "\x1f".join('{{index .Config.Labels "com.docker.compose.%s"}}' % k for k in keys)
        rc_m, out_m = await F.sh("docker", "inspect", "-f", fmt, name, timeout=10)
        vals = out_m.strip().split("\x1f") if rc_m == 0 else []
        if len(vals) != 4 or not all(v and v != "<no value>" for v in vals):
            return F.bad("Bu konteyner Docker Compose ile yönetilmiyor.", 400)
        proj, wd, files, svc = vals
        base = ["docker", "compose", "-p", proj, "--project-directory", wd]
        for f in (x.strip() for x in files.split(",") if x.strip()):
            if Path(f).exists():
                base += ["-f", f]
        rc_u, out_u = await F.sh(*base, "up", "-d", "--no-deps", "--pull", "never", svc, timeout=300, mut=True)
        if rc_u != 0 and "unknown flag" in out_u.lower():
            rc_u, out_u = await F.sh(*base, "up", "-d", "--no-deps", svc, timeout=300, mut=True)
        core._cache["ps"] = (0.0, core._cache["ps"][1])
        core.audit(request, "servis.geri_al", f"{name} -> {prev_ref}")
        if rc_u != 0:
            return F.bad("Geri alma başarısız: " + out_u.strip()[-200:], 500)
        return web.json_response({"ok": True})

    # ---- Tek tikla konteyner kabugu (/ws/exec/{name})
    async def ws_exec(request):
        if pty is None:
            raise web.HTTPNotImplemented(text="POSIX PTY gerekli.")
        name = request.match_info["name"]
        if not await core.known_container(name):
            raise web.HTTPNotFound()
        ps, _ = await core.docker_state()
        st = next((c.get("State") for c in ps if c.get("Names") == name), None)
        if st != "running":
            raise web.HTTPConflict(text="Konteyner çalışmıyor.")
        core.audit(request, "servis.kabuk", name)

        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        pid, fd = pty.fork()
        if pid == 0:
            os.environ.update(TERM="xterm-256color")
            os.execvp("docker", ["docker", "exec", "-it", name, "/bin/sh", "-c", "command -v bash >/dev/null 2>&1 && exec bash || exec sh"])
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue()

        def on_read():
            try:
                data = os.read(fd, 65536)
            except OSError:
                data = b""
            q.put_nowait(data)
            if not data:
                loop.remove_reader(fd)

        loop.add_reader(fd, on_read)

        async def pump():
            while True:
                data = await q.get()
                if not data:
                    await ws.close()
                    return
                await ws.send_bytes(data)

        task = asyncio.create_task(pump())
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    os.write(fd, msg.data)
                elif msg.type == WSMsgType.TEXT:
                    try:
                        r_sz = json.loads(msg.data).get("resize")
                        if r_sz:
                            fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", int(r_sz[1]), int(r_sz[0]), 0, 0))
                    except Exception:
                        pass
        finally:
            task.cancel()
            try:
                loop.remove_reader(fd)
            except Exception:
                pass
            try:
                os.kill(pid, signal.SIGHUP)
            except ProcessLookupError:
                pass
            try:
                os.close(fd)
            except OSError:
                pass
            await loop.run_in_executor(None, lambda: os.waitpid(pid, 0))
        return ws

    # ---- Docker Volume Gezgini
    async def api_volumes(request):
        rc1, out1 = await F.sh("docker", "volume", "ls", "--format", "json", timeout=10)
        rc2, out2 = await F.sh("docker", "system", "df", "-v", "--format", "json", timeout=20)
        rc3, out3 = await F.sh("docker", "ps", "-a", "-q", timeout=8)
        ps_insp = ""
        if rc3 == 0 and out3.strip():
            ids = out3.strip().splitlines()[:100]
            _, ps_insp = await F.sh("docker", "inspect", "--format", "{{json .}}", *ids, timeout=15)
        vols = parse_docker_volumes(out1 if rc1 == 0 else "", out2 if rc2 == 0 else "", ps_insp)
        return web.json_response({"volumes": vols})

    async def api_volume_delete(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        vname = str(b.get("name", "")).strip()
        if not validate_volume_name(vname):
            return F.bad("Geçersiz volume adı.")
        await F.reauth(core, request, str(b.get("password", "")))
        rc_c, out_c = await F.sh("docker", "ps", "-a", "--filter", f"volume={vname}", "--format", "{{.Names}}", timeout=8)
        if rc_c == 0 and out_c.strip():
            return F.bad(f"Bu volume şu konteynerlere bağlı: {', '.join(out_c.splitlines())}. Önce konteyneri kaldırın.", 409)
        rc, out = await F.sh("docker", "volume", "rm", vname, timeout=30, mut=True)
        if rc != 0:
            return F.bad(out.strip()[-200:] or "Volume silinemedi.", 400)
        core.audit(request, "docker.volume_sil", vname)
        return web.json_response({"ok": True})

    # ---- Ozel Compose Uygulamalari
    def register_custom_services():
        for aid, rec in _load_json(custom_file, {}).items():
            if rec.get("pubport"):
                core.SERVICES.setdefault(f"hlapp-custom-{aid}", {
                    "label": rec.get("name", aid),
                    "desc": "Özel Compose uygulaması",
                    "port": rec["pubport"],
                    "critical": None,
                })

    register_custom_services()

    async def api_custom_list(request):
        from advparse import extract_container_version
        ps, _ = await core.docker_state()
        apps = []
        for a in _load_json(custom_file, {}).values():
            item = dict(a)
            proj = f"hlapp-custom-{a.get('id', '')}"
            c = next((x for x in ps if x.get("Names") == proj or f"com.docker.compose.project={proj}" in (x.get("Labels") or "")), None)
            if c:
                item["version"] = extract_container_version(c)
            item["running"] = bool(c and c.get("State") == "running")
            apps.append(item)
        return web.json_response({"apps": apps})

    async def publish(aid: str, pub: int, host: int) -> None:
        key = f"custom-{aid}"
        ip = await C.lan_ip()
        await C.caddy_apply(C.strip_block(C.CADDYFILE.read_text(), key).rstrip("\n") + "\n\n" + C.caddy_block(key, ip, pub, host))
        for src in await C.lan_sources():
            await F.sh("ufw", "allow", "from", src, "to", "any", "port", str(pub), "proto", "tcp", "comment", f"NextLoom Custom {aid}", sudo=True, mut=True)

    # ---- Zip ile yuklenen kendi projeleri (ozel uygulama kaydi + "project": true)
    # kurulum arka planda calisir: yayinlarken Caddy yeniden baslar, panel istegi de Caddy uzerinden geldigi icin yanit donemez
    job = {"state": "idle", "step": "", "id": "", "name": ""}
    job_task: list[asyncio.Task] = []
    core.PROJECT_JOB = job   # svcports: proje kurulurken port degistirilmesin

    async def read_upload(request, tmp: Path) -> tuple[dict, Path | None]:
        """Cok parcali form. Parola dosyadan ONCE gelmeli: yanlis parolada hicbir sey diske yazilmaz."""
        fields, archive, authed = {}, None, False
        async for part in await request.multipart():
            if part.name != "file":
                fields[part.name] = (await part.read_chunk(4096)).decode(errors="replace")
                continue
            await F.reauth(core, request, fields.get("password", ""))
            authed, archive, size = True, tmp / "proje.zip", 0
            with open(archive, "wb") as out:
                while chunk := await part.read_chunk(1 << 20):
                    size += len(chunk)
                    if size > P.MAX_ZIP:
                        raise ValueError("Zip 500 MB'tan büyük. node_modules gibi klasörleri çıkarıp yeniden sıkıştırın.")
                    out.write(chunk)
        if not authed:
            await F.reauth(core, request, fields.get("password", ""))
        return fields, archive

    async def running(name: str) -> bool:
        await asyncio.sleep(P.SETTLE)
        rc, out = await F.sh("docker", "inspect", "-f", "{{.State.Running}} {{.RestartCount}}", name, timeout=15)
        return rc == 0 and out.split() == ["true", "0"]

    async def deploy(aid: str, archive: Path, port_given: str, rec: dict | None) -> dict:
        """Derler ve baslatir; olmazsa guncellemede eski surume doner, ilk kurulumda iz birakmaz. Hata: ValueError."""
        key = f"custom-{aid}"
        d, src = C.APPS_DIR / key, F.EV / "sources" / key
        new, old, image = src.with_name(key + ".yeni"), src.with_name(key + ".onceki"), f"nextloom-{key}"
        src.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.get_running_loop().run_in_executor(None, P.unpack, archive, new)
        try:
            dockerfile = (new / "Dockerfile").read_text(encoding="utf-8", errors="replace")
            try:
                port = P.pick_port(dockerfile, port_given)
            except ValueError:
                if port_given or not rec:
                    raise
                port = rec["port"]
            rc, out = await F.sh("docker", "build", "-t", f"{image}:new", str(new), timeout=1800, mut=True)
            if rc != 0:
                raise ValueError("Derleme başarısız. Son satırlar:\n" + out.strip()[-700:])
        except ValueError:
            shutil.rmtree(new, ignore_errors=True)
            raise

        cf = d / "docker-compose.yml"
        old_compose = cf.read_text(encoding="utf-8") if rec and cf.exists() else None
        had_data = d.exists()
        d.mkdir(parents=True, exist_ok=True)
        (d / "data").mkdir(exist_ok=True)
        (d / ".env").touch()
        if rec:
            await F.sh("docker", "tag", f"{image}:latest", f"{image}:previous", timeout=30, mut=True)
        await F.sh("docker", "tag", f"{image}:new", f"{image}:latest", timeout=30, mut=True)
        shutil.rmtree(old, ignore_errors=True)
        if src.exists():
            src.rename(old)
        new.rename(src)
        job["step"] = "Konteyner başlatılıyor..."
        host = rec["hostport"] if rec else await new_port(C.FIRST_HOST + 200, "hostport")
        cf.write_text(P.compose(key, src, host, port), encoding="utf-8")
        compose = ["docker", "compose", "-p", f"hlapp-{key}", "-f", str(cf)]
        rc, out = await F.sh(*compose, "up", "-d", "--force-recreate", timeout=300, mut=True)
        error = None
        if rc != 0:
            error = "Konteyner başlatılamadı: " + out.strip()[-500:]
        elif not await running(f"hlapp-{key}"):
            _, log = await F.sh("docker", "logs", "--tail", "15", f"hlapp-{key}", timeout=20)
            error = "Uygulama açılır açılmaz kapandı. Son satırları:\n" + log.strip()[-700:]
        pub = rec["pubport"] if rec else None
        if not error and not rec and C.CADDYFILE.exists():
            job["step"] = "HTTPS erişimi hazırlanıyor (bağlantı birkaç saniye kopabilir)..."
            pub = await new_port(C.FIRST_PUBLIC + 200, "pubport")
            try:
                await publish(aid, pub, host)
            except Exception as e:  # noqa: BLE001
                error = str(e)[:240]
        if not error:
            return {"hostport": host, "pubport": pub, "port": port, "dir": str(d)}

        if rec and old.exists():
            shutil.rmtree(src, ignore_errors=True)
            old.rename(src)
            await F.sh("docker", "tag", f"{image}:previous", f"{image}:latest", timeout=30, mut=True)
            cf.write_text(old_compose, encoding="utf-8")
            await F.sh(*compose, "up", "-d", "--force-recreate", timeout=300, mut=True)
            raise ValueError("Yeni sürüm çalışmadı; eski sürüm geri yüklendi. " + error)
        await F.sh(*compose, "down", timeout=120, mut=True)
        shutil.rmtree(src, ignore_errors=True)
        if not had_data:
            await F.sh("rm", "-rf", str(d), sudo=True, mut=True)
        raise ValueError(error)

    async def new_port(start: int, field: str) -> int:
        used = {v[field] for v in C.load_state(core).values()} | {v.get(field) for v in _load_json(custom_file, {}).values()}
        return C.free_port(start, used, await C.listening_ports())

    async def run_job(new_id: str, name: str, rec: dict | None, archive: Path, port_given: str, tmp: Path, ip: str, incoming: bool = False):
        try:
            result = await deploy(new_id, archive, port_given, rec)
            customs = _load_json(custom_file, {})
            customs[new_id] = {**(rec or {"id": new_id, "name": name, "created": int(time.time())}), **result,
                               "project": True, "updated": int(time.time())}
            _save_json(custom_file, customs)
            register_custom_services()
            core._cache["ps"] = (0.0, core._cache["ps"][1])
            if incoming:   # yalnizca basarida: kurulamayan proje listede kalir, yeniden denenebilir
                IN.drop(IN.INBOX, new_id)
            job.update(state="done", step="Hazır")
            core.audit_sys("katalog.proje_guncelle" if rec else "katalog.proje_kur", f"{new_id} ({ip})")
        except Exception as e:  # noqa: BLE001
            job.update(state="error", step=str(e)[:900])
            core.audit_sys("katalog.proje_hata", f"{new_id}: {str(e)[:120]}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    async def project_request(request, aid: str | None):
        """aid None: yeni proje; degilse var olanin yeni surumu. Dogrulayip isi baslatir."""
        tmp = Path(tempfile.mkdtemp(prefix="nextloom-proje-"))
        started = False
        try:
            fields, archive = await read_upload(request, tmp)
            if archive is None:
                return F.bad("Zip dosyası seçilmedi.")
            if job["state"] == "running":
                return F.bad("Başka bir proje kuruluyor; bitmesini bekleyin.", 409)
            customs = _load_json(custom_file, {})
            if aid is None:
                name = fields.get("name", "").strip()[:40]
                new_id = P.slug(name)
                if not new_id:
                    return F.bad("Uygulamaya en az iki harfli bir ad verin.")
                if new_id in C.BY_ID or new_id in customs:
                    return F.bad("Bu adla bir uygulama zaten var.", 409)
                rec = None
            else:
                new_id, rec = aid, customs.get(aid)
                if not rec or not rec.get("project"):
                    return F.bad("Proje bulunamadı.", 404)
                name = rec["name"]
            job.update(state="running", step="Zip açılıyor ve derleniyor...", id=new_id, name=name)
            job_task[:] = [asyncio.create_task(run_job(new_id, name, rec, archive, fields.get("port", "").strip(), tmp, core.client_ip(request)))]
            started = True
            return web.json_response({"ok": True, **job})
        except ValueError as e:
            return F.bad(str(e))
        finally:
            if not started:
                shutil.rmtree(tmp, ignore_errors=True)

    async def api_project_status(request):
        return web.json_response(job)

    async def api_project_add(request):
        return await project_request(request, None)

    async def api_project_update(request):
        return await project_request(request, request.match_info["id"])

    # ---- Kurulum sihirbazinin gonderdigi projeler
    async def incoming_entry(request) -> dict | None:
        try:
            b = await request.json()
        except Exception:
            b = {}
        await F.reauth(core, request, str(b.get("password", "") if isinstance(b, dict) else ""))
        return next((p for p in IN.pending(IN.INBOX) if p["id"] == request.match_info["id"]), None)

    async def api_incoming_list(request):
        return web.json_response({"projects": IN.pending(IN.INBOX)})

    async def api_incoming_install(request):
        p = await incoming_entry(request)
        if not p:
            return F.bad("Proje bulunamadı.", 404)
        if job["state"] == "running":
            return F.bad("Başka bir proje kuruluyor; bitmesini bekleyin.", 409)
        aid = p["id"]
        if aid in C.BY_ID or aid in _load_json(custom_file, {}):
            return F.bad("Bu adla bir uygulama zaten var.", 409)
        tmp = Path(tempfile.mkdtemp(prefix="nextloom-proje-"))
        job.update(state="running", step="Zip açılıyor ve derleniyor...", id=aid, name=p["name"])
        try:
            archive = tmp / "proje.zip"   # kopya: is bitince gecici klasor silinir, gonderilen dosya kalir
            await asyncio.get_running_loop().run_in_executor(None, shutil.copyfile, IN.INBOX / f"{aid}.zip", archive)
        except OSError as e:
            shutil.rmtree(tmp, ignore_errors=True)
            job.update(state="error", step=str(e)[:200])
            return F.bad("Proje dosyası kopyalanamadı: " + str(e)[:200], 500)
        job_task[:] = [asyncio.create_task(run_job(aid, p["name"], None, archive, str(p.get("port") or ""), tmp, core.client_ip(request), True))]
        return web.json_response({"ok": True, **job})

    async def api_incoming_delete(request):
        p = await incoming_entry(request)
        if not p:
            return F.bad("Proje bulunamadı.", 404)
        if job["state"] == "running" and job["id"] == p["id"]:
            return F.bad("Bu proje şu an kuruluyor; bitmesini bekleyin.", 409)
        IN.drop(IN.INBOX, p["id"])
        core.audit(request, "katalog.gelen_sil", p["id"])
        return web.json_response({"ok": True})

    async def api_custom_add(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        err, parsed = validate_custom_app(
            b.get("id", ""),
            b.get("name", ""),
            b.get("compose_yaml", ""),
            bool(b.get("expose_https")),
            b.get("target_port"),
            set(C.BY_ID.keys()),
        )
        if err:
            return F.bad(err)
        await F.reauth(core, request, str(b.get("password", "")))

        aid = parsed["id"]
        customs = _load_json(custom_file, {})
        if aid in customs:
            return F.bad("Bu kimlikle bir özel uygulama zaten kurulu.", 409)

        d = C.APPS_DIR / f"custom-{aid}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "data").mkdir(exist_ok=True)

        listen = await C.listening_ports()
        used_pub = {v["pubport"] for v in C.load_state(core).values()} | {v.get("pubport") for v in customs.values() if v.get("pubport")}
        used_host = {v["hostport"] for v in C.load_state(core).values()} | {v.get("hostport") for v in customs.values() if v.get("hostport")}

        host = parsed["target_port"] or C.free_port(C.FIRST_HOST + 200, used_host, listen)
        yaml_final = parsed["yaml"].replace("@HOSTPORT@", str(host)).replace("@DATA@", str(d / "data"))
        cf = d / "docker-compose.yml"
        cf.write_text(yaml_final, encoding="utf-8")

        proj = f"hlapp-custom-{aid}"
        rc_v, out_v = await F.sh("docker", "compose", "-p", proj, "-f", str(cf), "config", "-q", timeout=20)
        if rc_v != 0 and not F.DRYRUN:
            shutil.rmtree(d, ignore_errors=True)
            return F.bad("Compose YAML doğrulanamadı: " + out_v.strip()[-240:], 400)

        rc_u, out_u = await F.sh("docker", "compose", "-p", proj, "-f", str(cf), "up", "-d", timeout=900, mut=True)
        if rc_u != 0:
            return F.bad("Konteyner başlatılamadı: " + out_u.strip()[-240:], 500)

        pub = None
        if parsed["expose_https"] and C.CADDYFILE.exists():
            pub = C.free_port(C.FIRST_PUBLIC + 200, used_pub, listen)
            try:
                await publish(aid, pub, host)
            except Exception as e:  # noqa: BLE001
                return F.bad(str(e)[:240], 500)

        customs[aid] = {
            "id": aid,
            "name": parsed["name"],
            "dir": str(d),
            "pubport": pub,
            "hostport": host,
            "created": int(time.time()),
        }
        _save_json(custom_file, customs)
        register_custom_services()
        core._cache["ps"] = (0.0, core._cache["ps"][1])
        core.audit(request, "katalog.ozel_kur", f"{aid} port={pub or '-'}")
        return web.json_response({"ok": True, "app": customs[aid]})

    async def api_custom_remove(request):
        aid = request.match_info["id"]
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        customs = _load_json(custom_file, {})
        rec = customs.get(aid)
        if not rec:
            return F.bad("Özel uygulama bulunamadı.", 404)
        wipe = bool(b.get("wipe"))
        d = Path(rec["dir"])
        cf = d / "docker-compose.yml"
        if cf.exists():
            args = ["docker", "compose", "-p", f"hlapp-custom-{aid}", "-f", str(cf), "down"] + (["-v"] if wipe else [])
            await F.sh(*args, timeout=120, mut=True)
        key = f"custom-{aid}"
        if C.CADDYFILE.exists() and f"BEGIN {C.MARK} {key}" in C.CADDYFILE.read_text():
            await C.caddy_apply(C.strip_block(C.CADDYFILE.read_text(), key).rstrip("\n") + "\n")
        if rec.get("pubport"):
            for src in await C.lan_sources():
                await F.sh("ufw", "delete", "allow", "from", src, "to", "any", "port", str(rec["pubport"]), "proto", "tcp", sudo=True, mut=True)
        if wipe and d.exists():
            await F.sh("rm", "-rf", str(d), sudo=True, mut=True)
        if rec.get("project"):
            image = f"nextloom-custom-{aid}"
            await F.sh("docker", "image", "rm", f"{image}:latest", f"{image}:previous", f"{image}:new", timeout=60, mut=True)
            if wipe:
                for suffix in ("", ".onceki", ".yeni"):
                    shutil.rmtree(F.EV / "sources" / f"custom-{aid}{suffix}", ignore_errors=True)
        customs.pop(aid, None)
        _save_json(custom_file, customs)
        core.SERVICES.pop(f"hlapp-custom-{aid}", None)
        core._cache["ps"] = (0.0, core._cache["ps"][1])
        core.audit(request, "katalog.ozel_kaldir", f"{aid} sil={wipe}")
        return web.json_response({"ok": True})

    # ---- Yerel Alan Adlari (Caddy + Avahi .local mDNS)
    async def _sync_avahi_for_domains() -> None:
        doms = _load_json(domains_file, [])
        wanted = {d["domain"] for d in doms if d.get("domain", "").endswith(".local")}
        for k in list(avahi_procs):
            if k not in wanted:
                p = avahi_procs.pop(k)
                try:
                    p.terminate()
                except ProcessLookupError:
                    pass
        if not wanted or not shutil.which("avahi-publish") or F.DRYRUN:
            return
        ip = await C.lan_ip()
        for dom in wanted:
            p = avahi_procs.get(dom)
            if p is None or p.returncode is not None:
                try:
                    avahi_procs[dom] = await asyncio.create_subprocess_exec(
                        "avahi-publish", "-a", "-R", dom, ip,
                        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                    )
                except OSError:
                    pass

    async def avahi_ctx(app_):
        await _sync_avahi_for_domains()
        yield
        for p in avahi_procs.values():
            try:
                p.terminate()
            except ProcessLookupError:
                pass

    app.cleanup_ctx.append(avahi_ctx)

    async def api_domains_get(request):
        doms = _load_json(domains_file, [])
        ip = await C.lan_ip()
        return web.json_response({
            "domains": doms,
            "lan_ip": ip,
            "caddy_ok": C.CADDYFILE.exists(),
            "avahi_ok": bool(shutil.which("avahi-publish")),
        })

    async def api_domains_add(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        err, parsed = validate_domain_entry(b.get("domain", ""), b.get("port"))
        if err:
            return F.bad(err)
        await F.reauth(core, request, str(b.get("password", "")))
        if not C.CADDYFILE.exists():
            return F.bad("Caddyfile bulunamadı; önce Caddy ile kurulum yapın.")
        doms = _load_json(domains_file, [])
        if any(x["domain"] == parsed["domain"] for x in doms):
            return F.bad("Bu alan adı zaten tanımlı.", 409)
        dom_id = secrets.token_hex(4)
        txt = strip_domain_block(C.CADDYFILE.read_text(), dom_id).rstrip("\n") + "\n\n" + caddy_domain_block(dom_id, parsed["domain"], parsed["port"])
        try:
            await C.caddy_apply(txt)
        except Exception as e:  # noqa: BLE001
            return F.bad(str(e)[:240], 500)
        for src in await C.lan_sources():
            await F.sh("ufw", "allow", "from", src, "to", "any", "port", "443", "proto", "tcp", "comment", "NextLoom HTTPS Domain", sudo=True, mut=True)
        doms.append({"id": dom_id, "domain": parsed["domain"], "port": parsed["port"], "label": str(b.get("label") or "")[:40]})
        _save_json(domains_file, doms)
        await _sync_avahi_for_domains()
        core.audit(request, "ag.alan_adi_ekle", f"{parsed['domain']} -> :{parsed['port']}")
        return web.json_response({"ok": True})

    async def api_domains_del(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        dom_id = str(b.get("id", ""))
        await F.reauth(core, request, str(b.get("password", "")))
        doms = _load_json(domains_file, [])
        keep = [x for x in doms if x.get("id") != dom_id]
        if len(keep) == len(doms):
            return F.bad("Kayıt bulunamadı.", 404)
        if C.CADDYFILE.exists():
            await C.caddy_apply(strip_domain_block(C.CADDYFILE.read_text(), dom_id).rstrip("\n") + "\n")
        _save_json(domains_file, keep)
        await _sync_avahi_for_domains()
        core.audit(request, "ag.alan_adi_sil", dom_id)
        return web.json_response({"ok": True})

    r.add_get("/ws/exec/{name}", ws_exec)
    r.add_get("/api/docker/volumes", api_volumes)
    r.add_post("/api/docker/volumes/delete", api_volume_delete)
    r.add_get("/api/svcrollback", api_rollback_list)
    r.add_post("/api/svcrollback/{name}", api_rollback_run)
    r.add_get("/api/apps/custom", api_custom_list)
    r.add_post("/api/apps/custom", api_custom_add)
    r.add_get("/api/apps/project/status", api_project_status)
    r.add_post("/api/apps/project", api_project_add)
    r.add_post("/api/apps/project/{id}/update", api_project_update)
    r.add_get("/api/apps/incoming", api_incoming_list)
    r.add_post("/api/apps/incoming/{id}/install", api_incoming_install)
    r.add_post("/api/apps/incoming/{id}/delete", api_incoming_delete)
    r.add_post("/api/apps/custom/{id}/remove", api_custom_remove)
    r.add_get("/api/domains", api_domains_get)
    r.add_post("/api/domains/add", api_domains_add)
    r.add_post("/api/domains/delete", api_domains_del)
