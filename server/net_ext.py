"""NextLoom - Ag cihazi tarayici (LAN/ARP + WoL), SSH anahtar yoneticisi, canli gunluk gezgini ve Cron duzenleyici."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import ipaddress
import json
import os
import re
import secrets
import socket
import time
from pathlib import Path

try:
    from aiohttp import WSMsgType, web
except ImportError:
    WSMsgType = web = None  # type: ignore[assignment]

import qr as QR

_MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$")
_SSH_TYPES = {
    "ssh-ed25519",
    "ssh-rsa",
    "ecdsa-sha2-nistp256",
    "ecdsa-sha2-nistp384",
    "ecdsa-sha2-nistp521",
    "sk-ssh-ed25519@openssh.com",
    "sk-ecdsa-sha2-nistp256@openssh.com",
}
_UNIT_RE = re.compile(r"^[A-Za-z0-9_.@-]{1,80}$")
_CRON_MACROS = {"@hourly", "@daily", "@weekly", "@monthly", "@yearly", "@annually", "@reboot"}
_CRON_FIELD_RE = re.compile(r"^[0-9*/,-]+$")
_NL_TAG_RE = re.compile(r"^#\s*nextloom:id=([a-z0-9]{4,16})(?:;label=(.*))?$")

_OUI = {
    "b8:27:eb": "Raspberry Pi", "dc:a6:32": "Raspberry Pi", "e4:5f:01": "Raspberry Pi", "2c:cf:67": "Raspberry Pi",
    "00:1a:11": "Google", "f4:f5:d8": "Google", "3c:5a:b4": "Google", "54:60:09": "Google",
    "00:17:f2": "Apple", "a4:83:e7": "Apple", "f0:18:98": "Apple", "dc:a9:04": "Apple", "3c:22:fb": "Apple",
    "ac:bc:32": "Apple", "bc:d0:74": "Apple", "28:cf:e9": "Apple", "8c:85:90": "Apple",
    "00:16:3e": "Xen/VM", "52:54:00": "QEMU/KVM", "00:0c:29": "VMware", "08:00:27": "VirtualBox",
    "00:11:32": "Synology", "24:5e:be": "QNAP",
    "18:b4:30": "Nest", "74:da:38": "Edimax", "50:c7:bf": "TP-Link", "98:da:c4": "TP-Link", "b0:be:76": "TP-Link",
    "04:d4:c4": "ASUS", "2c:fd:a1": "ASUS", "ac:9e:17": "ASUS", "38:d5:47": "ASUS",
    "78:11:dc": "Xiaomi", "64:cc:2e": "Xiaomi", "f8:a4:5f": "Xiaomi",
    "24:0a:c4": "Espressif", "30:ae:a4": "Espressif", "c4:4f:33": "Espressif", "7c:9e:bd": "Espressif",
    "74:ac:b9": "Ubiquiti", "f0:9f:c2": "Ubiquiti", "e0:63:da": "Ubiquiti",
    "48:a9:8a": "MikroTik", "dc:2c:6e": "MikroTik", "b8:69:f4": "MikroTik",
    "00:e0:4c": "Realtek", "80:fa:5b": "Clevo/Laptop", "e8:6a:64": "TP-Link",
    "00:1e:c2": "Apple", "d4:3d:7e": "Micro-Star (MSI)", "d8:cb:8a": "MSI",
    "a8:5e:45": "ASUS", "00:1b:21": "Intel", "94:e9:79": "Intel", "a4:4c:c8": "Dell", "d4:be:d9": "Dell",
    "3c:a8:2a": "HP", "98:e7:f4": "HP", "54:e1:ad": "Lenovo", "98:fa:9b": "Lenovo",
    "00:12:fb": "Samsung", "bc:14:ef": "Samsung", "cc:07:ab": "Samsung", "50:32:75": "Samsung",
    "00:1e:75": "LG", "a8:23:fe": "LG", "00:24:be": "Sony", "f0:bf:97": "Sony",
}


def norm_mac(mac: str) -> str:
    clean = re.sub(r"[:-]", "", str(mac or "").strip().lower())
    if len(clean) != 12 or not re.match(r"^[0-9a-f]{12}$", clean):
        return ""
    return ":".join(clean[i:i + 2] for i in range(0, 12, 2))


def lookup_oui(mac: str) -> str:
    m = norm_mac(mac)
    return _OUI.get(m[:8], "") if m else ""


def parse_ip_neigh(json_text: str) -> list[dict]:
    try:
        arr = json.loads(json_text or "[]")
    except ValueError:
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for row in arr:
        if not isinstance(row, dict):
            continue
        ip = str(row.get("dst") or "")
        mac = norm_mac(str(row.get("lladdr") or ""))
        dev = str(row.get("dev") or "")
        states = row.get("state") or []
        if not ip or not mac or dev.startswith(("docker", "br-", "veth", "virbr", "lo")):
            continue
        if any(s in ("FAILED", "INCOMPLETE", "NOARP") for s in states):
            continue
        if ":" in ip:  # IPv4 odaklı sade liste
            continue
        if mac in seen:
            continue
        seen.add(mac)
        out.append({
            "ip": ip,
            "mac": mac,
            "dev": dev,
            "state": ",".join(states),
            "vendor": lookup_oui(mac),
        })
    out.sort(key=lambda x: tuple(int(p) for p in x["ip"].split(".")) if re.match(r"^\d+\.\d+\.\d+\.\d+$", x["ip"]) else (999,))
    return out


def merge_lan_devices(db: dict[str, dict], live: list[dict], now: int | None = None) -> tuple[dict[str, dict], list[dict], int]:
    """Canli ARP sonuclarini kayitli cihaz gecmisiyle birlestirir; gizlenenleri ayiklar."""
    ts = int(time.time()) if now is None else now
    new_db = {k: dict(v) for k, v in (db or {}).items() if isinstance(v, dict)}
    live_macs: set[str] = set()
    rows: list[dict] = []
    hidden_count = 0

    for item in live:
        mac = item["mac"]
        live_macs.add(mac)
        prev = new_db.get(mac)
        if prev and prev.get("hidden"):
            hidden_count += 1
            continue
        rec = dict(prev) if prev else {"first_seen": ts, "known": False, "label": ""}
        rec.update({"last_seen": ts, "last_ip": item["ip"], "vendor": item["vendor"] or rec.get("vendor", "")})
        new_db[mac] = rec
        rows.append({
            **item,
            "label": rec.get("label", ""),
            "known": bool(rec.get("known")),
            "first_seen": rec.get("first_seen", ts),
            "last_seen": ts,
            "online": True,
        })

    for mac, prev in new_db.items():
        if mac in live_macs:
            continue
        if prev.get("hidden"):
            hidden_count += 1
            continue
        rows.append({
            "ip": prev.get("last_ip", ""),
            "mac": mac,
            "dev": "",
            "state": "OFFLINE",
            "vendor": prev.get("vendor", ""),
            "label": prev.get("label", ""),
            "known": bool(prev.get("known")),
            "first_seen": prev.get("first_seen", ts),
            "last_seen": prev.get("last_seen", 0),
            "online": False,
        })

    rows.sort(key=lambda x: (not x["online"], not x["known"], x["ip"]))
    return new_db, rows[:200], hidden_count


def delete_lan_device(
    db: dict[str, dict], mac: str, live_macs: set[str] | None = None, now: int | None = None
) -> tuple[dict[str, dict], bool, bool]:
    """Cevrimdisi cihazi kayittan siler; canli ARP'taki cihazi otomatik geri gelmemesi icin gizler."""
    m = norm_mac(mac)
    new_db = {k: dict(v) for k, v in (db or {}).items() if isinstance(v, dict)}
    if not m:
        return new_db, False, False
    is_live = m in (live_macs or set())
    if m not in new_db and not is_live:
        return new_db, False, False
    ts = int(time.time()) if now is None else now
    if is_live:
        new_db[m] = {"hidden": True, "hidden_at": ts}
        return new_db, True, True
    new_db.pop(m, None)
    return new_db, True, False


