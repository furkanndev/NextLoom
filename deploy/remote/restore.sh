#!/usr/bin/env bash
# NextLoom yedegini bu sunucuya geri yukler; kullanici adi degismis olabilir.
#   restore.sh <arsiv> --plan                        ne yapilacagini JSON yazar, hicbir sey degistirmez
#   restore.sh <arsiv> --apply --services a,b,hlapp-x [--stopped c,d]   (--stopped: kurulur ama baslatilmaz)
# Mevcut dosyalar silinmez: ~/tasima-oncesi-<zaman>/ altina tasinir.
set -euo pipefail

ARCHIVE="${1:-}"; MODE="${2:-}"
ROOT="${YT_ROOT:-}"          # yalnizca sinama icin: sahte kok dizin
die() { echo "HATA: $*" >&2; exit 1; }
say() { printf '\n==> %s\n' "$*"; }

[ -f "$ARCHIVE" ] || die "Yedek dosyasi bulunamadi."
case "$ARCHIVE" in *.enc) die "Sifreli yedek: once panelden ya da anahtarinizla sifresini cozun." ;; esac
WANT=""; STOP_WANT=""
case "$MODE" in
  --plan) ;;
  --apply) [ "${3:-}" = "--services" ] || die "--services gerekli."; WANT="${4:-}"
           [[ "$WANT" =~ ^[a-z0-9_-]+(,[a-z0-9_-]+)*$ ]] || die "Servis listesi gecersiz."
           if [ "${5:-}" = "--stopped" ]; then
             STOP_WANT="${6:-}"
             [[ "$STOP_WANT" =~ ^[a-z0-9_-]+(,[a-z0-9_-]+)*$ ]] || die "Kapali servis listesi gecersiz."
           fi ;;
  *) die "kullanim: restore.sh <arsiv> --plan | --apply --services a,b" ;;
esac
ME="$(id -un)"; [ "$ME" != "root" ] || die "sudo ile degil, normal kullanicinizla calistirin."
MYUID="$(id -u)"; MYGID="$(id -g)"
MYHOME="$(getent passwd "$ME" | cut -d: -f6)"
H="$ROOT$MYHOME"

