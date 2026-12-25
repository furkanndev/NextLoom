"""Temel servisleri sifirdan kurar (sihirbazin 'Servisler' adimi): compose, .env, smb.conf, Caddy bloklari, guvenlik duvari.

Metin ureten kisim yalnizca stdlib'dir. Sunucuda calisan kisim panel modullerini (features, catalog, svcmanage) gec ithal eder.
Var olan bir kuruluma dokunulmaz: services/docker-compose.yml bu modulun isaretiyle (basestack.json) eslesmiyorsa hicbir sey yazilmaz.

  python3 basestack.py status         tek satir JSON
  python3 basestack.py request        stdin'deki istegi (parolalar dahil) 0600 dosyaya yazar
  python3 basestack.py drop-request   o dosyayi siler
  python3 basestack.py apply          dosyayi okuyup siler, kurar
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import secrets
import sys
from pathlib import Path
from types import SimpleNamespace

import layout
import sambacfg
import svcports

PROJECT = "services"          # restore.sh de compose'u bu proje adiyla calistirir (klasor adi)
PLACEHOLDER_USER = "nextloom"  # Samba secilmediyse compose'daki hesap
REQUEST = "basestack-request.json"
MARKER = "basestack.json"     # compose'un yaninda: {"installed": [...], "compose_sha": "..."}


def _svc(label, desc, next_, pubport=None, upstream=None, ufw=(), data_dirs=()):
    return {"label": label, "desc": desc, "next": next_, "pubport": pubport, "upstream": upstream,
            "ufw": ufw or ((pubport,) if pubport else ()), "data_dirs": data_dirs}


# anahtar sirasi ekran sirasidir; data_dirs svcmanage.DATA_DIRS ile aynidir
SERVICES = {
    "adguardhome": _svc("AdGuard Home", "Evdeki tüm cihazlar için reklam ve zararlı site engelleme.",
                        "Modeminizin DHCP ayarında DNS adresi olarak sunucunun IP'sini yazın; yazmadan hiçbir cihaz kullanmaz.",
                        18080, 8080, data_dirs=("adguard-work", "adguard-conf")),
    "samba": _svc("Samba", "Windows'ta ağ sürücüsü: dosyalarınızı sunucuda saklayın.",
                  "Sihirbazdaki 'Ağ sürücüsünü kablodan bağla' ya da paneldeki 'Windows'a bağla' ile sürücü olarak ekleyin."),
    "vaultwarden": _svc("Vaultwarden", "Kendi parola kasanız (Bitwarden uygulamalarıyla).",
                        "Hemen hesabınızı açın, sonra paneldeki Vaultwarden kartında 'Üyeliği kapat'a basın.",
                        18086, 8086, data_dirs=("vaultwarden-data",)),
    "jellyfin": _svc("Jellyfin", "Kendi film ve dizi arşiviniz.", "Açıp yönetici hesabını oluşturun; kütüphane olarak /data/media altını ekleyin.",
                     18096, 8096, data_dirs=("jellyfin-config",)),
    "qbittorrent": _svc("qBittorrent", "Sunucunun indirdiği dosyalar.", "İlk parola paneldeki 'Loglar'da yazar; girince değiştirin.",
                        18085, 8085, data_dirs=("qbittorrent-config",)),
    "syncthing": _svc("Syncthing", "Cihazlar arasında klasör eşitleme.", "Açıp bir parola koyun, sonra telefonunuzu ekleyin.",
                      18384, 8384, data_dirs=("syncthing-data/config",)),
    "stremio-server": _svc("Stremio", "Film ve dizi akış motoru.", "Stremio'da Settings > Streaming > Add URL ile https://SUNUCU:12470 adresini ekleyin.",
                           ufw=(8088, 11470, 12470), data_dirs=("stremio-cache",)),
    "uptime-kuma": _svc("Uptime Kuma", "Siteler ve servisler ayakta mı, izler.", "Açıp yönetici hesabını oluşturun.",
                        13001, 3001, data_dirs=("uptime-kuma-data",)),
    "portainer": _svc("Portainer", "Docker'ı ayrıntılı yönetmek için (ileri düzey).", "Yönetici hesabını HEMEN oluşturun; geciktirirseniz kendini kilitler.",
                      19000, 9000, data_dirs=("portainer-data",)),
    "open-webui": _svc("Open WebUI", "Yapay zeka modelleriyle sohbet arayüzü.", "Hesap açın ve Bağlantılar'dan bir model ekleyin; modelsiz cevap vermez.",
                       18089, 8089, data_dirs=("open-webui-data",)),
    "tailscale": _svc("Tailscale", "Evin dışından güvenli erişim (VPN).", "Paneldeki 'Loglar'da çıkan giriş bağlantısını açıp onaylayın.",
                      data_dirs=("tailscale-data",)),
}

_HEAD = """x-logging: &default-logging
  driver: json-file
  options:
    max-size: "10m"
    max-file: "3"

