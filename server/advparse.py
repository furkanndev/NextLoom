"""Pure parsers and security validators for backups, firewall/fail2ban, and Docker config (stdlib only)."""

from __future__ import annotations

import ipaddress
import json
import os
import posixpath
import re
import time
from pathlib import Path

_HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,252}$")
_USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
_SUBDIR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,120}$")
_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SECRET_KEY_RE = re.compile(r"(?:PASS|PWD|SECRET|TOKEN|KEY|AUTH|CREDENTIAL)", re.I)
_COMMENT_RE = re.compile(r"^[A-Za-z0-9 _.-]{0,40}$")
_JAIL_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_ERR_LOG_RE = re.compile(r"\b(?:err(?:or)?|warn(?:ing)?|fail(?:ed)?|fatal|panic|exception|traceback|critical)\b", re.I)

_SKIP_FS = {"tmpfs", "devtmpfs", "squashfs", "overlay", "efivarfs", "proc", "sysfs", "cgroup2", "autofs", "fuse.gvfsd-fuse"}
_SKIP_TARGETS = ("/", "/boot", "/snap", "/proc", "/sys", "/dev", "/run")


# --------------------------------------------------------------------------- Backups & Restore

def parse_findmnt_drives(json_text: str) -> list[dict]:
    """Parse 'findmnt -J -l -o TARGET,SOURCE,FSTYPE,UUID,AVAIL,SIZE' into external/non-root mounts."""
    try:
        data = json.loads(json_text or "{}")
    except ValueError:
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for fs in data.get("filesystems", []):
        if not isinstance(fs, dict):
            continue
        target = str(fs.get("target") or "")
        fstype = str(fs.get("fstype") or "")
        uuid = str(fs.get("uuid") or "").strip()
        if not target or not uuid or fstype in _SKIP_FS:
            continue
        if target == "/" or any(target == p or target.startswith(p + "/") for p in _SKIP_TARGETS if p != "/"):
            continue
        if target in seen:
            continue
        seen.add(target)
        out.append({
            "target": target,
            "source": str(fs.get("source") or ""),
            "fstype": fstype,
            "uuid": uuid,
            "avail": str(fs.get("avail") or ""),
            "size": str(fs.get("size") or ""),
        })
    return sorted(out, key=lambda x: x["target"])


def validate_remote_backup(cfg: dict) -> tuple[str | None, dict]:
    """Validate off-site backup target config (mode: '' | 'usb' | 'sftp')."""
    if not isinstance(cfg, dict):
        return "Geçersiz ayar gövdesi.", {}
    mode = str(cfg.get("mode") or "")
    if mode not in ("", "usb", "sftp"):
        return "Geçersiz uzak yedek türü.", {}
    try:
        retention = int(cfg.get("retention", 7))
    except (TypeError, ValueError):
        return "Saklama sayısı geçersiz.", {}
    if isinstance(cfg.get("retention"), bool) or not 1 <= retention <= 60:
        return "Saklama sayısı 1 ile 60 arasında olmalı.", {}

    if mode == "":
        return None, {"mode": "", "retention": retention}

    if mode == "usb":
        uuid = str(cfg.get("uuid") or "").strip()
        subdir = str(cfg.get("subdir") or "nextloom-backups").strip().strip("/")
        if not re.match(r"^[A-Za-z0-9._-]{4,64}$", uuid):
            return "Geçersiz disk UUID değeri.", {}
        if not subdir or ".." in subdir or not _SUBDIR_RE.match(subdir):
            return "Alt klasör adı geçersiz.", {}
        return None, {"mode": "usb", "uuid": uuid, "subdir": subdir, "retention": retention}

    host = str(cfg.get("host") or "").strip()
    user = str(cfg.get("user") or "").strip()
    remote_dir = str(cfg.get("remote_dir") or "").strip()
    try:
        port = int(cfg.get("port", 22))
    except (TypeError, ValueError):
        return "SSH portu geçersiz.", {}
    if isinstance(cfg.get("port"), bool) or not 1 <= port <= 65535:
        return "SSH portu 1 ile 65535 arasında olmalı.", {}
    if not _HOST_RE.match(host):
        return "Sunucu adresi geçersiz.", {}
    if not _USER_RE.match(user):
        return "SSH kullanıcı adı geçersiz.", {}
    if not remote_dir or remote_dir.startswith("-") or ".." in remote_dir or any(c in remote_dir for c in ("\n", "\r", "\x00", ";", "&", "|", "`", "$", "'", '"')):
        return "Uzak klasör yolu geçersiz.", {}
    return None, {"mode": "sftp", "host": host, "port": port, "user": user, "remote_dir": remote_dir, "retention": retention}


