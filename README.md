<p align="center">
  <img src="web/icon-192.png" width="88" alt="NextLoom logo">
</p>

<h1 align="center">NextLoom</h1>

<p align="center">
  A self-hosted control panel for your home Linux server.<br>
  Monitor it, run your apps, manage files and backups: all from the browser, no terminal needed for everyday tasks.
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776AB.svg">
  <img alt="Debian / Ubuntu" src="https://img.shields.io/badge/server-Debian%20%7C%20Ubuntu%20%7C%20Mint-A81D33.svg">
  <img alt="UI: English and Turkish" src="https://img.shields.io/badge/UI-English%20%7C%20Turkish-2ea44f.svg">
</p>

<p align="center">
  <a href="docs/getting-started.md"><b>Getting started</b></a> ·
  <a href="#features">Features</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="SECURITY.md">Security</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

![NextLoom overview page](docs/screenshots/overview.png)

<sub>All screenshots come from a demo instance with sample data; host names, addresses and hardware are placeholders.</sub>

## Why NextLoom?

An old laptop or a mini PC makes a great home server, but keeping it healthy usually means SSH sessions and a dozen separate web UIs. NextLoom puts the everyday work in one place:

- **One page to see everything:** live CPU, memory, disk, temperature and network charts, plus the machine's full hardware inventory.
- **Your apps, one click away:** start, stop, update and read the logs of every Docker container; install curated apps with HTTPS set up for you.
- **Safe by default:** the panel never opens itself to the internet, asks for your password again before risky actions, and shows a security checklist for the server.
- **Lightweight:** one Python process with a single dependency (`aiohttp`), no database, no build step for the UI.

## Features

| | |
| :--- | :--- |
| **Overview** | Live gauges and one-hour charts, alerts, a service summary and a hardware card (machine, BIOS, CPU, RAM modules and free slots, disks, GPU, network adapters and link speed). Click the CPU, Memory, Temperature or Disk gauge for a live detail window. |
| **Services** | Every Docker container on the server is discovered automatically: start, stop, restart, live logs, shell, image updates for Compose services, disk cleanup. |
| **Apps** | A catalog of 32 self-hosted apps (Immich, Paperless-ngx, Vikunja, Trilium, Navidrome, Actual Budget, FreshRSS…) installed with one click. HTTPS through Caddy and firewall rules are configured automatically. |
| **Files** | Browse, upload (drag and drop), download, move, preview and share files; mount extra disks and share them over Samba. |
| **Tasks** | A task manager grouped by service or container, with CPU, memory and disk I/O per process, and a "black box" history that explains past slowdowns. |
| **Uptime** | Ping, TCP, HTTP and DNS monitors checked every 30 seconds, with history bars and alerts. |
| **Security** | Firewall (UFW), SSH, sudo, fail2ban and update status in one checklist; manage firewall rules, SSH keys and bans. |
| **Backups** | Consistent nightly backups of service settings and data, encrypted off-site copies, incremental copies with history on a USB disk (restic), and restore of a single service or everything. |
| **System and network** | System services, SMART disk health, open ports, logs, scheduled tasks, Wi-Fi quality, DNS and Tailscale status. |
| **More** | Command palette (Ctrl+K) for pages and service actions, web terminal, remote screen (VNC), apt and container updates, automatic restarts when idle, power scheduling, alerts to ntfy, Telegram or a webhook, two-factor login, several servers in one place. |

A built-in **Help** section explains every page twice: in plain words for beginners and in technical detail.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/cpu-details.png" alt="CPU details window"><br><sub><b>CPU details:</b> per-core load and clock, and the processes using the most CPU.</sub></td>
    <td width="50%"><img src="docs/screenshots/services.png" alt="Services page"><br><sub><b>Services:</b> every container with its resources and controls.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/apps.png" alt="Apps catalog"><br><sub><b>Apps:</b> install self-hosted apps with HTTPS in one click.</sub></td>
    <td><img src="docs/screenshots/tasks.png" alt="Tasks page"><br><sub><b>Tasks:</b> processes grouped by the service they belong to.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/files.png" alt="Files page"><br><sub><b>Files:</b> a file manager for the server's storage.</sub></td>
    <td><img src="docs/screenshots/security.png" alt="Security checklist"><br><sub><b>Security:</b> the server's security status at a glance.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/uptime.png" alt="Uptime monitors"><br><sub><b>Uptime:</b> monitors with history and alerts.</sub></td>
    <td><img src="docs/screenshots/help.png" alt="Built-in help"><br><sub><b>Help:</b> illustrated guides for every page.</sub></td>
  </tr>
</table>

## Quick start

