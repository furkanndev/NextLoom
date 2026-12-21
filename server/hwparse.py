"""Donanim bilgisi ayristiricilari (saf fonksiyonlar; komut calistirmaz, testler Windows'ta da kosar).

Kaynaklar: lscpu, /proc/cpuinfo, /proc/stat, /proc/meminfo, dmidecode -t memory, lsblk -J, lspci,
/sys/class/dmi/id, /sys/class/hwmon, /sys/class/net. Seri numarasi ve MAC adresi bilerek okunmaz.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

# Ureticinin doldurmadigi alanlarda gorulen yer tutucular
_JUNK = {
    "", "unknown", "not specified", "not provided", "not available", "not applicable", "none", "n/a", "na",
    "to be filled by o.e.m.", "to be filled by oem", "default string", "system manufacturer", "system product name",
    "system version", "base board manufacturer", "base board product name", "o.e.m.", "oem", "0", "undefined",
    "123456789", "9876543210", "type1productconfigid", "default", "x.x",
}


def clean(v) -> str | None:
    """Bos ya da yer tutucu degeri None yapar, bosluklari kirpar."""
    if v is None:
        return None
    s = " ".join(str(v).split())
    return None if s.lower() in _JUNK else s


def _num(v: str) -> float | None:
    try:
        return float(v.strip().replace(",", "."))
    except (ValueError, AttributeError):
        return None


def _read(p: Path) -> str | None:
    try:
        return p.read_text(errors="replace")
    except OSError:
        return None


# ---------- islemci ----------

def parse_lscpu(text: str) -> dict:
    kv: dict[str, str] = {}
    for line in (text or "").splitlines():
        k, sep, v = line.partition(":")
        if sep:
            kv[k.strip()] = v.strip()
    if not kv:
        return {}
    out: dict = {}
    if clean(kv.get("Model name")):
        out["model"] = clean(kv["Model name"])
    if kv.get("Vendor ID"):
        out["vendor"] = kv["Vendor ID"]
    if kv.get("Architecture"):
        out["arch"] = kv["Architecture"]
    threads = _num(kv.get("CPU(s)", ""))
    cps, sockets = _num(kv.get("Core(s) per socket", "")), _num(kv.get("Socket(s)", ""))
    if threads:
        out["threads"] = int(threads)
    if cps and sockets:
        out["cores"], out["sockets"] = int(cps * sockets), int(sockets)
    for key, name in (("CPU max MHz", "max_mhz"), ("CPU min MHz", "min_mhz")):
        n = _num(kv.get(key, ""))
        if n:
            out[name] = int(round(n))
    if kv.get("Virtualization"):
        out["virt"] = kv["Virtualization"]
    cache = {}
    for lvl in ("L1d", "L1i", "L2", "L3"):
        v = kv.get(f"{lvl} cache")
        if v:
            cache[lvl] = re.sub(r"\s*\(.*\)$", "", v)
    if cache:
        out["cache"] = cache
    return out


def cpu_model_from_cpuinfo(text: str) -> str | None:
    """x86'da 'model name', ARM kartlarda (Raspberry Pi) 'Model' ya da 'Hardware' satiri."""
    found: dict[str, str] = {}
    for line in (text or "").splitlines():
        k, sep, v = line.partition(":")
        k = k.strip()
        if sep and k in ("model name", "Model", "Hardware") and k not in found and clean(v):
            found[k] = clean(v)
    return found.get("model name") or found.get("Model") or found.get("Hardware")


def parse_cpu_stat(text: str) -> dict[int, tuple[int, int]]:
    """/proc/stat cpuN satirlari -> {N: (toplam, bosta)}; guest alanlari user icinde oldugu icin sayilmaz."""
    out: dict[int, tuple[int, int]] = {}
    for line in (text or "").splitlines():
        m = re.match(r"^cpu(\d+)\s+(.*)$", line)
        if not m:
            continue
        try:
            f = [int(x) for x in m.group(2).split()[:8]]
        except ValueError:
            continue
        f += [0] * (8 - len(f))
        out[int(m.group(1))] = (sum(f), f[3] + f[4])
    return out


def core_percents(prev: dict[int, tuple[int, int]], cur: dict[int, tuple[int, int]]) -> list[float]:
    res = []
    for k in sorted(cur):
        pct = 0.0
        if k in prev:
            dt, di = cur[k][0] - prev[k][0], cur[k][1] - prev[k][1]
            if dt > 0 and di >= 0:
                pct = max(0.0, min(100.0, 100.0 * (dt - di) / dt))
        res.append(round(pct, 1))
    return res


