"""NextLoom - konteyner imaji guvenlik taramasi (Trivy).

Trivy kurulmaz: resmi imaji (TRIVY_IMAGE) tek seferlik bir konteyner olarak calistirilir ve Docker soketi
uzerinden yerel imaji okur. Acik veritabani nextloom-trivy-cache biriminde kalir (ilk tarama indirir).
Yalnizca elle baslatilir ve ayni anda tek tarama calisir; sonuc imgscan.json'da saklanir.
"""
import asyncio
import json
import time

from aiohttp import web

import features as F

TRIVY_IMAGE = "aquasec/trivy:0.77.0"
CACHE_VOLUME = "nextloom-trivy-cache"
RUN_NAME = "nextloom-trivy"
TIMEOUT = 1800           # sn: ilk taramada veritabani indirilir
SEVERITIES = ("CRITICAL", "HIGH")
MAX_LIST = 150
RANK = {s: i for i, s in enumerate(SEVERITIES)}


def scan_cmd(image: str) -> list[str]:
    return ["docker", "run", "--rm", "--name", RUN_NAME, "-v", CACHE_VOLUME + ":/root/.cache",
            "-v", "/var/run/docker.sock:/var/run/docker.sock", TRIVY_IMAGE,
            "image", "--quiet", "--format", "json", "--scanners", "vuln", "--severity", ",".join(SEVERITIES),
            "--timeout", "25m", image]


def extract_json(out: str):
    """Ciktida (stderr ile karisik olabilir) ilk JSON nesnesini bulur; yoksa None."""
    dec = json.JSONDecoder()
    i = out.find("{")
    while i != -1:
        try:
            obj, _ = dec.raw_decode(out, i)
            if isinstance(obj, dict) and ("Results" in obj or "SchemaVersion" in obj):
                return obj
        except ValueError:
            pass
        i = out.find("{", i + 1)
    return None


def summarize(report: dict) -> dict:
    seen, vulns = set(), []
    for res in report.get("Results") or []:
        for v in res.get("Vulnerabilities") or []:
            sev = str(v.get("Severity") or "").upper()
            key = (v.get("VulnerabilityID"), v.get("PkgName"), v.get("InstalledVersion"))
            if sev not in RANK or key in seen:
                continue
            seen.add(key)
            vulns.append({"id": str(v.get("VulnerabilityID") or "")[:40], "pkg": str(v.get("PkgName") or "")[:80],
                          "installed": str(v.get("InstalledVersion") or "")[:60], "fixed": str(v.get("FixedVersion") or "")[:80] or None,
                          "severity": sev, "title": str(v.get("Title") or "")[:200], "target": str(res.get("Target") or "")[:120]})
    counts = {s.lower(): sum(1 for v in vulns if v["severity"] == s) for s in SEVERITIES}
    fixable = sum(1 for v in vulns if v["fixed"])
    crit_fix = sum(1 for v in vulns if v["fixed"] and v["severity"] == "CRITICAL")
    vulns.sort(key=lambda v: (RANK[v["severity"]], v["fixed"] is None, v["pkg"], v["id"]))
    return {"counts": counts, "fixable": fixable, "critical_fixable": crit_fix, "total": len(vulns), "vulns": vulns[:MAX_LIST]}


def critical_fixable(rec, image_id: str | None) -> int:
    """Calisan imajin son taramasinda duzeltmesi olan kritik acik sayisi; tarama baska (eski) bir imaja aitse 0."""
    if not isinstance(rec, dict) or not rec.get("ok") or not image_id or rec.get("image_id") != image_id:
        return 0
    return int(rec.get("critical_fixable") or 0)


def register(app, core):
    r = app.router
    file = core.DATA / "imgscan.json"
    st = {"name": None, "task": None}

    def results() -> dict:
        return F.read_json(file, {})

    core.scan_results = results

    def store(name: str, rec: dict):
        d = results()
        d[name] = rec
        F.write_json(file, d)

    async def scan(name: str, image: str):
        t0 = time.time()
        rec = {"at": int(t0), "image": image}
        try:
            rc, out = await core.run("docker", "image", "inspect", "--format", "{{.Id}}", image, timeout=30)
            rec["image_id"] = out.strip() if rc == 0 else None
            rc, out = await core.run(*scan_cmd(image), timeout=TIMEOUT)
            rep = extract_json(out) if rc == 0 else None
            if rep is None:
                await core.run("docker", "rm", "-f", RUN_NAME, timeout=30)   # zaman asiminda konteyner kalmasin
                tail = out.strip().splitlines()[-3:] if out else []
                rec.update(ok=False, error=("Zaman aşımı" if rc == 124 else "Tarama başarısız") + (": " + " ".join(tail)[-300:] if tail else ""))
            else:
                rec.update(ok=True, secs=int(time.time() - t0), **summarize(rep))
        except Exception as e:  # noqa: BLE001
            rec.update(ok=False, error=str(e)[:300])
        store(name, rec)
        if rec.get("ok"):
            c = rec["counts"]
            core.audit_sys("imaj.tarama", f"{name}: {c['critical']} kritik, {c['high']} yüksek")
        st["name"] = None

    async def api_start(request):
        name = request.match_info["name"]
        if not await core.known_container(name):
            return F.bad("Geçersiz servis.")
        if st["name"]:
            return F.bad(f"Şu an {st['name']} taranıyor; bitmesini bekleyin.", 409)
        ps = await core.docker_ps()
        c = next((x for x in ps if x.get("Names") == name), None)
        image = (c or {}).get("Image") or ""
        if not image:
            return F.bad("İmaj bulunamadı.")
        st["name"] = name
        st["task"] = asyncio.create_task(scan(name, image))
        core.audit(request, "imaj.tarama_baslat", f"{name} ({image})")
        return web.json_response({"ok": True, "running": True})

    async def api_get(request):
        name = request.match_info["name"]
        return web.json_response({"running": st["name"] == name, "busy": st["name"], "result": results().get(name)})

    r.add_post("/api/svcscan/{name}", api_start)
    r.add_get("/api/svcscan/{name}", api_get)

    async def ctx(app_):
        yield
        if st["task"] and not st["task"].done():
            st["task"].cancel()
            await core.run("docker", "rm", "-f", RUN_NAME, timeout=30)

    app.cleanup_ctx.append(ctx)
