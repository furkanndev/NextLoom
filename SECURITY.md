# Security policy

NextLoom controls a whole server, so security reports are taken seriously.

## Supported versions

Only the latest code on the `main` branch receives security fixes.

## Reporting a vulnerability

Please **do not open a public issue** for a security problem.

Use GitHub's private reporting instead: open the repository's **Security** tab and choose **Report a vulnerability**. If that button is not available, open an issue that says only that you have a security report and would like a private contact, without any details.

Please include:

- what an attacker can do and under which conditions (for example: on the local network, logged in or not),
- the steps or a minimal proof of concept to reproduce it,
- the NextLoom version (shown at the bottom of the panel's menu) and the server's distribution.

Reports are reviewed as soon as possible. When a fix is released, you are credited for the report if you wish.

## Scope and design notes

The panel is designed for a home network:

- It listens on `127.0.0.1` and is published over HTTPS by Caddy; the install script opens the port to the local network only, and never to the internet.
- Installing with `--sudo` gives the panel passwordless sudo, so the panel password protects the whole server. Treat it like the server's root password.
- Exposing the panel directly to the internet (port forwarding) is not a supported setup. Use a VPN such as Tailscale for remote access.

Reports about the default passwordless sudo on its own, or about attacks that require the panel password, are out of scope unless they bypass a protection described in the README's Security section.
