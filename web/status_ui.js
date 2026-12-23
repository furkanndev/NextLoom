"use strict";
/* Ayarlar > Durum sayfasi: ac/kapat, baslik, sayfada gorunecek izleme kontrolleri ve servisler */
(function () {
  window.statusPageCard = async function () {
    const st = await getJson("/api/status-page/settings");
    if (!st) return null;
    const picked = new Set(st.items.map((x) => x.kind + ":" + x.id));
    const en = h("input", { type: "checkbox", checked: st.enabled });
    const title = h("input", { type: "text", maxlength: "60", value: st.title || "", placeholder: "Durum", "aria-label": "Sayfa başlığı" });
    const chips = (kind, list) => list.length ? h("div", { class: "chips" }, ...list.map((x) => h("label", { class: "chip" },
      h("input", { type: "checkbox", checked: picked.has(kind + ":" + x.id), onchange: (e) => { const k = kind + ":" + x.id; e.target.checked ? picked.add(k) : picked.delete(k); } }),
      " " + x.name))) : h("p", { class: "muted small" }, kind === "monitor" ? "Henüz izleme kontrolü yok." : "Konteyner bulunamadı.");
    const pw = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "off" });
    const msg = h("p", { class: "err", role: "alert" });
    const url = location.origin + "/status";
    const save = async () => {
      msg.textContent = "";
      const items = [...picked].map((k) => { const i = k.indexOf(":"); return { kind: k.slice(0, i), id: k.slice(i + 1) }; });
      const r = await postJson("/api/status-page/settings", { password: pw.value, enabled: en.checked, title: title.value, items });
      if (r.ok) { toast("Kaydedildi"); pw.value = ""; PAGES.settings(); } else msg.textContent = r.error || "Başarısız.";
    };
    return card("Durum sayfası",
      h("p", { class: "muted small" }, "Giriş gerektirmeyen, salt okunur bir sayfa: seçtiğiniz kontrol ve servislerin çalışıp çalışmadığını ve son 24 saat / 7 günlük çalışma oranını gösterir. Kontrol hedefleri (IP, adres) ve sürümler gösterilmez; adlar sizin yazdığınız gibi görünür. Evdekilere ‘internet mi gitti, sunucu mu?’ sorusunun cevabı için."),
      row("Durum", st.enabled ? "Etkin" : "Kapalı", st.enabled ? "on" : "off"),
      st.enabled ? h("div", { class: "row-gap wrap" }, h("code", { class: "fp" }, url),
        h("button", { class: "btn small", onclick: async () => { await termClip(url); toast("Adres kopyalandı"); } }, "Kopyala"),
        h("a", { class: "btn small", href: "/status", target: "_blank", rel: "noopener" }, "Aç")) : null,
      h("label", { class: "inline" }, en, " Durum sayfası açık"),
      h("label", { class: "fld" }, h("span", {}, "Sayfa başlığı"), title),
      h("h3", { class: "sub" }, "İzleme kontrolleri"), chips("monitor", st.available.monitor),
      h("h3", { class: "sub" }, "Servisler"), chips("service", st.available.service),
      h("p", { class: "muted small" }, "Çalışma oranı, öğe sayfaya eklendiği andan itibaren hesaplanır."),
      h("label", { class: "fld" }, h("span", {}, "Panel parolası"), pw), msg,
      h("div", { class: "row-gap" }, h("button", { class: "btn primary", onclick: save }, "Kaydet")));
  };
})();
