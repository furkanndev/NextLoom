"use strict";
/* NextLoom arayüzü. Sunucudan gelen hicbir veri innerHTML ile yazilmaz. */

const WS = location.protocol === "https:" ? "wss:" : "ws:";
const $ = (s, r = document) => r.querySelector(s);
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : (k === "placeholder" || k === "title" || k === "aria-label") ? tr(String(v)) : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k.nodeType ? k : document.createTextNode(typeof k === "string" ? tr(k) : String(k)));
  return e;
};
const svgIcon = (d) => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("viewBox", "0 0 24 24"); const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", d); s.append(p); return s; };
const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { /* yok say */ } } };

// replaceChildren(null/false) yazi olarak "null" gostermesin diye bos degerleri ayikla
{ const _rc = Element.prototype.replaceChildren; Element.prototype.replaceChildren = function (...k) { return _rc.apply(this, k.flat().filter((x) => x != null && x !== false)); }; }
const fmtBytes = (n) => { if (n == null) return "-"; const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0; while (n >= 1024 && i < 4) { n /= 1024; i++; } return (i ? n.toFixed(n < 10 ? 1 : 0) : n) + " " + u[i]; };
const fmtRate = (n) => fmtBytes(n) + "/s";
const fmtUp = (s) => { const d = Math.floor(s / 86400), hh = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); return (d ? d + " g " : "") + hh + " sa " + m + " dk"; };
const fmtDate = (t) => new Date(t * 1000).toLocaleString(LANG === "en" ? "en-GB" : "tr-TR", { dateStyle: "short", timeStyle: "short" });

let toastT;
function toast(msg) { const t = $("#toast"); t.textContent = tr(msg); t.classList.add("show"); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove("show"), 3200); }

async function api(path, opts = {}) {
  const o = { credentials: "same-origin", ...opts };
  if (o.json !== undefined) { o.method = o.method || "POST"; o.headers = { "Content-Type": "application/json" }; o.body = JSON.stringify(o.json); }
  let r;
  try { r = await fetch(path, o); } catch { banner("Sunucuya ulaşılamıyor. Bağlantıyi kontrol edin."); throw new Error("ag"); }
  banner(null);
  if (r.status === 401 && path !== "/api/login") { showLogin(); throw new Error("auth"); }
  return r;
}
function banner(msg) { const b = $("#banner"); b.hidden = !msg; if (msg) b.textContent = msg; }

/* ---------- modal ---------- */
function modal(title, body, actions) {
  return new Promise((res) => {
    const d = $("#dlg");
    $("#dlgTitle").textContent = tr(title);
    const b = $("#dlgBody"); b.replaceChildren(...(Array.isArray(body) ? body : [body]));
    const a = $("#dlgActions"); a.replaceChildren();
    d.onclose = () => res(d.returnValue || null);
    for (const act of actions) a.append(h("button", { class: "btn " + (act.kind || ""), value: act.value, type: "submit", formnovalidate: true }, act.label));
    d.returnValue = ""; d.showModal();
  });
}
const confirmBox = async (title, text, label = "Onayla", kind = "danger") => (await modal(title, h("p", {}, text), [{ label: "Vazgeç", value: "no" }, { label, value: "yes", kind }])) === "yes";

/* ---------- giris ---------- */
function showLogin(msg) { $("#app").hidden = true; $("#login").hidden = false; if (msg) $("#loginMsg").textContent = msg; $("#pw").focus(); stopAll(); }
async function boot() {
  translateStatic(document.body);
  const r = await fetch("/api/me", { credentials: "same-origin" }).then((x) => x.json()).catch(() => null);
  if (!r) { showLogin("Sunucuya ulaşılamıyor."); return; }
  if (!r.configured) { showLogin("Panel parolası henüz belirlenmedi. Sunucuda 'set-password' komutunu çalıştırın."); return; }
  if (!r.authenticated) { showLogin(); return; }
  enter();
}
$("#loginForm").addEventListener("submit", async (e) => {
  e.preventDefault(); $("#loginErr").textContent = "";
  const r = await api("/api/login", { json: { password: $("#pw").value } }).catch(() => null);
  if (!r) return;
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { $("#loginErr").textContent = j.error || "Giriş başarısız."; return; }
  $("#pw").value = ""; enter();
});
$("#logoutBtn").onclick = async () => { await fetch("/api/logout", { method: "POST", credentials: "same-origin" }); showLogin(); };

