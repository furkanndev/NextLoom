#!/usr/bin/env bash
# Eski klasor duzenini (~/ev-sunucusu, ~/.nextloom, ~/backups) ~/nextloom altina tasir.
#   migrate.sh --plan    ne tasinacagini yazar, hicbir sey degistirmez
#   migrate.sh --apply   tasir
#   migrate.sh --undo    her seyi eski yerine dondurur
# Hicbir dosya silinmez. SSH ile ya da sunucunun kendi ekranindan calistirin (panelin web terminalinden DEGIL).
set -euo pipefail

MODE="${1:-}"
ROOT="${YT_ROOT:-}"          # yalnizca sinama icin
die() { echo "HATA: $*" >&2; exit 1; }
say() { printf '\n==> %s\n' "$*"; }
case "$MODE" in --plan|--apply|--undo) ;; *) die "kullanim: migrate.sh --plan | --apply | --undo" ;; esac

ME="$(id -un)"; [ "$ME" != "root" ] || die "sudo ile degil, normal kullanicinizla calistirin."
MYUID="$(id -u)"; MYGID="$(id -g)"
MYHOME="$(getent passwd "$ME" | cut -d: -f6)"
H="$ROOT$MYHOME"; NL="$H/nextloom"
APPDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LAYOUT="$APPDIR/server/layout.py"
UNIT="$ROOT/etc/systemd/system/nextloom.service"
STATE="$NL/old/migration"; JOURNAL="$STATE/moves"
PHOTOS="$MYHOME/nextloom/files/photos"; [ -d "$ROOT/depo" ] && PHOTOS="/depo/photos"

legacy() { [ -d "$H/ev-sunucusu" ] && [ ! -d "$NL/services" ]; }

# "kaynak<TAB>hedef" listesi; sira onemli (once ic klasorler, sonra ust klasor)
moves() {
  local x
  for x in server web deploy VERSION caddy; do
    if [ -e "$NL/$x" ]; then printf '%s\t%s\n' "$NL/$x" "$NL/old/app-eski/$x"; fi
  done
  if [ -e "$H/ev-sunucusu/downloads" ]; then printf '%s\t%s\n' "$H/ev-sunucusu/downloads" "$NL/files/downloads"; fi
  if [ -n "$(ls -A "$H/ev-sunucusu/photos" 2>/dev/null)" ]; then printf '%s\t%s\n' "$H/ev-sunucusu/photos" "$ROOT$PHOTOS"; fi
  printf '%s\t%s\n' "$H/ev-sunucusu" "$NL/services"
  if [ -d "$H/.nextloom" ]; then printf '%s\t%s\n' "$H/.nextloom" "$NL/config"
  elif [ -d "$H/.homelab-panel" ]; then printf '%s\t%s\n' "$H/.homelab-panel" "$NL/config"; fi
  if [ -d "$H/backups" ]; then printf '%s\t%s\n' "$H/backups" "$NL/backups"; fi
  for x in "$H"/tasima-oncesi-*; do
    if [ -e "$x" ]; then printf '%s\t%s\n' "$x" "$NL/old/$(basename "$x")"; fi
  done
  if [ -d "$H/nextloom-files" ]; then
    if [ -e "$H/ev-sunucusu/downloads" ]; then printf '%s\t%s\n' "$H/nextloom-files" "$NL/old/nextloom-files"
    else printf '%s\t%s\n' "$H/nextloom-files" "$NL/files/downloads"; fi
  fi
}

if [ "$MODE" = --plan ]; then
  legacy || { echo "Bu sunucu zaten yeni duzende (ya da eski klasor yok). Yapilacak bir sey yok."; exit 0; }
  echo "Tasinacaklar:"
  moves | while IFS=$'\t' read -r a b; do echo "  ${a#"$ROOT"}  ->  ${b#"$ROOT"}"; done
  echo "Servisler birkac dakika durur. Once panelden yedek alip bilgisayariniza indirin."
  echo "Hicbir sey degistirilmedi. Tasimak icin --apply ile calistirin."
  exit 0
fi

grep -q 'nextloom\.service' /proc/self/cgroup 2>/dev/null && die "Panelin web terminalindesiniz; SSH ile baglanin."
command -v docker >/dev/null || die "Docker bulunamadi."
D=(docker); docker ps >/dev/null 2>&1 || D=(sudo -n docker)
sudo -n true 2>/dev/null || die "Parolasiz sudo yok."

remove_containers() { local n; for n in $(awk '{print $1}' "$STATE/containers"); do "${D[@]}" rm -f "$n" >/dev/null 2>&1 || true; done; }

