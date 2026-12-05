"""Samba ayar dosyalarinin metin donusumleri (compose'daki samba servisi + smb.conf). Dosyaya dokunmaz; yalnizca stdlib.

Yalnizca NextLoom'un bildigi bicim desteklenir; taninmayan bicimde hicbir sey tahmin edilmez, ValueError verilir.
"""
import re

import disks

USER_RE = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
# konteynerin icinde zaten var olan hesaplar: Samba bu adla kullanici olusturamaz
RESERVED = {"root", "daemon", "bin", "sys", "sync", "nobody", "smb", "sshd", "mail", "ftp", "games", "adm", "lp", "shutdown", "halt", "operator", "cron", "guest"}
DEPO_VOLUME = "/depo:/depo"
MAIN_SHARE = "NextLoom-Downloads"
# panelden baglanan diskler: klasorun tamami bir kez verilir; rslave sayesinde sonradan baglanan disk konteynerde de gorunur
DISKS_VOLUME = "/mnt/nextloom:/disks:rslave"
SHARE_KEYS = ("browseable", "read only", "guest ok", "valid users", "force user", "force group", "create mask", "directory mask")
BAD_COMPOSE = "docker-compose.yml içindeki samba servisi tanınan biçimde değil; elle düzenleyin."


def valid_user(name) -> bool:
    return isinstance(name, str) and bool(USER_RE.fullmatch(name)) and name not in RESERVED


def _samba_block(lines: list[str]) -> tuple[int, int]:
    """'  samba:' servisinin [bas, son) satir araligi; sondaki bos ve yorum satirlari sonraki servise aittir."""
    start = next((i for i, ln in enumerate(lines) if ln.rstrip() == "  samba:"), None)
    if start is None:
        raise ValueError(BAD_COMPOSE)
    end = start + 1
    for i in range(start + 1, len(lines)):
        text = lines[i].strip()
        if not text or text.startswith("#"):
            continue
        if len(lines[i]) - len(lines[i].lstrip()) <= 2:
            break
        end = i + 1
    return start, end


def _user_line(lines: list[str]) -> tuple[int, re.Match]:
    a, b = _samba_block(lines)
    for i in range(a, b):
        m = re.fullmatch(r"(\s*- USER=)([^\s\"']+)(\s*)", lines[i])
        if m:
            return i, m
    raise ValueError(BAD_COMPOSE)


def _volumes(lines: list[str]) -> tuple[list[int], str]:
    """samba'nin 'volumes:' listesindeki satir numaralari ve girintisi."""
    a, b = _samba_block(lines)
    head = next((i for i in range(a, b) if lines[i].strip() == "volumes:"), None)
    items = []
    if head is not None:
        for i in range(head + 1, b):
            if not lines[i].lstrip().startswith("- "):
                break
            items.append(i)
    if not items:
        raise ValueError(BAD_COMPOSE)
    return items, lines[items[0]][: len(lines[items[0]]) - len(lines[items[0]].lstrip())]


def _sections(conf: str) -> list[str]:
    return re.split(r"(?m)^(?=\[)", conf)


def _is(section: str, name: str) -> bool:
    return section.lstrip().lower().startswith(f"[{name.lower()}]")


def state(compose: str, conf: str) -> dict:
    lines = compose.split("\n")
    items, _ = _volumes(lines)
    mounted = any(lines[i].strip()[2:].strip("\"'") == DEPO_VOLUME for i in items)
    return {"user": _user_line(lines)[1][2], "depo": mounted and any(_is(s, "Depo") for s in _sections(conf))}