/* ---------- gorunum tercihleri (bu tarayicida saklanir) ---------- */
const ACCENTS = { blue: ["#2563eb", "#4c8dff"], green: ["#16a34a", "#34d399"], purple: ["#7c3aed", "#a78bfa"], orange: ["#ea580c", "#fb923c"], pink: ["#db2777", "#f472b6"] };
const STYLES = ["classic", "calm", "console", "bold", "apple", "stone", "flow"];
const PREF_DEFAULT = { style: "classic", theme: "auto", accent: "blue", density: "comfortable", motion: "on", start: "overview" };
const prefs = { ...PREF_DEFAULT };
try { Object.assign(prefs, JSON.parse(store.get("hl_prefs") || "{}")); } catch { /* yok say */ }
if (store.get("hl_theme") && !store.get("hl_prefs")) prefs.theme = store.get("hl_theme");   // eski surumden tasi
const darkMQ = matchMedia("(prefers-color-scheme: dark)");
function applyPrefs() {
  const r = document.documentElement, dark = prefs.theme === "dark" || (prefs.theme === "auto" && darkMQ.matches);
  r.dataset.theme = dark ? "dark" : "light";
  const a = ACCENTS[prefs.accent] || ACCENTS.blue;
  r.style.setProperty("--accent", a[dark ? 1 : 0]); r.style.setProperty("--c1", a[dark ? 1 : 0]);
  r.dataset.style = STYLES.includes(prefs.style) ? prefs.style : "classic";
  r.dataset.density = prefs.density; r.dataset.motion = prefs.motion;
}
function setPref(k, v) { prefs[k] = v; store.set("hl_prefs", JSON.stringify(prefs)); applyPrefs(); if (typeof drawCharts === "function") drawCharts(); }
darkMQ.addEventListener("change", () => { if (prefs.theme === "auto") applyPrefs(); });
applyPrefs();

/* ---------- gezinme ---------- */
const NAV_ALL = [
  { title: "İzleme", items: [["overview", "Genel Bakış"], ["monitors", "Çalışma Durumu"], ["network", "Ağ"], ["system", "Sistem"], ["security", "Güvenlik"], ["audit", "Etkinlik"]] },
  { title: "Yönetim", items: [["servers", "Sunucular"], ["services", "Servisler"], ["apps", "Uygulamalar"], ["updates", "Güncellemeler"], ["terminal", "Terminal"], ["screen", "Uzak Ekran"], ["files", "Dosyalar"], ["backups", "Yedekler"]] },
  { title: "Sistem", items: [["settings", "Ayarlar"], ["help", "Yardım"]] },
];
const PRIMARY = ["overview", "services", "terminal", "files"];
// Bu sunucuda olmayan ozellikleri (Docker, Caddy, masaustu, apt) menuden gizle
let SERVER = { caps: { docker: true, caddy: true, samba: true, apt: true, ufw: true, xrdp: true, desktop: true } };
const NEEDS = { apps: (c) => c.docker && c.caddy, services: (c) => c.docker, screen: (c) => c.desktop, updates: (c) => c.apt };
let NAV = NAV_ALL;
function filterNav() { NAV = NAV_ALL.map((g) => ({ ...g, items: g.items.filter(([id]) => !NEEDS[id] || NEEDS[id](SERVER.caps)) })); }
const views = NAV_ALL.flatMap((g) => g.items.map((i) => i[0]));
const PAGES = {};   // pages.js ve help.js sayfalari buraya kaydeder
function navLink(id, label, withText = true) { return h("a", { href: "#" + id, "data-view": id }, iconSvg(id), withText ? h("span", {}, label) : null); }
function buildNav() {
  $("#nav").replaceChildren(...NAV.flatMap((g) => [h("div", { class: "nav-title" }, g.title), ...g.items.map(([id, l]) => navLink(id, l))]));
  const lab = Object.fromEntries(NAV.flatMap((g) => g.items));
  $("#bar").replaceChildren(...PRIMARY.filter((id) => lab[id]).map((id) => navLink(id, lab[id])),
    h("a", { href: "#more", class: "more-btn", onclick: (e) => { e.preventDefault(); const s = $("#moreSheet"); s.hidden = !s.hidden; } }, iconSvg("more"), h("span", {}, "Daha")));
  $("#moreList").replaceChildren(...NAV.flatMap((g) => g.items.filter(([id]) => !PRIMARY.includes(id)).map(([id, l]) => navLink(id, l))), h("button", { class: "btn ghost", onclick: () => $("#logoutBtn").click() }, "Çıkış"));
}
$("#moreSheet").addEventListener("click", () => { $("#moreSheet").hidden = true; });
let cur = null, timers = [];
function stopAll() { timers.forEach(clearInterval); timers = []; }
function route() {
  const v = views.includes(location.hash.slice(1)) ? location.hash.slice(1) : (views.includes(prefs.start) ? prefs.start : "overview");
  if (v === cur) return; cur = v; stopAll();
  views.forEach((x) => { $("#v-" + x).hidden = x !== v; });
  document.querySelectorAll("#nav a, #bar a, #moreList a").forEach((a) => a.classList.toggle("active", a.dataset.view === v));
  scrollTo(0, 0);
  document.querySelectorAll("[data-seen]").forEach((x) => delete x.dataset.seen);
  const vEl = $("#v-" + v); vEl.classList.remove("view-in"); void vEl.offsetWidth; vEl.classList.add("view-in");
  ({ overview: showOverview, services: showServices, terminal: showTerminal, screen: showScreen, files: showFiles, ...PAGES })[v]();
}
addEventListener("hashchange", route);
function every(fn, ms) { fn(); timers.push(setInterval(() => { if (!document.hidden) fn(); }, ms)); }
let APP_VER = "";
function showVersion() {
  const el = $("#ver"); if (!el || !SERVER || !SERVER.version) return;
  el.textContent = "NextLoom v" + SERVER.version + (APP_VER ? " · uygulama v" + APP_VER : "");
  el.title = "Panel sürümü: " + SERVER.version + (APP_VER ? " | Masaüstü uygulaması: " + APP_VER : "");
  el.hidden = false;
}
async function enter() {
  const i = await api("/api/info").then((r) => r.json()).catch(() => null);
  if (i) { SERVER = i; $("#host").textContent = i.hostname; document.title = i.hostname + " - NextLoom"; showVersion(); }
  filterNav(); buildNav();
  $("#login").hidden = true; $("#app").hidden = false; cur = null; route();
}

