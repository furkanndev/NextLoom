"""Homelab Panel - sistem guncellemeleri (apt) ve konteyner imaji guncelleme."""
import asyncio
import re
import time
from pathlib import Path

from aiohttp import web

import features as F

ENV = ("env", "DEBIAN_FRONTEND=noninteractive")


def register(app, core):
    r = app.router
    job = {"state": "idle", "started": 0, "kind": ""}
    svc_jobs: dict[str, dict] = {}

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

    async def api_updates(request):
        if not core.shutil.which("apt-get"):
            return F.bad("Bu sunucuda apt yok.", 404)
        pk = await listing()
        return web.json_response({"packages": pk[:300], "count": len(pk), "security": sum(1 for p in pk if p["security"]),
                                  "reboot_required": Path("/var/run/reboot-required").exists(), "job": job, "log": tail()})

    async def run_job(kind: str):
        job.update(state="running", started=int(time.time()), kind=kind)
        logfile().write_text(f"[{time.strftime('%H:%M:%S')}] {kind} başladı\n")
        core.os.chmod(logfile(), 0o600)
        steps = [("apt-get", "update", "-q")] + ([("apt-get", "-y", "-q", "-o", "Dpkg::Options::=--force-confold", "upgrade")] if kind == "upgrade" else [])
        ok = True
        for st in steps:
            rc, out = await F.sh(*ENV, *st, sudo=True, timeout=3300, mut=True)
            with open(logfile(), "a") as f:
                f.write(f"\n$ {' '.join(st)}\n{out[-6000:]}\n")
            if rc != 0:
                ok = False
                break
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

    async def api_check(request):
        return await start(request, "check", False)

    async def api_upgrade(request):
        return await start(request, "upgrade", True)

    # ---- konteyner imaji
    async def compose_ref(name: str):
        fmt = '{{index .Config.Labels "com.docker.compose.project.working_dir"}}|{{index .Config.Labels "com.docker.compose.service"}}'
        rc, out = await F.sh("docker", "inspect", "-f", fmt, name, timeout=10)
        d, _, s = out.strip().partition("|")
        return (d, s) if rc == 0 and d and s and "<no value>" not in out else None

    async def svc_update_job(name: str, d: str, s: str):
        j = svc_jobs[name] = {"state": "running", "out": ""}
        rc, out = await F.sh("docker", "compose", "--project-directory", d, "pull", s, timeout=900, mut=True)
        if rc == 0:
            rc, out2 = await F.sh("docker", "compose", "--project-directory", d, "up", "-d", "--no-deps", s, timeout=300, mut=True)
            out += "\n" + out2
        j.update(state="done" if rc == 0 else "error", out=out.strip()[-600:])
        core.audit_sys("servis.imaj_guncelle", f"{name}: {j['state']}")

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

    r.add_get("/api/updates", api_updates)
    r.add_post("/api/updates/check", api_check)
    r.add_post("/api/updates/upgrade", api_upgrade)
    r.add_post("/api/svcupdate/{name}", api_svc_update)
    r.add_get("/api/svcupdate/{name}", api_svc_update_state)
