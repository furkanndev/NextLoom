"use strict";
/* Etkinlik > Sunucudaki degisiklikler: konteyner, port, guvenlik duvari, acilis servisi, paket ve kullanici degisiklikleri. */
(function () {
  const T = (a, en) => (LANG === "en" ? en : a);   // help3.js'teki T bu dosyadan sonra yuklenir
  const panelAudit = PAGES.audit;
  const CAT = {
    containers: ["Konteyner", "Container"], ports: ["Port", "Port"], firewall: ["Güvenlik duvarı", "Firewall"],
    units: ["Açılış servisi", "Boot service"], packages: ["Paket", "Package"], users: ["Kullanıcı", "User"],
  };
  const SPANS = () => [["1", T("Son 24 saat", "Last 24 hours")], ["7", T("Son 7 gün", "Last 7 days")], ["30", T("Son 30 gün", "Last 30 days")], ["90", T("Son 90 gün", "Last 90 days")]];
  const CH = { days: "7", cat: "", tab: store.get("auTab") === "changes" ? "changes" : "panel" };

  const b = (x) => h("b", {}, x);
  const portText = (k) => { const [proto, port, scope] = k.split(" "); return [b(port + "/" + proto), " ", h("small", { class: "muted" }, scope === "ag" ? T("(ev ağına açık)", "(open to the home network)") : T("(yalnız bu makine)", "(this machine only)"))]; };
  const ver = (v) => (v && (v.ver || v.id)) || "?";

  function text(e) {
    const k = e.key, op = e.op;
    if (op === "baseline") return [T("İzleme başladı: sunucunun ilk durumu kaydedildi. Bundan sonraki değişiklikler burada görünür.", "Tracking started: the server's first state was saved. Changes from now on appear here.")];
    switch (e.cat) {
      case "containers":
        if (op === "add") return [T("Yeni konteyner: ", "New container: "), b(k), " ", h("small", { class: "muted" }, e.new.image)];
        if (op === "remove") return [T("Konteyner silindi: ", "Container removed: "), b(k)];
        return [b(k), T(" imajı değişti: ", " image changed: "), h("code", {}, (e.old.image !== e.new.image ? e.old.image + " " : "") + ver(e.old)), " → ", h("code", {}, (e.old.image !== e.new.image ? e.new.image + " " : "") + ver(e.new))];
      case "ports":
        if (op === "add") return [T("Yeni dinlenen port: ", "New listening port: "), ...portText(k), e.new ? h("span", {}, " · " + e.new) : null];
        if (op === "remove") return [T("Port kapandı: ", "Port closed: "), ...portText(k)];
        return [T("Portu dinleyen işlem değişti: ", "The process on this port changed: "), ...portText(k), " · " + (e.old || "?") + " → " + (e.new || "?")];
      case "firewall":
        if (k === "(durum)") return [e.new === "acik" ? T("Güvenlik duvarı açıldı", "Firewall turned on") : T("Güvenlik duvarı kapatıldı", "Firewall turned off")];
        return [op === "add" ? T("Kural eklendi: ", "Rule added: ") : T("Kural silindi: ", "Rule removed: "), h("code", {}, k)];
      case "units":
        return [op === "add" ? T("Açılışta başlayacak: ", "Will start at boot: ") : T("Artık açılışta başlamıyor: ", "No longer starts at boot: "), b(k)];
      case "packages":
        if (op === "bulk") {
          const n = e.n || {};
          const parts = [n.change ? n.change + T(" güncellendi", " upgraded") : "", n.add ? n.add + T(" kuruldu", " installed") : "", n.remove ? n.remove + T(" kaldırıldı", " removed") : ""].filter(Boolean);
          return [b(k.replace(" paket", T(" paket", " packages"))), T(" değişti: ", " changed: "), parts.join(", "),
            h("details", { class: "ch-more" }, h("summary", {}, T("Listeyi göster", "Show the list")), h("pre", { class: "code" }, (e.items || []).join("\n")))];
        }
        if (op === "add") return [T("Paket kuruldu: ", "Package installed: "), b(k), " ", h("small", { class: "muted" }, e.new)];
        if (op === "remove") return [T("Paket kaldırıldı: ", "Package removed: "), b(k)];
        return [T("Paket güncellendi: ", "Package upgraded: "), b(k), " ", h("small", { class: "muted" }, e.old + " → " + e.new)];
      case "users": {
        const g = /^(\S+) grubu (.+)$/.exec(k);
        if (g) return op === "add" ? [b(g[2]), T(", " + g[1] + " grubuna eklendi", " was added to the " + g[1] + " group")] : [b(g[2]), T(", " + g[1] + " grubundan çıkarıldı", " was removed from the " + g[1] + " group")];
        const u = k.replace(/^kullanici /, "");
        if (op === "add") return [T("Yeni kullanıcı: ", "New user: "), b(u), " ", h("small", { class: "muted" }, e.new)];
        if (op === "remove") return [T("Kullanıcı silindi: ", "User removed: "), b(u)];
        return [T("Kullanıcı değişti: ", "User changed: "), b(u), " ", h("small", { class: "muted" }, e.old + " → " + e.new)];
      }
    }
    return [k];
  }

  const dayOf = (t) => new Date(t * 1000).toLocaleDateString(LANG === "en" ? "en-GB" : "tr-TR", { weekday: "long", day: "numeric", month: "long" });
  const clock = (t) => new Date(t * 1000).toLocaleTimeString(LANG === "en" ? "en-GB" : "tr-TR", { hour: "2-digit", minute: "2-digit" });

  async function chLoad() {
    const box = $("#chPanel");
    const d = await getJson("/api/changes?days=" + CH.days); if (!d) return;
    const evs = d.events.filter((e) => !CH.cat || e.cat === CH.cat);
    const unseen = d.events.filter((e) => e.notable && e.t > (d.ack || 0));
    const span = h("select", { "aria-label": T("Zaman", "Time") }, ...SPANS().map(([v, l]) => h("option", { value: v, selected: v === CH.days }, l)));
    span.onchange = () => { CH.days = span.value; chLoad(); };
    const cat = h("select", { "aria-label": T("Tür", "Kind") }, h("option", { value: "" }, T("Bütün türler", "All kinds")),
      ...Object.entries(CAT).map(([v, [a, en]]) => h("option", { value: v, selected: v === CH.cat }, T(a, en))));
    cat.onchange = () => { CH.cat = cat.value; chLoad(); };
    const scan = h("button", { class: "btn small", onclick: async () => {
      scan.disabled = true;
      const r = await postJson("/api/changes/scan", {});
      scan.disabled = false;
      if (!r.ok) { toast(r.error || T("Taranamadı", "Scan failed")); return; }
      toast(r.new ? r.new + T(" yeni değişiklik", " new changes") : T("Yeni değişiklik yok (değişiklik iki taramada görülünce yazılır)", "No new changes (a change is written once two scans see it)"));
      chLoad();
    } }, T("Şimdi tara", "Scan now"));
    const ack = unseen.length ? h("button", { class: "btn small primary", onclick: async () => {
      const r = await postJson("/api/changes/ack", {}); if (r.ok) { toast(T("Uyarılar kapatıldı", "Alerts closed")); chLoad(); }
    } }, T("Gördüm, uyarıyı kapat", "Seen, close the alert")) : null;
    const info = d.base
      ? T("Son tarama: ", "Last scan: ") + (d.last ? fmtTime(d.last) : "-") + T(" · her ", " · every ") + Math.round(d.every / 60) + T(" dakikada bir", " minutes")
      : T("Henüz taranmadı. Panel açıldıktan bir dakika sonra ilk tarama yapılır.", "Not scanned yet. The first scan runs a minute after the panel starts.");
    const rows = [];
    let day = "";
    for (const e of evs) {
      const dd = dayOf(e.t);
      if (dd !== day) { day = dd; rows.push(h("h3", { class: "ch-day" }, dd)); }
      rows.push(h("div", { class: "ch-row" + (e.notable && e.t > (d.ack || 0) ? " hot" : "") },
        h("span", { class: "ch-time" }, clock(e.t)),
        h("span", { class: "ch-cat c-" + e.cat }, CAT[e.cat] ? T(...CAT[e.cat]) : T("Başlangıç", "Start")),
        h("span", { class: "ch-text" }, ...text(e)),
        h("span", { class: "ch-tags" },
          e.via === "panel" ? h("span", { class: "badge", title: T("Aynı sırada panelde bununla ilgili bir işlem yapıldı", "A related action was done in the panel at that time") }, T("panelden", "via panel")) : null,
          e.notable && e.t > (d.ack || 0) ? badge("warn", T("dikkat", "check")) : null)));
    }
    box.replaceChildren(
      h("div", { class: "row-gap wrap au-filter" }, span, cat, scan, ack),
      h("p", { class: "muted small" }, T("Sunucunun kendisi kaydedilir ve bir önceki kayıtla karşılaştırılır: konteynerler, dinlenen portlar, güvenlik duvarı kuralları, açılış servisleri, paketler ve kullanıcılar. Panel dışından (terminalden, başka bir araçtan) yapılanlar da görünür. ", "The server itself is recorded and compared with the previous record: containers, listening ports, firewall rules, boot services, packages and users. Changes made outside the panel (in a terminal, by another tool) show up too. ") + info),
      h("div", { class: "card ch-list" }, ...(rows.length ? rows : [h("p", { class: "muted" }, d.base ? T("Bu aralıkta değişiklik yok.", "No changes in this period.") : info)])),
      d.more ? h("p", { class: "muted small" }, T("Yalnız son 600 değişiklik gösteriliyor; aralığı daraltın.", "Only the latest 600 changes are shown; narrow the period.")) : null);
  }

  function tabs() {
    const box = $("#auTabs");
    const show = () => {
      $("#auPanel").hidden = CH.tab !== "panel"; $("#chPanel").hidden = CH.tab !== "changes";
      store.set("auTab", CH.tab);
      return CH.tab === "changes" ? chLoad() : panelAudit();
    };
    box.replaceChildren(seg([["panel", T("Panelde yapılanlar", "Done in the panel")], ["changes", T("Sunucudaki değişiklikler", "Server changes")]], CH.tab, (v) => { CH.tab = v; show(); }));
    return show();
  }

  PAGES.audit = tabs;
  // sunucu degisikligi uyarisindan gelince dogrudan degisiklikler sekmesi acilsin
  document.addEventListener("click", (ev) => {
    const a = ev.target.closest && ev.target.closest('a.alert[href="#audit"], a.svc-last');
    if (a) CH.tab = "changes";
  }, true);
})();
