"use strict";
/* Uzak ekran sihirbazi, Uygulama Katalogu, Sistem, Calisma Durumu (izleme). Sunucu verisi yalnizca DOM dugumu olarak yazilir. */

/* ---------- Uzak Ekran ---------- */
function pill(ok, yes, no, warnIfNot) { return h("span", { class: "pill " + (ok ? "ok" : warnIfNot ? "warn" : "bad") }, h("span", { class: "dot " + (ok ? "on" : warnIfNot ? "warn" : "bad") }), ok ? yes : no); }
PAGES.screen = async () => {
  if ($("#scrSrc").value === "rdp") { $("#scrMeta").textContent = "RDP oturumu"; return; }
  const [s, g] = await Promise.all([getJson("/api/screen/status"), getJson("/api/screen/gui")]);
  const box = $("#scrStatus");
  if (!s) { box.replaceChildren(); return; }
  const ready = s.port && s.monitor_session;
  $("#scrMeta").textContent = ready ? "Ekran paylaşımı hazır" : "Kurulum gerekiyor";
  const items = [
    pill(s.installed, "x11vnc kurulu", "x11vnc kurulu değil"), pill(s.active, "Servis çalışıyor", "Servis kapalı"), pill(s.enabled, "Açılışta başlar", "Açılışta başlamaz", true),
    pill(s.port, "Port hazır", "Port kapalı"), pill(s.monitor_session, "Monitörde oturum açık", "Monitörde oturum yok"),
    s.mode ? h("span", { class: "pill info" }, s.mode === "none" ? "Ek parola yok" : "VNC parolası var" + (s.password_file ? "" : " (dosya yok!)")) : null,
  ];
  if (g && g.installed) items.unshift(pill(g.active, "Grafik arayüz açık", "Grafik arayüz kapalı (yalnız terminal)", true));
  const guiOff = g && g.installed && !g.active;
  const hints = [];
  if (guiOff) hints.push("Grafik arayüz (masaüstü) kapalı; sunucu yalnızca terminalle çalışıyor ve bellek boşta. Ekranı görmek için 'Grafik arayüzü aç' düğmesine basın.");
  if (!guiOff && (!s.installed || !s.active || !s.port)) hints.push("Ekran paylaşımı çalışmıyor: 'Kurulum / onarım' düğmesiyle tek adımda kurup başlatabilirsiniz.");
  if (!guiOff && s.active && s.port && !s.monitor_session) hints.push("Servis çalışıyor ama monitörde bir masaüstü oturumu açık değil; gösterilecek ekran yok. 'Otomatik girişi aç' ile sunucu açılınca masaüstü kendiliğinden açılır.");
  if (s.mode === "password" && !s.password_file) hints.push("VNC parola dosyası eksik: sihirbazdan yeniden parola belirleyin.");
  if (s.log_tail && s.log_tail.length) hints.push("Son hata kaydı: " + s.log_tail[s.log_tail.length - 1]);
  box.replaceChildren(h("div", { class: "card scr-status" },
    h("div", { class: "chips" }, ...items),
    ...hints.map((x) => h("p", { class: "muted small" }, x)),
    h("div", { class: "acts-row" },
      g && g.installed ? h("button", { class: "btn small" + (g.active ? "" : " primary"), onclick: () => guiToggle(!g.active) }, g.active ? "Grafik arayüzü kapat" : "Grafik arayüzü aç") : null,
      h("button", { class: "btn small" + (guiOff ? "" : " primary"), onclick: () => screenWizard(s) }, "Kurulum / onarım"),
      s.installed ? h("button", { class: "btn small", onclick: async () => { const r = await postJson("/api/screen/service", { action: "restart" }); toast(r.ok ? "Servis yeniden başlatıldı" : "Başarısız"); setTimeout(PAGES.screen, 1500); } }, "Servisi yeniden başlat") : null,
      h("button", { class: "btn small", onclick: () => autologin(!s.autologin) }, s.autologin ? "Otomatik girişi kapat" : "Otomatik girişi aç"))));
  if (ready && !rfb) scrConnect();
};
async function screenWizard(s) {
  const mode = { v: s.mode || "password" };
  const vp = h("input", { type: "password", placeholder: "VNC parolası (1-8 karakter)", autocomplete: "off", maxlength: 8 });
  const radio = (v, title, desc) => h("label", { class: "opt" }, h("input", { type: "radio", name: "vmode", value: v, checked: mode.v === v, onchange: () => { mode.v = v; vp.disabled = v === "none"; } }), h("span", {}, h("b", {}, title), h("span", { class: "muted small" }, desc)));
  vp.disabled = mode.v === "none";
  const out = h("div", { class: "steps-out" });
  const r = await modal("Uzak ekran kurulumu", [
    h("p", { class: "muted" }, "Sunucuya x11vnc kurar, servisi oluşturur ve başlatır. Servis yalnızca sunucunun içinden erişilebilir; panel ona bağlanır, dışarıya port açılmaz."),
    radio("password", "VNC parolası kullan (önerilen)", "Panel parolasına ek olarak ikinci bir parola sorulur. Sunucuda çalışan diğer programlardan korur."),
    radio("none", "Ek parola isteme", "Yalnızca panel parolası yeterli olur. Daha kolaydır; ama sunucudaki bir konteyner ele geçirilirse ekranı görebilir."),
    vp, out], [{ label: "Vazgeç", value: "no" }, { label: "Kur ve başlat", value: "go", kind: "primary" }]);
  if (r !== "go") return;
  if (mode.v === "password" && !vp.value && !s.password_file) { toast("VNC parolası girin"); return screenWizard(s); }
  const pw = await askPassword("Kurulumu onayla", "Sunucuya paket kurulacağı için panel parolanız gerekiyor."); if (!pw) return;
  toast("Kuruluyor...");
  const res = await postJson("/api/screen/setup", { panel_password: pw, mode: mode.v, vnc_password: mode.v === "password" ? vp.value : "" });
  const lines = (res.steps || []).map((x) => (x.ok ? "[tamam] " : "[hata] ") + x.step + (x.detail ? ": " + x.detail : "")).join("\n");
  await modal(res.ok ? "Kurulum tamam" : "Kurulum tamamlanamadı", h("pre", { class: "log small" }, (lines || res.error || "") + (res.ok ? "\n\nUzak Ekran sayfası şimdi bağlanabilir." : "")), [{ label: "Kapat", value: "x", kind: "primary" }]);
  PAGES.screen();
}
async function guiToggle(enable) {
  let pw = "";
  if (!enable) {
    pw = await askPassword("Grafik arayüzü kapat", "Masaüstü (XFCE) ve oturum yöneticisi durdurulur; monitördeki açık pencereler kapanır. Sunucu yeniden başlasa da yalnız terminalle açılır. SSH, terminal, Docker servisleri ve RDP etkilenmez."); if (!pw) return;
    if (rfb) { rfb.disconnect(); }
  }
  toast(enable ? "Grafik arayüz açılıyor..." : "Grafik arayüz kapatılıyor...");
  const r = await postJson("/api/screen/gui", { enable, panel_password: pw });
  toast(r.ok ? (enable ? "Grafik arayüz açıldı (açılışta da açık)" : "Grafik arayüz kapatıldı (açılışta da kapalı)") : r.error || r.output || "Başarısız");
  setTimeout(PAGES.screen, enable ? 4000 : 800);
}
async function autologin(enable) {
  const pw = await askPassword(enable ? "Otomatik girişi aç" : "Otomatik girişi kapat", enable ? "Sunucu açılınca masaüstü oturumu parolasız açılır (monitörde ekran görünür). Fiziksel erişimi olan biri masaüstünü görür." : null); if (!pw) return;
  const r = await postJson("/api/screen/autologin", { panel_password: pw, enable });
  toast(r.ok ? r.note : r.error || "Başarısız"); setTimeout(PAGES.screen, 800);
}

