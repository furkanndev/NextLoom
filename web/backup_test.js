"use strict";
/* Yedekler sayfasi: yedek denemesi karti. innerHTML kullanmaz. */

(() => {
  const WHY = {
    content: "Yedeğin içinde bozuk dosya var. 'Şimdi yedekle' ile yeni yedek alıp yeniden deneyin; sorun sürerse dosyanın aslı bozuk olabilir.",
    archive: "Yedek arşivi açılamadı; dosya bozuk olabilir. Yeni bir yedek alın.",
    key: "Şifreli yedek kayıtlı anahtarla açılamadı. Bu yedeğin anahtarını sakladığınızdan emin olun.",
    space: "Diskte yedeği açacak kadar boş yer yok; yedeğin kendisiyle ilgili bir sorun bulunmuş değil.",
  };

  window.backupTestCard = (d) => {
    const l = d.last;
    const auto = h("input", { type: "checkbox", checked: d.enabled, onchange: async (e) => {
      const r = await postJson("/api/backups/test/settings", { enabled: e.target.checked });
      toast(r.ok ? "Kaydedildi" : r.error || "Başarısız");
    } });
    const state = !l ? badge("info", "Henüz denenmedi") : l.ok ? badge("ok", "Sağlam") : l.reason === "space" ? badge("warn", "Yapılamadı") : badge("bad", "Sorun bulundu");
    return card("Yedek denemesi",
      h("div", { class: "kv" }, h("span", { class: "k" }, "Son deneme"), h("span", { class: "v" }, state, l ? " " + fmtTime(l.at) : null)),
      l ? row("Denenen yedek", l.name) : null,
      l && l.files ? row("Denetlenen", `${l.files} dosya, ${l.dbs} veritabanı`) : null,
      l && !l.ok ? h("p", {}, WHY[l.reason] || WHY.archive) : null,
      l && (l.problems || []).length ? h("ul", { class: "list small" }, ...l.problems.map((p) => h("li", {}, h("code", {}, p.path), p.detail ? h("span", { class: "muted" }, " " + p.detail) : null))) : null,
      h("label", { class: "inline" }, auto, " Ayda bir kendiliğinden dene"),
      h("div", { class: "acts-row" }, h("button", { class: "btn small primary", disabled: d.running, onclick: async (e) => {
        e.target.disabled = true;
        const r = await postJson("/api/backups/test/run", {});
        toast(r.ok ? "Yedek denemesi başladı" : r.error || "Başarısız");
        bkLoad();
      } }, d.running ? "Deneniyor..." : "Son yedeği şimdi dene")),
      h("p", { class: "muted small" }, "Son yedek geçici bir klasöre açılır, dosyalar ve veritabanları denetlenir, sonra klasör silinir. Çalışan servislere dokunulmaz. Uygulamalar yedekten başlatılmaz: bu deneme dosyaların sağlam olduğunu gösterir."));
  };
})();
