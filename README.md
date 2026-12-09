# NextLoom

A web panel for managing and monitoring a home Linux server from the browser or from a Windows desktop app. It is not tied to a single server: it installs on any Debian/Ubuntu-based machine (including Linux Mint and Raspberry Pi OS) with `deploy/install.sh`. Each server runs its own panel, and the **Servers** page and the desktop app let you switch between several servers.

![Overview](docs/screenshots/overview.png)

<p>
  <img src="docs/screenshots/uptime.png" width="49%" alt="Uptime monitors">
  <img src="docs/screenshots/security.png" width="49%" alt="Security checklist">
</p>

*Screenshots were taken on a throwaway demo instance; hostnames and addresses are placeholders.*

| Part | Where | Purpose |
| :--- | :--- | :--- |
| `server/` | Server, systemd service `nextloom` | API, authentication, metrics, Docker, terminal, VNC bridge, files, backups, security, network, alerts and notifications, updates, server list |
| `web/` | Served by the server | The UI (no build step; xterm.js and noVNC are bundled locally). Turkish and English |
| `desktop/shell.py` | Windows | Opens the UI in a window; multi-server profiles, Wake-on-LAN, RDP, network drive, certificate install |
| `dist/windows/NextLoom-<version>-build<N>.exe` | Windows | Compiled desktop app |
| `deploy/` | Server | Install script and templates (systemd, Caddy) |
| `stack/` | Reference | Example Docker stack of the server the panel was developed on |
| `tools/` | Windows | Optional helpers (SSH key pairing, Windows Wake-on-LAN repair) |

## Installation (on any server)

```bash
scp -r nextloom user@SERVER_IP:~
ssh user@SERVER_IP
bash ~/nextloom/deploy/install.sh --sudo --caddy
```

The script installs the dependency (`python3-aiohttp`), generates the systemd service for your user, asks for the panel password (at least 10 characters; there is no default password), sets up HTTPS with Caddy in Docker (`--caddy`) or appends a block to an existing Caddyfile (`--caddyfile PATH`), and, if UFW is active, opens the panel port to the local network only. **It never enables the firewall by itself.** Running it again is safe (password, watch list, backups and apps are preserved). `--sudo` configures the passwordless sudo the panel needs through a validated sudoers file.

On servers without Docker, Caddy, a desktop or apt, the related pages (Services, Apps, Remote Screen, Updates) are hidden from the menu automatically; the Services page lists **all** Docker containers on the server by itself.

Requirements: Python 3.10+ and aiohttp 3.8+ (tested on clean Debian 12 and Ubuntu 22.04 installs).

### From Windows, without typing commands (setup wizard)

The **Setup wizard** in the desktop app performs these steps over SSH: Connect, Update, Docker, Static IP, Panel, Restore, **Services**, Security, Check. If the computer has no Linux yet, start from the **Starting from scratch** guide in the menu.

The **Services** step only runs on an empty server and installs the base services you select: AdGuard Home, Samba (selected by default), Vaultwarden, Jellyfin, qBittorrent, Syncthing, Stremio, Uptime Kuma, Portainer, Open WebUI, Tailscale. Anything you skip can be added later with the **Install** button in the panel. If `~/nextloom/services/docker-compose.yml` was not created by the wizard (an existing setup, a restore from backup), the wizard touches nothing. Passwords travel over SSH input only and are stored on the server in `services/.env` (mode 0600). Vaultwarden is installed with sign-ups open so you can create your first account; after that, press **Close sign-ups** on its card. Firewall rules are added, but the firewall itself is enabled by the **Security** step.

## Features

- **Overview, Uptime, Network, System, Security, Activity:** metric charts, your own monitors (pausable), Wi-Fi/DNS health, start/stop/restart system services, SMART, open ports, battery status, event log.
- **Services:** automatically discovered containers; start/stop/restart, live logs, image updates for compose services, Docker disk cleanup.
- **Apps:** one-click install/removal of curated apps (HTTPS and firewall rules are automatic). Multi-container apps are supported too (the `custom` field in the catalog): **Immich** (phone photo/video backup; location and time metadata preserved) generates its database password on the server during install (`apps/immich/.env`, 0600), keeps photos under `~/ev-sunucusu/photos` (left untouched when you delete data) and keeps the existing password across "remove, then reinstall". The iPhone app needs to trust Caddy's internal CA: install `root.crt` on the phone and enable full trust under "Certificate Trust Settings".
- **Servers:** lists the panels of other servers and checks whether they are up (private/Tailscale addresses only; other panels' passwords are never stored).
- **Updates:** lists pending apt packages and installs them in the background. Every 12 hours (or via "Check for updates") the Services page checks whether containers have a newer version: no image is pulled, only the tag's digest is requested from the registry (Docker Hub, ghcr.io, lscr.io); a card with a new version shows "New version available" and the notification channel is told.
- **Automatic updates (Settings):** on the chosen day and time, once the server is idle, updates system packages and only the compose services you ticked that have a newer version, one by one (project name and files are read from container labels). The idle criterion is the same as for automatic restart; the two wait for each other (no restart while an update is running).
- **Terminal, Files, Remote Screen (x11vnc wizard), Backups.**
- **Settings:** appearance (theme, colour, density, animation, start page), language, power (immediate and scheduled), alert thresholds and notifications (ntfy, Telegram, webhook), passwords.
- **Help:** illustrated guides explaining every page in plain terms, plus technical guides. Turkish and English.

## Security

- The password is hashed with scrypt (`~/.nextloom/auth.json`, 0600). No password is stored in the repository.
- Session cookie: HttpOnly, Secure, SameSite=Strict, 12 hours. 5 failed login attempts lock the login for 5 minutes.
- Origin is checked on every state-changing request and WebSocket connection; stopping, updating, power and notification settings ask for the panel password again.
- Service/container names are validated against the server's real list on each request; system services use a fixed allow-list (SSH, Docker and the panel itself cannot be stopped).
- The terminal runs as the user who installed the panel; if passwordless sudo is granted with `--sudo`, your panel password is effectively the key to the server.

## Maintenance

```bash
sudo systemctl status nextloom
journalctl -u nextloom -n 50 --no-pager
```

To update: copy the new files to the server and run `bash deploy/install.sh`.

**Building the desktop app and the installer** (from the project folder):

```bash
python desktop/build.py
```

This first produces `dist/linux/nextloom-<version>.run` (server, web and deploy in a single file; on Ubuntu/Debian `bash nextloom-<version>.run` unpacks itself and installs, `--extract` only unpacks), then embeds that file into `dist/windows/NextLoom-<version>-build<N>.exe` (N increases on every build while the version stays the same). When no server is connected, the **Set up a new server** section on the app's start page saves the file and shows the `scp`/`ssh` steps, so even without the project folder the exe is a self-contained installation backup.

## Tests

```bash
python3 -m unittest discover -s tests
```

Tests that need `aiohttp` are skipped when it is not installed; run them on Linux (or WSL) with `python3-aiohttp` installed for the full suite.
