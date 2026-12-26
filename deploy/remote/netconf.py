#!/usr/bin/env python3
"""NetworkManager'in yonetmedigi kartlarin IPv4 ayari: netplan + systemd-networkd (Ubuntu Server) ya da ifupdown (sade Debian).

staticip.sh ve directlink.sh root olarak cagirir:
  netconf.py backend <kart>                                   netplan | ifupdown | none
  netconf.py prepare <plan> <kart> <ip/on-ek|-> <gecit|-> <dns,dns|->   bir sey degistirmez; '-' adres: otomatik (DHCP)
  netconf.py switch <plan> new|old                            plani uygular ya da eskiye doner
Plan dosyasi Wi-Fi parolasi icerebilen ayar dosyalarini tasidigi icin yalnizca root okuyabilir.
"""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ETC = Path(os.environ.get("NL_ETC") or "/etc")
KEYWORDS = ("iface", "auto", "allow-", "no-auto-down", "no-scripts", "mapping", "rename", "source", "template")
OURS = ("address", "netmask", "network", "broadcast", "gateway", "dns-nameservers")   # stanza icinde bizim yazdiklarimiz


class Refused(Exception):
    pass


def run(*argv) -> tuple[int, str]:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, str(e)
    return r.returncode, r.stdout + r.stderr


def wireless(iface: str) -> bool:
    d = Path("/sys/class/net") / iface
    return (d / "wireless").exists() or (d / "phy80211").exists()


# ---------------------------------------------------------------- netplan
def _netplan_files() -> list[Path]:
    return sorted((ETC / "netplan").glob("*.yaml"))


def _find_id(iface: str, docs: dict) -> tuple[str, str] | None:
    """(bolum, ad): netplan'da kartin tanimi. Ad karttan farkli olabilir (set-name, MAC eslesmesi)."""
    try:
        mac = (Path("/sys/class/net") / iface / "address").read_text().strip().lower()
    except OSError:
        mac = ""
    for net in docs.values():
        for section in ("ethernets", "wifis"):
            for name, d in (net.get(section) or {}).items():
                d = d or {}
                match = d.get("match") or {}
                pattern = str(match.get("name", ""))
                if name == iface and not match or d.get("set-name") == iface or pattern == iface or (mac and str(match.get("macaddress", "")).lower() == mac):
                    return section, name
                if pattern and fnmatch.fnmatch(iface, pattern):
                    raise Refused("Bu kartın netplan ayarı birden çok kartla ortak; elle düzenleyin.")
    return None


def _plan_netplan(iface, addr, gw, dns) -> dict:
    import yaml   # netplan'in kendi bagimliligi
    mine = ETC / "netplan" / f"99-nextloom-{iface}.yaml"
    docs = {}
    for f in _netplan_files():
        if f != mine:
            try:
                docs[f] = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("network") or {}
            except (yaml.YAMLError, AttributeError) as e:
                raise Refused(f"{f.name} okunamadı; netplan ayarı bozuk olabilir.") from e
    found = _find_id(iface, docs)
    if not found and wireless(iface):
        raise Refused("Bu Wi-Fi kartının netplan ayarı bulunamadı.")
    section, name = found or ("ethernets", iface)
    new, dhcp = {}, False
    for f, net in docs.items():   # listeler dosyalar arasinda ard arda eklenir: eski adres kalmasin diye cikarilir
        d = (net.get(section) or {}).get(name)
        if not d:
            continue
        dhcp = d.get("dhcp4", dhcp)
        before = json.dumps(d, sort_keys=True, default=str)
        for key in ("addresses", "gateway4", "nameservers"):
            if key == "addresses":
                d[key] = [a for a in d.get(key) or [] if ":" in str(a)]   # IPv6 adresleri kalir
            else:
                d.pop(key, None)
        d["routes"] = [r for r in d.get("routes") or [] if r.get("to") not in ("default", "0.0.0.0/0")]
        for key in ("addresses", "routes"):
            if not d[key]:
                del d[key]
        if json.dumps(d, sort_keys=True, default=str) != before:
            new[str(f)] = yaml.safe_dump({"network": net}, sort_keys=False, allow_unicode=True)
    if addr:
        d = {"dhcp4": False, "addresses": [addr]}
        if gw:
            d.update(routes=[{"to": "default", "via": gw}], nameservers={"addresses": dns})
        else:
            d["optional"] = True   # kablo takili degilken acilis beklemesin
    else:
        d = None if dhcp is True else {"dhcp4": True, "optional": True}
    new[str(mine)] = d and "# NextLoom sihirbazi yazdi\n" + yaml.safe_dump({"network": {"version": 2, section: {name: d}}}, sort_keys=False, allow_unicode=True)
    return new


# ---------------------------------------------------------------- ifupdown
def _stanza(lines: list[str], iface: str) -> tuple[int, int] | None:
    """'iface <kart> inet ...' satiri ve o bolumun bittigi satir."""
    for i, ln in enumerate(lines):
        w = ln.split()
        if len(w) >= 4 and w[0] == "iface" and w[1] == iface and w[2] == "inet":
            end = i + 1
            while end < len(lines) and not lines[end].strip().startswith(KEYWORDS):
                end += 1
            while end > i + 1 and (not lines[end - 1].strip() or lines[end - 1].startswith("#")):   # sonraki bolumun aciklamasi
                end -= 1
            return i, end
    return None