def detect_home_user(names: list[str]) -> str | None:
    """Arsivdeki ilk home/<kullanici>/... girdisinin kullanicisi."""
    for n in names:
        parts = str(n).split("/")
        if len(parts) > 2 and parts[0] == "home" and _USER_RE.match(parts[1]):
            return parts[1]
    return None


def remap_members(members: list[dict], old: str, new_home: str, rules: list | None = None) -> list[dict]:
    """home/<old>/ yollarini yeni ana dizine cevirir; 'source' arsivdeki asil adi tutar."""
    table = rules or [(f"home/{old}/", new_home.strip("/") + "/")]

    def fix(path: str) -> str:
        for src, dst in table:
            if path.startswith(src):
                return dst + path[len(src):]
        return path

    out = []
    for m in members:
        name = str(m.get("name") or "")
        n = {**m, "source": m.get("source") or name, "name": fix(name)}
        if m.get("type") == "hardlink":
            n["linkname"] = fix(str(m.get("linkname") or ""))
        out.append(n)
    return out


def upload_backup_name(original: str, mtime: float) -> str:
    """Yuklenen dosyaya yedek listesinin kabul ettigi bir ad verir."""
    base = str(original or "").replace("\\", "/").rsplit("/", 1)[-1]
    if re.match(r"^(?:nextloom|homelab)-\d{8}-\d{6}\.tar\.gz(?:\.enc)?$", base):
        return base
    suffix = ".enc" if base.endswith(".enc") else ""
    return time.strftime("nextloom-%Y%m%d-%H%M%S.tar.gz", time.localtime(mtime)) + suffix


def parse_real_mounts(text: str) -> list[str]:
    """/proc/mounts icinden gercek disk bolumlerinin baglama noktalari (boot, snap, docker ve dongu aygitlari haric)."""
    out, seen = [], set()
    for ln in text.splitlines():
        c = ln.split()
        if len(c) < 3 or not c[0].startswith("/dev/") or c[0].startswith("/dev/loop") or c[2] == "squashfs":
            continue
        mount = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), c[1])
        if c[0] in seen or mount.startswith(("/boot", "/snap", "/var/lib/docker")):
            continue
        seen.add(c[0])
        out.append(mount)
    return out


def inspect_tar_units(members: list[dict], unit_defs: list[dict]) -> list[dict]:
    """Summarize tar members grouped into logical restore units."""
    # unit_defs: [{"id": str, "label": str, "prefixes": [rel_prefix...], "service": str|None, "compose_dir": str|None}]
    # Sort prefixes longest-first so apps/<id> matches before parent paths
    indexed: list[tuple[str, dict]] = []
    for u in unit_defs:
        for pref in u.get("prefixes", []):
            p = pref.strip("/")
            if p:
                indexed.append((p, u))
    indexed.sort(key=lambda x: len(x[0]), reverse=True)

    stats: dict[str, dict] = {}
    for m in members:
        name = str(m.get("name") or "").lstrip("./").rstrip("/")
        if not name:
            continue
        size = int(m.get("size") or 0)
        matched = None
        for pref, u in indexed:
            if name == pref or name.startswith(pref + "/"):
                matched = u
                break
        if not matched:
            continue
        uid = matched["id"]
        rec = stats.setdefault(uid, {
            "id": uid,
            "label": matched["label"],
            "service": matched.get("service"),
            "files": 0,
            "bytes": 0,
        })
        rec["files"] += 1
        rec["bytes"] += size

    return [stats[u["id"]] for u in unit_defs if u["id"] in stats]


