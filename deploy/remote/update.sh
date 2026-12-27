#!/usr/bin/env bash
# Sistem paketlerini gunceller.
set -euo pipefail
A=(sudo -n env DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=600)
echo "==> Paket listesi yenileniyor"; "${A[@]}" update
echo "==> Paketler guncelleniyor"; "${A[@]}" -y -o Dpkg::Options::=--force-confold --with-new-pkgs upgrade
if [ -f /var/run/reboot-required ]; then echo "NOT: guncellemeler icin yeniden baslatma onerilir."; fi
echo "==> Guncelleme tamamlandi"