def clear_offline_lan_devices(db: dict[str, dict], live_macs: set[str] | None = None) -> tuple[dict[str, dict], int]:
    """Canli ARP'ta olmayan ve gizlenmemis tum cihaz kayitlarini siler."""
    live_set = live_macs or set()
    new_db: dict[str, dict] = {}
    removed = 0
    for mac, rec in (db or {}).items():
        if not isinstance(rec, dict):
            continue
        if not rec.get("hidden") and mac not in live_set:
            removed += 1
            continue
        new_db[mac] = dict(rec)
    return new_db, removed


def unhide_lan_devices(db: dict[str, dict]) -> tuple[dict[str, dict], int]:
    """Silinirken gizlenen canli cihaz kayitlarini temizler; sonraki taramada yeniden kesfedilirler."""
    new_db: dict[str, dict] = {}
    restored = 0
    for mac, rec in (db or {}).items():
        if not isinstance(rec, dict):
            continue
        if rec.get("hidden"):
            restored += 1
            continue
        new_db[mac] = dict(rec)
    return new_db, restored


def ssh_fingerprint(blob_b64: str) -> str:
    raw = base64.b64decode(blob_b64, validate=True)
    digest = hashlib.sha256(raw).digest()
    return "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")


def validate_ssh_pubkey(line: str) -> tuple[str | None, dict]:
    s = str(line or "").strip()
    if not s or "\n" in s or "\r" in s or "\x00" in s or len(s) > 16384:
        return "Geçersiz SSH anahtarı satırı.", {}
    parts = s.split(None, 2)
    if len(parts) < 2:
        return "SSH anahtarı 'tip anahtar [açıklama]' biçiminde olmalı.", {}
    ktype, blob = parts[0], parts[1]
    comment = parts[2].strip()[:80] if len(parts) > 2 else ""
    if ktype not in _SSH_TYPES:
        return f"Desteklenmeyen anahtar türü: {ktype}", {}
    try:
        fp = ssh_fingerprint(blob)
    except Exception:
        return "SSH anahtarı base64 biçimi geçersiz.", {}
    clean_line = f"{ktype} {blob}" + (f" {comment}" if comment else "")
    return None, {"type": ktype, "blob": blob, "comment": comment, "fingerprint": fp, "line": clean_line}