# ---------- bellek ----------

def parse_meminfo(text: str) -> dict:
    kb: dict[str, int] = {}
    for line in (text or "").splitlines():
        k, sep, v = line.partition(":")
        if sep:
            try:
                kb[k.strip()] = int(v.split()[0])
            except (ValueError, IndexError):
                pass
    g = lambda k: kb.get(k, 0) * 1024  # noqa: E731
    total = g("MemTotal")
    avail = g("MemAvailable") if "MemAvailable" in kb else g("MemFree") + g("Cached") + g("Buffers")
    return {
        "total": total, "available": avail, "used": max(0, total - avail), "free": g("MemFree"),
        "cache": g("Cached") + g("SReclaimable"), "buffers": g("Buffers"), "shared": g("Shmem"),
        "swap_total": g("SwapTotal"), "swap_used": max(0, g("SwapTotal") - g("SwapFree")), "dirty": g("Dirty"),
    }


def _norm_size(v: str | None) -> str | None:
    v = clean(v)
    if not v or v.lower().startswith(("no module", "not installed")):
        return None
    m = re.match(r"^(\d+)\s*MB$", v)
    if m and int(m.group(1)) % 1024 == 0:
        return f"{int(m.group(1)) // 1024} GB"
    return v


def parse_dmidecode_memory(text: str) -> dict:
    out: dict = {"max_capacity": None, "slots": None, "ecc": None, "modules": []}
    for block in re.split(r"\n\s*\n", text or ""):
        lines = block.splitlines()
        kind = next((ln.strip() for ln in lines if ln.strip() in ("Physical Memory Array", "Memory Device")), None)
        if not kind:
            continue
        kv: dict[str, str] = {}
        for ln in lines:
            if ln.startswith("\t") and not ln.startswith("\t\t"):
                k, sep, v = ln.strip().partition(":")
                if sep:
                    kv[k.strip()] = v.strip()
        if kind == "Physical Memory Array":
            if kv.get("Use", "System Memory") != "System Memory":
                continue
            out["max_capacity"] = out["max_capacity"] or clean(kv.get("Maximum Capacity"))
            n = _num(kv.get("Number Of Devices", ""))
            if n:
                out["slots"] = (out["slots"] or 0) + int(n)
            out["ecc"] = out["ecc"] or clean(kv.get("Error Correction Type"))
            continue
        size = _norm_size(kv.get("Size"))
        if not size:
            continue
        out["modules"].append({
            "locator": clean(kv.get("Locator")) or clean(kv.get("Bank Locator")),
            "size": size,
            "type": clean(kv.get("Type")),
            "form": clean(kv.get("Form Factor")),
            "speed": clean(kv.get("Speed")),
            "configured_speed": clean(kv.get("Configured Memory Speed")) or clean(kv.get("Configured Clock Speed")),
            "manufacturer": clean(kv.get("Manufacturer")),
            "part": clean(kv.get("Part Number")),
        })
    return out


# ---------- diskler, PCI ----------

def parse_lsblk(text: str) -> list[dict]:
    try:
        devs = json.loads(text).get("blockdevices") or []
    except (ValueError, AttributeError):
        return []
    out = []
    for d in devs:
        name = str(d.get("name") or "")
        if d.get("type") not in ("disk", "rom") or not name or name.startswith(("loop", "zram", "ram")):
            continue
        rota = d.get("rota") in (True, 1, "1", "true")
        tran = clean(d.get("tran"))
        if d.get("type") == "rom":
            kind = "DVD"
        elif tran == "nvme" or name.startswith("nvme"):
            kind = "NVMe SSD"
        else:
            kind = ("USB " if tran == "usb" else "") + ("HDD" if rota else "SSD")
        vendor = clean(d.get("vendor"))
        out.append({
            "name": name, "model": clean(d.get("model")), "vendor": None if vendor == "ATA" else vendor,
            "size": str(d.get("size") or "").replace(",", ".") or None, "kind": kind, "tran": tran, "rev": clean(d.get("rev")),
        })
    return out


