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
const fmtUp = (s) => { const d = Math.floor(s / 86400), hh = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); const [D, H, M] = LANG === "en" ? ["d", "h", "min"] : ["g", "sa", "dk"]; return (d ? `${d} ${D} ` : "") + `${hh} ${H} ${m} ${M}`; };
const fmtDate = (t) => new Date(t * 1000).toLocaleString(LANG === "en" ? "en-GB" : "tr-TR", { dateStyle: "short", timeStyle: "short" });

let toastT;
function toast(msg) { const t = $("#toast"); t.textContent = tr(msg); t.classList.add("show"); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove("show"), 3200); }

async function api(path, opts = {}) {
  const o = { credentials: "same-origin", ...opts };
  if (o.json !== undefined) { o.method = o.method || "POST"; o.headers = { "Content-Type": "application/json" }; o.body = JSON.stringify(o.json); }
  let r;
  try { r = await fetch(path, o); } catch { banner("Sunucuya ulaşılamıyor. Bağlantıyi kontrol edin."); throw new Error("ag"); }
  banner(null);
  // 401 iki anlama gelir: oturum dustu ({"error":"auth"}) ya da islem parolasi yanlis. Yalnizca ilki giris ekranina atar.
  if (r.status === 401 && path !== "/api/login" && (await r.clone().json().catch(() => ({}))).error === "auth") { showLogin(); throw new Error("auth"); }
  if (r.status === 403 && window.ROLE === "viewer" && (o.method || "GET") !== "GET") { const j = await r.clone().json().catch(() => ({})); if (j.error === "readonly") toast(j.message); }
  return r;
}
function banner(msg) { const b = $("#banner"); b.hidden = !msg; if (msg) b.textContent = msg; }

/* ---------- modal ---------- */
const CLOSE_VALUES = ["no", "x", "close"];   // iptal / kapat anlamindaki dugme degerleri
function modal(title, body, actions) {
  return new Promise((res) => {
    const d = $("#dlg");
    $("#dlgTitle").textContent = tr(title);
    const b = $("#dlgBody"); b.replaceChildren(...(Array.isArray(body) ? body : [body]));
    const a = $("#dlgActions"); a.replaceChildren();
    d.onclose = () => res(d.returnValue || null);
    // Yazi alaninda Enter, formdaki ilk "submit" dugmesini secer. Tek onay secenegi varsa kapatma dugmesi "submit"
    // olmaz, Enter onaylar. Birden cok secenekte (orn. yeniden baslat / kapat) Enter eskisi gibi iptal eder.
    const isClose = (act) => CLOSE_VALUES.includes(act.value);
    const single = actions.filter((act) => !isClose(act)).length === 1;
    for (const act of actions) {
      const plain = single && isClose(act);
      a.append(h("button", { class: "btn " + (act.kind || ""), value: act.value, type: plain ? "button" : "submit", formnovalidate: true,
        ...(plain ? { onclick: () => d.close(act.value) } : {}) }, act.label));
    }
    d.returnValue = ""; d.showModal();
  });
}
const confirmBox = async (title, text, label = "Onayla", kind = "danger") => (await modal(title, h("p", {}, text), [{ label: "Vazgeç", value: "no" }, { label, value: "yes", kind }])) === "yes";

/* ---------- giris ---------- */
let loginChallenge = "";
function showLogin(msg) {
  loginChallenge = "";
  const tw = $("#totpWrap"); if (tw) tw.hidden = true;
  const tc = $("#totpCode"); if (tc) tc.value = "";
  const pw = $("#pw"); if (pw) { pw.hidden = false; pw.required = true; }
  $("#app").hidden = true; $("#login").hidden = false;
  $("#loginMsg").textContent = tr(msg || "Panel parolanızı girin.");
  if (pw) pw.focus();
  stopAll();
}
async function boot() {
  translateStatic(document.body);
  const r = await fetch("/api/me", { credentials: "same-origin" }).then((x) => x.json()).catch(() => null);
  if (!r) { showLogin("Sunucuya ulaşılamıyor."); return; }
  const lv = $("#loginVer");
  if (lv && r.version) { lv.textContent = "NextLoom v" + r.version + (r.build ? " build " + r.build : ""); lv.hidden = false; }
  if (!r.configured) { showLogin("Panel parolası henüz belirlenmedi. Sunucuda 'set-password' komutunu çalıştırın."); return; }
  window.DEMO = !!r.demo;
  if (!r.authenticated) { showLogin(r.demo ? "Demo panel: salt okunurdur ve servis verileri sahtedir. Parolayı paneli paylaşan kişiden alın." : undefined); return; }
  setRole(r.role);
  enter();
}
/* Salt okunur oturum: yalnizca durum sayfalari gorunur, islem dugmeleri gizlenir (sunucu da reddeder). */
const VIEWER_VIEWS = ["overview", "monitors", "network", "system", "security", "servers", "services", "updates", "help"];
function setRole(role) {
  window.ROLE = role || "owner";
  document.body.classList.toggle("ro", window.ROLE === "viewer");
  const b = $("#roBanner");
  if (b) {
    b.hidden = window.ROLE !== "viewer";
    b.textContent = tr(window.DEMO ? "Demo: salt okunur panel, servis verileri sahte." : "Salt okunur oturum: durumu görebilirsiniz, değişiklik yapamazsınız.");
  }
}
$("#loginForm").addEventListener("submit", async (e) => {
  e.preventDefault(); $("#loginErr").textContent = "";
  const payload = loginChallenge
    ? { challenge: loginChallenge, totp_code: ($("#totpCode") && $("#totpCode").value) || "" }
    : { password: $("#pw").value };
  const r = await api("/api/login", { json: payload }).catch(() => null);
  if (!r) return;
  const j = await r.json().catch(() => ({}));
  if (!r.ok) {
    $("#loginErr").textContent = j.error || tr("Giriş başarısız.");
    if (r.status === 401 && loginChallenge && String(j.error || "").includes("süresi doldu")) showLogin(j.error);
    return;
  }
  if (j.totp_required && j.challenge) {
    loginChallenge = j.challenge;
    const tw = $("#totpWrap"); if (tw) tw.hidden = false;
    $("#pw").hidden = true; $("#pw").required = false;
    $("#loginMsg").textContent = tr("Doğrulama uygulamanızdaki 6 haneli kodu veya kurtarma kodunu girin.");
    if ($("#totpCode")) { $("#totpCode").value = ""; $("#totpCode").focus(); }
    return;
  }
  loginChallenge = "";
  setRole(j.role);
  $("#pw").value = "";
  if ($("#totpCode")) $("#totpCode").value = "";
  enter();
});
$("#logoutBtn").onclick = async () => { await fetch("/api/logout", { method: "POST", credentials: "same-origin" }); showLogin(); };

/* ---------- gorunum tercihleri (bu tarayicida saklanir) ---------- */
const ACCENTS = { blue: ["#2563eb", "#4c8dff"], green: ["#15803d", "#34d399"], teal: ["#0f766e", "#2dd4bf"], purple: ["#7c3aed", "#a78bfa"], pink: ["#c81e6a", "#f472b6"], red: ["#c02626", "#ff8a80"], orange: ["#c2410c", "#fb923c"], amber: ["#946200", "#f5c542"], gray: ["#525252", "#c4c4c4"] };
const STYLES = ["classic", "masaustu", "terminal", "kokpit", "mozaik", "cam", "retro", "defter", "istasyon", "taslak", "gozlem", "vitrin", "tablo", "raf", "pastil"];
// "Stile uygun" vurgu rengi: her stilin kendi rengi [acik tema, koyu tema]
const STYLE_ACCENTS = { classic: ACCENTS.blue, masaustu: ["#2f6b4f", "#7fd1a6"], terminal: ["#0f7a3d", "#4ade80"], kokpit: ["#416a0b", "#a3e635"], mozaik: ["#7a2fb8", "#c79bff"], cam: ["#a3266f", "#f5a3cf"], retro: ["#7a2478", "#e0a6dd"], defter: ["#b4232f", "#ff9c9c"], istasyon: ["#00754a", "#4fd39a"], taslak: ["#a3213f", "#ff8fa3"],
  gozlem: ["#b8430a", "#ff8a2b"], vitrin: ["#96305f", "#f7a3c0"], tablo: ["#2b2b2a", "#e8e8e5"], raf: ["#b92a0c", "#ff8050"], pastil: ["#1f7a4d", "#6fd39b"] };