def parse_ssh_keys(text: str) -> list[dict]:
    out = []
    for idx, ln in enumerate((text or "").splitlines()):
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        err, info = validate_ssh_pubkey(s)
        if not err:
            out.append({
                "index": idx,
                "type": info["type"],
                "comment": info["comment"],
                "fingerprint": info["fingerprint"],
                "preview": info["blob"][:18] + "..." + info["blob"][-10:] if len(info["blob"]) > 32 else info["blob"],
            })
    return out


def validate_cron_entry(schedule: str, command: str, label: str = "") -> tuple[str | None, dict]:
    sch = re.sub(r"\s+", " ", str(schedule or "").strip())
    cmd = str(command or "").strip()
    lbl = re.sub(r"[;\r\n]", " ", str(label or "").strip())[:40]
    if sch not in _CRON_MACROS:
        fields = sch.split(" ")
        if len(fields) != 5 or not all(_CRON_FIELD_RE.match(f) for f in fields):
            return "Zamanlama 5 alanlı cron ifadesi (örn. '0 3 * * *') veya @daily/@hourly/@reboot olmalı.", {}
    if not cmd or len(cmd) > 300 or any(c in cmd for c in ("\n", "\r", "\x00")):
        return "Komut boş olamaz, tek satır ve en fazla 300 karakter olmalı.", {}
    return None, {"schedule": sch, "command": cmd, "label": lbl}


def parse_nextloom_crons(text: str) -> list[dict]:
    lines = (text or "").splitlines()
    out = []
    i = 0
    while i < len(lines):
        m = _NL_TAG_RE.match(lines[i].strip())
        if m and i + 1 < len(lines):
            eid = m.group(1)
            lbl = (m.group(2) or "").strip()
            raw_job = lines[i + 1].strip()
            enabled = True
            if raw_job.startswith("#DISABLED# "):
                enabled = False
                raw_job = raw_job[len("#DISABLED# "):].strip()
            if raw_job.startswith("@"):
                parts = raw_job.split(None, 1)
                sch, cmd = (parts[0], parts[1]) if len(parts) == 2 else (raw_job, "")
            else:
                parts = raw_job.split(None, 5)
                sch, cmd = (" ".join(parts[:5]), parts[5]) if len(parts) == 6 else ("", raw_job)
            out.append({"id": eid, "label": lbl, "schedule": sch, "command": cmd, "enabled": enabled})
            i += 2
            continue
        i += 1
    return out


def upsert_nextloom_cron(text: str, entry_id: str, schedule: str, command: str, label: str, enabled: bool = True) -> str:
    cleaned = delete_nextloom_cron(text, entry_id)
    lines = [ln for ln in cleaned.splitlines()]
    tag = f"# nextloom:id={entry_id};label={label}"
    job = ("" if enabled else "#DISABLED# ") + f"{schedule} {command}"
    lines.extend([tag, job])
    return "\n".join(lines).rstrip("\n") + "\n"