**You need:** a Debian-based server (Debian 12+, Ubuntu 22.04+, Linux Mint, Raspberry Pi OS) with SSH access, a normal user with `sudo`, and [Docker](https://docs.docker.com/engine/install/) for HTTPS, services and apps. Python 3.10+ and `aiohttp` are installed by the script if missing.

On the server:

```bash
sudo apt install -y git
git clone https://github.com/furkanndev/NextLoom.git ~/nextloom/app
bash ~/nextloom/app/deploy/install.sh --sudo --caddy
```

The script asks you to choose a panel password (at least 10 characters; there is no default password), installs the `nextloom` systemd service, starts Caddy for HTTPS and, if UFW is active, opens the panel port to your local network only. Then open **`https://<server-ip>:18000`** in your browser and log in.

The [Getting started guide](docs/getting-started.md) walks through every step with screenshots: installing, trusting the certificate, the first login and the first app.

<details>
<summary><b>Install options</b></summary>

| Option | What it does |
| :--- | :--- |
| `--sudo` | Configures the passwordless sudo the panel needs (service control, firewall, power, updates) through a validated sudoers file. |
| `--caddy` | Starts a `caddy` container that serves the panel over HTTPS on port 18000. |
| `--caddyfile PATH` | Adds the panel to an existing Caddyfile instead. |
| `HLP_PUBPORT`, `HLP_PORT` | Environment variables for the public HTTPS port (default 18000) and the internal port (default 8765, bound to 127.0.0.1). |

Running the script again is safe: your password, monitors, backups and apps are kept. It never enables the firewall by itself.

</details>

<details>
<summary><b>From Windows, with the setup wizard</b></summary>

The Windows desktop app (`python desktop/build.py` builds `NextLoom-<version>-build<N>.exe`) includes a setup wizard that does all of the above over SSH: connect, update, Docker, static IP, panel, restore from a backup, base services (Samba, AdGuard Home, Vaultwarden, Jellyfin and more), firewall and a final check. It also has a guide for installing Linux on an empty machine. If the server is not on your network yet, connect it to the PC with an Ethernet cable: the wizard shares the PC's internet over the cable, finds the server and moves it to Wi-Fi, so you don't type the Wi-Fi name or password on the server. The app keeps profiles for several servers and offers Wake-on-LAN, Remote Desktop and network drive shortcuts.

The wizard and the installer messages are currently in Turkish only; the panel itself is available in English and Turkish.

</details>

## Documentation

- [Getting started](docs/getting-started.md): installation, first login and a tour of the main pages, with screenshots.
- **In-app Help:** guides for every page, from the menu at the bottom left of the panel.
- [Security policy](SECURITY.md) and [contributing guide](CONTRIBUTING.md).
- [Example Docker stack](stack/README.md): the Compose file of a typical home server.
- [Developer notes](docs/README.md#developer-notes): design notes and implementation plans written during development (in Turkish).

## Security

- The panel password is hashed with scrypt and stored with mode 0600; nothing secret is kept in the repository.
- Sessions use HttpOnly, Secure, SameSite=Strict cookies and expire after 12 hours. Five failed logins lock the login for five minutes. Optional TOTP two-factor login.
- Every state-changing request and WebSocket checks the Origin. Sensitive actions (updates, power, firewall, backups and restores, notification settings, killing processes) ask for the panel password again; stopping a critical service asks for confirmation.
- Container and service names are checked against the server's real list on each request; system services use a fixed allow-list (SSH, Docker and the panel itself cannot be stopped).
- The terminal runs as the user who installed the panel. With `--sudo`, the panel password is effectively the key to the server: choose a strong one and keep the panel on your local network or behind Tailscale.

To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Project structure

| Path | Purpose |
| :--- | :--- |
| `server/` | The panel: aiohttp API, authentication, metrics, Docker, terminal, VNC bridge, files, backups, security, network, alerts, updates. Runs as the `nextloom` systemd service. |
| `web/` | The UI: plain JavaScript and CSS, no build step; xterm.js and noVNC are bundled. English and Turkish. |
| `desktop/` | The Windows desktop app and setup wizard (pywebview), and the installer builder. |
| `deploy/` | Install script, systemd and Caddy templates, and the helper scripts the wizard runs on the server. |
| `stack/` | An example Docker Compose stack for a home server. |
| `tools/` | Optional Windows helpers (SSH key pairing, Wake-on-LAN and Ethernet fixes). |
| `tests/` | Unit and API tests. |

## Development

```bash
# run the tests (API tests need aiohttp, so run them on Linux or WSL)
python3 -m unittest discover -s tests

# build the self-extracting server installer and the Windows app
python desktop/build.py
```

`desktop/build.py` first writes `dist/linux/nextloom-<version>.run` (server, web and deploy in one file: `bash nextloom-<version>.run` unpacks to `~/nextloom/app` and installs, `--extract` only unpacks), then embeds it in `dist/windows/NextLoom-<version>-build<N>.exe`.

To update a server installed from Git: `cd ~/nextloom/app && git pull`. The panel restarts by itself when its code changes; run `bash deploy/install.sh` again only if files under `deploy/` changed.

## Contributing

Bug reports, ideas and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## License

[MIT](LICENSE). App logos in `web/logos/` belong to their respective projects; see [web/logos/NOTICE.txt](web/logos/NOTICE.txt).
