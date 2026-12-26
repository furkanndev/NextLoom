"""Wake-on-LAN: uyandirma paketini bu bilgisayarin her ag kartindan ayri ayri yollar.

Windows 255.255.255.255 yayinini yalnizca bir karttan cikarir; sunucu dogrudan kabloyla bagliyken bu kart
Wi-Fi ya da sanal bir kart olabilir. Karta baglanip (bind) gondermek paketi kablodan da cikarir.
"""
import re
import socket


def local_addresses() -> list[str]:
    try:
        found = socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        return []
    return [a for a in found if not a.startswith("127.")]


def send(mac: str, ip: str = "") -> bool:
    """En az bir paket gonderilebildiyse True."""
    packet = b"\xff" * 6 + bytes.fromhex(mac.replace(":", "").replace("-", "")) * 16
    routes = [("", "255.255.255.255"), ("", "169.254.255.255")]
    m = re.match(r"^(\d+\.\d+\.\d+)\.\d+$", ip)
    if m:
        routes.append(("", m.group(1) + ".255"))   # sunucunun /24 agi
    routes += [(a, "255.255.255.255") for a in local_addresses()]
    sent = False
    for source, target in routes:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                if source:
                    s.bind((source, 0))
                s.sendto(packet, (target, 9))
                sent = True
        except OSError:
            pass
    return sent
