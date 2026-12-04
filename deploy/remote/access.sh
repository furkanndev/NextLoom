#!/usr/bin/env bash
# Uzaktan erisim hizmetlerini kurar (panelin Sistem sayfasindaki "Kur" dugmesi).
#   access.sh cockpit | xrdp
set -euo pipefail
case "${1:-}" in
  cockpit) PKG=cockpit; UNIT=cockpit.socket; PORT=9090 ;;
  xrdp)    PKG=xrdp;    UNIT=xrdp;           PORT=3389 ;;
  *) echo "kullanim: access.sh cockpit|xrdp" >&2; exit 2 ;;
esac
A=(sudo -n env DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=600)
"${A[@]}" update || echo "Uyari: paket listesi yenilenemedi."
"${A[@]}" install -y "$PKG"

if [ "$PKG" = xrdp ]; then
  sudo -n adduser xrdp ssl-cert   # sertifika anahtarini okuyabilsin
  # XFCE masaustunde oturum komutu verilmezse uzak masaustu bos ekran gosterebilir
  if [ -e "${YT_ROOT:-}/usr/share/xsessions/xfce.desktop" ] && [ ! -e "$HOME/.xsession" ]; then
    echo xfce4-session > "$HOME/.xsession"
  fi
fi
sudo -n systemctl enable --now "$UNIT"
[ "$PKG" != xrdp ] || sudo -n systemctl restart xrdp   # yeni grup uyeligi icin

# guvenlik duvari aciksa yalnizca ev agina izin ver
if command -v ufw >/dev/null && sudo -n ufw status | grep -q "Status: active"; then
  DEV="$(ip -4 route show default | awk '{for(i=1;i<NF;i++) if($i=="dev"){print $(i+1); exit}}')"
  CIDR="$(ip -4 -o addr show dev "$DEV" scope global | awk '{print $4; exit}')"
  NET="$(python3 -c 'import ipaddress,sys; print(ipaddress.ip_interface(sys.argv[1]).network)' "$CIDR")"
  sudo -n ufw allow from "$NET" to any port "$PORT" proto tcp >/dev/null
fi
echo "$PKG kuruldu ve baslatildi (port $PORT)."