/* ---------- Uygulamalar (katalog) ---------- */
const CAT_COLOR = { "Araçlar": "#2563eb", "Ağ": "#0d9488", "Verimlilik": "#7c3aed", "Medya": "#db2777", "Ev ve Yaşam": "#ea580c", "Geliştirme": "#4f46e5", "Bildirim": "#0891b2" };
const market = { q: "", cat: "", state: "all", data: null };
const APP_STATE = { all: () => true, on: (a) => a.installed !== false && a.running, off: (a) => a.installed !== false && !a.running, installed: (a) => a.installed !== false };   // ozel uygulamada "installed" alani yoktur: hep kurulu
PAGES.apps = () => { if ($("#customAppsBox") && window.renderCustomAppsBlock) window.renderCustomAppsBlock($("#customAppsBox")); every(loadApps, 4000); };
async function loadApps() {
  const c = await getJson("/api/catalog"); if (!c) return;
  market.data = c;
  $("#appMeta").textContent = `${c.apps.length} uygulama · ${c.apps.filter((a) => a.installed).length} kurulu` + (c.free_ram != null ? ` · Boş bellek: ${fmtBytes(c.free_ram * 1048576)}` : "") + (c.disk_free != null ? ` · Boş disk: ${fmtBytes(c.disk_free)}` : "");
  if (!$("#appBody .market-bar")) {
    const q = h("input", { type: "search", class: "market-q", placeholder: "Uygulama ara...", "aria-label": "Uygulama ara", oninput: (e) => { market.q = e.target.value; renderMarket(); } });
    $("#appBody").replaceChildren(
      h("div", { class: "callout note" }, h("b", {}, "Bilgi"), h("span", {}, "Uygulamalar Docker ile kendi klasörlerinde çalışır ve HTTPS ile erişime açılır. Kurulum sırasında Caddy birkaç saniye yeniden başlar. Sunucunuzun belleği sınırlıdır; her kartta tahmini bellek ihtiyacı yazar.")),
      h("div", { class: "chips filter-bar", id: "marketState" }),
      h("div", { class: "market-bar" }, q, h("div", { class: "chips", id: "marketCats" })),
      h("div", { class: "cards", id: "marketGrid" }),
      h("div", { id: "customAppsBox" }));
    if (window.renderCustomAppsBlock) window.renderCustomAppsBlock($("#customAppsBox"));
  }
  renderMarket();
}
function renderMarket() {
  const c = market.data; if (!c) return;
  const cats = [...new Set(c.apps.map((a) => a.category))].sort((x, y) => x.localeCompare(y, LANG));
  const chip = (label, val, count) => h("button", { type: "button", class: "chip pick" + (market.cat === val ? " on" : ""), onclick: () => { market.cat = val; renderMarket(); } }, `${tr(label)} (${count})`);
  $("#marketCats").replaceChildren(chip("Tüm kategoriler", "", c.apps.length), ...cats.map((k) => chip(k, k, c.apps.filter((a) => a.category === k).length)));
  const all = [...c.apps, ...(window.CUSTOM_APPS || [])];
  const count = (key) => all.filter(APP_STATE[key]).length;
  $("#marketState").replaceChildren(...filterChips([["all", "Tümü", all.length], ["on", "Açık olanlar", count("on")], ["off", "Kapalı olanlar", count("off")], ["installed", "Kurulu", count("installed")]],
    market.state, (v) => { market.state = v; renderMarket(); }));
  filterCustomApps();
  const q = market.q.trim().toLocaleLowerCase(LANG);
  const list = c.apps.filter((a) => (!market.cat || a.category === market.cat) && APP_STATE[market.state](a) && (!q || (a.name + " " + a.category + " " + a.desc).toLocaleLowerCase(LANG).includes(q)))
    .sort((x, y) => (y.installed - x.installed) || x.name.localeCompare(y.name, LANG));
  const busy = c.apps.some((a) => a.job === "running");
  $("#marketGrid").replaceChildren(...(list.length ? list.map((a, i) => appCard(a, c.free_ram, busy, i)) : [h("p", { class: "muted" }, "Eşleşen uygulama yok.")]));
  markSeen($("#marketGrid"));
}
/* Ozel uygulamalar ayri blokta cizilir; ayni suzgec onlara da uygulanir */
function filterCustomApps() {
  const cards = [...document.querySelectorAll("#customAppsBox .card[data-id]")];
  for (const card of cards) {
    const a = (window.CUSTOM_APPS || []).find((x) => x.id === card.dataset.id);
    card.hidden = !!a && !APP_STATE[market.state](a);
  }
  const empty = $("#customEmpty");
  if (empty) empty.hidden = !cards.length || cards.some((card) => !card.hidden);
}
function appCard(a, free, busy, i) {
  const heavy = free != null && a.ram > free * 0.6;
  const run = a.job === "running";
  const tile = svcTile(a.id, a.name);
  return h("div", { class: "card svc appc", style: `--i:${i}` },
    h("div", { class: "svc-top" }, tile, h("div", {}, h("b", {}, a.name), h("span", { class: "muted" }, a.category)),
      h("span", { class: "state" }, run ? h("span", { class: "spin" }) : h("span", { class: "dot " + (a.installed ? (a.running ? "on" : "off") : "off") }), run ? "işleniyor" : a.installed ? (a.running ? "çalışıyor" : "durdu") : "kurulu değil")),
    h("p", { class: "app-desc" }, a.desc),
    h("div", { class: "res" }, h("span", {}, "~" + a.ram + " MB bellek"),
      a.version ? h("span", { class: "svc-ver" }, (a.installed ? "Sürüm: " : "Etiket: ") + a.version) : null,
      heavy ? h("span", { class: "warn-t" }, "boş belleğe göre ağır") : null),
    a.step && (run || a.job === "error") ? h("p", { class: "small " + (a.job === "error" ? "err" : "muted") }, a.step) : null,
    a.retired ? h("div", { class: "callout warn" }, h("b", {}, "Dikkat"), h("span", {}, a.retired)) : null,
    a.installed ? h("p", { class: "muted small" }, a.first) : null,
    h("div", { class: "acts" },
      a.installed ? [h("a", { class: "btn small primary", href: `https://${location.hostname}:${a.port}`, target: "_blank", rel: "noopener" }, "Aç"),
        a.login ? h("button", { class: "btn small", onclick: () => showAppLogin(a) }, "İlk giriş bilgisi") : null,
        h("button", { class: "btn small danger", disabled: run, onclick: () => removeApp(a) }, "Kaldır")]
        : h("button", { class: "btn small primary", disabled: run || busy, onclick: () => installApp(a, heavy) }, "Kur")));
}
async function showAppLogin(a) {
  const pw = await askPassword("Panel parolası", null); if (!pw) return;
  const r = await postJson(`/api/catalog/${a.id}/login`, { password: pw });
  if (!r.user) { toast(r.error || "Başarısız"); return; }
  await modal(a.name, [h("p", {}, "Kullanıcı adı"), h("pre", {}, r.user), h("p", {}, "Parola"), h("pre", {}, r.password),
    h("p", { class: "muted small" }, "Bu, kurulumda üretilen ilk paroladır. Uygulamada değiştirdiyseniz yeni parolanız geçerlidir.")], [{ label: "Kapat", value: "no" }]);
}
async function installApp(a, heavy) {
  const lowDisk = market.data && market.data.disk_free != null && market.data.disk_free < ((a.disk || 2) + 3) * 1024 ** 3;   // imaj + sunucuya kalmasi gereken 3 GB pay
  const pw = await askPassword(a.name + " kurulsun mu?", `İmaj indirilir ve uygulama başlatılır (birkaç dakika sürebilir). Caddy kısa süre yeniden başlar; panel bağlantısı bir an kesilebilir. ${heavy ? "Dikkat: boş belleğiniz bu uygulama için az olabilir. " : ""}${lowDisk ? "Dikkat: boş disk alanınız bu uygulama için az; kurulum yarıda kalabilir. " : ""}İlk açılış notu: ${a.first}`); if (!pw) return;
  const r = await postJson(`/api/catalog/${a.id}/install`, { password: pw });
  toast(r.ok ? "Kurulum başladı" : r.error || "Başlatılamadı"); loadApps();
}
async function removeApp(a) {
  const wipe = h("input", { type: "checkbox" });
  const r = await modal(a.name + " kaldırılsın mı?", [h("p", {}, "Konteyner durdurulur ve HTTPS erişimi kapatılır."), h("label", { class: "inline" }, wipe, " Uygulama verilerini de kalıcı olarak sil")], [{ label: "Vazgeç", value: "no" }, { label: "Kaldır", value: "ok", kind: "danger" }]);
  if (r !== "ok") return;
  const pw = await askPassword("Panel parolası", null); if (!pw) return;
  const res = await postJson(`/api/catalog/${a.id}/remove`, { password: pw, wipe: wipe.checked });
  toast(res.ok ? "Kaldırılıyor" : res.error || "Başarısız"); loadApps();
}

