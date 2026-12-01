"""Off-site backup sync (USB / SFTP) and archive inspection / selective restore."""

from __future__ import annotations

import asyncio
import os
import shlex
import shutil
import tarfile
import time
from pathlib import Path

from aiohttp import web

import features as F
from advparse import (
    inspect_tar_units,
    parse_findmnt_drives,
    validate_remote_backup,
    validate_tar_restore_paths,
)


def _tar_member_info(m: tarfile.TarInfo) -> dict:
    if m.issym():
        mtype = "symlink"
    elif m.islnk():
        mtype = "hardlink"
    elif m.isdir():
        mtype = "dir"
    else:
        mtype = "reg"
    return {"name": m.name, "size": m.size, "type": mtype, "linkname": m.linkname}


def _scan_archive(path: Path) -> list[dict]:
    with tarfile.open(path, "r:gz") as tf:
        return [_tar_member_info(m) for m in tf.getmembers()]


def register(app, core) -> None:
    r = app.router
    sync_lock = asyncio.Lock()
    sync_state = {"state": "idle", "at": 0, "error": None, "copied": 0}
    restore_busy = False
    index_cache: dict[tuple[str, int, int], list[dict]] = {}

    def sync_busy() -> bool:
        return sync_lock.locked() or restore_busy

    core.backup_busy = sync_busy
    core.backup_sync_state = sync_state

    def _unit_catalog() -> list[dict]:
        units = [
            {
                "id": "panel-settings",
                "label": "Panel ayarları ve parolalar",
                "prefixes": [str(core.DATA / n).lstrip("/") for n in F.PANEL_FILES],
                "service": None,
                "compose_dir": None,
            },
            {
                "id": "ev-compose",
                "label": "Ana Compose ve .env",
                "prefixes": [str(F.EV / "docker-compose.yml").lstrip("/"), str(F.EV / ".env").lstrip("/")],
                "service": None,
                "compose_dir": None,
            },
            {
                "id": "caddy",
                "label": "Caddy sertifika ve ters vekil",
                "prefixes": [str(F.EV / "caddy").lstrip("/")],
                "service": "caddy",
                "compose_dir": str(F.EV),
            },
            {
                "id": "adguard-conf",
                "label": "AdGuard Home ayarları",
                "prefixes": [str(F.EV / "adguard-conf").lstrip("/")],
                "service": "adguardhome",
                "compose_dir": str(F.EV),
            },
            {
                "id": "vaultwarden-data",
                "label": "Vaultwarden parola kasası",
                "prefixes": [str(F.EV / "vaultwarden-data").lstrip("/")],
                "service": "vaultwarden",
                "compose_dir": str(F.EV),
            },
            {
                "id": "samba",
                "label": "Samba yapılandırması",
                "prefixes": [str(F.EV / "samba").lstrip("/")],
                "service": "samba",
                "compose_dir": str(F.EV),
            },
            {
                "id": "syncthing-data",
                "label": "Syncthing ayarları",
                "prefixes": [str(F.EV / "syncthing-data" / "config").lstrip("/")],
                "service": "syncthing",
                "compose_dir": str(F.EV),
            },
            {
                "id": "uptime-kuma-data",
                "label": "Uptime Kuma verisi",
                "prefixes": [str(F.EV / "uptime-kuma-data").lstrip("/")],
                "service": "uptime-kuma",
                "compose_dir": str(F.EV),
            },
            {
                "id": "qbittorrent-config",
                "label": "qBittorrent ayarları",
                "prefixes": [str(F.EV / "qbittorrent-config").lstrip("/")],
                "service": "qbittorrent",
                "compose_dir": str(F.EV),
            },
            {
                "id": "tailscale-data",
                "label": "Tailscale durumu",
                "prefixes": [str(F.EV / "tailscale-data").lstrip("/")],
                "service": "tailscale",
                "compose_dir": str(F.EV),
            },
        ]
        for a in F.app_plan(core):
            units.append({
                "id": f"hlapp-{a['id']}",
                "label": a["name"],
                "prefixes": [str(p).lstrip("/") for p in a["extra"] + a["paths"]],
                "service": f"hlapp-{a['id']}",
                "compose_dir": str(a["dir"]),
                "project": f"hlapp-{a['id']}",
            })
        return units

    async def _find_drives() -> list[dict]:
        rc, out = await F.sh("findmnt", "-J", "-l", "-o", "TARGET,SOURCE,FSTYPE,UUID,AVAIL,SIZE", timeout=8)
        return parse_findmnt_drives(out) if rc == 0 else []

    def _copy_atomic(src: Path, dst_dir: Path) -> None:
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / src.name
        tmp = dst_dir / (src.name + ".tmp")
        with open(src, "rb") as fin, open(tmp, "wb") as fout:
            shutil.copyfileobj(fin, fout, 1024 * 1024)
            fout.flush()
            os.fsync(fout.fileno())
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, dst)

    async def _run_sync(notify_on_err: bool = False) -> tuple[bool, str]:
        s = F.settings(core)
        cfg = s.get("backup_remote") or {}
        mode = cfg.get("mode", "")
        if not mode:
            return False, "Uzak yedek hedefi ayarlı değil."
        if sync_lock.locked():
            return False, "Eşitleme zaten sürüyor."

        async with sync_lock:
            sync_state.update(state="running", error=None, copied=0)
            try:
                local_items = sorted(
                    [p for p in F.BACKUP_DIR.iterdir() if F.NAME_RE.match(p.name)],
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                ) if F.BACKUP_DIR.exists() else []
                keep = max(1, int(cfg.get("retention", 7)))
                copied = 0

                if mode == "usb":
                    drives = await _find_drives()
                    drv = next((d for d in drives if d["uuid"] == cfg.get("uuid")), None)
                    if not drv or drv["target"] == "/":
                        raise RuntimeError("Seçili harici disk şu an bağlı değil.")
                    dest = Path(drv["target"]) / cfg["subdir"]
                    if not F.DRYRUN:
                        loop = asyncio.get_running_loop()
                        for src in local_items[:keep]:
                            dst = dest / src.name
                            if not dst.exists() or dst.stat().st_size != src.stat().st_size:
                                await loop.run_in_executor(None, _copy_atomic, src, dest)
                                copied += 1
                        existing = sorted(
                            [p for p in dest.iterdir() if F.NAME_RE.match(p.name)],
                            key=lambda p: p.stat().st_mtime,
                            reverse=True,
                        )
                        for old in existing[keep:]:
                            old.unlink(missing_ok=True)
                    else:
                        await F.sh("mkdir", "-p", str(dest), mut=True)

                elif mode == "sftp":
                    host, port, user, rdir = cfg["host"], int(cfg["port"]), cfg["user"], cfg["remote_dir"]
                    ssh_opts = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-p", str(port)]
                    target = f"{user}@{host}"
                    qdir = shlex.quote(rdir)
                    rc, out = await F.sh("ssh", *ssh_opts, target, f"mkdir -p {qdir} && ls -1 {qdir}", timeout=20, mut=True)
                    if rc != 0:
                        raise RuntimeError("Uzak SSH bağlantısı başarısız: " + out.strip()[-200:])
                    remote_names = {ln.strip() for ln in out.splitlines() if F.NAME_RE.match(ln.strip())}
                    for src in local_items[:keep]:
                        if src.name not in remote_names:
                            rc_c, out_c = await F.sh(
                                "scp", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-P", str(port),
                                str(src), f"{target}:{rdir.rstrip('/')}/{src.name}",
                                timeout=1800, mut=True,
                            )
                            if rc_c != 0:
                                raise RuntimeError("Kopyalama hatası: " + out_c.strip()[-200:])
                            copied += 1
                    rc_l, out_l = await F.sh("ssh", *ssh_opts, target, f"ls -1t {qdir}", timeout=15)
                    if rc_l == 0:
                        rlist = [ln.strip() for ln in out_l.splitlines() if F.NAME_RE.match(ln.strip())]
                        for old in rlist[keep:]:
                            await F.sh("ssh", *ssh_opts, target, f"rm -f {shlex.quote(rdir.rstrip('/') + '/' + old)}", timeout=15, mut=True)

                sync_state.update(state="done", at=int(time.time()), error=None, copied=copied)
                core.audit_sys("yedek.uzak_esitle", f"{mode}: {copied} yeni kopya")
                return True, f"{copied} yedek eşitlendi."
            except Exception as e:  # noqa: BLE001
                err = str(e)[:240]
                sync_state.update(state="error", at=int(time.time()), error=err)
                core.audit_sys("yedek.uzak_hata", err)
                if notify_on_err and hasattr(core, "notify_send"):
                    await core.notify_send("Backup sync failed", f"Uzak yedek eşitlemesi başarısız: {err}")
                return False, err

    async def post_backup_hook() -> None:
        cfg = F.settings(core).get("backup_remote") or {}
        if cfg.get("mode"):
            await _run_sync(notify_on_err=True)

    core.backup_post_hook = post_backup_hook

    async def _members_for(name: str) -> list[dict]:
        if not F.NAME_RE.match(name):
            raise FileNotFoundError(name)
        p = F.BACKUP_DIR / name
        st = p.stat()
        key = (name, st.st_mtime_ns, st.st_size)
        if key not in index_cache:
            loop = asyncio.get_running_loop()
            index_cache[key] = await loop.run_in_executor(None, _scan_archive, p)
            if len(index_cache) > 8:
                index_cache.pop(next(iter(index_cache)))
        return index_cache[key]

    async def api_drives(request):
        return web.json_response({"drives": await _find_drives()})

    async def api_sshkey(request):
        ssh_dir = F.HOME / ".ssh"
        pub = ssh_dir / "id_ed25519.pub"
        priv = ssh_dir / "id_ed25519"
        if not pub.exists():
            ssh_dir.mkdir(parents=True, exist_ok=True)
            os.chmod(ssh_dir, 0o700)
            rc, out = await F.sh("ssh-keygen", "-t", "ed25519", "-N", "", "-f", str(priv), timeout=15, mut=True)
            if rc != 0 and not F.DRYRUN:
                return F.bad("SSH anahtarı oluşturulamadı: " + out.strip()[:200], 500)
        try:
            txt = pub.read_text(encoding="utf-8").strip() if pub.exists() else ""
        except OSError:
            txt = ""
        return web.json_response({"pubkey": txt})

    async def api_remote_set(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        err, cfg = validate_remote_backup(b)
        if err:
            return F.bad(err)
        await F.reauth(core, request, str(b.get("password", "")))
        s = F.settings(core)
        s["backup_remote"] = cfg
        F.save_settings(core, s)
        core.audit(request, "yedek.uzak_ayar", cfg["mode"] or "kapalı")
        return web.json_response({"ok": True, "remote": cfg})

    async def api_remote_test(request):
        s = F.settings(core)
        cfg = s.get("backup_remote") or {}
        mode = cfg.get("mode", "")
        if not mode:
            return F.bad("Önce uzak yedek hedefini kaydedin.")
        if mode == "usb":
            drives = await _find_drives()
            drv = next((d for d in drives if d["uuid"] == cfg.get("uuid")), None)
            if not drv:
                return F.bad("Seçili USB disk bağlı değil.", 404)
            return web.json_response({"ok": True, "info": f"Bağlı: {drv['target']} ({drv['avail']} boş)"})
        host, port, user, rdir = cfg["host"], int(cfg["port"]), cfg["user"], cfg["remote_dir"]
        rc, out = await F.sh(
            "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-p", str(port),
            f"{user}@{host}", f"mkdir -p {shlex.quote(rdir)}", timeout=15,
        )
        if rc != 0:
            return F.bad("SSH bağlantısı kurulamadı: " + out.strip()[-200:], 502)
        return web.json_response({"ok": True, "info": "SSH bağlantısı başarılı."})

    async def api_remote_sync(request):
        if sync_lock.locked():
            return F.bad("Eşitleme zaten sürüyor.", 409)
        asyncio.create_task(_run_sync(notify_on_err=False))
        await asyncio.sleep(0.2)
        return web.json_response({"ok": True})

    async def api_backup_contents(request):
        name = request.match_info["name"]
        if not F.NAME_RE.match(name) or not (F.BACKUP_DIR / name).is_file():
            return F.bad("Yedek bulunamadı.", 404)
        try:
            members = await _members_for(name)
        except Exception as e:  # noqa: BLE001
            return F.bad("Arşiv okunamadı: " + str(e)[:150], 500)
        units = inspect_tar_units(members, _unit_catalog())
        return web.json_response({"name": name, "units": units})

    async def api_backup_restore(request):
        nonlocal restore_busy
        name = request.match_info["name"]
        if not F.NAME_RE.match(name) or not (F.BACKUP_DIR / name).is_file():
            return F.bad("Yedek bulunamadı.", 404)
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        unit_id = str(b.get("unit") or "")
        catalog_units = _unit_catalog()
        unit = next((u for u in catalog_units if u["id"] == unit_id), None)
        if not unit:
            return F.bad("Geçersiz geri yükleme birimi.")
        await F.reauth(core, request, str(b.get("password", "")))
        if restore_busy or sync_lock.locked():
            return F.bad("Başka bir yedekleme/geri yükleme işlemi sürüyor.", 409)

        try:
            members = await _members_for(name)
        except Exception as e:  # noqa: BLE001
            return F.bad("Arşiv okunamadı: " + str(e)[:150], 500)

        safe_members, errs = validate_tar_restore_paths(members, unit["prefixes"])
        if errs:
            return F.bad("Arşiv güvenlik denetiminden geçemedi: " + errs[0], 400)
        if not safe_members:
            return F.bad("Bu arşivde seçilen birim için dosya bulunamadı.", 404)

        restore_busy = True
        ts = int(time.time())
        moved: list[tuple[Path, Path]] = []
        stopped = False
        svc = unit.get("service")
        proj = unit.get("project")
        cdir = unit.get("compose_dir")

        try:
            if proj and cdir and (Path(cdir) / "docker-compose.yml").exists():
                rc, _ = await F.sh("docker", "compose", "-p", proj, "-f", str(Path(cdir) / "docker-compose.yml"), "stop", timeout=120, mut=True)
                stopped = rc == 0
            elif svc:
                rc, _ = await F.sh("docker", "stop", svc, timeout=90, mut=True)
                stopped = rc == 0

            for pref in unit["prefixes"]:
                tgt = Path("/") / pref
                if tgt.exists() or tgt.is_symlink():
                    bak = tgt.with_name(f"{tgt.name}.pre-restore-{ts}")
                    rc_m, out_m = await F.sh("mv", str(tgt), str(bak), sudo=True, timeout=30, mut=True)
                    if rc_m != 0:
                        raise RuntimeError("Mevcut veri kenara alınamadı: " + out_m.strip()[:150])
                    moved.append((tgt, bak))

            file_list = "\n".join(safe_members) + "\n"
            rc_t, out_t = await F.sh(
                "tar", "-xzpf", str(F.BACKUP_DIR / name), "--numeric-owner",
                "-C", "/", "--verbatim-files-from", "--files-from=-",
                stdin=file_list, sudo=True, timeout=600, mut=True,
            )
            if rc_t != 0:
                raise RuntimeError("Arşiv açılamadı: " + out_t.strip()[-200:])

            for _, bak in moved:
                await F.sh("rm", "-rf", str(bak), sudo=True, timeout=60, mut=True)
            moved.clear()

            if stopped:
                if proj and cdir:
                    await F.sh("docker", "compose", "-p", proj, "-f", str(Path(cdir) / "docker-compose.yml"), "start", timeout=180, mut=True)
                elif svc:
                    await F.sh("docker", "start", svc, timeout=90, mut=True)

            core.audit(request, "yedek.geri_yukle", f"{name}:{unit_id}")
            return web.json_response({"ok": True, "files": len(safe_members)})
        except Exception as e:  # noqa: BLE001
            for tgt, bak in reversed(moved):
                if bak.exists() or bak.is_symlink():
                    await F.sh("rm", "-rf", str(tgt), sudo=True, timeout=30, mut=True)
                    await F.sh("mv", str(bak), str(tgt), sudo=True, timeout=30, mut=True)
            if stopped:
                if proj and cdir:
                    await F.sh("docker", "compose", "-p", proj, "-f", str(Path(cdir) / "docker-compose.yml"), "start", timeout=180, mut=True)
                elif svc:
                    await F.sh("docker", "start", svc, timeout=90, mut=True)
            return F.bad(str(e)[:240], 500)
        finally:
            restore_busy = False

    r.add_get("/api/backups/drives", api_drives)
    r.add_get("/api/backups/sshkey", api_sshkey)
    r.add_post("/api/backups/remote", api_remote_set)
    r.add_post("/api/backups/remote/test", api_remote_test)
    r.add_post("/api/backups/remote/sync", api_remote_sync)
    r.add_get("/api/backups/{name}/contents", api_backup_contents)
    r.add_post("/api/backups/{name}/restore", api_backup_restore)
