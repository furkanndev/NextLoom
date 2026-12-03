#!/usr/bin/env bash
# NextLoom yedegini, kullanici adi DEGISMIS yeni bir sunucuya tasir.
#   bash yedek_tasi.sh YEDEK_DOSYASI            yalnizca denetler, hicbir seyi degistirmez
#   bash yedek_tasi.sh YEDEK_DOSYASI --uygula   geri yukler
# Mevcut dosyalar silinmez: ~/tasima-oncesi-<zaman>/ altina tasinir.
# SSH ile ya da sunucunun kendi ekranindan calistirin (panelin web terminalinden DEGIL).
set -euo pipefail

ARCHIVE="${1:-}"
MODE="${2:-}"
ROOT="${YT_ROOT:-}"          # yalnizca sinama icin: sahte kok dizin

die() { echo "HATA: $*" >&2; exit 1; }
say() { printf '\n==> %s\n' "$*"; }

[ -f "$ARCHIVE" ] || die "Kullanim: bash yedek_tasi.sh YEDEK_DOSYASI [--uygula]"
[ -z "$MODE" ] || [ "$MODE" = "--uygula" ] || die "Bilinmeyen secenek: $MODE"
ME="$(id -un)"
[ "$ME" != "root" ] || die "sudo ile degil, normal kullanicinizla calistirin."
MYUID="$(id -u)"; MYGID="$(id -g)"
MYHOME="$(getent passwd "$ME" | cut -d: -f6)"
H="$ROOT$MYHOME"

# --- arsiv (adi .tar.gz olsa da duz tar olabilir; GNU tar -xf ikisini de kendisi tanir)
LIST="$(mktemp)"; trap 'rm -f "$LIST"' EXIT
say "Arsiv okunuyor"
tar -tf "$ARCHIVE" > "$LIST" || die "Arsiv okunamadi (bozuk ya da sifreli)."
OLD="$(awk -F/ '$1=="home" && $2!="" {print $2; exit}' "$LIST")"
[ -n "$OLD" ] || die "Arsivde home/<kullanici>/ yolu yok."
if grep -qvE "^(home/$OLD/|etc/ufw/user6?\.rules$)" "$LIST" || grep -qE '(^|/)\.\.(/|$)' "$LIST"; then
  die "Arsivde beklenmeyen yollar var; NextLoom yedegi degil."
fi