/* ---------- genel bakış ---------- */
let metrics = null;
const statEls = new Map();
function tweenText(e, text) {
  const m = /^([\d.]+)(.*)$/.exec(text), prev = e.last; e.last = text;
  const pm = prev && /^([\d.]+)(.*)$/.exec(prev);
  if (!m || !pm || pm[2] !== m[2] || matchMedia("(prefers-reduced-motion: reduce)").matches) { e.val.textContent = text; return; }
  const from = parseFloat(pm[1]), to = parseFloat(m[1]), dec = (m[1].split(".")[1] || "").length, t0 = performance.now();
  cancelAnimationFrame(e.raf);
  const step = (tm) => { const p = Math.min(1, (tm - t0) / 500), ease = 1 - Math.pow(1 - p, 3); e.val.textContent = (from + (to - from) * ease).toFixed(dec) + m[2]; if (p < 1) e.raf = requestAnimationFrame(step); };
  e.raf = requestAnimationFrame(step);
}
function updateStats(list) {
  const box = $("#stats");
  list.forEach(([k, v, sub, pct], i) => {
    let e = statEls.get(k);
    if (!e) {
      const val = h("span", { class: "num" }), subEl = h("small", {}), bar = h("i", {});
      const root = h("div", { class: "stat", style: `--i:${i}` }, h("div", { class: "k" }, k), h("div", { class: "v" }, val, subEl), h("div", { class: "bar" }, bar));
      e = { root, val, subEl, bar, last: null }; statEls.set(k, e); box.append(root);
    }
    tweenText(e, v);
    e.subEl.textContent = sub ? " " + sub : "";
    e.bar.parentElement.hidden = pct == null;
    if (pct != null) { e.bar.style.width = Math.min(100, pct) + "%"; e.bar.className = pct > 90 ? "bad" : pct > 75 ? "warn" : ""; }
  });
}
// liste ilk cizildiginde kartlar sirayla belirir; sonraki yenilemelerde animasyon tekrarlanmaz
function markSeen(el) {
  if (!el || el.dataset.seen) return;
  el.dataset.seen = "1"; el.classList.add("enter");
  [...el.children].forEach((c, i) => c.style.setProperty("--i", i));
  setTimeout(() => el.classList.remove("enter"), 1600);
}
function showOverview() { every(loadOverview, 5000); every(loadSummary, 10000); every(() => PAGES.loadAlerts && PAGES.loadAlerts(), 15000); }
async function loadOverview() {
  const j = await api("/api/metrics").then((r) => r.json()).catch(() => null); if (!j) return;
  metrics = j; const m = j.latest; if (!m.t) return;
  const memPct = 100 * m.mem_used / m.mem_total, diskPct = 100 * m.disk_used / m.disk_total;
  updateStats([
    ["CPU", m.cpu + "%", "yük " + m.load[0], m.cpu],
    ["Bellek", fmtBytes(m.mem_used * 1048576), "/ " + fmtBytes(m.mem_total * 1048576), memPct],
    ["Swap", fmtBytes(m.swap_used * 1048576), "/ " + fmtBytes(m.swap_total * 1048576), m.swap_total ? 100 * m.swap_used / m.swap_total : 0],
    ["Disk", m.disk_used + " GB", "/ " + m.disk_total + " GB", diskPct],
    ["Sıcaklık", m.temp != null ? m.temp.toFixed(0) + " C" : "-", null, m.temp != null ? m.temp : null],
    ["Disk bekleme", m.iowait + "%", "iowait", m.iowait * 2],
    ["Ağ", "↓ " + fmtRate(m.rx), "↑ " + fmtRate(m.tx)],
    ["Wi-Fi sinyal", m.wifi_dbm != null ? m.wifi_dbm + " dBm" : "kablolu/yok", m.iface],
    ["Çalışma süresi", fmtUp(m.uptime)]]);
  $("#ovMeta").textContent = "Her 5 sn güncellenir";
  drawCharts();
}
async function loadSummary() {
  const s = await api("/api/services").then((r) => r.json()).catch(() => null); if (!s) return;
  $("#svcSummary").replaceChildren(...s.map((x) => h("a", { class: "chip", href: "#services" }, h("span", { class: "dot " + (x.state === "running" ? "on" : "off") }), x.label)));
}
function drawLines(cv, series, { max = null, fmt = (v) => v } = {}) {
  const dpr = devicePixelRatio || 1, w = cv.clientWidth, hgt = cv.clientHeight;
  cv.width = w * dpr; cv.height = hgt * dpr; const c = cv.getContext("2d"); c.scale(dpr, dpr); c.clearRect(0, 0, w, hgt);
  const css = getComputedStyle(document.documentElement), line = css.getPropertyValue("--line"), mut = css.getPropertyValue("--muted");
  let mx = max || Math.max(1, ...series.flatMap((s) => s.data.filter((v) => v != null)));
  c.strokeStyle = line; c.fillStyle = mut; c.font = "11px system-ui"; c.lineWidth = 1;
  for (let i = 0; i <= 4; i++) { const y = 6 + (hgt - 22) * i / 4; c.beginPath(); c.moveTo(38, y); c.lineTo(w, y); c.stroke(); c.fillText(fmt(mx * (1 - i / 4)), 0, y + 4); }
  for (const s of series) {
    const n = s.data.length; if (n < 2) continue;
    c.strokeStyle = css.getPropertyValue(s.color).trim(); c.lineWidth = 1.8; c.beginPath();
    s.data.forEach((v, i) => { const x = 38 + (w - 38) * i / (n - 1), y = 6 + (hgt - 22) * (1 - Math.min(v || 0, mx) / mx); i ? c.lineTo(x, y) : c.moveTo(x, y); });
    c.stroke();
  }
  c.fillStyle = mut; c.fillText("1 saat önce", 38, hgt - 3); c.textAlign = "right"; c.fillText("şimdi", w, hgt - 3); c.textAlign = "left";
  let lx = 44;
  for (const s of series) {
    if (!s.name) continue;
    c.fillStyle = css.getPropertyValue(s.color); c.fillRect(lx, 2, 10, 3);
    c.fillStyle = mut; c.fillText(s.name, lx + 14, 9); lx += 20 + c.measureText(s.name).width;
  }
}
function drawCharts() {
  if (!metrics || cur !== "overview") return;
  const H = metrics.history; if (H.length < 2) return;
  const col = (i) => H.map((r) => r[i]);
  drawLines($("#chCpu"), [{ data: col(1), color: "--c1", name: "CPU" }, { data: col(2), color: "--c2", name: "Bellek" }, { data: col(6), color: "--c3", name: "Disk bekleme" }], { max: 100, fmt: (v) => Math.round(v) + "%" });
  drawLines($("#chNet"), [{ data: col(3), color: "--c1", name: "İndirme" }, { data: col(4), color: "--c2", name: "Yükleme" }], { fmt: (v) => fmtBytes(v) });
}
addEventListener("resize", () => drawCharts());

