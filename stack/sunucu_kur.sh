#!/usr/bin/env bash
# ==============================================================================
#   NEXTLOOM HOME SERVER // EXAMPLE BOOTSTRAP SCRIPT
#   Prepares a fresh machine for the example stack in this folder.
#   Supported: Ubuntu, Debian, Linux Mint, Pop!_OS
#   The NextLoom panel itself does not need this script: use deploy/install.sh
#   or the setup wizard in the Windows app.
# ==============================================================================

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

echo -e "${CYAN}"
echo "======================================================================"
echo "      NEXTLOOM // EXAMPLE HOME SERVER BOOTSTRAP (DEBIAN / UBUNTU)     "
echo "======================================================================"
echo -e "${NC}"

# 1. Root / Sudo check
if [ "$EUID" -eq 0 ]; then
    TARGET_USER="${SUDO_USER:-$USER}"
    if [ "$TARGET_USER" = "root" ]; then
        echo -e "${YELLOW}[WARNING] Run this as a normal user with 'sudo bash sunucu_kur.sh'.${NC}"
    fi
else
    echo -e "${YELLOW}[INFO] Requesting administrator rights...${NC}"
    exec sudo bash "$0" "$@"
fi

TARGET_USER="${SUDO_USER:-homeuser}"
TARGET_HOME=$(eval echo "~$TARGET_USER")

echo -e "${GREEN}[1/8] Updating system packages and installing base tools...${NC}"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y --no-install-recommends \
    curl wget git ufw htop net-tools ca-certificates gnupg lsb-release \
    software-properties-common ethtool avahi-daemon acpid

echo -e "${GREEN}[2/8] Granting passwordless sudo (NOPASSWD)...${NC}"
echo "$TARGET_USER ALL=(ALL) NOPASSWD:ALL" > "/etc/sudoers.d/99-nextloom-$TARGET_USER"
chmod 0440 "/etc/sudoers.d/99-nextloom-$TARGET_USER"

echo -e "${GREEN}[3/8] Installing the official Docker Engine and Compose...${NC}"
install -m 0755 -d /etc/apt/keyrings
if [ ! -f /etc/apt/keyrings/docker.gpg ]; then
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg || \
    curl -fsSL https://download.docker.com/linux/debian/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg
fi

# Detect distribution codename
DISTRO_ID=$(lsb_release -is | tr '[:upper:]' '[:lower:]')
DISTRO_CODENAME=$(lsb_release -cs)

# If linuxmint, map to ubuntu upstream codename
if [ "$DISTRO_ID" = "linuxmint" ]; then
    DISTRO_ID="ubuntu"
    if [ "$DISTRO_CODENAME" = "xia" ] || [ "$DISTRO_CODENAME" = "wilma" ]; then
        DISTRO_CODENAME="noble"
    elif [ "$DISTRO_CODENAME" = "victoria" ] || [ "$DISTRO_CODENAME" = "vera" ]; then
        DISTRO_CODENAME="jammy"
    fi
fi

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/${DISTRO_ID} ${DISTRO_CODENAME} stable" > /etc/apt/sources.list.d/docker.list

apt-get update -y
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# Add user to docker group
usermod -aG docker "$TARGET_USER"
systemctl enable --now docker

echo -e "${GREEN}[4/8] Installing Remote Desktop (XRDP + XFCE) and fixing the FUSE mount...${NC}"
apt-get install -y xrdp xfce4 xfce4-goodies
adduser xrdp ssl-cert 2>/dev/null || true

# Set default session for the user
echo "xfce4-session" > "$TARGET_HOME/.xsession"
chown "$TARGET_USER:$TARGET_USER" "$TARGET_HOME/.xsession"

# Fix thinclient_drives broken FUSE mount bug in sesman.ini
if [ -f /etc/xrdp/sesman.ini ]; then
    sed -i 's|^FuseMountName=.*|FuseMountName=/run/user/%u/thinclient_drives|' /etc/xrdp/sesman.ini
fi
systemctl enable --now xrdp

