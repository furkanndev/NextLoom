"use strict";
/* Ctrl+K komut paleti: sayfaya git, servisi ac / baslat / durdur / yeniden baslat, loglarina bak. */

/* ---------- arama (DOM'suz; tests/test_cmdk.py Node ile dener) ---------- */
const CMDK_FOLD = { "ı": "i", "ş": "s", "ğ": "g", "ç": "c", "ö": "o", "ü": "u", "â": "a", "î": "i", "û": "u" };
// "İ".toLowerCase() iki karakter uretir (i + birlesen nokta); once sade harfe cevrilir
const cmdkFold = (s) => String(s || "").replace(/[İI]/g, "i").toLowerCase().replace(/[ışğçöüâîû]/g, (c) => CMDK_FOLD[c]);

/* Her sozcuk ogede gecmeli. Ad basi > sozcuk basi > sozcuk ici; esitlikte ilk sira korunur. -1: eslesmedi */
function cmdkScore(item, words) {
  const name = cmdkFold(item.label), all = cmdkFold([item.label, item.action, ...(item.keys || [])].filter(Boolean).join(" "));
  let score = 0;
  for (const w of words) {
    if (name.startsWith(w)) score += 4;
    else if (all.split(/[^a-z0-9]+/).some((p) => p.startsWith(w))) score += 2;
    else if (all.includes(w)) score += 1;
    else return -1;
  }
  return score;
}
function cmdkFilter(items, query, limit = 40) {
  const words = cmdkFold(query).split(/\s+/).filter(Boolean);
  if (!words.length) return items.filter((x) => x.top).slice(0, limit);
  return items.map((x, i) => ({ x, i, s: cmdkScore(x, words) })).filter((r) => r.s >= 0)
    .sort((a, b) => b.s - a.s || a.i - b.i).slice(0, limit).map((r) => r.x);
}

/* ---------- pencere ---------- */
{
  let services = [], shown = [], sel = 0, picked = false;
  const input = h("input", { type: "text", role: "combobox", "aria-expanded": "true", "aria-controls": "cmdkList", "aria-autocomplete": "list", "aria-label": "Komut ara", placeholder: "Sayfa, servis veya işlem ara...", autocomplete: "off", spellcheck: "false" });
  const list = h("div", { id: "cmdkList", role: "listbox", "aria-label": "Komutlar" });
  const dlg = h("dialog", { id: "cmdk", "aria-label": "Komut paleti" }, input, list,
    h("div", { class: "cmdk-foot muted small" }, h("span", {}, "↑ ↓ seç"), h("span", {}, "Enter çalıştır"), h("span", {}, "Esc kapat")));
  document.body.append(dlg);

  const goPage = (id) => { location.hash = "#" + id; };
  // Kart dugmesinin aksine tek Enter ile calisir: durdurma her zaman sorulur (kritik servisi svcAction kendisi sorar)
  const stopSvc = async (x) => { if (x.critical || await confirmBox(x.label + " durdurulsun mu?", "Yeniden başlatana kadar bu servise erişilemez.", "Durdur")) svcAction(x, "stop"); };

  function items() {
    const out = NAV.flatMap((g) => g.items.map(([id, label]) => ({ label: tr(label), action: tr("Sayfaya git"), keys: [label, id], top: true, icon: () => iconSvg(id), run: () => goPage(id) })));
    for (const x of services) {
      if (x.state === "removed" || x.state === "missing" || svcBusy.has(x.name)) continue;
      const on = x.state === "running", url = svcUrl(x);
      const add = (action, run, top) => out.push({ label: x.label, action: tr(action), keys: [x.name, action], top, icon: () => svcTile(x.name, x.label), run });
      if (on && url) add("Aç", () => window.open(url, "_blank", "noopener"), true);
      if (on) { add("Yeniden başlat", () => svcAction(x, "restart")); add("Durdur", () => stopSvc(x)); }
      else add("Başlat", () => svcAction(x, "start"));
      add("Loglar", () => showLogs(x));
    }
    return out;
  }
  function mark(i) {
    sel = i;
    [...list.children].forEach((e, n) => { if (e.id) e.setAttribute("aria-selected", n === i ? "true" : "false"); });
    const e = shown.length ? list.children[i] : null;
    if (e) { input.setAttribute("aria-activedescendant", e.id); e.scrollIntoView({ block: "nearest" }); } else input.removeAttribute("aria-activedescendant");
  }
  function render() {
    shown = cmdkFilter(items(), input.value);
    list.replaceChildren(...(shown.length ? shown.map((x, i) => h("div", { class: "cmdk-row", id: "cmdk-" + i, role: "option", onclick: () => pick(i), onmousemove: () => { if (sel !== i) mark(i); } },
      x.icon(), h("b", { class: "ell" }, x.label), h("span", { class: "muted" }, x.action))) : [h("p", { class: "muted center" }, "Eşleşen komut yok.")]));
    mark(0);
  }
  function pick(i) { const x = shown[i]; if (!x || picked) return; picked = true; dlg.close(); x.run(); }
  async function open() {
    if ($("#app").hidden || document.querySelector("dialog[open]")) return;
    picked = false; input.value = ""; render(); dlg.showModal(); input.focus();
    if (!SERVER.caps.docker) return;
    const s = await api("/api/services").then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (!s) return;
    services = s;
    if (!dlg.open) return;
    const keep = shown[sel]; render();   // liste yenilenince secili satir kaymasin
    const i = keep ? shown.findIndex((x) => x.label === keep.label && x.action === keep.action) : -1;
    if (i > 0) mark(i);
  }

  input.addEventListener("input", render);
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    const n = shown.length;
    if (e.key === "Enter") { e.preventDefault(); if (!e.repeat) pick(sel); }
    else if (n && e.key === "ArrowDown") { e.preventDefault(); mark((sel + 1) % n); }
    else if (n && e.key === "ArrowUp") { e.preventDefault(); mark((sel + n - 1) % n); }
  });
  document.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || e.key.toLowerCase() !== "k") return;
    // Terminalde Ctrl+K satiri siler, uzak ekranda karsi bilgisayara gider: orada menudeki dugme kullanilir
    if (e.target.closest && e.target.closest(".xterm, #screen")) return;
    e.preventDefault();
    if (dlg.open) dlg.close(); else open();
  });
  $("#cmdkBtn").onclick = open;
  window.openCmdk = open;
}
