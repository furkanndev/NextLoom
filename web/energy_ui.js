"use strict";
/* Sistem > Guc tuketimi ve maliyet: anlik W, gunluk/aylik kWh, ay sonu tahmini, 30 gunluk cubuklar */
(function () {
  const n = (v, d) => (v == null ? "–" : Number(v).toLocaleString(document.documentElement.lang === "en" ? "en" : "tr", { minimumFractionDigits: d, maximumFractionDigits: d }));
  const money = (v, cur) => (v == null ? null : n(v, 2) + " " + cur);
  const withCost = (kwh, cost, cur) => n(kwh, kwh < 1 ? 3 : 2) + " kWh" + (cost != null ? " · " + money(cost, cur) : "");

  function bars(days) {
    const max = Math.max(0.001, ...days.map((x) => x.kwh || 0));
    return h("div", { class: "energy-bars", role: "img", "aria-label": "Son 30 günün günlük tüketimi" },
      ...days.map((x) => h("span", { class: "energy-bar" + (x.kwh == null ? " empty" : ""), title: x.d + ": " + (x.kwh == null ? "–" : n(x.kwh, 2) + " kWh"),
        style: "height:" + (x.kwh == null ? 2 : Math.max(3, Math.round((x.kwh / max) * 100))) + "%" })));
  }

  window.energyCard = async function (reload) {
    const e = await getJson("/api/energy");
    if (!e) return null;
    const title = "Güç tüketimi ve maliyet";
    if (e.available === false) {
      return card(title, h("p", { class: "muted" }, "Bu işlemcide enerji sayacı (Intel RAPL) okunamadı; tüketim ölçülemiyor."));
    }
    const base = h("input", { type: "number", min: "0", max: "300", step: "0.5", value: String(e.base_w), "aria-label": "Taban güç (W)" });
    const price = h("input", { type: "number", min: "0", max: "1000", step: "0.01", value: e.price == null ? "" : String(e.price), placeholder: "örn. 3,20", "aria-label": "kWh fiyatı" });
    const cur = h("input", { type: "text", maxlength: "5", value: e.currency, "aria-label": "Para birimi", class: "energy-cur" });
    const msg = h("p", { class: "err", role: "alert" });
    const save = async () => {
      msg.textContent = "";
      const r = await postJson("/api/energy/settings", { base_w: base.value, price: price.value, currency: cur.value });
      if (r.ok) { toast("Kaydedildi"); reload && reload(); } else msg.textContent = r.error || "Başarısız.";
    };
    return card(title,
      row("Şu an", e.watts == null ? "Ölçülüyor…" : n(e.watts, 1) + " W"),
      e.cpu_w != null ? h("p", { class: "muted small" }, "İşlemci " + n(e.cpu_w, 1) + " W + taban " + n(e.base_w, 1) + " W") : null,
      row("Bugün", withCost(e.today_kwh || 0, e.today_cost, e.currency)),
      row("Bu ay", withCost(e.month_kwh, e.month_cost, e.currency)),
      row("Ay sonu tahmini", e.month_est_kwh == null ? "Biraz daha ölçüm gerekiyor" : withCost(e.month_est_kwh, e.month_est_cost, e.currency)),
      e.price == null ? h("p", { class: "muted small" }, "Maliyeti görmek için aşağıya elektrik faturanızdaki kWh fiyatını girin.") : null,
      h("h3", { class: "sub" }, "Son 30 gün"), bars(e.days),
      h("p", { class: "muted small" }, "Tahmindir: işlemci kendi sayacıyla ölçülür, ekran, disk ve kart gibi geri kalan parçalar için sabit bir taban eklenir. Prizdeki gerçek tüketimi bir priz ölçeriyle karşılaştırıp tabanı ona göre ayarlayabilirsiniz."),
      h("div", { class: "row-gap wrap" },
        h("label", { class: "fld" }, h("span", {}, "Taban güç (W)"), base),
        h("label", { class: "fld" }, h("span", {}, "kWh fiyatı"), price),
        h("label", { class: "fld" }, h("span", {}, "Para birimi"), cur)),
      msg, h("div", { class: "row-gap" }, h("button", { class: "btn primary", onclick: save }, "Kaydet")));
  };
})();
