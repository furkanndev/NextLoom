"""Off-site backup sync (USB / SFTP) and archive inspection / selective restore."""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import shlex
import shutil
import tarfile
import tempfile
import time
from pathlib import Path

try:
    from aiohttp import web
except ImportError:
    web = None  # type: ignore[assignment]

import features as F
import layout
from advparse import (
    detect_home_user,
    inspect_tar_units,
    parse_findmnt_drives,
    remap_members,
    upload_backup_name,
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
    with tarfile.open(path, "r:*") as tf:
        return [_tar_member_info(m) for m in tf.getmembers()]


REMOTE = Path(__file__).resolve().parent.parent / "deploy" / "remote"


def register(app, core) -> None:
    r = app.router
    sync_lock = asyncio.Lock()

    def _rules(old: str):
        """Yedek eski duzende olsa da bu sunucunun duzenine cevrilir (eski duzendeki sunucuda yalnizca kullanici adi)."""
        return None if F.LAYOUT.legacy else layout.archive_rules(old, str(F.HOME), str(F.PHOTOS))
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
            {
                "id": "jellyfin-config",
                "label": "Jellyfin ayarları ve kütüphanesi",
                "prefixes": [str(F.EV / "jellyfin-config").lstrip("/")],
                "service": "jellyfin",
                "compose_dir": str(F.EV),
            },
            {
                "id": "portainer-data",
                "label": "Portainer verisi",
                "prefixes": [str(F.EV / "portainer-data").lstrip("/")],
                "service": "portainer",
                "compose_dir": str(F.EV),
            },
            {
                "id": "open-webui-data",
                "label": "Open WebUI sohbetleri ve ayarları",
                "prefixes": [str(F.EV / "open-webui-data").lstrip("/")],
                "service": "open-webui",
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

    core.backup_drives = _find_drives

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

    async def _decrypt_to_temp(enc_path: Path, pass_text: str | None = None) -> Path:
        key_file = core.DATA / "backup.key"
        fd, tmp_name = tempfile.mkstemp(prefix="nextloom-dec-", suffix=".tar.gz")
        os.close(fd)
        tmp_path = Path(tmp_name)
        os.chmod(tmp_path, 0o600)
        tmp_pass: Path | None = None
        try:
            if pass_text:
                fdp, pname = tempfile.mkstemp(prefix="nextloom-pk-")
                os.close(fdp)
                tmp_pass = Path(pname)
                tmp_pass.write_text(pass_text, encoding="utf-8")
                os.chmod(tmp_pass, 0o600)
                kpath = tmp_pass
            elif key_file.is_file():
                kpath = key_file
            else:
                raise RuntimeError("Şifre çözme anahtarı bulunamadı.")
            rc, out = await F.sh(
                "openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "100000",
                "-in", str(enc_path), "-out", str(tmp_path), "-pass", f"file:{kpath}",
                timeout=600,
            )
            if rc != 0:
                raise RuntimeError("Arşiv şifresi çözülemedi (anahtar hatalı olabilir): " + out.strip()[-120:])
            return tmp_path
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        finally:
            if tmp_pass:
                tmp_pass.unlink(missing_ok=True)

    core.backup_decrypt = _decrypt_to_temp

    async def _members_for(name: str, pass_text: str | None = None) -> list[dict]:
        if not F.NAME_RE.match(name):
            raise FileNotFoundError(name)
        p = F.BACKUP_DIR / name
        st = p.stat()
        key = (name, st.st_mtime_ns, st.st_size)
        if key not in index_cache:
            loop = asyncio.get_running_loop()
            if name.endswith(".enc"):
                dec = await _decrypt_to_temp(p, pass_text)
                try:
                    index_cache[key] = await loop.run_in_executor(None, _scan_archive, dec)
                finally:
                    dec.unlink(missing_ok=True)
            else:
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
        dk = request.query.get("key") or None
        try:
            members = await _members_for(name, dk)
        except Exception as e:  # noqa: BLE001
            return F.bad("Arşiv okunamadı: " + str(e)[:150], 500)
        old = detect_home_user([m["name"] for m in members])
        if old:
            members = remap_members(members, old, str(F.HOME), _rules(old))
        units = inspect_tar_units(members, _unit_catalog())
        return web.json_response({"name": name, "units": units, "old_user": old})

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
            members = await _members_for(name, str(b.get("decrypt_key") or "") or None)
        except Exception as e:  # noqa: BLE001
            return F.bad("Arşiv okunamadı: " + str(e)[:150], 500)

        old = detect_home_user([m["name"] for m in members])
        if old:
            members = remap_members(members, old, str(F.HOME), _rules(old))
        sources = {m["name"]: m.get("source") or m["name"] for m in members}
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

            dec_temp: Path | None = None
            tar_src = F.BACKUP_DIR / name
            if name.endswith(".enc"):
                dec_temp = await _decrypt_to_temp(tar_src, str(b.get("decrypt_key") or "") or None)
                tar_src = dec_temp
            try:
                file_list = "\n".join(sources[n] for n in safe_members) + "\n"
                new_home = str(F.HOME).strip("/")
                if not old:
                    exprs = []
                elif F.LAYOUT.legacy:
                    exprs = [f"s|^home/{old}/|{new_home}/|"] if f"home/{old}" != new_home else []
                else:
                    exprs = layout.tar_expressions(old, str(F.HOME), str(F.PHOTOS))
                moved_home = bool(old) and f"home/{old}" != new_home
                rc_t, out_t = await F.sh(
                    "tar", "-xpf", str(tar_src), "--numeric-owner", "--no-recursion",   # liste klasorleri de icindekileri de tek tek sayar
                    *[f"--transform={x}" for x in exprs],
                    "-C", "/", "--verbatim-files-from", "--files-from=-",
                    stdin=file_list, sudo=True, timeout=600, mut=True,
                )
            finally:
                if dec_temp:
                    dec_temp.unlink(missing_ok=True)
            if rc_t != 0:
                raise RuntimeError("Arşiv açılamadı: " + out_t.strip()[-200:])

            texts = ["/" + n for n in safe_members
                     if n.rsplit("/", 1)[-1] in ("docker-compose.yml", ".env") or (n.endswith(".json") and n.startswith(str(core.DATA).lstrip("/") + "/"))]
            if old and texts and not F.LAYOUT.legacy:
                await F.sh("python3", str(Path(layout.__file__)), "rewrite", old, str(F.HOME), str(F.PHOTOS), *texts, sudo=True, timeout=60, mut=True)
            elif moved_home:
                for t in texts:
                    await F.sh("sed", "-i", f"s|/home/{old}/|/{new_home}/|g", t, sudo=True, timeout=30, mut=True)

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

    key_tokens: dict[str, float] = {}
    media_state = {"state": "idle", "at": 0, "error": None, "summary": ""}
    media_lock = asyncio.Lock()

    async def api_enc_get(request):
        s = F.settings(core)
        enc = s.get("backup_encrypt") or {}
        return web.json_response({
            "enabled": bool(enc.get("enabled")),
            "key_set": (core.DATA / "backup.key").is_file(),
            "openssl_ok": bool(shutil.which("openssl")),
        })

    async def api_enc_set(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        enabled = bool(b.get("enabled"))
        gen = bool(b.get("generate"))
        passphrase = str(b.get("passphrase") or "").strip()
        key_file = core.DATA / "backup.key"
        created_key = None
        if enabled:
            if not shutil.which("openssl") and not F.DRYRUN:
                return F.bad("Sunucuda 'openssl' bulunamadı.")
            if gen or (not key_file.is_file() and not passphrase):
                created_key = secrets.token_urlsafe(32)
                key_val = created_key
            elif passphrase:
                if len(passphrase) < 10 or "\n" in passphrase or "\r" in passphrase:
                    return F.bad("Yedek parolası en az 10 karakter ve tek satır olmalı.")
                key_val = passphrase
                created_key = passphrase
            else:
                key_val = None
            if key_val is not None:
                core.DATA.mkdir(parents=True, exist_ok=True)
                tmp = key_file.with_suffix(".tmp")
                tmp.write_text(key_val, encoding="utf-8")
                os.chmod(tmp, 0o600)
                tmp.replace(key_file)
        s = F.settings(core)
        s["backup_encrypt"] = {"enabled": enabled}
        F.save_settings(core, s)
        core.audit(request, "yedek.sifreleme", "açık" if enabled else "kapalı")
        return web.json_response({"ok": True, "enabled": enabled, "key_set": key_file.is_file(), "created_key": created_key})

    async def api_enc_key_token(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        if not (core.DATA / "backup.key").is_file():
            return F.bad("Henüz yedek anahtarı oluşturulmamış.", 404)
        tok = secrets.token_urlsafe(24)
        key_tokens[tok] = time.time() + 60
        core.audit(request, "yedek.anahtar_indir", "indirme izni")
        return web.json_response({"token": tok})

    async def api_enc_key_download(request):
        tok = request.query.get("token", "")
        exp = key_tokens.pop(tok, 0.0)
        if exp < time.time():
            raise web.HTTPForbidden()
        kf = core.DATA / "backup.key"
        if not kf.is_file():
            raise web.HTTPNotFound()
        return web.Response(
            text=kf.read_text(encoding="utf-8"),
            content_type="text/plain",
            headers={"Content-Disposition": 'attachment; filename="nextloom-backup.key"'},
        )

    async def _run_media_sync() -> None:
        cfg = F.settings(core).get("media_sync") or {}
        uuid = cfg.get("uuid", "")
        subdir = cfg.get("subdir", "nextloom-media")
        sources = [s for s in (cfg.get("sources") or []) if s in ("photos", "downloads")]
        if not uuid or not sources:
            return
        async with media_lock:
            media_state.update(state="running", error=None, summary="")
            try:
                drives = await _find_drives()
                drv = next((d for d in drives if d["uuid"] == uuid), None)
                if not drv or drv["target"] == "/":
                    raise RuntimeError("Seçili harici disk şu an bağlı değil.")
                dest_base = Path(drv["target"]) / subdir
                dest_base.mkdir(parents=True, exist_ok=True)
                done_parts = []
                for src_name in sources:
                    src_dir = {"photos": F.PHOTOS, "downloads": F.DOWNLOADS}[src_name]
                    if not src_dir.exists() or not any(src_dir.iterdir()):   # bos kaynak + --delete USB kopyasini silerdi
                        continue
                    dst_dir = dest_base / src_name
                    dst_dir.mkdir(parents=True, exist_ok=True)
                    args = ["nice", "-n", "19", "ionice", "-c", "3", "rsync", "-a"]
                    if cfg.get("delete_extra"):
                        args.append("--delete")
                    args += [str(src_dir) + "/", str(dst_dir) + "/"]
                    rc, out = await F.sh(*args, timeout=7200, mut=True)
                    if rc != 0 and rc != 24:
                        raise RuntimeError(f"{src_name} rsync hatası: " + out.strip()[-180:])
                    done_parts.append(src_name)
                media_state.update(state="done", at=int(time.time()), error=None, summary=", ".join(done_parts) or "değişiklik yok")
                core.audit_sys("yedek.medya_esitle", media_state["summary"])
            except Exception as e:  # noqa: BLE001
                err = str(e)[:240]
                media_state.update(state="error", at=int(time.time()), error=err)
                core.audit_sys("yedek.medya_hata", err)
                if hasattr(core, "notify_send"):
                    await core.notify_send("Medya eşitleme hatası", err)

    async def api_media_get(request):
        cfg = F.settings(core).get("media_sync") or {"uuid": "", "subdir": "nextloom-media", "sources": ["photos"], "delete_extra": False}
        return web.json_response({"cfg": cfg, "state": media_state, "rsync_ok": bool(shutil.which("rsync"))})

    async def api_media_set(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        uuid = str(b.get("uuid") or "").strip()
        subdir = str(b.get("subdir") or "nextloom-media").strip().strip("/")
        sources = [s for s in (b.get("sources") or []) if s in ("photos", "downloads")]
        delete_extra = bool(b.get("delete_extra"))
        if uuid and not re.match(r"^[A-Za-z0-9._-]{4,64}$", uuid):
            return F.bad("Geçersiz disk UUID değeri.")
        if not subdir or ".." in subdir or not re.match(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,120}$", subdir):
            return F.bad("Alt klasör adı geçersiz.")
        await F.reauth(core, request, str(b.get("password", "")))
        cfg = {"uuid": uuid, "subdir": subdir, "sources": sources, "delete_extra": delete_extra}
        s = F.settings(core)
        s["media_sync"] = cfg
        F.save_settings(core, s)
        core.audit(request, "yedek.medya_ayar", f"{subdir} ({','.join(sources)})")
        return web.json_response({"ok": True, "cfg": cfg})

    async def api_media_run(request):
        if media_lock.locked():
            return F.bad("Medya eşitleme zaten sürüyor.", 409)
        cfg = F.settings(core).get("media_sync") or {}
        if not cfg.get("uuid") or not cfg.get("sources"):
            return F.bad("Önce medya eşitleme hedefi ve klasörü seçin.")
        if not shutil.which("rsync") and not F.DRYRUN:
            return F.bad("Sunucuda 'rsync' kurulu değil (sudo apt install -y rsync).")
        asyncio.create_task(_run_media_sync())
        await asyncio.sleep(0.2)
        return web.json_response({"ok": True})

    async def api_upload(request):
        """Baska sunucudan indirilmis yedegi ~/backups icine alir."""
        F.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(F.BACKUP_DIR, 0o700)
        reader = await request.multipart()
        part = await reader.next()
        if part is None or not part.filename:
            return F.bad("Dosya seçilmedi.")
        name = upload_backup_name(part.filename, time.time())
        if (F.BACKUP_DIR / name).exists():
            name = upload_backup_name("", time.time() + 1) + (".enc" if name.endswith(".enc") else "")
        tmp = F.BACKUP_DIR / (name + ".upload")
        try:
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
                while chunk := await part.read_chunk(1 << 20):
                    f.write(chunk)
            if not name.endswith(".enc"):
                try:
                    members = await asyncio.get_running_loop().run_in_executor(None, _scan_archive, tmp)
                except (tarfile.TarError, OSError, EOFError):
                    return F.bad("Dosya bir yedek arşivi değil ya da yarım yüklendi.")
                if not detect_home_user([m["name"] for m in members]):
                    return F.bad("Bu arşiv bir NextLoom yedeği değil.")
            tmp.replace(F.BACKUP_DIR / name)
        finally:
            tmp.unlink(missing_ok=True)
        core.audit(request, "yedek.yukle", name)
        return web.json_response({"ok": True, "name": name})

    def _backup_path(request) -> Path | None:
        name = request.match_info["name"]
        return F.BACKUP_DIR / name if F.NAME_RE.match(name) and (F.BACKUP_DIR / name).is_file() else None

    async def api_plan(request):
        p = _backup_path(request)
        if not p:
            return F.bad("Yedek bulunamadı.", 404)
        rc, out = await F.sh("bash", str(REMOTE / "restore.sh"), str(p), "--plan", timeout=600)
        try:
            return web.json_response(json.loads(out.strip().splitlines()[-1])) if rc == 0 else F.bad(out.strip()[-300:], 500)
        except (ValueError, IndexError):
            return F.bad("Plan okunamadı: " + out.strip()[-300:], 500)

    async def api_migrate(request):
        p = _backup_path(request)
        if not p:
            return F.bad("Yedek bulunamadı.", 404)
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        services = b.get("services") or []
        stopped = b.get("stopped") or []
        valid = lambda xs: isinstance(xs, list) and all(isinstance(s, str) and re.fullmatch(r"[a-z0-9_-]+", s) for s in xs)   # noqa: E731
        if not valid(services) or not valid(stopped) or not (services or stopped):
            return F.bad("En az bir servis seçin.")
        await F.reauth(core, request, str(b.get("password", "")))
        if restore_busy or sync_lock.locked():
            return F.bad("Başka bir yedekleme/geri yükleme işlemi sürüyor.", 409)
        rc, out = await F.sh("bash", str(REMOTE / "run.sh"), "start", "restore", str(REMOTE / "restore.sh"),
                             str(p), "--apply", "--services", ",".join(services) or "-",
                             *(["--stopped", ",".join(stopped)] if stopped else []), timeout=60, mut=True)
        if rc != 0:
            return F.bad("Başlatılamadı: " + out.strip()[-200:], 409 if rc == 3 else 500)
        core.audit(request, "yedek.tasima", p.name)
        return web.json_response({"ok": True})

    async def api_migrate_status(request):
        rc, out = await F.sh("bash", str(REMOTE / "run.sh"), "status", "restore", timeout=15)
        try:
            return web.json_response(json.loads(out.strip().splitlines()[-1]))
        except (ValueError, IndexError):
            return web.json_response({"state": "none", "rc": None, "log": ""})

    r.add_post("/api/backups/upload", api_upload)
    r.add_get("/api/backups/migrate/status", api_migrate_status)
    r.add_get("/api/backups/{name}/plan", api_plan)
    r.add_post("/api/backups/{name}/migrate", api_migrate)
    r.add_get("/api/backups/drives", api_drives)
    r.add_get("/api/backups/sshkey", api_sshkey)
    r.add_post("/api/backups/remote", api_remote_set)
    r.add_post("/api/backups/remote/test", api_remote_test)
    r.add_post("/api/backups/remote/sync", api_remote_sync)
    r.add_get("/api/backups/encryption", api_enc_get)
    r.add_post("/api/backups/encryption", api_enc_set)
    r.add_post("/api/backups/encryption/key-token", api_enc_key_token)
    r.add_get("/api/backups/encryption/key-download", api_enc_key_download)
    r.add_get("/api/backups/media-sync", api_media_get)
    r.add_post("/api/backups/media-sync/config", api_media_set)
    r.add_post("/api/backups/media-sync/run", api_media_run)
    r.add_get("/api/backups/{name}/contents", api_backup_contents)
    r.add_post("/api/backups/{name}/restore", api_backup_restore)