LIST="$(mktemp)"; trap 'rm -f "$LIST"' EXIT
tar -tf "$ARCHIVE" > "$LIST" 2>/dev/null || die "Arsiv okunamadi (yarim inmis ya da bozuk olabilir)."
OLD="$(awk -F/ '$1=="home" && $2!="" {print $2; exit}' "$LIST")"
[[ "$OLD" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || die "Arsivde home/<kullanici>/ yolu yok."
if grep -qvE "^(home/$OLD/|etc/ufw/user6?\.rules$)" "$LIST" || grep -qE '(^|/)\.\.(/|$)' "$LIST"; then
  die "Arsivde beklenmeyen yollar var; NextLoom yedegi degil."
fi
member() { grep -qxF "$1" "$LIST" && tar -xOf "$ARCHIVE" "$1"; }
LAYOUT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/server/layout.py"
# Arsiv eski (ev-sunucusu) ya da yeni (nextloom/services) duzende olabilir
if grep -q "^home/$OLD/ev-sunucusu/" "$LIST"; then SVC="home/$OLD/ev-sunucusu"; else SVC="home/$OLD/nextloom/services"; fi
PHOTOS="$MYHOME/nextloom/files/photos"; [ -d "$ROOT/depo" ] && PHOTOS="/depo/photos"
NL="$H/nextloom"

# Birimler hedefteki ~/nextloom altina gore: config/<dosya>, services/<ad>, services/apps/<id> ...
mapfile -t UNITS < <(sed -n "s|^home/$OLD/ev-sunucusu/|services/|p; s|^home/$OLD/\.nextloom/|config/|p; s|^home/$OLD/\.homelab-panel/|config/|p; s|^home/$OLD/nextloom/services/|services/|p; s|^home/$OLD/nextloom/config/|config/|p" "$LIST" | awk -F/ '
  $1=="config" && $2!="" { print $1"/"$2; next }
  $1=="services" && ($2=="apps"||$2=="sources"||$2=="syncthing-data") && $3!="" { print $1"/"$2"/"$3; next }
  $1=="services" && $2!="" && $2!="apps" && $2!="sources" && $2!="syncthing-data" && $2!="downloads" && $2!="photos" { print $1"/"$2 }
' | sort -u)
mapfile -t APPS < <(sed -n "s|^$SVC/apps/\([a-z0-9_-]*\)/docker-compose\.yml$|\1|p" "$LIST" | sort -u)
mapfile -t MAIN < <({ member "$SVC/docker-compose.yml" || true; } |
  awk '/^services:/ {s=1; next} /^[^ #]/ {s=0} s && /^  [a-z0-9_-]+:[ \t\r]*$/ {sub(/:.*/,""); sub(/^  /,""); print}')
MANIFEST="$(member "home/$OLD/nextloom/config/nextloom-manifest.json" || member "home/$OLD/.nextloom/nextloom-manifest.json" || true)"

if [ "$MODE" = "--plan" ]; then
  photos=0; [ -n "$(ls -A "$ROOT$PHOTOS" 2>/dev/null)" ] && photos=1
  MANIFEST="$MANIFEST" python3 - "$OLD" "$photos" "${APPS[*]:-}" "${MAIN[*]:-}" <<'PY'
import json, os, sys
old, photos, apps, main = sys.argv[1], sys.argv[2] == "1", sys.argv[3].split(), sys.argv[4].split()
try:
    running = set(json.loads(os.environ.get("MANIFEST") or "{}").get("running") or [])
except ValueError:
    running = set()
services = main + ["hlapp-" + a for a in apps]
default = [s for s in services if s in running] if running else list(services)
missing = "immich" in apps and not photos
if missing:
    default = [s for s in default if s != "hlapp-immich"]
stopped = [s for s in services if s not in default]   # yedek alinirken kapali olanlar kapali kurulur
print(json.dumps({"old_user": old, "apps": apps, "services": services, "default_services": default, "default_stopped": stopped,
                  "from_manifest": bool(running), "photos_missing": missing}))
PY
  exit 0
fi

# ---------------------------------------------------------------- once her sey denetlenir, sonra degistirilir
if [ ! -d "$NL/services" ] && [ ! -f "$NL/config/auth.json" ] && { [ -d "$H/ev-sunucusu" ] || [ -f "$H/.nextloom/auth.json" ]; }; then
  die "Bu sunucu hala eski klasor duzeninde. Once tasima betigini calistirin: bash ~/nextloom/app/deploy/remote/migrate.sh --plan"
fi
command -v docker >/dev/null || die "Docker kurulu degil; once Docker adimini calistirin."
D=(docker); docker ps >/dev/null 2>&1 || D=(sudo -n docker)
"${D[@]}" compose version >/dev/null || die "docker compose eklentisi yok."
sudo -n true 2>/dev/null || die "Parolasiz sudo yok; once Baglan adimini calistirin."
[ "$MYUID" = 1000 ] && [ "$MYGID" = 1000 ] || die "Yedek ve compose dosyalari uid/gid 1000 bekliyor; sizinki $MYUID/$MYGID."
grep -q 'nextloom\.service' /proc/self/cgroup 2>/dev/null && die "Panel terminalinden calistirilamaz."
IFS=, read -r -a SEL <<< "$WANT"
selected() { local x; for x in "${SEL[@]}"; do [ "$x" = "$1" ] && return 0; done; return 1; }
[ "$WANT" = "-" ] && SEL=()   # yedekte servis yoksa
STOPPED=()
[ -n "$STOP_WANT" ] && IFS=, read -r -a STOPPED <<< "$STOP_WANT"
off() { local x; for x in "${STOPPED[@]}"; do [ "$x" = "$1" ] && return 0; done; return 1; }
SEL+=("${STOPPED[@]}")   # kapali olanlar da geri yuklenir, yalnizca baslatilmaz
for s in "${SEL[@]}"; do
  printf '%s\n' "${MAIN[@]}" "${APPS[@]/#/hlapp-}" | grep -qxF "$s" || die "Yedekte olmayan servis: $s"
done
if printf '%s\n' "${MAIN[@]}" | grep -qx caddy && ! selected caddy; then SEL+=(caddy); fi   # panele erisim

KEEP="$NL/old/tasima-oncesi-$(date +%Y%m%d-%H%M%S)-$$"
yarida() {
  sudo -n systemctl start nextloom 2>/dev/null || true; rm -f "$LIST"
  echo "YARIDA KALDI. Tasinan eski dosyalar (varsa): $KEEP. Adim tekrar calistirilabilir." >&2
}
trap yarida EXIT
say "Panel durduruluyor"
sudo -n systemctl stop nextloom 2>/dev/null || true

# Secilmeyen ama sunucuda zaten kurulu servise ve verisine dokunulmaz (or. yalnizca basarisiz olani yeniden denemek)
EXIST="$("${D[@]}" ps -a --format '{{.Names}}' || true)"
KEEP_AS_IS=()
for s in "${MAIN[@]}" "${APPS[@]/#/hlapp-}"; do
  if ! selected "$s" && grep -qxF "$s" <<< "$EXIST"; then KEEP_AS_IS+=("$s"); fi
done
kept() { local x; for x in "${KEEP_AS_IS[@]}"; do [ "$x" = "$1" ] && return 0; done; return 1; }
owner() {   # birimin ait oldugu servis
  case "$1" in
    services/apps/*|services/sources/*) echo "hlapp-${1##*/}" ;;
    services/adguard-*) echo adguardhome ;;
    services/syncthing-data*) echo syncthing ;;
    services/*-data|services/*-config) x="${1#services/}"; x="${x%-data}"; echo "${x%-config}" ;;
    services/samba) echo samba ;;
    *) echo "" ;;
  esac
}
EXCLUDES=(); MOVE=()
for u in "${UNITS[@]}"; do
  o="$(owner "$u")"
  if [ -n "$o" ] && kept "$o"; then
    echo "  dokunulmuyor (secilmedi, zaten kurulu): ~/nextloom/$u"
    EXCLUDES+=("--exclude=$SVC/${u#services/}")
  else MOVE+=("$u"); fi
done

say "Cakisan konteynerler kaldiriliyor (verileri diskte kalir)"
for c in $EXIST; do
  case "$c" in
    hlapp-*) for s in "${SEL[@]}"; do if [ "$c" = "$s" ] || [[ "$s" == hlapp-* && "$c" == "$s"-* ]]; then "${D[@]}" stop -t 30 "$c" >/dev/null 2>&1 || true; "${D[@]}" rm -f "$c"; break; fi; done ;;
    *) # panelin kurdugu 'caddy' yalnizca yedek kendi caddy servisini getiriyorsa kaldirilir
       if selected "$c" && printf '%s\n' "${MAIN[@]}" | grep -qxF "$c"; then "${D[@]}" stop -t 30 "$c" >/dev/null 2>&1 || true; "${D[@]}" rm -f "$c"; fi ;;
  esac
done

say "Mevcut dosyalar kenara tasiniyor: $KEEP"
mkdir -p "$KEEP"; chmod 700 "$KEEP"
for u in "${MOVE[@]}"; do
  if [ -e "$NL/$u" ] || [ -L "$NL/$u" ]; then mkdir -p "$KEEP/$(dirname "$u")"; sudo -n mv "$NL/$u" "$KEEP/$u"; fi
done
for f in user.rules user6.rules; do
  if grep -qx "etc/ufw/$f" "$LIST"; then sudo -n cp -p "$ROOT/etc/ufw/$f" "$KEEP/$f" 2>/dev/null || true; fi
done

say "Yedek aciliyor (home/$OLD/ -> ${MYHOME#/}/nextloom/)"
mapfile -t RULES < <(python3 "$LAYOUT" rules "$OLD" "$MYHOME" "$PHOTOS")
[ "${#RULES[@]}" -gt 0 ] || die "Yol kurallari uretilemedi."
sudo -n tar -xpf "$ARCHIVE" --numeric-owner -C "${ROOT:-/}" "${EXCLUDES[@]}" "${RULES[@]/#/--transform=}"
# Yedekte kaydi yoksa sunucudaki eski "sihirbaz kurmadi" isaretleri secilen servisler icin gecersizdir (yedek onlari getiriyor)
if ! grep -qE "^home/$OLD/(nextloom/config|\.nextloom|\.homelab-panel)/removed\.json$" "$LIST" && [ -f "$NL/config/removed.json" ]; then
  python3 - "$NL/config/removed.json" "${SEL[@]}" <<'PY' || echo "  removed.json okunamadi; atlandi"
import json, sys
path, chosen = sys.argv[1], set(sys.argv[2:])
data = json.load(open(path))
left = {k: v for k, v in data.items() if not (k in chosen and isinstance(v, dict) and v.get("never"))}
if left != data:
    open(path, "w").write(json.dumps(left))
PY
fi
# tar'in olusturdugu ust klasorler root'a ait olur; yalnizca onlar duzeltilir (veri klasorlerine dokunulmaz)
for d in "$NL" "$NL/config" "$NL/services" "$NL/services/apps" "$NL/services/sources" "$NL/services/syncthing-data" "$NL/old" "${APPS[@]/#/$NL/services/apps/}"; do
  if [ -d "$d" ] && [ ! -L "$d" ]; then sudo -n chown "$MYUID:$MYGID" "$d"; fi
done
if [ -d "$NL/config" ]; then sudo -n chmod 700 "$NL/config"; fi

say "Ayar dosyalarindaki yollar yeni duzene cevriliyor"
shopt -s nullglob
FILES=()
for f in "$NL/services/docker-compose.yml" "$NL/services/.env" "$NL"/services/apps/*/docker-compose.yml "$NL"/services/apps/*/.env "$NL"/config/*.json; do
  case "$f" in */nextloom-manifest.json) continue ;; esac
  FILES+=("$f")
