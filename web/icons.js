"use strict";
/* Yerel simge seti: 24px, cizgi tabanli. Servis ikonlari ve menu simgeleri. */
const ICON_PATHS = {
  adguardhome: "M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z M9 12l2 2 4-4",
  caddy: "M6 11h12v9H6z M8 11V8a4 4 0 0 1 8 0v3 M12 14.5v2",
  samba: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z M9 13h6 M12 11v4",
  "stremio-server": "M5 5h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z M10 9l5 3-5 3z",
  jellyfin: "M7 4h10v16H7z M3 8h4 M3 12h4 M3 16h4 M17 8h4 M17 12h4 M17 16h4",
  qbittorrent: "M12 4v11 M7 11l5 5 5-5 M5 20h14",
  "open-webui": "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z M9 11h6 M9 14h4",
  vaultwarden: "M8 11a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M11 14l8-8 M16 9l3 3 M18 7l2 2",
  "vault-sync": "M7 18a4 4 0 0 1-.5-8A5.5 5.5 0 0 1 17 8.5 4 4 0 0 1 17 18z M9 13l3-3 3 3 M12 10v6",
  syncthing: "M20 8a8 8 0 0 0-14-2 M4 4v4h4 M4 16a8 8 0 0 0 14 2 M20 20v-4h-4",
  portainer: "M3 9l9-5 9 5v8l-9 5-9-5z M3 9l9 5 9-5 M12 14v8",
  "uptime-kuma": "M3 12h4l2-6 4 12 2-6h6",
  tailscale: "M6 6h.01 M12 6h.01 M18 6h.01 M6 12h.01 M12 12h.01 M18 12h.01 M6 18h.01 M12 18h.01 M18 18h.01",
  // menu
  overview: "M3 13h8V3H3zm0 8h8v-6H3zm10 0h8V11h-8zm0-18v6h8V3z",
  services: "M4 4h16v6H4z M4 14h16v6H4z M7 7h.01 M7 17h.01",
  terminal: "M4 6l6 6-6 6 M12 18h8",
  screen: "M3 6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z M8 21h8 M12 17v4",
  files: "M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  network: "M2 9a15 15 0 0 1 20 0 M5 13a10 10 0 0 1 14 0 M8.5 16.5a5 5 0 0 1 7 0 M12 20h.01",
  security: "M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z",
  backups: "M3 5h18v4H3z M5 9v10h14V9 M10 13h4",
  audit: "M12 7v5l3 2 M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z",
  settings: "M4 7h9 M17 7h3 M4 17h3 M11 17h9 M15 4v6 M9 14v6",
  help: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M9.6 9.4a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1.1 1-1.1 1.8 M12 17h.01",
  more: "M5 12h.01 M12 12h.01 M19 12h.01",
  monitors: "M3 12h4l2-6 4 12 2-6h6",
  servers: "M4 5h16v5H4z M4 14h16v5H4z M8 7.5h.01 M8 16.5h.01",
  updates: "M12 3v12 M7 10l5 5 5-5 M5 21h14",
  notify: "M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8 M10 20a2 2 0 0 0 4 0",
  system: "M9 3v3 M15 3v3 M9 18v3 M15 18v3 M3 9h3 M3 15h3 M18 9h3 M18 15h3 M7 6h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1z M10 10h4v4h-4z",
  apps: "M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M17 14v6 M14 17h6",
};
const SVGNS = "http://www.w3.org/2000/svg";
function iconSvg(name, size) {
  const s = document.createElementNS(SVGNS, "svg");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true");
  if (size) { s.style.width = size + "px"; s.style.height = size + "px"; }
  const p = document.createElementNS(SVGNS, "path"); p.setAttribute("d", ICON_PATHS[name] || ICON_PATHS.services);
  if (name === "tailscale" || name === "more") p.setAttribute("stroke-width", "3.2");
  s.append(p); return s;
}
const SVC_COLORS = {
  adguardhome: "#16a34a", caddy: "#0d9488", samba: "#7c3aed", "stremio-server": "#7c4dff", jellyfin: "#6d5bd0", qbittorrent: "#2563eb",
  "open-webui": "#0891b2", vaultwarden: "#1d4ed8", "vault-sync": "#4f46e5", syncthing: "#0e7490", portainer: "#0284c7", "uptime-kuma": "#059669", tailscale: "#475569",
};
function svcTile(name, label) {
  const t = document.createElement("div"); t.className = "ava"; t.style.background = SVC_COLORS[name] || "#2563eb";
  if (ICON_PATHS[name]) t.append(iconSvg(name, 20)); else t.textContent = (label || "?")[0];
  return t;
}
