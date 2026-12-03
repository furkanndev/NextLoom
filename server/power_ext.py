"""NextLoom - Donanim, guc ve UPS politikasi: dusuk pil otomatik kapatma, pil sarj siniri, CPU governor, kapak ayari ve SMART testi."""

from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path

try:
    from aiohttp import web
except ImportError:  # Windows test ortaminda aiohttp olmayabilir
    web = None  # type: ignore[assignment]

UPS_DEFAULTS = {
    "enabled": False,
    "warn_on_ac_loss": True,
    "stop_containers": True,
    "stop_containers_pct": 30,
    "shutdown_pct": 15,
    "grace_sec": 60,
}

_GOV_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
_DRIVE_RE = re.compile(r"^[a-z0-9]{1,16}$")
_KEEP_ON_UPS = {"caddy", "adguardhome", "tailscale"}
_LOGIND_DROPIN = Path("/etc/systemd/logind.conf.d/99-nextloom.conf")
_LOGIND_TEXT = "[Login]\nHandleLidSwitch=ignore\nHandleLidSwitchExternalPower=ignore\nHandleLidSwitchDocked=ignore\n"


def validate_ups_cfg(raw: dict) -> tuple[str | None, dict]:
    if not isinstance(raw, dict):
        return "Geçersiz istek.", {}
    try:
        stop_pct = int(raw.get("stop_containers_pct", UPS_DEFAULTS["stop_containers_pct"]))
        shut_pct = int(raw.get("shutdown_pct", UPS_DEFAULTS["shutdown_pct"]))
        grace = int(raw.get("grace_sec", UPS_DEFAULTS["grace_sec"]))
    except (TypeError, ValueError):
        return "Yüzde ve süre değerleri tam sayı olmalı.", {}
    for k in ("stop_containers_pct", "shutdown_pct", "grace_sec"):
        if isinstance(raw.get(k), bool):
            return "Yüzde ve süre değerleri tam sayı olmalı.", {}
    if not 5 <= shut_pct <= 50:
        return "Otomatik kapatma pil eşiği %5 ile %50 arasında olmalı.", {}
    if not 10 <= stop_pct <= 80:
        return "Konteyner durdurma eşiği %10 ile %80 arasında olmalı.", {}
    if stop_pct <= shut_pct:
        return "Konteyner durdurma eşiği kapatma eşiğinden büyük olmalı.", {}
    if not 15 <= grace <= 300:
        return "Bekleme süresi 15 ile 300 saniye arasında olmalı.", {}
    return None, {
        "enabled": bool(raw.get("enabled", False)),
        "warn_on_ac_loss": bool(raw.get("warn_on_ac_loss", True)),
        "stop_containers": bool(raw.get("stop_containers", True)),
        "stop_containers_pct": stop_pct,
        "shutdown_pct": shut_pct,
        "grace_sec": grace,
    }


def eval_ups_step(
    cfg: dict,
    ac_online: bool | None,
    bat_pct: int | None,
    bat_status: str,
    state: dict,
    now: float,
) -> list[str]:
    """Pure UPS state machine transition step. Mutates `state` in place and returns ordered event codes."""
    actions: list[str] = []
    if ac_online is None and bat_pct is None:
        return actions

    on_battery = (ac_online is False) and (bat_status in ("", "Discharging", "Not charging"))
    if not on_battery:
        was_lost = bool(state.get("ac_lost_at"))
        was_armed = bool(state.get("shutdown_at"))
        state["ac_lost_at"] = 0.0
        state["shutdown_at"] = 0.0
        state["shutdown_fired"] = False
        state["containers_stopped"] = False
        state["cancelled_cycle"] = False
        if was_lost or was_armed:
            actions.append("ac_restored")
        return actions

    if not state.get("ac_lost_at"):
        state["ac_lost_at"] = now
        if cfg.get("warn_on_ac_loss", True):
            actions.append("ac_lost")

    if not cfg.get("enabled"):
        return actions

    if (
        cfg.get("stop_containers")
        and bat_pct is not None
        and bat_pct <= int(cfg.get("stop_containers_pct", 30))
        and not state.get("containers_stopped")
    ):
        state["containers_stopped"] = True
        actions.append("stop_containers")

    if bat_pct is not None and bat_pct <= int(cfg.get("shutdown_pct", 15)) and not state.get("cancelled_cycle"):
        if not state.get("shutdown_at"):
            state["shutdown_at"] = now + int(cfg.get("grace_sec", 60))
            actions.append("shutdown_armed")
        elif now >= state["shutdown_at"] and not state.get("shutdown_fired"):
            state["shutdown_fired"] = True
            actions.append("shutdown_now")

    return actions


