# Example stack: an ASUS K55VD home server

This folder is a record of the Docker stack of the server the panel was first developed on (example/reference). The panel itself does not depend on this folder; it installs on any server with `deploy/install.sh`.

- `docker-compose.yml`: the services on that server (AdGuard, Jellyfin, Vaultwarden, Samba, Caddy...)
- `sunucu_kur.sh`: a script that installs Docker, SSH, RDP and Cockpit on a clean Linux Mint

---

This guide and configuration cover the setup of standalone home-server services running 24/7 and headless (screen and lid closed) on an Asus K55VD (Ubuntu Linux), their network integration, and the management infrastructure shared with the main computer (192.168.1.20).

---

## 1. Network configuration and service ports

| Device | IP address | Role |
| :--- | :--- | :--- |
| **Asus K55VD** | `192.168.1.10` | NextLoom server (Docker & host network) |
| **Main computer (DESKTOP-PC)** | `192.168.1.20` | Client (Windows 11) |

### All active services and ports
1. **AdGuard Home (network-wide ad and tracker blocking):** `https://192.168.1.10:18080` (DNS: `53`, Caddy HTTPS proxy)
2. **Stremio Streaming Server (central media engine):** `http://192.168.1.10:11470` (HTTPS: `12470`, WebUI: `https://192.168.1.10:8088`)
3. **Open WebUI (personal AI, Ollama):** `https://192.168.1.10:18089` (Ollama: `11434`, Caddy HTTPS proxy)
4. **qBittorrent Web (24/7 download centre):** `https://192.168.1.10:18085` (user: `admin` | peer: `6881`, Caddy HTTPS proxy)
5. **Jellyfin Media Server (personal streaming):** `https://192.168.1.10:18096` (Caddy HTTPS proxy)
6. **Syncthing (automatic file and photo sync):** `https://192.168.1.10:18384` (sync: `22000`, Caddy HTTPS proxy)
7. **Tailscale mesh VPN (secure access from outside the home, zero open ports):** `https://login.tailscale.com` (host tunnel)
8. **Portainer CE (visual Docker management panel):** `https://192.168.1.10:19000` (Caddy HTTPS proxy)
9. **Uptime Kuma v2.0 (network and internet health monitoring):** `https://192.168.1.10:13001` (Caddy HTTPS proxy)
10. **Vaultwarden (encrypted password and 2FA vault, Bitwarden-compatible):** `https://192.168.1.10:18086` (Caddy HTTPS proxy)
11. **Vault-Sync Server (zero-knowledge encrypted vault sync):** `https://192.168.1.10:8787/v1/health` (TLS 1.3)
12. **Caddy HTTPS proxy (internal-CA reverse proxy gateway):** `18080`, `18085`, `18086`, `18089`, `18096`, `18384`, `19000`, `13001`
13. **Samba NAS (Windows network share):** `\\192.168.1.10\NextLoom-Downloads` (user: `homeuser`, password: `[server password]`)
14. **XRDP (Windows Remote Desktop, Linux Mint XFCE):** `192.168.1.10:3389` (user: `homeuser`, password: `[server password]`)
15. **Cockpit Web Console (Linux server and web terminal):** `https://192.168.1.10:9090` (user: `homeuser`, password: `[server password]`)

---
