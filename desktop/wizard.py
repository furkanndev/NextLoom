"""Kurulum sihirbazinin SSH katmani: Windows'un OpenSSH araclariyla sunucudaki deploy/remote betiklerini yonetir.

Parola hicbir dosyaya ya da komut satirina yazilmaz: sunucu parolasi yalnizca gorunen konsol penceresinde ssh/sudo tarafindan sorulur,
panel parolasi stdin ile gonderilir.
"""
import base64
import ipaddress
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import tempfile
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import winwifi

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
HOST_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.\-]{0,100}[A-Za-z0-9])?$")
USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
BACKUP_RE = re.compile(r"^(?:nextloom|homelab)-\d{8}-\d{6}\.tar\.gz$")
SERVICE_RE = re.compile(r"^[a-z0-9_-]{1,64}$")
SMB_USER_RE = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
APP = "nextloom/app"
REMOTE = f"{APP}/deploy/remote"
BACKUPS = "nextloom/backups"   # sunucuda, ana dizine gore
DIRECT_SERVER, DIRECT_PC = "10.10.10.150", "10.10.10.2"   # varsayilanlar, directlink.sh ile ayni
DIRECT_OLD = "10.10.10.1"   # onceki varsayilan: adresini bildirmeyen eski betikler bunu kullanir
SHARED_PC = "192.168.137.1"   # Windows internet paylasimi kabloya hep bu adresi verir (/24)
CARD_RE = re.compile(r"^[A-Za-z0-9._-]{1,15}$")
GUID_RE = re.compile(r"^\{[0-9A-Fa-f-]{36}\}$")
DEPO_DRIVE = "P"
BASESTACK = f"{APP}/server/basestack.py"   # temel servisler: status / request / drop-request (apply is olarak calisir)
INCOMING = f"{APP}/server/incoming.py"     # sihirbazdan gelen projeleri yerlestirir
DEPODISK = f"{APP}/server/depodisk.py"     # ayri disk bolumunu /depo'ya baglar
INBOX = "nextloom/inbox"
MAX_PROJECT = 500 * 1024 * 1024            # panelin zip siniriyla ayni (projects.MAX_ZIP)
STEPS = ("connect", "update", "docker", "ip", "panel", "restore", "services", "projects", "firewall", "verify")
JOBS = ("update", "docker", "panel", "restore", "services", "firewall")


def _tool(name: str) -> str:
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "OpenSSH" / f"{name}.exe"
    return str(exe) if exe.is_file() else (shutil.which(name) or name)


class Target:
    def __init__(self, host: str, user: str, port: int = 22):
        host, user = str(host).strip(), str(user).strip()
        if not HOST_RE.match(host):
            raise ValueError("Sunucu adresi geçersiz.")
        if not USER_RE.match(user) or user == "root":
            raise ValueError("Kullanıcı adı geçersiz (küçük harf, rakam, - ve _; root olamaz).")
        self.host, self.user, self.port = host, user, int(port)

    @property
    def login(self) -> str:
        return f"{self.user}@{self.host}"


def _opts(t: Target) -> list[str]:
    return ["-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=15"]


def ssh_argv(t: Target, remote_args: list[str]) -> list[str]:
    return [_tool("ssh"), *_opts(t), "-p", str(t.port), t.login, " ".join(shlex.quote(a) for a in remote_args)]


def connect_script(t: Target, pubkey: Path) -> str:
    """Gorunen konsolda calisir: anahtari ekler, parolasiz sudo kurar. Sunucu parolasi burada sorulur."""
    ssh = f'"{_tool("ssh")}" -o StrictHostKeyChecking=accept-new -p {t.port}'
    sudoers = f"/etc/sudoers.d/99-nextloom-{t.user}"
    add_key = "umask 077; mkdir -p ~/.ssh && tr -d '\\r' >> ~/.ssh/authorized_keys"
    line = f"{t.user} ALL=(ALL) NOPASSWD:ALL"
    # Debian'da root parolasi belirlendiyse kullanici sudo grubunda olmaz (sudo kurulu bile olmayabilir): su ile yapilir
    add_sudo = (f"if command -v sudo >/dev/null && sudo -v; then f=$(mktemp) && echo '{line}' > $f && sudo visudo -cf $f && "
                f"sudo install -m 0440 -o root -g root $f {sudoers}; r=$?; rm -f $f; exit $r; else "
                f"echo 'Bu kullanicinin sudo yetkisi yok. Simdi ROOT parolasi sorulacak.'; "
                f"su -c 'PATH=$PATH:/usr/sbin:/sbin; command -v sudo >/dev/null || apt-get install -y sudo; "
                f"echo {t.user} ALL=\\(ALL\\) NOPASSWD:ALL > {sudoers} && chmod 440 {sudoers}'; fi")
    return "\r\n".join([
        "@echo off", "chcp 65001 >nul",
        f"echo NextLoom: {t.login} sunucusuna baglaniliyor.",
        "echo Parola sorulunca SUNUCU parolanizi yazin (yazarken gorunmez). Parola kaydedilmez.",
        "echo.", "echo [1/2] Bu bilgisayarin anahtari ekleniyor",
        f'type "{pubkey}" | {ssh} {t.login} "{add_key}"',
        "if errorlevel 1 goto hata", "echo.", "echo [2/2] Panelin ihtiyac duydugu parolasiz sudo ayari",
        f'{ssh} -t {t.login} "{add_sudo}"',
        "if errorlevel 1 goto hata", "echo.", "echo TAMAM. Bu pencereyi kapatip sihirbazda Denetle'ye basin.", "pause", "exit /b 0",
        ":hata", "echo.", "echo Basarisiz oldu. Yukaridaki hatayi okuyun.", "pause", "exit /b 1", ""])


def net_use_console(command: str) -> None:
    """Parola sorulabilsin diye yeni konsol acar. 'start' kullanilmaz: basligi tirnaksiz gecince onu program adi sanar."""
    subprocess.Popen(["cmd.exe", "/k", command], creationflags=NEW_CONSOLE)


# Kapali sunucuyu uyandirabilecek kart: fiziksel, kablosuz ya da USB olmayan; kablosu takili olan once.
WIRED_MAC_SH = """first=
for d in /sys/class/net/*; do
  [ -e "$d/device" ] && [ ! -e "$d/wireless" ] || continue
  case "$(readlink -f "$d/device")" in */usb*) continue;; esac
  if [ "$(cat "$d/carrier" 2>/dev/null)" = 1 ]; then cat "$d/address"; exit; fi
  [ -n "$first" ] || first="$(cat "$d/address")"
done
echo "$first"
"""


# Kablolu, takili ve internet vermeyen kartlar (cable); internete cikan fiziksel kartlar, en oncelikli once (net).
ADAPTERS_PS = """$all = @(Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' } | ForEach-Object {
  $r = Get-NetRoute -InterfaceIndex $_.ifIndex -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Sort-Object { $_.RouteMetric + $_.InterfaceMetric } | Select-Object -First 1
  [pscustomobject]@{ a = $_; metric = $(if ($r) { $r.RouteMetric + $r.InterfaceMetric } else { -1 }) } })
$cable = @($all | Where-Object { $_.metric -lt 0 -and $_.a.PhysicalMediaType -eq '802.3' } | ForEach-Object {
  $ips = @(Get-NetIPAddress -InterfaceIndex $_.a.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | ForEach-Object { ,@($_.IPAddress, [int]$_.PrefixLength, "$($_.PrefixOrigin)") })
  @{ name = $_.a.Name; guid = "$($_.a.InterfaceGuid)"; index = [int]$_.a.ifIndex; ips = $ips } })
$net = @($all | Where-Object { $_.metric -ge 0 } | Sort-Object metric | ForEach-Object { @{ name = $_.a.Name; guid = "$($_.a.InterfaceGuid)" } })
ConvertTo-Json -Compress -Depth 5 @{ cable = $cable; net = $net }"""