def validate_tar_restore_paths(members: list[dict], allowed_prefixes: list[str]) -> tuple[list[str], list[str]]:
    """Return (safe_member_names, errors) ensuring no path traversal or symlink escape."""
    prefixes = [p.strip("/") for p in allowed_prefixes if p.strip("/")]
    selected: list[str] = []
    errors: list[str] = []

    for m in members:
        raw_name = str(m.get("name") or "")
        parts = raw_name.replace("\\", "/").split("/")
        norm = posixpath.normpath(raw_name.lstrip("/"))
        if not norm or norm == "." or ".." in parts or raw_name.startswith("/"):
            errors.append(f"Güvensiz arşiv yolu: {raw_name}")
            continue
        if not any(norm == pref or norm.startswith(pref + "/") for pref in prefixes):
            continue

        mtype = m.get("type", "reg")
        if mtype in ("symlink", "hardlink"):
            linkname = str(m.get("linkname") or "")
            if not linkname:
                errors.append(f"Boş bağlantı hedefi: {raw_name}")
                continue
            if mtype == "hardlink" or linkname.startswith("/"):
                resolved = posixpath.normpath(linkname.lstrip("/"))
            else:
                parent = posixpath.dirname(norm)
                resolved = posixpath.normpath(posixpath.join(parent, linkname))
            if resolved.startswith("..") or not any(resolved == pref or resolved.startswith(pref + "/") for pref in prefixes):
                errors.append(f"Bağlantı izin verilen klasör dışına çıkıyor: {raw_name} -> {linkname}")
                continue

        selected.append(raw_name)

    return selected, errors


# --------------------------------------------------------------------------- Security (UFW / Fail2ban / Connections)

def parse_ufw_numbered(text: str) -> dict:
    """Parse 'ufw status numbered' (or verbose) output."""
    active = False
    default_in = None
    rules: list[dict] = []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith(("Status:", "Durum:")):
            active = "active" in s.lower() or "etkin" in s.lower()
            continue
        m_def = re.match(r"^Default:\s*(\w+)\s*\(incoming\)", s, re.I)
        if m_def:
            default_in = m_def.group(1).lower()
            continue
        m = re.match(
            r"^\[\s*(\d+)\]\s+(\S+(?:\s+\(v6\))?)\s+(ALLOW(?:\s+IN)?|DENY(?:\s+IN)?|REJECT(?:\s+IN)?|LIMIT(?:\s+IN)?)\s+(.+?)\s*(?:#\s*(.*))?$",
            s,
        )
        if m:
            to = m.group(2).strip()
            action = m.group(3).strip()
            frm = m.group(4).strip()
            note = (m.group(5) or "").strip()
            rules.append({
                "num": int(m.group(1)),
                "to": to,
                "action": action,
                "from": frm,
                "v6": "(v6)" in to or "(v6)" in frm,
                "note": note,
            })
    open_any = [r for r in rules if r["from"].startswith("Anywhere") and not r["v6"] and r["action"].startswith("ALLOW")]
    return {"active": active, "default_in": default_in, "rules": rules, "open_any": open_any}


def parse_fail2ban_status(jails_text: str, jail_outputs: dict[str, str]) -> list[dict]:
    """Parse fail2ban-client status + per-jail status outputs."""
    jails: list[str] = []
    for ln in jails_text.splitlines():
        if "Jail list:" in ln:
            rhs = ln.split("Jail list:", 1)[1]
            jails = [j.strip() for j in rhs.split(",") if _JAIL_RE.match(j.strip())]
            break

    out: list[dict] = []
    for j in jails:
        txt = jail_outputs.get(j, "")
        cur_b = 0
        tot_b = 0
        ips: list[str] = []
        for ln in txt.splitlines():
            s = ln.strip()
            if "Currently banned:" in s:
                try:
                    cur_b = int(s.split(":", 1)[1].strip())
                except ValueError:
                    pass
            elif "Total banned:" in s:
                try:
                    tot_b = int(s.split(":", 1)[1].strip())
                except ValueError:
                    pass
            elif "Banned IP list:" in s:
                rhs = s.split("Banned IP list:", 1)[1].strip()
                ips = [tok for tok in rhs.split() if tok]
        out.append({"jail": j, "currently_banned": cur_b, "total_banned": tot_b, "banned_ips": ips})
    return out


