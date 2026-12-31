"""NextLoom - uyarilari kok nedene gore gruplar: "disk dolu, bu yuzden 5 servis durdu" tek uyari olsun.

features.alerts_compute her uyariya bir anahtar (fix) ve gerekiyorsa ilgili servis/izleme bilgisini (_meta) koyar.
group() bu listeyi alir; bir kok neden uyarisinin muhtemel sonuclarini onun 'caused' listesine tasir.
Ust duzeyde kalanlar bildirim olarak gider; alttakiler ekranda "muhtemelen bu yuzden" diye gorunur.
Hicbir sey silinmez: sonuclar yalniz bir uyarinin altina girer. Saf fonksiyon, testlerde dogrudan denenir.
"""
import socket
import struct
from urllib.parse import urlsplit

LOCAL_SUFFIX = (".home", ".lan", ".local", ".internal", ".localhost")
MANY_MIN = 3          # en az bu kadar izleme ayni anda dustuyse...
MANY_SHARE = 2 / 3    # ...ve etkin izlemelerin bu kadari dustuyse ag sorunu sayilir
NETWORK = {"level": "bad", "title": "Birçok izleme aynı anda yanıt vermiyor",
           "detail": "Sunucunun ağ ya da internet bağlantısı kopmuş olabilir.", "view": "monitors", "key": "network_many"}


def own_hosts() -> set:
    """Makinenin adi ve IPv4 adresleri. Ag paketi gondermez (UDP connect yalniz yol secer)."""
    name = socket.gethostname().lower()
    out = {name, name + ".local"}
    try:
        out.update(socket.gethostbyname_ex(name)[2])
    except OSError:
        pass
    out.update(iface_ipv4())   # dogrudan kablo gibi varsayilan yolda olmayan kartlar
    for probe in ("192.168.0.1", "10.0.0.1"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((probe, 9))
                out.add(s.getsockname()[0])
        except OSError:
            pass
    return out


def iface_ipv4() -> set:
    """Butun ag kartlarinin IPv4 adresleri (Linux, SIOCGIFADDR). Komut calistirmaz; desteklenmeyen yerde bos doner."""
    try:
        import fcntl
    except ImportError:   # Windows
        return set()
    out = set()
    try:
        names = [n for _, n in socket.if_nameindex()]
    except OSError:
        return out
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for n in names:
            try:
                res = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", n.encode()[:15]))
                out.add(socket.inet_ntoa(res[20:24]))
            except OSError:
                continue   # adresi olmayan kart
    return out


def host_of(target: str) -> str:
    t = (target or "").strip()
    if "://" in t:
        return (urlsplit(t).hostname or "").lower()
    if t.startswith("["):
        return t[1:].split("]")[0].lower()
    return t.rsplit(":", 1)[0].lower() if t.count(":") == 1 else t.lower()


def port_of(target: str) -> int | None:
    t = (target or "").strip()
    try:
        if "://" in t:
            u = urlsplit(t)
            return u.port or {"https": 443, "http": 80}.get(u.scheme)
        if t.count(":") == 1:
            return int(t.rsplit(":", 1)[1])
    except ValueError:
        return None
    return None


def is_local(target: str, local_hosts: set) -> bool:
    h = host_of(target)
    return bool(h) and (h in local_hosts or h.startswith("127.") or h == "localhost" or h.endswith(LOCAL_SUFFIX))


def _children_rules(parent: dict, local_hosts: set, service_ports: dict):
    """Bu kok nedenin hangi uyarilara yol acmis olabilecegini soyleyen yuklem; kok neden degilse None."""
    key, meta = parent.get("key"), parent.get("_meta") or {}

    def local_monitor(a):   # disk/bellek yalniz bu sunucudaki seyleri dusurebilir, internetteki bir siteyi degil
        m = (a.get("_meta") or {}).get("monitor") or {}
        return a.get("key") == "monitor_down" and is_local(str(m.get("target") or ""), local_hosts)
    if key == "disk" and parent["level"] == "bad":
        return lambda a: a.get("key") in ("service_down", "backup_failed", "backup_warnings", "remote_backup") or local_monitor(a)
    if key == "mem":
        return lambda a: a.get("key") == "service_down" or local_monitor(a)
    if key == "service_down":
        svc = meta.get("service")
        ports = set(service_ports.get(svc) or ())

        def by_service(a):
            if a.get("key") != "monitor_down":
                return False
            m = (a.get("_meta") or {}).get("monitor") or {}
            tgt = str(m.get("target") or "")
            if svc == "caddy":   # Caddy HTTPS adreslerinin hepsini tasir
                return m.get("type") == "http" and tgt.startswith("https://") and is_local(tgt, local_hosts)
            if svc == "adguardhome" and m.get("type") == "dns":
                return True
            return bool(ports) and is_local(tgt, local_hosts) and port_of(tgt) in ports
        return by_service
    return None


def group(alerts: list, local_hosts: set | None = None, service_ports: dict | None = None, active_monitors: int = 0) -> list:
    """Uyarilari gruplar. Girdi degistirilmez; _meta alanlari ciktidan atilir."""
    local_hosts = {h.lower() for h in (local_hosts or set())}
    service_ports = service_ports or {}
    items = [dict(a) for a in alerts]
    taken: set = set()
    order = ("disk", "mem", "service_down")   # once en genis neden: disk doluysa bellek uyarisinin altina girmesin
    for want in order:
        for i, p in enumerate(items):
            if i in taken or p.get("key") != want:
                continue
            rule = _children_rules(p, local_hosts, service_ports)
            if not rule:
                continue
            kids = [j for j, a in enumerate(items) if j != i and j not in taken and a.get("key") != want and rule(a)]
            if want == "service_down":
                kids = [j for j in kids if items[j].get("key") == "monitor_down"]
            if kids:
                p.setdefault("caused", [])
                for j in kids:
                    p["caused"].append(items[j])
                    taken.add(j)
                    for g in items[j].pop("caused", []):    # alt uyarinin kendi alt uyarilari da ayni kok nedene baglanir
                        p["caused"].append(g)
    # birbirinden bagimsiz gorunen izlemelerin cogu ayni anda dustuyse: ag
    loose = [j for j, a in enumerate(items) if j not in taken and a.get("key") == "monitor_down"]
    net = None
    if len(loose) >= MANY_MIN and active_monitors and len(loose) >= MANY_SHARE * active_monitors:
        net = {**NETWORK, "caused": [items[j] for j in loose]}
        taken.update(loose)
    out = []
    for i, a in enumerate(items):
        if net is not None and i == min(loose):
            out.append(net)
        if i in taken:
            continue
        out.append(a)
    for a in out:
        a.pop("_meta", None)
        kids = a.get("caused")
        if kids:
            for k in kids:
                k.pop("_meta", None)
                k.pop("caused", None)
                k.pop("fix", None)
            if any(k.get("level") == "bad" for k in kids):
                a["level"] = "bad"
    return out