# $1: servis klasoru. Tasimadan once calisan konteynerler calisir, kapali olanlar kapali kurulur.
start_containers() {
  local dir="$1" name state svc project file how FAILED=()
  while read -r name state; do
    how=(--no-start); [ "$state" = running ] && how=(-d)
    case "$name" in
      hlapp-*)
        for file in "$dir"/apps/*/docker-compose.yml; do
          project="hlapp-$(basename "$(dirname "$file")")"
          if [ "$name" = "$project" ]; then "${D[@]}" compose -p "$project" -f "$file" up "${how[@]}" || FAILED+=("$name"); fi
        done ;;
      *) "${D[@]}" compose -f "$dir/docker-compose.yml" up "${how[@]}" "$name" || FAILED+=("$name") ;;
    esac
  done < "$STATE/containers"
  if [ "${#FAILED[@]}" -gt 0 ]; then say "Su servisler baslamadi: ${FAILED[*]}"; return 1; fi
}

if [ "$MODE" = --apply ]; then
  legacy || die "Tasinacak eski duzen yok."
  [ -f "$APPDIR/deploy/install.sh" ] && [ -f "$LAYOUT" ] || die "Yeni uygulama dosyalari eksik; sihirbazda Baglan > Denetle adimini calistirin."
  [ ! -e "$STATE/moves" ] || die "Yarim kalmis bir tasima var; once --undo calistirin."
  if [ -n "$(ls -A "$H/ev-sunucusu/photos" 2>/dev/null)" ] && [ -n "$(ls -A "$ROOT$PHOTOS" 2>/dev/null)" ]; then
    die "$PHOTOS bos degil; fotograflar ustune tasinmaz."
  fi
  mkdir -p "$STATE/orig" "$NL/files"

  main="$(awk '/^services:/ {s=1; next} /^[^ #]/ {s=0} s && /^  [a-z0-9_-]+:[ \t\r]*$/ {sub(/:.*/,""); sub(/^  /,""); print}' "$H/ev-sunucusu/docker-compose.yml" 2>/dev/null || true)"
  apps="$(for d in "$H"/ev-sunucusu/apps/*/; do if [ -f "$d/docker-compose.yml" ]; then echo "hlapp-$(basename "$d")"; fi; done)"
  "${D[@]}" ps -a --format '{{.Names}} {{.State}}' | while read -r name state; do
    if printf '%s\n' $main $apps | grep -qxF "$name"; then echo "$name $state"; fi
  done > "$STATE/containers"
  [ -f "$UNIT" ] && cp "$UNIT" "$STATE/nextloom.service"

  trap 'echo "YARIDA KALDI. Eski duzene donmek icin: bash $APPDIR/deploy/remote/migrate.sh --undo" >&2' EXIT
  say "Panel ve servisler durduruluyor"
  sudo -n systemctl stop nextloom 2>/dev/null || true
  remove_containers

  say "Klasorler tasiniyor"
  moves > "$STATE/plan"
  : > "$JOURNAL"
  while IFS=$'\t' read -r a b; do
    sudo -n mkdir -p "$(dirname "$b")"
    if [ -d "$b" ] && [ -z "$(ls -A "$b")" ]; then sudo -n rmdir "$b"; fi
    [ ! -e "$b" ] || die "Hedef zaten var: $b"
    sudo -n mv "$a" "$b"
    printf '%s\t%s\n' "$a" "$b" >> "$JOURNAL"
    echo "  ${a#"$ROOT"}  ->  ${b#"$ROOT"}"
  done < "$STATE/plan"
  mkdir -p "$NL/files/downloads"
  sudo -n chown "$MYUID:$MYGID" "$NL" "$NL/files" "$NL/files/downloads" "$NL/old"
  if [ ! -d "$ROOT$PHOTOS" ]; then sudo -n mkdir -p "$ROOT$PHOTOS"; sudo -n chown "$MYUID:$MYGID" "$ROOT$PHOTOS"; fi

  say "Ayar dosyalarindaki yollar duzeltiliyor"
  shopt -s nullglob
  i=0
  for f in "$NL/services/docker-compose.yml" "$NL/services/.env" "$NL"/services/apps/*/docker-compose.yml "$NL"/services/apps/*/.env "$NL"/config/*.json; do
    case "$f" in */nextloom-manifest.json) continue ;; esac
    [ -f "$f" ] || continue
    i=$((i + 1))
    sudo -n cp -p "$f" "$STATE/orig/$i"
    printf '%s\t%s\n' "$i" "$f" >> "$STATE/files"
    sudo -n python3 "$LAYOUT" rewrite "$ME" "$MYHOME" "$PHOTOS" "$f"
  done

  say "Panel yeni konumdan kuruluyor"
  if [ -n "${YT_INSTALL:-}" ]; then "$YT_INSTALL"; else bash "$APPDIR/deploy/install.sh" --skip-password; fi

  say "Servisler eski durumlarina getiriliyor"
  rc=0; start_containers "$NL/services" || rc=4
  trap - EXIT
  say "Tasima tamamlandi. Geri donmek gerekirse: bash $APPDIR/deploy/remote/migrate.sh --undo"
  exit "$rc"
fi

# ---------------------------------------------------------------- geri alma
[ -f "$JOURNAL" ] || die "Geri alinacak bir tasima yok."
say "Panel ve servisler durduruluyor"
sudo -n systemctl stop nextloom 2>/dev/null || true
remove_containers
say "Ayar dosyalari ve klasorler eski haline getiriliyor"
if [ -f "$STATE/files" ]; then
  while IFS=$'\t' read -r i f; do sudo -n cp -p "$STATE/orig/$i" "$f"; done < "$STATE/files"
fi
tac "$JOURNAL" | while IFS=$'\t' read -r a b; do
  sudo -n mkdir -p "$(dirname "$a")"
  sudo -n mv "$b" "$a"
  echo "  ${b#"$ROOT"}  ->  ${a#"$ROOT"}"
done
if [ -f "$STATE/nextloom.service" ]; then
  sudo -n cp "$STATE/nextloom.service" "$UNIT"
  sudo -n systemctl daemon-reload
fi
sudo -n systemctl start nextloom 2>/dev/null || true
rc=0; start_containers "$H/ev-sunucusu" || rc=4
rm -f "$JOURNAL" "$STATE/files" "$STATE/plan"
say "Eski duzene donuldu."
exit "$rc"