def parse_established_conns(text: str) -> list[dict]:
    """Parse 'ss -H -tnp state established' into concise connection records."""
    rows: list[dict] = []
    for ln in text.splitlines():
        cols = ln.split()
        if len(cols) < 5:
            continue
        local = cols[3]
        peer = cols[4]
        lhost, _, lport = local.rpartition(":")
        phost, _, _pport = peer.rpartition(":")
        if not lport.isdigit():
            continue
        proc = ""
        if len(cols) >= 6 and "users:" in cols[5]:
            m = re.search(r'\("([^"]+)"', cols[5])
            if m:
                proc = m.group(1)
        rows.append({
            "port": int(lport),
            "local": lhost.strip("[]"),
            "peer": phost.strip("[]"),
            "proc": proc,
        })
    return rows[:60]


def validate_ufw_rule_input(
    port: str,
    proto: str,
    action: str,
    scope: str,
    cidr: str = "",
    comment: str = "",
) -> tuple[str | None, dict]:
    """Validate structured UFW rule inputs."""
    port_s = str(port or "").strip()
    if ":" in port_s:
        a, _, b = port_s.partition(":")
        if not (a.isdigit() and b.isdigit() and 1 <= int(a) < int(b) <= 65535):
            return "Port aralığı geçersiz (örn. 8000:8010).", {}
    elif not (port_s.isdigit() and 1 <= int(port_s) <= 65535):
        return "Port 1 ile 65535 arasında olmalıdır.", {}

    proto_s = str(proto or "tcp").lower()
    if proto_s not in ("tcp", "udp"):
        return "Protokol tcp veya udp olmalıdır.", {}

    act_s = str(action or "allow").lower()
    if act_s not in ("allow", "deny", "limit"):
        return "Eylem allow, deny veya limit olmalıdır.", {}

    scope_s = str(scope or "lan").lower()
    if scope_s not in ("lan", "cidr", "any"):
        return "Kapsam geçersiz.", {}

    norm_cidr = ""
    if scope_s == "cidr":
        try:
            net = ipaddress.ip_network(str(cidr or "").strip(), strict=False)
            norm_cidr = str(net)
        except ValueError:
            return "Geçersiz IP veya alt ağ (CIDR).", {}

    cmt = str(comment or "").strip()
    if not _COMMENT_RE.match(cmt):
        return "Not yalnızca harf, rakam, boşluk ve ._- içerebilir (en fazla 40 karakter).", {}

    return None, {"port": port_s, "proto": proto_s, "action": act_s, "scope": scope_s, "cidr": norm_cidr, "comment": cmt}


def _rule_matches_port(to_field: str, port: int) -> bool:
    base = to_field.split(" ", 1)[0].split("/", 1)[0]
    if base.isdigit():
        return int(base) == port
    if ":" in base:
        a, _, b = base.partition(":")
        if a.isdigit() and b.isdigit():
            return int(a) <= port <= int(b)
    return False


def can_delete_ufw_rule(rules: list[dict], active: bool, target_num: int, ssh_port: int, panel_port: int) -> str | None:
    """Prevent deleting the last rule permitting SSH or the panel port while UFW is active."""
    if not active:
        return None
    target = next((r for r in rules if r["num"] == target_num), None)
    if not target:
        return "Kural bulunamadı."
    if not target["action"].startswith("ALLOW") or target["v6"]:
        return None
    for critical_port, label in ((ssh_port, "SSH"), (panel_port, "Panel")):
        if _rule_matches_port(target["to"], critical_port):
            others = [
                r for r in rules
                if r["num"] != target_num and not r["v6"] and r["action"].startswith("ALLOW") and _rule_matches_port(r["to"], critical_port)
            ]
            if not others:
                return f"{label} erişimini koruyan son kural silinemez ({critical_port}/tcp)."
    return None


