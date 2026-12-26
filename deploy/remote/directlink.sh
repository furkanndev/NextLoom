#!/usr/bin/env bash
# Dogrudan kablo: sunucu <-> bilgisayar arasinda yalnizca dosya aktarimi icin ikinci bir ag.
# Internet (varsayilan yol) oldugu gibi kalir; kabloya ag gecidi verilmez.
#   directlink.sh status   {"iface", "on", "speed", "smb_user", "depo", "ip", "pc", "custom"}   custom: bu betik adres secmeyi bilir
#   directlink.sh on [sunucu-ip bilgisayar-ip] | off   (/24; secilen adresler saklanir)
set -euo pipefail
PATH="$PATH:/usr/sbin:/sbin"   # Debian'da normal kullanicinin yolunda yoktur (ufw, ifup)
ROOT="${YT_ROOT:-}"
IP=10.10.10.150; PC=10.10.10.2
die() { echo "HATA: $*" >&2; exit 1; }
CONF="${NL_JOBS:-$HOME/nextloom/jobs}/dogrudan-kablo"
IPV4='^[0-9]{1,3}(\.[0-9]{1,3}){3}$'
if [ -f "$CONF" ]; then
  read -r a b < "$CONF" || true
  if [[ "${a:-}" =~ $IPV4 && "${b:-}" =~ $IPV4 ]]; then IP="$a"; PC="$b"; fi
fi

IFACE=""
for d in "$ROOT"/sys/class/net/*; do   # fiziksel ve kablosuz olmayan ilk aygit
  if [ -e "$d/device" ] && [ ! -e "$d/wireless" ]; then IFACE="${d##*/}"; break; fi
done
addr() { [ -z "$IFACE" ] || ip -4 -o addr show dev "$IFACE" scope global 2>/dev/null | awk '{print $4}'; }
if [ ! -f "$CONF" ] && addr | grep -qx 10.10.10.1/24; then IP=10.10.10.1; fi   # onceki varsayilanla kurulmus sunucu
on() { addr | grep -qx "$IP/24"; }
connection() { nmcli -g GENERAL.CONNECTION dev show "$IFACE" 2>/dev/null | grep -vx -e '' -e '--' || true; }
# Karti NetworkManager yonetmiyorsa (Ubuntu Server, sade Debian) ayari netconf.py yazar
managed() { command -v nmcli >/dev/null && [[ "$(nmcli -g GENERAL.STATE dev show "$IFACE" 2>/dev/null || true)" != "10 "* ]]; }
netconf() {   # netconf <adres|->
  local self plan; self="$(readlink -f "${BASH_SOURCE[0]}")"; plan="${CONF%/*}/kablo.plan"; mkdir -p "${CONF%/*}"
  sudo -n python3 "${self%/*}/netconf.py" prepare "$plan" "$IFACE" "$1" - - || return 1
  local rc=0; sudo -n python3 "${self%/*}/netconf.py" switch "$plan" new || rc=1
  sudo -n rm -f "$plan"; return "$rc"
}
rule() { echo "from ${1%.*}.0/24 to any port 22 proto tcp"; }

case "${1:-}" in
  status)
    speed="$(cat "$ROOT/sys/class/net/$IFACE/speed" 2>/dev/null || true)"
    [[ "$speed" =~ ^[0-9]+$ ]] || speed=null
    smb="$(docker inspect samba --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | sed -n 's/^USER=//p' | head -1 || true)"
    [[ "$smb" =~ ^[A-Za-z0-9._-]{1,40}$ ]] || smb=""
    state=false; on && state=true
    depo=false
    if docker inspect samba --format '{{range .Mounts}}{{println .Destination}}{{end}}' 2>/dev/null | grep -qx /depo; then depo=true; fi
    name=null; [[ "$IFACE" =~ ^[A-Za-z0-9._-]+$ ]] && name="\"$IFACE\""
    echo "{\"iface\": $name, \"on\": $state, \"speed\": $speed, \"smb_user\": \"$smb\", \"depo\": $depo, \"ip\": \"$IP\", \"pc\": \"$PC\", \"custom\": true}" ;;
  on)
    [ -n "$IFACE" ] || die "Sunucuda kablolu ag aygiti bulunamadi."
    if ip -4 route show default 2>/dev/null | grep -qw "dev $IFACE"; then
      die "Internet bu kablodan geliyor ($IFACE). Dogrudan kablo ayari uygulanmadi."
    fi
    OLD="$IP"
    if [ $# -gt 1 ]; then
      IP="$2"; PC="${3:-}"
      USED="$(ip -4 -o addr show scope global 2>/dev/null | awk -v d="$IFACE" '$2 != d {print $4}' || true)"
      python3 - "$IP" "$PC" $USED <<'PY' || die "Kablo adresleri gecersiz: ikisi ayni agda (ilk uc sayi ayni), ozel adres ve sunucunun diger aglarindan farkli olmali."
import ipaddress as ip, sys
a, b = ip.IPv4Address(sys.argv[1]), ip.IPv4Address(sys.argv[2])
net = ip.ip_network(f"{a}/24", strict=False)
private = any(net.subnet_of(ip.ip_network(n)) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
ends = (net.network_address, net.broadcast_address)
clash = any(net.overlaps(ip.ip_interface(u).network) for u in sys.argv[3:])
sys.exit(0 if private and a != b and b in net and a not in ends and b not in ends and not clash else 1)
PY
    fi
    if ! managed; then netconf "$IP/24" || die "Kablo adresi verilemedi."; else
    CON="$(connection)"
    if [ -z "$CON" ]; then   # kablo takili degilken etkin baglanti gorunmez: kayitli olani ya da yenisini kullan
      CON=nextloom-dogrudan
      nmcli -g NAME con show 2>/dev/null | grep -qx "$CON" || sudo -n nmcli con add type ethernet ifname "$IFACE" con-name "$CON" >/dev/null
    fi
    sudo -n nmcli con mod "$CON" connection.interface-name "$IFACE" connection.autoconnect-priority 10 \
      ipv4.method manual ipv4.addresses "$IP/24" ipv4.gateway "" ipv4.never-default yes
    sudo -n nmcli con up "$CON" || echo "Uyari: baglanti su an acilamadi; kablo takilinca acilir."
    fi
    mkdir -p "${CONF%/*}"; echo "$IP $PC" > "$CONF"
    if command -v ufw >/dev/null; then
      if [ "${OLD%.*}" != "${IP%.*}" ]; then sudo -n ufw delete allow $(rule "$OLD") >/dev/null 2>&1 || true; fi
      sudo -n ufw allow $(rule "$IP") >/dev/null
    fi
    echo "Dogrudan kablo hazir: sunucu $IP, bilgisayara $PC verin." ;;
  off)
    if ! on; then echo "Dogrudan kablo ayari zaten kapali."; exit 0; fi
    if ! managed; then netconf - || die "Kablo ayari kaldirilamadi."; else
      CON="$(connection)"; [ -n "$CON" ] || die "Kablo baglantisi bulunamadi."
      sudo -n nmcli con mod "$CON" ipv4.method auto ipv4.addresses "" ipv4.never-default no
      sudo -n nmcli con up "$CON" >/dev/null 2>&1 || true
    fi
    if command -v ufw >/dev/null; then sudo -n ufw delete allow $(rule "$IP") >/dev/null || true; fi
    echo "Dogrudan kablo ayari kaldirildi (otomatik adres)." ;;
  *) die "kullanim: directlink.sh status|on|off" ;;
esac
