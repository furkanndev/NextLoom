# Example Docker stack

This folder shows the Docker Compose stack of a typical NextLoom home server. It is a **reference**: the panel does not depend on it, and new servers get their base services from the setup wizard (or from the panel's **Install** buttons) instead.

| File | Purpose |
| :--- | :--- |
| `docker-compose.yml` | The services below, with their volumes and ports. |
| `sunucu_kur.sh` | An optional bootstrap script for a fresh Debian/Ubuntu/Mint machine: base tools, passwordless sudo, Docker Engine and Compose, XRDP with XFCE, Cockpit, persistent Wake-on-LAN and "ignore lid close" for laptops. |

Before using the Compose file, replace the example address `192.168.1.10` with your server's address, and review the volumes and the Samba user. Keep passwords in a `.env` file next to the Compose file (it is ignored by Git).

## Services

Web interfaces listen on `127.0.0.1` only; Caddy publishes them over HTTPS on the ports below, using its internal certificate authority.

| Service | Purpose | Published at |
| :--- | :--- | :--- |
| AdGuard Home | Network-wide DNS ad and tracker blocking | `https://<server>:18080` (DNS on port 53) |
| Jellyfin | Media server for films, series and music | `https://<server>:18096` |
| qBittorrent | Download client with a web UI | `https://<server>:18085` (peers on 6881) |
| Vaultwarden | Bitwarden-compatible password manager | `https://<server>:18086` |
| Syncthing | File and photo sync between devices | `https://<server>:18384` (sync on 22000) |
| Uptime Kuma | Uptime monitoring with status pages | `https://<server>:13001` |
| Portainer | Docker management UI | `https://<server>:19000` |
| Open WebUI | Chat UI for local AI models (Ollama) | `https://<server>:18089` |
| Stremio server | Streaming engine for the Stremio apps | `https://<server>:8088` (host network) |
| Samba | Windows network share for the downloads folder | `\\<server>\<share>` (ports 139, 445; shares are defined in `samba/smb.conf`, the password comes from `SMB_PASSWORD` in `.env`) |
| Tailscale | VPN for secure access from outside the home | host network, no open ports |
| Caddy | HTTPS reverse proxy for everything above and the panel (`:18000`) | host network |

## Tips

- Docker publishes ports past UFW. Bind web UIs to `127.0.0.1` and let Caddy serve them, as this file does; only DNS, Samba, Syncthing and BitTorrent ports are published directly.
- After changing the file, apply it with `docker compose up -d` in this folder. The panel's **Services** page picks up the changes by itself.
- Back up the service folders with the panel's **Backups** page; it stops the services that use a database for a moment so the copy is consistent.
