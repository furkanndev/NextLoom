#!/usr/bin/env bash
# Kabloyla ulasilan sunucuyu Wi-Fi'ye baglar (sihirbazin "Kabloyla baglan" sayfasi).
# Birden fazla Wi-Fi karti varsa (dahili + USB) ikinci arguman karttir: wifi.sh <komut> [kart]
#   wifi.sh status    {"iface", "nm", "ip", "over_wifi", "cards": [{"iface", "usb", "ip", "session"}]}   session/over_wifi: bu SSH oturumu o karttan
#   wifi.sh prepare   NetworkManager yoksa kurar (internet kablodan gelir), Wi-Fi kartini acar
#   wifi.sh list      {"networks": [{"hex", "ssid", "signal", "security"}]}   security: open|wpa|sae|enterprise
#   wifi.sh connect   stdin: {"hex", "security", "password", "hidden"}; son satir {"ip"}. Parola komut satirina girmez.
#   wifi.sh release   internet kablodan Wi-Fi'ye gecer (kalici degil; kablo sonra yeniden takilirsa eski davranisina doner); diger Wi-Fi karti birakilir
set -euo pipefail
PATH="$PATH:/usr/sbin:/sbin"   # Debian'da normal kullanicinin yolunda yoktur (ufw, ifup)
export LC_ALL=C.UTF-8
ROOT="${YT_ROOT:-}"
NAME=nextloom-wifi
die() { echo "HATA: $*" >&2; exit 1; }
wireless() { [ -e "$ROOT/sys/class/net/$1/wireless" ] || [ -e "$ROOT/sys/class/net/$1/phy80211" ]; }

CARDS=()
for d in "$ROOT"/sys/class/net/*; do
  if [ -e "$d/device" ] && wireless "${d##*/}" && [[ "${d##*/}" =~ ^[A-Za-z0-9._-]+$ ]]; then CARDS+=("${d##*/}"); fi
done
IFACE="${CARDS[0]:-}"
if [ -n "${2:-}" ]; then
  IFACE=""
  for c in "${CARDS[@]}"; do [ "$c" != "$2" ] || IFACE="$c"; done
  [ -n "$IFACE" ] || die "Bu Wi-Fi karti sunucuda yok: $2"
fi
wifi_ip() { ip -4 -o addr show dev "${1:-$IFACE}" scope global 2>/dev/null | awk '{split($4, a, "/"); print a[1]; exit}'; }
defaults() { ip -4 route show default 2>/dev/null | awk '{for (i = 1; i < NF; i++) if ($i == "dev") print $(i + 1)}' | sort -u; }
over_wifi() {   # over_wifi [kart]
  local at; read -r _ _ at _ <<< "${SSH_CONNECTION:-}" || true
  [ -n "$IFACE" ] && [ -n "$at" ] && [ "$at" = "$(wifi_ip "${1:-$IFACE}")" ]
}
# Bizim yazdigimiz Wi-Fi kayitlari: "uuid kart" (bagli degilse kart bos)
ours() { { sudo -n nmcli -t -f UUID,NAME,DEVICE con show </dev/null || true; } | awk -F: -v n="$NAME" '$2 == n {print $1, $3}'; }
# Ubuntu 26.04'te systemd-networkd sahipsiz her karta DHCP acar; NetworkManager'in kartini birakmali (yoksa iki adres/yol olusur)
only_nm() {
  command -v networkctl >/dev/null && systemctl is-active --quiet systemd-networkd || return 0
  ! networkctl status "$1" --no-pager 2>/dev/null | grep -q 'Network File:.*netplan' || return 0
  sudo -n mkdir -p "$ROOT/etc/systemd/network"
  printf '# NextLoom: bu karti NetworkManager yonetir\n[Match]\nName=%s\n\n[Link]\nUnmanaged=yes\n' "$1" |
    sudo -n install -m 644 /dev/stdin "$ROOT/etc/systemd/network/05-nextloom-$1.network"
  sudo -n networkctl reload || true
}
CMD="${1:-}"
case "$CMD" in prepare|list|connect|release) [ -n "$IFACE" ] || die "Sunucuda Wi-Fi karti bulunamadi (ya yok ya da surucusu eksik).";; esac
case "$CMD" in list|connect) command -v nmcli >/dev/null || die "NetworkManager kurulu degil.";; esac