/* ---------- servisler ---------- */
const palette = ["#2563eb", "#0d9488", "#7c3aed", "#db2777", "#ea580c", "#4f46e5", "#0891b2", "#65a30d"];
function skeleton(el, n = 6) { if (!el.children.length) el.replaceChildren(...Array.from({ length: n }, () => h("div", { class: "skel" }))); }
function showServices() { skeleton($("#svcGrid")); every(loadServices, 6000); if (PAGES.dockerCard) PAGES.dockerCard(); }
let svcBusy = new Set();
async function loadServices() {
  const s = await api("/api/services").then((r) => r.json()).catch(() => null); if (!s) return;
  const run = s.filter((x) => x.state === "running").length;
  $("#svMeta").textContent = `${run} / ${s.length} çalışıyor`;
  $("#svcGrid").replaceChildren(...s.map((x, i) => svcCard(x, i)));
  markSeen($("#svcGrid"));
}
function svcCard(x, i) {
  const on = x.state === "running", busy = svcBusy.has(x.name), missing = x.state === "missing";
  const url = x.port ? `${x.scheme}://${location.hostname}:${x.port}` : null;
  const act = (a, label, kind) => h("button", { class: "btn small " + (kind || ""), disabled: busy || missing, onclick: () => svcAction(x, a) }, label);
  return h("div", { class: "card svc", style: `--i:${i}` },
    h("div", { class: "svc-top" }, svcTile(x.name, x.label),
      h("div", { class: "grow" }, h("b", { class: "ell" }, x.label), h("span", { class: "muted ell" }, x.desc)),
      h("span", { class: "state" }, h("span", { class: "dot " + (on ? "on" : x.state === "restarting" ? "bad" : "off") }), busy ? "işleniyor" : on ? "çalışıyor" : missing ? "yok" : "durdu")),
    h("div", { class: "res" }, on && x.cpu ? [h("span", {}, "CPU " + x.cpu), h("span", {}, "RAM " + (x.mem || "-"))] : h("span", {}, x.status)),
    h("div", { class: "acts" },
      url && on ? h("a", { class: "btn small primary", href: url, target: "_blank", rel: "noopener" }, "Aç") : null,
      on ? act("restart", "Yeniden başlat") : act("start", "Başlat", "primary"),
      on ? act("stop", "Durdur", "danger") : null),
    h("div", { class: "acts sub" },
      h("button", { class: "btn small ghost", disabled: missing, onclick: () => showLogs(x) }, "Loglar"),
      x.compose ? h("button", { class: "btn small ghost", disabled: busy, onclick: () => svcImageUpdate(x) }, "İmajı güncelle") : null));
}
async function svcImageUpdate(x) {
  const pw = await askPassword(x.label + " güncellensin mi?", "En yeni imaj indirilir ve servis yeni sürümle yeniden başlatılır. Verileriniz korunur; birkaç dakika sürebilir."); if (!pw) return;
  const r = await postJson("/api/svcupdate/" + x.name, { password: pw }); if (!r.ok) { toast(r.error || "Başlatılamadı"); return; }
  toast("Güncelleme başladı"); svcBusy.add(x.name); loadServices();
  for (let i = 0; i < 180; i++) { await new Promise((ok) => setTimeout(ok, 5000)); const s = await getJson("/api/svcupdate/" + x.name); if (s && s.state !== "running") { svcBusy.delete(x.name); toast(s.state === "done" ? x.label + ": güncellendi" : "Güncelleme hatası: " + (s.out || "").slice(-120)); loadServices(); return; } }
  svcBusy.delete(x.name);
}
async function svcAction(x, a) {
  if (a === "stop" && x.critical && !(await confirmBox(x.label + " durdurulsun mu?", x.critical, "Durdur"))) return;
  if (a === "restart" && x.critical && !(await confirmBox(x.label + " yeniden başlatılsın mi?", x.critical, "Yeniden başlat"))) return;
  svcBusy.add(x.name); loadServices();
  const r = await api(`/api/services/${x.name}/${a}`, { method: "POST" }).catch(() => null);
  svcBusy.delete(x.name);
  if (r) { const j = await r.json().catch(() => ({})); toast(r.ok ? x.label + ": işlem tamam" : "Hata: " + (j.output || r.status)); }
  loadServices();
}
async function showLogs(x) {
  const pre = h("pre", { class: "log" }, "Yükleniyor...");
  let ws = null;
  const stop = () => { if (ws) { ws.close(); ws = null; } };
  const start = () => {
    stop(); pre.textContent = "";
    ws = new WebSocket(`${WS}//${location.host}/ws/logs/${x.name}`);
    ws.onmessage = (m) => { pre.textContent += m.data; if (pre.textContent.length > 200000) pre.textContent = pre.textContent.slice(-150000); pre.scrollTop = pre.scrollHeight; };
  };
  const live = h("label", { class: "inline" }, h("input", { type: "checkbox", onchange: (ev) => { if (ev.target.checked) start(); else stop(); } }), " Canlı takip (yeni satırlar anında görünür)");
  const p = modal(x.label + " logları", [live, pre], [{ label: "Kapat", value: "x" }]);
  const j = await api(`/api/services/${x.name}/logs?tail=300`).then((r) => r.json()).catch(() => null);
  if (!ws) { pre.textContent = j ? (j.log || "(boş)") : "Alınamadı."; pre.scrollTop = pre.scrollHeight; }
  await p; stop();
}