# --- yerine konacak birimler (arsivde ne varsa)
mapfile -t UNITS < <(sed -n "s|^home/$OLD/||p" "$LIST" | awk -F/ '
  $1==".nextloom" && $2!=""                       { print $1"/"$2; next }
  $1=="ev-sunucusu" && ($2=="apps"||$2=="sources"||$2=="syncthing-data") && $3!="" { print $1"/"$2"/"$3; next }
  $1=="ev-sunucusu" && $2!="" && $2!="apps" && $2!="sources" && $2!="syncthing-data" { print $1"/"$2 }
' | sort -u)
mapfile -t APPS < <(sed -n "s|^home/$OLD/ev-sunucusu/apps/\([^/]*\)/docker-compose\.yml$|\1|p" "$LIST" | sort -u)

echo "Eski kullanici : $OLD"
echo "Yeni kullanici : $ME (uid=$MYUID gid=$MYGID, $MYHOME)"
echo "Uygulamalar    : ${APPS[*]:-yok}"
echo "Yerine konacak : ${#UNITS[@]} oge"
echo "Zaten var olan (kenara tasinacak):"
for u in "${UNITS[@]}"; do if [ -e "$H/$u" ]; then echo "  ~/$u"; fi; done

say "Sunucu denetimi"
command -v docker >/dev/null || die "Docker kurulu degil. Once stack/sunucu_kur.sh calistirin."
D=(docker); docker ps >/dev/null 2>&1 || D=(sudo docker)
"${D[@]}" compose version >/dev/null || die "docker compose eklentisi yok."
echo "Konteynerler:"; "${D[@]}" ps -a --format '  {{.Names}}  {{.Image}}  {{.Status}}'
echo "Panel servisi:"; systemctl cat nextloom 2>/dev/null | grep -E '^(User|ExecStart)=' || echo "  bulunamadi"
echo "Parolasiz sudo:"; if sudo -n true 2>/dev/null; then echo "  var"; else echo "  YOK (panelin servis islemleri icin gerekir)"; fi
echo "53 numarali portu dinleyen (AdGuard icin bos olmali):"; ss -lntu 2>/dev/null | grep -E ':53 ' || echo "  yok"
echo "Bos alan:"; df -h "$H" | tail -n 1

[ "$MYUID" = 1000 ] && [ "$MYGID" = 1000 ] || die "Yedek ve compose dosyalari uid/gid 1000 bekliyor; sizinki $MYUID/$MYGID."

if [ "$MODE" != "--uygula" ]; then
  say "Yalnizca denetim yapildi, hicbir sey degismedi. Geri yuklemek icin sonuna --uygula ekleyin."
  exit 0
fi

if grep -q 'nextloom\.service' /proc/self/cgroup 2>/dev/null; then
  die "Panelin web terminalindesiniz; panel durunca betik yarida kalir. SSH ile baglanin."
fi
say "Servisler durdurulacak, mevcut dosyalar kenara tasinacak ve yedek acilacak."
read -r -p "Devam etmek icin EVET yazin: " ans
[ "$ans" = "EVET" ] || die "Vazgecildi."
sudo -n true 2>/dev/null || sudo -v   # NOPASSWD varken "sudo -v" yine parola isteyebilir

KEEP="$H/tasima-oncesi-$(date +%Y%m%d-%H%M%S)"
yarida() {
  sudo systemctl start nextloom || true; rm -f "$LIST"
  echo "YARIDA KALDI: yukaridaki hatayi gonderin. Tasinan eski dosyalar (varsa): $KEEP. Betik tekrar calistirilabilir." >&2
}
trap yarida EXIT
say "Panel durduruluyor"
sudo systemctl stop nextloom

say "Cakisan konteynerler kaldiriliyor (verileri diskte kalir)"
NAMES='^(adguardhome|stremio-server|portainer|uptime-kuma|qbittorrent|jellyfin|vaultwarden|samba|open-webui|syncthing|tailscale|caddy|hlapp-.*)$'
for c in $("${D[@]}" ps -a --format '{{.Names}}' | grep -E "$NAMES" || true); do
  "${D[@]}" rm -f "$c"
done

say "Mevcut dosyalar kenara tasiniyor: $KEEP"
mkdir -p "$KEEP"; chmod 700 "$KEEP"
for u in "${UNITS[@]}"; do
  if [ -e "$H/$u" ] || [ -L "$H/$u" ]; then
    mkdir -p "$KEEP/$(dirname "$u")"
    sudo mv "$H/$u" "$KEEP/$u"
  fi
done
for f in user.rules user6.rules; do
  if grep -qx "etc/ufw/$f" "$LIST"; then sudo cp -p "$ROOT/etc/ufw/$f" "$KEEP/$f" 2>/dev/null || true; fi
done

say "Yedek aciliyor (home/$OLD/ -> ${MYHOME#/}/)"
sudo tar -xpf "$ARCHIVE" --numeric-owner -C "${ROOT:-/}" --transform="s|^home/$OLD/|${MYHOME#/}/|"

# tar'in kendisi olusturdugu ust klasorler root'a ait olur; yalnizca onlar duzeltilir (veri klasorlerine dokunulmaz)
for d in "$H/.nextloom" "$H/ev-sunucusu" "$H/ev-sunucusu/apps" "$H/ev-sunucusu/sources" "$H/ev-sunucusu/syncthing-data" "${APPS[@]/#/$H/ev-sunucusu/apps/}"; do
  if [ -d "$d" ]; then sudo chown "$MYUID:$MYGID" "$d"; fi
done

say "Ayar dosyalarindaki eski yollar duzeltiliyor"
shopt -s nullglob
for f in "$H/ev-sunucusu/docker-compose.yml" "$H/ev-sunucusu/.env" "$H"/ev-sunucusu/apps/*/docker-compose.yml "$H"/ev-sunucusu/apps/*/.env "$H"/.nextloom/*.json; do
  if [ -f "$f" ] && sudo grep -q "/home/$OLD/" "$f"; then sudo sed -i "s|/home/$OLD/|$MYHOME/|g" "$f"; echo "  $f"; fi
done

for d in downloads photos; do mkdir -p "$H/ev-sunucusu/$d"; done

if sudo ufw status 2>/dev/null | grep -q "Status: active"; then say "Guvenlik duvari yenileniyor"; sudo ufw reload; fi

FAILED=()
say "Ana servisler baslatiliyor (imajlar indirilecek, uzun surebilir)"
CF="$H/ev-sunucusu/docker-compose.yml"
if [ -f "$CF" ]; then
  SERVICES="$("${D[@]}" compose -f "$CF" config --services)" || die "docker-compose.yml okunamadi."
  [ -n "$SERVICES" ] || die "docker-compose.yml icinde servis bulunamadi."
  for s in $SERVICES; do
    "${D[@]}" compose -f "$CF" up -d "$s" || FAILED+=("$s")
  done
fi

say "Uygulamalar baslatiliyor"
for a in "${APPS[@]}"; do
  if [ "$a" = "immich" ] && [ -z "$(ls -A "$H/ev-sunucusu/photos")" ]; then
    echo "  immich ATLANDI: ~/ev-sunucusu/photos bos. Fotograflar yedekte yok; kopyaniz varsa once oraya koyun."
    continue
  fi
  "${D[@]}" compose -p "hlapp-$a" -f "$H/ev-sunucusu/apps/$a/docker-compose.yml" up -d --build || FAILED+=("$a")
done

say "Panel baslatiliyor"
sudo systemctl start nextloom
trap 'rm -f "$LIST"' EXIT

sleep 20
say "Konteyner durumlari ('Up' olmayanlara bakin)"
"${D[@]}" ps -a --format '  {{.Names}}  {{.Status}}'
if [ "${#FAILED[@]}" -gt 0 ]; then
  say "Betik tamamlandi, ama su servisler baslamadi: ${FAILED[*]}"
else
  say "Betik tamamlandi."
fi
echo "Panele ESKI panel parolanizla girin. Onceki dosyalar: $KEEP"
