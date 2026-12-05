#!/bin/bash
# NextLoom kurulum / guncelleme betigi. Herhangi bir Debian/Ubuntu tabanli sunucuda calisir; tekrar calistirmak guvenlidir
# (parola, izleme listesi, yedekler ve kurulu uygulamalar korunur).
#
#   bash deploy/install.sh                  panel + systemd servisi
#   bash deploy/install.sh --sudo           + panelin kullandigi parolasiz sudo ayari (sudoers dosyasi, visudo ile dogrulanir)
#   bash deploy/install.sh --caddy          + HTTPS icin Docker'da 'caddy' konteyneri (yoksa)
#   bash deploy/install.sh --caddyfile YOL  + var olan Caddyfile'a panel blogunu ekler (sonra caddy'yi yeniden baslatin)
#   Secenekler birlikte kullanilabilir. Ortam: HLP_PUBPORT (varsayilan 18000), HLP_PORT (varsayilan 8765)
set -euo pipefail

APP="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_USER="${SUDO_USER:-${USER:-$(id -un)}}"
RUN_HOME="$(getent passwd "$RUN_USER" | cut -d: -f6)"
PORT="${HLP_PORT:-8765}"
PUBPORT="${HLP_PUBPORT:-18000}"
DO_SUDO=0; DO_CADDY=0; CADDYFILE=""; SKIP_PW=0
while [ $# -gt 0 ]; do
  case "$1" in
    --sudo) DO_SUDO=1 ;;
    --caddy) DO_CADDY=1 ;;
    --skip-password) SKIP_PW=1 ;;
    --caddyfile) CADDYFILE="${2:?--caddyfile bir yol ister}"; shift ;;
    *) echo "Bilinmeyen secenek: $1"; exit 2 ;;
  esac
  shift
done
[ "$RUN_USER" = "root" ] && { echo "Root olarak degil, normal kullanicinizla calistirin (gerektiginde sudo ister)."; exit 1; }
say() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

# sunucunun ev agindaki adresi
command -v ip >/dev/null || { sudo apt-get update -qq || true; sudo DEBIAN_FRONTEND=noninteractive apt-get install -y iproute2; }
LAN_IP="$(ip route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1 || true)"
[ -n "$LAN_IP" ] || LAN_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
[ -n "$LAN_IP" ] || { echo "Ag adresi bulunamadi; ag baglantinizi kontrol edin."; exit 1; }
say "Kullanici: $RUN_USER | Adres: $LAN_IP | Panel: https://$LAN_IP:$PUBPORT"

say "Gerekli paket: python3-aiohttp"
if ! command -v python3 >/dev/null || ! python3 -c 'import aiohttp' 2>/dev/null; then
  command -v apt-get >/dev/null || { echo "apt yok: python3 ve aiohttp kutuphanesini elle kurun (pip install aiohttp)."; exit 1; }
  sudo apt-get update -qq || true
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y python3 python3-aiohttp
fi
if command -v apt-get >/dev/null; then
  for pkg in openssl rsync; do
    command -v "$pkg" >/dev/null || sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "$pkg" || true
  done
fi

if [ "$DO_SUDO" = 1 ]; then
  say "Parolasiz sudo ayari (panelin servis, Docker ve guc islemleri icin gerekir)"
  f=$(mktemp); echo "$RUN_USER ALL=(root) NOPASSWD: ALL" > "$f"
  if sudo visudo -cf "$f" >/dev/null; then sudo install -m 0440 -o root -g root "$f" /etc/sudoers.d/nextloom; else echo "sudoers dosyasi gecersiz, atlandi"; fi
  rm -f "$f"
elif ! sudo -n true 2>/dev/null; then
  echo "UYARI: '$RUN_USER' parolasiz sudo kullanamiyor. Panelin servis/guc/guvenlik duvari islemleri calismaz."
  echo "       Cozum: bu betigi --sudo ile yeniden calistirin."
fi

# eski ad (homelab-panel) ile kurulmus bir sunucuyu NextLoom'a tasi
if [ -f /etc/systemd/system/homelab-panel.service ]; then
  say "Eski 'homelab-panel' servisi NextLoom'a tasiniyor"
  sudo systemctl disable --now homelab-panel >/dev/null 2>&1 || true
  sudo rm -f /etc/systemd/system/homelab-panel.service /etc/sudoers.d/homelab-panel
  [ -f /etc/default/homelab-panel ] && [ ! -f /etc/default/nextloom ] && sudo mv /etc/default/homelab-panel /etc/default/nextloom
fi
if [ -d "$RUN_HOME/.homelab-panel" ] && [ ! -e "$RUN_HOME/.nextloom" ]; then mv "$RUN_HOME/.homelab-panel" "$RUN_HOME/.nextloom"; fi
CONFIG="$(HOME="$RUN_HOME" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import layout; print(layout.paths().config)' "$APP/server")"