const PREF_DEFAULT = { v: 2, style: "classic", theme: "auto", accent: "auto", custom: "#b45309", density: "comfortable", motion: "on", start: "overview" };
const prefs = { ...PREF_DEFAULT };
try {
  const old = JSON.parse(store.get("hl_prefs") || "{}");
  if (!old.v && old.accent === "blue") old.accent = "auto";   // mavi eskiden varsayilandi, secim sayilmaz
  Object.assign(prefs, old, { v: 2 });
} catch { /* yok say */ }
if (store.get("hl_theme") && !store.get("hl_prefs")) prefs.theme = store.get("hl_theme");   // eski surumden tasi
if (!STYLES.includes(prefs.style)) prefs.style = prefs.style === "console" ? "terminal" : "classic";   // kaldirilan eski stiller
const darkMQ = matchMedia("(prefers-color-scheme: dark)");
function applyPrefs() {
  const r = document.documentElement, dark = prefs.theme === "dark" || (prefs.theme === "auto" && darkMQ.matches);
  r.dataset.theme = dark ? "dark" : "light";
  r.dataset.style = prefs.style;
  const own = (STYLE_ACCENTS[prefs.style] || ACCENTS.blue)[dark ? 1 : 0];
  const picked = prefs.accent === "custom" ? TINT.pair(/^#[0-9a-f]{6}$/i.test(prefs.custom) ? prefs.custom : PREF_DEFAULT.custom) : ACCENTS[prefs.accent];
  const accent = picked ? picked[dark ? 1 : 0] : own;
  for (const v of [...TINT_VARS, "--c2", "--c3"]) r.style.removeProperty(v);
  r.style.setProperty("--accent", accent); r.style.setProperty("--c1", accent);
  r.toggleAttribute("data-tint", !!picked);
  if (picked) {   // renk secildi: stilin butun yuzeyleri o renge kayar (tint.js)
    const cs = getComputedStyle(r), set = TINT_VARS.map((v) => [v, TINT.css(cs.getPropertyValue(v).trim(), own, accent)]);
    set.push(["--c2", TINT.apart(cs.getPropertyValue("--c2").trim(), accent, 130)], ["--c3", TINT.apart(cs.getPropertyValue("--c3").trim(), accent, -110)]);
    for (const [k, v] of set) if (v) r.style.setProperty(k, v);
  }
  r.dataset.density = prefs.density; r.dataset.motion = prefs.motion;
}
function setPref(k, v) { prefs[k] = v; store.set("hl_prefs", JSON.stringify(prefs)); applyPrefs(); if (typeof drawCharts === "function") drawCharts(); }
darkMQ.addEventListener("change", () => { if (prefs.theme === "auto") applyPrefs(); });
applyPrefs();

/* ---------- gezinme ---------- */
const NAV_ALL = [
  { title: "İzleme", items: [["overview", "Genel Bakış"], ["monitors", "Çalışma Durumu"], ["network", "Ağ"], ["system", "Sistem"], ["tasks", "Görevler"], ["security", "Güvenlik"], ["audit", "Etkinlik"]] },
  { title: "Yönetim", items: [["servers", "Sunucular"], ["services", "Servisler"], ["apps", "Uygulamalar"], ["updates", "Güncellemeler"], ["terminal", "Terminal"], ["screen", "Uzak Ekran"], ["files", "Dosyalar"], ["backups", "Yedekler"]] },
  { title: "Sistem", items: [["settings", "Ayarlar"], ["help", "Yardım"]] },
];
const PRIMARY = ["overview", "services", "terminal", "files"];
// Bu sunucuda olmayan ozellikleri (Docker, Caddy, masaustu, apt) menuden gizle
let SERVER = { caps: { docker: true, caddy: true, samba: true, apt: true, ufw: true, xrdp: true, desktop: true } };
const NEEDS = { apps: (c) => c.docker && c.caddy, services: (c) => c.docker, screen: (c) => c.desktop, updates: (c) => c.apt };
let NAV = NAV_ALL;
function filterNav() {
  const ro = window.ROLE === "viewer";
  NAV = NAV_ALL.map((g) => ({ ...g, items: g.items.filter(([id]) => (!NEEDS[id] || NEEDS[id](SERVER.caps)) && (!ro || VIEWER_VIEWS.includes(id))) })).filter((g) => g.items.length);
}
const views = NAV_ALL.flatMap((g) => g.items.map((i) => i[0]));
const PAGES = {};   // pages.js ve help.js sayfalari buraya kaydeder
function navLink(id, label, withText = true) { return h("a", { href: "#" + id, "data-view": id }, iconSvg(id), withText ? h("span", {}, label) : null); }
function buildNav() {
  $("#nav").replaceChildren(...NAV.flatMap((g) => [h("div", { class: "nav-title" }, g.title), ...g.items.map(([id, l]) => navLink(id, l))]));
  const lab = Object.fromEntries(NAV.flatMap((g) => g.items));
  $("#bar").replaceChildren(...PRIMARY.filter((id) => lab[id]).map((id) => navLink(id, lab[id])),
    h("a", { href: "#more", class: "more-btn", onclick: (e) => { e.preventDefault(); const s = $("#moreSheet"); s.hidden = !s.hidden; } }, iconSvg("more"), h("span", {}, "Daha")));
  $("#moreList").replaceChildren(...NAV.flatMap((g) => g.items.filter(([id]) => !PRIMARY.includes(id)).map(([id, l]) => navLink(id, l))), h("button", { class: "btn ghost", onclick: () => window.openCmdk() }, "Ara"), h("button", { class: "btn ghost", onclick: () => $("#logoutBtn").click() }, "Çıkış"));
}
$("#moreSheet").addEventListener("click", () => { $("#moreSheet").hidden = true; });
let cur = null, timers = [];
function stopAll() { timers.forEach(clearInterval); timers = []; if (typeof hideChartTip === "function") hideChartTip(); }
function route() {
  const ok = (x) => views.includes(x) && (window.ROLE !== "viewer" || VIEWER_VIEWS.includes(x));
  const v = ok(location.hash.slice(1)) ? location.hash.slice(1) : (ok(prefs.start) ? prefs.start : "overview");
  if (v === cur) return; cur = v; stopAll(); if (window.cardOrder) cardOrder.edit(false);
  views.forEach((x) => { $("#v-" + x).hidden = x !== v; });
  document.querySelectorAll("#nav a, #bar a, #moreList a").forEach((a) => a.classList.toggle("active", a.dataset.view === v));
  scrollTo(0, 0);
  document.querySelectorAll("[data-seen]").forEach((x) => delete x.dataset.seen);
  const vEl = $("#v-" + v); vEl.classList.remove("view-in"); void vEl.offsetWidth; vEl.classList.add("view-in");
  ({ overview: showOverview, services: showServices, terminal: showTerminal, screen: showScreen, files: showFiles, ...PAGES })[v]();
}
addEventListener("hashchange", route);
function every(fn, ms) { fn(); timers.push(setInterval(() => { if (!document.hidden) fn(); }, ms)); }
function showVersion() {
  const el = $("#ver"); if (!el || !SERVER || !SERVER.version) return;
  const ver = SERVER.version + (SERVER.build ? " build " + SERVER.build : "");
  el.textContent = "NextLoom v" + ver;
  el.title = "NextLoom sürümü: " + ver;
  el.hidden = false;
  $("#verMain").textContent = el.textContent;   // yan menude surumu gostermeyen stiller icin (styles.css: .ver-main)
  $("#verBrand").replaceChildren(h("span", { class: "vb-v" }, "v" + SERVER.version), SERVER.build ? h("span", { class: "vb-b" }, " · build " + SERVER.build) : null);
}
async function enter() {
  const i = await api("/api/info").then((r) => r.json()).catch(() => null);
  if (i) { SERVER = i; $("#host").textContent = i.hostname; document.title = i.hostname + " - NextLoom"; showVersion(); }
  if (window.DEMO && SERVER.caps) SERVER.caps.docker = true;   // demo: sahte servisler, makinede Docker olmasa da gorunur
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
      const root = h("div", { class: "stat", style: `--i:${i}`, "data-ord": k }, h("div", { class: "k" }, k), h("div", { class: "v" }, val, subEl), h("div", { class: "bar" }, bar));
      const act = window.HW && HW.statAction(k);   // CPU, Bellek, Sicaklik ve Disk tiklaninca ayrinti penceresi acar
      if (act) {
        root.classList.add("clickable"); root.tabIndex = 0; root.setAttribute("role", "button"); root.title = tr("Ayrıntılar için tıklayın");
        root.addEventListener("click", act);
        root.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); act(); } });
      }
      e = { root, val, subEl, bar, last: null }; statEls.set(k, e); box.append(root);
    }
    tweenText(e, v);
    e.subEl.textContent = sub ? " " + sub : "";
    e.bar.parentElement.hidden = pct == null;
    if (pct != null) { e.root.style.setProperty("--p", Math.min(100, pct)); e.bar.style.width = Math.min(100, pct) + "%"; e.bar.className = pct > 90 ? "bad" : pct > 75 ? "warn" : ""; }
  });
  cardOrder.apply(box);
}
// liste ilk cizildiginde kartlar sirayla belirir; sonraki yenilemelerde animasyon tekrarlanmaz
function markSeen(el) {
  if (!el || el.dataset.seen) return;
  el.dataset.seen = "1"; el.classList.add("enter");
  [...el.children].forEach((c, i) => c.style.setProperty("--i", i));
  setTimeout(() => el.classList.remove("enter"), 1600);
}
let bbEvents = [];
function showOverview() { cardOrder.apply($("#ovCards")); every(loadOverview, 5000); every(loadSummary, 10000); every(() => PAGES.loadAlerts && PAGES.loadAlerts(), 15000); every(loadBbBanner, 60000); every(() => window.HW && HW.renderCard(), 60000); }
async function loadBbBanner() {
  const el = $("#bbBanner"); if (!el) return;
  let seen = Math.floor(Date.now() / 1000) - 86400;
  try { const s = localStorage.getItem("hl_bb_seen"); if (s) seen = parseInt(s, 10) || seen; } catch {}
  const res = await api(`/api/blackbox/events?since=${seen}`).then((r) => r.json()).catch(() => null);
  if (!res) return;
  const all = [...(res.open || []), ...(res.events || [])];
  bbEvents = all;
  if (!all.length) { el.hidden = true; drawCharts(); return; }
  const latest = all[0];
  el.hidden = false;
  el.replaceChildren(
    h("span", {}, `Son ziyaretinden beri ${all.length} olay. En son: ${latest.diagnosis || ""}`),
    h("button", { class: "btn small", onclick: () => {
      try { localStorage.setItem("hl_bb_seen", String(Math.floor(Date.now() / 1000))); } catch {}
      el.hidden = true;
      if (window.openTaskHistory) window.openTaskHistory(latest.start);
    } }, "Ayrıntılar"));
  drawCharts();
}
async function loadOverview() {
  const j = await api("/api/metrics").then((r) => r.json()).catch(() => null); if (!j) return;
  metrics = j; const m = j.latest; if (!m.t) return;
  const memPct = 100 * m.mem_used / m.mem_total, diskPct = 100 * m.disk_used / m.disk_total;
  updateStats([
    ["CPU", m.cpu + "%", "yük " + m.load[0], m.cpu],
    ["Bellek", fmtBytes(m.mem_used * 1048576), "/ " + fmtBytes(m.mem_total * 1048576), memPct],
    ["Swap", fmtBytes(m.swap_used * 1048576), "/ " + fmtBytes(m.swap_total * 1048576), m.swap_total ? 100 * m.swap_used / m.swap_total : 0],
    ["Disk", m.disk_used + " GB", "/ " + m.disk_total + " GB", diskPct],
    ...(m.disks || []).filter((d) => d.mount !== "/").map((d) => ["Disk " + d.mount, d.used + " GB", "/ " + d.total + " GB", 100 * d.used / d.total]),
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
  $("#svcSummary").replaceChildren(...s.filter((x) => x.state !== "removed").map((x) => h("a", { class: "chip", href: "#services" }, h("span", { class: "dot " + (x.state === "running" ? "on" : "off") }), x.label)));
}
let chartHover = null;
function drawLines(cv, series, { max = null, fmt = (v) => v, bands = null, hoverIdx = null } = {}) {
  const dpr = devicePixelRatio || 1, w = cv.clientWidth, hgt = cv.clientHeight;
  cv.width = w * dpr; cv.height = hgt * dpr; const c = cv.getContext("2d"); c.scale(dpr, dpr); c.clearRect(0, 0, w, hgt);
  const css = getComputedStyle(document.documentElement), line = css.getPropertyValue("--line"), mut = css.getPropertyValue("--muted");
  if (bands && bands.length && metrics && metrics.history.length >= 2) {
    const H = metrics.history, t0 = H[0][0], t1 = H[H.length - 1][0], span = Math.max(1, t1 - t0);
    for (const b of bands) {
      const bx0 = 38 + (w - 38) * Math.max(0, Math.min(1, (b.start - t0) / span));
      const bx1 = 38 + (w - 38) * Math.max(0, Math.min(1, ((b.end || t1) - t0) / span));
      if (bx1 <= bx0) continue;
      c.fillStyle = (b.kind === "mem" || b.kind === "temp") ? "rgba(220,38,38,0.16)" : "rgba(245,158,11,0.16)";
      c.fillRect(bx0, 6, Math.max(2, bx1 - bx0), hgt - 22);
    }
  }
  let mx = max || Math.max(1, ...series.flatMap((s) => s.data.filter((v) => v != null)));
  c.strokeStyle = line; c.fillStyle = mut; c.font = "11px system-ui"; c.lineWidth = 1;
  for (let i = 0; i <= 4; i++) { const y = 6 + (hgt - 22) * i / 4; c.beginPath(); c.moveTo(38, y); c.lineTo(w, y); c.stroke(); c.fillText(fmt(mx * (1 - i / 4)), 0, y + 4); }
  for (const s of series) {
    const n = s.data.length; if (n < 2) continue;
    c.strokeStyle = css.getPropertyValue(s.color).trim(); c.lineWidth = 1.8; c.beginPath();
    s.data.forEach((v, i) => { const x = 38 + (w - 38) * i / (n - 1), y = 6 + (hgt - 22) * (1 - Math.min(v || 0, mx) / mx); i ? c.lineTo(x, y) : c.moveTo(x, y); });
    c.stroke();
  }
  if (hoverIdx != null && series[0] && series[0].data.length >= 2) {
    const n = series[0].data.length, idx = Math.max(0, Math.min(n - 1, hoverIdx));
    const hx = 38 + (w - 38) * idx / (n - 1);
    c.strokeStyle = mut; c.lineWidth = 1; c.setLineDash([3, 3]);
    c.beginPath(); c.moveTo(hx, 6); c.lineTo(hx, hgt - 16); c.stroke();
    c.setLineDash([]);
    for (const s of series) {
      const v = s.data[idx];
      if (v == null) continue;
      const hy = 6 + (hgt - 22) * (1 - Math.min(v || 0, mx) / mx);
      c.fillStyle = css.getPropertyValue(s.color).trim();
      c.beginPath(); c.arc(hx, hy, 3.5, 0, Math.PI * 2); c.fill();
    }
  }
  const firstLabel = (metrics && metrics.history && metrics.history.length >= 2)
    ? new Date(metrics.history[0][0] * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : tr("1 saat önce");
  c.fillStyle = mut; c.fillText(firstLabel, 38, hgt - 3); c.textAlign = "right"; c.fillText(tr("şimdi"), w, hgt - 3); c.textAlign = "left";
  let lx = 44;
  for (const s of series) {
    if (!s.name) continue;
    c.fillStyle = css.getPropertyValue(s.color); c.fillRect(lx, 2, 10, 3);
    const nm = tr(s.name); c.fillStyle = mut; c.fillText(nm, lx + 14, 9); lx += 20 + c.measureText(nm).width;
  }
}
function drawCharts() {
  if (!metrics || cur !== "overview") return;
  const H = metrics.history; if (H.length < 2) return;
  const col = (i) => H.map((r) => r[i]);
  const t0 = H[0][0], t1 = H[H.length - 1][0];
  const bands = bbEvents.filter((e) => (e.end || t1) >= t0 && e.start <= t1);
  const hiCpu = chartHover && chartHover.id === "chCpu" ? chartHover.idx : null;
  const hiNet = chartHover && chartHover.id === "chNet" ? chartHover.idx : null;
  drawLines($("#chCpu"), [{ data: col(1), color: "--c1", name: "CPU" }, { data: col(2), color: "--c2", name: "Bellek" }, { data: col(6), color: "--c3", name: "Disk bekleme" }], { max: 100, fmt: (v) => Math.round(v) + "%", bands, hoverIdx: hiCpu });
  drawLines($("#chNet"), [{ data: col(3), color: "--c1", name: "İndirme" }, { data: col(4), color: "--c2", name: "Yükleme" }], { fmt: (v) => fmtRate(v), bands, hoverIdx: hiNet });
}
let chTip = null;
function hideChartTip() {
  chartHover = null;
  if (chTip) chTip.hidden = true;
  drawCharts();
}
function chartMove(ev) {
  if (!metrics || !metrics.history || metrics.history.length < 2) return;
  const cv = ev.currentTarget, rect = cv.getBoundingClientRect(), x = ev.clientX - rect.left;
  if (x < 38 || rect.width <= 38) { hideChartTip(); return; }
  const H = metrics.history, frac = Math.max(0, Math.min(1, (x - 38) / (rect.width - 38)));
  const idx = Math.round(frac * (H.length - 1)), row = H[idx];
  chartHover = { id: cv.id, idx };
  drawCharts();
  if (!chTip) {
    chTip = h("div", { class: "ch-tip", hidden: true });
    document.body.appendChild(chTip);
  }
  const timeStr = new Date(row[0] * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const lines = cv.id === "chCpu"
    ? [
        ["--c1", "CPU", row[1] + "%"],
        ["--c2", "Bellek", row[2] + "%"],
        ["--c3", "Disk bekleme", (row[6] ?? 0) + "%"],
      ]
    : [
        ["--c1", "İndirme", fmtRate(row[3] || 0)],
        ["--c2", "Yükleme", fmtRate(row[4] || 0)],
      ];
  chTip.replaceChildren(
    h("div", { class: "ch-tip-t" }, timeStr),
    ...lines.map(([cvar, lbl, val]) => h("div", { class: "ch-tip-r" },
      h("span", { class: "ch-tip-d", style: `background:var(${cvar})` }),
      h("span", {}, lbl),
      h("b", {}, val))),
    h("div", { class: "ch-tip-h muted" }, "Tıklayınca o anki işlemleri gör"));
  chTip.hidden = false;
  const tw = chTip.offsetWidth || 180, th = chTip.offsetHeight || 90;
  const left = ev.clientX + 14 + tw > innerWidth ? Math.max(8, ev.clientX - tw - 14) : ev.clientX + 14;
  const top = Math.max(8, Math.min(ev.clientY - 16, innerHeight - th - 8));
  chTip.style.left = left + "px";
  chTip.style.top = top + "px";
}
async function chartClick(ev) {
  if (!metrics || !metrics.history || metrics.history.length < 2) return;
  const cv = ev.currentTarget, rect = cv.getBoundingClientRect(), x = ev.clientX - rect.left;
  if (x < 38 || rect.width <= 38) return;
  const H = metrics.history, frac = Math.max(0, Math.min(1, (x - 38) / (rect.width - 38)));
  const idx = Math.round(frac * (H.length - 1)), t = H[idx][0];
  const res = await api(`/api/blackbox/at?t=${t}`).then((r) => r.json()).catch(() => null);
  document.querySelectorAll(".bb-pop").forEach((n) => n.remove());
  const snap = res && res.snapshot;
  const pop = h("div", { class: "bb-pop", style: `left:${Math.min(ev.clientX, innerWidth - 350)}px;top:${Math.min(ev.clientY + 8, innerHeight - 240)}px` },
    h("h4", {}, new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })),
    snap ? [
      h("div", { class: "muted" }, "En çok CPU kullananlar:"),
      h("ul", {}, ...(snap.procs || []).map((p) => h("li", {}, `${p.name} (${p.label}) — %${p.cpu.toFixed(1)} · ${fmtBytes(p.rss)}`))),
      (snap.groups && snap.groups.length) ? [
        h("div", { class: "muted", style: "margin-top:6px" }, "Disk grupları:"),
        h("ul", {}, ...snap.groups.map((g) => h("li", {}, `${g.label} — ${g.read_bps == null ? "bilinmiyor" : fmtBytes(g.read_bps + g.write_bps) + "/sn"}`))),
      ] : null,
    ] : h("p", { class: "muted" }, "Bu an için kayıt yok"));
  document.body.appendChild(pop);
  setTimeout(() => addEventListener("click", () => pop.remove(), { once: true }), 0);
}
for (const id of ["#chCpu", "#chNet"]) {
  const cv = $(id);
  if (!cv) continue;
  cv.style.cursor = "crosshair";
  cv.addEventListener("mousemove", chartMove);
  cv.addEventListener("mouseleave", hideChartTip);
  cv.addEventListener("click", chartClick);
}
addEventListener("resize", () => drawCharts());

/* ---------- servisler ---------- */
const palette = ["#2563eb", "#0d9488", "#7c3aed", "#db2777", "#ea580c", "#4f46e5", "#0891b2", "#65a30d"];
function skeleton(el, n = 6) { if (!el.children.length) el.replaceChildren(...Array.from({ length: n }, () => h("div", { class: "skel" }))); }
function showServices() { skeleton($("#svcGrid")); every(loadServices, 6000); if (PAGES.dockerCard) PAGES.dockerCard(); }
let svcBusy = new Set();
async function loadServices() {
  const s = await api("/api/services").then((r) => r.json()).catch(() => null); if (!s) return;
  window.LAST_SERVICES = s;
  const total = s.filter((x) => x.state !== "removed").length;
  const run = s.filter((x) => x.state === "running").length, upd = s.filter((x) => x.update === "available").length;
  $("#svMeta").textContent = `${run} / ${total} çalışıyor` + (upd ? ` · ${upd} güncelleme var` : "");
  if (svcDragging) return;   // surukleme sirasinda liste yenilenmesin
  if (svcOrder === null) svcOrder = (await getJson("/api/svcorder") || {}).order || [];
  const rank = (n) => { const i = svcOrder.indexOf(n); return i < 0 ? 1e6 : i; };
  s.sort((a, b) => rank(a.name) - rank(b.name));
  $("#svcGrid").replaceChildren(...s.map((x, i) => svcCard(x, i)));
  await cardOrder.apply($("#svcGrid"));
  applySvcFilter();
  markSeen($("#svcGrid"));
  if (window.wgTick) wgTick();
}
/* Tumu / acik / kapali suzgeci dugmeleri (Servisler ve Uygulamalar ortak) */
function filterChips(items, current, onPick) {
  return items.map(([val, label, n]) => h("button", { type: "button", class: "chip pick" + (val === current ? " on" : ""), "aria-pressed": val === current ? "true" : "false", onclick: () => onPick(val) }, `${tr(label)} (${n})`));
}
let svcFilter = "all";
/* Kartlar silinmez, yalnizca gizlenir: boylece suruklenip kaydedilen sirada hepsi kalir. Kaldirilmis servis yalnizca "Tumu"nde. */
function applySvcFilter() {
  const s = window.LAST_SERVICES || [];
  const match = { all: () => true, on: (x) => x.state === "running", off: (x) => x.state !== "running" && x.state !== "removed" };
  const byName = new Map(s.map((x) => [x.name, x]));
  let shown = 0;
  for (const card of $("#svcGrid").children) {
    const x = byName.get(card.dataset.name); if (!x) continue;
    card.hidden = !match[svcFilter](x);
    if (!card.hidden) shown++;
  }
  $("#svFilter").replaceChildren(...filterChips([["all", "Tümü", s.length], ["on", "Açık olanlar", s.filter(match.on).length], ["off", "Kapalı olanlar", s.filter(match.off).length]],
    svcFilter, (v) => { svcFilter = v; applySvcFilter(); }));
  $("#svEmpty").hidden = shown > 0 || !s.length;
}
/* Servis kartlarini fare ile surukleyip siralama; sira sunucuda saklanir */
let svcOrder = null, svcDragging = null;
{
  const grid = () => $("#svcGrid");
  document.addEventListener("dragstart", (e) => { const c = e.target.closest && e.target.closest("#svcGrid > .svc"); if (!c) return; svcDragging = c; c.classList.add("dragging"); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", c.dataset.name); });
  document.addEventListener("dragover", (e) => {
    if (!svcDragging) return; const over = e.target.closest("#svcGrid > .svc"); if (!over && !e.target.closest("#svcGrid")) return; e.preventDefault();
    if (over && over !== svcDragging) { const before = svcDragging.compareDocumentPosition(over) & Node.DOCUMENT_POSITION_FOLLOWING;   // surukledigimiz kart hedefin oncesindeyse hedefin arkasina koy
      grid().insertBefore(svcDragging, before ? over.nextSibling : over); }
  });
  document.addEventListener("dragend", async () => {
    if (!svcDragging) return; svcDragging.classList.remove("dragging"); svcDragging = null;
    svcOrder = [...grid().children].map((c) => c.dataset.name).filter(Boolean); cardOrder.apply(grid());
    const r = await postJson("/api/svcorder", { order: svcOrder }); toast(r.ok ? "Sıra kaydedildi" : r.error || "Sıra kaydedilemedi");
  });
}
function svcUrl(x) {
  // Stremio'nun sertifikasi kendi adina; ev agindaysak o adla acilir (uyari cikmaz)
  const host = x.host && x.host.startsWith(location.hostname.replace(/\./g, "-") + ".") ? x.host : location.hostname;
  return x.port && /^https?$/.test(x.scheme) ? `${x.scheme}://${host}:${x.port}${x.path || ""}` : null;
}
/* Kartta son degisiklik: "3 gün önce güncellendi: 10.10.2 → 10.10.3" (Etkinlik > Sunucudaki değişiklikler'den) */
function svcLastChange(x) {
  const c = x.last_change; if (!c) return null;
  const days = Math.floor((Date.now() / 1000 - c.t) / 86400), en = LANG === "en";
  const when = days < 1 ? (en ? "today" : "bugün") : days === 1 ? (en ? "yesterday" : "dün") : days + (en ? " days ago" : " gün önce");
  const what = c.op === "add" ? (en ? "Installed" : "kuruldu") : (en ? "Updated" : "güncellendi");
  const vers = c.op === "change" && (c.from || c.to) ? ": " + (c.image ? c.image + " " : "") + (c.from || "?") + " → " + (c.to || "?") : "";
  const el = h("a", { class: "svc-last muted small", href: "#audit", title: tr("Sunucudaki değişikliklerde göster") });
  el.textContent = (en ? what + " " + when : when + " " + what) + vers;   // tr() gecmesin: surum ve imaj adlari cevrilmez
  return el;
}
function svcCard(x, i) {
  const on = x.state === "running", busy = svcBusy.has(x.name), missing = x.state === "missing";
  const url = svcUrl(x);
  const act = (a, label, kind) => h("button", { class: "btn small " + (kind || ""), disabled: busy || missing, onclick: () => svcAction(x, a) }, label);
  const upd = x.update === "available" && x.compose, crit = upd ? svcUpdCritical(x) : "";
  const attn = crit === "vuln" ? "Ayarlar: kritik güncelleme (güvenlik açığı) var" : crit ? "Ayarlar: kritik güncelleme (büyük sürüm) var" : upd ? "Ayarlar: yeni sürüm var" : x.signups ? "Ayarlar: üyelik herkese açık" : "";   // simgedeki nokta: bakilacak bir sey var
  if (x.state === "removed") return h("div", { class: "card svc removed", style: `--i:${i}`, draggable: "true", "data-name": x.name },
    h("div", { class: "svc-top" }, svcTile(x.name, x.label),
      h("div", { class: "grow" }, h("b", { class: "ell" }, x.label), h("span", { class: "muted ell" }, x.desc)),
      h("span", { class: "state" }, h("span", { class: "dot off" }), busy ? "işleniyor" : x.never ? "kurulu değil" : "kaldırıldı")),
    h("p", { class: "muted small" }, x.never ? "Henüz kurulmadı. İstediğiniz zaman kurabilirsiniz." : "Bu servis kaldırıldı. İstediğiniz zaman geri kurabilirsiniz."),
    h("div", { class: "acts" }, h("button", { class: "btn small primary", disabled: busy, onclick: () => svcReinstall(x) }, x.never ? "Kur" : "Geri kur")));
  return h("div", { class: "card svc", style: `--i:${i}`, draggable: "true", "data-name": x.name, title: "Sıralamak için sürükleyin" },
    h("div", { class: "svc-top" }, svcTile(x.name, x.label),
      h("div", { class: "grow" }, h("b", { class: "ell" }, x.label), h("span", { class: "muted ell" }, x.desc)),
      h("span", { class: "state" }, h("span", { class: "dot " + (on ? "on" : x.state === "restarting" ? "bad" : "off") }), busy ? "işleniyor" : on ? "çalışıyor" : missing ? "yok" : "durdu")),
    h("div", { class: "res" }, on && x.cpu ? [h("span", {}, "CPU " + x.cpu), h("span", {}, "RAM " + (x.mem || "-")), x.net_io ? h("span", {}, tr("Ağ") + " " + x.net_io) : null] : h("span", {}, x.status),
      x.version ? h("span", { class: "svc-ver", title: x.image || "Sürüm" }, x.version) : null,
      x.port ? h("span", { class: "svc-port" }, x.domain ? h("a", { href: "https://" + x.domain, target: "_blank", rel: "noopener", title: "Port " + x.port }, x.domain) : "Port " + x.port) : null),
    window.wgRow ? wgRow(x) : null,
    svcLastChange(x),
    h("div", { class: "acts" },
      url && on ? h("a", { class: "btn small primary", href: url, target: "_blank", rel: "noopener" }, "Aç") : null,
      on ? act("restart", "Yeniden başlat") : act("start", "Başlat", "primary"),
      on ? act("stop", "Durdur", "danger") : null,
      svcMenuItems(x, svcCan(x)).length ? h("button", { type: "button", class: "btn small svc-gear", disabled: busy, "aria-haspopup": "dialog", "aria-label": tr(x.label) + ": " + tr("Ayarlar"), title: attn || "Ayarlar", onclick: () => svcMenu(x) }, iconSvg("set-gear"), attn ? h("span", { class: "gear-dot" + (crit ? " crit" : "") }) : null) : null));
}
$("#svCheck").onclick = async () => {
  const r = await postJson("/api/svcupdates/check", {}); if (!r.ok) { toast(r.error || "Başarısız"); return; }
  toast("Denetleniyor..."); const b = $("#svCheck"); b.disabled = true;
  for (let i = 0; i < 40; i++) { await new Promise((ok) => setTimeout(ok, 2000)); const s = await getJson("/api/svcupdates"); if (s && !s.checking) break; }
  b.disabled = false; await loadServices();
  const n = (window.LAST_SERVICES || []).filter((x) => x.update === "available").length; toast(n ? n + " serviste yeni sürüm var" : "Tüm servisler güncel");
};
async function svcNotes(x) {
  const u = x.update_info || {};
  const n = await getJson("/api/svcupdate/" + x.name + "/notes");
  if (!n) { toast("Sürüm notları alınamadı"); return; }
  const link = n.url ? h("a", { href: n.url, target: "_blank", rel: "noopener" }, n.found ? "Tümünü GitHub'da aç" : "Sürümler sayfasını aç") : null;
  const body = n.found
    ? [n.title && n.title.replace(/^v/, "") !== String(u.to || "").replace(/^v/, "") ? h("p", {}, h("b", {}, n.title)) : null, n.body ? h("pre", { class: "relnotes" }, n.body) : h("p", { class: "muted" }, "Bu sürüm için not yazılmamış."), link]
    : [h("p", { class: "muted" }, n.offline ? "GitHub'a şu an ulaşılamadı." : u.to ? "Bu sürümün notu GitHub'da bulunamadı ya da saatlik sorgu sınırı doldu." : "Bu imaj sürüm bilgisi yayınlamıyor."), link];
  await modal(x.label + (u.to ? " " + u.to : "") + " · sürüm notları", body.filter(Boolean), [{ label: "Kapat", value: "ok" }]);
}
async function svcImageUpdate(x) {
  const major = x.update_info && x.update_info.major;
  const pw = await askPassword(x.label + " güncellensin mi?", "En yeni imaj indirilir ve servis yeni sürümle yeniden başlatılır. Verileriniz korunur; birkaç dakika sürebilir." + (major ? " Büyük sürüm atlaması: ayarlar veya veriler değişebilir; önce sürüm notlarını okuyun." : "")); if (!pw) return;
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
  const qInp = h("input", { type: "search", placeholder: "Logda ara...", style: "flex:1 1 160px" });
  const errChk = h("input", { type: "checkbox" });
  const tailSel = h("select", {}, ...[300, 1000, 2000].map((n) => h("option", { value: String(n) }, `${n} satır`)));
  const liveChk = h("input", { type: "checkbox" });
  let ws = null, rawBuf = "";

  const applyFilter = () => {
    const q = qInp.value.trim().toLowerCase(), eo = errChk.checked;
    if (!q && !eo) { pre.textContent = rawBuf || "(boş)"; }
    else {
      const re = /\b(?:err(?:or)?|warn(?:ing)?|fail(?:ed)?|fatal|panic|exception|traceback|critical)\b/i;
      const lines = rawBuf.split("\n").filter((ln) => (!q || ln.toLowerCase().includes(q)) && (!eo || re.test(ln)));
      pre.textContent = lines.join("\n") || "(eşleşen satır yok)";
    }
    pre.scrollTop = pre.scrollHeight;
  };
  const loadStatic = async () => {
    const j = await api(`/api/services/${x.name}/logs?tail=${tailSel.value}`).then((r) => r.json()).catch(() => null);
    if (!ws) { rawBuf = (j && j.log) || ""; applyFilter(); }
  };
  const stop = () => { if (ws) { ws.close(); ws = null; } };
  const start = () => {
    stop(); rawBuf = ""; pre.textContent = "";
    ws = new WebSocket(`${WS}//${location.host}/ws/logs/${x.name}`);
    ws.onmessage = (m) => {
      rawBuf += m.data;
      if (rawBuf.length > 200000) rawBuf = rawBuf.slice(-150000);
      applyFilter();
    };
  };
  liveChk.onchange = () => { if (liveChk.checked) start(); else { stop(); loadStatic(); } };
  qInp.oninput = applyFilter;
  errChk.onchange = applyFilter;
  tailSel.onchange = () => { if (!liveChk.checked) loadStatic(); };
  const dlBtn = h("button", { type: "button", class: "btn small", onclick: () => {
    const qs = `tail=${tailSel.value}&q=${encodeURIComponent(qInp.value.trim())}&errors=${errChk.checked ? "1" : "0"}&download=1`;
    location.assign(`/api/services/${x.name}/logs?${qs}`);
  } }, "İndir");
  const tools = h("div", { class: "row-gap wrap", style: "margin-bottom:8px;align-items:center" },
    qInp, h("label", { class: "inline" }, errChk, " Yalnızca hatalar"), tailSel, dlBtn);
  const live = h("label", { class: "inline", style: "margin-bottom:8px" }, liveChk, " Canlı takip (yeni satırlar anında görünür)");
  const p = modal(x.label + " logları", [tools, live, pre], [{ label: "Kapat", value: "x" }]);
  loadStatic();
  await p; stop();
}
async function openSvcDetails(x) {
  const [insp, cfg, rbRes] = await Promise.all([
    api(`/api/services/${x.name}/inspect`).then((r) => r.ok ? r.json() : null).catch(() => null),
    x.compose ? api(`/api/services/${x.name}/config`).then((r) => r.ok ? r.json() : null).catch(() => null) : Promise.resolve(null),
    x.compose ? api("/api/svcrollback").then((r) => r.ok ? r.json() : null).catch(() => null) : Promise.resolve(null),
  ]);
  if (!insp) { toast("Konteyner bilgisi alınamadı."); return; }
  const rbInfo = rbRes && rbRes.items && rbRes.items[x.name] && rbRes.items[x.name].available ? rbRes.items[x.name] : null;

  let curTab = "inspect";
  const bodyBox = h("div", {});
  let envInputs = [], yamlTa = null, applyChk = null;

  const renderTab = () => {
    if (curTab === "inspect") {
      const healthEl = insp.health ? h("div", { class: "tk-det" },
        h("div", {}, h("b", {}, "Sağlık (healthcheck): "), insp.health.status || "-"),
        ...(insp.health.logs || []).slice(-2).map((l) => h("div", { class: "muted small" }, `[${l.exit}] ${l.out}`))) : null;
      bodyBox.replaceChildren(
        h("div", { class: "tk-det" },
          h("div", {}, h("b", {}, "İmaj: "), document.createTextNode(insp.image || "-")),
          h("div", {}, h("b", {}, "Yeniden başlatma: "), `${insp.restart_policy || "-"} (${insp.restart_count} kez)`),
          h("div", {}, h("b", {}, "Son çıkış kodu: "), String(insp.exit_code), insp.oom_killed ? [" ", h("span", { class: "badge bad" }, "OOMKilled")] : null),
          x.net_io ? h("div", {}, h("b", {}, tr("Ağ") + " I/O: "), x.net_io) : null,
          x.block_io ? h("div", {}, h("b", {}, "Disk I/O: "), x.block_io) : null,
          x.pids ? h("div", {}, h("b", {}, "Süreç (PIDs): "), String(x.pids)) : null,
          insp.ports.length ? h("div", {}, h("b", {}, "Portlar: "), insp.ports.join(", ")) : null),
        healthEl,
        insp.networks.length ? [h("h4", { class: "svc-subh" }, "Ağlar"), h("ul", { class: "tk-culp" }, ...insp.networks.map((n) => h("li", {}, `${n.name}: ${n.ip || "-"} (ağ geçidi ${n.gateway || "-"})`)))] : null,
        insp.mounts.length ? [h("h4", { class: "svc-subh" }, "Bağlı klasörler (Mounts)"),
          h("div", { class: "scroll" }, h("table", { class: "mini" },
            h("thead", {}, h("tr", {}, ...["Kaynak", "Hedef", "Mod"].map((t) => h("th", {}, t)))),
            h("tbody", {}, ...insp.mounts.map((m) => h("tr", {}, h("td", {}, document.createTextNode(m.source)), h("td", {}, document.createTextNode(m.dest)), h("td", {}, m.rw ? "rw" : "ro"))))))] : null,
        insp.env.length ? [h("h4", { class: "svc-subh" }, "Ortam değişkenleri"),
          h("div", { class: "scroll", style: "max-height:150px" }, h("table", { class: "mini" },
            h("tbody", {}, ...insp.env.map((e) => h("tr", {}, h("td", {}, h("code", {}, e.key)), h("td", {}, e.masked ? h("span", { class: "muted" }, "(gizli)") : document.createTextNode(e.value)))))))] : null);
      return;
    }

    const envList = h("div", { class: "svc-env" });
    envInputs = [];
    const addEnvRow = (k, v, masked) => {
      const ki = h("input", { type: "text", value: k || "", placeholder: "ANAHTAR" });
      const vi = h("input", { type: masked ? "password" : "text", value: v || "", placeholder: masked ? "(kayıtlı; değiştirmek için yazın)" : "değer", autocomplete: "off" });
      envInputs.push([ki, vi]);
      envList.append(h("div", { class: "svc-env-row" }, ki, vi));
    };
    (cfg.env || []).forEach((e) => addEnvRow(e.key, e.value, e.masked));
    yamlTa = h("textarea", { class: "tk-yaml", rows: "10", spellcheck: "false" }, cfg.compose_yaml || "");
    applyChk = h("input", { type: "checkbox", checked: true });
    bodyBox.replaceChildren(
      ...(cfg.warns || []).map((w) => h("div", { class: "callout warn" }, h("span", {}, w))),
      h("div", { class: "muted small", style: "margin-bottom:6px" }, `Proje: ${cfg.project} · Klasör: ${cfg.working_dir}`),
      h("h4", { class: "svc-subh" }, ".env değişkenleri"),
      envList,
      h("button", { type: "button", class: "btn small ghost", style: "margin-top:6px", onclick: () => addEnvRow("", "", false) }, "+ Değişken ekle"),
      h("details", { style: "margin-top:10px" },
        h("summary", { style: "cursor:pointer" }, h("b", {}, cfg.compose_file || "docker-compose.yml")),
        yamlTa),
      h("label", { class: "inline", style: "margin-top:10px" }, applyChk, " Kaydedince servisi yeniden başlat (up -d)"));
  };

  const tabBar = cfg && cfg.compose ? h("div", { class: "tabs row-gap", style: "margin-bottom:10px" },
    h("button", { type: "button", class: "btn small primary", onclick: (ev) => { curTab = "inspect"; ev.target.className = "btn small primary"; ev.target.nextSibling.className = "btn small ghost"; renderTab(); } }, "İnceleme"),
    h("button", { type: "button", class: "btn small ghost", onclick: (ev) => { curTab = "config"; ev.target.className = "btn small primary"; ev.target.previousSibling.className = "btn small ghost"; renderTab(); } }, "Ayar / .env")) : null;

  renderTab();
  const acts = [
    ...(rbInfo ? [{ label: "Önceki sürüme dön", value: "rollback", kind: "danger" }] : []),
    ...(cfg && cfg.compose ? [{ label: "Ayarları kaydet", value: "save", kind: "primary" }] : []),
    { label: "Kapat", value: "close" },
  ];
  const choice = await modal(`${x.label} — Detay`, [tabBar, bodyBox], acts);
  if (choice === "rollback") {
    const pw = await askPassword(`${x.label} önceki sürüme döndürülsün mü?`, `Güncelleme öncesi imaja (${rbInfo.prev_ref}) geri dönülür.`);
    if (!pw) return;
    toast("Geri alınıyor...");
    const r = await postJson(`/api/svcrollback/${x.name}`, { password: pw });
    toast(r.ok ? `${x.label}: önceki sürüme döndürüldü` : (r.error || "Geri alma başarısız"));
    loadServices();
    return;
  }
  if (choice !== "save") return;

  const envPayload = envInputs.map(([k, v]) => ({ key: k.value.trim(), value: v.value })).filter((e) => e.key);
  const pw = await askPassword(`${x.label} ayarları kaydedilsin mi?`, "Yapılandırma doğrulanır; hatalıysa otomatik geri alınır.");
  if (!pw) return;
  const r = await postJson(`/api/services/${x.name}/config`, {
    env: envPayload,
    compose_yaml: yamlTa ? yamlTa.value : null,
    apply: applyChk ? applyChk.checked : true,
    password: pw,
  });
  if (!r.ok) { toast(r.error || "Kaydedilemedi"); return; }
  if (!r.applying) { toast("Ayarlar kaydedildi"); return; }
  toast("Doğrulandı, uygulanıyor..."); svcBusy.add(x.name); loadServices();
  for (let i = 0; i < 120; i++) {
    await new Promise((ok) => setTimeout(ok, 3000));
    const st = await getJson(`/api/services/${x.name}/config-state`);
    if (st && st.state !== "running") {
      svcBusy.delete(x.name);
      toast(st.state === "done" ? `${x.label}: uygulandı` : `Hata: ${(st.out || "").slice(-120)}`);
      loadServices();
      return;
    }
  }
  svcBusy.delete(x.name);
}

/* ---------- terminal ---------- */
let term, fit, tws, tro;
function showTerminal() {
  if (!term) initTerm(); else { fit.fit(); term.focus(); }
  const go = () => { if (window.__termPrefill) { term.paste(window.__termPrefill); window.__termPrefill = null; } };
  if (!tws || tws.readyState > 1) { termConnect(); setTimeout(go, 900); } else go();
}
const TERM_THEMES = {
  nextloom: { name: "NextLoom", t: { background: "#0b0f16", foreground: "#d6deeb", cursor: "#4c8dff", selectionBackground: "#2b4a7a" } },
  dracula: { name: "Dracula", t: { background: "#282a36", foreground: "#f8f8f2", cursor: "#f8f8f0", selectionBackground: "#44475a", black: "#21222c", red: "#ff5555", green: "#50fa7b", yellow: "#f1fa8c", blue: "#bd93f9", magenta: "#ff79c6", cyan: "#8be9fd", white: "#f8f8f2", brightBlack: "#6272a4", brightRed: "#ff6e6e", brightGreen: "#69ff94", brightYellow: "#ffffa5", brightBlue: "#d6acff", brightMagenta: "#ff92df", brightCyan: "#a4ffff", brightWhite: "#ffffff" } },
  nord: { name: "Nord", t: { background: "#2e3440", foreground: "#d8dee9", cursor: "#d8dee9", selectionBackground: "#434c5e", black: "#3b4252", red: "#bf616a", green: "#a3be8c", yellow: "#ebcb8b", blue: "#81a1c1", magenta: "#b48ead", cyan: "#88c0d0", white: "#e5e9f0", brightBlack: "#4c566a", brightRed: "#bf616a", brightGreen: "#a3be8c", brightYellow: "#ebcb8b", brightBlue: "#81a1c1", brightMagenta: "#b48ead", brightCyan: "#8fbcbb", brightWhite: "#eceff4" } },
  monokai: { name: "Monokai", t: { background: "#272822", foreground: "#f8f8f2", cursor: "#f8f8f0", selectionBackground: "#49483e", black: "#272822", red: "#f92672", green: "#a6e22e", yellow: "#f4bf75", blue: "#66d9ef", magenta: "#ae81ff", cyan: "#a1efe4", white: "#f8f8f2", brightBlack: "#75715e", brightRed: "#f92672", brightGreen: "#a6e22e", brightYellow: "#f4bf75", brightBlue: "#66d9ef", brightMagenta: "#ae81ff", brightCyan: "#a1efe4", brightWhite: "#f9f8f5" } },
  solarized: { name: "Solarized Dark", t: { background: "#002b36", foreground: "#93a1a1", cursor: "#93a1a1", selectionBackground: "#073642", black: "#073642", red: "#dc322f", green: "#859900", yellow: "#b58900", blue: "#268bd2", magenta: "#d33682", cyan: "#2aa198", white: "#eee8d5", brightBlack: "#586e75", brightRed: "#cb4b16", brightGreen: "#586e75", brightYellow: "#657b83", brightBlue: "#839496", brightMagenta: "#6c71c4", brightCyan: "#93a1a1", brightWhite: "#fdf6e3" } },
  light: { name: "Açık", t: { background: "#fbfbfd", foreground: "#24292f", cursor: "#2563eb", selectionBackground: "#bcd3fb", black: "#24292f", red: "#cf222e", green: "#116329", yellow: "#9a6700", blue: "#0550ae", magenta: "#8250df", cyan: "#1b7c83", white: "#6e7781", brightBlack: "#57606a", brightRed: "#a40e26", brightGreen: "#1a7f37", brightYellow: "#633c01", brightBlue: "#218bff", brightMagenta: "#a475f9", brightCyan: "#3192aa", brightWhite: "#8c959f" } },
};
const TERM_FONTS = { default: ["Sistem (varsayılan)", 'ui-monospace, "Cascadia Mono", Consolas, Menlo, monospace'], cascadia: ["Cascadia Code", '"Cascadia Code", "Cascadia Mono", Consolas, monospace'], jetbrains: ["JetBrains Mono", '"JetBrains Mono", "Fira Code", Consolas, monospace'], courier: ["Courier New", '"Courier New", Courier, monospace'] };
const termPref = {
  size: +(store.get("hl_term_size") || 14), auto: store.get("hl_term_auto") !== "0",
  theme: TERM_THEMES[store.get("hl_term_theme")] ? store.get("hl_term_theme") : "nextloom",
  cursor: ["block", "bar", "underline"].includes(store.get("hl_term_cursor")) ? store.get("hl_term_cursor") : "block",
  blink: store.get("hl_term_blink") !== "0",
  font: TERM_FONTS[store.get("hl_term_font")] ? store.get("hl_term_font") : "default",
};
let termCtrl = false, termAlt = false;   // mobil tus cubugundaki yapisan Ctrl/Alt
function termSend(str) { if (tws && tws.readyState === 1) tws.send(new TextEncoder().encode(str)); }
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
  catch { toast("Tarayıcı panoyu okumaya izin vermedi: Ctrl+Shift+V ile yapıştırın"); }
  term.focus();
}
function termSetFont(d) { termPref.size = Math.max(10, Math.min(28, termPref.size + d)); store.set("hl_term_size", String(termPref.size)); if (term) { term.options.fontSize = termPref.size; fit.fit(); sendResize(); } }
function termApplyLook() {
  const th = TERM_THEMES[termPref.theme].t;
  term.options.theme = th; term.options.cursorStyle = termPref.cursor; term.options.cursorBlink = termPref.blink;
  term.options.cursorWidth = 2; term.options.cursorInactiveStyle = "outline"; term.options.fontFamily = TERM_FONTS[termPref.font][1];
  const box = $("#term"); box.style.background = th.background;
  try { fit.fit(); sendResize(); } catch { /* gizliyken olculemez */ }
}
const TERM_KEYS = [   // [etiket, gonderilecek | "ctrl" | "alt", ipucu]
  ["Esc", "\x1b"], ["Tab", "\t"], ["Ctrl", "ctrl", "Sonraki harfle birlikte Ctrl olarak gönderilir"], ["Alt", "alt", "Sonraki tuşla birlikte Alt olarak gönderilir"],
  ["↑", "\x1b[A"], ["↓", "\x1b[B"], ["←", "\x1b[D"], ["→", "\x1b[C"], ["Home", "\x1b[H"], ["End", "\x1b[F"], ["PgUp", "\x1b[5~"], ["PgDn", "\x1b[6~"],
  ["^C", "\x03", "Çalışan komutu durdurur (Ctrl+C)"], ["^D", "\x04", "Oturumu kapatır / giriş sonu (Ctrl+D)"], ["^Z", "\x1a", "Komutu arka plana atar (Ctrl+Z)"], ["^L", "\x0c", "Ekranı temizler (Ctrl+L)"],
  ["|", "|"], ["/", "/"], ["~", "~"], ["-", "-"],
];
function termKeyState() { document.querySelectorAll("#termKeys button").forEach((x, i) => { const v = TERM_KEYS[i][1]; if (v === "ctrl") x.classList.toggle("on", termCtrl); if (v === "alt") x.classList.toggle("on", termAlt); }); }
function initTermKeys() {
  const btns = TERM_KEYS.map(([label, val, tip]) => {
    const b = h("button", { class: "btn ghost small", type: "button", title: tip || label }, label);
    b.addEventListener("pointerdown", (e) => e.preventDefault());   // klavye kapanmasin, odak terminalde kalsin
    b.onclick = () => {
      if (val === "ctrl") termCtrl = !termCtrl; else if (val === "alt") termAlt = !termAlt;
      else { termSend((termAlt ? "\x1b" : "") + val); termAlt = false; termCtrl = false; }
      termKeyState(); term.focus();
    };
    return b;
  });
  $("#termKeys").replaceChildren(...btns);
}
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
  const th = $("#termTheme"); th.replaceChildren(...Object.entries(TERM_THEMES).map(([k, v]) => h("option", { value: k }, v.name))); th.value = termPref.theme;
  th.onchange = () => { termPref.theme = th.value; store.set("hl_term_theme", th.value); termApplyLook(); term.focus(); };
  const cu = $("#termCursor"); cu.value = termPref.cursor; cu.onchange = () => { termPref.cursor = cu.value; store.set("hl_term_cursor", cu.value); termApplyLook(); term.focus(); };
  const bl = $("#termBlink"); bl.checked = termPref.blink; bl.onchange = () => { termPref.blink = bl.checked; store.set("hl_term_blink", bl.checked ? "1" : "0"); termApplyLook(); term.focus(); };
  const fo = $("#termFont"); fo.replaceChildren(...Object.entries(TERM_FONTS).map(([k, v]) => h("option", { value: k }, v[0]))); fo.value = termPref.font;
  fo.onchange = () => { termPref.font = fo.value; store.set("hl_term_font", fo.value); termApplyLook(); term.focus(); };
  $("#termFull").onclick = () => { const box = $("#v-terminal"); if (document.fullscreenElement) document.exitFullscreen(); else if (box.requestFullscreen) box.requestFullscreen().catch(() => toast("Tam ekran açılamadı")); else toast("Tam ekran bu tarayıcıda desteklenmiyor"); };
  document.addEventListener("fullscreenchange", () => { if (cur === "terminal") setTimeout(() => { fit.fit(); sendResize(); }, 120); });
  initTermKeys();
}
function initTerm() {
  term = new Terminal({ fontFamily: TERM_FONTS[termPref.font][1], fontSize: termPref.size, cursorBlink: termPref.blink, cursorStyle: termPref.cursor, scrollback: 10000, rightClickSelectsWord: true, theme: TERM_THEMES[termPref.theme].t });
  fit = new FitAddon.FitAddon(); term.loadAddon(fit); term.open($("#term"));
  term.onData((d) => {
    if (termCtrl && d.length === 1) { const c = d.toUpperCase().charCodeAt(0); if (c >= 64 && c <= 95) d = String.fromCharCode(c - 64); }   // Ctrl tusu yapisik: Ctrl+<harf>
    if (termAlt) d = "\x1b" + d;
    if (termCtrl || termAlt) { termCtrl = false; termAlt = false; termKeyState(); }
    termSend(d);
  });
  term.onBinary((d) => { if (tws && tws.readyState === 1) tws.send(Uint8Array.from(d, (c) => c.charCodeAt(0))); });
  initTermTools(); termApplyLook();
  // Fareyle secince otomatik kopyala (sunucudan bilgisayara kopyalama)
  $("#term").addEventListener("mouseup", () => { if (termPref.auto) { const s = term.getSelection(); if (s) termClip(s); } });
  // Klavye: butun Ctrl+<tus> kombinasyonlari (Ctrl+C, Ctrl+V, Ctrl+Z, Ctrl+R...) dogrudan sunucudaki kabuga gider.
  // Yalnizca Ctrl+Shift+C kopyalar; Ctrl+Shift+V / Shift+Insert tarayicinin kendi yapistirmasina birakilir (xterm yapistirmayi kendisi isler, cift yapistirma olmaz).
  term.attachCustomKeyEventHandler((e) => {
    if (e.type !== "keydown") return true;
    const k = e.key.toLowerCase();
    if (e.ctrlKey && e.shiftKey && !e.altKey && k === "c") { e.preventDefault(); const s = term.getSelection(); if (s) termClip(s).then((ok) => toast(ok ? "Kopyalandı" : "Kopyalanamadı")); return false; }
    if (e.ctrlKey && e.shiftKey && !e.altKey && k === "v") return false;
    if (e.shiftKey && !e.ctrlKey && !e.altKey && k === "insert") return false;
    if (e.ctrlKey && !e.shiftKey && !e.altKey && k === "insert") { e.preventDefault(); const s = term.getSelection(); if (s) termClip(s); return false; }
    return true;
  });
  // Sag tik: secili metin varsa kopyala, yoksa yapistir
  $("#term").addEventListener("contextmenu", (e) => { e.preventDefault(); const s = term.getSelection(); if (s) { termClip(s).then(() => toast("Kopyalandı")); term.clearSelection(); } else termPasteNow(); });
  tro = new ResizeObserver(() => { if (cur === "terminal") { fit.fit(); sendResize(); } }); tro.observe($("#term"));
  if (window.visualViewport) visualViewport.addEventListener("resize", () => { document.documentElement.style.setProperty("--vvh", visualViewport.height + "px"); });   // iPhone klavyesi acilinca terminal kisalir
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
  if ($("#scrSrc").value === "rdp") return;
  api("/api/info").then((r) => r.json()).then((i) => { $("#scrMeta").textContent = i.vnc ? "Ekran paylaşımı hazır" : "Ekran paylaşımı kapalı (x11vnc çalışmıyor)"; }).catch(() => {});
  if (!rfb) scrConnect();
}
async function scrConnect() {
  if (rfb) { try { rfb.disconnect(); } catch { /* yok say */ } rfb = null; }
  const box = $("#screen"); box.replaceChildren(h("p", { class: "muted center" }, "Bağlanıyor..."));
  const viaRdp = $("#scrSrc").value === "rdp";
  if (viaRdp) {
    const r = await postJson("/api/screen/rdp/start", {});
    if (!r.ok) { box.replaceChildren(h("p", { class: "muted center pad" }, r.error || "RDP oturumu açılamadı.", h("br"), h("button", { class: "btn small primary", onclick: scrConnect }, "Tekrar dene"))); return; }
  }
  const target = h("div", { style: "width:100%;height:100%" }); box.replaceChildren(target);
  rfb = new RFB(target, `${WS}//${location.host}/ws/vnc` + (viaRdp ? "?src=rdp" : ""));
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
$("#scrSrc").onchange = () => { if (rfb) { try { rfb.disconnect(); } catch { /* yok say */ } rfb = null; } $("#scrStatus").hidden = $("#scrSrc").value === "rdp"; scrConnect(); };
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
  $("#crumbs").replaceChildren(h("a", { onclick: () => loadFiles("") }, (j.disks || []).some((d) => d.name && d.name === parts[0]) ? "Dosyalar" : "downloads"), ...parts.flatMap((x, i) => [" / ", h("a", { onclick: () => loadFiles(parts.slice(0, i + 1).join("/")) }, document.createTextNode(x))]));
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
  box.addEventListener("click", async (e) => {
    const act = e.target.dataset && e.target.dataset.act; if (!act) return;
    try { const r = await window.pywebview.api[act](); toast(act === "wake" && !r ? "Uyandırılamadı: bu sunucunun MAC adresi kayıtlı değil." : { rdp: "Uzak Masaüstü açılıyor", mount: "Parola penceresi açıldı", wake: "Uyandırma paketi gönderildi" }[act]); } catch { toast("İşlem başarısız"); }
  });
});


/* ---------- dalga (ripple) efekti ---------- */
document.addEventListener("pointerdown", (e) => {
  const b = e.target.closest && e.target.closest(".btn"); if (!b || b.disabled || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const r = b.getBoundingClientRect(), d = Math.max(r.width, r.height), s = h("span", { class: "ripple", style: `width:${d}px;height:${d}px;left:${e.clientX - r.left - d / 2}px;top:${e.clientY - r.top - d / 2}px` });
  b.append(s); setTimeout(() => s.remove(), 650);
});

/* Tablo hucrelerine sutun basligini yaz (telefonda satirlar "etiket: deger" kartina donusur; bkz. styles.css) */
function labelTables() {
  document.querySelectorAll("#app table").forEach((t) => {
    const ths = [...t.querySelectorAll("thead th")].map((x) => x.textContent.trim()); if (!ths.length) return;
    t.querySelectorAll("tbody tr").forEach((tr) => [...tr.children].forEach((td, i) => { if (ths[i] && td.colSpan <= 1 && td.dataset.label !== ths[i]) td.dataset.label = ths[i]; }));
  });
}
/* Parola kutularina "Goster / Gizle" dugmesi ekler (giris, ayarlar, onay pencereleri) */
function addPwToggle() {
  document.querySelectorAll("input[type=password]:not([data-pw])").forEach((inp) => {
    inp.dataset.pw = "1";
    const wrap = h("span", { class: "pwwrap" });
    const EYE = "M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z", EYE_OFF = "M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM4 4l16 16";
    const b = h("button", { type: "button", class: "pwtoggle", "aria-label": "Parolayı göster veya gizle", title: "Göster / gizle", tabindex: "-1" }, svgIcon(EYE));
    b.onclick = () => { const show = inp.type === "password"; inp.type = show ? "text" : "password"; b.replaceChildren(svgIcon(show ? EYE_OFF : EYE)); inp.focus(); };
    inp.replaceWith(wrap); wrap.append(inp, b);
  });
}
{ let q = 0; const run = () => { if (!q) q = requestAnimationFrame(() => { q = 0; labelTables(); addPwToggle(); }); }; new MutationObserver(run).observe(document.body, { childList: true, subtree: true }); run(); }