services:
"""


def _service(name: str, body: str, restart_and_log: bool = True) -> str:
    head = f"  {name}:\n"
    common = f"    container_name: {name}\n    restart: unless-stopped\n    logging: *default-logging\n" if restart_and_log else ""
    return head + common + body


def _items(key: str, *values: str) -> str:
    return f"    {key}:\n" + "".join(f"      - {v}\n" for v in values)


_TAILSCALE_ENTRY = """    entrypoint:
      - /bin/sh
      - -c
      - |
        if [ -n "$$TS_AUTHKEY" ] || grep -q '"profile-' /var/lib/tailscale/tailscaled.state 2>/dev/null; then
          exec /usr/local/bin/containerboot
        fi
        mkdir -p /var/run/tailscale
        (
          for i in 1 2 3 4 5 6 7 8 9 10; do
            [ -S /tmp/tailscaled.sock ] && break
            sleep 1
          done
          ln -sf /tmp/tailscaled.sock /var/run/tailscale/tailscaled.sock
          tailscale up --timeout=8s 2>&1 || true
        ) &
        exec /usr/local/bin/tailscaled --state=/var/lib/tailscale/tailscaled.state --socket=/tmp/tailscaled.sock
"""


def compose_text(ip: str, uid: int, gid: int, samba_user: str) -> str:
    shared = "../files/downloads"
    ids = (f"PUID={uid}", f"PGID={gid}")
    tz = "TZ=Europe/Istanbul"
    blocks = [
        _service("adguardhome", "    image: adguard/adguardhome:latest\n"
                 + _items("ports", '"53:53/tcp"', '"53:53/udp"', '"127.0.0.1:3000:3000/tcp"', '"127.0.0.1:8080:80/tcp"')
                 + _items("volumes", "./adguard-work:/opt/adguardhome/work", "./adguard-conf:/opt/adguardhome/conf")),
        _service("samba", "    image: dockurr/samba:latest\n"
                 + _items("environment", tz, f"USER={samba_user}", "PASS=${SMB_PASSWORD}", f"UID={uid}", f"GID={gid}")
                 + '    healthcheck:\n      test: ["CMD-SHELL", "nc -z 127.0.0.1 445"]\n      interval: 60s\n      timeout: 5s\n      retries: 3\n'
                 + _items("ports", '"139:139"', '"445:445"')
                 + _items("volumes", f"{shared}:/storage", "./samba/smb.conf:/etc/samba/smb.conf:ro")),
        _service("vaultwarden", "    image: vaultwarden/server:latest\n"
                 + _items("environment", "WEBSOCKET_ENABLED=true", "SIGNUPS_ALLOWED=${VW_SIGNUPS:-false}")
                 + _items("ports", '"127.0.0.1:8086:80"') + _items("volumes", "./vaultwarden-data:/data")),
        _service("jellyfin", "    image: lscr.io/linuxserver/jellyfin:latest\n" + _items("environment", *ids, tz)
                 + _items("ports", '"127.0.0.1:8096:8096"') + _items("volumes", "./jellyfin-config:/config", f"{shared}:/data/media")),
        _service("qbittorrent", "    image: lscr.io/linuxserver/qbittorrent:latest\n"
                 + _items("environment", *ids, tz, "WEBUI_PORT=8085", "TORRENTING_PORT=6881")
                 + _items("ports", '"127.0.0.1:8085:8085"', '"6881:6881"', '"6881:6881/udp"')
                 + _items("volumes", "./qbittorrent-config:/config", f"{shared}:/downloads")),
        _service("syncthing", "    image: syncthing/syncthing:latest\n" + _items("environment", *ids)
                 + _items("ports", '"127.0.0.1:8384:8384"', '"22000:22000/tcp"', '"22000:22000/udp"', '"21027:21027/udp"')
                 + _items("volumes", "./syncthing-data:/var/syncthing", f"{shared}:/var/syncthing/downloads")),
        _service("stremio-server", "    image: tsaridas/stremio-docker:latest\n    network_mode: host\n"
                 + _items("environment", f"IPADDRESS={ip}", "WEBUI_INTERNAL_PORT=8088", "NO_CORS=1",
                           "NODE_OPTIONS=--max-old-space-size=4096")
                 + _items("volumes", "./stremio-cache:/root/.stremio-server")),
        _service("uptime-kuma", "    image: louislam/uptime-kuma:2\n" + _items("ports", '"127.0.0.1:3001:3001"')
                 + _items("volumes", "./uptime-kuma-data:/app/data")),
        _service("portainer", "    image: portainer/portainer-ce:latest\n" + _items("ports", '"127.0.0.1:9000:9000"')
                 + _items("volumes", "/var/run/docker.sock:/var/run/docker.sock", "./portainer-data:/data")),
        _service("open-webui", "    image: ghcr.io/open-webui/open-webui:main\n    network_mode: host\n"
                 + _items("environment", "PORT=8089", "HOST=127.0.0.1", "OLLAMA_BASE_URL=http://127.0.0.1:11434")
                 + _items("volumes", "./open-webui-data:/app/backend/data")),
        _service("tailscale", "    image: tailscale/tailscale:latest\n    network_mode: host\n"
                 + _items("environment", "TS_STATE_DIR=/var/lib/tailscale", "TS_USERSPACE=false")
                 + _items("volumes", "./tailscale-data:/var/lib/tailscale", "/dev/net/tun:/dev/net/tun")
                 + _items("cap_add", "NET_ADMIN", "NET_RAW") + _TAILSCALE_ENTRY),
    ]
    return _HEAD + "\n".join(blocks)


def env_text(samba_pass: str, vw_signups: bool) -> str:
    return f"SMB_PASSWORD='{samba_pass}'\nVW_SIGNUPS={'true' if vw_signups else 'false'}\n"


def smb_conf(user: str) -> str:
    general = ["server string = NextLoom", "workgroup = WORKGROUP", "security = user", "map to guest = never", "restrict anonymous = 2",
               "idmap config * : range = 3000-7999", "server min protocol = SMB3", "smb encrypt = required", "server signing = mandatory",
               "load printers = no", "printing = bsd", "printcap name = /dev/null", "disable spoolss = yes", "host msdfs = no",
               "unix extensions = no", "strict locking = no", "vfs objects = fruit streams_xattr", "fruit:metadata = stream",
               "fruit:model = MacSamba", "fruit:posix_rename = yes", "fruit:veto_appledouble = no"]
    share = ["path = /storage", "comment = NextLoom dosyalari", "browseable = yes", "read only = no", "guest ok = no",
             f"valid users = {user}", f"force user = {user}", "force group = smb", "create mask = 0664", "directory mask = 0775",
             "oplocks = no", "level2 oplocks = no"]
    return "\n    ".join(["[global]", *general]) + "\n\n" + "\n    ".join([f"[{sambacfg.MAIN_SHARE}]", *share]) + "\n"


def _live_ports() -> dict:
    """Gecerli dis portlar: kullanici panelden degistirmis olabilir."""
    import catalog as C
    try:
        text = C.CADDYFILE.read_text()
    except OSError:
        text = ""
    return {sid: svcports.site_port(text, s["upstream"]) or s["pubport"] for sid, s in SERVICES.items() if s["pubport"]}


def caddy_blocks(ip: str, current: str) -> str:
    """Var olan Caddyfile'a eksik servis bloklarini ekler (secimden bagimsiz hepsi: 'Kur' yalnizca konteyneri baslatsin)."""
    out = current
    for sid, s in SERVICES.items():
        if not s["pubport"] or svcports.site_port(out, s["upstream"]) or f":{s['pubport']} {{" in out:   # portu panelden degismis olabilir
            continue
        proxy = f"\treverse_proxy 127.0.0.1:{s['upstream']}"
        if sid == "qbittorrent":   # bu satirlar olmadan qBittorrent girisi reddeder
            proxy += (" {\n\t\theader_up Host {upstream_hostport}\n\t\theader_up Origin http://{upstream_hostport}\n"
                      "\t\theader_up Referer http://{upstream_hostport}/\n\t}")
        out = out.rstrip("\n") + (f"\n\n# {s['label']}\n{ip}:{s['pubport']} {{\n\ttls internal {{\n\t\tprotocols tls1.2 tls1.3\n\t}}\n{proxy}\n"
                                   "\theader {\n\t\tStrict-Transport-Security \"max-age=31536000\"\n\t\tX-Content-Type-Options nosniff\n\t\t-Server\n\t}\n}\n")
    return out