/* ---------- Sistem ---------- */
const SYS_TABS = [
  { id: "services", title: "Sistem servisleri", icon: "services" },
  { id: "disks", title: "Diskler", icon: "database" },
  { id: "power", title: "Güç", icon: "set-power" },
  { id: "logs", title: "Günlükler", icon: "tasks" },
  { id: "ports", title: "Portlar ve işlemler", icon: "network" },
];
const SYS_CARD_TAB = { units: "services", timers: "services", disks: "disks", smart: "disks", usage: "disks", power: "power", energy: "power", journal: "logs", boots: "logs", ports: "ports", top: "ports" };
PAGES.system = () => { if (!$("#sysBody").children.length) $("#sysBody").replaceChildren(h("p", { class: "muted" }, "Yükleniyor...")); sysLoad(); };
async function sysLoad() {
  const s = await getJson("/api/system"); if (!s) { $("#sysBody").textContent = "Veri alınamadı."; return; }
  $("#sysMeta").textContent = `${s.os} | çekirdek ${s.kernel}`;
  const LBL = { start: "Başlat", stop: "Durdur", restart: "Yeniden başlat", enable: "Açılışta başlat", disable: "Açılışta başlatma" };
  const unitAct = async (u, act) => {
    const body = { unit: u.unit, action: act };
    if (act === "stop" || act === "disable") {
      const pw = await askPassword(`${u.label}: ${LBL[act]}`, u.warn || (act === "stop" ? "Servis durdurulur; yeniden başlatana kadar çalışmaz." : "Servis bir sonraki açılışta kendiliğinden başlamaz.")); if (!pw) return;
      body.password = pw;
    } else if (act === "restart" && u.warn && !(await confirmBox(u.label + " yeniden başlatılsın mı?", u.warn, "Yeniden başlat"))) return;
    const r = await postJson("/api/system/unit", body); toast(r.ok ? "Tamam" : r.error || "Başarısız"); setTimeout(sysLoad, 2500);
  };
  const unitInstall = async (u) => {
    const pw = await askPassword(`${u.label} kurulsun mu?`, "Paket indirilip kurulur ve başlatılır (birkaç dakika sürebilir). Güvenlik duvarı açıksa yalnızca ev ağına izin eklenir."); if (!pw) return;
    toast("Kuruluyor, sayfayı kapatmayın...");
    const r = await postJson("/api/system/unit", { unit: u.unit, action: "install", password: pw }); toast(r.ok ? `${u.label} kuruldu` : r.error || "Kurulamadı"); sysLoad();
  };
  const unitJournal = async (u) => {
    const pre = h("pre", { class: "log" }, "Yükleniyor...");
    const p = modal(u.label + " günlüğü", pre, [{ label: "Kapat", value: "x" }]);
    const j = await getJson("/api/system/journal?unit=" + encodeURIComponent(u.unit)); pre.textContent = j ? (j.log || "(boş)") : "Alınamadı."; pre.scrollTop = pre.scrollHeight; await p;
  };
  const unitRow = (u) => {
    const on = u.state === "active", has = (a) => u.actions.includes(a);
    if (u.installed === false) return h("div", { class: "check unit" }, h("div", { class: "grow" }, h("b", {}, u.label), h("div", { class: "muted small" }, u.unit)),
      h("div", { class: "row-gap wrap" }, badge("warn", "kurulu değil"),
        u.installable ? h("button", { class: "btn small primary", onclick: (e) => { e.target.disabled = true; unitInstall(u).finally(() => { e.target.disabled = false; }); } }, "Kur")
          : u.unit === "x11vnc" ? h("a", { class: "btn small primary", href: "#screen" }, "Uzak Ekran'dan kur") : null));
    return h("div", { class: "check unit" }, h("div", { class: "grow" }, h("b", {}, u.label), h("div", { class: "muted small" }, u.unit + " · " + (u.enabled ? "Açılışta açık" : "Açılışta kapalı"))),
      h("div", { class: "row-gap wrap" }, badge(on ? "ok" : "info", on ? "çalışıyor" : "durduruldu"),
        on ? null : has("start") ? h("button", { class: "btn small primary", onclick: () => unitAct(u, "start") }, "Başlat") : null,
        on && has("stop") ? h("button", { class: "btn small danger", onclick: () => unitAct(u, "stop") }, "Durdur") : null,
        has("restart") ? h("button", { class: "btn small", onclick: () => unitAct(u, "restart") }, "Yeniden başlat") : null,
        has("enable") ? h("button", { class: "btn small ghost", onclick: () => unitAct(u, u.enabled ? "disable" : "enable") }, u.enabled ? "Açılışta başlatma" : "Açılışta başlat") : null,
        h("button", { class: "btn small ghost", onclick: () => unitJournal(u) }, "Günlük")));
  };
  const ports = await getJson("/api/system/ports") || [];
  const smartDetail = await getJson("/api/system/smart/status");
  const pw_ = s.power || [], bat = pw_.find((x) => x.kind === "battery"), ac = pw_.find((x) => x.kind === "ac");
  const sm = smartDetail || s.smart;
  const runSmartTest = async (drive, kind) => {
    const pw = await askPassword(`/dev/${drive} — SMART ${kind === "short" ? "Kısa" : "Uzun"} Test`, "Disk kendi kendine sağlık taraması başlatır; arka planda çalışır.");
    if (!pw) return;
    const r = await postJson("/api/system/smart/test", { drive, kind, password: pw });
    toast(r.ok ? "SMART testi başlatıldı" : (r.error || "Başlatılamadı"));
    setTimeout(sysLoad, 1500);
  };
  const upsNode = window.upsAlert ? await window.upsAlert(() => sysLoad()) : null;
  const energyNode = window.energyCard ? await window.energyCard(() => sysLoad()) : null;
  const journalNode = window.journalExplorerCard ? window.journalExplorerCard() : null;
  const ord = (key, node, wide) => { if (node) { node.dataset.ord = key; node.dataset.tab = SYS_CARD_TAB[key]; if (wide) node.classList.add("wide"); } return node; };
  const grid = h("div", { class: "reorder", "data-reorder": "system" });
  const tabs = pageTabs("system", "Sistem sekmeleri", SYS_TABS, [grid]);
  grid.append(...[
      ord("units", card("Sistem servisleri", ...s.units.map(unitRow))),
      ord("power", card("Güç ve batarya",
        ac ? row("Şebeke (AC)", ac.online ? "Bağlı" : "Bağlı değil", ac.online ? "ok" : "warn") : null,
        bat ? row("Pil", `%${bat.pct} · ${({ Charging: "Şarj oluyor", Discharging: "Boşalıyor", Full: "Dolu" })[bat.status] || bat.status}`, bat.status === "Discharging" ? "warn" : "ok") : null,
        !ac && !bat ? h("p", { class: "muted" }, "Güç bilgisi okunamadı.") : null,
        s.scheduled ? h("p", { class: "muted small" }, "Zamanlanmış işlem var: ayrıntı Ayarlar > Güç ve bakım bölümünde.") : null,
        bat ? h("p", { class: "muted small" }, "Sunucu dizüstü bilgisayar olduğu için elektrik kesilirse pille çalışmaya devam eder; pil boşalırken uyarı için Çalışma Durumu'na bir izleme ekleyebilirsiniz.") : null,
        h("a", { class: "btn small", href: "#settings", onclick: () => openSetting("ups") }, "Pil ve UPS ayarları →"))),
      ord("energy", energyNode),
      ord("ports", card("Dinlenen portlar", h("div", { class: "scroll" }, h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Port", "Adres", "Süreç adı", ""].map((x) => h("th", {}, x)))),
        h("tbody", {}, ...ports.map((p) => h("tr", {}, h("td", {}, p.port), h("td", {}, p.host), h("td", {}, p.proc || "-"), h("td", {}, badge(p.public ? "warn" : "ok", p.public ? "Dışa açık" : "Yalnız bu makine"))))))),
        h("p", { class: "muted small" }, "'Dışa açık' olanlar ağdaki diğer cihazlardan görülebilir. Beklemediğiniz bir port görürseniz Güvenlik sayfasına bakın."))),
      ord("top", card("En çok kaynak kullananlar", h("p", { class: "muted" }, "Canlı işlem listesi, servis gruplaması ve geçmiş yavaşlama kayıtları Görevler sayfasına taşındı."),
        h("a", { class: "btn small", href: "#tasks" }, "Tüm işlemler için Görevler →")), true),
      ord("disks", card("Diskler", h("div", { class: "scroll" }, h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Bağlantı noktası", "Tür", "Boyut", "Kullanılan", "Doluluk"].map((x) => h("th", {}, x)))),
        h("tbody", {}, ...s.disks.map((d) => h("tr", {}, h("td", {}, d.mount), h("td", {}, d.type), h("td", {}, d.size), h("td", {}, d.used), h("td", {}, d.pct)))))),
        h("p", { class: "muted small" }, "Fiziksel sürücüler: " + (s.drives.map((d) => `${d.name} ${d.size} ${d.rota ? "(mekanik)" : "(SSD)"} ${d.model}`).join("; ") || "-"))), true),
      ord("smart", card("Disk sağlığı (SMART)", sm.installed
        ? (sm.drives.length ? sm.drives.map((d) => h("div", { class: "check" },
            h("div", { class: "grow" },
              h("b", {}, "/dev/" + d.name), " ",
              badge(d.health === "PASSED" ? "ok" : "bad", trw(d.health)),
              h("div", { class: "muted small" }, [
                d.hours != null ? `${d.hours} saat` : null,
                d.temp != null ? `${d.temp} C` : null,
                d.realloc ? `yeniden eşlenen: ${d.realloc}` : null,
                d.nvme_wear_pct != null ? `NVMe yıpranma: %${d.nvme_wear_pct}` : null,
                d.test_remaining_pct != null ? `Test sürüyor (%${100 - d.test_remaining_pct})` : null,
              ].filter(Boolean).join(" · ")),
              d.last_test ? h("div", { class: "muted small" }, d.last_test) : null),
            h("div", { class: "row-gap" },
              h("button", { class: "btn small ghost", onclick: () => runSmartTest(d.name, "short") }, "Kısa test"),
              h("button", { class: "btn small ghost", onclick: () => runSmartTest(d.name, "long") }, "Uzun test")))) : h("p", { class: "muted" }, "Sürücü bulunamadı."))
        : [h("p", { class: "muted" }, "SMART araçları kurulu değil. Mekanik disk ömrünü izlemek için kurmanız önerilir."), h("button", { class: "btn small", onclick: () => { window.__termPrefill = "sudo apt install -y smartmontools"; location.hash = "#terminal"; } }, "Kurulum komutunu terminale yaz")],
        h("p", { class: "muted small" }, "Mekanik disklerde 'yeniden eşlenen sektör' sayısı artıyorsa disk ölüyor demektir; hemen yedek alın."))),
      ord("journal", journalNode, true),
      ord("boots", card("Son açılış/kapanışlar", h("pre", { class: "log small" }, s.boots.join("\n") || "-")), true),
      ord("usage", h("div", { id: "sysDiskBox" }, card("Yer kaplayanlar", h("p", { class: "muted" }, "Yükleniyor...")))),
      ord("timers", h("div", { id: "sysTimersBox" }, card("Zamanlanmış görevler", h("p", { class: "muted" }, "Yükleniyor..."))))].filter(Boolean));
  $("#sysBody").replaceChildren(
    upsNode,
    s.failed.length ? h("div", { class: "alert bad" }, h("span", { class: "dot bad" }), h("b", {}, "Başarısız systemd servisleri"), h("span", { class: "muted" }, s.failed.join(", "))) : null,
    s.reboot_required ? h("div", { class: "alert warn" }, h("span", { class: "dot bad" }), h("b", {}, "Yeniden başlatma gerekli"), h("span", { class: "muted" }, "Güncellemeler için sunucunun yeniden başlatılması gerekiyor.")) : null,
    tabs.bar, grid);
  tabs.pick();
  await cardOrder.apply(grid);
  loadDiskUsage("/", false, true);
  loadTimers();
}
let duCurPath = "/";
async function loadDiskUsage(path, refresh = false, cachedOnly = false) {
  duCurPath = path || "/";
  const box = $("#sysDiskBox"); if (!box) return;
  if (!cachedOnly) {
    box.replaceChildren(card("Yer kaplayanlar", h("p", { class: "muted" }, `${duCurPath} taranıyor... (büyük klasörler 15–45 sn sürebilir)`)));
  }
  const q = `path=${encodeURIComponent(duCurPath)}${refresh ? "&refresh=1" : ""}${cachedOnly ? "&cached=1" : ""}`;
  const [du, fcRes, dfRows] = await Promise.all([
    getJson(`/api/system/disk-usage?${q}`),
    getJson("/api/blackbox/disk-forecast"),
    SERVER.caps && SERVER.caps.docker ? getJson("/api/docker/df") : Promise.resolve(null),
  ]);
  if (!$("#sysDiskBox")) return;
  const fc = fcRes && fcRes.forecast;
  const fcEl = fc ? h("p", { class: "small " + (fc.days_left != null && fc.days_left <= 14 ? "err" : "muted") },
    fc.days_left != null
      ? `Dolma tahmini: ~${fc.days_left} gün (${fc.gb_per_day} GB/gün · boş ${fc.avail_gb} GB)`
      : `Günlük değişim: ${fc.gb_per_day >= 0 ? "+" : ""}${fc.gb_per_day} GB/gün (boş ${fc.avail_gb} GB)`) : null;
  const parent = duCurPath === "/" ? null : (duCurPath.slice(0, duCurPath.lastIndexOf("/")) || "/");
  const quick = h("div", { class: "row-gap wrap", style: "margin-bottom:8px" },
    ...["/", "/home", "/var", "/var/log", "/opt"].map((p) =>
      h("button", { class: "btn small" + (duCurPath === p && du && du.items ? " primary" : " ghost"), onclick: () => loadDiskUsage(p) }, p)));
  const headRow = h("div", { class: "du-crumbs row-gap wrap" },
    parent ? h("button", { class: "btn small ghost", onclick: () => loadDiskUsage(parent) }, "↑ Üst klasör") : null,
    h("code", { class: "grow" }, duCurPath),
    h("button", { class: "btn small primary", onclick: () => loadDiskUsage(duCurPath, !!(du && du.items)) }, du && du.items ? "Yeniden tara" : "Klasörü tara"));
  const items = du && du.items;
  const maxB = items && items.length ? Math.max(1, items[0].bytes) : 1;
  const list = items === null ? h("p", { class: "muted small" }, "Diski yormamak için otomatik tam tarama yapılmaz; incelemek istediğiniz klasöre veya 'Klasörü tara' düğmesine tıklayın.")
    : items && items.length ? h("div", { class: "du-list" }, ...items.slice(0, 15).map((it) =>
        h("button", { type: "button", class: "du-row", onclick: () => loadDiskUsage(it.path) },
          h("div", { class: "du-top" }, h("span", { class: "ell" }, document.createTextNode(it.name)), h("span", { class: "num" }, fmtBytes(it.bytes))),
          h("div", { class: "du-bar" }, h("div", { class: "du-fill", style: `width:${Math.max(2, Math.round(100 * it.bytes / maxB))}%` })))))
    : h("p", { class: "muted small" }, du ? "Alt klasör bulunamadı." : "Disk kullanımı okunamadı veya zaman aşımına uğradı.");
  const partNote = du && du.partial ? h("p", { class: "muted small" }, "Kısmi sonuç (bazı klasörler zaman aşımı veya izin sınırı nedeniyle atlandı).") : null;
  const dockerSummary = dfRows && dfRows.length
    ? h("p", { class: "muted small", style: "margin-top:8px" }, "Docker: " + dfRows.map((r) => `${r.Type} ${r.Size} (geri kazanılabilir ${r.Reclaimable})`).join(" · "))
    : null;
  box.replaceChildren(card("Yer kaplayanlar", fcEl, quick, headRow, list, partNote, dockerSummary));
}
async function loadTimers() {
  const box = $("#sysTimersBox"); if (!box) return;
  const res = await getJson("/api/system/timers");
  if (!$("#sysTimersBox")) return;
  if (!res) { box.replaceChildren(card("Zamanlanmış görevler", h("p", { class: "muted" }, "Veri alınamadı."))); return; }
  const fmtTs = (t) => t ? new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "-";
  const timerAct = async (t, action) => {
    const lbl = action === "enable" ? "Aç" : action === "disable" ? "Kapat" : "Şimdi çalıştır";
    const note = t.critical && action === "disable"
      ? `${t.unit} sistem bakımı için önemlidir (güncelleme/disk/günlük). Kapatmak istediğinizden emin misiniz?`
      : `${t.unit} zamanlayıcısı için "${lbl}" işlemi uygulanacak.`;
    const pw = await askPassword(`${t.unit} — ${lbl}`, note);
    if (!pw) return;
    const r = await postJson("/api/system/timer", { unit: t.unit, action, password: pw });
    toast(r.ok ? "Uygulandı" : (r.error || "Başarısız"));
    loadTimers();
  };
  const timers = res.timers || [];
  const crons = res.crons || [];
  const tNodes = timers.length ? timers.map((t) => {
    const on = t.state === "enabled" || t.state === "enabled-runtime";
    const cls = on ? "ok" : t.state === "disabled" ? "info" : "muted";
    return h("div", { class: "check unit" },
      h("div", { class: "grow" },
        h("b", {}, document.createTextNode(t.unit)),
        h("div", { class: "muted small" }, `Sonraki: ${fmtTs(t.next)} · Son: ${fmtTs(t.last)}`)),
      h("div", { class: "row-gap wrap" },
        badge(cls, t.state),
        t.can_toggle ? h("button", { class: "btn small", onclick: () => timerAct(t, on ? "disable" : "enable") }, on ? "Kapat" : "Aç") : null,
        h("button", { class: "btn small ghost", onclick: () => timerAct(t, "start") }, "Çalıştır")));
  }) : [h("p", { class: "muted" }, "Systemd zamanlayıcısı yok.")];
  const cronEl = crons.length ? h("details", { class: "tk-ev", style: "margin-top:10px" },
    h("summary", {}, h("b", {}, `Cron görevleri (${crons.length})`)),
    h("div", { class: "scroll" }, h("table", { class: "mini" },
      h("thead", {}, h("tr", {}, ...["Zaman", "Kullanıcı", "Kaynak", "Komut"].map((x) => h("th", {}, x)))),
      h("tbody", {}, ...crons.map((c) => h("tr", {},
        h("td", {}, h("code", {}, c.schedule)),
        h("td", {}, document.createTextNode(c.user)),
        h("td", {}, document.createTextNode(c.source)),
        h("td", {}, h("code", { class: "tk-cmd" }, c.cmd)))))))) : h("p", { class: "muted small", style: "margin-top:8px" }, "Kayıtlı cron görevi yok.");
  const c = card("Zamanlanmış görevler", ...tNodes, cronEl);
  box.replaceChildren(c);
  if (window.renderCronEditor) await window.renderCronEditor(c);
}
$("#sysRefresh").onclick = () => sysLoad();

