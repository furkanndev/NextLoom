"use strict";
/* Teknik rehberlerin Ingilizce metinleri. Anahtar = rehber kimligi; tx = rehberdeki metin bloklarinin sirayla karsiliklari
   (kod bloklari atlanir ve oldugu gibi kalir; liste/adim bloklari dizi, 'svc' bloklari metin ya da {n, t}). */
const GUIDE_EN = {
  giris: { title: "What is NextLoom? (for beginners)", tags: "nextloom what is homelab beginner start basics", tx: [
    "NextLoom turns a computer at home into your own small 'cloud' and lets you manage it from a single panel (this is also called a 'homelab'): your files, password vault, movies, ad blocker and more live on a computer on your desk instead of a company's server. It is both educational and very good for your privacy.",
    "NextLoom layers: hardware at the bottom, the interfaces you see on top.",
    "What do you have right now?",
    ["Server: your always-on computer ({host}). Its screen can stay off; you manage it from the panel.", "Services: the apps running with Docker on your server (ad blocking, media, password vault, file sharing and so on). They are listed automatically on the Services page.", "This panel: one interface that manages, monitors and backs up all of it."],
    "Why is it useful?",
    ["Privacy: your data stays in your own home.", "Learning: networking, Linux and Docker skills are valuable at work too.", "Savings: it can replace many subscriptions (password manager, cloud storage, ad blocking).", "Control: you set everything up the way you like."],
    "Three rules to keep in mind",
    ["Make backups. Everything can break; without a backup the data is gone.", "Choose strong, different passwords and never expose the server directly to the internet (use Tailscale for remote access).", "Do not install many things at once. Add one app, see it working, then move on to the next."],
    "Next guides: Glossary, Roadmap (first 30 days), Networking basics, Docker and Linux basics."] },
  sozluk: { title: "Glossary: common terms", tags: "glossary terms docker container image volume compose dns dhcp vpn nas ssh tls proxy", tx: [
    "Terms you will hear often around servers and what they mean in this setup:",
    { n: "Server", t: "A computer that runs 24/7 and serves others. Your server: {host}." },
    { n: "IP address", t: "The address of a device on the network (e.g. {ip}). Home addresses are usually of the form 192.168.1.x." },
    { n: "Port", t: "A 'door number' on an IP. Each service listens on its own port (e.g. the panel on 18000, Samba on 445)." },
    { n: "DNS", t: "The name-to-IP translator. When you type google.com it finds its IP. AdGuard does this job while also blocking ads." },
    { n: "DHCP", t: "The router handing out IP addresses to devices automatically. To always give the server the same IP, make an 'IP reservation' on the router." },
    { n: "Router / gateway", t: "The device that connects the devices at home to the internet (192.168.1.1)." },
    { n: "Docker", t: "A tool that runs apps in isolated boxes called 'containers'. No install clutter and removing is easy." },
    { n: "Image", t: "The ready-made package of an app. It is downloaded and a container is created from it." },
    { n: "Container", t: "A running instance of an app. It can be stopped, deleted and recreated." },
    { n: "Volume / bind mount", t: "A folder on the server's disk that keeps a container's data. The data stays even if the container is deleted." },
    { n: "Docker Compose", t: "A way to define several containers in a single file (docker-compose.yml)." },
    { n: "Reverse proxy", t: "A gate that forwards incoming requests to the right service. Caddy does this and provides HTTPS." },
    { n: "HTTPS / TLS / certificate", t: "The security layer that encrypts the connection. Because we use our own certificate authority, you must make each device trust it once." },
    { n: "NAS", t: "Storage that shares files over the network. With Samba it shows up as a drive in Windows." },
    { n: "SMB / Samba", t: "Windows' file sharing protocol." },
    { n: "SSH", t: "An encrypted terminal connection to the server. With a key pair you log in without a password and more securely." },
    { n: "VPN / Tailscale", t: "Joins your devices into a private network over the internet; you reach the server from outside your home." },
    { n: "Firewall (UFW)", t: "A filter that decides who can reach which ports." },
    { n: "Wake-on-LAN (WoL)", t: "Waking a switched-off computer with a special packet sent over the network." },
    { n: "Wi-Fi DFS", t: "On 5 GHz the router changes channel when radar is nearby; it causes short disconnects." },
    { n: "Backup", t: "A separate copy of your data. 3-2-1: 3 copies, 2 media, 1 of them off-site." },
    { n: "Swap", t: "Using the disk like memory when memory is full. It is slow; heavy use means you are short of memory." },
    { n: "systemd", t: "The Linux system that starts and watches services. It is managed with the 'systemctl' command." }] },
  "yol-haritasi": { title: "Roadmap: the first 30 days", tags: "roadmap plan start first week tasks list", tx: [
    "Do not try to do everything at once. This four-week plan helps you build a safe, solid base.",
    "A four-week roadmap.",
    "Week 1: basics and security",
    ["Take the first backup from the panel's Backups page, download it and copy it to another disk.", "On the Settings page make the panel, server and Samba passwords different from each other.", "Review the checklist on the Security page and apply the pending updates.", "Create your Vaultwarden account and start moving all your passwords there."],
    "Week 2: network",
    ["Fix the server's IP on the router (DHCP reservation).", "Pin the 5 GHz channel on the router to 36-48 (for the DFS warning on the Network page).", "Configure AdGuard Home with the recommended settings and try the DNS on one device.", "Add your important services to the Uptime page."],
    "Week 3: apps",
    ["Install an app from the Apps page (e.g. IT-Tools or OpenSpeedTest).", "Install the certificate on your phone and open the panel from the phone.", "Enable Tailscale and try access from outside your home."],
    "Week 4: resilience",
    ["Turn on the nightly backup.", "Extract a backup to a temporary folder and try restoring (see the Backup guide).", "Review the Activity page; check for any login you do not recognize.", "Add the maintenance calendar to your own calendar."] ] },
  baslarken: { title: "Getting started and overall architecture", tags: "architecture what is purpose caddy", tx: [
    "NextLoom is a web panel written to manage and visually monitor the server at home from one place. On Windows you open the same interface as a desktop app, on your phone in the browser.",
    "The panel runs on the server; Caddy exposes it over HTTPS. The Windows app shows the same page in a window.",
    "Pages in the menu",
    ["Overview: CPU, memory, disk, temperature, network charts and alerts.", "Network: router latency, Wi-Fi quality, disconnect events, DNS, Tailscale.", "System: start/stop system services, disk health, open ports, battery.", "Security: firewall, SSH settings, updates, open ports.", "Activity: a record of who did what in the panel.", "Services: start/stop/update every Docker service, logs, Docker disk cleanup.", "Servers: lists the panels of several servers and shows whether they are up.", "Updates: see and install pending system updates.", "Terminal: the server shell in the browser.", "Remote Screen: the desktop on the server's monitor.", "Files: manage the downloads folder.", "Backups: configuration and data backups.", "Settings: appearance, language, power, notifications, passwords and sessions."],
    "The panel is reachable only from your home network. For access from outside your home see the 'Tailscale' guide."] },
  kurulum: { title: "Installing the panel from scratch", tags: "install setup systemd aiohttp password caddy ufw", tx: [
    "The panel needs just one dependency: Python's aiohttp library. The steps below install the panel on a new server. The files are in the nextloom directory of the project.",
    "You will see this login screen when the installation finishes.",
    ["Copy the files to the server: put the server, web and deploy folders under ~/nextloom on the server (with scp).", "Run the install script (it installs aiohttp with apt and adds the systemd service). Use --sudo for the passwordless-sudo setting and --caddy to also set up HTTPS in Docker.", "Set the panel password. There is no default password; enter at least 10 characters.", "Start the service and enable it at boot (the script does this).", "Add the panel's block to the Caddy config and restart Caddy (the script generates the block; with an existing Caddy use --caddyfile PATH).", "In the firewall allow port 18000 only from your home network (the script does this when UFW is active)."],
    "The Caddy block is generated by install.sh (deploy/Caddyfile.snippet); if you already have a Caddy, append it to the end of the Caddyfile by hand. If Caddy's admin interface is off we restart the container instead of reloading.",
    "While Caddy restarts, all web interfaces are unreachable for a few seconds. The panel service itself is not affected."] },
  sertifika: { title: "Certificate trust (Windows, Android, iPhone)", tags: "certificate https not private warning ca root", tx: [
    "Caddy generates its own certificate authority (CA) for the home network. If your device does not trust this authority the browser shows a 'Your connection is not private' warning. Instead of clicking through the warning, adding the root certificate to the device once is safer.",
    "Windows shows a confirmation dialog like this when adding the certificate.",
    "Windows",
    ["If the desktop app says 'Certificate not trusted', press the 'Install certificate' button; the certificate is fetched over SSH.", "Click Yes in the Windows confirmation dialog.", "The app retries automatically."],
    "If you prefer to install it by hand, copy root.crt from the server to the computer and add it to the current user's store:",
    "Android",
    ["Transfer root.crt to the phone (cable, e-mail or download from the Files tab).", "Follow Settings > Security > Encryption and credentials > Install a certificate > CA certificate.", "Pick the file and confirm the warning."],
    "iPhone / iPad",
    ["Download root.crt with Safari or send it by AirDrop.", "Install the profile under Settings > General > VPN & Device Management.", "Enable the certificate under Settings > General > About > Certificate Trust Settings."],
    "The root certificate's private key stays on the server. Install the certificate only on your own devices; never trust a CA that comes from someone else."] },
  masaustu: { title: "Windows desktop app", tags: "exe window wol wake offline config servers", tx: [
    "NextLoom.exe opens the panel page in its own window and does three things specific to this computer: launching Remote Desktop (mstsc), mapping a network drive and waking the server with Wake-on-LAN. These buttons appear only in the app, in the 'This computer' section under the side menu.",
    ["If the server is off the app shows an offline page; press 'Wake' and wait, the panel opens by itself.", "When mapping the network drive the password is typed only into the command window that opens; it is not saved anywhere.", "The server list (IP, MAC, drive letter) is in %APPDATA%\\NextLoom\\config.json; from the app's start screen you can add new servers and switch between them."],
    "Wake-on-LAN works only while the server's Ethernet card is connected to the computer/router. A USB Wi-Fi adapter cannot wake a switched-off server.",
    "Rebuilding"] },
  "uzak-ekran": { title: "Remote screen (x11vnc) setup", tags: "vnc x11vnc monitor screen auto login lightdm", tx: [
    "The Remote Screen tab shows the desktop you see on the server's physical monitor. For this, x11vnc runs on the server; the panel connects to it locally (127.0.0.1:5900) and no new port is opened to the outside.",
    "Easy way: the 'Setup / repair' button on the Remote Screen page installs x11vnc, sets the password (or lets you choose no-password mode), starts the service and turns on auto-login if you wish. The manual setup below is for information only.",
    "The browser connects to the panel, and the panel connects to x11vnc inside the server.",
    ["Install x11vnc.", "Set the VNC password (separate from the panel password; at most 8 characters count).", "Create and start the systemd service.", "Enable auto-login so that a desktop session is open on the monitor."],
    "The service file /etc/systemd/system/x11vnc.service:",
    "Auto-login (/etc/lightdm/lightdm.conf.d/50-autologin.conf), with your own username:",
    "If it lags, keep heavy apps (web-based interfaces) closed in the monitor's session. When RAM is full, swap use also lowers smoothness; watch it on the Overview page.",
    "With auto-login, anyone with physical access to the server sees the desktop without a password.",
    "Turning the graphical interface on and off",
    "If you do not always need the desktop, the 'Turn off graphical interface' button on the Remote Screen page stops XFCE and the display manager (lightdm); memory and CPU are freed and the server runs terminal-only. The choice persists: after a restart the server starts the way you chose. SSH, Terminal, Docker services and RDP are not affected. Press 'Turn on graphical interface' when you need it again."] },
  rdp: { title: "Remote Desktop (RDP) and keyboard", tags: "rdp xrdp mstsc keyboard turkish q", tx: [
    "RDP (xrdp) opens a separate virtual desktop on the server for each connection. It is different from the session on the monitor; use the Remote Screen tab to see the one on the monitor.",
    ["Open 'Remote Desktop Connection' (mstsc) in Windows or press the 'Remote Desktop (RDP)' button in the app.", "Type {ip} in the Computer field.", "Log in with your server username and password."],
    "If the keyboard types wrong",
    "If special characters come out wrong in the password box, running things with 'sudo' in the terminal (if configured passwordless) avoids needing the window password."] },
  samba: { title: "Mapping a network drive (Samba)", tags: "samba nas drive net use t: network drive smb", tx: [
    "Samba shows the server's downloads folder in Windows as a drive letter (e.g. T:). The share name is NextLoom-Downloads, with a path of the form \\\\{ip}\\NextLoom-Downloads.",
    "Once mapped, the drive appears under 'This PC'.",
    ["Press 'Map network drive' in the app's side menu.", "Type the Samba password in the command window that opens.", "Open the T: drive in File Explorer."],
    "Connecting on a Mac (macOS)",
    ["In Finder open Go > Connect to Server (Cmd+K).", "Type smb://{ip}/NextLoom-Downloads in the address box and press Connect. You do not need to type a port; SMB uses port 445 by itself.", "Enter the Samba user name and password; tick 'Remember this password in my keychain' to keep it.", "To connect automatically at every login, drag the mounted drive into System Settings > General > Login Items."],
    "iPhone, iPad and Linux",
    ["iPhone/iPad: in the Files app use the ... menu > Connect to Server and enter smb://{ip}/NextLoom-Downloads.", "Linux (file manager): Other Locations > type smb://{ip}/NextLoom-Downloads in Connect to Server.", "If it will not connect, check that the port is open from a Mac/Linux terminal with nc -vz {ip} 445."],
    "If you cannot connect",
    ["Always map the drive with the LAN address ({ip}). A direct-cable address (169.254.x.x) becomes unreachable when the cable is removed and the drive freezes.", "Clean up old sessions with the net use * /delete /y command and map again.", "Make sure Samba is running on the Services page.", "If you changed the password on the Settings page, map the drive again with the new password.", "The security settings are strict (SMB3, encryption required). Very old devices (old TV/phone apps) may not be able to connect."]] },
  adguard: { title: "AdGuard Home setup and rolling it out to the network", tags: "adguard dns ad blocking router quad9 cloudflare", tx: [
    "AdGuard Home filters the DNS queries of every device on the network and blocks ads and trackers. The admin interface is at https://{ip}:18080.",
    "Devices ask AdGuard for DNS; clean ones are resolved with encrypted DNS.",
    "First setup",
    ["On first start the setup wizard opens only on the server (127.0.0.1:3000). Reach it from your computer with an SSH tunnel.", "Go to http://localhost:3000 in the browser and set an admin username and password.", "In the wizard leave the web interface port at 80 and the DNS port at 53."],
    "Recommended settings",
    ["DNS settings > Upstream servers: https://dns.quad9.net/dns-query and https://dns.cloudflare.com/dns-query; mode 'Parallel requests'.", "Fallback DNS: 9.9.9.9 and 1.1.1.1.", "Rate limit: 0 (off). If the router appears as a single IP, limiting would slow your internet.", "Client access: only your home subnet and Tailscale (100.64.0.0/10).", "Cache: 64 MB with 'optimistic caching' on.", "Filters: AdGuard DNS filter plus one more (HaGeZi Pro or OISD). Too many lists slow it down.", "Query log 7-30 days (reduces disk writes)."],
    "Rolling it out to the whole network",
    ["In the router's DHCP/DNS settings enter {ip} as the primary DNS (some operator routers do not allow this).", "If it does not allow it, set the DNS by hand to {ip} in each device's Wi-Fi settings.", "Test: the command nslookup doubleclick.net {ip} shows it is blocked."],
    "If the server shuts down, name resolution stops on every device that depends on it. Adding 1.1.1.1 to the router as a second DNS prevents that, but then ad blocking is sometimes bypassed. First make sure the server's Wi-Fi/cable is stable."] },
  tailscale: { title: "Access from outside your home with Tailscale", tags: "tailscale vpn remote outside access wireguard", tx: [
    "Tailscale joins your devices into an encrypted private network. Without opening any port on the router you can reach your panel from your phone or from another city.",
    "Devices connect to the server through the Tailscale network.",
    ["Start Tailscale on the Services page.", "Get the login link: open the https://login.tailscale.com/a/... address in the output of 'docker logs tailscale' on the server and confirm with your account.", "Install the Tailscale app on your phone/computer and sign in with the same account.", "See the Tailscale status and the server's 100.x.y.z address on the Network page.", "To reach the panel make Caddy answer on that address too (see below)."],
    "Caddy currently answers only on {ip}. Add the Tailscale address to the panel block (extend the first line with a comma in the Caddyfile) and restart Caddy:",
    "In the firewall, port 18000 is already allowed from the 100.64.0.0/10 source.",
    "Until you do this step there is no access from outside your home."] },
  docker: { title: "Docker basics and common commands", tags: "docker compose container image command logs ps restart prune volume", tx: [
    "The panel manages Docker for you, but knowing a few commands in the terminal makes your work easier. You can run the commands on the panel's Terminal page.",
    "Seeing the state", "Managing", "With Compose (in the compose folder)", "Cleaning up",
    "Avoid commands that delete everything, such as 'docker system prune -a --volumes'; your data can be lost. The cleanup buttons on the panel's Services page are the safe options.",
    "How do you update?",
    "Updating an app in Docker means downloading the image again and recreating the container; your data is kept because it lives in a volume. The Services page also has an 'Update image' button for compose-managed services. Take a backup before updating an important app (especially Vaultwarden)."] },
  linux: { title: "Linux terminal basics", tags: "linux terminal command cd ls nano systemctl journalctl df free apt sudo", tx: [
    "The terminal looks scary but most everyday work is a few commands. The panel's Terminal page opens directly on the server.",
    "Moving around and files", "System state", "Services (systemd)", "Packages", "Golden rules",
    ["sudo runs with administrator rights; do not run a command with sudo that you do not understand.", "rm -rf is the delete command and there is no way back; check the path twice.", "If you think you might break something, take a backup first.", "The Tab key completes and the up arrow brings back the previous command."]] },
  katalog: { title: "App Catalog and ideas for new apps", tags: "catalog app install remove memos navidrome freshrss home assistant nextcloud immich", tx: [
    "The Apps page installs carefully chosen, safe and light apps with one click. Each app runs in its own folder (~/ev-sunucusu/apps/<name> or the panel's configured apps folder), is reachable only from inside the server and is opened over HTTPS through Caddy.",
    ["Look at the card on the Apps page: it shows a description and the estimated memory need.", "Press 'Install' and enter your panel password. While the image downloads the card shows 'working'.", "When the install ends an 'Open' button appears. In most apps the first person to open it becomes the admin; create your account right away.", "To remove it use 'Remove'; it asks whether you also want to delete the data."],
    "During installation Caddy restarts for a few seconds; your connection to the panel drops for a moment and comes back.",
    "About memory",
    "Your server's memory is limited and part of it is already in use. If the total memory of the open apps exceeds the free memory the system moves to swap (the disk) and everything slows down. Watch the memory and swap bars on Overview; stop the services you do not use on the Services page.",
    "Heavier apps (deliberately not in the catalog)",
    ["Home Assistant: smart home automation (~400 MB). Needs access to the device network and a reverse-proxy setup.", "Nextcloud: your own Google Drive (~500 MB+, needs a database).", "Immich: photo backup (a Google Photos alternative, 2 GB+ memory). Heavy for a small server.", "Paperless-ngx: document archive and OCR (~800 MB, needs a database).", "Gitea: your own Git server (~150 MB).", "Grafana + Prometheus: detailed charts (~500 MB). The panel's monitoring pages cover most needs."],
    "For these, first think about a hardware upgrade (more RAM and an SSD). If you like, adding a new app to the catalog only needs one more entry in the CATALOG list in server/catalog.py.",
    "Security",
    ["Every app is installed reachable only from your home network.", "Apps that ask for no account (IT-Tools, Excalidraw) store no data.", "Do not install an image you do not trust; use only official/well-known images."]] },
  izleme: { title: "Uptime, alerts and the System page", tags: "monitoring uptime alert system smart disk health process", tx: [
    "The Uptime page tries the targets you chose every 30 seconds and shows the history with colored bars (green: answered, red: did not). If a target does not answer, an alert appears on Overview.",
    "What should you monitor?",
    ["Router (ping): is your network up?", "Internet (1.1.1.1 ping): is there internet?", "DNS lookup: is AdGuard/DNS healthy?", "Important services (HTTP): the addresses of Jellyfin, Vaultwarden.", "Samba (TCP {ip}:445): is the network share up?"],
    "System page",
    ["System services: SSH, RDP, Cockpit, Docker, screen sharing and the panel; start, stop or restart with one click (SSH, Docker and the panel can only be restarted).", "Top resource users: finds the culprit when the server slows down.", "Disks and SMART: a mechanical disk gives a sign before it dies. If 'reallocated sectors' keep growing, back up immediately.", "Failed services: if there is a red warning look at the reason with 'journalctl -u service-name'."],
    "SMART needs the smartmontools package; the button on the System page types the install command into the terminal."] },
  yedekleme: { title: "Backup and restore", tags: "backup restore tar vaultwarden", tx: [
    "The Backups page gathers the critical configurations and data (Vaultwarden, AdGuard, Caddy certificates, the compose file, Samba, .env) into a single compressed archive. If you like it is taken automatically every night; the last N backups are kept.",
    "The backup is kept on the server; download important backups to another place regularly.",
    "Making a backup",
    ["Press 'Back up now' on the Backups page (it runs in the background at low priority).", "When it finishes it shows in the list. You are asked for the panel password to download it.", "Copy the downloaded file to an external disk or an encrypted cloud."],
    "The 3-2-1 rule: 3 copies of your data, on 2 different media, 1 of them away from home.",
    "Restoring",
    "Restoring is deliberately not done from the panel; to prevent overwriting by mistake it is done by hand in the terminal:",
    ["Stop the services that will be affected (e.g. docker stop vaultwarden).", "Copy the archive to the server and look at its contents.", "Extract the files into place.", "Start the services and check."],
    "The archive contains Caddy's certificate keys and the Samba password (.env). Do not put the downloaded file anywhere public."] },
  guvenlik: { title: "Security recommendations", tags: "security ssh key fail2ban updates ufw sudo", tx: [
    "The Security page shows the state of the server as a checklist. Recommendations in order of priority:",
    ["Choose the panel, Samba and server passwords different from each other and long; change them on the Settings page.", "Apply security updates regularly (the Updates page can do it).", "Turn off password login in SSH and use only keys (after making sure your key works).", "Leave only firewall rules that are open to the home network.", "Keep unused services off (Services page).", "For sessions you do not know use Settings > Close other sessions."],
    "Turning off SSH password login",
    "First verify in another window that key login works; otherwise you can lock yourself out.",
    "Passwordless sudo",
    "If the server user's sudo does not ask for a password, anyone who reaches the panel's terminal is root. It is convenient but it is a risk; keep your panel password strong. To remove it delete the NOPASSWD line in the sudoers file (with visudo)."] },
  hesap: { title: "Account management: password and username", tags: "username password change usermod account", tx: [
    "Three passwords can be changed on the Settings page: the panel password, the server user's password (SSH/RDP/Cockpit) and the Samba password. Each asks you to confirm with your panel password.",
    ["When the panel password changes all other sessions are closed.", "The server password is changed with 'chpasswd'; the password is not visible on the command line.", "The Samba password is written to the .env file and Samba is recreated; map the drive again in Windows."],
    "Why can the username not be changed from the panel?",
    "The server username is fixed in many places: the panel's systemd service, auto-login, Docker file paths, the Samba user and the desktop app's SSH setting. Renaming a running user (usermod) fails because the panel runs as that user.",
    "The safe way: create a new admin account",
    ["Create a new user on the server and add it to the needed groups.", "Copy your SSH key to the new user and verify login.", "Move the services' paths (the compose folder) and the panel service to the new user.", "Remove the old user's sudo rights."],
    "This affects the server; do it with physical access (keyboard and monitor) or a second root session and take a backup first."] },
  sorun: { title: "Troubleshooting", tags: "problem error 502 samba wi-fi disconnect lag password not accepted not opening", tx: [
    "Panel does not open",
    ["If you see 502 in the browser the panel service is off: sudo systemctl status nextloom", "If the page does not open at all check Caddy: docker ps and docker logs caddy.", "For a certificate warning see the Certificate guide."],
    "Cannot reach the network drive (Samba)",
    ["Is Samba running on the Services page? If it is off, start it.", "If the drive is mapped to the cable address (169.254...) remove it and map it again with the LAN address.", "After the server restarts verify on Services that Samba came up by itself."],
    "Wi-Fi disconnects often",
    "DFS channels change when radar is detected and the connection drops briefly.",
    ["Look at the beacon loss and disconnect counts on the Network page.", "Pin the 5 GHz channel on the router to 36-48.", "If possible connect the server to the router with Ethernet.", "USB Wi-Fi adapters are sensitive; if the signal is weaker than -70 dBm, move the adapter closer to the router."],
    "Remote screen lags",
    ["Close heavy apps in the monitor's session.", "Check RAM and swap on Overview; stop unused services.", "Working in an RDP session is usually smoother."],
    "My password is not accepted",
    ["After 5 wrong attempts at the panel login you must wait 5 minutes.", "If you do not know the server password, reset it with physical access or another admin account.", "If the window password is refused but sudo works in the terminal, check the keyboard layout (RDP guide)."],
    "Disk is filling up",
    ["On the Services page look at Docker disk usage and clean the cache/images.", "The Stremio cache and the downloads folder are the biggest consumers.", "Delete old files from the Files page."],
    "Server does not turn on",
    ["Press 'Wake' in the desktop app (the server must be on Ethernet).", "Check the power and the plug; do not leave a laptop server running on battery."],
    "Remote screen will not connect",
    ["Look at the colored status card on the Remote Screen page: is the service running, is the port ready, is a session open on the monitor?", "If it says 'No session on the monitor' press 'Turn on auto-login' and restart the server.", "If it says 'VNC password not accepted' set a new 1-8 character password with the wizard (do not use Turkish letters or spaces) or choose the no-password mode."],
    "Forgot the panel password",
    ["Connect to the server over SSH and run: python3 ~/nextloom/server/app.py set-password."] ] },
  servisler: { title: "Service guide: what each app does", tags: "service adguard jellyfin qbittorrent syncthing vaultwarden portainer uptime stremio", tx: [
    "On the Services page, the 'Open' button on each card takes you to the app's own interface. Keeping unused services off saves RAM. Containers that are not in this list are shown too, with their image name.",
    "Network-wide ad and tracker blocking (DNS).",
    "HTTPS reverse proxy for all web interfaces. If you stop it, everything including the panel goes down.",
    "Windows network share (NAS): shows the downloads folder as a drive.", "Media streaming engine.",
    "Personal media server: streams your movie, series and music library.", "24/7 download center.",
    "Local AI chat interface (with Ollama). It uses a lot of RAM.", "Bitwarden-compatible password vault. Sign-up is disabled.",
    "Vault sync API.", "Automatic file sync between devices. Do not forget to put a password on its interface.",
    "Visual Docker management.", "Service and internet outage monitoring.", "Secure access from outside your home (VPN)."] },
  kurtarma: { title: "Disaster recovery: if the server breaks", tags: "disaster recovery disk broke reinstall restore sunucu_kur", tx: [
    "Be prepared so that you can bring your data back even if the disk breaks or the operating system will not start.",
    "Recovery flow: fresh install + extracting the backup.",
    "Prepare in advance",
    ["Take regular backups and keep at least one off-site.", "Keep a Linux Mint installation USB ready.", "Keep a copy of the project folder's example stack (stack/sunucu_kur.sh) and the nextloom files in a safe place.", "Note down the router settings and the server's MAC address."],
    "If it breaks",
    ["Install Linux Mint on a new disk and use the same username.", "Run the setup script (installs Docker, SSH, RDP, Cockpit and so on).", "Copy the panel's files and install it (the 'Installing the panel from scratch' guide).", "Copy the backup archive to the server and extract it completely: sudo tar -xzf backup.tar.gz -C /", "Start the services: cd ~/ev-sunucusu && docker compose up -d", "Because the password vault and the Caddy certificates come back, your devices do not have to install the certificate again."],
    "The backup holds Caddy certificate keys and passwords. Put backup files on an encrypted disk or an encrypted cloud."] },
  "ag-temelleri": { title: "Networking basics: IP, port, DNS and DHCP", tags: "networking basics ip port dns dhcp router fixed ip reservation subnet", tx: [
    "A typical home network: the router hands out addresses to everyone, the server serves on certain ports.",
    "To connect to a device you need two things: an address (IP) and a door (port). When you type https://{ip}:18000 into the browser, {ip} is the server's address and 18000 is the panel's door.",
    "Why must the server's IP be fixed?",
    "The router can normally give devices a different IP each time they start. If the server's IP changes, this panel, the Samba drive and the DNS settings break. The fix: on the router's admin page define a fixed IP for the server's MAC address (a DHCP reservation).",
    "What is a subnet?",
    "192.168.1.0/24 covers the addresses from 192.168.1.1 to 192.168.1.254; it means 'your home network'. Firewall rules say 'only from 192.168.1.0/24' and cut off access from outside.",
    "Private addresses",
    ["192.168.x.x, 10.x.x.x, 172.16-31.x.x: valid only inside the home network, they never reach the internet.", "169.254.x.x: the temporary address devices give themselves when no DHCP is found or on a direct cable link. Do not use it for lasting work.", "100.64.x.x: the address range of Tailscale devices."],
    "What to check first in network problems",
    ["Router latency and packet loss on the Network page.", "The Router, Internet and DNS monitors on the Uptime page.", "If the Wi-Fi signal is weaker than -70 dBm move the device closer to the router or switch to a cable."] ] },
  bakim: { title: "Maintenance calendar (checklist)", tags: "maintenance calendar weekly monthly check list routine", tx: [
    "Small regular maintenance prevents big failures. You can add the list below to your calendar.",
    "Weekly (5 minutes)",
    ["Overview: any alerts? Are disk, memory and temperature normal?", "Uptime: any red bar?", "Activity page: any login you do not recognize?"],
    "Monthly (20 minutes)",
    ["Updates/Security page: apply the updates, restart if needed.", "Backups: is the last backup recent? Download a copy to an external disk/cloud.", "Services: Docker disk cleanup; delete unused images.", "System: look at the SMART results."],
    "Every three months",
    ["Extract a backup to a temporary folder and try restoring (does your backup really work?).", "Review your passwords; change them if you suspect a leak.", "Update the Docker images (back up first)."],
    "Once a year",
    ["Clean the server inside (dust) and check the fan and temperature.", "Is a hardware upgrade needed? (SSD, RAM)", "Remove apps and accounts you do not use."] ] },
  donanim: { title: "Hardware, power and resilience", tags: "hardware power ups battery ssd ram temperature laptop lid wol upgrade", tx: [
    "If your server is a laptop (or an old PC) this brings surprising advantages and a few traps.",
    "Advantages",
    ["Low power use (staying on 24/7 is cheap).", "The built-in battery works like a kind of UPS during short power cuts.", "The screen and keyboard are right there; you can intervene directly if there is a problem."],
    "Things to watch",
    ["Heat: dust and a hot room shorten its life. The panel warns when the temperature is above 75 C.", "Battery: a battery that always stays charged can swell. Use the battery protection mode (charge limit) if possible.", "Mechanical disk (HDD): slow and sensitive to shock. Moving to an SSD makes the server much smoother; it is the most effective upgrade.", "Memory: limited. Going up to 16 GB means more apps.", "Wi-Fi: a USB adapter is unstable. If possible connect to the router with Ethernet.", "Wake-on-LAN works only with Ethernet."],
    "Power cuts",
    "Sudden shutdowns can corrupt the file system and databases. A small UPS (uninterruptible power supply) is one of the best investments. Not sleeping while the lid is closed is set in the system settings (lid switch ignore)."] },
};

/* Ingilizce modda rehber metinlerini uygula; blok sayisi uyusmazsa rehber oldugu gibi (Turkce) kalir. */
function applyGuideEN() {
  if (LANG !== "en") return;
  for (const g of GUIDES) {
    const o = GUIDE_EN[g.id];
    if (!o) continue;
    const need = g.blocks.filter((b) => ["p", "h", "note", "warn", "img", "ul", "steps", "svc"].includes(b.t));
    if (need.length !== o.tx.length) { console.warn("help_en: blok sayisi uyusmuyor:", g.id, need.length, o.tx.length); continue; }
    let i = 0;
    g.title = o.title; g.tags += " " + (o.tags || "");
    for (const b of g.blocks) {
      if (!["p", "h", "note", "warn", "img", "ul", "steps", "svc"].includes(b.t)) continue;
      const v = o.tx[i++];
      if (b.t === "ul" || b.t === "steps") b.items = v;
      else if (b.t === "img") b.cap = v;
      else if (b.t === "svc") { if (typeof v === "object") { b.name = v.n; b.text = v.t; } else b.text = v; }
      else b.text = v;
    }
  }
}
applyGuideEN();