def parse_smart_details(txt: str) -> dict:
    """Parse smartctl -H -A -l selftest output for ATA and NVMe drives."""
    health = re.search(r"overall-health.*?: (\S+)", txt, re.I)
    realloc = re.search(r"Reallocated_Sector_Ct.*?(\d+)\s*$", txt, re.M)
    hours = re.search(r"(?:Power_On_Hours|Power On Hours:).*?(\d[\d,]*)\s*$", txt, re.M)
    temp = re.search(r"(?:Temperature_Celsius|Temperature:)\s+.*?(\d+)\s*(?:Celsius|C|\(|$)", txt, re.M)
    nvme_wear = re.search(r"Percentage Used:\s*(\d+)%", txt)
    nvme_spare = re.search(r"Available Spare:\s*(\d+)%", txt)
    running = re.search(r"Self-test routine in progress\.+\s*(\d+)% of test remaining", txt, re.I)
    last_line = None
    for ln in txt.splitlines():
        if re.match(r"^#\s*1\s+", ln.strip()):
            last_line = re.sub(r"\s+", " ", ln.strip())[:140]
            break
    hours_val = None
    if hours:
        try:
            hours_val = int(hours.group(1).replace(",", ""))
        except ValueError:
            hours_val = None
    return {
        "health": health.group(1).upper() if health else "bilinmiyor",
        "realloc": int(realloc.group(1)) if realloc else None,
        "hours": hours_val,
        "temp": int(temp.group(1)) if temp else None,
        "nvme_wear_pct": int(nvme_wear.group(1)) if nvme_wear else None,
        "nvme_spare_pct": int(nvme_spare.group(1)) if nvme_spare else None,
        "test_remaining_pct": int(running.group(1)) if running else None,
        "last_test": last_line,
    }


def read_power_sysfs(base: Path = Path("/sys/class/power_supply")) -> tuple[bool | None, int | None, str, dict]:
    """Read AC online state, primary battery %, status, and charge threshold sysfs info."""
    ac_online: bool | None = None
    bat_pct: int | None = None
    bat_status = ""
    bat_limit = {"supported": False, "path": None, "current": None}
    try:
        for p in sorted(base.iterdir()):
            kind = (p / "type").read_text().strip()
            if kind == "Mains":
                ac_online = (p / "online").read_text().strip() == "1"
            elif kind == "Battery" and bat_pct is None:
                bat_pct = int((p / "capacity").read_text().strip())
                bat_status = (p / "status").read_text().strip()
                thr = p / "charge_control_end_threshold"
                if thr.exists():
                    try:
                        bat_limit = {"supported": True, "path": str(thr), "current": int(thr.read_text().strip())}
                    except (OSError, ValueError):
                        bat_limit = {"supported": True, "path": str(thr), "current": None}
    except (OSError, ValueError):
        pass
    return ac_online, bat_pct, bat_status, bat_limit


def read_cpufreq_sysfs(base: Path = Path("/sys/devices/system/cpu")) -> dict:
    avail_p = base / "cpu0" / "cpufreq" / "scaling_available_governors"
    cur_p = base / "cpu0" / "cpufreq" / "scaling_governor"
    if not cur_p.exists():
        return {"supported": False, "available": [], "current": None}
    try:
        avail = avail_p.read_text().split() if avail_p.exists() else []
        cur = cur_p.read_text().strip()
        return {"supported": True, "available": avail, "current": cur}
    except OSError:
        return {"supported": False, "available": [], "current": None}


