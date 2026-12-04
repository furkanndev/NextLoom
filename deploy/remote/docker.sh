#!/usr/bin/env bash
# Resmi Docker Engine + Compose kurulumu (Ubuntu, Debian, Linux Mint).
set -euo pipefail
ME="$(id -un)"
# Cockpit web konsolu (https://SUNUCU:9090). Kurulamazsa Docker adimi yine surer.
if ! systemctl list-unit-files cockpit.socket 2>/dev/null | grep -q '^cockpit\.socket'; then
  echo "==> Cockpit web konsolu kuruluyor"
  { sudo -n env DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=600 update &&
    sudo -n env DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=600 install -y cockpit; } ||
    echo "UYARI: Cockpit kurulamadi; Docker kurulumuna devam ediliyor."
fi
sudo -n systemctl enable --now cockpit.socket 2>/dev/null || true
if command -v docker >/dev/null && sudo -n docker compose version >/dev/null 2>&1; then
  sudo -n usermod -aG docker "$ME"
  echo "Docker zaten kurulu: $(docker --version)"; exit 0
fi
. /etc/os-release
if [ -n "${UBUNTU_CODENAME:-}" ]; then DIST=ubuntu; CODE="$UBUNTU_CODENAME"
elif [ -n "${DEBIAN_CODENAME:-}" ]; then DIST=debian; CODE="$DEBIAN_CODENAME"
elif [ "$ID" = debian ]; then DIST=debian; CODE="$VERSION_CODENAME"
else echo "HATA: desteklenmeyen dagitim: $ID" >&2; exit 1; fi
A=(sudo -n env DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=600)
echo "==> Gerekli paketler"; "${A[@]}" update; "${A[@]}" install -y ca-certificates curl
echo "==> Docker deposu ($DIST $CODE)"
sudo -n install -m 0755 -d /etc/apt/keyrings
curl -fsSL "https://download.docker.com/linux/$DIST/gpg" | sudo -n tee /etc/apt/keyrings/docker.asc >/dev/null
sudo -n chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/$DIST $CODE stable" |
  sudo -n tee /etc/apt/sources.list.d/docker.list >/dev/null
"${A[@]}" update
echo "==> Docker kuruluyor"
"${A[@]}" install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo -n usermod -aG docker "$ME"
sudo -n systemctl enable --now docker
echo "==> Docker hazir: $(docker --version)"