case "$CMD" in
  status)
    nm=false; ip=""; over=false
    command -v nmcli >/dev/null && nm=true
    if [ -n "$IFACE" ]; then
      ip="$(wifi_ip)"
      if over_wifi; then over=true; fi
    fi
    list=""
    for c in "${CARDS[@]}"; do
      usb=false; case "$(readlink -f "$ROOT/sys/class/net/$c/device")" in */usb*) usb=true;; esac
      session=false; if over_wifi "$c"; then session=true; fi
      list+="${list:+, }{\"iface\": \"$c\", \"usb\": $usb, \"ip\": \"$(wifi_ip "$c")\", \"session\": $session}"
    done
    echo "{\"iface\": \"$IFACE\", \"nm\": $nm, \"ip\": \"$ip\", \"over_wifi\": $over, \"cards\": [$list]}" ;;
  prepare)
    if ! command -v nmcli >/dev/null || ! command -v python3 >/dev/null; then
      sudo -n apt-get -o DPkg::Lock::Timeout=300 update -qq || true
      sudo -n env DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 install -y network-manager wpasupplicant python3 >&2 \
        || die "NetworkManager kurulamadi; sunucunun kablodan internete cikabildigini denetleyin."
      sudo -n systemctl enable --now NetworkManager >&2 || true
    fi
    if ! over_wifi; then only_nm "$IFACE"; fi
    sudo -n nmcli radio wifi on || true
    sudo -n nmcli device set "$IFACE" managed yes || true
    sleep 4 ;;   # kart acilinca ilk tarama
  list)
    sudo -n nmcli -t -f SIGNAL,SECURITY,SSID-HEX device wifi list ifname "$IFACE" --rescan yes | python3 -c '
import json, sys
best = {}
for line in sys.stdin:
    signal, _, rest = line.strip().partition(":")
    sec, _, raw = rest.rpartition(":")
    try:
        name = bytes.fromhex(raw)
        level = int(signal)
    except ValueError:
        continue
    if not name.strip(b"\0"):   # gizli ag
        continue
    kind = "enterprise" if "802.1X" in sec else "wpa" if "WPA1" in sec or "WPA2" in sec else "sae" if "WPA3" in sec else "open" if sec in ("", "--") else "other"
    key = name.hex()
    if key not in best or best[key]["signal"] < level:
        best[key] = {"hex": key, "ssid": name.decode("utf-8", "replace"), "signal": level, "security": kind}
print(json.dumps({"networks": sorted(best.values(), key=lambda n: -n["signal"])}))' ;;
  connect)
    if over_wifi; then die "Sunucuya zaten Wi-Fi uzerinden baglisiniz; ag degisirse baglanti kopar. Once kabloyla baglanin."; fi
    UUID="$(cat /proc/sys/kernel/random/uuid)"
    PROFILE="$(python3 -c '
import json, re, sys
r = json.load(sys.stdin)
name, sec, pw = bytes.fromhex(r["hex"]), r["security"], r.get("password") or ""
if not 1 <= len(name) <= 32 or sec not in ("open", "wpa", "sae"):
    sys.exit(1)
if sec == "wpa" and not re.fullmatch(r"[ -~]{8,63}|[0-9a-fA-F]{64}", pw) or sec == "sae" and not re.fullmatch(r"[^\x00-\x1f]{1,127}", pw):
    sys.exit(1)
out = ["[connection]", "id=" + sys.argv[2], "uuid=" + sys.argv[1], "type=wifi", "autoconnect=true", *(["interface-name=" + sys.argv[3]] if sys.argv[3] else []), "",
       "[wifi]", "mode=infrastructure", "ssid=" + "".join(f"{b};" for b in name)]
if r.get("hidden"):
    out.append("hidden=true")
if sec != "open":
    out += ["", "[wifi-security]", "key-mgmt=" + ("sae" if sec == "sae" else "wpa-psk"), "psk=" + pw.replace("\\", "\\\\").replace(" ", "\\s")]
