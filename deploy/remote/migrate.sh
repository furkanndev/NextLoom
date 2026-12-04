#!/usr/bin/env bash
# Eski klasor duzenini (~/ev-sunucusu, ~/.nextloom, ~/backups) ~/nextloom altina tasir.
#   migrate.sh --plan    ne tasinacagini yazar, hicbir sey degistirmez
#   migrate.sh --apply   tasir
#   migrate.sh --undo    her seyi eski yerine dondurur (yarida kalirsa tekrar calistirilabilir)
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
STATE="$NL/.migration"; JOURNAL="$STATE/moves"   # old/ icinde degil: kullanici orayi temizleyebilir
PHOTOS="$MYHOME/nextloom/files/photos"; [ -d "$ROOT/depo" ] && PHOTOS="/depo/photos"

# server/layout.py ile ayni kural
legacy() {
  [ ! -d "$NL/services" ] && [ ! -f "$NL/config/auth.json" ] &&
    { [ -d "$H/ev-sunucusu" ] || [ -d "$H/.nextloom" ] || [ -d "$H/.homelab-panel" ]; }
}
filled() { [ -n "$(ls -A "$1" 2>/dev/null)" ]; }

# "kaynak<TAB>hedef" listesi; sira onemli (once hedefte duran dosyalar, sonra ic klasorler, sonra ust klasor)
moves() {
  local x
  for x in server web deploy VERSION caddy; do
    if [ -e "$NL/$x" ]; then printf '%s\t%s\n' "$NL/$x" "$NL/old/app-eski/$x"; fi
  done
  # yeni uygulama hedefe onceden dosya koymus olabilir (or. sihirbazin yukledigi yedek): kenara alinir
  if filled "$NL/backups"; then printf '%s\t%s\n' "$NL/backups" "$NL/old/backups-onceki"; fi
  if filled "$NL/files/downloads"; then printf '%s\t%s\n' "$NL/files/downloads" "$NL/old/downloads-onceki"; fi
  if filled "$NL/config"; then printf '%s\t%s\n' "$NL/config" "$NL/old/config-onceki"; fi
  if [ -e "$H/ev-sunucusu/downloads" ]; then printf '%s\t%s\n' "$H/ev-sunucusu/downloads" "$NL/files/downloads"; fi
  if filled "$H/ev-sunucusu/photos"; then printf '%s\t%s\n' "$H/ev-sunucusu/photos" "$ROOT$PHOTOS"; fi
  if [ -d "$H/ev-sunucusu" ]; then printf '%s\t%s\n' "$H/ev-sunucusu" "$NL/services"; fi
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

D=()
need_docker() {
  command -v docker >/dev/null || die "Docker bulunamadi."
  D=(docker); docker ps >/dev/null 2>&1 || D=(sudo -n docker)
}

# Tasinacak klasorleri kullanan HER konteyner (adina bakilmaz; Immich'in yan konteynerleri, ozel compose'lar dahil).
# Satir: ad|durum|proje|servis|compose-dosyasi
discover() {
  local ids
  ids="$("${D[@]}" ps -aq)"
  [ -n "$ids" ] || return 0
  # shellcheck disable=SC2086
  "${D[@]}" inspect --format '{{.Name}}|{{.State.Status}}|{{index .Config.Labels "com.docker.compose.project"}}|{{index .Config.Labels "com.docker.compose.service"}}|{{index .Config.Labels "com.docker.compose.project.config_files"}}|{{index .Config.Labels "com.docker.compose.project.working_dir"}}|{{range .Mounts}}{{.Source}};{{end}}' $ids |
  while IFS='|' read -r name state project service config workdir mounts; do
    name="${name#/}"; used=0
    for p in "$workdir" $(printf '%s' "$mounts" | tr ';' ' '); do
      case "$p/" in "$H/ev-sunucusu/"*|"$H/.nextloom/"*|"$H/backups/"*|"$NL/caddy/"*|"$H/nextloom-files/"*) used=1 ;; esac
    done
    [ "$used" = 1 ] && printf '%s|%s|%s|%s|%s\n' "$name" "$state" "$project" "$service" "$config"
    true
  done
}