def _interfaces() -> list[Path]:
    base = ETC / "network"
    return [f for f in [base / "interfaces", *sorted((base / "interfaces.d").glob("*"))] if f.is_file()]


def _plan_ifupdown(iface, addr, gw, dns) -> dict:
    opts = []
    if addr:
        opts = [f"    address {addr}"] + ([f"    gateway {gw}", "    dns-nameservers " + " ".join(dns)] if gw else [])
    method = "static" if addr else "dhcp"
    new = {}
    for f in _interfaces():
        lines = f.read_text(encoding="utf-8").split("\n")
        at = _stanza(lines, iface)
        if at:
            i, end = at
            keep = [ln for ln in lines[i + 1:end] if not ln.split() or ln.split()[0] not in OURS]
            head = re.sub(r"(\binet\s+)\S+", rf"\g<1>{method}", lines[i], count=1)
            new[str(f)] = "\n".join(lines[:i] + [head] + opts + keep + lines[end:])
            break
    else:
        if wireless(iface):
            raise Refused("Bu Wi-Fi kartının ayarı /etc/network/interfaces içinde bulunamadı.")
        f = ETC / "network" / "interfaces"
        text = f.read_text(encoding="utf-8") if f.is_file() else ""
        new[str(f)] = text.rstrip("\n") + "\n\n" + "\n".join([f"allow-hotplug {iface}", f"iface {iface} inet {method}", *opts]) + "\n"
    resolv = ETC / "resolv.conf"
    if gw and resolv.is_file() and not resolv.is_symlink() and not shutil.which("resolvconf"):   # dns-nameservers'i isleyen yoksa
        new[str(resolv)] = "".join(f"nameserver {d}\n" for d in dns)
    return new


# ---------------------------------------------------------------- ortak
def backend(iface: str) -> str:
    if os.environ.get("NL_BACKEND"):   # testler
        return os.environ["NL_BACKEND"]
    if shutil.which("netplan") and _netplan_files() and run("systemctl", "is-active", "--quiet", "systemd-networkd")[0] == 0:
        return "netplan"
    if shutil.which("ifup") and _interfaces():
        known = any(_stanza(f.read_text(encoding="utf-8", errors="replace").split("\n"), iface) for f in _interfaces())
        if known or not wireless(iface):
            return "ifupdown"
    return "none"


def plan(kind: str, iface: str, addr: str | None, gw: str | None = None, dns: list[str] | None = None) -> dict:
    make = {"netplan": _plan_netplan, "ifupdown": _plan_ifupdown}.get(kind)
    if not make:
        raise Refused("Bu sunucunun ağ ayarı desteklenmiyor (NetworkManager, netplan ya da /etc/network/interfaces gerekir).")
    new = make(iface, addr, gw, dns or [])
    old = {p: Path(p).read_text(encoding="utf-8") if Path(p).is_file() else None for p in new}
    return {"iface": iface, "backend": kind, "old": old, "new": new}


def _write(files: dict, private: bool) -> None:
    for path, text in files.items():
        p = Path(path)
        if text is None:
            p.unlink(missing_ok=True)
            continue
        mode = p.stat().st_mode & 0o777 if p.exists() else 0o600 if private else 0o644
        tmp = p.with_name(f".{p.name}.nextloom")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, p)


def switch(p: dict, which: str) -> None:
    iface = p["iface"]
    if p["backend"] == "netplan":
        _write(p[which], True)
        rc, out = run("netplan", "generate")
        if rc != 0:
            _write(p["old"], True)
            run("netplan", "generate")
            raise Refused("netplan yeni ayarı kabul etmedi; eski ayar duruyor. " + out.strip()[-200:])
        # 'netplan apply' butun kartlari (Wi-Fi dahil) koparabilir; yalnizca bu kart yenilenir
        run("networkctl", "reload")
        run("networkctl", "reconfigure", iface)
        return
    run("ifdown", "--force", iface)   # eski ayarla kapatilir: DHCP istemcisi arkada kalip eski adresi geri getirmesin
    run("ip", "addr", "flush", "dev", iface, "scope", "global")
    _write(p[which], False)
    rc, out = run("ifup", iface)
    if rc != 0:
        print("Uyari: kart su an acilamadi; kablo takilinca acilir. " + out.strip()[-200:])


def main(argv: list[str]) -> int:
    try:
        if len(argv) == 2 and argv[0] == "backend":
            print(backend(argv[1]))
        elif len(argv) == 6 and argv[0] == "prepare":
            save, iface, addr, gw, dns = (None if a == "-" else a for a in argv[1:])
            text = json.dumps(plan(backend(iface), iface, addr, gw, dns.split(",") if dns else []))
            Path(save).unlink(missing_ok=True)
            with os.fdopen(os.open(save, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
                f.write(text)
        elif len(argv) == 3 and argv[0] == "switch" and argv[2] in ("new", "old"):
            switch(json.loads(Path(argv[1]).read_text(encoding="utf-8")), argv[2])
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except (Refused, OSError, ValueError, ImportError) as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