def apply(compose: str, conf: str, user: str, depo: bool) -> tuple[str, str]:
    if not valid_user(user):
        raise ValueError("Kullanıcı adı geçersiz: küçük harf, rakam, - ve _ kullanın; root gibi sistem adları olamaz.")
    lines = compose.split("\n")
    i, m = _user_line(lines)
    lines[i] = m[1] + user + m[3]
    items, indent = _volumes(lines)
    old = [n for n in items if lines[n].strip()[2:].strip("\"'") == DEPO_VOLUME]
    if depo and not old:
        lines.insert(items[-1] + 1, f"{indent}- {DEPO_VOLUME}" + ("\r" if lines[items[-1]].endswith("\r") else ""))
    elif not depo:
        for n in reversed(old):
            del lines[n]

    sections = _sections(conf)
    main = next((s for s in sections if _is(s, MAIN_SHARE)), None)
    if main is None:
        raise ValueError(f"smb.conf içinde [{MAIN_SHARE}] paylaşımı bulunamadı; elle düzenleyin.")
    had_depo = any(_is(s, "Depo") for s in sections)
    if had_depo and not depo:
        at = next(n for n, s in enumerate(sections) if _is(s, "Depo"))
        del sections[at]
        if at == len(sections):   # sondaydi: eklerken konan bos satir da gider
            sections[-1] = sections[-1].rstrip("\n") + "\n"
    out = "".join(sections)
    out = re.sub(r"(?m)^(\s*(?:valid users|force user)\s*=[ \t]*)[^\r\n]*", lambda m: m[1] + user, out)
    if depo and not had_depo:
        keep = [ln.strip() for ln in main.splitlines() if ln.split("=")[0].strip().lower() in SHARE_KEYS]
        keep = [re.sub(r"^((?:valid users|force user)\s*=\s*).*", lambda m: m[1] + user, ln) for ln in keep]
        body = ["[Depo]", "path = /depo", "comment = Depo diski", *keep, "veto files = /lost+found/"]
        out = out.rstrip("\n") + "\n\n" + "\n    ".join(body) + "\n"
    return "\n".join(lines), out


def _volume_item(line: str) -> str:
    return line.strip()[2:].strip("\"'")


def _share_body(name: str, path: str, comment: str, main: str, user: str, *extra: str) -> str:
    keep = [ln.strip() for ln in main.splitlines() if ln.split("=")[0].strip().lower() in SHARE_KEYS]
    keep = [re.sub(r"^((?:valid users|force user)\s*=\s*).*", lambda m: m[1] + user, ln) for ln in keep]
    return "\n    ".join([f"[{name}]", f"path = {path}", f"comment = {comment}", *keep, *extra]) + "\n"


def disk_shares(conf: str) -> list[str]:
    """smb.conf'ta panelden baglanan disklere ait paylasim adlari."""
    out = []
    for section in _sections(conf):
        m = re.match(r"\[([^\]\r\n]+)\]", section)
        if m and re.search(rf"(?m)^\s*path\s*=\s*/disks/{re.escape(m[1])}\s*$", section):
            out.append(m[1])
    return out


def set_disk_share(compose: str, conf: str, name: str, on: bool) -> tuple[str, str]:
    if disks.name_error(name, []):
        raise ValueError("Bu ad disk paylaşımı için kullanılamaz.")
    lines = compose.split("\n")
    items, indent = _volumes(lines)
    sections = _sections(conf)
    at = next((n for n, s in enumerate(sections) if _is(s, name)), None)
    mine = at is not None and name in disk_shares(conf)
    if at is not None and not mine:
        raise ValueError(f"smb.conf içinde [{name}] adlı başka bir paylaşım var.")
    if on == mine:
        return compose, conf
    mounts = [n for n in items if _volume_item(lines[n]) == DISKS_VOLUME]
    if on:
        main = next((s for s in sections if _is(s, MAIN_SHARE)), None)
        if main is None:
            raise ValueError(f"smb.conf içinde [{MAIN_SHARE}] paylaşımı bulunamadı; elle düzenleyin.")
        body = _share_body(name, f"/disks/{name}", f"{name} diski", main, _user_line(lines)[1][2], "veto files = /lost+found/")
        out = "".join(sections).rstrip("\n") + "\n\n" + body
        if not mounts:
            lines.insert(items[-1] + 1, f"{indent}- {DISKS_VOLUME}" + ("\r" if lines[items[-1]].endswith("\r") else ""))
    else:
        del sections[at]
        if at == len(sections):   # sondaydi: eklerken konan bos satir da gider
            sections[-1] = sections[-1].rstrip("\n") + "\n"
        out = "".join(sections)
        if not disk_shares(out):
            for n in reversed(mounts):
                del lines[n]
    return "\n".join(lines), out
