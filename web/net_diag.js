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
      out.push(note(`${s.best} Mbps kurulmuş ama en uzun ${fmtSecs(s.best_held)} tutunmuş. O sırada aynı bilgisayar takılıysa iki uç da bu hızı yapabiliyor demektir; temassızlıktan şüphelenin.`));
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

  /* ---------- Yerel hiz testi ---------- */
  const TEST_SECS = 8, WARMUP = 1000;   // ilk saniye (baglantinin hizlanmasi) sayilmaz
  const PATHS = { ethernet: "Kablo", wifi: "Wi-Fi", vpn: "Tailscale / VPN", local: "Sunucunun kendisi", unknown: "Bilinmiyor" };
  let running = false;

  async function measureDown(show) {
    const r = await fetch(`/api/network/speed/down?s=${TEST_SECS}`, { cache: "no-store" });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "Hız testi başlatılamadı.");
    const reader = r.body.getReader(), t0 = performance.now();
    let bytes = 0, from = 0, rate = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const t = performance.now();
      if (t - t0 < WARMUP) continue;
      if (!from) { from = t; continue; }
      bytes += value.length;
      if (t > from) { rate = bytes * 8 / 1000 / (t - from); show(rate); }
    }
    return rate;
  }

  async function measureUp(show) {
    const seed = new Uint8Array(1 << 16); crypto.getRandomValues(seed);
    const t0 = performance.now();
    let size = 1 << 20, bytes = 0, ms = 0, rate = 0;
    while (performance.now() - t0 < TEST_SECS * 1000) {
      const body = new Blob(Array(size / seed.length).fill(seed)), t = performance.now();
      const r = await fetch("/api/network/speed/up", { method: "POST", body });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "Hız testi başlatılamadı.");
      const took = performance.now() - t;
      if (t - t0 > WARMUP || !rate) { bytes += size; ms += took; rate = bytes * 8 / 1000 / ms; show(rate); }
      if (took < 500 && size < 32 << 20) size *= 2;   // hizli hatta istekler arasi bosluk sonucu dusurmesin
    }
    return rate;
  }

  const busiest = (a, b) => Math.max(0, ...b.map((c, i) => (a[i] && c[1] > a[i][1] ? Math.round(100 * (c[0] - a[i][0]) / (c[1] - a[i][1])) : 0)));
  const rateText = (r) => `${r < 10 ? r.toFixed(1) : Math.round(r)} Mbps (${(r / 8).toFixed(1)} MB/sn)`;

  window.speedTestCard = async function () {
    const info = await getJson("/api/network/speed");
    if (!info) return null;
    const down = h("span", { class: "v" }, "-"), up = h("span", { class: "v" }, "-"), msg = h("p", { class: "muted small", role: "status" });
    const btn = h("button", { class: "btn small primary", disabled: running, onclick: async () => {
      if (running) return;
      running = true; btn.disabled = true; down.textContent = up.textContent = "-";
      try {
        const a = await getJson("/api/network/speed");
        msg.textContent = "İndirme ölçülüyor...";
        down.textContent = rateText(await measureDown((r) => { down.textContent = rateText(r); }));
        const b = await getJson("/api/network/speed");
        msg.textContent = "Yükleme ölçülüyor...";
        up.textContent = rateText(await measureUp((r) => { up.textContent = rateText(r); }));
        const c = await getJson("/api/network/speed");
        const load = a && b && c ? Math.max(busiest(a.cores, b.cores), busiest(b.cores, c.cores)) : 0;
        msg.textContent = load >= 90 ? `Test sırasında bir işlemci çekirdeği %${load} doldu: sonucu hat değil, şifreli bağlantıyı işleyen sunucu işlemcisi sınırlıyor olabilir.` : "Test bitti.";
      } catch (e) {
        msg.textContent = e instanceof TypeError ? "Bağlantı koptu; yeniden deneyin." : e.message;
      }
      running = false; btn.disabled = false;
    } }, "Testi başlat");
    return card("Yerel hız testi",
      row("Sunucunun kullandığı bağlantı", PATHS[info.kind] || PATHS.unknown, info.kind === "ethernet" ? "ok" : "info"),
      h("div", { class: "kv" }, h("span", { class: "k" }, "İndirme (sunucudan bu cihaza)"), down),
      h("div", { class: "kv" }, h("span", { class: "k" }, "Yükleme (bu cihazdan sunucuya)"), up),
      msg, h("div", { class: "acts-row" }, btn),
      info.cable_idle ? note("Bu test sunucunun Wi-Fi bağlantısından geçiyor, kabloyu ölçmez. Kablonun hızı Kablo teşhisi kartındadır.") : null,
      note("Bu cihaz ile sunucu arasını yaklaşık 16 saniye ölçer; internet hızınızı göstermez ve diske bir şey yazmaz."));
  };
})();
