"use strict";
/* Ag sayfasi: kablo teshisi ve yerel hiz testi kartlari. innerHTML kullanmaz. */

(() => {
  const LINK_EVERY = 5000;
  let linkTimer = 0;
  const mbps = (n) => (n ? `${n} Mbps` : "Bilinmiyor");
  const note = (t) => h("p", { class: "muted small" }, t);

  // [rozet, aciklama, sirayla denenecekler]
  const CABLE = "Sağlam bir Cat5e ya da Cat6 kabloyla deneyin; iki ucu da tık sesiyle oturmalı.";
  const PORT = "Aynı kabloyla karşı bilgisayarı başka bir gigabit porta (ör. modeme) takın: orada 1000 oluyorsa sorun bu sunucunun portunda, olmuyorsa karşı bilgisayardadır.";
  const DONGLE = "Sorunlu port hangisiyse o tarafa USB 3.0 gigabit ağ adaptörü takın.";
  const VERDICTS = {
    ok: ["ok", "Hat beklenen hızda çalışıyor.", []],
    no_cable: ["info", "Kablo takılı değil ya da karşı cihaz kapalı.", []],
    asleep: ["info", "Karşı bilgisayar kapalı ya da uykuda görünüyor; 10 Mbps bu durumda normaldir.", []],
    partner_low: ["warn", "Sunucunun kartı daha hızlısını destekliyor ama karşı uç düşük hız öneriyor. Kabloda ya da portta temassızlık varsa kart hızı kendisi düşürmüş olabilir.", [CABLE, PORT, DONGLE]],
    below_both: ["warn", "İki uç da daha hızlısını destekliyor ama hat düşük hızda kurulmuş: büyük olasılıkla kablo ya da port.", [CABLE, PORT, DONGLE]],
    below: ["warn", "Hat, sunucu kartının desteklediği hızın altında; karşı ucun önerdiği hız okunamadı.", [CABLE, PORT, DONGLE]],
    card_limit: ["info", "Bu ağ kartının en yüksek hızı bu; daha hızlısı için USB 3.0 gigabit ağ adaptörü gerekir.", []],
    unknown: ["info", "Bağlantı bilgisi okunamadı (ethtool kurulu olmayabilir).", []],
  };

  function historyNodes(x, days) {
    const s = x.history;
    if (!s) return [note("Hız geçmişi okunamadı: panel kullanıcısının sistem günlüğünü okuma izni yok.")];
    if (!s.last.length) return [note(`Son ${days} günde hız değişimi kaydı yok.`)];
    const out = [row("Son günlerdeki en yüksek hız", mbps(s.best), x.supported && s.best < Math.min(1000, x.supported) ? "warn" : "ok")];
    if (s.best > (x.speed || 0) && x.speed > 10) {
      out.push(note(`${s.best} Mbps kurulmuş ama en uzun ${fmtSecs(s.best_held)} tutunmuş. İki uç da bu hızı yapabiliyor; sorun büyük olasılıkla temassızlık.`));
    }
    if (s.drops) out.push(row("Bir dakikadan kısa süren bağlantı", String(s.drops), s.drops > 3 ? "warn" : "info"));
    out.push(h("details", {}, h("summary", { class: "muted small" }, "Son olaylar"),
      h("ul", { class: "list small" }, ...s.last.map((e) => h("li", {}, fmtTime(e.t) + " · ", h("span", {}, e.up ? (e.speed ? mbps(e.speed) : "Bağlandı") : "Koptu"))))));
    return out;
  }
  const fmtSecs = (s) => (s < 60 ? `${s} sn` : s < 3600 ? `${Math.round(s / 60)} dk` : `${Math.round(s / 3600)} sa`);

  function linkNodes(d) {
    return d.links.flatMap((x) => {
      const [level, text, steps] = VERDICTS[x.verdict] || VERDICTS.unknown;
      return [
        row(x.name, x.link === false ? "Bağlı değil" : mbps(x.speed), level),
        row("Sunucu kartının en yükseği", mbps(x.supported)),
        x.link === false ? null : row("Karşı ucun önerdiği", mbps(x.partner)),
        h("p", {}, text),
        steps.length ? h("ol", { class: "list" }, ...steps.map((s) => h("li", {}, s))) : null,
        ...historyNodes(x, d.days),
      ];
    });
  }

  window.linkDiagCard = async function () {
    clearInterval(linkTimer);
    const d = await getJson("/api/network/link");
    if (!d || !d.links || !d.links.length) return null;
    const body = h("div", {}, ...linkNodes(d).filter(Boolean));
    let seen = JSON.stringify(d);
    linkTimer = setInterval(async () => {
      if (!body.isConnected) { clearInterval(linkTimer); return; }   // sayfadan cikildi
      if (document.hidden) return;
      const n = await getJson("/api/network/link");
      if (!n || !n.links || JSON.stringify(n) === seen) return;
      seen = JSON.stringify(n);
      const open = !!body.querySelector("details[open]");
      body.replaceChildren(...linkNodes(n).filter(Boolean));
      if (open && body.querySelector("details")) body.querySelector("details").open = true;
    }, LINK_EVERY);
    return card("Kablo teşhisi", body, note("Kabloyu değiştirdiğinizde sonuç birkaç saniyede kendiliğinden yenilenir. Bu kart hiçbir ayarı değiştirmez."));
  };
})();