done
if [ "${#FILES[@]}" -gt 0 ]; then sudo -n python3 "$LAYOUT" rewrite "$OLD" "$MYHOME" "$PHOTOS" "${FILES[@]}"; fi
mkdir -p "$NL/files/downloads"
if [ ! -d "$ROOT$PHOTOS" ]; then sudo -n mkdir -p "$ROOT$PHOTOS"; sudo -n chown "$MYUID:$MYGID" "$ROOT$PHOTOS"; fi

# IP degistiyse Caddyfile ve compose icindeki eski adres
CADDY="$NL/services/caddy/Caddyfile"
NEWIP="$(ip route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n 1 || true)"
OLDIP="$(printf '%s' "$MANIFEST" | sed -n 's/.*"ip": *"\([0-9.]*\)".*/\1/p')"
[ -n "$OLDIP" ] || OLDIP="$(sed -n 's/^[ \t]*default_sni[ \t]*\([0-9.]*\).*/\1/p' "$CADDY" 2>/dev/null | head -n 1 || true)"
if [ -n "$NEWIP" ] && [ -n "$OLDIP" ] && [ "$NEWIP" != "$OLDIP" ]; then
  say "IP degismis: $OLDIP -> $NEWIP"
  for f in "$CADDY" "$NL/services/docker-compose.yml" "$NL/services/apps/paperless-ngx/docker-compose.yml"; do
    if [ -f "$f" ]; then sudo -n sed -i "s/\b${OLDIP//./\\.}\b/$NEWIP/g" "$f"; fi
  done
