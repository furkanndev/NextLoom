"""Docker container inspector and safe Compose/.env configuration editor."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from aiohttp import web

import features as F
import svcmanage
from advparse import (
    merge_dotenv,
    parse_dotenv,
    safe_compose_file,
    sanitize_docker_inspect,
)


def register(app, core) -> None:
    r = app.router
    cfg_jobs: dict[str, dict] = {}

    async def _compose_meta(name: str) -> dict | None:
        keys = ("project", "project.working_dir", "project.config_files", "service")
        fmt = "\x1f".join('{{index .Config.Labels "com.docker.compose.%s"}}' % k for k in keys)
        rc, out = await F.sh("docker", "inspect", "-f", fmt, name, timeout=10)
        vals = out.strip().split("\x1f")
        if rc != 0 or len(vals) != 4:
            return None
        proj, wd, files, svc = [("" if v == "<no value>" else v) for v in vals]
        if not proj or not wd or not svc:
            return None

        home_s = str(F.HOME)
        valid_files: list[Path] = []
        for f in (x.strip() for x in files.split(",") if x.strip()):
            sp = safe_compose_file(f, wd, home_s)
            if sp and sp.is_file():
                valid_files.append(sp)
        if not valid_files:
            return None

        env_path = safe_compose_file(str(Path(wd) / ".env"), wd, home_s)
        rc_s, out_s = await F.sh("docker", "ps", "-a", "--filter", f"label=com.docker.compose.project={proj}", "--format", "{{.Names}}", timeout=8)
        siblings = sorted({ln.strip() for ln in out_s.splitlines() if ln.strip()}) if rc_s == 0 else [name]
        return {
            "project": proj,
            "working_dir": wd,
            "files": valid_files,
            "primary_file": valid_files[0],
            "env_path": env_path,
            "service": svc,
            "siblings": siblings,
        }

    async def api_inspect(request):
        name = request.match_info["name"]
        if not await core.known_container(name):
            return F.bad("Geçersiz servis.", 404)
        rc, out = await F.sh("docker", "inspect", name, timeout=10)
        if rc != 0:
            return F.bad("Konteyner bilgisi alınamadı.", 500)
        try:
            arr = json.loads(out)
            if not arr:
                return F.bad("Konteyner bilgisi boş.", 404)
        except ValueError:
            return F.bad("Konteyner çıktısı ayrıştırılamadı.", 500)
        return web.json_response(sanitize_docker_inspect(arr[0]))

    async def api_config_get(request):
        name = request.match_info["name"]
        if not await core.known_container(name):
            return F.bad("Geçersiz servis.", 404)
        meta = await _compose_meta(name)
        if not meta:
            return web.json_response({"compose": False})

        env_txt = ""
        env_exists = bool(meta["env_path"] and meta["env_path"].is_file())
        if env_exists:
            try:
                env_txt = meta["env_path"].read_text(encoding="utf-8", errors="replace")
            except OSError:
                env_txt = ""
        try:
            yaml_txt = meta["primary_file"].read_text(encoding="utf-8", errors="replace")
        except OSError:
            yaml_txt = ""

        warns = []
        if name in ("caddy", "adguardhome"):
            warns.append(f"{name} kritik bir altyapı servisidir; hatalı ayar panel erişimini kesebilir.")
        if len(meta["siblings"]) > 1:
            warns.append(f"Ortak Compose projesi ({', '.join(meta['siblings'])}); değişiklikler bu servisleri etkileyebilir.")
        if any(e["key"] in ("DB_PASSWORD", "POSTGRES_PASSWORD") for e in parse_dotenv(env_txt)):
            warns.append("Veritabanı parolasını değiştirmek mevcut veritabanı klasörüyle uyumsuzluk yaratabilir.")

        return web.json_response({
            "compose": True,
            "project": meta["project"],
            "service": meta["service"],
            "working_dir": meta["working_dir"],
            "siblings": meta["siblings"],
            "env_exists": env_exists,
            "env": parse_dotenv(env_txt),
            "compose_file": meta["primary_file"].name,
            "compose_yaml": yaml_txt,
            "warns": warns,
        })

    async def _apply_compose_job(name: str, meta: dict, all_services: bool) -> None:
        j = cfg_jobs[name] = {"state": "running", "out": ""}
        base = ["docker", "compose", "-p", meta["project"], "--project-directory", meta["working_dir"]]
        for f in meta["files"]:
            base += ["-f", str(f)]
        tail = await svcmanage.up_all_args(core, base, meta["working_dir"]) if all_services else ["up", "-d", "--no-deps", meta["service"]]
        rc, out = await F.sh(*base, *tail, timeout=600, mut=True) if tail else (1, "Compose servis listesi alınamadı.")
        j.update(state="done" if rc == 0 else "error", out=out.strip()[-600:])
        core._cache["ps"] = (0.0, core._cache["ps"][1])
        core.audit_sys("servis.ayar_uygula", f"{name}: {j['state']}")

    async def api_config_post(request):
        name = request.match_info["name"]
        if not await core.known_container(name):
            return F.bad("Geçersiz servis.", 404)
        meta = await _compose_meta(name)
        if not meta:
            return F.bad("Bu konteyner güvenli düzenleme kapsamındaki bir Compose projesine bağlı değil.")
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))

        if cfg_jobs.get(name, {}).get("state") == "running":
            return F.bad("Bu servis için zaten bir uygulama sürüyor.", 409)

        new_yaml = b.get("compose_yaml")
        new_env = b.get("env")
        apply_now = bool(b.get("apply", True))
        if new_yaml is not None:
            if not isinstance(new_yaml, str) or len(new_yaml) > 65536 or "\x00" in new_yaml:
                return F.bad("Compose YAML geçersiz veya 64 KB sınırını aşıyor.")

        env_path = meta["env_path"]
        cf_path = meta["primary_file"]
        orig_env = env_path.read_text(encoding="utf-8", errors="replace") if (env_path and env_path.is_file()) else ""
        orig_yaml = cf_path.read_text(encoding="utf-8", errors="replace")

        changed_keys: list[str] = []
        merged_env_txt = orig_env
        if new_env is not None:
            err, merged_env_txt, changed_keys = merge_dotenv(orig_env, new_env)
            if err:
                return F.bad(err)

        yaml_changed = new_yaml is not None and new_yaml != orig_yaml
        if not changed_keys and not yaml_changed and not apply_now:
            return web.json_response({"ok": True, "changed": []})

        baks: list[tuple[Path, Path | None]] = []
        try:
            if new_env is not None and env_path and (changed_keys or env_path.is_file()):
                bak_e = env_path.with_name(env_path.name + ".bak-nextloom") if env_path.is_file() else None
                if bak_e:
                    bak_e.write_text(orig_env, encoding="utf-8")
                    os.chmod(bak_e, 0o600)
                baks.append((env_path, bak_e))
                tmp_e = env_path.with_name(env_path.name + ".tmp")
                tmp_e.write_text(merged_env_txt, encoding="utf-8")
                os.chmod(tmp_e, 0o600)
                os.replace(tmp_e, env_path)

            if yaml_changed:
                bak_y = cf_path.with_name(cf_path.name + ".bak-nextloom")
                bak_y.write_text(orig_yaml, encoding="utf-8")
                baks.append((cf_path, bak_y))
                tmp_y = cf_path.with_name(cf_path.name + ".tmp")
                tmp_y.write_text(new_yaml, encoding="utf-8")
                os.replace(tmp_y, cf_path)

            base = ["docker", "compose", "-p", meta["project"], "--project-directory", meta["working_dir"]]
            for f in meta["files"]:
                base += ["-f", str(f)]
            rc, out = await F.sh(*base, "config", "-q", timeout=15)
            if rc != 0 and not F.DRYRUN:
                raise ValueError(out.strip()[-300:] or "Compose yapılandırma doğrulaması başarısız.")

            for _, bk in baks:
                if bk and bk.exists():
                    bk.unlink(missing_ok=True)
        except Exception as e:  # noqa: BLE001
            for orig_p, bk in reversed(baks):
                if bk and bk.exists():
                    os.replace(bk, orig_p)
                elif orig_p.exists():
                    orig_p.unlink(missing_ok=True)
            return F.bad(str(e)[:280], 400)

        detail_parts = []
        if changed_keys:
            detail_parts.append("env=" + ",".join(changed_keys[:12]))
        if yaml_changed:
            detail_parts.append("yaml")
        core.audit(request, "servis.ayar", f"{name}: {' '.join(detail_parts) or 'uygula'}")

        if apply_now:
            all_svcs = yaml_changed or (bool(changed_keys) and len(meta["siblings"]) > 1)
            asyncio.create_task(_apply_compose_job(name, meta, all_svcs))
            return web.json_response({"ok": True, "applying": True})
        return web.json_response({"ok": True, "applying": False})

    async def api_config_state(request):
        return web.json_response(cfg_jobs.get(request.match_info["name"], {"state": "idle", "out": ""}))

    r.add_get("/api/services/{name}/inspect", api_inspect)
    r.add_get("/api/services/{name}/config", api_config_get)
    r.add_post("/api/services/{name}/config", api_config_post)
    r.add_get("/api/services/{name}/config-state", api_config_state)