echo -e "${GREEN}[5/8] Installing the Cockpit web console (port 9090)...${NC}"
apt-get install -y cockpit cockpit-networkmanager cockpit-storaged || true
systemctl enable --now cockpit.socket

echo -e "${GREEN}[6/8] Making Wake-on-LAN persistent...${NC}"
ETH_IFACE=$(ip -br link | grep -E '^(eth|en)' | head -n 1 | awk '{print $1}') || true
if [ -n "$ETH_IFACE" ]; then
    ethtool -s "$ETH_IFACE" wol g 2>/dev/null || true
    cat <<EOF > /etc/systemd/system/wol-enable.service
[Unit]
Description=Enable Wake On LAN for $ETH_IFACE
After=network.target

[Service]
Type=oneshot
ExecStart=/sbin/ethtool -s $ETH_IFACE wol g

[Install]
WantedBy=basic.target
EOF
    systemctl daemon-reload
    systemctl enable wol-enable.service
fi

echo -e "${GREEN}[7/8] Disabling sleep when the laptop lid is closed...${NC}"
if [ -f /etc/systemd/logind.conf ]; then
    sed -i 's/^#HandleLidSwitch=.*/HandleLidSwitch=ignore/' /etc/systemd/logind.conf
    sed -i 's/^HandleLidSwitch=.*/HandleLidSwitch=ignore/' /etc/systemd/logind.conf
    sed -i 's/^#HandleLidSwitchExternalPower=.*/HandleLidSwitchExternalPower=ignore/' /etc/systemd/logind.conf
    sed -i 's/^HandleLidSwitchExternalPower=.*/HandleLidSwitchExternalPower=ignore/' /etc/systemd/logind.conf
    systemctl restart systemd-logind 2>/dev/null || true
fi

echo -e "${GREEN}[8/8] Preparing the services folder...${NC}"
NEXTLOOM_DIR="$TARGET_HOME/nextloom/services"
mkdir -p "$NEXTLOOM_DIR/caddy"
mkdir -p "$NEXTLOOM_DIR/stremio-cache"
mkdir -p "$NEXTLOOM_DIR/qbittorrent/downloads"
mkdir -p "$NEXTLOOM_DIR/syncthing"
mkdir -p "$NEXTLOOM_DIR/jellyfin/config"
chown -R "$TARGET_USER:$TARGET_USER" "$TARGET_HOME/nextloom"

# Detect IP addresses
PRIMARY_IP=$(hostname -I | awk '{print $1}')
MAC_ADDR=$(cat /sys/class/net/"$ETH_IFACE"/address 2>/dev/null || ip link show | grep -E 'link/ether' | head -n 1 | awk '{print $2}')

echo ""
echo -e "${CYAN}======================================================================${NC}"
echo -e "${GREEN}   DONE! THE SERVER IS READY.${NC}"
echo -e "${CYAN}======================================================================${NC}"
echo ""
echo -e " Hostname:            ${YELLOW}$(hostname)${NC}"
echo -e " User:                ${YELLOW}$TARGET_USER${NC}"
echo -e " Local IP address:    ${YELLOW}$PRIMARY_IP${NC}"
echo -e " MAC address (WOL):   ${YELLOW}$MAC_ADDR${NC}"
echo -e " Docker & Compose:    ${GREEN}ACTIVE (NO SUDO NEEDED)${NC}"
echo -e " Remote Desktop:      ${GREEN}PORT 3389 (XFCE)${NC}"
echo -e " Cockpit console:     ${GREEN}https://$PRIMARY_IP:9090${NC}"
echo ""
echo -e "${YELLOW}NEXT STEPS${NC}"
echo "1. Install the panel: bash deploy/install.sh --sudo --caddy (see the README's Quick start)."
echo "2. Open https://$PRIMARY_IP:18000 (or the NextLoom Windows app) and log in."
echo "3. Optional: run tools/BILGISAYAR_BAGLANTI_KUR.bat on Windows for key-based SSH."
echo ""