print("\n".join(out + ["", "[ipv4]", "method=auto", "", "[ipv6]", "method=auto"]))' "$UUID" "$NAME" "$([ "${#CARDS[@]}" -lt 2 ] || echo "$IFACE")" 2>/dev/null)" \
      || die "Ag adi ya da parola gecersiz (Wi-Fi parolasi en az 8 karakterdir)."
    FILE="$ROOT/etc/NetworkManager/system-connections/$NAME-$UUID.nmconnection"
    printf '%s\n' "$PROFILE" | sudo -n install -m 600 /dev/stdin "$FILE"
    undo() { sudo -n nmcli con delete uuid "$UUID" >/dev/null 2>&1 || true; sudo -n rm -f "$FILE"; }
    sudo -n nmcli con load "$FILE" >/dev/null || { undo; die "Wi-Fi ayari yuklenemedi."; }
    if ! ERR="$(sudo -n nmcli -w 60 con up uuid "$UUID" ifname "$IFACE" 2>&1)"; then
      undo
      case "$ERR" in
        *ecrets*|*802-11-wireless-security*) die "Baglanilamadi: parola yanlis gorunuyor." ;;
        *"could not be found"*|*"not find"*) die "Baglanilamadi: ag bulunamadi. Sunucuyu modeme yaklastirin ya da 2.4 GHz agi deneyin." ;;
        *) die "Baglanilamadi (parolayi da denetleyin): ${ERR: -200}" ;;
      esac
    fi
    IP=""
    for _ in 1 2 3 4 5 6 7 8 9 10; do IP="$(wifi_ip)"; [ -z "$IP" ] || break; sleep 1; done
    [ -n "$IP" ] || { undo; die "Aga baglanildi ama modem adres vermedi."; }
    ours | while read -r old dev; do   # onceki denemenin eski parolali kaydi; baska kartta calisan kayit kalir (oturum oradan olabilir)
      if [ "$old" != "$UUID" ] && { [ -z "$dev" ] || [ "$dev" = "$IFACE" ]; }; then sudo -n nmcli con delete uuid "$old" >/dev/null 2>&1 </dev/null || true; fi
    done
    echo "{\"ip\": \"$IP\"}" ;;
  release)
    defaults | grep -qx "$IFACE" || die "Wi-Fi henuz internet vermiyor; kablo ayarina dokunulmadi."
    for c in "${CARDS[@]}"; do [ "$c" = "$IFACE" ] || ! over_wifi "$c" || die "Bu oturum hala diger Wi-Fi kartindan ($c); hicbir sey degismedi."; done
    for c in "${CARDS[@]}"; do   # ayni agda iki kart birbirinin trafigini karistirir
      [ "$c" != "$IFACE" ] || continue
      ours | while read -r old dev; do [ "$dev" != "$c" ] || sudo -n nmcli con delete uuid "$old" >&2 </dev/null || true; done
      sudo -n nmcli -w 20 device disconnect "$c" >/dev/null 2>&1 || true
      only_nm "$c"
    done
    for dev in $(defaults); do
      if [ "$dev" = "$IFACE" ] || wireless "$dev" || [ ! -e "$ROOT/sys/class/net/$dev/device" ]; then continue; fi
      state="$(command -v nmcli >/dev/null && nmcli -g GENERAL.STATE device show "$dev" 2>/dev/null || true)"
      case "$state" in
        ""|"10 "*) ;;   # 10: yonetilmiyor (100: bagli)
        *) sudo -n nmcli -w 20 device modify "$dev" ipv4.never-default yes ipv4.ignore-auto-dns yes >&2 || true ;;
      esac
      for _ in 1 2 3; do
        defaults | grep -qx "$dev" || break
        sudo -n ip route del default dev "$dev" || true
      done
    done
    ip route get 1.1.1.1 2>/dev/null | grep -qw "dev $IFACE" || die "Internet hala kablodan geliyor." ;;
  *) die "kullanim: wifi.sh status|prepare|list|connect|release" ;;
esac
