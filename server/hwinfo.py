"""NextLoom - donanim bilgisi uclari (Genel Bakis > Donanim karti ve gosterge pencereleri).

Yavas ya da sudo isteyen okumalar (lscpu, dmidecode, lspci) 10 dakika, diskler (takilip
cikarilabilir) 30 saniye onbellekte tutulur; 5 saniyelik metrik yoluna hic girmez. Bir kaynak yoksa
(sanal makine, WSL, parolasiz sudo yok, ARM) o alan bos gelir, uc hata vermez.
"""
import asyncio
import os
import re
import socket
import time
from pathlib import Path

from aiohttp import web

import features as F
from hwparse import (core_percents, cpu_model_from_cpuinfo, parse_cpu_stat, parse_dmidecode_memory, parse_lsblk,
                     parse_lscpu, parse_lspci, parse_meminfo, read_dmi, read_net, read_sensors)

PROC = Path("/proc")
SYS_CPU = Path("/sys/devices/system/cpu")
OS_RELEASE = Path("/etc/os-release")
STATIC_TTL = 600
DISK_TTL = 30


def _read(p: Path) -> str:
    try:
        return p.read_text(errors="replace")
    except OSError:
        return ""


def _core_mhz(ids: list[int]) -> list[int | None]:
    out: list[int | None] = []
    for i in ids:
        try:
            out.append(int(_read(SYS_CPU / f"cpu{i}" / "cpufreq" / "scaling_cur_freq").strip()) // 1000)
        except ValueError:
            out.append(None)
    if any(v is not None for v in out):
        return out
    # cpufreq yoksa (bazi sanal makineler) /proc/cpuinfo'daki "cpu MHz" satirlari
    mhz = [int(float(m)) for m in re.findall(r"^cpu MHz\s*:\s*([\d.]+)", _read(PROC / "cpuinfo"), re.M)]
    return mhz[:len(ids)] if len(mhz) >= len(ids) else [None] * len(ids)


def register(app, core):
    cache = {"static": None, "static_t": 0.0, "disks": None, "disks_t": 0.0}
    lock = asyncio.Lock()
    live = {"prev": None, "t": 0.0, "last": None}

    async def build_static() -> dict:
        rc, out = await F.sh("lscpu", timeout=8)
        cpu = parse_lscpu(out) if rc == 0 else {}
        if not cpu.get("model"):
            m = cpu_model_from_cpuinfo(_read(PROC / "cpuinfo"))
            if m:
                cpu["model"] = m
        cpu.setdefault("threads", os.cpu_count())
        cpu.setdefault("arch", os.uname().machine)
        rc, out = await F.sh("dmidecode", "-t", "memory", sudo=True, timeout=10)
        memory = parse_dmidecode_memory(out if rc == 0 else "")
        rc, out = await F.sh("lspci", timeout=8)
        pci = parse_lspci(out if rc == 0 else "")
        try:
            osname = re.search(r'PRETTY_NAME="([^"]+)"', _read(OS_RELEASE)).group(1)
        except AttributeError:
            osname = None
        u = os.uname()
        return {"cpu": cpu, "memory": memory, "gpus": pci["gpus"], "pci_nics": pci["nics"], "machine": read_dmi(),
                "os": osname, "kernel": u.release, "hostname": socket.gethostname()}

    async def get_static() -> dict:
        async with lock:
            now = time.time()
            if cache["static"] is None or now - cache["static_t"] > STATIC_TTL:
                cache["static"], cache["static_t"] = await build_static(), now
            if cache["disks"] is None or now - cache["disks_t"] > DISK_TTL:
                rc, out = await F.sh("lsblk", "-d", "-J", "-o", "NAME,TYPE,ROTA,SIZE,MODEL,VENDOR,TRAN,REV", timeout=8)
                cache["disks"], cache["disks_t"] = (parse_lsblk(out) if rc == 0 else []), now
            return cache["static"]

    async def api_hardware(request):
        st = await get_static()
        mem = parse_meminfo(_read(PROC / "meminfo"))
        try:
            boot = int(time.time() - float(_read(PROC / "uptime").split()[0]))
        except (ValueError, IndexError):
            boot = None
        body = {k: v for k, v in st.items() if k != "pci_nics"}
        body["memory"] = {**st["memory"], "total": mem["total"]}
        body["disks"] = cache["disks"]
        body["net"] = read_net(pci_names=st["pci_nics"])   # hiz/durum degisir, her istekte okunur
        body["boot"] = boot
        return web.json_response(body)

    async def api_cpu_live(request):
        now = time.time()
        if live["last"] is not None and now - live["t"] < 0.8:   # iki sekme ayni anda sorarsa sayac farki anlamsiz kalmasin
            return web.json_response(live["last"])
        cur = parse_cpu_stat(_read(PROC / "stat"))
        prev = live["prev"]
        if prev is None or now - live["t"] > 15:
            await asyncio.sleep(0.3)
            prev, cur = cur, parse_cpu_stat(_read(PROC / "stat"))
            now = time.time()
        ids = sorted(cur)
        st = cache["static"] or {}
        try:
            load = [round(x, 2) for x in os.getloadavg()]
        except OSError:
            load = None
        res = {"cores": core_percents(prev, cur), "mhz": _core_mhz(ids), "load": load, "ncpu": len(ids),
               "max_mhz": (st.get("cpu") or {}).get("max_mhz"), "governor": _read(SYS_CPU / "cpu0" / "cpufreq" / "scaling_governor").strip() or None}
        live.update(prev=cur, t=now, last=res)
        return web.json_response(res)

    async def api_mem_live(request):
        return web.json_response(parse_meminfo(_read(PROC / "meminfo")))

    async def api_sensors(request):
        return web.json_response({"sensors": read_sensors()})

    r = app.router
    r.add_get("/api/system/hardware", api_hardware)
    r.add_get("/api/system/cpu-live", api_cpu_live)
    r.add_get("/api/system/mem-live", api_mem_live)
    r.add_get("/api/system/sensors", api_sensors)