fi

if selected adguardhome && ss -lnu 2>/dev/null | grep -q '127\.0\.0\.53[^ ]*:53 '; then
  say "AdGuard icin 53 numarali port bosaltiliyor"
  sudo -n mkdir -p "$ROOT/etc/systemd/resolved.conf.d"
  printf '[Resolve]\nDNSStubListener=no\n' | sudo -n tee "$ROOT/etc/systemd/resolved.conf.d/nextloom-adguard.conf" >/dev/null
  sudo -n ln -sf /run/systemd/resolve/resolv.conf "$ROOT/etc/resolv.conf"
  sudo -n systemctl restart systemd-resolved
  sleep 3
fi

# Yedek caddy dosyalarini getirip compose servisi getirmiyorsa panelin 'caddy'si eski (kenara tasinan) dosyalarda kalmasin
if printf '%s\n' "${UNITS[@]}" | grep -qx services/caddy && ! printf '%s\n' "${MAIN[@]}" | grep -qx caddy && grep -qx caddy <<< "$EXIST"; then
  say "Caddy yeni ayarlarla yeniden baslatiliyor"
  "${D[@]}" restart caddy >/dev/null || echo "  caddy yeniden baslatilamadi: docker restart caddy"
fi

FAILED=()
up() { local i; for i in 1 2 3; do "${D[@]}" compose "$@" && return 0; echo "  yeniden deneniyor ($i/3)..."; sleep 5; done; return 1; }
# panelden kaldirilmis servisler geri yuklemede kendiliginden gelmez; hic kurulmamis ("never") olan 'Calissin' secildiyse kurulur
gone() {
  local want=run; if off "$1"; then want=stop; fi
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); e=d.get(sys.argv[2]); sys.exit(0 if sys.argv[2] in d and not (sys.argv[3]=="run" and isinstance(e,dict) and e.get("never")) else 1)' "$NL/config/removed.json" "$1" "$want" 2>/dev/null
}
say "Secilen servisler baslatiliyor (imajlar indirilecek, uzun surebilir)"
CF="$NL/services/docker-compose.yml"
for s in "${MAIN[@]}"; do
  if selected "$s" && ! gone "$s"; then
    if off "$s" && [ "$s" != caddy ]; then up -f "$CF" up --no-start "$s" || FAILED+=("$s")
    else up -f "$CF" up -d "$s" || FAILED+=("$s"); fi
  fi
done
for a in "${APPS[@]}"; do
  if selected "hlapp-$a"; then
    mode=(-d); if off "hlapp-$a"; then mode=(--no-start); fi
    up -p "hlapp-$a" -f "$NL/services/apps/$a/docker-compose.yml" up "${mode[@]}" --build || FAILED+=("hlapp-$a")
  fi
done

say "Panel baslatiliyor"
sudo -n systemctl start nextloom 2>/dev/null || echo "  panel servisi yok; Panel adimini calistirin."
trap 'rm -f "$LIST"' EXIT

say "Konteyner durumlari"
"${D[@]}" ps -a --format '  {{.Names}}  {{.Status}}'
echo "Onceki dosyalar: $KEEP"
if [ "${#FAILED[@]}" -gt 0 ]; then say "Su servisler baslamadi: ${FAILED[*]}"; exit 4; fi
say "Geri yukleme tamamlandi. Panele ESKI panel parolanizla girin."