# Yeniden olusturamayacagimiz konteyner varsa hicbir sey degistirmeden durulur.
unhandled() {
  local name state project service config mainfile="$H/ev-sunucusu/docker-compose.yml"
  while IFS='|' read -r name state project service config; do
    if [ -n "$config" ] && [[ "$config" != *,* ]] && [ -f "$config" ]; then continue; fi
    # panel kurulumunun tek basina 'caddy'si: ana compose kendi caddy'sini getiriyorsa onun yerini alir
    if [ -z "$config" ] && [ "$name" = caddy ] && grep -qE '^  caddy:' "$mainfile" 2>/dev/null; then continue; fi
    echo "$name"
  done
}

preflight() {
  local a b
  while IFS=$'\t' read -r a b; do
    # hedef bos degilse ve once o hedefi bosaltan bir tasima yoksa
    if filled "$b" && ! moves | cut -f1 | grep -qxF "$b"; then die "Hedef bos degil: ${b#"$ROOT"}"; fi
    if [ -f "$b" ]; then die "Hedef zaten var: ${b#"$ROOT"}"; fi
  done < <(moves)
  if filled "$H/ev-sunucusu/photos"; then
    local need free parent="$ROOT$PHOTOS"
    while [ ! -d "$parent" ]; do parent="$(dirname "$parent")"; done
    if [ "$(stat -c %d "$parent")" != "$(stat -c %d "$H/ev-sunucusu/photos")" ]; then
      need="$(sudo -n du -sk "$H/ev-sunucusu/photos" | cut -f1)"; free="$(df -Pk "$parent" | awk 'NR==2{print $4}')"
      [ "$free" -gt "$need" ] || die "Fotograflar icin $PHOTOS konumunda yer yok."
    fi
  fi
}

if [ "$MODE" = --plan ]; then
  legacy || { echo "Bu sunucu zaten yeni duzende (ya da eski klasor yok). Yapilacak bir sey yok."; exit 0; }
  echo "Tasinacaklar:"
  moves | while IFS=$'\t' read -r a b; do echo "  ${a#"$ROOT"}  ->  ${b#"$ROOT"}"; done
  preflight
  need_docker
  found="$(discover)"
  echo "Durdurulup yeni yoldan yeniden kurulacak konteynerler:"
  printf '%s\n' "$found" | awk -F'|' 'NF{print "  "$1" ("$2")"}'
  bad="$(printf '%s\n' "$found" | awk 'NF' | unhandled)"
  [ -z "$bad" ] || die "Su konteynerleri betik yeniden olusturamaz, once onlari kaldirin ya da bize bildirin: $(echo $bad)"
  echo "Servisler birkac dakika durur. Once panelden yedek alip bilgisayariniza indirin."
  echo "Hicbir sey degistirilmedi. Tasimak icin --apply ile calistirin."
  exit 0
fi

grep -q 'nextloom\.service' /proc/self/cgroup 2>/dev/null && die "Panelin web terminalindesiniz; SSH ile baglanin."
need_docker
sudo -n true 2>/dev/null || die "Parolasiz sudo yok."

# SSH koparsa is yarida kalmasin; cikti gunluge de yazilir
mkdir -p "$STATE"
exec > >(tee -ai "$STATE/log") 2>&1
trap '' HUP PIPE

stop_and_remove() {   # SQLite/Postgres icin once duzgun durdurulur
  local n
  for n in $(cut -d'|' -f1 "$STATE/containers"); do
    "${D[@]}" stop -t 30 "$n" >/dev/null 2>&1 || true
    "${D[@]}" rm -f "$n" >/dev/null 2>&1 || true
  done
}