say "systemd servisi"
sed -e "s|@USER@|$RUN_USER|g" -e "s|@APP@|$APP|g" -e "s|@PORT@|$PORT|g" "$APP/deploy/nextloom.service.in" | sudo tee /etc/systemd/system/nextloom.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable nextloom >/dev/null 2>&1

# Wi-Fi kopunca yeniden baglanma (yalnizca NetworkManager'li sunucuda; betik root'a ait bir klasorden calisir)
if command -v nmcli >/dev/null; then
  say "Wi-Fi yeniden baglanma zamanlayicisi"
  first=1; [ -f /etc/systemd/system/nextloom-wifi.timer ] && first=0   # panelden kapatildiysa guncelleme geri acmasin
  sed 's/\r$//' "$APP/deploy/wifi-reconnect.sh" | sudo install -D -m 0755 /dev/stdin /usr/local/lib/nextloom/wifi-reconnect.sh
  for unit in nextloom-wifi.service nextloom-wifi.timer; do sed 's/\r$//' "$APP/deploy/$unit" | sudo tee "/etc/systemd/system/$unit" >/dev/null; done
  sudo systemctl daemon-reload
  if [ "$first" = 1 ]; then sudo systemctl enable --now nextloom-wifi.timer >/dev/null 2>&1 || echo "UYARI: Wi-Fi zamanlayicisi etkinlestirilemedi."; fi
fi

block() { sed -e "s|@IP@|$LAN_IP|g" -e "s|@PUBPORT@|$PUBPORT|g" -e "s|@PORT@|$PORT|g" "$APP/deploy/Caddyfile.snippet"; }
if [ "$DO_CADDY" = 1 ]; then
  command -v docker >/dev/null || { echo "Docker kurulu degil; once Docker'i kurun."; exit 1; }
  if docker ps -a --format '{{.Names}}' | grep -qx caddy; then
    echo "Zaten bir 'caddy' konteyneri var; --caddyfile YOL ile blogu ekleyin."
  else
    # Panel Caddy ayarini ve kok sertifikayi services/caddy'de arar (Uygulamalar buraya adres ekler, yedek buradan alir)
    CADDY_DIR="$(HOME="$RUN_HOME" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import layout; print(layout.paths().services)' "$APP/server")/caddy"
    say "Caddy konteyneri kuruluyor ($CADDY_DIR)"
    mkdir -p "$CADDY_DIR/data" "$CADDY_DIR/config"
    # var olan Caddyfile'daki uygulama adresleri korunur; yalnizca panel blogu yoksa eklenir
    grep -q "^$LAN_IP:$PUBPORT" "$CADDY_DIR/Caddyfile" 2>/dev/null || { echo; block; } >> "$CADDY_DIR/Caddyfile"
    sudo docker run -d --name caddy --restart unless-stopped --network host --user "$(id -u "$RUN_USER" 2>/dev/null || id -u):$(id -g "$RUN_USER" 2>/dev/null || id -g)" \
      -v "$CADDY_DIR/Caddyfile:/etc/caddy/Caddyfile:ro" -v "$CADDY_DIR/data:/data" -v "$CADDY_DIR/config:/config" caddy:2 >/dev/null
  fi
fi
if [ -n "$CADDYFILE" ]; then
  if grep -q "^$LAN_IP:$PUBPORT" "$CADDYFILE" 2>/dev/null; then echo "Caddyfile'da panel blogu zaten var."; else
    cp "$CADDYFILE" "$CADDYFILE.bak-nextloom"; { echo; block; } >> "$CADDYFILE"
    echo "Blok eklendi (yedek: $CADDYFILE.bak-nextloom). Uygulamak icin: docker restart caddy"
  fi
fi

if command -v ufw >/dev/null && sudo ufw status | grep -q "Status: active"; then
  SUBNET="$(ip -o -4 addr show scope global | awk -v ip="$LAN_IP" '$4 ~ "^"ip"/" {print $4}' | head -1)"
  NET="$(python3 -c "import ipaddress,sys;print(ipaddress.ip_interface(sys.argv[1]).network)" "$SUBNET")"
  say "Guvenlik duvari: $NET -> $PUBPORT/tcp (yalnizca ev agi)"
  sudo ufw allow from "$NET" to any port "$PUBPORT" proto tcp comment "NextLoom" >/dev/null
fi

if [ "$SKIP_PW" = 0 ] && [ ! -f "$CONFIG/auth.json" ]; then
  say "Panel parolasi belirleyin (en az 10 karakter)"
  if [ -t 0 ]; then python3 "$APP/server/app.py" set-password; else echo "Etkilesimli degil: sonra 'python3 $APP/server/app.py set-password' calistirin."; fi
fi

sudo systemctl restart nextloom
sleep 2
if systemctl is-active --quiet nextloom; then say "Hazir: https://$LAN_IP:$PUBPORT  (ilk acilista tarayici sertifika uyarisi verir: Caddy'nin kendi imzali sertifikasidir)"; else echo "Servis baslamadi: journalctl -u nextloom -n 30"; exit 1; fi