/* ---------- Calisma Durumu (izleme) ---------- */
PAGES.monitors = () => { every(monLoad, 8000); };
async function monLoad() {
  const m = await getJson("/api/monitors"); if (!m) return;
  if (cardOrder.busy()) return;   // surukleme sirasinda liste yenilenmesin
  $("#monBody").replaceChildren(...m.map((x, i) => h("div", { class: "card mon", style: `--i:${i}`, "data-ord": x.id },
    h("div", { class: "svc-top" }, h("div", { class: "ava", style: `background:${x.ok === false ? "#dc2626" : x.ok ? "#16a34a" : "#64748b"}` }, iconSvg("monitors", 20)),
      h("div", { class: "grow", title: x.type.toUpperCase() + " " + x.target }, h("b", { class: "ell" }, ["router", "internet", "dns"].includes(x.id) ? tr(x.name) : document.createTextNode(x.name)), h("span", { class: "muted ell" }, x.type.toUpperCase() + " " + x.target)),
      h("span", { class: "state" }, h("span", { class: "dot " + (x.paused ? "off" : x.ok ? "on" : x.ok === false ? "bad" : "off") }), x.paused ? "duraklatıldı" : x.ok ? "çevrimiçi" : x.ok === false ? "yanıt yok" : "bekleniyor")),
    h("div", { class: "bars" }, ...x.bars.map((b) => h("i", { class: b ? "up" : "down" }))),
    h("div", { class: "res" }, h("span", {}, x.ms != null ? Math.round(x.ms) + " ms" : "-"), h("span", {}, x.uptime != null ? "%" + x.uptime + " erişilebilir" : ""), x.avg ? h("span", {}, "ort. " + Math.round(x.avg) + " ms") : null),
    h("div", { class: "acts" }, h("button", { class: "btn small", onclick: () => monForm(x) }, "Düzenle"), h("button", { class: "btn small", onclick: async () => { await postJson("/api/monitors/pause", { id: x.id, paused: !x.paused }); monLoad(); } }, x.paused ? "Sürdür" : "Duraklat"), h("button", { class: "btn small danger", onclick: async () => { if (await confirmBox(x.name + " silinsin mi?", "İzleme geçmişi de silinir.", "Sil")) { await postJson("/api/monitors/delete", { id: x.id }); monLoad(); } } }, "Sil")))));
  await cardOrder.apply($("#monBody"));
  markSeen($("#monBody"));
}
$("#monAdd").onclick = () => monForm(null);
async function monForm(edit) {
  const name = h("input", { type: "text", placeholder: "Ad (örn. Jellyfin)", value: edit ? edit.name : "" });
  const type = h("select", {}, ...[["http", "HTTP/HTTPS adresi"], ["ping", "Ping (IP veya ad)"], ["tcp", "TCP port (adres:port)"], ["dns", "DNS çözümleme"]].map(([v, l]) => h("option", { value: v, selected: !!edit && edit.type === v }, l)));
  const target = h("input", { type: "text", placeholder: `https://${location.hostname}:18096`, value: edit ? edit.target : "" });
  type.onchange = () => { target.placeholder = { http: `https://${location.hostname}:18096`, ping: "192.168.1.1", tcp: location.hostname + ":445", dns: "example.com" }[type.value]; };
  const r = await modal(edit ? "İzlemeyi düzenle" : "İzleme ekle", [h("p", { class: "muted" }, "Sunucu bu hedefi her 30 saniyede bir dener ve geçmişi tutar. Hedef yanıt vermezse Genel Bakış'ta uyarı çıkar."), h("label", { class: "fld" }, h("span", {}, "Ad"), name), h("label", { class: "fld" }, h("span", {}, "Tür"), type), h("label", { class: "fld" }, h("span", {}, "Hedef"), target)],
    [{ label: "Vazgeç", value: "no" }, { label: edit ? "Kaydet" : "Ekle", value: "ok", kind: "primary" }]);
  if (r !== "ok") return;
  const body = { name: name.value, type: type.value, target: target.value };
  const res = await postJson(edit ? "/api/monitors/edit" : "/api/monitors/add", edit ? { ...body, id: edit.id } : body);
  toast(res.ok ? (edit ? "Kaydedildi" : "Eklendi") : res.error || "Eklenemedi"); monLoad();
}