def parse_lspci(text: str) -> dict:
    gpus: list[str] = []
    nics: dict[str, str] = {}
    for line in (text or "").splitlines():
        m = re.match(r"^(\S+)\s+([^:]+):\s+(.+)$", line.strip())
        if not m:
            continue
        addr, cls, desc = m.group(1), m.group(2), re.sub(r"\s*\((rev|prog-if) [^)]*\)", "", m.group(3)).strip()
        if re.search(r"VGA|3D controller|Display controller", cls):
            gpus.append(desc)
        elif cls in ("Ethernet controller", "Network controller"):
            nics[addr] = desc
    return {"gpus": gpus, "nics": nics}


# ---------- /sys ----------

_CHASSIS = {
    **dict.fromkeys(("8", "9", "10", "14", "31", "32"), "laptop"),
    **dict.fromkeys(("3", "4", "5", "6", "7", "15", "16", "24"), "desktop"),
    **dict.fromkeys(("17", "23", "28", "29"), "server"),
    **dict.fromkeys(("35", "36"), "mini"),
    "13": "all-in-one",
}


def read_dmi(root: Path = Path("/sys/class/dmi/id")) -> dict:
    g = lambda k: clean(_read(root / k))  # noqa: E731
    bios_parts = [p for p in (g("bios_vendor"), g("bios_version")) if p]
    date = g("bios_date")
    bios = " ".join(bios_parts) + (f" ({date})" if date else "") if bios_parts or date else None
    return {
        "vendor": g("sys_vendor"), "product": g("product_name"), "version": g("product_version"),
        "board_vendor": g("board_vendor"), "board": g("board_name"),
        "bios": bios.strip() if bios else None, "chassis": _CHASSIS.get(g("chassis_type") or ""),
    }


def read_sensors(root: Path = Path("/sys/class/hwmon")) -> list[dict]:
    out: list[dict] = []
    try:
        chips = sorted(root.iterdir(), key=lambda p: (len(p.name), p.name))
    except OSError:
        return out
    for d in chips:
        chip = clean(_read(d / "name")) or d.name
        try:
            files = sorted(f.name for f in d.iterdir())
        except OSError:
            continue
        for fn in files:
            m = re.match(r"^(temp|fan)(\d+)_input$", fn)
            if not m:
                continue
            raw = _num(_read(d / fn) or "")
            if raw is None:
                continue
            kind, idx = m.group(1), m.group(2)
            label = clean(_read(d / f"{kind}{idx}_label")) or f"{kind}{idx}"
            if kind == "temp":
                val = round(raw / 1000.0, 1)
                if not 0 < val < 150:   # bagli olmayan sensor 0 ya da sacma deger verir
                    continue
                out.append({"chip": chip, "label": label, "kind": "temp", "value": val})
            else:
                out.append({"chip": chip, "label": label, "kind": "fan", "value": int(raw)})
    return out


_PCI_ADDR = re.compile(r"^[0-9a-f]{4}:([0-9a-f]{2}:[0-9a-f]{2}\.[0-9a-f])$")


def read_net(root: Path = Path("/sys/class/net"), pci_names: dict[str, str] | None = None) -> list[dict]:
    """Yalnizca fiziksel arayuzler (device baglantisi olanlar); docker/veth/kopru/lo elenir."""
    out: list[dict] = []
    try:
        ifaces = sorted(root.iterdir(), key=lambda p: p.name)
    except OSError:
        return out
    for d in ifaces:
        dev = d / "device"
        if not dev.exists():
            continue
        try:
            real = dev.resolve()
        except OSError:
            continue
        drv = dev / "driver"
        driver = drv.resolve().name if drv.exists() else None
        sp = _num(_read(d / "speed") or "")
        bus, model = "other", None
        m = _PCI_ADDR.match(real.name)
        if any(p.startswith("usb") for p in real.parts):
            bus = "usb"
            prod, man = clean(_read(real.parent / "product")), clean(_read(real.parent / "manufacturer"))
            if prod:
                model = prod if not man or man.lower() in prod.lower() else f"{man} {prod}"
        elif m:
            bus = "pci"
            model = (pci_names or {}).get(m.group(1))
        out.append({
            "name": d.name,
            "kind": "wifi" if (d / "wireless").exists() or (d / "phy80211").exists() else "ethernet",
            "driver": driver, "speed": int(sp) if sp and sp > 0 else None,
            "state": clean(_read(d / "operstate")) or "unknown", "model": model, "bus": bus,
        })
    return out