def read_lid_ignore(dropin: Path = _LOGIND_DROPIN) -> bool:
    try:
        txt = dropin.read_text(encoding="utf-8", errors="replace")
        return "HandleLidSwitch=ignore" in txt
    except OSError:
        return False


def register(app, core) -> None:
    import features as F

    r = app.router
    ups_state = {
        "ac_lost_at": 0.0,
        "shutdown_at": 0.0,
        "shutdown_fired": False,
        "containers_stopped": False,
        "cancelled_cycle": False,
    }

    def ups_cfg() -> dict:
        return {**UPS_DEFAULTS, **(F.settings(core).get("ups") or {})}

    def hw_cfg() -> dict:
        return dict(F.settings(core).get("hw") or {})

    async def apply_battery_limit(pct: int) -> tuple[bool, str]:
        _, _, _, info = read_power_sysfs()
        if not info["supported"] or not info["path"]:
            return False, "Bu donanımda pil şarj sınırı sysfs üzerinden desteklenmiyor."
        rc, out = await F.sh("tee", info["path"], stdin=f"{pct}\n", sudo=True, timeout=8, mut=True)
        if rc != 0:
            return False, out.strip()[:200] or "Pil şarj sınırı yazılamadı."
        return True, ""

    async def apply_governor(gov: str) -> tuple[bool, str]:
        info = read_cpufreq_sysfs()
        if not info["supported"]:
            return False, "Bu sistemde cpufreq desteklenmiyor."
        if gov not in info["available"] or not _GOV_RE.match(gov):
            return False, "Geçersiz güç profili (governor)."
        paths = sorted(str(p) for p in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_governor"))
        if not paths:
            return False, "CPU frekans dosyaları bulunamadı."
        rc, out = await F.sh("tee", *paths, stdin=f"{gov}\n", sudo=True, timeout=10, mut=True)
        if rc != 0:
            return False, out.strip()[:200] or "Güç profili uygulanamadı."
        return True, ""

    async def stop_non_critical_containers() -> list[str]:
        ps, _ = await core.docker_state()
        stopped = []
        for c in ps:
            name = c.get("Names") or ""
            if c.get("State") == "running" and name and name not in _KEEP_ON_UPS:
                rc, _ = await F.sh("docker", "stop", name, timeout=45, mut=True)
                if rc == 0:
                    stopped.append(name)
        return stopped

    async def ups_loop(app_):
        async def loop():
            # Baslangicta kayitli donanim ayarlarini uygula (pil sarj siniri ve governor)
            await asyncio.sleep(5)
            hw = hw_cfg()
            if isinstance(hw.get("battery_limit"), int) and 40 <= hw["battery_limit"] <= 100:
                await apply_battery_limit(hw["battery_limit"])
            if isinstance(hw.get("governor"), str) and _GOV_RE.match(hw["governor"]):
                info = read_cpufreq_sysfs()
                if info["supported"] and hw["governor"] in info["available"]:
                    await apply_governor(hw["governor"])

            while True:
                await asyncio.sleep(20)
                try:
                    cfg = ups_cfg()
                    ac_on, pct, st_txt, _ = read_power_sysfs()
                    acts = eval_ups_step(cfg, ac_on, pct, st_txt, ups_state, time.time())
                    for act in acts:
                        if act == "ac_lost":
                            core.audit_sys("guc.elektrik_kesildi", f"pil %{pct if pct is not None else '?'}")
                            if hasattr(core, "notify_send"):
                                await core.notify_send("Elektrik kesintisi (pilde)", f"Şebeke kesildi; sunucu pilden çalışıyor (%{pct if pct is not None else '?'}).")
                        elif act == "ac_restored":
                            core.audit_sys("guc.elektrik_geldi", f"pil %{pct if pct is not None else '?'}")
                            if hasattr(core, "notify_send"):
                                await core.notify_send("Şebeke geri geldi", f"AC güç yeniden bağlandı (pil %{pct if pct is not None else '?'}).")
                        elif act == "stop_containers":
                            stopped = await stop_non_critical_containers()
                            core.audit_sys("guc.ups_konteyner_durdur", f"pil %{pct}: {', '.join(stopped) or 'yok'}")
                            if hasattr(core, "notify_send"):
                                await core.notify_send("Düşük pil: servisler durduruldu", f"Pil %{pct} seviyesine düştü; {len(stopped)} kritik olmayan servis durduruldu.")
                        elif act == "shutdown_armed":
                            core.audit_sys("guc.ups_kapanma_hazir", f"pil %{pct}, {cfg['grace_sec']} sn içinde kapanacak")
                            if hasattr(core, "notify_send"):
                                await core.notify_send("ACİL: Düşük pil kapanması", f"Pil %{pct}. {cfg['grace_sec']} saniye içinde sunucu güvenle kapatılacak (panelden iptal edilebilir).")
                        elif act == "shutdown_now":
                            core.audit_sys("guc.ups_kapanma", f"pil %{pct}")
                            await F.sh("systemctl", "poweroff", sudo=True, timeout=15, mut=True)
                except Exception as e:  # noqa: BLE001
                    core.audit_sys("guc.ups_hata", type(e).__name__)

        t = asyncio.create_task(loop())
        yield
        t.cancel()

    app.cleanup_ctx.append(ups_loop)

    async def api_hw_get(request):
        ac_on, pct, st_txt, bat_limit = read_power_sysfs()
        gov = read_cpufreq_sysfs()
        hw = hw_cfg()
        rem = max(0, int(ups_state["shutdown_at"] - time.time())) if ups_state["shutdown_at"] else 0
        return web.json_response({
            "ac_online": ac_on,
            "battery_pct": pct,
            "battery_status": st_txt,
            "ups": ups_cfg(),
            "ups_state": {
                "on_battery": bool(ups_state["ac_lost_at"]),
                "shutdown_in": rem,
                "containers_stopped": ups_state["containers_stopped"],
                "cancelled_cycle": ups_state["cancelled_cycle"],
            },
            "battery_limit": {**bat_limit, "saved": hw.get("battery_limit")},
            "governor": {**gov, "saved": hw.get("governor")},
            "lid_ignore": read_lid_ignore(),
        })

    async def api_ups_set(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        err, cfg = validate_ups_cfg(b)
        if err:
            return F.bad(err)
        s = F.settings(core)
        s["ups"] = cfg
        F.save_settings(core, s)
        core.audit(request, "guc.ups_ayar", f"etkin={cfg['enabled']} kapat=%{cfg['shutdown_pct']}")
        return web.json_response({"ok": True})

    async def api_ups_cancel(request):
        ups_state["shutdown_at"] = 0.0
        ups_state["shutdown_fired"] = False
        ups_state["cancelled_cycle"] = True
        core.audit(request, "guc.ups_iptal", "düşük pil kapanması iptal edildi")
        return web.json_response({"ok": True})

    async def api_bat_limit_set(request):
        try:
            b = await request.json()
            limit = int(b.get("limit"))
        except Exception:
            return F.bad("Geçersiz sınır değeri.")
        await F.reauth(core, request, str(b.get("password", "")))
        if not 40 <= limit <= 100:
            return F.bad("Şarj sınırı %40 ile %100 arasında olmalı.")
        ok, err = await apply_battery_limit(limit)
        if not ok:
            return F.bad(err, 400)
        s = F.settings(core)
        hw = dict(s.get("hw") or {})
        hw["battery_limit"] = limit
        s["hw"] = hw
        F.save_settings(core, s)
        core.audit(request, "guc.pil_siniri", f"%{limit}")
        return web.json_response({"ok": True})

    async def api_governor_set(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        gov = str(b.get("governor", "")).strip()
        await F.reauth(core, request, str(b.get("password", "")))
        ok, err = await apply_governor(gov)
        if not ok:
            return F.bad(err, 400)
        s = F.settings(core)
        hw = dict(s.get("hw") or {})
        hw["governor"] = gov
        s["hw"] = hw
        F.save_settings(core, s)
        core.audit(request, "guc.islemci_profili", gov)
        return web.json_response({"ok": True})

    async def api_lid_set(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        ignore_lid = bool(b.get("ignore_lid"))
        await F.reauth(core, request, str(b.get("password", "")))
        if ignore_lid:
            await F.sh("mkdir", "-p", str(_LOGIND_DROPIN.parent), sudo=True, timeout=8, mut=True)
            rc, out = await F.sh("tee", str(_LOGIND_DROPIN), stdin=_LOGIND_TEXT, sudo=True, timeout=8, mut=True)
        else:
            rc, out = await F.sh("rm", "-f", str(_LOGIND_DROPIN), sudo=True, timeout=8, mut=True)
        if rc != 0:
            return F.bad(out.strip()[:200] or "logind ayarı yazılamadı.", 403)
        await F.sh("systemctl", "reload", "systemd-logind", sudo=True, timeout=10, mut=True)
        core.audit(request, "guc.kapak_ayari", "uyuma_kapali" if ignore_lid else "varsayilan")
        return web.json_response({"ok": True})

    async def api_smart_status(request):
        rc, out = await F.sh("lsblk", "-d", "-n", "-o", "NAME,TYPE,ROTA,SIZE,MODEL", timeout=8)
        drives = [c[0] for c in (ln.split() for ln in out.splitlines()) if len(c) >= 2 and c[1] == "disk"] if rc == 0 else []
        rc_s, _ = await F.sh("which", "smartctl", timeout=4)
        rows = []
        if rc_s == 0:
            for d in drives[:4]:
                if not _DRIVE_RE.match(d):
                    continue
                _, o2 = await F.sh("smartctl", "-H", "-A", "-l", "selftest", f"/dev/{d}", sudo=True, timeout=25)
                rows.append({"name": d, **parse_smart_details(o2)})
        return web.json_response({"installed": rc_s == 0, "drives": rows})

    async def api_smart_test(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        drive = str(b.get("drive", "")).strip()
        kind = str(b.get("kind", "short")).strip()
        if not _DRIVE_RE.match(drive) or kind not in ("short", "long"):
            return F.bad("Geçersiz disk veya test türü.")
        await F.reauth(core, request, str(b.get("password", "")))
        rc_d, out_d = await F.sh("lsblk", "-d", "-n", "-o", "NAME,TYPE", timeout=6)
        valid_drives = {c[0] for c in (ln.split() for ln in out_d.splitlines()) if len(c) >= 2 and c[1] == "disk"} if rc_d == 0 else set()
        if drive not in valid_drives and not F.DRYRUN:
            return F.bad("Sürücü bulunamadı.", 404)
        rc, out = await F.sh("smartctl", "-t", kind, f"/dev/{drive}", sudo=True, timeout=15, mut=True)
        if rc not in (0, 4) and not F.DRYRUN:
            return F.bad(out.strip()[-200:] or "SMART testi başlatılamadı.", 400)
        core.audit(request, "sistem.smart_test", f"/dev/{drive} ({kind})")
        return web.json_response({"ok": True, "output": out.strip()[-200:]})

    r.add_get("/api/power/hw", api_hw_get)
    r.add_post("/api/power/ups", api_ups_set)
    r.add_post("/api/power/ups/cancel", api_ups_cancel)
    r.add_post("/api/power/battery-limit", api_bat_limit_set)
    r.add_post("/api/power/governor", api_governor_set)
    r.add_post("/api/power/lid", api_lid_set)
    r.add_get("/api/system/smart/status", api_smart_status)
    r.add_post("/api/system/smart/test", api_smart_test)