# Yonetici olarak calisir. Windows ayni anda tek paylasima izin verir: acik olan once kapanir.
SHARING_OFF_PS = """$ErrorActionPreference = 'Stop'
$s = New-Object -ComObject HNetCfg.HNetShare
$all = @(foreach ($c in $s.EnumEveryConnection) { [pscustomobject]@{ guid = $s.NetConnectionProps.Invoke($c).Guid; cfg = $s.INetSharingConfigurationForINetConnection.Invoke($c) } })
foreach ($x in $all) { if ($x.cfg.SharingEnabled) { $x.cfg.DisableSharing() } }
"""


# Kablo karti otomatik adres istemeyen sunucuda root olarak calisir (Ubuntu Server kurulurken kablosuz birakilan kart boyle kalir).
# .cmd dosyasinda tirnak icine girer: icinde tirnak ve yuzde isareti olamaz.
DHCP_SH = ("I=$(grep -l @MAC@ /sys/class/net/*/address | cut -d/ -f5); test $I || exit 1; "
           "if command -v nmcli >/dev/null && ! LC_ALL=C nmcli -g GENERAL.STATE dev show $I | grep -q unmanaged; then "
           "nmcli con add type ethernet ifname $I con-name nextloom-kablo-oto ipv4.method auto; nmcli con up nextloom-kablo-oto; "
           "elif command -v netplan >/dev/null; then netplan set ethernets.$I.dhcp4=true && netplan apply; "
           "else grep -q iface.$I.inet /etc/network/interfaces || { echo allow-hotplug $I; echo iface $I inet dhcp; } >> /etc/network/interfaces; ifup --force $I; fi; "
           "sleep 8; ip -br a")


def ssh_open(ip: str) -> bool:
    try:
        with socket.create_connection((ip, 22), timeout=1.5):
            return True
    except OSError:
        return False


