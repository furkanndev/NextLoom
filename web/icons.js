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
  // katalog uygulamalari
  "it-tools": "M14.7 6.3a4 4 0 0 0-5 5L3 18v3h3l6.7-6.7a4 4 0 0 0 5-5l-2.4 2.4-2.3-.7-.7-2.3z",
  excalidraw: "M4 20l1-4L16 5l3 3L8 19z M14 7l3 3",
  openspeedtest: "M4 17a8 8 0 1 1 16 0 M12 17l4-5",
  memos: "M6 3h9l4 4v14H6z M9 12h7 M9 16h5",
  navidrome: "M9 18V6l10-2v12 M9 18a3 3 0 1 1-3-3 M19 16a3 3 0 1 1-3-3",
  audiobookshelf: "M4 14v-2a8 8 0 0 1 16 0v2 M4 14h4v6H4z M16 14h4v6h-4z",
  freshrss: "M5 5a14 14 0 0 1 14 14 M5 11a8 8 0 0 1 8 8 M6 19h.01",
  drawio: "M9 3h6v5H9z M3 16h6v5H3z M15 16h6v5h-6z M12 8v4 M6 16v-4h12v4",
  filebrowser: "M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  heimdall: "M4 4h7v7H4z M13 4h7v7h-7z M4 13h7v7H4z M13 13h7v7h-7z",
  homer: "M3 11l9-8 9 8 M5 10v10h14V10 M10 20v-6h4v6",
  changedetection: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
  pairdrop: "M4 12h12 M12 7l5 5-5 5 M20 5v14",
  wallos: "M3 6h18v12H3z M3 10h18 M7 15h3",
  actual: "M3 7h16a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z M3 7l12-3v3 M16 14h.01",
  mealie: "M7 3v8 M4 3v5a3 3 0 0 0 6 0V3 M7 11v10 M17 3c-2 2-3 5-3 8h3v10",
  homebox: "M3 7l9-4 9 4v10l-9 4-9-4z M3 7l9 4 9-4 M12 11v10",
  grocy: "M3 4h3l2 11h10l2-8H7 M9 20h.01 M17 20h.01",
  gitea: "M6 3v12 M18 6a3 3 0 1 0 0 .01 M6 18a3 3 0 1 0 0 .01 M18 9c0 4-12 1-12 6",
  kavita: "M3 5h7a2 2 0 0 1 2 2v13a2 2 0 0 0-2-2H3z M21 5h-7a2 2 0 0 0-2 2v13a2 2 0 0 1 2-2h7z",
  ntfy: "M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8 M10 20a2 2 0 0 0 4 0",
  immich: "M3 5h18v14H3z M3 16l5-5 4 4 3-3 6 6 M16 9h.01",
  chartfools: "M4 20V4 M4 20h16 M8 16l4-5 3 3 5-7",
  stashnode: "M12 3v12 M7 10l5 5 5-5 M4 20h16",
  "paperless-ngx": "M6 3h8l4 4v14H6z M14 3v4h4 M9 12h6 M9 16h6",
  bentopdf: "M6 3h8l4 4v14H6z M14 3v4h4 M9 14l3 3 3-3 M12 10v7",
  trilium: "M12 21V9 M12 9c0-4 3-6 7-6 0 4-3 6-7 6z M12 13c0-3-3-5-7-5 0 3 3 5 7 5z",
  vikunja: "M4 6l2 2 3-3 M4 13l2 2 3-3 M4 20l2 2 3-3 M12 7h8 M12 14h8 M12 20h8",
  linkding: "M6 3h12v18l-6-4-6 4z",
  lubelogger: "M4 13l2-6h12l2 6v5H4z M4 13h16 M7 18v2 M17 18v2",
  convertx: "M4 8h13l-3-3 M20 16H7l3 3",
  privatebin: "M6 11h12v9H6z M8 11V8a4 4 0 0 1 8 0v3",
  radicale: "M4 6h16v14H4z M4 10h16 M8 3v4 M16 3v4",
  database: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3z M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6 M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  // arayuz
  copy: "M9 9h11v11H9z M5 15V4h11",
  check: "M5 12l5 5 9-10",
  back: "M15 5l-7 7 7 7",
  link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1 M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
  "set-power": "M12 3v9 M6.6 7a8 8 0 1 0 10.8 0",
  "set-restore": "M4 12a8 8 0 1 0 2.6-5.9 M4 4v5h5",
  "set-trash": "M4 7h16 M9 7V4h6v3 M6 7l1 13h10l1-13 M10 11v5 M14 11v5",
  "set-gear": "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-2.82 1.18V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-2.9-1.18l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 3.09 14H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.18-2.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 10 3.09V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 2.82 1.18l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 20.91 10H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z",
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
  tasks: "M4 6h16 M4 12h16 M4 18h10 M17 16l2 2 3-4",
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
  "it-tools": "#475569", excalidraw: "#6965db", openspeedtest: "#f97316", memos: "#ca8a04", navidrome: "#0ea5e9", audiobookshelf: "#b45309", freshrss: "#ea580c", drawio: "#f08705",
  filebrowser: "#2563eb", heimdall: "#e11d48", homer: "#3b82f6", changedetection: "#0d9488", pairdrop: "#4f46e5", wallos: "#16a34a", actual: "#7c3aed", mealie: "#e11d48",
  homebox: "#8b5cf6", grocy: "#65a30d", gitea: "#16a34a", kavita: "#4ac694", ntfy: "#338574", immich: "#4250af", chartfools: "#d97706", stashnode: "#db2777", "paperless-ngx": "#17541f",
  bentopdf: "#6366f1", trilium: "#a47b2a", vikunja: "#1973ff", linkding: "#5856e0", lubelogger: "#475569", convertx: "#65a30d", privatebin: "#b45309", radicale: "#b91c1c", database: "#64748b",
  adguardhome: "#16a34a", caddy: "#0d9488", samba: "#7c3aed", "stremio-server": "#7c4dff", jellyfin: "#6d5bd0", qbittorrent: "#2563eb",
  "open-webui": "#0891b2", vaultwarden: "#1d4ed8", "vault-sync": "#4f46e5", syncthing: "#0e7490", portainer: "#0284c7", "uptime-kuma": "#059669", tailscale: "#475569",
};
/* Gercek logolar (web/logos, kaynak: NOTICE.txt). Listede olmayanlar cizgi simgeyle gosterilir. */
const LOGOS = {"actual": "actual.svg", "adguardhome": "adguardhome.svg", "audiobookshelf": "audiobookshelf.svg", "bentopdf": "bentopdf.svg", "caddy": "caddy.svg", "changedetection": "changedetection.svg", "chartfools": "chartfools.svg", "convertx": "convertx.png", "drawio": "drawio.svg", "excalidraw": "excalidraw.svg", "filebrowser": "filebrowser.svg", "freshrss": "freshrss.svg", "gitea": "gitea.svg", "grocy": "grocy.svg", "heimdall": "heimdall.svg", "homebox": "homebox.svg", "homer": "homer.svg", "immich": "immich.svg", "it-tools": "it-tools.svg", "jellyfin": "jellyfin.svg", "kavita": "kavita.svg", "linkding": "linkding.svg", "lubelogger": "lubelogger.png", "mealie": "mealie.svg", "memos": "memos.svg", "navidrome": "navidrome.svg", "ntfy": "ntfy.svg", "open-webui": "open-webui.svg", "openspeedtest": "openspeedtest.svg", "pairdrop": "pairdrop.png", "portainer": "portainer.svg", "privatebin": "privatebin.svg", "qbittorrent": "qbittorrent.svg", "radicale": "radicale.svg", "samba": "samba.svg", "stashnode": "stashnode.png", "stremio-server": "stremio-server.svg", "syncthing": "syncthing.svg", "tailscale": "tailscale.svg", "trilium": "trilium.svg", "uptime-kuma": "uptime-kuma.svg", "vault-sync": "vault-sync.png", "vaultwarden": "vaultwarden.svg", "vikunja": "vikunja.svg", "wallos": "wallos.png"};
/* Konteyner adindan simge anahtari: hlapp-<kimlik> katalog uygulamasi; immich'in yan konteynerleri ve bilinmeyen veritabanlari da eslenir. */
function svcKey(name) {
  const n = String(name || "").toLowerCase().replace(/^hlapp-/, "");
  if (ICON_PATHS[n] && !["copy", "check", "back", "link"].includes(n)) return n;
  if (n.startsWith("immich")) return n.endsWith("-db") || n.endsWith("-redis") ? "database" : "immich";
  if (n === "paperless-ngx-redis") return "database";
  const hit = Object.keys(SVC_COLORS).find((k) => k !== "database" && n.includes(k));
  if (hit) return hit;
  return /(^|[-_])(db|postgres|mysql|mariadb|redis|mongo|valkey)([-_]|$)/.test(n) ? "database" : n;
}
function svcTile(name, label) {
  const k = svcKey(name);
  const t = document.createElement("div"); t.className = "ava";
  if (LOGOS[k]) {
    const img = document.createElement("img"); img.src = "/logos/" + LOGOS[k]; img.alt = ""; img.draggable = false;   // surukleme kartin, resmin degil
    t.classList.add("logo"); t.append(img); return t;
  }
  t.style.background = SVC_COLORS[k] || "#2563eb";
  if (ICON_PATHS[k]) t.append(iconSvg(k, 20)); else t.textContent = (label || "?")[0];
  return t;
}
