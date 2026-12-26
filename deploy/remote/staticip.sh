#!/usr/bin/env bash
# Sabit IP: NetworkManager varsa onunla, yoksa netconf.py ile (netplan ya da /etc/network/interfaces). 'apply' once 90 sn'lik geri donusu kurar; 'confirm' gelmezse eski ayar doner.
#   staticip.sh info | apply <ip>/<on-ek> <gecit> <dns[,dns]> | confirm | revert
set -euo pipefail
PATH="$PATH:/usr/sbin:/sbin"   # Debian'da normal kullanicinin yolunda yoktur (ufw, ifup)
DIR="${NL_JOBS:-$HOME/nextloom/jobs}"
SELF="$(readlink -f "${BASH_SOURCE[0]}")"
SAVE="$DIR/ip.onceki"
NETCONF="${SELF%/*}/netconf.py"; PLAN="$DIR/ip.plan"   # NetworkManager'siz sunucuda eski ve yeni ayar
die() { echo "HATA: $*" >&2; exit 1; }
CMD="${1:-}"

if [ "$CMD" = revert ]; then   # root olarak zamanlayicidan calisir
  FILE="${2:-$SAVE}"
  { read -r CON; read -r M; read -r A; read -r G; read -r D; } < "$FILE"
  nmcli con mod "$CON" ipv4.method "$M" ipv4.addresses "$A" ipv4.gateway "$G" ipv4.dns "$D"
  nmcli con up "$CON"
  exit 0
fi
IFACE="$(ip -4 route show default 2>/dev/null | awk '{for(i=1;i<NF;i++) if($i=="dev"){print $(i+1); exit}}' || true)"
GW="$(ip -4 route show default 2>/dev/null | awk '{print $3; exit}' || true)"
CIDR="$( [ -n "$IFACE" ] && ip -4 -o addr show dev "$IFACE" scope global 2>/dev/null | awk '{print $4; exit}' || true)"
CON=""
if command -v nmcli >/dev/null && [ -n "$IFACE" ]; then
  CON="$(nmcli -g GENERAL.CONNECTION dev show "$IFACE" 2>/dev/null || true)"
fi

BACKEND=nm
if [ -z "$CON" ]; then BACKEND=none; [ -z "$IFACE" ] || BACKEND="$(sudo -n python3 "$NETCONF" backend "$IFACE" 2>/dev/null || echo none)"; fi

case "$CMD" in
  confirm)   # yalnizca yeni adres etkinse ve gecit gorunuyorsa kalici olur
    WANT="${2:-}"
    [ -n "$WANT" ] && [ "${CIDR%/*}" = "$WANT" ] || die "Yeni adres henuz etkin degil."
    sudo -n systemctl is-active --quiet nl-ipdegis.timer 2>/dev/null && die "Degisiklik henuz uygulanmadi."
    ping -c1 -W2 "$GW" >/dev/null 2>&1 || ip neigh show "$GW" 2>/dev/null | grep -q 'lladdr' || die "Ag gecidine ulasilamiyor: $GW"
    sudo -n systemctl stop nl-ipgeri.timer
    sudo -n rm -f "$PLAN"
    echo "Sabit IP kalici." ;;
  info)
    DNS="$([ -n "$CON" ] && nmcli -g IP4.DNS dev show "$IFACE" 2>/dev/null | tr '|' '\n' | tr -d ' ' || true)"
    python3 - "$IFACE" "$CIDR" "$GW" "$BACKEND" "$DNS" <<'PY'
import json, sys
iface, cidr, gw, backend, dns = sys.argv[1:6]
ip, _, prefix = cidr.partition("/")
print(json.dumps({"supported": bool(backend != "none" and ip), "iface": iface, "ip": ip, "prefix": int(prefix or 24), "gateway": gw, "dns": dns.split()}))
PY
    ;;
  apply)
    NEW="${2:-}"; NGW="${3:-}"; NDNS="${4:-}"
    [ "$BACKEND" != none ] || die "Bu sunucunun ag ayari desteklenmiyor; sabit IP'yi router'dan ya da sistem ayarlarindan verin."
    python3 - "$NEW" "$NGW" "$NDNS" "$CIDR" <<'PY' || die "Adres, gecit ya da DNS gecersiz."
import ipaddress as ip, sys
new, gw, dns, cur = sys.argv[1:5]
i = ip.IPv4Interface(new)
g = ip.IPv4Address(gw)
ok = "/" in new and 8 <= i.network.prefixlen <= 30 and g in i.network and i.ip not in (g, i.network.network_address, i.network.broadcast_address)
for d in dns.split(","):
    ip.IPv4Address(d)
sys.exit(0 if ok and ip.IPv4Address(cur.split("/")[0]) in i.network else 1)
PY
    ADDR="${NEW%/*}"
    if [ "$ADDR" != "${CIDR%/*}" ]; then   # ping'e yanit vermeyen cihaz (Windows) ARP'de gorunur
      if ping -c1 -W1 "$ADDR" >/dev/null 2>&1 || ip neigh show "$ADDR" 2>/dev/null | grep -q 'lladdr'; then
        die "$ADDR agda baska bir cihazda kullaniliyor."
      fi
    fi
    mkdir -p "$DIR"
    if [ "$BACKEND" != nm ]; then
      sudo -n systemctl stop nl-ipgeri.timer 2>/dev/null || true
      sudo -n python3 "$NETCONF" prepare "$PLAN" "$IFACE" "$NEW" "$NGW" "$NDNS"
      sudo -n systemd-run --quiet --collect --unit=nl-ipgeri --on-active=90 --timer-property=AccuracySec=1 python3 "$NETCONF" switch "$PLAN" old
      sudo -n systemd-run --quiet --collect --unit=nl-ipdegis --on-active=2 --timer-property=AccuracySec=1 python3 "$NETCONF" switch "$PLAN" new
      echo "Uygulaniyor; 90 saniye icinde onaylanmazsa eski ayara donulur."
      exit 0
    fi
    { printf '%s\n' "$CON"
      for k in method addresses gateway dns; do v="$(nmcli -g "ipv4.$k" con show "$CON" | tr -d ' ')"; printf '%s\n' "$v"; done; } > "$SAVE"
    sudo -n systemctl stop nl-ipgeri.timer 2>/dev/null || true
    sudo -n systemd-run --quiet --collect --unit=nl-ipgeri --on-active=90 --timer-property=AccuracySec=1 bash "$SELF" revert "$SAVE"
    sudo -n nmcli con mod "$CON" ipv4.method manual ipv4.addresses "$NEW" ipv4.gateway "$NGW" ipv4.dns "${NDNS//,/ }"
    # degisiklik SSH oturumu kapandiktan sonra uygulanir
    sudo -n systemd-run --quiet --collect --unit=nl-ipdegis --on-active=2 --timer-property=AccuracySec=1 nmcli con up "$CON"
    echo "Uygulaniyor; 90 saniye icinde onaylanmazsa eski ayara donulur."
    ;;
  *) die "kullanim: staticip.sh info|apply|confirm" ;;
esac