# $1: eski kok -> yeni kok cevirisi yapilacak mi (apply: evet, undo: hayir)
start_containers() {
  local remap="$1" name state project service config how pargs FAILED=()
  while IFS='|' read -r name state project service config; do
    [ -n "$config" ] || continue   # tek basina caddy: ana compose'daki onun yerini alir
    if [ "$remap" = yes ]; then config="${config/#"$H/ev-sunucusu/"/"$NL/services/"}"; fi
    how=(--no-start); [ "$state" = running ] && how=(-d)
    pargs=(-p "$project")
    # ana yiginin proje adi klasor adindan gelir; panel -p vermeden calistigi icin yeni klasorun adi kullanilir
    case "$project" in ev-sunucusu|services) pargs=() ;; esac
    "${D[@]}" compose "${pargs[@]}" -f "$config" up --no-deps "${how[@]}" "$service" </dev/null || FAILED+=("$name")
  done < "$STATE/containers"
  if [ "${#FAILED[@]}" -gt 0 ]; then say "Su servisler baslamadi: ${FAILED[*]}"; return 1; fi
}

if [ "$MODE" = --apply ]; then
  legacy || die "Tasinacak eski duzen yok."
  [ "$APPDIR" = "$NL/app" ] || [ -n "${YT_ROOT:-}" ] || die "Betik ~/nextloom/app icinden calismali; sihirbazda Baglan > Denetle adimini calistirin."
  [ -f "$APPDIR/deploy/install.sh" ] && [ -f "$LAYOUT" ] || die "Yeni uygulama dosyalari eksik; sihirbazda Baglan > Denetle adimini calistirin."
  [ ! -e "$JOURNAL" ] || die "Yarim kalmis bir tasima var; once --undo calistirin."
  preflight
  vols="$("${D[@]}" volume ls -q --filter label=com.docker.compose.project=ev-sunucusu 2>/dev/null || true)"
  [ -z "$vols" ] || die "Ana yiginin adli Docker volume'leri var; klasor adi degisince bos gorunurler: $(echo $vols)"
  found="$(discover)"
  bad="$(printf '%s\n' "$found" | awk 'NF' | unhandled)"
  [ -z "$bad" ] || die "Su konteynerleri betik yeniden olusturamaz: $(echo $bad)"

  mkdir -p "$STATE/orig" "$NL/files" "$NL/old"
  printf '%s\n' "$found" | awk 'NF' > "$STATE/containers"
  rm -f "$STATE/files"
  if [ -f "$UNIT" ]; then cp "$UNIT" "$STATE/nextloom.service"; fi
  moves > "$STATE/plan"
  : > "$JOURNAL"

  trap 'echo "YARIDA KALDI. Eski duzene donmek icin: bash $APPDIR/deploy/remote/migrate.sh --undo" >&2' EXIT
  say "Panel ve servisler durduruluyor"
  sudo -n systemctl stop nextloom 2>/dev/null || true
  stop_and_remove

  say "Klasorler tasiniyor"
  while IFS=$'\t' read -r a b; do
    sudo -n mkdir -p "$(dirname "$b")"
    if [ -d "$b" ] && ! filled "$b"; then sudo -n rmdir "$b"; fi
    [ ! -e "$b" ] || die "Hedef zaten var: $b"
    printf '%s\t%s\n' "$a" "$b" >> "$JOURNAL"   # tasimadan ONCE yazilir: yarida kesilirse geri alma bilir
    sudo -n mv -T "$a" "$b"
    echo "  ${a#"$ROOT"}  ->  ${b#"$ROOT"}"
  done < "$STATE/plan"
  mkdir -p "$NL/services" "$NL/config" "$NL/backups" "$NL/files/downloads"
  sudo -n chown "$MYUID:$MYGID" "$NL" "$NL/services" "$NL/config" "$NL/backups" "$NL/files" "$NL/files/downloads" "$NL/old"
  if [ ! -d "$ROOT$PHOTOS" ]; then sudo -n mkdir -p "$ROOT$PHOTOS"; sudo -n chown "$MYUID:$MYGID" "$ROOT$PHOTOS"; fi

  say "Ayar dosyalarindaki yollar duzeltiliyor"
  shopt -s nullglob
  i=0
  for f in "$NL/services/docker-compose.yml" "$NL/services/.env" "$NL"/services/apps/*/docker-compose.yml "$NL"/services/apps/*/.env "$NL"/config/*.json; do
    case "$f" in */nextloom-manifest.json) continue ;; esac
    [ -f "$f" ] || continue
    i=$((i + 1))
    sudo -n cp -p "$f" "$STATE/orig/$i"
    sudo -n python3 "$LAYOUT" rewrite "$ME" "$MYHOME" "$PHOTOS" "$f"
    printf '%s\t%s\t%s\n' "$i" "$f" "$(sudo -n sha256sum "$f" | cut -d' ' -f1)" >> "$STATE/files"
  done

  say "Servisler eski durumlarina getiriliyor"
  rc=0; start_containers yes || rc=4

  say "Panel yeni konumdan kuruluyor"
  if [ -n "${YT_INSTALL:-}" ]; then "$YT_INSTALL" || rc=5
  else bash "$APPDIR/deploy/install.sh" --skip-password || rc=5; fi
  [ "$rc" != 5 ] || echo "UYARI: panel kurulumu basarisiz; servisler calisiyor. Yeniden deneyin: bash $APPDIR/deploy/install.sh --skip-password"
  trap - EXIT
  say "Tasima tamamlandi. Geri donmek gerekirse: bash $APPDIR/deploy/remote/migrate.sh --undo"
  exit "$rc"
