#!/usr/bin/env bash
# Dogrudan kablo: sunucu <-> bilgisayar arasinda yalnizca dosya aktarimi icin ikinci bir ag.
# Internet (varsayilan yol) oldugu gibi kalir; kabloya ag gecidi verilmez.
#   directlink.sh status   {"iface", "on", "speed", "smb_user", "depo", "ip", "pc"}
#   directlink.sh on | off
set -euo pipefail
ROOT="${YT_ROOT:-}"
IP=10.10.10.1; PC=10.10.10.2; NET=10.10.10.0/24
die() { echo "HATA: $*" >&2; exit 1; }

IFACE=""
for d in "$ROOT"/sys/class/net/*; do   # fiziksel ve kablosuz olmayan ilk aygit
  if [ -e "$d/device" ] && [ ! -e "$d/wireless" ]; then IFACE="${d##*/}"; break; fi
done
addr() { [ -z "$IFACE" ] || ip -4 -o addr show dev "$IFACE" scope global 2>/dev/null | awk '{print $4}'; }
on() { addr | grep -qx "$IP/24"; }
connection() { nmcli -g GENERAL.CONNECTION dev show "$IFACE" 2>/dev/null | grep -vx -e '' -e '--' || true; }
rule=(from "$NET" to any port 22 proto tcp)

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
    echo "{\"iface\": $name, \"on\": $state, \"speed\": $speed, \"smb_user\": \"$smb\", \"depo\": $depo, \"ip\": \"$IP\", \"pc\": \"$PC\"}" ;;
  on)
    [ -n "$IFACE" ] || die "Sunucuda kablolu ag aygiti bulunamadi."
    command -v nmcli >/dev/null || die "NetworkManager yok; kablo adresini elle verin."
    if ip -4 route show default 2>/dev/null | grep -qw "dev $IFACE"; then
      die "Internet bu kablodan geliyor ($IFACE). Dogrudan kablo ayari uygulanmadi."
    fi
    CON="$(connection)"
    if [ -z "$CON" ]; then   # kablo takili degilken etkin baglanti gorunmez: kayitli olani ya da yenisini kullan
      CON=nextloom-dogrudan
      nmcli -g NAME con show 2>/dev/null | grep -qx "$CON" || sudo -n nmcli con add type ethernet ifname "$IFACE" con-name "$CON" >/dev/null
    fi
    sudo -n nmcli con mod "$CON" connection.interface-name "$IFACE" connection.autoconnect-priority 10 \
      ipv4.method manual ipv4.addresses "$IP/24" ipv4.gateway "" ipv4.never-default yes
    sudo -n nmcli con up "$CON" || echo "Uyari: baglanti su an acilamadi; kablo takilinca acilir."
    if command -v ufw >/dev/null; then sudo -n ufw allow "${rule[@]}" >/dev/null; fi
    echo "Dogrudan kablo hazir: sunucu $IP, bilgisayara $PC verin." ;;
  off)
    if ! on; then echo "Dogrudan kablo ayari zaten kapali."; exit 0; fi
    CON="$(connection)"; [ -n "$CON" ] || die "Kablo baglantisi bulunamadi."
    sudo -n nmcli con mod "$CON" ipv4.method auto ipv4.addresses "" ipv4.never-default no
    sudo -n nmcli con up "$CON" >/dev/null 2>&1 || true
    if command -v ufw >/dev/null; then sudo -n ufw delete allow "${rule[@]}" >/dev/null || true; fi
    echo "Dogrudan kablo ayari kaldirildi (otomatik adres)." ;;
  *) die "kullanim: directlink.sh status|on|off" ;;
esac