def delete_nextloom_cron(text: str, entry_id: str) -> str:
    lines = (text or "").splitlines()
    out = []
    i = 0
    while i < len(lines):
        m = _NL_TAG_RE.match(lines[i].strip())
        if m and m.group(1) == entry_id:
            i += 2
            continue
        out.append(lines[i])
        i += 1
    return ("\n".join(out).rstrip("\n") + "\n") if out else ""


def send_wol_magic(mac: str, ip: str = "") -> None:
    m = norm_mac(mac)
    if not m:
        raise ValueError("Geçersiz MAC adresi.")
    raw = bytes.fromhex(m.replace(":", ""))
    pkt = b"\xff" * 6 + raw * 16
    targets = ["255.255.255.255"]
    if re.match(r"^\d+\.\d+\.\d+\.\d+$", ip or ""):
        parts = ip.split(".")
        targets.append(f"{parts[0]}.{parts[1]}.{parts[2]}.255")
    for dst in dict.fromkeys(targets):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.sendto(pkt, (dst, 9))
        finally:
            s.close()


def register(app, core) -> None:
    import features as F

    r = app.router
    dev_file: Path = core.DATA / "lan_devices.json"
    ssh_auth_file: Path = Path.home() / ".ssh" / "authorized_keys"

    def _load_devs() -> dict[str, dict]:
        try:
            d = json.loads(dev_file.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_devs(d: dict[str, dict]) -> None:
        core.DATA.mkdir(parents=True, exist_ok=True)
        tmp = dev_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(dev_file)

    async def _scan_subnet() -> None:
        rc, out = await F.sh("ip", "route", "get", "1.1.1.1", timeout=5)
        m = re.search(r"src (\d+\.\d+\.\d+)\.\d+", out)
        if rc != 0 or not m:
            return
        prefix = m.group(1)
        sem = asyncio.Semaphore(32)

        async def ping_one(host: str) -> None:
            async with sem:
                await F.sh("ping", "-c", "1", "-W", "1", host, timeout=3)

        await asyncio.gather(*(ping_one(f"{prefix}.{i}") for i in range(1, 255)))

    async def _live_neigh() -> list[dict]:
        if F.DRYRUN:
            return []
        rc, out = await F.sh("ip", "-j", "neigh", "show", timeout=6)
        return parse_ip_neigh(out) if rc == 0 else []

    async def api_devices_get(request):
        if request.query.get("scan") == "1" and not F.DRYRUN:
            await _scan_subnet()
        live = await _live_neigh()
        new_db, rows, hidden_count = merge_lan_devices(_load_devs(), live)
        _save_devs(new_db)
        return web.json_response({"devices": rows, "hidden_count": hidden_count})

    async def api_device_label(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        mac = norm_mac(str(b.get("mac", "")))
        if not mac:
            return F.bad("Geçersiz MAC adresi.")
        db = _load_devs()
        rec = db.get(mac) or {"first_seen": int(time.time()), "last_seen": 0, "last_ip": ""}
        rec.pop("hidden", None)
        rec.pop("hidden_at", None)
        rec["label"] = str(b.get("label") or "").strip()[:50]
        rec["known"] = bool(b.get("known", True))
        db[mac] = rec
        _save_devs(db)
        core.audit(request, "ag.cihaz_etiket", f"{mac} -> {rec['label'] or '-'}")
        return web.json_response({"ok": True})

    async def api_device_delete(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        live_macs = {x["mac"] for x in await _live_neigh()}
        db = _load_devs()
        if b.get("offline"):
            new_db, removed = clear_offline_lan_devices(db, live_macs)
            _save_devs(new_db)
            core.audit(request, "ag.cihaz_temizle", f"{removed} çevrimdışı cihaz")
            return web.json_response({"ok": True, "removed": removed})
        mac = norm_mac(str(b.get("mac", "")))
        if not mac:
            return F.bad("Geçersiz MAC adresi.")
        new_db, ok, hidden = delete_lan_device(db, mac, live_macs)
        if not ok:
            return F.bad("Cihaz bulunamadı.", 404)
        _save_devs(new_db)
        core.audit(request, "ag.cihaz_sil", mac)
        return web.json_response({"ok": True, "hidden": hidden})

    async def api_device_unhide(request):
        new_db, restored = unhide_lan_devices(_load_devs())
        _save_devs(new_db)
        core.audit(request, "ag.cihaz_geri_yukle", f"{restored} cihaz")
        return web.json_response({"ok": True, "restored": restored})

    async def api_wol(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        mac = norm_mac(str(b.get("mac", "")))
        if not mac:
            return F.bad("Geçersiz MAC adresi.")
        ip = str(b.get("ip") or "").strip()
        if not F.DRYRUN:
            send_wol_magic(mac, ip)
        core.audit(request, "ag.wol", f"{mac} {ip}".strip())
        return web.json_response({"ok": True})

    # ---- SSH anahtarlari
    async def api_ssh_keys_get(request):
        try:
            txt = ssh_auth_file.read_text(encoding="utf-8", errors="replace") if ssh_auth_file.exists() else ""
        except OSError:
            txt = ""
        return web.json_response({"keys": parse_ssh_keys(txt), "path": str(ssh_auth_file)})

    async def api_ssh_keys_add(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        err, info = validate_ssh_pubkey(b.get("key", ""))
        if err:
            return F.bad(err)
        await F.reauth(core, request, str(b.get("password", "")))
        ssh_dir = ssh_auth_file.parent
        ssh_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(ssh_dir, 0o700)
        cur_txt = ssh_auth_file.read_text(encoding="utf-8", errors="replace") if ssh_auth_file.exists() else ""
        existing = parse_ssh_keys(cur_txt)
        if any(k["fingerprint"] == info["fingerprint"] for k in existing):
            return F.bad("Bu SSH anahtarı zaten kayıtlı.", 409)
        new_txt = cur_txt.rstrip("\n") + ("\n" if cur_txt.strip() else "") + info["line"] + "\n"
        tmp = ssh_auth_file.with_suffix(".tmp")
        tmp.write_text(new_txt, encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(ssh_auth_file)
        core.audit(request, "guvenlik.ssh_anahtar_ekle", info["fingerprint"])
        return web.json_response({"ok": True, "fingerprint": info["fingerprint"]})

    async def api_ssh_keys_del(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        fp = str(b.get("fingerprint", "")).strip()
        if not fp.startswith("SHA256:"):
            return F.bad("Geçersiz parmak izi.")
        await F.reauth(core, request, str(b.get("password", "")))
        if not ssh_auth_file.exists():
            return F.bad("authorized_keys bulunamadı.", 404)
        kept = []
        removed = False
        for ln in ssh_auth_file.read_text(encoding="utf-8", errors="replace").splitlines():
            err, info = validate_ssh_pubkey(ln)
            if not err and info["fingerprint"] == fp:
                removed = True
                continue
            kept.append(ln)
        if not removed:
            return F.bad("Anahtar bulunamadı.", 404)
        tmp = ssh_auth_file.with_suffix(".tmp")
        tmp.write_text(("\n".join(kept).rstrip("\n") + "\n") if kept else "", encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(ssh_auth_file)
        core.audit(request, "guvenlik.ssh_anahtar_sil", fp)
        return web.json_response({"ok": True})

    # ---- Mobil kurulum QR kodlari (Caddy CA + Panel URL)
    async def api_ca_qr(request):
        scheme = "https" if request.headers.get("X-Forwarded-Proto") == "https" else request.scheme
        base = f"{scheme}://{request.host}"
        return web.json_response({
            "panel_url": base,
            "panel_qr": QR.make_svg_data_uri(base, scale=4, quiet=3, label="Panel QR"),
            "ca_url": base + "/ca.crt",
            "ca_qr": QR.make_svg_data_uri(base + "/ca.crt", scale=4, quiet=3, label="CA Sertifika QR"),
        })

    # ---- Canli Sistem Gunlugu (Journal Explorer)
    async def api_system_logs(request):
        unit = request.query.get("unit", "").strip()
        prio = request.query.get("priority", "").strip()
        since = request.query.get("since", "1h").strip()
        q = request.query.get("q", "").strip().lower()
        try:
            limit = max(50, min(1000, int(request.query.get("limit", "250"))))
        except ValueError:
            limit = 250
        since_map = {"15m": "-15 minutes", "1h": "-1 hour", "24h": "-24 hours", "7d": "-7 days"}
        args = ["journalctl", "--no-pager", "-o", "short-iso", "-n", str(limit), "--since", since_map.get(since, "-1 hour")]
        if unit:
            if not _UNIT_RE.match(unit):
                return F.bad("Geçersiz servis birimi.")
            args += ["-u", unit]
        if prio:
            if prio not in {"0", "1", "2", "3", "4", "5", "6", "7"}:
                return F.bad("Geçersiz öncelik seviyesi.")
            args += ["-p", prio]
        rc, out = await F.sh(*args, sudo=True, timeout=15)
        if rc != 0:
            rc, out = await F.sh(*args, timeout=15)
        lines = out.splitlines()
        if q:
            lines = [ln for ln in lines if q in ln.lower()]
        return web.json_response({"lines": lines[-limit:]})

    async def ws_journal(request):
        unit = request.query.get("unit", "").strip()
        prio = request.query.get("priority", "").strip()
        args = ["journalctl", "-f", "-n", "60", "-o", "short-iso"]
        if unit and _UNIT_RE.match(unit):
            args += ["-u", unit]
        if prio in {"0", "1", "2", "3", "4", "5", "6", "7"}:
            args += ["-p", prio]
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        proc = await asyncio.create_subprocess_exec("sudo", "-n", *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)

        async def pump():
            while True:
                ln = await proc.stdout.readline()
                if not ln:
                    break
                await ws.send_str(ln.decode(errors="replace"))
            await ws.close()

        task = asyncio.create_task(pump())
        try:
            async for msg in ws:
                if msg.type in (WSMsgType.CLOSE, WSMsgType.ERROR):
                    break
        finally:
            task.cancel()
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()
        return ws

    # ---- Cron Gorevi Duzenleyici
    async def api_cron_list(request):
        rc, out = await F.sh("crontab", "-l", timeout=5)
        items = parse_nextloom_crons(out if rc == 0 else "")
        return web.json_response({"items": items})

    async def api_cron_edit(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        op = str(b.get("op") or "")
        if op not in ("add", "toggle", "delete"):
            return F.bad("Geçersiz işlem.")
        await F.reauth(core, request, str(b.get("password", "")))
        rc, cur_out = await F.sh("crontab", "-l", timeout=5)
        cur_txt = cur_out if rc == 0 else ""

        if op == "add":
            err, parsed = validate_cron_entry(b.get("schedule", ""), b.get("command", ""), b.get("label", ""))
            if err:
                return F.bad(err)
            eid = str(b.get("id") or secrets.token_hex(4)).lower()
            if not re.match(r"^[a-z0-9]{4,16}$", eid):
                eid = secrets.token_hex(4)
            new_txt = upsert_nextloom_cron(cur_txt, eid, parsed["schedule"], parsed["command"], parsed["label"], True)
            rc2, out2 = await F.sh("crontab", "-", stdin=new_txt, timeout=10, mut=True)
            if rc2 != 0:
                return F.bad(out2.strip()[:200] or "Crontab güncellenemedi.", 400)
            core.audit(request, "sistem.cron_ekle", f"{parsed['schedule']} {parsed['command'][:60]}")
            return web.json_response({"ok": True, "id": eid})

        eid = str(b.get("id") or "")
        items = parse_nextloom_crons(cur_txt)
        found = next((x for x in items if x["id"] == eid), None)
        if not found:
            return F.bad("Cron görevi bulunamadı.", 404)
        if op == "delete":
            new_txt = delete_nextloom_cron(cur_txt, eid)
        else:
            new_txt = upsert_nextloom_cron(cur_txt, eid, found["schedule"], found["command"], found["label"], not found["enabled"])
        rc2, out2 = await F.sh("crontab", "-", stdin=new_txt, timeout=10, mut=True)
        if rc2 != 0:
            return F.bad(out2.strip()[:200] or "Crontab güncellenemedi.", 400)
        core.audit(request, "sistem.cron_" + op, eid)
        return web.json_response({"ok": True})

    r.add_get("/api/network/devices", api_devices_get)
    r.add_post("/api/network/devices/label", api_device_label)
    r.add_post("/api/network/devices/delete", api_device_delete)
    r.add_post("/api/network/devices/unhide", api_device_unhide)
    r.add_post("/api/network/wol", api_wol)

    direct_sh = Path(__file__).resolve().parent.parent / "deploy" / "remote" / "directlink.sh"

    async def api_direct_get(request):
        rc, out = await F.sh("bash", str(direct_sh), "status", timeout=20)
        try:
            return web.json_response(json.loads(out.strip().splitlines()[-1]))
        except (ValueError, IndexError):
            return F.bad("Kablo durumu okunamadı.", 500)

    async def api_direct_set(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        on = bool(b.get("on"))
        await F.reauth(core, request, str(b.get("password", "")))
        rc, out = await F.sh("bash", str(direct_sh), "on" if on else "off", timeout=90, mut=True)
        if rc != 0:
            return F.bad(out.strip()[-200:] or "Kablo ayarı yapılamadı.", 400)
        core.audit(request, "ag.dogrudan_kablo", "acik" if on else "kapali")
        return web.json_response({"ok": True})

    # ---- Wi-Fi guc tasarrufu (NetworkManager): uyuyan adaptor gelen istekleri saniyelerce geciktirebilir
    async def active_wifi() -> list[tuple[str, str]]:
        rc, out = await F.sh("nmcli", "-t", "-f", "UUID,TYPE,DEVICE", "connection", "show", "--active", timeout=10)
        rows = [line.split(":") for line in out.splitlines()] if rc == 0 else []
        return [(x[0], x[2]) for x in rows if len(x) == 3 and x[1] == "802-11-wireless"]

    async def api_wifi_get(request):
        found = await active_wifi()
        values = [(await F.sh("nmcli", "-g", "802-11-wireless.powersave", "connection", "show", "uuid", uuid, timeout=10))[1].strip() for uuid, _ in found]
        rc, out = await F.sh("systemctl", "is-active", "nextloom-wifi.timer", timeout=10)
        return web.json_response({"available": bool(found), "saving_off": bool(found) and all(v == "disable" for v in values),
                                  "devices": [dev for _, dev in found], "auto_reconnect": out.strip() == "active"})

    async def api_wifi_set(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        off = b.get("saving_off")
        if not isinstance(off, bool):
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        found = await active_wifi()
        if not found:
            return F.bad("Bağlı bir Wi-Fi ağı yok.")
        for uuid, _ in found:   # 2 = kapali, 0 = sistem varsayilani
            rc, out = await F.sh("nmcli", "connection", "modify", "uuid", uuid, "802-11-wireless.powersave", "2" if off else "0", sudo=True, timeout=20, mut=True)
            if rc != 0:
                return F.bad("Wi-Fi ayarı yazılamadı: " + out.strip()[-200:])
        core.audit(request, "ag.wifi_guc", "tasarruf kapali" if off else "sistem varsayilani")
        for uuid, dev in found:   # yanit gittikten sonra yeniden baglanir: panel bu Wi-Fi uzerinden aciliyor olabilir
            rc, out = await F.sh("systemd-run", "--collect", "--on-active=2", "nmcli", "-w", "45", "connection", "up", "uuid", uuid, "ifname", dev, sudo=True, timeout=20, mut=True)
            if rc != 0:
                return F.bad("Ayar yazıldı ama bağlantı yenilenemedi; sunucu yeniden başlayınca geçerli olur.")
        return web.json_response({"ok": True})

    async def api_wifi_reconnect(request):
        try:
            b = await request.json()
        except Exception:
            return F.bad("Geçersiz istek.")
        on = b.get("on")
        if not isinstance(on, bool):
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        rc, out = await F.sh("systemctl", "enable" if on else "disable", "--now", "nextloom-wifi.timer", sudo=True, timeout=30, mut=True)
        if rc != 0:
            return F.bad("Zamanlayıcı değiştirilemedi: " + out.strip()[-200:])
        core.audit(request, "ag.wifi_yeniden", "acik" if on else "kapali")
        return web.json_response({"ok": True})

    r.add_post("/api/network/wifi/reconnect", api_wifi_reconnect)
    r.add_get("/api/network/wifi", api_wifi_get)
    r.add_post("/api/network/wifi", api_wifi_set)
    r.add_get("/api/network/direct", api_direct_get)
    r.add_post("/api/network/direct", api_direct_set)
    r.add_get("/api/security/ssh-keys", api_ssh_keys_get)
    r.add_post("/api/security/ssh-keys/add", api_ssh_keys_add)
    r.add_post("/api/security/ssh-keys/delete", api_ssh_keys_del)
    r.add_get("/api/ca-qr", api_ca_qr)
    r.add_get("/api/system/logs", api_system_logs)
    r.add_get("/ws/journal", ws_journal)
    r.add_get("/api/system/cron", api_cron_list)
    r.add_post("/api/system/cron", api_cron_edit)