fi

# ---------------------------------------------------------------- geri alma
[ -f "$JOURNAL" ] || die "Geri alinacak bir tasima yok."
# once denetle: eski yerlerden biri yeniden olusmussa ic ice tasima olur
while IFS=$'\t' read -r a b; do
  if [ -e "$b" ] && [ -e "$a" ]; then
    if [ -d "$a" ] && ! filled "$a"; then continue; fi
    # tasimadan sonra eski yere yeni dosya konmus
    if ! cut -f2 "$JOURNAL" | grep -qxF "$a"; then die "Eski yer yeniden olusmus: ${a#"$ROOT"}. Icindekini baska yere alip tekrar deneyin."; fi
  fi
done < "$JOURNAL"
trap 'echo "GERI ALMA YARIDA KALDI. Hatayi giderip ayni komutu tekrar calistirin." >&2' EXIT
say "Panel ve servisler durduruluyor"
sudo -n systemctl stop nextloom 2>/dev/null || true
stop_and_remove

say "Ayar dosyalari ve klasorler eski haline getiriliyor"
if [ -f "$STATE/files" ]; then
  while IFS=$'\t' read -r i f sum; do
    [ -f "$f" ] || continue   # onceki denemede klasor zaten geri tasinmis
    if [ "$(sudo -n sha256sum "$f" | cut -d' ' -f1)" != "$sum" ]; then
      sudo -n cp -p "$f" "$STATE/orig/$i.tasimadan-sonra"
      echo "  NOT: ${f#"$ROOT"} tasimadan sonra degismis; o hali $STATE/orig/$i.tasimadan-sonra dosyasinda."
    fi
    sudo -n cp -p "$STATE/orig/$i" "$f"
  done < "$STATE/files"
  mv "$STATE/files" "$STATE/files.geri-alindi"
fi
while IFS=$'\t' read -r a b; do
  [ -e "$b" ] || continue          # zaten geri tasinmis ya da hic tasinmamis
  if [ -d "$a" ] && ! filled "$a"; then sudo -n rmdir "$a"; fi
  [ ! -e "$a" ] || continue        # bu hedef, daha sonraki bir satirin geri getirdigi klasor
  sudo -n mkdir -p "$(dirname "$a")"
  sudo -n mv -T "$b" "$a"
  echo "  ${b#"$ROOT"}  ->  ${a#"$ROOT"}"
done < <(tac "$JOURNAL")
for d in "$NL/services" "$NL/config" "$NL/backups" "$NL/files/downloads"; do   # tasimanin olusturdugu bos klasorler
  if [ -d "$d" ] && ! filled "$d"; then rmdir "$d" 2>/dev/null || true; fi
done
if [ -f "$STATE/nextloom.service" ]; then
  sudo -n cp "$STATE/nextloom.service" "$UNIT"
  sudo -n systemctl daemon-reload
fi
sudo -n systemctl start nextloom 2>/dev/null || true
rc=0; start_containers no || rc=4
rm -f "$JOURNAL" "$STATE/plan"
trap - EXIT
say "Eski duzene donuldu."
exit "$rc"
