# Getting started with NextLoom

This guide takes you from a fresh Linux server to a working panel, then shows the pages you will use most. It takes about 15 minutes.

> The screenshots come from a demo instance with sample data. Your host name, addresses, hardware and services will be different.

**Contents**

1. [Prepare the server](#1-prepare-the-server)
2. [Install the panel](#2-install-the-panel)
3. [Open the panel and trust its certificate](#3-open-the-panel-and-trust-its-certificate)
4. [Read the Overview](#4-read-the-overview)
5. [Manage your services](#5-manage-your-services)
6. [Install an app](#6-install-an-app)
7. [Work with files](#7-work-with-files)
8. [Get alerts when something stops](#8-get-alerts-when-something-stops)
9. [Check the security checklist](#9-check-the-security-checklist)
10. [Back up the server](#10-back-up-the-server)
11. [Update, troubleshoot or uninstall](#11-update-troubleshoot-or-uninstall)

## 1. Prepare the server

You need:

- A computer that stays on: an old laptop, a mini PC or a Raspberry Pi.
- A Debian-based Linux: Debian 12 or later, Ubuntu 22.04 or later, Linux Mint or Raspberry Pi OS.
- A normal user account that can use `sudo`, and SSH access to it.
- [Docker Engine](https://docs.docker.com/engine/install/). The panel uses it for HTTPS (Caddy), the Services page and the app catalog.

Find the server's local IP address; you will need it in step 3:

```bash
hostname -I
```

> **Tip:** give the server a fixed address, either in the server's network settings or with a DHCP reservation on your router. Otherwise the panel's address can change one day.

## 2. Install the panel

Connect to the server over SSH and run:

```bash
sudo apt install -y git
git clone https://github.com/furkanndev/NextLoom.git ~/nextloom/app
bash ~/nextloom/app/deploy/install.sh --sudo --caddy
```

The script:

1. installs Python's `aiohttp` package if it is missing,
2. configures the passwordless sudo the panel needs (`--sudo`),
3. creates the `nextloom` systemd service for your user,
4. asks you to choose the **panel password** (at least 10 characters; there is no default),
5. starts Caddy in Docker to serve the panel over HTTPS on port 18000 (`--caddy`),
6. if the UFW firewall is active, allows the panel port from your local network only.

At the end it prints the panel address. Running the script again later is safe; it keeps your password and settings.

## 3. Open the panel and trust its certificate

Open `https://<server-ip>:18000` in a browser on the same network.

Caddy creates its own certificate authority for your home network, so the first visit shows a security warning. To remove it for good, click **Getting a security warning? Download the certificate** on the login page and install the downloaded `ca.crt` as a trusted root certificate:

- **Windows:** double-click the file, choose **Install Certificate**, then **Place all certificates in the following store** and pick **Trusted Root Certification Authorities**.
- **macOS:** open the file in Keychain Access, double-click the certificate and set **When using this certificate** to **Always Trust**.
- **iPhone / iPad:** install the profile from Settings, then turn on full trust in **Settings > General > About > Certificate Trust Settings**.
- **Android:** **Settings > Security > Encryption & credentials > Install a certificate > CA certificate**.

Restart the browser, open the address again and log in with the panel password.

![Login page](screenshots/login.png)

> Five wrong passwords lock the login for five minutes. You can turn on two-factor login later in **Settings > Two-factor authentication**.

## 4. Read the Overview

The Overview is the server's dashboard. It refreshes every 5 seconds.

![Overview](screenshots/overview.png)

- **Alerts** at the top tell you when a disk is filling up, the server is hot, a monitor is down or a backup is missing. "Everything looks fine." means there is nothing to do.
- **Gauges** show CPU, memory, swap, every disk, temperature, disk wait, network traffic and uptime.
- **Charts** show the last hour. Hover for exact values; click a point to see the processes running at that moment.
- **Hardware** lists the machine, CPU, RAM modules and free slots, disks, graphics card and network adapters. If a gigabit adapter runs at 100 Mbps, it warns you: the cable is usually the cause.

Click a gauge for details. The window refreshes every 3 seconds while it is open.

| CPU | Memory | Temperature |
| :---: | :---: | :---: |
| ![CPU details](screenshots/cpu-details.png) | ![Memory details](screenshots/memory-details.png) | ![Temperatures and fans](screenshots/sensors.png) |
| Per-core load and clock, and the processes using the most CPU. | Used, cache and free memory, and the processes using the most RAM. | Every temperature sensor and fan speed. |

Need the full picture? **Open in Tasks** shows every process, grouped by the service or container it belongs to.

![Tasks](screenshots/tasks.png)

## 5. Manage your services

**Services** lists every Docker container on the server, including ones you started yourself.

![Services](screenshots/services.png)

- **Open** opens the service's web page over HTTPS.
- **Restart / Stop / Start** control the container; stopping a service others depend on (Caddy, AdGuard Home) asks you to confirm first.
- **Logs** and **Shell** help when something misbehaves.
- **Update image** pulls a newer version. **Check for updates** at the top looks for new versions without downloading anything.
- **Domain name** (under the settings icon) opens a service at a name such as `https://jellyfin.ev`. The **Local domains** card at the bottom names all services and apps at once and, if AdGuard Home is installed, adds the DNS records.
- **How to use** explains what the service is for and the first steps after installing it.

## 6. Install an app

**Apps** is a catalog of self-hosted apps that work well on a home server.

![Apps catalog](screenshots/apps.png)

1. Find an app by category or with the search box. Each card shows roughly how much memory it needs.
2. Press **Install**. The panel creates the app's folder, starts its containers and gives it an HTTPS address through Caddy.
3. When the card says it is running, press **Open**. On the **Services** page, **How to use** under the card's settings icon lists the first steps (for most apps: create the admin account right away).

Removing an app keeps its data unless you tick **Also permanently delete the app's data**.

## 7. Work with files

**Files** is a file manager for the server's storage.

![Files](screenshots/files.png)

- Drag files or folders onto the page to upload them; large uploads continue in a queue.
- Select items to move, copy, download as a zip or delete them.
- **Share** creates a link you can send to someone on your network.
- **Add disk** mounts an extra disk and can share it on the network through Samba.

## 8. Get alerts when something stops

**Uptime** checks the targets you choose every 30 seconds: a router (ping), a website (HTTP), a port (TCP) or name resolution (DNS).

![Uptime monitors](screenshots/uptime.png)

Press **Add monitor**, give it a name, pick a type and enter the target. A red bar means the target did not answer.

To get alerts on your phone, open **Settings > Alert thresholds and notifications**, set the limits for disk, temperature and memory, and choose a channel: [ntfy](https://ntfy.sh), Telegram or a webhook.

![Settings](screenshots/settings.png)

## 9. Check the security checklist

**Security** scans the server and shows what needs attention: firewall, SSH password and root login, passwordless sudo, fail2ban, failed logins and pending updates.

![Security checklist](screenshots/security.png)

Green items are fine. For the others, the page offers a button or the exact command to fix them (for example, opening a firewall rule to your home network only). Below the checklist you can manage firewall rules, SSH keys and fail2ban bans.

> With `--sudo`, the panel password can control the whole server. Keep the panel on your local network or reach it from outside through Tailscale; do not forward port 18000 on your router.

## 10. Back up the server

On **Backups**:

1. Press **Back up now** for the first backup. It stops the services that use a database for a moment so the copy is consistent, then checks the archive.
2. Tick **Back up automatically every night** and choose how many backups to keep.
3. Backups are stored on the server's own disk. **Download** important ones, or set up **Off-site / remote backup** for an encrypted copy on another machine.

**Contents / Restore** restores a single service; **Restore all** brings back everything. Photos and downloads are not included in backups; sync them with Syncthing or copy them elsewhere.

## 11. Update, troubleshoot or uninstall

**Update the panel:**

```bash
cd ~/nextloom/app && git pull
```

The panel restarts by itself when its code changes. Run `bash deploy/install.sh` again only if the update changed files under `deploy/`.

**Check that it is running:**

```bash
sudo systemctl status nextloom
journalctl -u nextloom -n 50 --no-pager
```

**Forgot the panel password?** On the server, run this and choose a new one:

```bash
python3 ~/nextloom/app/server/app.py set-password
```

**The page does not open:** check that you use `https://` and port 18000, that the server's IP has not changed (`hostname -I`) and that the Caddy container is running (`docker ps`).

**Uninstall:**

```bash
sudo systemctl disable --now nextloom
sudo rm /etc/systemd/system/nextloom.service /etc/sudoers.d/nextloom
sudo systemctl daemon-reload
```

Your data stays in `~/nextloom` and your containers keep running; remove them yourself if you no longer need them.

## Next steps

- Explore **Help** in the panel: every page has a plain-language guide and a technical one.
- Add more servers on the **Servers** page to switch between them.
- Read the [security policy](../SECURITY.md) and the [contributing guide](../CONTRIBUTING.md).

![Built-in help](screenshots/help.png)