/* ---------- terminal ---------- */
let term, fit, tws, tro;
function showTerminal() {
  if (!term) initTerm(); else { fit.fit(); term.focus(); }
  const go = () => { if (window.__termPrefill) { term.paste(window.__termPrefill); window.__termPrefill = null; } };
  if (!tws || tws.readyState > 1) { termConnect(); setTimeout(go, 900); } else go();
}
const termPref = { size: +(store.get("hl_term_size") || 14), auto: store.get("hl_term_auto") !== "0" };
async function termClip(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* yedek yontem */ }
  try {   // pano izni verilmediyse eski yontem: gizli metin kutusu + execCommand
    const ta = h("textarea", { style: "position:fixed;left:-9999px;top:0;opacity:0", "aria-hidden": "true" }); ta.value = text; document.body.append(ta); ta.select();
    const ok = document.execCommand("copy"); ta.remove(); if (term) term.focus(); return ok;
  } catch { return false; }
}
function termAll() { const b = term.buffer.active; const out = []; for (let i = 0; i < b.length; i++) out.push(b.getLine(i).translateToString(true)); while (out.length && !out[out.length - 1].trim()) out.pop(); return out.join("\n"); }
async function termPasteNow() {
  try { const t = await navigator.clipboard.readText(); if (t) term.paste(t); else toast("Pano boş"); }
  catch { toast("Tarayıcı panoyu okumaya izin vermedi: Ctrl+V ile yapıştırın"); }
  term.focus();
}
function termSetFont(d) { termPref.size = Math.max(10, Math.min(28, termPref.size + d)); store.set("hl_term_size", String(termPref.size)); if (term) { term.options.fontSize = termPref.size; fit.fit(); sendResize(); } }
function initTermTools() {
  $("#termCopy").onclick = async () => { const s = term.getSelection(); if (!s) { toast("Önce fareyle metin seçin"); return; } toast((await termClip(s)) ? "Kopyalandı" : "Kopyalanamadı"); term.focus(); };
  $("#termPaste").onclick = termPasteNow;
  $("#termSelAll").onclick = () => { term.selectAll(); term.focus(); };
  $("#termCopyAll").onclick = async () => { toast((await termClip(termAll())) ? "Tüm çıktı kopyalandı" : "Kopyalanamadı"); term.focus(); };
  $("#termSave").onclick = () => { const url = URL.createObjectURL(new Blob([termAll() + "\n"], { type: "text/plain" })); const a = h("a", { href: url, download: "terminal-" + new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-") + ".txt" }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000); };
  $("#termClear").onclick = () => { term.clear(); term.focus(); };
  $("#termFontMinus").onclick = () => termSetFont(-1);
  $("#termFontPlus").onclick = () => termSetFont(1);
  const ac = $("#termAutoCopy"); ac.checked = termPref.auto; ac.onchange = () => { termPref.auto = ac.checked; store.set("hl_term_auto", ac.checked ? "1" : "0"); };
}
function initTerm() {
  term = new Terminal({ fontFamily: "ui-monospace, Consolas, monospace", fontSize: termPref.size, cursorBlink: true, scrollback: 10000, rightClickSelectsWord: true, theme: { background: "#0b0f16" } });
  fit = new FitAddon.FitAddon(); term.loadAddon(fit); term.open($("#term")); fit.fit();
  const enc = new TextEncoder();
  term.onData((d) => { if (tws && tws.readyState === 1) tws.send(enc.encode(d)); });
  term.onBinary((d) => { if (tws && tws.readyState === 1) tws.send(Uint8Array.from(d, (c) => c.charCodeAt(0))); });
  initTermTools();
  // Fareyle secince otomatik kopyala (sunucudan bilgisayara kopyalama)
  $("#term").addEventListener("mouseup", () => { if (termPref.auto) { const s = term.getSelection(); if (s) termClip(s); } });
  // Klavye: Ctrl+Shift+C/V ve secili metin varken Ctrl+C kopyalar (secim yoksa Ctrl+C sunucuya gider)
  term.attachCustomKeyEventHandler((e) => {
    if (e.type !== "keydown") return true;
    const k = e.key.toLowerCase();
    if (e.ctrlKey && e.shiftKey && k === "c") { const s = term.getSelection(); if (s) termClip(s); return false; }
    if (e.ctrlKey && e.shiftKey && k === "v") { termPasteNow(); return false; }
    if (e.ctrlKey && !e.shiftKey && !e.altKey && k === "c" && term.hasSelection()) { termClip(term.getSelection()); term.clearSelection(); return false; }
    return true;
  });
  // Sag tik: secili metin varsa kopyala, yoksa yapistir
  $("#term").addEventListener("contextmenu", (e) => { e.preventDefault(); const s = term.getSelection(); if (s) { termClip(s).then(() => toast("Kopyalandı")); term.clearSelection(); } else termPasteNow(); });
  tro = new ResizeObserver(() => { if (cur === "terminal") { fit.fit(); sendResize(); } }); tro.observe($("#term"));
}
function sendResize() { if (tws && tws.readyState === 1) tws.send(JSON.stringify({ resize: [term.cols, term.rows] })); }
function termConnect() {
  tws = new WebSocket(`${WS}//${location.host}/ws/terminal`); tws.binaryType = "arraybuffer";
  tws.onopen = () => { sendResize(); term.focus(); };
  tws.onmessage = (e) => term.write(new Uint8Array(e.data));
  tws.onclose = () => term.write("\r\n\x1b[90m[bağlantı kapandı - 'Yeniden bağlan' ile devam edin]\x1b[0m\r\n");
}
$("#termReconnect").onclick = () => { if (tws) tws.close(); term.reset(); termConnect(); };

/* ---------- uzak ekran ---------- */
let rfb;
function showScreen() {
  api("/api/info").then((r) => r.json()).then((i) => { $("#scrMeta").textContent = i.vnc ? "Ekran paylaşımı hazır" : "Ekran paylaşımı kapalı (x11vnc çalışmıyor)"; }).catch(() => {});
  if (!rfb) scrConnect();
}
function scrConnect() {
  if (rfb) { try { rfb.disconnect(); } catch { /* yok say */ } rfb = null; }
  const box = $("#screen"); box.replaceChildren(h("p", { class: "muted center" }, "Bağlanıyor..."));
  const target = h("div", { style: "width:100%;height:100%" }); box.replaceChildren(target);
  rfb = new RFB(target, `${WS}//${location.host}/ws/vnc`);
  rfb.scaleViewport = true; rfb.resizeSession = false; rfb.background = "#0b0f16";
  rfb.addEventListener("credentialsrequired", async () => {
    const inp = h("input", { type: "password", placeholder: "VNC parolası", autocomplete: "off" });
    const r = await modal("Uzak ekran parolası", [h("p", { class: "muted" }, "Sunucuda x11vnc için belirlediğiniz parola."), inp], [{ label: "Vazgeç", value: "no" }, { label: "Parolamı bilmiyorum", value: "wiz" }, { label: "Bağlan", value: "ok", kind: "primary" }]);
    if (r === "ok") rfb.sendCredentials({ password: inp.value });
    else { rfb.disconnect(); if (r === "wiz" && typeof screenWizard === "function") screenWizard(await getJson("/api/screen/status") || {}); }
  });
  let secFail = null;
  rfb.addEventListener("securityfailure", (e) => { secFail = (e.detail && e.detail.reason) || "Kimlik doğrulama başarısız"; });
  rfb.addEventListener("disconnect", (e) => {
    if (!rfb) return;
    const msg = secFail ? "VNC parolası kabul edilmedi (" + secFail + "). Parola en çok 8 karakterdir; sihirbazdan yenisini belirleyebilirsiniz."
      : e.detail.clean ? "Bağlantı kapandı." : "Bağlanılamadı. Yukarıdaki durum kartına bakın; gerekirse 'Kurulum / onarım' düğmesini kullanın.";
    box.replaceChildren(h("p", { class: "muted center pad" }, msg, h("br"), h("button", { class: "btn small primary", onclick: scrConnect }, "Tekrar dene")));
    rfb = null;
  });
}
$("#scrConnect").onclick = scrConnect;
$("#scrFull").onclick = () => { const s = $("#screen"); (document.fullscreenElement ? document.exitFullscreen() : s.requestFullscreen()).catch(() => {}); };

/* ---------- dosyalar ---------- */
let fpath = "";
const icoDir = "M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z", icoFile = "M6 3h8l4 4v14H6zM14 3v4h4";
function showFiles() { loadFiles(fpath); }
async function loadFiles(p) {
  const r = await api("/api/files?path=" + encodeURIComponent(p)).catch(() => null); if (!r) return;
  if (!r.ok) { toast("Klasör acilamadi"); return; }
  const j = await r.json(); fpath = j.path;
  const parts = fpath ? fpath.split("/") : [];
  $("#crumbs").replaceChildren(h("a", { onclick: () => loadFiles("") }, "downloads"), ...parts.flatMap((x, i) => [" / ", h("a", { onclick: () => loadFiles(parts.slice(0, i + 1).join("/")) }, document.createTextNode(x))]));
  $("#fMeta").textContent = `${fmtBytes(j.free)} boş / ${fmtBytes(j.total)}`;
  const rows = j.items.map((it) => {
    const full = (fpath ? fpath + "/" : "") + it.name;
    return h("tr", {},
      h("td", { class: "name", onclick: () => it.dir ? loadFiles(full) : location.assign("/api/files/download?path=" + encodeURIComponent(full)) }, svgIcon(it.dir ? icoDir : icoFile), document.createTextNode(it.name)),
      h("td", { class: "r" }, it.dir ? "" : fmtBytes(it.size)), h("td", { class: "r" }, fmtDate(it.mtime)),
      h("td", { class: "acts" },
        h("button", { class: "btn ghost", onclick: () => fRename(full, it.name) }, "Adını değiştir"), " ",
        h("button", { class: "btn ghost danger", onclick: () => fDelete(full, it.name, it.dir) }, "Sil")));
  });
  $("#fBody").replaceChildren(...(rows.length ? rows : [h("tr", {}, h("td", { colspan: 4, class: "muted" }, "Bu klasör boş."))]));
}
async function fOp(json) { const r = await api("/api/files/op", { json }).catch(() => null); if (r && !r.ok) { const j = await r.json().catch(() => ({})); toast(j.error || "İşlem başarısız"); } loadFiles(fpath); }
async function fRename(full, old) {
  const inp = h("input", { type: "text", value: old });
  if (await modal("Adını değiştir", inp, [{ label: "Vazgeç", value: "no" }, { label: "Kaydet", value: "ok", kind: "primary" }]) === "ok" && inp.value && inp.value !== old) fOp({ op: "rename", path: full, to: inp.value });
}
async function fDelete(full, name, dir) { if (await confirmBox(name + " silinsin mi?", dir ? "Klasör ve içindeki her şey kalıcı olarak silinir." : "Dosya kalıcı olarak silinir.", "Sil")) fOp({ op: "delete", path: full }); }
$("#fMkdir").onclick = async () => {
  const inp = h("input", { type: "text", placeholder: "Klasör adi" });
  if (await modal("Yeni klasör", inp, [{ label: "Vazgeç", value: "no" }, { label: "Oluştur", value: "ok", kind: "primary" }]) === "ok" && inp.value && !/[\/\\]/.test(inp.value)) fOp({ op: "mkdir", path: (fpath ? fpath + "/" : "") + inp.value });
};
function upload(files) {
  [...files].reduce((p, f) => p.then(() => new Promise((ok) => {
    const x = new XMLHttpRequest(), fd = new FormData(); fd.append("file", f, f.name);
    x.open("POST", "/api/files/upload?path=" + encodeURIComponent(fpath));
    x.upload.onprogress = (e) => { $("#fProg").textContent = `${f.name}: %${Math.round(100 * e.loaded / e.total)}`; };
    x.onloadend = () => { $("#fProg").textContent = x.status === 200 ? "" : f.name + ": yüklenemedi"; ok(); };
    x.send(fd);
  })), Promise.resolve()).then(() => { toast("Yükleme bitti"); loadFiles(fpath); });
}
$("#fUpload").onchange = (e) => { upload(e.target.files); e.target.value = ""; };
const drop = $("#fDrop");
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("drag"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("drag"); }));
drop.addEventListener("drop", (e) => { if (e.dataTransfer.files.length) upload(e.dataTransfer.files); });

/* ---------- guc ---------- */
async function powerDialog() {
  const inp = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "off" });
  const r = await modal("Sunucu gücü", [h("p", { class: "muted" }, "İşlem için panel parolasını girin. Sunucu kapanırsa Wake-on-LAN ile açabilirsiniz."), inp],
    [{ label: "Vazgeç", value: "no" }, { label: "Yeniden başlat", value: "reboot", kind: "danger" }, { label: "Sunucuyu kapat", value: "poweroff", kind: "danger" }]);
  if (r !== "reboot" && r !== "poweroff") return;
  const res = await api("/api/power/" + r, { json: { password: inp.value } }).catch(() => null);
  if (res) { const j = await res.json().catch(() => ({})); toast(res.ok ? "Komut gönderildi" : j.error || "Başarısız"); }
}

/* ---------- masaustu kabugu (yalnizca Windows uygulamasinda) ---------- */
addEventListener("pywebviewready", () => {
  const box = $("#local"); box.hidden = false;
  try { window.pywebview.api.app_version().then((v) => { APP_VER = v || ""; showVersion(); }); } catch { /* eski uygulama */ }
  box.addEventListener("click", async (e) => {
    const act = e.target.dataset && e.target.dataset.act; if (!act) return;
    try { await window.pywebview.api[act](); toast({ rdp: "Uzak Masaüstü açılıyor", mount: "Parola penceresi açıldı", wake: "Uyandırma paketi gönderildi" }[act]); } catch { toast("İşlem başarısız"); }
  });
});


/* ---------- dalga (ripple) efekti ---------- */
document.addEventListener("pointerdown", (e) => {
  const b = e.target.closest && e.target.closest(".btn"); if (!b || b.disabled || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const r = b.getBoundingClientRect(), d = Math.max(r.width, r.height), s = h("span", { class: "ripple", style: `width:${d}px;height:${d}px;left:${e.clientX - r.left - d / 2}px;top:${e.clientY - r.top - d / 2}px` });
  b.append(s); setTimeout(() => s.remove(), 650);
});