def _bad_password(p) -> bool:
    # ters egik cizgi: .env'de kapanis tirnagini kacirabilir, o zaman compose projesi hic okunamaz
    return not isinstance(p, str) or not 8 <= len(p) <= 128 or any(c in p for c in "'\\\n\r\x00")


def validate(req, installed: set) -> str:
    """'' ya da kullaniciya gosterilecek hata."""
    services = req.get("services") if isinstance(req, dict) else None
    if not isinstance(services, list) or not services or not all(isinstance(s, str) and s in SERVICES for s in services):
        return "En az bir geçerli servis seçin."
    wanted = set(services) - set(installed)
    if "samba" in wanted:
        if not sambacfg.valid_user(req.get("samba_user")):
            return "Samba kullanıcı adı geçersiz: küçük harf, rakam, - ve _ kullanın; root gibi sistem adları olamaz."
        if _bad_password(req.get("samba_pass")):
            return "Samba parolası en az 8 karakter olmalı; tek tırnak (') ve ters eğik çizgi (\\) içermemeli."
    if "adguardhome" in wanted:
        import re
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,32}", str(req.get("adguard_user") or "")):   # svcmanage.ADGUARD_USER
            return "AdGuard kullanıcı adında yalnızca harf, rakam, nokta, - ve _ olabilir."
        if _bad_password(req.get("adguard_pass")):
            return "AdGuard parolası en az 8 karakter olmalı; tek tırnak (') ve ters eğik çizgi (\\) içermemeli."
    return ""