def validate_ban_ip(ip_str: str, client_ip: str = "", server_ips: set[str] | None = None) -> str | None:
    """Validate an IP address for manual ban, preventing self-lockout."""
    try:
        ip = ipaddress.ip_address(str(ip_str or "").strip())
    except ValueError:
        return "Geçersiz IP adresi."
    if ip.is_loopback or ip.is_unspecified or ip.is_multicast:
        return "Bu IP adresi engellenemez."
    norm = str(ip)
    if client_ip and norm == client_ip:
        return "Kendi bağlantı IP adresinizi engelleyemezsiniz."
    if server_ips and norm in server_ips:
        return "Sunucunun kendi IP adresi engellenemez."
    return None


# --------------------------------------------------------------------------- Docker Inspect & .env

def is_secret_env_key(key: str) -> bool:
    return bool(_SECRET_KEY_RE.search(key or ""))


def mask_env_list(env_list: list[str]) -> list[dict]:
    """Convert docker inspect Config.Env list into masked key/value entries."""
    out: list[dict] = []
    for item in env_list or []:
        k, sep, v = str(item).partition("=")
        if not sep:
            continue
        sec = is_secret_env_key(k)
        out.append({"key": k, "value": "" if sec else v, "masked": sec})
    return out


def sanitize_docker_inspect(raw: dict) -> dict:
    """Extract safe, readable container diagnostics from 'docker inspect' JSON."""
    cfg = raw.get("Config") or {}
    hcfg = raw.get("HostConfig") or {}
    state = raw.get("State") or {}
    health = state.get("Health") or {}
    net_set = raw.get("NetworkSettings") or {}

    mounts = []
    for m in raw.get("Mounts") or []:
        mounts.append({
            "type": m.get("Type", ""),
            "source": m.get("Source", ""),
            "dest": m.get("Destination", ""),
            "rw": bool(m.get("RW", True)),
        })

    networks = []
    for nname, ndata in (net_set.get("Networks") or {}).items():
        networks.append({
            "name": nname,
            "ip": ndata.get("IPAddress", ""),
            "gateway": ndata.get("Gateway", ""),
        })

    ports = []
    for pkey, binds in (net_set.get("Ports") or {}).items():
        if not binds:
            ports.append(pkey)
        else:
            for b in binds:
                ports.append(f"{b.get('HostIp', '')}:{b.get('HostPort', '')}->{pkey}")

    rp = hcfg.get("RestartPolicy") or {}
    return {
        "image": cfg.get("Image", ""),
        "image_id": str(raw.get("Image", ""))[:19],
        "created": raw.get("Created", ""),
        "restart_policy": rp.get("Name", ""),
        "restart_count": int(raw.get("RestartCount") or 0),
        "oom_killed": bool(state.get("OOMKilled", False)),
        "exit_code": int(state.get("ExitCode") or 0),
        "started_at": state.get("StartedAt", ""),
        "finished_at": state.get("FinishedAt", ""),
        "health": {
            "status": health.get("Status", ""),
            "logs": [
                {"end": x.get("End", ""), "exit": x.get("ExitCode", 0), "out": str(x.get("Output", ""))[:300]}
                for x in (health.get("Log") or [])[-5:]
            ],
        } if health else None,
        "ports": ports,
        "mounts": mounts,
        "networks": networks,
        "env": mask_env_list(cfg.get("Env") or []),
    }


def parse_dotenv(text: str) -> list[dict]:
    """Parse .env file lines into masked key/value entries."""
    out: list[dict] = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, _, v = s.partition("=")
        k = k.strip()
        if not _ENV_KEY_RE.match(k):
            continue
        v = v.strip()
        if len(v) >= 2 and ((v[0] == "'" and v[-1] == "'") or (v[0] == '"' and v[-1] == '"')):
            v = v[1:-1]
        sec = is_secret_env_key(k)
        out.append({"key": k, "value": "" if sec else v, "masked": sec})
    return out


def _format_env_val(val: str) -> str:
    if val == "" or any(c in val for c in (" ", "\t", "#", '"', "'", "$")):
        escaped = val.replace("'", "'\"'\"'") if "'" in val else val
        return f"'{escaped}'"
    return val