def direct_error(ip: str, pc: str, lan: str = "") -> str:
    """Kablo adresleri kullanilamazsa nedeni, uygunsa bos metin. lan: sunucunun ev agi adresi (192.168.1.10/24)."""
    try:
        a, b = ipaddress.IPv4Address(ip), ipaddress.IPv4Address(pc)
        home = ipaddress.IPv4Interface(lan).network if lan else None
    except ValueError:
        return "Kablo adreslerini 10.10.10.150 biçiminde yazın."
    net = ipaddress.ip_network(f"{a}/24", strict=False)
    if not any(net.subnet_of(ipaddress.ip_network(n)) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        return "Kablo için özel bir adres seçin: 10.x.x.x, 172.16-31.x.x ya da 192.168.x.x."
    if b not in net:
        return "Kablonun iki ucunda ilk üç sayı aynı olmalı (örnek: 10.10.10.150 ve 10.10.10.2)."
    if a == b:
        return "Sunucu ve bilgisayar aynı kablo adresini alamaz."
    if {a, b} & {net.network_address, net.broadcast_address}:
        return "Son sayı 1 ile 254 arasında olmalı."
    if home and net.overlaps(home):
        return f"Kablo adresi ev ağınızla ({home}) çakışıyor; başka bir aralık seçin."
    return ""


class Wizard:
    def __init__(self, cfg_dir: Path, bundle: Path | None):
        self.dir = Path(cfg_dir)
        self.bundle = bundle
        self.file = self.dir / "wizard.json"
        self.known_hosts = Path.home() / ".ssh" / "known_hosts"
        self.data = {"host": "", "user": "", "done": [], "backup": "", "projects": [], "cable": None}   # cable: actigimiz internet paylasimi
        self.target: Target | None = None
        self.silent: tuple[str, str] | None = None   # kabloda gorulen ama IPv4 adresi olmayan sunucu: (IPv6 adresi, MAC)
        self.progress = {"sent": 0, "total": 0}
        try:
            self.data.update(json.loads(self.file.read_text(encoding="utf-8")))
            self.target = Target(self.data["host"], self.data["user"])
        except (OSError, ValueError, TypeError):
            pass

    # ---------------------------------------------------------------- durum
    def save(self) -> None:
        if self.target:
            self.data.update(host=self.target.host, user=self.target.user)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def mark(self, step: str) -> None:
        if step in STEPS and step not in self.data["done"]:
            self.data["done"].append(step)
        self.save()

    def state(self) -> dict:
        return {**self.data, "done": list(self.data["done"])}

    def reset(self) -> dict:
        self.data = {"host": "", "user": "", "done": [], "backup": "", "projects": self.data["projects"],   # klasorler sonraki sunucuda da lazim
                     "cable": self.data["cable"]}   # Windows ayari sunucuya bagli degil: acik kaldiysa kapatilabilsin
        self.target = None
        self.save()
        return self.state()

    # ---------------------------------------------------------------- yardimcilar
    def _ssh(self, args: list[str], stdin: str | None = None, timeout: int = 60):
        if not self.target:
            return subprocess.CompletedProcess([], 255, "", "Önce Bağlan adımını tamamlayın.")
        try:
            r = subprocess.run(ssh_argv(self.target, args), input=None if stdin is None else stdin.encode(),
                               stdin=subprocess.DEVNULL if stdin is None else None,
                               capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        except (subprocess.TimeoutExpired, OSError) as e:
            return subprocess.CompletedProcess([], 255, "", str(e))
        text = lambda v: v.decode("utf-8", "replace") if isinstance(v, bytes) else (v or "")   # noqa: E731
        return subprocess.CompletedProcess(r.args, r.returncode, text(r.stdout), text(r.stderr))

    def _scp(self, src: Path, dest: str, timeout: int = 3600):
        argv = [_tool("scp"), *_opts(self.target), "-P", str(self.target.port), str(src), f"{self.target.login}:{dest}"]
        try:
            return subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except (subprocess.TimeoutExpired, OSError) as e:
            return subprocess.CompletedProcess(argv, 255, "", str(e))

    @staticmethod
    def _fail(r, default="İşlem başarısız.") -> dict:
        return {"ok": False, "error": ((r.stderr or "") + (r.stdout or "")).strip()[-400:] or default}

    def _json(self, r) -> dict | None:
        try:
            return json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else None
        except (ValueError, IndexError):
            return None

    # ---------------------------------------------------------------- 1) baglan
    def connect_start(self, host: str, user: str) -> dict:
        try:
            t = Target(host, user)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        if self.data["host"] and (self.data["host"], self.data["user"]) != (t.host, t.user):
            self.data.update(done=[], backup="")
        self.target = t
        self.save()
        key = Path.home() / ".ssh" / "id_ed25519"
        try:
            if not key.with_suffix(".pub").is_file():
                key.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run([_tool("ssh-keygen"), "-t", "ed25519", "-N", "", "-f", str(key)], check=True,
                               capture_output=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            script = self.dir / "baglan.cmd"
            script.write_text(connect_script(t, key.with_suffix(".pub")), encoding="utf-8", newline="")
            subprocess.Popen(["cmd.exe", "/c", str(script)], creationflags=NEW_CONSOLE)
        except (OSError, subprocess.CalledProcessError) as e:
            return {"ok": False, "error": "Bağlantı penceresi açılamadı: " + str(e)[:200]}
        return {"ok": True}

    def connect_check(self) -> dict:
        r = self._ssh(["sh", "-c", "sudo -n true 2>/dev/null && echo SUDO || echo NOSUDO"], timeout=30)
        err = r.stderr or ""
        if r.returncode != 0:
            reason = "hostkey" if "REMOTE HOST IDENTIFICATION" in err else "auth" if "Permission denied" in err else "offline"
            return {"ok": False, "reason": reason, "error": err.strip()[-300:]}
        if "NOSUDO" in r.stdout:
            return {"ok": False, "reason": "sudo", "error": "Parolasız sudo henüz kurulmadı."}
        copied = self._send_bundle()
        if not copied["ok"]:
            return {**copied, "reason": "bundle"}
        self.mark("connect")
        return {"ok": True}

    def forget_host_key(self) -> dict:
        """Sunucu yeniden kuruldugunda eski kimlik kaydini siler (arayuz once onay ister)."""
        if not self.target:
            return {"ok": False, "error": "Sunucu seçilmedi."}
        r = subprocess.run([_tool("ssh-keygen"), "-R", self.target.host], capture_output=True, text=True, errors="replace",
                           stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        return {"ok": r.returncode == 0}

    def _send_bundle(self) -> dict:
        if not self.bundle or not Path(self.bundle).is_file():
            return {"ok": False, "error": "Bu uygulamada gömülü kurulum dosyası yok."}
        name = Path(self.bundle).name
        r = self._scp(Path(self.bundle), name, timeout=600)
        if r.returncode != 0:
            return self._fail(r, "Kurulum dosyası gönderilemedi.")
        r = self._ssh(["bash", name, "--extract"], timeout=120)
        return {"ok": True} if r.returncode == 0 else self._fail(r, "Kurulum dosyası açılamadı.")

    # ---------------------------------------------------------------- arka plan adimlari
    def _job_args(self, step: str, params: dict) -> list[str] | None:
        if step in ("update", "docker", "services"):
            return [f"{REMOTE}/{step}.sh"]
        if step == "panel":
            return [f"{APP}/deploy/install.sh", "--sudo", "--caddy", "--skip-password"]
        if step == "restore":
            name, services = str(params.get("name", "")), params.get("services")
            if not BACKUP_RE.match(name) or not isinstance(services, list) or not all(isinstance(s, str) and SERVICE_RE.match(s) for s in services):
                return None
            stopped = params.get("stopped") or []
            if not isinstance(stopped, list) or not all(isinstance(s, str) and SERVICE_RE.match(s) for s in stopped):
                return None
            args = [f"{REMOTE}/restore.sh", f"{BACKUPS}/{name}", "--apply", "--services", ",".join(services) or "-"]
            return args + ["--stopped", ",".join(stopped)] if stopped else args
        if step == "firewall":
            client = str(params.get("client", ""))
            return [f"{REMOTE}/firewall.sh", "enable", client] if re.fullmatch(r"[0-9a-fA-F.:]{3,45}", client) else None
        return None

    def start(self, step: str, params: dict | None = None) -> dict:
        params = dict(params or {})
        if step == "firewall":
            params["client"] = self.client_ip()
        args = self._job_args(step, params)
        if args is None:
            return {"ok": False, "running": False, "error": "Geçersiz adım ya da seçim."}
        r = self._ssh(["bash", f"{REMOTE}/run.sh", "start", step, *args])
        if r.returncode == 0:
            return {"ok": True, "running": True}
        return {**self._fail(r), "running": r.returncode == 3}

    def status(self, step: str) -> dict:
        if step not in JOBS:
            return {"state": "none", "log": ""}
        r = self._ssh(["bash", f"{REMOTE}/run.sh", "status", step], timeout=30)
        res = self._json(r)
        if res is None:
            return {"state": "unreachable", "log": (r.stderr or "").strip()[-300:]}
        if res.get("state") == "done":
            self.mark(step)
        return res

    # ---------------------------------------------------------------- temel servisler
    def services_status(self) -> dict:
        r = self._ssh(["python3", BASESTACK, "status"], timeout=60)
        res = self._json(r)
        return {"ok": True, **res} if res else self._fail(r, "Servis durumu okunamadı.")

    def services_start(self, req) -> dict:
        """Secimi ve parolalari yalnizca stdin ile gonderir (sunucuda 0600 dosya), sonra kurulum isini baslatir."""
        if not isinstance(req, dict):
            return {"ok": False, "running": False, "error": "Geçersiz istek."}
        state = self.status("services").get("state")
        if state == "running":   # suren is kendi istegini okur: ustune yazma
            return {"ok": False, "running": True, "error": "Servis kurulumu zaten sürüyor."}
        if state == "unreachable":
            return {"ok": False, "running": False, "error": "Sunucuya ulaşılamadı."}
        r = self._ssh(["python3", BASESTACK, "request"], stdin=json.dumps(req))
        if r.returncode != 0:
            return {**self._fail(r, "Seçim sunucuya gönderilemedi."), "running": False}
        res = self.start("services")
        if not res["ok"] and not res["running"]:
            self._ssh(["python3", BASESTACK, "drop-request"])
        return res

    def client_ip(self) -> str:
        r = self._ssh(["sh", "-c", "echo $SSH_CONNECTION"], timeout=20)
        return r.stdout.split()[0] if r.returncode == 0 and r.stdout.split() else ""

    # ---------------------------------------------------------------- sabit IP
    def ip_info(self) -> dict:
        res = self._json(self._ssh(["bash", f"{REMOTE}/staticip.sh", "info"], timeout=30))
        return res or {"supported": False}

    def ip_apply(self, ip: str, prefix, gateway: str, dns: str) -> dict:
        """Yeni adresi uygular, o adresten baglanip onaylar; olmazsa sunucu 90 sn sonra eskiye doner."""
        values = [str(ip).strip(), str(prefix).strip(), str(gateway).strip(), str(dns).replace(" ", "")]
        if not all(re.fullmatch(r"[0-9.,]{1,100}", v) for v in values):
            return {"ok": False, "error": "Adres alanlarına yalnızca rakam, nokta ve virgül yazın."}
        new, pre, gw, ns = values
        old = self.target
        # Sunucunun kimlik anahtarlari, guvenilen mevcut baglantidan alinir: yeni adreste eski bir kayit varsa onay reddedilmesin
        keys = self._ssh(["sh", "-c", "cat /etc/ssh/ssh_host_*_key.pub"], timeout=20)
        if new != old.host and keys.returncode == 0:
            self._trust_host(new, keys.stdout)
        r = self._ssh(["bash", f"{REMOTE}/staticip.sh", "apply", f"{new}/{pre}", gw, ns])
        if r.returncode != 0:
            return self._fail(r)
        self.target = Target(new, old.user)
        deadline = time.monotonic() + 75
        while time.monotonic() < deadline:
            time.sleep(4)
            if self._ssh(["bash", f"{REMOTE}/staticip.sh", "confirm", new], timeout=15).returncode == 0:
                self.mark("ip")
                return {"ok": True, "host": new}
        self.target = old
        return {"ok": False, "error": f"{new} adresinden bağlanılamadı. Sunucu en geç 90 saniye içinde eski ayara döner."}

    def _trust_host(self, host: str, pubkeys: str) -> None:
        lines = [f"{host} {' '.join(k.split()[:2])}" for k in pubkeys.splitlines() if k.startswith(("ssh-", "ecdsa-"))]
        if not lines:
            return
        try:
            self.known_hosts.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([_tool("ssh-keygen"), "-R", host, "-f", str(self.known_hosts)], capture_output=True,
                           stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            old = self.known_hosts.read_text(encoding="utf-8", errors="replace") if self.known_hosts.is_file() else ""
            sep = "" if not old or old.endswith("\n") else "\n"
            with open(self.known_hosts, "a", encoding="utf-8", newline="\n") as f:
                f.write(sep + "\n".join(lines) + "\n")
        except OSError:
            pass

    # ---------------------------------------------------------------- panel, yedek, kontrol
    def password_status(self) -> dict:
        """Panel parolasi belirlenmis mi (yedekten gelen de sayilir)."""
        code = "import layout; print('YES' if (layout.paths().config / 'auth.json').is_file() else 'NO')"
        r = self._ssh(["sh", "-c", f'cd {APP}/server && python3 -c "{code}"'], timeout=30)
        ok = r.returncode == 0 and r.stdout.strip() in ("YES", "NO")
        return {"ok": ok, "set": ok and r.stdout.strip() == "YES"}

    def set_panel_password(self, password: str) -> dict:
        password = str(password or "")
        if len(password) < 10 or "\n" in password or "\r" in password:
            return {"ok": False, "error": "Panel parolası en az 10 karakter olmalı."}
        r = self._ssh(["sh", "-c", "systemctl cat nextloom >/dev/null 2>&1 && python3 -c 'import aiohttp' 2>/dev/null || echo YOK"], timeout=30)
        if r.returncode != 0:
            return self._fail(r, "Sunucuya ulaşılamadı.")
        if "YOK" in r.stdout:
            return {"ok": False, "error": "Panel henüz kurulu değil. Önce bu adımdaki 'Paneli kur' düğmesine basın ve 'Tamamlandı' yazmasını bekleyin."}
        r = self._ssh(["python3", f"{APP}/server/app.py", "set-password", "--stdin"], stdin=password + "\n")
        if r.returncode != 0:
            return self._fail(r)
        r = self._ssh(["sudo", "-n", "systemctl", "restart", "nextloom"])
        return {"ok": True} if r.returncode == 0 else self._fail(r)

    def upload_backup(self, path: str) -> dict:
        src = Path(path)
        if not src.is_file() or src.name.endswith(".enc"):
            return {"ok": False, "error": "Şifresiz bir yedek dosyası (.tar.gz) seçin."}
        name = src.name if BACKUP_RE.match(src.name) else time.strftime("nextloom-%Y%m%d-%H%M%S.tar.gz", time.localtime(src.stat().st_mtime))
        part = f"{BACKUPS}/.{name}.part"   # suren bir geri yukleme ayni dosyayi okuyor olabilir: yana yaz, sonra tasi
        r = self._ssh(["mkdir", "-p", "-m", "700", BACKUPS])
        if r.returncode == 0:
            r = self._send_file(src, part)
        if r.returncode == 0:
            size = self._ssh(["stat", "-c", "%s", part])
            if size.returncode != 0 or size.stdout.strip() != str(src.stat().st_size):
                return {"ok": False, "error": "Yedek eksik gönderildi; bağlantıyı kontrol edip yeniden seçin."}
            r = self._ssh(["mv", "-f", part, f"{BACKUPS}/{name}"])
        if r.returncode != 0:
            return self._fail(r, "Yedek gönderilemedi.")
        self.data["backup"] = name
        self.save()
        return {"ok": True, "name": name}

    def upload_progress(self) -> dict:
        return dict(self.progress)

    def _send_file(self, src: Path, dest: str):
        """Dosyayi parca parca SSH'ye yazar; arayuz upload_progress() ile ilerlemeyi okur."""
        self.progress = {"sent": 0, "total": src.stat().st_size}
        argv = ssh_argv(self.target, ["sh", "-c", 'cat > "$1"', "_", dest])
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
            try:
                with open(src, "rb") as f:
                    while chunk := f.read(1 << 20):
                        proc.stdin.write(chunk)
                        self.progress["sent"] += len(chunk)
            except OSError:
                pass   # baglanti koptu: asil hata ssh'nin ciktisinda
            _, err = proc.communicate(timeout=600)
        except (subprocess.TimeoutExpired, OSError) as e:
            return subprocess.CompletedProcess(argv, 255, "", str(e))
        return subprocess.CompletedProcess(argv, proc.returncode, "", (err or b"").decode("utf-8", "replace"))

    # ---------------------------------------------------------------- kendi projeleri
    @staticmethod
    def _git(path: Path, *args: str, timeout: int = 60):
        exe = shutil.which("git")
        if not exe:
            return subprocess.CompletedProcess([], 127, "", "Bu bilgisayarda git kurulu değil (git-scm.com).")
        try:
            return subprocess.run([exe, "-C", str(path), "-c", "core.autocrlf=false", "-c", "core.quotepath=false", *args], capture_output=True, encoding="utf-8",
                                  errors="replace", timeout=timeout, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except (subprocess.TimeoutExpired, OSError) as e:
            return subprocess.CompletedProcess([], 255, "", str(e))

    def project_info(self, path: str, port=None) -> dict:
        """Klasorun son commit'i, portu ve commit edilmemis degisiklik sayisi. port: kullanicinin elle yazdigi."""
        p = Path(path)
        info = {"ok": False, "path": str(p), "name": p.name, "commit": "", "date": "", "dirty": 0, "port": port, "port_given": bool(port), "error": ""}
        if not p.is_dir():
            return {**info, "error": "Klasör bulunamadı (taşınmış ya da silinmiş olabilir)."}
        head = self._git(p, "log", "-1", "--format=%h %cs", "HEAD")
        if head.returncode != 0:
            err = head.stderr.strip()
            known = "not a git repository" in err or "does not have any commits" in err or "ambiguous argument" in err or "bad revision" in err
            return {**info, "error": "Bu klasör git deposu değil ya da hiç commit yok. Önce projeyi commit edin." if known else err[-300:] or "git okunamadı."}
        info["commit"], info["date"] = head.stdout.split()[:2]
        docker = self._git(p, "show", "HEAD:./Dockerfile")
        if docker.returncode != 0:
            return {**info, "error": "Dockerfile commit edilmemiş; önce commit edin." if (p / "Dockerfile").is_file()
                    else "Bu klasörde Dockerfile yok. Sunucu uygulamayı nasıl derleyeceğini bu dosyadan öğrenir."}
        info["dirty"] = len([ln for ln in self._git(p, "status", "--porcelain", "--", ".").stdout.splitlines() if ln.strip()])
        if not port:   # projects.pick_port ile ayni kural: son asamadaki EXPOSE
            m = re.search(r"(?im)^\s*EXPOSE\s+(\d+)", re.split(r"(?im)^\s*FROM\s", docker.stdout)[-1])
            info["port"] = int(m[1]) if m and 1 <= int(m[1]) <= 65535 else None
        return {**info, "ok": True}

    def projects(self) -> list:
        return [self.project_info(x["path"], x.get("port")) for x in self.data["projects"]]

    def project_add(self, path: str) -> dict:
        info = self.project_info(str(Path(path)))
        if not info["ok"]:
            return info
        key = lambda v: re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", Path(v).name.replace("ı", "i")).encode("ascii", "ignore").decode().lower())   # noqa: E731
        if len(key(path)) < 2:
            return {**info, "ok": False, "error": "Klasör adında en az iki harf ya da rakam olmalı."}
        if any(key(x["path"]) == key(path) for x in self.data["projects"]):
            return {**info, "ok": False, "error": "Bu adla bir proje listede zaten var."}
        self.data["projects"].append({"path": info["path"], "port": None})
        self.save()
        return info

    def project_remove(self, path: str) -> dict:
        self.data["projects"] = [x for x in self.data["projects"] if x["path"] != path]
        self.save()
        return {"ok": True}

    def project_port(self, path: str, port) -> dict:
        text = str(port or "").strip()
        if text and not (text.isascii() and text.isdigit() and 1 <= int(text) <= 65535):
            return {"ok": False, "error": "Port 1 ile 65535 arasında bir sayı olmalı."}
        for x in self.data["projects"]:
            if x["path"] == path:
                x["port"] = int(text) if text else None
        self.save()
        return {"ok": True}

    def project_send(self, path: str) -> dict:
        """Son commit'i zip yapip sunucuya yollar; yarim kalan dosya sunucuda proje sayilmaz."""
        self.progress = {"sent": 0, "total": 0}
        x = next((x for x in self.data["projects"] if x["path"] == path), None)
        if not x:
            return {"ok": False, "error": "Proje listede yok."}
        info = self.project_info(path, x.get("port"))
        if not info["ok"]:
            return info
        if not info["port"]:
            return {"ok": False, "error": "Uygulamanın portunu yazın: Dockerfile'da EXPOSE satırı yok."}
        count = self._git(Path(path), "rev-list", "--count", "HEAD").stdout.strip()
        meta = {"name": info["name"], "port": info["port"], "commit": info["commit"], "date": info["date"], "build": int(count) if count.isdigit() else None}
        part = ".gelen.part"
        with tempfile.TemporaryDirectory(prefix="nlproje_") as tmp:
            f = Path(tmp) / "proje.zip"
            r = self._git(Path(path), "archive", "--format=zip", "--prefix=proje/", "-o", str(f), "HEAD", timeout=600)
            if r.returncode != 0:
                return self._fail(r, "Proje paketlenemedi.")
            size = f.stat().st_size
            if size > MAX_PROJECT:
                return {"ok": False, "error": f"Proje {size // 1_000_000} MB; en fazla 500 MB gönderilebilir. Büyük dosyaları depodan çıkarın."}
            r = self._ssh(["mkdir", "-p", "-m", "700", INBOX])
            if r.returncode == 0:
                r = self._send_file(f, f"{INBOX}/{part}")
            if r.returncode != 0:
                return self._fail(r, "Proje gönderilemedi.")
        got = self._ssh(["stat", "-c", "%s", f"{INBOX}/{part}"])
        if got.returncode != 0 or got.stdout.strip() != str(size):
            return {"ok": False, "error": "Proje eksik gönderildi; bağlantıyı kontrol edip yeniden deneyin."}
        r = self._ssh(["python3", INCOMING, "receive", part], stdin=json.dumps(meta), timeout=600)
        res = self._json(r)
        return {"ok": True, **res} if res else self._fail(r, "Sunucu projeyi kabul etmedi.")

    def restore_plan(self) -> dict:
        name = self.data.get("backup", "")
        if not BACKUP_RE.match(name):
            return {"ok": False, "error": "Önce yedek dosyasını seçin."}
        r = self._ssh(["bash", f"{REMOTE}/restore.sh", f"{BACKUPS}/{name}", "--plan"], timeout=900)
        res = self._json(r)
        return {"ok": True, "name": name, **res} if res else self._fail(r, "Yedek incelenemedi.")

    def lid_status(self) -> dict:
        res = self._json(self._ssh(["bash", f"{REMOTE}/lid.sh", "status"], timeout=30))
        return {"ok": True, **res} if res else {"ok": False, "on": False, "laptop": False}

    def lid_set(self, on) -> dict:
        r = self._ssh(["bash", f"{REMOTE}/lid.sh", "on" if on else "off"], timeout=45)
        return {"ok": True} if r.returncode == 0 else self._fail(r)

    # ---------------------------------------------------------------- ayri disk bolumu (/depo)
    def depo_status(self) -> dict:
        r = self._ssh(["python3", DEPODISK, "status"], timeout=40)
        res = self._json(r)
        return {"ok": True, **res} if res else self._fail(r, "Diskler okunamadı.")

    def depo_attach(self, uuid: str) -> dict:
        if not re.fullmatch(r"[A-Za-z0-9-]{4,40}", str(uuid)):
            return {"ok": False, "error": "Geçersiz bölüm."}
        r = self._ssh(["python3", DEPODISK, "attach", str(uuid)], timeout=180)
        return {"ok": True} if r.returncode == 0 else self._fail(r)

    # ---------------------------------------------------------------- dogrudan kablo
    def direct_status(self) -> dict:
        res = self._json(self._ssh(["bash", f"{REMOTE}/directlink.sh", "status"], timeout=30))
        return {"ok": True, **res} if res else {"ok": False, "on": False}

    def direct_set(self, on, ip: str = "", pc: str = "") -> dict:
        args = ["on"] if on else ["off"]
        if on and (ip or pc):
            ip, pc = str(ip).strip(), str(pc).strip()
            error = direct_error(ip, pc)
            if error:
                return {"ok": False, "error": error}
            status = self.direct_status()
            if status.get("custom"):
                args += [ip, pc]
            elif (status.get("ip"), status.get("pc")) != (ip, pc):   # eski betik secilen adresi yok sayardi
                return {"ok": False, "error": "Sunucudaki kurulum dosyaları eski; 1. adımda Denetle'ye basıp yeniden deneyin."}
        r = self._ssh(["bash", f"{REMOTE}/directlink.sh", *args], timeout=90)
        return {"ok": True} if r.returncode == 0 else self._fail(r)

    def direct_pc(self, ip: str = DIRECT_PC) -> dict:
        """Bu bilgisayarin kablolu bagdastiricisina kablo adresini verir. Windows yonetici onayi ister; internet kablosuna dokunmaz."""
        try:
            ip = str(ipaddress.IPv4Address(str(ip).strip()))   # yonetici komutuna girer
        except ValueError:
            return {"ok": False, "error": "Bilgisayarın kablo adresini 10.10.10.2 biçiminde yazın."}
        r = self._powershell("Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' -and $_.PhysicalMediaType -eq '802.3' -and "
                             "-not (Get-NetRoute -InterfaceIndex $_.ifIndex -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue) } | "
                             "ForEach-Object { $_.Name }")
        names = [n.strip() for n in r.stdout.splitlines() if n.strip()]
        if len(names) != 1 or not re.fullmatch(r"[\w #()\-]{1,60}", names[0]):
            return {"ok": False, "error": "Kablolu bağdaştırıcı seçilemedi: sunucuya giden kablo takılı olmalı ve internet bu kablodan gelmemeli. "
                                          f"Bulunan: {', '.join(names) or 'yok'}."}
        address = f"(Get-NetIPAddress -InterfaceAlias '{names[0]}' -AddressFamily IPv4).IPAddress"
        if ip in self._powershell(address).stdout.split():   # zaten ayarli: yonetici onayi istenmez
            return {"ok": True, "adapter": names[0]}
        args = f'interface ipv4 set address name="{names[0]}" static {ip} 255.255.255.0'
        self._powershell(f"Start-Process netsh -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList '{args}'", timeout=180)
        check = self._powershell(address)
        if ip not in check.stdout.split():
            return {"ok": False, "error": "Adres verilemedi. Açılan Windows onay penceresinde 'Evet' demelisiniz."}
        return {"ok": True, "adapter": names[0]}

    def direct_both(self, ip: str = DIRECT_SERVER, pc: str = DIRECT_PC) -> dict:
        """Kablonun iki ucu birden (sabit IP adimi). server: sunucu ucu ayarlandi mi."""
        r = self.direct_set(True, ip, pc)
        if not r["ok"]:
            return {**r, "server": False}
        mine = self.direct_pc(pc)
        return {"ok": True, "server": True} if mine["ok"] else {"ok": False, "server": True, "error": mine["error"]}

    # ---------------------------------------------------------------- kabloyla baglan: Windows'un interneti kablodan paylasilir
    def _cable(self) -> dict:
        """{"cable": {name, guid, ips}, "net": {...}, "on"} ya da {"error"}. Hangi kart oldugu belirsizse tahmin edilmez."""
        found = self._json(self._powershell(ADAPTERS_PS, timeout=60))
        if not found:
            return {"error": "Windows'un ağ kartları okunamadı."}
        cable, net = found.get("cable") or [], found.get("net") or []
        if len(cable) != 1:
            names = ", ".join(str(c.get("name")) for c in cable)
            return {"error": f"Birden fazla kablo takılı ({names}); yalnızca sunucuya giden kablo kalsın." if cable else
                    "Takılı kablo görünmüyor. Kablonun iki ucunu, sunucunun açık olduğunu ve bu bilgisayarın internetinin kablodan değil Wi-Fi'den geldiğini denetleyin."}
        if not net:
            return {"error": "Bu bilgisayar internete bağlı değil. Önce Wi-Fi'ye bağlanın."}
        if not all(GUID_RE.match(str(a.get("guid"))) for a in (cable[0], net[0])):   # yonetici betigine girer
            return {"error": "Windows'un ağ kartları okunamadı."}
        return {"cable": cable[0], "net": net[0], "on": any(i[0] == SHARED_PC for i in cable[0]["ips"])}

    def _elevated(self, script: str, timeout: int = 180):
        """Yonetici onayi (UAC) isteyerek calistirir. Betik diske yazilmaz: araya baska bir sey konamasin."""
        code = base64.b64encode(script.encode("utf-16-le")).decode()
        return self._powershell("$p = Start-Process powershell.exe -Verb RunAs -Wait -PassThru -WindowStyle Hidden -ErrorAction Stop "
                                f"-ArgumentList '-NoProfile','-NonInteractive','-EncodedCommand','{code}'; exit $p.ExitCode", timeout=timeout)

    def cable_status(self) -> dict:
        c = self._cable()
        if "error" in c:
            return {"ok": False, "error": c["error"], "ours": bool(self.data["cable"])}
        fixed = [i[0] for i in c["cable"]["ips"] if i[2] == "Manual" and i[0] != SHARED_PC]
        return {"ok": True, "on": c["on"], "cable": c["cable"]["name"], "net": c["net"]["name"], "fixed": fixed, "ours": bool(self.data["cable"])}

    def cable_share(self, again: bool = False) -> dict:
        """Internet paylasimini kabloya acar; sunucu kablodan adres ve internet alir. again: acik gorunse de yeniden kurar."""
        c = self._cable()
        if "error" in c:
            return {"ok": False, "error": c["error"]}
        if c["on"] and not again:
            return {"ok": True}
        guid = c["cable"]["guid"]
        old = next(([i[0], i[1]] for i in c["cable"]["ips"] if i[2] == "Manual" and i[0] != SHARED_PC), None)
        before = self.data["cable"]
        if not old and before and before["guid"] == guid:
            old = before["old"]
        self.data["cable"] = {"guid": guid, "old": old}   # once kaydedilir: yarida kalirsa eski adres unutulmasin
        self.save()
        # Kart yeniden baslatilir: adres beklemekten vazgecmis sunucu kablo yeni takilmis gibi yeniden sorar
        self._elevated(SHARING_OFF_PS + f"""if ((Get-Service SharedAccess).StartType -eq 'Disabled') {{ Set-Service SharedAccess -StartupType Manual }}
Get-NetAdapter -Physical | Where-Object {{ "$($_.InterfaceGuid)" -eq '{guid}' }} | Restart-NetAdapter
Start-Sleep 3
($all | Where-Object {{ $_.guid -eq '{c["net"]["guid"]}' }}).cfg.EnableSharing(0)
($all | Where-Object {{ $_.guid -eq '{guid}' }}).cfg.EnableSharing(1)
""")
        deadline = time.monotonic() + 25   # kart yeniden acilana kadar gorunmeyebilir
        while time.monotonic() < deadline:
            if self._cable().get("on"):
                return {"ok": True}
            time.sleep(2)
        return {"ok": False, "manual": True, "error": "İnternet paylaşımı açılamadı. Windows onay penceresinde 'Evet' demelisiniz; dediyseniz paylaşımı aşağıdaki gibi elle açın."}

    def cable_unshare(self) -> dict:
        """Yalnizca sihirbazin actigi paylasimi kapatir; kartin onceki sabit adresini geri verir."""
        ours = self.data["cable"]
        if not ours:
            return {"ok": True}
        script = SHARING_OFF_PS
        try:
            if not GUID_RE.match(str(ours["guid"])):
                raise ValueError
            if ours["old"]:
                old = ipaddress.IPv4Interface("%s/%s" % tuple(ours["old"]))
                script += (f"$i = (Get-NetAdapter | Where-Object {{ \"$($_.InterfaceGuid)\" -eq '{ours['guid']}' }}).ifIndex\n"
                           f"netsh interface ipv4 set address name=$i static {old.ip} {old.netmask}\n")
        except (ValueError, KeyError, TypeError):
            return {"ok": False, "error": "Kayıtlı kablo ayarı okunamadı; paylaşımı Windows'tan elle kapatın."}
        r = self._elevated(script)
        if r.returncode != 0 or self._cable().get("on"):
            return {"ok": False, "error": "İnternet paylaşımı kapatılamadı; Windows onayında 'Evet' deyip yeniden deneyin. Açık kalması kurulumu bozmaz."}
        self.data["cable"] = None
        self.save()
        return {"ok": True}

    def cable_find(self) -> dict:
        """Kablonun ucundaki sunucuyu bulur: paylasim agindaki SSH kapisi acik cihazlar."""
        c = self._cable()
        if "error" in c:
            return {"ok": False, "error": c["error"]}
        if not c["on"]:
            return {"ok": False, "error": "Önce 'Kabloyu hazırla'ya basın."}
        ips = [str(i) for i in ipaddress.ip_network(f"{SHARED_PC}/24", strict=False).hosts() if str(i) != SHARED_PC]
        with ThreadPoolExecutor(64) as pool:
            hosts = [ip for ip, ok in zip(ips, pool.map(ssh_open, ips)) if ok]
        if hosts:
            return {"ok": True, "hosts": hosts}
        # IPv6'nin yerel adresi ayar istemez: karti acik her Linux 'buradayim' cagrisina gorunur
        index = int(c["cable"].get("index") or 0)
        r = self._powershell(f"ping.exe -6 -n 3 -w 500 ff02::1%{index} | Out-Null; Get-NetNeighbor -InterfaceIndex {index} -ErrorAction SilentlyContinue | Where-Object {{ "
                             "($_.IPAddress -like '192.168.137.*' -or $_.IPAddress -like 'fe80:*') -and $_.State -in 'Reachable','Stale','Delay','Probe' } | "
                             "ForEach-Object { \"$($_.IPAddress) $($_.LinkLayerAddress)\" }")
        rows = [ln.split() for ln in r.stdout.splitlines() if ln.split()]
        seen = [row[0] for row in rows if row[0] in ips]
        if seen:
            return {"ok": False, "error": f"Sunucu kabloda görünüyor ({seen[0]}) ama SSH kapalı. Sunucunun ekranında şunu yazın: sudo apt install -y openssh-server"}
        self.silent = None
        for row in rows:
            if len(row) == 2 and re.fullmatch(r"fe80:[0-9a-f:]{4,40}", row[0], re.I) and re.fullmatch(r"([0-9A-F]{2}-){5}[0-9A-F]{2}", row[1], re.I):
                addr = f"{row[0]}%{index}"
                if ssh_open(addr):
                    self.silent = (addr, row[1].replace("-", ":").lower())
                    return {"ok": False, "fix": True, "error": "Sunucu kabloda bulundu ama kablodan adres istemiyor. Kullanıcı adını yazıp 'Sunucunun kablo ayarını düzelt'e basın."}
        return {"ok": False, "error": "Sunucu henüz kablodan adres almadı."}

    def cable_fix(self, user: str) -> dict:
        """Kabloda gorulen sunucunun kartini otomatik adrese (DHCP) alir; parolalar acilan pencerede sorulur."""
        if not self.silent:
            return {"ok": False, "error": "Önce 'Sunucuyu bul'a basın."}
        addr, mac = self.silent
        try:
            user = Target("localhost", user).user
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        script = self.dir / "kablo-ayari.cmd"
        command = DHCP_SH.replace("@MAC@", mac)
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            script.write_text("\r\n".join([
                "@echo off", "chcp 65001 >nul", "echo NextLoom: sunucunun kablo karti otomatik adres alacak.",
                "echo SUNUCU parolanizi yazin (yazarken gorunmez, iki kez sorulabilir). Parola kaydedilmez.", "echo.",
                f'"{_tool("ssh")}" -t -o StrictHostKeyChecking=accept-new {user}@{addr.replace("%", "%%")} "sudo sh -c \'{command}\'"',
                "if errorlevel 1 goto hata", "echo.", "echo TAMAM. Bu pencereyi kapatip sihirbazda Sunucuyu bul'a basin.", "pause", "exit /b 0",
                ":hata", "echo.", "echo Basarisiz oldu. Yukaridaki hatayi okuyun.", "pause", "exit /b 1", ""]), encoding="utf-8", newline="")
            subprocess.Popen(["cmd.exe", "/c", str(script)], creationflags=NEW_CONSOLE)
        except OSError as e:
            return {"ok": False, "error": "Pencere açılamadı: " + str(e)[:200]}
        return {"ok": True}

    # ---------------------------------------------------------------- sunucuyu Wi-Fi'ye bagla
    def _wifi(self, command: str, stdin: str | None = None, timeout: int = 60, card: str = ""):
        return self._ssh(["bash", f"{REMOTE}/wifi.sh", command, *([card] if card else [])], stdin=stdin, timeout=timeout)

    def wifi_scan(self, card: str = "") -> dict:
        """card: birden fazla Wi-Fi karti varsa secilen; bos ise kullanilmayan kart (USB olan once)."""
        r = self._wifi("status")
        st = self._json(r)
        if st is None:
            return self._fail(r, "Sunucunun Wi-Fi durumu okunamadı; Denetle'ye basıp yeniden deneyin.")
        if not st["iface"]:
            return {"ok": False, "error": "Sunucuda Wi-Fi kartı bulunamadı (ya yok ya da Linux sürücüsü eksik). Kuruluma kabloyla devam edebilirsiniz."}
        cards = [c for c in st.get("cards") or [] if CARD_RE.match(str(c.get("iface")))]
        if len(cards) > 1:
            free = sorted((c for c in cards if not c["session"]), key=lambda c: not c["usb"])
            chosen = next((c for c in cards if c["iface"] == card), None) or (free or cards)[0]
            card, over = chosen["iface"], chosen["session"]
            more = {"cards": cards, "card": card}
        else:
            card, over, more = "", st.get("over_wifi"), {}
        if over:
            return {"ok": False, **more, "error": "Sunucuya şu an bu Wi-Fi kartından bağlısınız. " +
                    ("Geçmek için diğer kartı seçin." if more else f"Adresi {st['ip']}; yapılacak bir şey yok.")}
        r = self._wifi("prepare", timeout=900, card=card)
        if r.returncode != 0:
            return {**self._fail(r), **more}
        r = self._wifi("list", timeout=90, card=card)
        res = self._json(r)
        if res is None:
            return {**self._fail(r, "Wi-Fi ağları okunamadı."), **more}
        known = winwifi.saved()
        return {"ok": True, **more, "networks": [{**n, "saved": n["hex"] in known} for n in res["networks"]]}

    def wifi_join(self, ssid_hex: str, security: str, password: str = "", use_saved: bool = False, hidden: bool = False, card: str = "") -> dict:
        """Sunucuyu Wi-Fi'ye baglar, yeni adresten ulasilinca oraya gecer; ulasilamazsa kabloda kalir."""
        if card and not CARD_RE.match(str(card)):
            return {"ok": False, "error": "Geçersiz Wi-Fi kartı."}
        if use_saved:
            password = winwifi.password(str(ssid_hex)) or ""
            if not password:
                return {"ok": False, "ask_password": True, "error": "Windows kayıtlı parolayı vermedi; parolayı yazın."}
        keys = self._ssh(["sh", "-c", "cat /etc/ssh/ssh_host_*_key.pub"], timeout=20)
        r = self._wifi("connect", stdin=json.dumps({"hex": ssid_hex, "security": security, "password": password, "hidden": bool(hidden)}), timeout=150, card=card)
        res = self._json(r)
        if res is None:
            return self._fail(r, "Wi-Fi'ye bağlanılamadı.")
        old = self.target
        try:
            new = Target(str(ipaddress.IPv4Address(res["ip"])), old.user, old.port)
        except (ValueError, KeyError):
            return {"ok": False, "error": "Sunucunun Wi-Fi adresi okunamadı."}
        if keys.returncode == 0:
            self._trust_host(new.host, keys.stdout)
        self.target = new
        deadline = time.monotonic() + 45
        while self._ssh(["true"], timeout=15).returncode != 0:
            if time.monotonic() > deadline:
                self.target = old
                return {"ok": False, "error": f"Sunucu Wi-Fi'ye bağlandı ({new.host}) ama bu bilgisayardan ulaşılamıyor. Bilgisayar aynı ağda mı? "
                                              "Misafir ağları cihazların birbirini görmesini engeller. Önceki bağlantı sürüyor."}
            time.sleep(3)
        self.save()   # yapilan adimlar gecerli kalir: sunucu ayni
        left = self._wifi("release", timeout=90, card=card)
        return {"ok": True, "host": new.host, "warning": "" if left.returncode == 0 else
                "Sunucunun interneti hâlâ kablodan geliyor. Paneli kurmadan önce sunucuya giden kabloyu çıkarın."}

    def _powershell(self, command: str, timeout: int = 30):
        try:
            return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + command],
                                  capture_output=True, encoding="utf-8", errors="replace", timeout=timeout,
                                  stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except (subprocess.TimeoutExpired, OSError) as e:
            return subprocess.CompletedProcess([], 1, "", str(e))

    def direct_mount(self, drive: str, share: str) -> dict:
        """Ag surucusunu kablo adresinden baglar. Samba parolasi acilan konsolda sorulur; kaydedilmez."""
        status = self.direct_status()
        user = status.get("smb_user", "")
        if not SMB_USER_RE.match(str(user)):   # sunucudan gelir, yerel komut satirina girer
            return {"ok": False, "error": "Sunucudaki Samba kullanıcısı okunamadı; Samba'nın çalıştığından emin olun."}
        if not (re.fullmatch(r"[A-Z]", drive) and re.fullmatch(r"[A-Za-z0-9._-]{1,40}", share)):
            return {"ok": False, "error": "Sürücü harfi ya da paylaşım adı geçersiz."}
        try:
            host = str(ipaddress.IPv4Address(status.get("ip") or DIRECT_OLD))   # sunucudan gelir, yerel komuta girer
        except ValueError:
            return {"ok": False, "error": "Sunucunun kablo adresi okunamadı."}
        self._net_use(host, drive, share, user, bool(status.get("depo")))
        return {"ok": True}

    def _net_use(self, host: str, drive: str, share: str, user: str, depo: bool = False) -> None:
        unc = f"\\\\{host}\\{share}"
        before = extra = ""
        if depo:   # ilk baglanti basariliysa calisir; ayni oturum kullanildigi icin parola yeniden sorulmaz
            d = DEPO_DRIVE
            if drive.upper() != d and self._depo_letter_free(host):
                # Windows ayni sunucuya iki ayri kullaniciyla baglanmaz: eski P: baglantisi T:'den ONCE ayrilir
                before = f" & net use {d}: /delete /y >nul 2>&1"
                extra = f" & net use {d}: \\\\{host}\\Depo /persistent:yes || echo Depo baglanamadi: yukaridaki hatayi okuyun."
            else:
                extra = f" & echo {d}: harfi dolu oldugu icin Depo baglanmadi."
        net_use_console(f"echo Samba parolasini yazin (kullanici {user}) & net use {drive}: /delete /y >nul 2>&1{before} & net use {drive}: {unc} * /user:{user} /persistent:yes"
                        f" && (explorer {drive}:\\ & echo BAGLANDI: {drive}: surucusu acildi, bu pencereyi kapatabilirsiniz.{extra})"
                        " || echo BAGLANAMADI: yukaridaki hatayi okuyun; parolayi kontrol edip yeniden deneyin.")

    def _depo_letter_free(self, host: str) -> bool:
        """P: bostaysa ya da zaten bu sunucunun Depo paylasimiysa True; baska bir surucuye dokunulmaz."""
        try:
            r = subprocess.run(["net", "use", f"{DEPO_DRIVE}:"], capture_output=True, text=True, errors="replace",
                               stdin=subprocess.DEVNULL, timeout=15, creationflags=NO_WINDOW)
        except (subprocess.TimeoutExpired, OSError):
            return False
        if r.returncode != 0:
            return not os.path.exists(f"{DEPO_DRIVE}:\\")
        mine = {host, DIRECT_SERVER, DIRECT_OLD} | ({self.target.host} if self.target else set())
        found = re.search(r"\\\\([^\s\\]+)\\Depo\s*$", r.stdout, re.M | re.I)
        return bool(found) and found[1] in mine

    def mount(self, host: str, drive: str, share: str, fallback_user: str) -> bool:
        """Panelin 'ag surucusu' dugmesi: kablo kuruluysa oradan, degilse ag adresinden. Kullanici adi Samba'nin kullanicisidir."""
        status = self.direct_status() if self.target and self.target.host == host else {}
        if status.get("on"):
            return self.direct_mount(drive, share)["ok"]
        user = str(status.get("smb_user", ""))
        self._net_use(host, drive, share, user if SMB_USER_RE.match(user) else fallback_user, bool(status.get("depo")))
        return True

    def firewall_rules(self) -> dict:
        r = self._ssh(["bash", f"{REMOTE}/firewall.sh", "show"], timeout=30)
        return {"ok": True, "rules": r.stdout.strip()} if r.returncode == 0 else self._fail(r)

    def root_cert(self) -> dict:
        """Calisan caddy konteynerinin dahili CA sertifikasi (herkese acik kisim)."""
        r = self._ssh(["sh", "-c", "d=$(docker inspect caddy --format '{{range .Mounts}}{{if eq .Destination \"/data\"}}{{.Source}}{{end}}{{end}}') "
                                   "&& sudo -n cat \"$d/caddy/pki/authorities/local/root.crt\""], timeout=30)
        if r.returncode != 0 or "BEGIN CERTIFICATE" not in r.stdout:
            return self._fail(r, "Sertifika alınamadı.")
        return {"ok": True, "pem": r.stdout}

    def wired_mac(self) -> str:
        """Kablolu kartin MAC adresi (Wake-on-LAN icin); bulunamazsa bos, kurulumu durdurmaz."""
        r = self._ssh(["sh", "-c", WIRED_MAC_SH], timeout=20)
        mac = r.stdout.strip().upper()
        ok = r.returncode == 0 and re.fullmatch(r"([0-9A-F]{2}:){5}[0-9A-F]{2}", mac) and mac != "00:00:00:00:00:00"
        return mac if ok else ""

    def verify(self) -> dict:
        r = self._ssh(["sh", "-c", "docker ps -a --format '{{.Names}}|{{.Status}}' 2>/dev/null; echo ---; "
                                   "systemctl is-active nextloom; curl -s -m 8 -o /dev/null -w '%{http_code}' http://127.0.0.1:8765/api/ping"])
        if "---" not in r.stdout:
            return self._fail(r)
        top, bottom = r.stdout.split("---", 1)
        rows = [dict(zip(("name", "status"), ln.split("|", 1))) for ln in top.splitlines() if "|" in ln]
        tail = bottom.split()
        res = {"ok": True, "containers": rows, "panel": len(tail) >= 2 and tail[0] == "active" and tail[1] == "200",
               "url": f"https://{self.target.host}:18000"}
        if res["panel"]:
            self.mark("verify")
        return res