# ---------------------------------------------------------------------------- sunucuda calisan kisim


class Refused(Exception):
    """Hicbir sey degistirmeden durma nedeni."""


def _paths():
    import features as F
    return F.EV / "docker-compose.yml", F.EV / ".env", F.EV / "samba" / "smb.conf", F.EV / MARKER


def _core():
    import features as F
    return SimpleNamespace(DATA=Path(F.LAYOUT.config))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _marker() -> tuple[str, set]:
    """('fresh'|'partial'|'existing', kurulu servisler)."""
    import features as F
    compose, _, _, marker = _paths()
    if F.LAYOUT.legacy:
        return "existing", set()
    if not compose.exists():
        return "fresh", set()
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        if _sha(compose) in (data["compose_sha"], data.get("next_sha")):
            return "partial", set(data["installed"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return "existing", set()


async def _containers() -> tuple[int, str, list]:
    """(rc, cikti, [(ad, compose calisma klasoru)])."""
    import features as F
    rc, out = await F.sh("docker", "ps", "-a", "--format", '{{.Names}}|{{.Label "com.docker.compose.project.working_dir"}}', timeout=30)
    return rc, out, [(n, wd) for n, _, wd in (line.partition("|") for line in out.splitlines())] if rc == 0 else []


def _also_installed(containers: list) -> set:
    """Isaretin bilmedigi kurulumlar: panelin 'Kur' ile ekledigi (konteyneri var) ya da kurulup panelden kaldirilan."""
    import features as F
    import svcmanage as S
    here = {name for name, wd in containers if name in SERVICES and Path(wd or "/") == F.EV}
    return here | {sid for sid, e in S.removed(_core()).items() if sid in SERVICES and not (isinstance(e, dict) and e.get("never"))}


def _atomic(path: Path, text: str, mode: int = 0o644) -> None:
    """Yarida kesilirse dosya ya eski ya yeni haliyle kalir, yarim kalmaz."""
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def _write_marker(installed: set, compose_sha: str = "", next_sha: str = "") -> None:
    compose, _, _, marker = _paths()
    data = {"installed": sorted(installed), "compose_sha": compose_sha or _sha(compose)}
    if next_sha:
        data["next_sha"] = next_sha
    _atomic(marker, json.dumps(data))


def _write_compose(text: str, installed: set) -> None:
    """Isaret compose'dan once yeni halini de tanir: araya kesinti girerse kurulum 'baskasinin' sayilmaz."""
    compose = _paths()[0]
    new = hashlib.sha256(text.encode()).hexdigest()
    _write_marker(installed, _sha(compose) if compose.exists() else new, new)
    _atomic(compose, text)


async def status() -> dict:
    import catalog as C
    state, installed = _marker()
    if state == "partial":
        installed |= _also_installed((await _containers())[2])
    ip = await C.lan_ip()
    out, ports = [], _live_ports()
    for sid, s in SERVICES.items():
        url = f"https://{ip}:{ports[sid]}" if s["pubport"] else (f"\\\\{ip}\\{sambacfg.MAIN_SHARE}" if sid == "samba" else "")
        out.append({"id": sid, "label": s["label"], "desc": s["desc"], "next": s["next"].replace("SUNUCU", ip),
                    "installed": sid in installed, "url": url})
    return {"state": state, "services": out}


async def _check(req) -> tuple[str, set, str]:
    """Hicbir sey yazmadan once: kurulum uygun mu. (durum, kurulu, ip)"""
    import catalog as C
    import features as F
    state, installed = _marker()
    if state == "existing":
        raise Refused("Bu sunucuda servisler zaten kurulu (ya da eski düzende); hiçbir şeye dokunulmadı.")
    if not C.CADDYFILE.is_file():
        raise Refused("Caddy bulunamadı. Önce sihirbazın Panel adımını çalıştırın.")
    smb = F.EV / "samba" / "smb.conf"
    if smb.is_dir():
        raise Refused(f"{smb} bir klasör; silip yeniden deneyin.")
    rc, out, containers = await _containers()
    if rc != 0:
        raise Refused("Docker'a ulaşılamadı: " + out.strip()[-200:])
    for name, wd in containers:
        if name in SERVICES and Path(wd or "/") != F.EV:
            raise Refused(f"'{name}' adlı bir konteyner başka yoldan kurulmuş; önce onu kaldırın.")
    if state == "partial":
        installed |= _also_installed(containers)
    err = validate(req, installed)
    if err:
        raise Refused(err)
    ip = await C.lan_ip()
    if ip.startswith("127."):
        raise Refused("Sunucunun ev ağı adresi bulunamadı; ağ bağlantısını denetleyin.")
    return state, installed, ip


def _write_files(state: str, req: dict, new: set, ip: str, installed: set) -> None:
    import features as F
    compose, env, smb, _ = _paths()
    F.DOWNLOADS.mkdir(parents=True, exist_ok=True)   # Docker olusturursa root'a ait olur
    for s in SERVICES.values():
        for d in s["data_dirs"]:
            (F.EV / d).mkdir(parents=True, exist_ok=True)
    smb.parent.mkdir(parents=True, exist_ok=True)
    samba = "samba" in new
    user = req["samba_user"] if samba else PLACEHOLDER_USER
    password = req["samba_pass"] if samba else secrets.token_urlsafe(18)
    if state == "fresh":
        keys = ("SMB_PASSWORD=", "VW_SIGNUPS=")
        old = [ln for ln in env.read_text().splitlines() if not ln.startswith(keys)] if env.exists() else []
        _private(env, "".join(ln + "\n" for ln in old) + env_text(password, True))
        _atomic(smb, smb_conf(user))
        _write_compose(compose_text(ip, os.getuid(), os.getgid(), user), installed)   # compose en son: varsa digerleri de tamdir
    elif samba:   # sonradan eklenen Samba: yalnizca hesap ve parola satiri degisir (panelin Samba ayarlariyla ayni yol)
        old_compose, old_conf = compose.read_text(encoding="utf-8"), smb.read_text(encoding="utf-8")
        new_compose, new_conf = sambacfg.apply(old_compose, old_conf, user, sambacfg.state(old_compose, old_conf)["depo"])
        lines = [ln for ln in env.read_text().splitlines() if not ln.startswith("SMB_PASSWORD=")]
        _private(env, "".join(ln + "\n" for ln in lines) + f"SMB_PASSWORD='{password}'\n")
        _atomic(smb, new_conf)
        _write_compose(new_compose, installed)


def _private(path: Path, text: str) -> None:
    _atomic(path, text, 0o600)


async def _firewall() -> None:
    """Kurallar eklenir, guvenlik duvari ACILMAZ (sihirbazin Guvenlik adimi acar)."""
    import catalog as C
    import features as F
    rc, _ = await F.sh("ufw", "version", sudo=True)
    if rc != 0:
        await F.sh("env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "-o", "DPkg::Lock::Timeout=600", "install", "-y", "ufw",
                   sudo=True, mut=True, timeout=900)
    ports = _live_ports()
    for src in await C.lan_sources():
        for sid, s in SERVICES.items():
            for port in (ports[sid],) if s["pubport"] else s["ufw"]:
                rc, out = await F.sh("ufw", "allow", "from", src, "to", "any", "port", str(port), "proto", "tcp",
                                     "comment", f"NextLoom {sid}", sudo=True, mut=True)
                if rc != 0:
                    print(f"UYARI: güvenlik duvarı kuralı eklenemedi ({sid} {port}): {out.strip()[-120:]}", flush=True)


async def prepare_adguard() -> None:
    """53 numarali port systemd-resolved'daysa bosaltir (restore.sh ile ayni ayar)."""
    import features as F
    rc, out = await F.sh("ss", "-lnu", timeout=10)
    if rc != 0 or "127.0.0.53" not in out:
        return
    await F.sh("mkdir", "-p", "/etc/systemd/resolved.conf.d", sudo=True, mut=True)
    await F.sh("tee", "/etc/systemd/resolved.conf.d/nextloom-adguard.conf", stdin="[Resolve]\nDNSStubListener=no\n", sudo=True, mut=True)
    await F.sh("ln", "-sf", "/run/systemd/resolve/resolv.conf", "/etc/resolv.conf", sudo=True, mut=True)
    await F.sh("systemctl", "restart", "systemd-resolved", sudo=True, mut=True, timeout=60)
    await asyncio.sleep(2)


async def apply(req: dict) -> dict:
    """Yalnizca ekler: kurulu servisler durdurulmaz, var olan ayarlar bastan yazilmaz."""
    import catalog as C
    import features as F
    import svcmanage as S
    state, installed, ip = await _check(req)
    new = set(req["services"]) - installed
    compose = _paths()[0]

    print("Ayar dosyaları yazılıyor...", flush=True)
    _write_files(state, req, new, ip, installed)
    _write_marker(installed)
    core = _core()
    gone = S.removed(core)
    for sid in installed:   # panelden eklenmis olan artik "kurulmadi" sayilmasin
        if gone.get(sid, {}).get("never"):
            del gone[sid]
    for sid in SERVICES:
        if sid not in installed:
            gone.setdefault(sid, {"project": PROJECT, "never": True})
    S.save_removed(core, gone)

    print("HTTPS adresleri hazırlanıyor...", flush=True)
    current = C.CADDYFILE.read_text()
    text = caddy_blocks(ip, current)
    if text != current:
        await C.caddy_apply(text)
    print("Güvenlik duvarı kuralları ekleniyor...", flush=True)
    await _firewall()

    ok, failed = [], {}
    base = ["docker", "compose", "-p", PROJECT, "--project-directory", str(F.EV), "-f", str(compose)]
    for sid in [s for s in SERVICES if s in new]:
        label = SERVICES[sid]["label"]
        print(f"{label} kuruluyor (indirme birkaç dakika sürebilir)...", flush=True)
        if sid == "adguardhome":
            await prepare_adguard()
        rc, out = await F.sh(*base, "up", "-d", "--no-deps", sid, timeout=1800, mut=True)
        error = "" if rc == 0 else out.strip()[-300:] or f"kod {rc}"
        if not error and sid == "adguardhome":
            error = await S.adguard_setup(req["adguard_user"], req["adguard_pass"])
        if error:
            failed[sid] = error
            print(f"BAŞARISIZ: {label}: {error}", flush=True)
            await F.sh(*base, "rm", "-s", "-f", sid, timeout=180, mut=True)   # yarim konteyner kalmasin: kart 'Kur' olarak durur
            # panel, konteyner varken 'kurulmadi' kaydini silmis olabilir: geri yazilmazsa kart kaybolur
            S.save_removed(core, {**S.removed(core), sid: {"project": PROJECT, "never": True}})
            continue
        ok.append(sid)
        installed.add(sid)
        _write_marker(installed)
        gone = S.removed(core)
        gone.pop(sid, None)
        S.save_removed(core, gone)
        print(f"Hazır: {label}", flush=True)
    return {"ok": ok, "failed": failed}


def _request_file() -> Path:
    return Path(layout.paths().config) / REQUEST


def save_request(text: str) -> None:
    json.loads(text)   # bozuk istek diske yazilmasin
    path = _request_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    _private(path, text)


def main(argv: list) -> int:
    cmd = argv[0] if argv else ""
    if cmd == "status":
        print(json.dumps(asyncio.run(status())))
    elif cmd == "request":
        try:
            save_request(sys.stdin.read())
        except ValueError:
            print("Geçersiz istek.", file=sys.stderr)
            return 1
    elif cmd == "drop-request":
        _request_file().unlink(missing_ok=True)
    elif cmd == "apply":
        path = _request_file()
        try:
            req = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print("Kurulum isteği bulunamadı; sihirbazdan yeniden başlatın.", file=sys.stderr)
            return 1
        finally:
            path.unlink(missing_ok=True)
        try:
            result = asyncio.run(apply(req))
        except (Refused, RuntimeError, OSError, ValueError) as e:
            print(f"HATA: {e}", flush=True)
            return 1
        if result["failed"]:
            print("Bazı servisler kurulamadı: " + ", ".join(result["failed"]), flush=True)
            return 1
        print("Tamamlandı.", flush=True)
    else:
        print("kullanim: basestack.py status|request|drop-request|apply", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
