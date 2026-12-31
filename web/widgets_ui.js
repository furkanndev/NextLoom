"use strict";
/* Servis kartlarinda canli bilgi (widget). Veriyi /api/widgets verir; kartlar 6 sn'de bir yeniden cizilir,
   widget verisi en fazla 30 sn'de bir istenir ve kart cizilirken onbellekten okunur. */
const WG = { data: {}, at: 0, busy: false };
const wgT = (tr, en) => (LANG === "en" ? en : tr);
const wgNum = (n) => new Intl.NumberFormat(LANG === "en" ? "en-US" : "tr-TR", { maximumFractionDigits: 1 }).format(n);
function wgValue(it) {
  if (it.u === "bytes") return fmtBytes(it.v);
  if (it.u === "bps") return fmtBytes(it.v) + "/s";
  if (it.u === "%") return LANG === "en" ? wgNum(it.v) + "%" : "%" + wgNum(it.v);
  return wgNum(it.v) + (it.of != null ? " / " + wgNum(it.of) : "");
}
const WG_ERR = {
  auth: ["Giriş bilgisi kabul edilmedi", "The sign-in details were not accepted"],
  down: ["Uygulamaya ulaşılamadı", "The app could not be reached"],
  bad: ["Uygulama beklenmeyen bir cevap verdi", "The app gave an unexpected answer"],
};
const wgErr = (code) => wgT(...(WG_ERR[code] || WG_ERR.bad));

/* Kartin icindeki satir. Kurulmamissa kucuk bir "ekle" dugmesi, hata varsa tiklanabilir bir uyari. */
/* Ilk satirin son olcumleri: kucuk cizgi grafik (eksen yok, yalnizca egilim). */
function wgSpark(vals) {
  const NS = "http://www.w3.org/2000/svg", W = 64, H = 18;
  const lo = Math.min(...vals), hi = Math.max(...vals), span = hi - lo || 1;
  const pts = vals.map((v, i) => `${(i * W / (vals.length - 1)).toFixed(1)},${(H - 2 - (v - lo) / span * (H - 4)).toFixed(1)}`).join(" ");
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("class", "wg-spark"); svg.setAttribute("aria-hidden", "true");
  const pl = document.createElementNS(NS, "polyline");
  pl.setAttribute("points", pts);
  svg.append(pl);
  return svg;
}
const wgReadOnly = () => window.ROLE === "viewer";
function wgRow(x) {
  const d = WG.data[x.name];
  const box = h("div", { class: "svc-wg", "data-wg": x.name });
  if (!d || d.off || d.stopped || x.state !== "running" || (d.setup && wgReadOnly())) { box.hidden = true; return box; }
  if (d.setup) {
    box.append(h("button", { type: "button", class: "wg-add", onclick: () => wgDialog(x) }, "+ " + wgT("Canlı bilgi ekle", "Add live info")));
    return box;
  }
  if (d.error) {
    box.append(wgReadOnly() ? h("span", { class: "wg-err" }, wgErr(d.error))
      : h("button", { type: "button", class: "wg-err", title: wgT("Ayarları aç", "Open settings"), onclick: () => wgDialog(x) }, wgErr(d.error)));
    return box;
  }
  for (const it of d.items || []) box.append(h("span", { class: "wg-it" }, h("b", {}, wgValue(it)), h("small", {}, LANG === "en" ? it.en : it.k)));
  if (Array.isArray(d.hist) && d.hist.length >= 3) {
    const sp = wgSpark(d.hist);
    box.append(h("span", { class: "wg-it wg-trend", title: wgT("Son ölçümler: ", "Recent readings: ") + (LANG === "en" ? d.items[0].en : d.items[0].k) }, sp));
  }
  return box;
}

/* Yalnizca widget satirlarini yeniler: kartlarin geri kalanina dokunmaz. */
function wgPaint() {
  const s = window.LAST_SERVICES || [];
  for (const x of s) {
    const old = document.querySelector(`#svcGrid .svc-wg[data-wg="${CSS.escape(x.name)}"]`);
    if (old) old.replaceWith(wgRow(x));
  }
}
async function wgTick(force) {
  if (WG.busy || (!force && Date.now() - WG.at < 30000)) return;
  WG.busy = true;
  try {
    const d = await getJson("/api/widgets");
    if (d) { WG.data = d; WG.at = Date.now(); wgPaint(); }
  } finally { WG.busy = false; }
}

async function wgDialog(x) {
  const c = await getJson("/api/widgets/" + encodeURIComponent(x.name));
  if (!c) { toast(wgT("Ayarlar alınamadı", "Could not load the settings")); return; }
  const inputs = {};
  const rows = c.fields.map((f) => {
    const el = h("input", { type: f.secret ? "password" : "text", autocomplete: "off", spellcheck: "false", value: f.secret ? "" : f.value || "",
      placeholder: f.secret && f.set ? wgT("Kayıtlı (değiştirmek için yazın)", "Saved (type to change)") : f.optional ? wgT("İsteğe bağlı", "Optional") : "" });
    inputs[f.id] = el;
    return h("label", { class: "fld" }, h("span", {}, LANG === "en" ? f.en : f.label), el);
  });
  const off = h("input", { type: "checkbox" }); off.checked = !!c.off;
  const clear = h("input", { type: "checkbox" });
  const body = [
    h("p", { class: "muted small" }, wgT("Kartta bu uygulamadan birkaç canlı sayı gösterilir. Panel yalnızca okur, uygulamada hiçbir şeyi değiştirmez.",
      "A few live numbers from this app are shown on its card. The panel only reads; it changes nothing in the app.")),
    h("p", { class: "small" }, LANG === "en" ? c.help[1] : c.help[0]),
    ...rows,
    h("label", { class: "chk" }, off, " " + wgT("Kartta gösterme", "Don't show on the card")),
    c.fields.some((f) => f.set) ? h("label", { class: "chk" }, clear, " " + wgT("Kayıtlı bilgileri sil", "Delete the saved details")) : null,
    h("p", { class: "muted small" }, wgT("Bilgiler yalnızca sunucuda saklanır ve tarayıcıya geri gönderilmez.", "The details are kept on the server only and never sent back to the browser.")),
  ].filter(Boolean);
  let result = null;
  const ok = await formDialog(x.label + ": " + wgT("Canlı bilgi", "Live info"), body, wgT("Kaydet", "Save"), "primary", async (password) => {
    const values = Object.fromEntries(Object.entries(inputs).map(([k, el]) => [k, el.value]));
    const r = await postJson("/api/widgets/" + encodeURIComponent(x.name), { password, values, off: off.checked, clear: clear.checked });
    if (!r.ok) return r.error || "Başarısız.";
    result = r.result || {};
    WG.data[x.name] = result; wgPaint();
    if (result.setup && !clear.checked && !off.checked) return wgT("Kaydedildi, ama gerekli bilgiler eksik.", "Saved, but some required details are missing.");
    if (result.error && !clear.checked) return wgT("Kaydedildi, ama: ", "Saved, but: ") + wgErr(result.error) + ".";
    return "";
  });
  if (!ok) return;
  toast(clear.checked ? wgT("Bilgiler silindi", "Details deleted") : result && result.items ? wgT("Canlı bilgi çalışıyor", "Live info is working") : wgT("Kaydedildi", "Saved"));
  wgTick(true);
}
