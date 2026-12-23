"use strict";
/* Servisler > Guvenlik taramasi (Trivy): imajdaki paketlerin bilinen kritik/yuksek aciklari */
(function () {
  const SEV = { CRITICAL: ["bad", "Kritik"], HIGH: ["warn", "Yüksek"] };
  const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
  const cveUrl = (id) => /^CVE-\d{4}-\d+$/.test(id) ? "https://nvd.nist.gov/vuln/detail/" + id : /^GHSA-/.test(id) ? "https://github.com/advisories/" + id : null;

  function table(vulns) {
    return h("div", { class: "scroll scan-list" }, h("table", { class: "mini" },
      h("thead", {}, h("tr", {}, ...["Önem", "CVE", "Paket", "Kurulu", "Düzeltildiği sürüm"].map((x) => h("th", {}, x)))),
      h("tbody", {}, ...vulns.map((v) => {
        const url = cveUrl(v.id);
        return h("tr", { title: v.title || "" },
          h("td", {}, badge((SEV[v.severity] || ["info"])[0], (SEV[v.severity] || [, v.severity])[1])),
          h("td", {}, url ? h("a", { href: url, target: "_blank", rel: "noopener" }, v.id) : v.id),
          h("td", {}, v.pkg), h("td", { class: "muted" }, v.installed),
          h("td", {}, v.fixed || h("span", { class: "muted" }, "Düzeltme yok")));
      }))));
  }

  function view(s, start) {
    const res = s.result, out = [];
    out.push(h("p", { class: "muted small" }, "Trivy ile imajdaki paketlerde bilinen güvenlik açıkları (CVE) aranır; yalnızca kritik ve yüksek önemdekiler listelenir. Tarama sunucunuzda yapılır, imaj dışarı gönderilmez."));
    if (s.running) out.push(h("div", { class: "alert warn" }, h("span", { class: "dot warn" }), h("b", {}, "Taranıyor…"),
      h("span", { class: "muted" }, "İlk taramada açık veritabanı indirildiği için birkaç dakika sürebilir. Pencereyi kapatabilirsiniz; tarama arka planda sürer.")));
    else if (s.busy) out.push(h("p", { class: "muted" }, `Şu an ${s.busy} taranıyor.`));
    if (!res) out.push(h("p", {}, "Bu servisin imajı henüz taranmadı."));
    else if (!res.ok) out.push(h("div", { class: "alert bad" }, h("span", { class: "dot bad" }), h("b", {}, "Tarama tamamlanamadı"), h("span", { class: "muted" }, res.error || "")));
    else {
      const c = res.counts;
      out.push(h("div", { class: "row-gap wrap" }, badge(c.critical ? "bad" : "ok", c.critical + " kritik"), badge(c.high ? "warn" : "ok", c.high + " yüksek"),
        h("span", { class: "muted small" }, fmtDate(res.at) + " · " + res.image)));
      if (!res.total) out.push(h("p", {}, "Kritik veya yüksek önemde bilinen açık bulunmadı."));
      else {
        out.push(h("p", { class: "muted small" }, `${res.fixable} tanesinin düzeltilmiş sürümü var. Bunlar genellikle imaj güncellenince kapanır; ‘İmajı güncelle’yi deneyin. Düzeltmesi olmayanlar için üreticinin güncellemesi beklenir.`));
        out.push(table(res.vulns));
        if (res.total > res.vulns.length) out.push(h("p", { class: "muted small" }, `İlk ${res.vulns.length} açık gösteriliyor (toplam ${res.total}).`));
      }
    }
    out.push(h("div", { class: "row-gap" }, h("button", { type: "button", class: "btn primary", disabled: !!(s.running || s.busy), onclick: start }, res ? "Yeniden tara" : "Tara")));
    return out;
  }

  window.svcScan = async function (x) {
    const box = h("div", { class: "scan-box" }, "Yükleniyor...");
    let open = true, polling = false;
    const poll = async () => {
      if (polling) return;
      polling = true;
      while (open) {
        const s = await getJson("/api/svcscan/" + encodeURIComponent(x.name));
        if (!s) { box.textContent = tr("Alınamadı."); break; }
        box.replaceChildren(...view(s, start));
        if (!s.running) break;
        await sleep(3000);
      }
      polling = false;
    };
    const start = async () => {
      const r = await postJson("/api/svcscan/" + encodeURIComponent(x.name), {});
      if (!r.ok) { toast(r.error || "Başlatılamadı"); return; }
      poll();
    };
    const p = modal(x.label + " · güvenlik taraması", [box], [{ label: "Kapat", value: "x" }]);
    poll();
    await p;
    open = false;
  };
})();