def merge_dotenv(orig_text: str, updates: list[dict]) -> tuple[str | None, str, list[str]]:
    """Merge edited env entries with original .env, keeping unchanged masked secrets intact."""
    if not isinstance(updates, list):
        return "Geçersiz ortam değişkeni listesi.", "", []

    orig_map: dict[str, str] = {}
    for raw in orig_text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, _, v = s.partition("=")
        k = k.strip()
        if _ENV_KEY_RE.match(k):
            v = v.strip()
            if len(v) >= 2 and ((v[0] == "'" and v[-1] == "'") or (v[0] == '"' and v[-1] == '"')):
                v = v[1:-1]
            orig_map[k] = v

    desired: dict[str, str] = {}
    changed: list[str] = []
    for item in updates:
        if not isinstance(item, dict):
            return "Geçersiz ortam değişkeni satırı.", "", []
        k = str(item.get("key") or "").strip()
        if not _ENV_KEY_RE.match(k):
            return f"Geçersiz anahtar adı: {k}", "", []
        val = str(item.get("value") if item.get("value") is not None else "")
        if any(c in val for c in ("\n", "\r", "\x00")):
            return f"{k} değeri satır sonu içeremez.", "", []
        if is_secret_env_key(k) and val == "" and k in orig_map:
            desired[k] = orig_map[k]
        else:
            desired[k] = val
            if orig_map.get(k) != val:
                changed.append(k)

    for k in orig_map:
        if k not in desired:
            changed.append(k)

    lines: list[str] = []
    seen: set[str] = set()
    for raw in orig_text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#") or "=" not in s:
            lines.append(raw)
            continue
        k = s.partition("=")[0].strip()
        if not _ENV_KEY_RE.match(k):
            lines.append(raw)
            continue
        if k in desired:
            lines.append(f"{k}={_format_env_val(desired[k])}")
            seen.add(k)

    for k, v in desired.items():
        if k not in seen:
            lines.append(f"{k}={_format_env_val(v)}")

    return None, "\n".join(lines) + ("\n" if lines else ""), changed


def filter_log_lines(text: str, query: str = "", errors_only: bool = False) -> str:
    """Filter container log output by substring and/or error severity."""
    if not query and not errors_only:
        return text
    q = query.lower()
    kept = []
    for ln in text.splitlines():
        if q and q not in ln.lower():
            continue
        if errors_only and not _ERR_LOG_RE.search(ln):
            continue
        kept.append(ln)
    return "\n".join(kept)


def safe_compose_file(path_str: str, working_dir: str, home_dir: str) -> Path | None:
    """Ensure a compose/env path resolves strictly inside working_dir and home_dir."""
    try:
        p = Path(os.path.realpath(path_str))
        wd = Path(os.path.realpath(working_dir))
        hm = Path(os.path.realpath(home_dir))
    except OSError:
        return None
    if not (p.is_relative_to(wd) and wd.is_relative_to(hm)):
        return None
    return p


def image_tag(image: str) -> str | None:
    """Return the tag portion of a Docker image reference, stripping any @sha256 digest."""
    img = (image or "").split("@", 1)[0].strip()
    if not img:
        return None
    tail = img.rsplit("/", 1)[-1]
    if ":" in tail:
        tag = tail.rsplit(":", 1)[1].strip()
        return tag or None
    return None


def extract_container_version(c: dict) -> str | None:
    """Extract a concise version string from Docker ps Labels or fall back to the image tag."""
    labels = c.get("Labels") or ""
    for key in ("org.opencontainers.image.version", "org.label-schema.version", "build_version", "version"):
        m = re.search(rf"(?:^|,){re.escape(key)}=([^,]+)", labels)
        if not m:
            continue
        val = m.group(1).strip()
        if key == "build_version":
            bm = re.search(r"version:-\s*(\S+)", val)
            if bm:
                val = bm.group(1).strip()
        if val and val.lower() not in ("unknown", "none", "null"):
            return val[:48]
    return image_tag(c.get("Image") or "")
