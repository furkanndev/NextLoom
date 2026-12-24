"use strict";
/* Ayarlar sayfasi: ustte sekmeler, altta secilen sekmenin kartlari (hepsi acik). Diger kartlarin icerigi kendi dosyalarindadir. */

/* ---------- DOM'suz bolum (tests/test_settings_ui.py Node ile dener) ---------- */
const SET_TABS = [
  { id: "general", title: "Genel", icon: "settings" },
  { id: "account", title: "Hesap ve güvenlik", icon: "security" },
  { id: "notify", title: "Bildirimler", icon: "notify" },
  { id: "power", title: "Güç ve bakım", icon: "set-power" },
  { id: "links", title: "Bağlantılar", icon: "link" },
];

/* Karti gelmeyen ayari ve bos kalan sekmeyi atar; istenen ayarin sekmesi, yoksa kayitli sekme, o da yoksa ilki secilir */
function setLayout(items, saved, want) {
  const tabs = SET_TABS.map((t) => ({ ...t, items: items.filter((x) => x.tab === t.id && x.node) })).filter((t) => t.items.length);
  const hit = tabs.find((t) => t.items.some((x) => x.id === want)) || tabs.find((t) => t.id === saved) || tabs[0];
  return { tabs, active: hit ? hit.id : null };
}

/* Zamanlama ozeti: "Kapalı", "Cum, Paz 03:00", "Her gün 03:00", "Haftada 5 gün 03:00" */
function schedLabel(enabled, days, time) {
  if (!enabled || !days.length) return tr("Kapalı");
  const names = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
  const when = days.length === 7 ? tr("Her gün") : days.length > 3 ? tr(`Haftada ${days.length} gün`) : [...days].sort((a, b) => a - b).map((d) => tr(names[d])).join(", ");
  return when + " " + time;
}

/* ---------- sayfa ---------- */
const setStatus = (text, level) => h("span", { class: "set-st" + (level ? " " + level : "") }, text);
const withStatus = (node, statusEl) => { node.statusEl = statusEl; return node; };   // kart basliginin yaninda gorunen durum
let setSeq = 0, setWant = null;

/* Baska sayfadaki baglantinin dogru ayari acmasi icin: once bu, sonra #settings */
function openSetting(id) { setWant = id; }

function setCard(x) {
  const node = x.node, title = node.firstElementChild;
  if (!node.hasAttribute("data-card-key")) node.setAttribute("data-card-key", title.textContent);   // "?" aciklamasi kartin asil adiyla bulunur
  title.replaceChildren(h("span", {}, x.title), node.statusEl);
  node.id = "set-" + x.id;
  return node;
}

function setDraw(root, items, want) {
  const { tabs, active } = setLayout(items, store.get("hl_tab_settings"), want);
  const box = h("div", { class: "set-cards" }, ...tabs.flatMap((t) => t.items.map((x) => { const node = setCard(x); node.dataset.tab = t.id; return node; })));
  const bar = pageTabs("settings", "Ayar sekmeleri", tabs, [box]);
  if (want && active) openTab("settings", active);   // kaydetme sonrasi yeniden cizimde ayni sekmede kal
  root.replaceChildren(bar.bar, box);
  bar.pick(active);
}

PAGES.settings = async () => {
  const root = $("#setBody"), seq = ++setSeq;
  if (!root.children.length) root.replaceChildren(h("p", { class: "muted" }, "Yükleniyor..."));
  const opt = (name, ...args) => (window[name] ? window[name](...args) : null);
  const [info, totp, cert, hw, update, reboot, notify, exportCard, statusPage] = await Promise.all([
    getJson("/api/settings/info"), opt("totpCard"), certCard(), opt("hwPowerCard", () => PAGES.settings()), autoUpdateCard(), autoRebootCard(), notifyCard(), opt("exportCard"), opt("statusPageCard")]);
  if (seq !== setSeq) return;   // bu arada sayfa yeniden istendi; son istek cizer
  const want = setWant; setWant = null;
  setDraw(root, [
    { tab: "general", id: "look", node: appearanceCard(), title: "Görünüm ve dil" },
    { tab: "general", id: "cert", node: cert, title: "Cihaza sertifika kur" },
    { tab: "account", id: "password", node: panelPasswordCard(), title: "Panel parolası" },
    { tab: "account", id: "linux", node: linuxPasswordCard(info || {}), title: "Sunucu parolası" },
    { tab: "account", id: "totp", node: totp, title: "İki faktörlü doğrulama" },
    { tab: "account", id: "sessions", node: sessionsCard(info || {}), title: "Oturumlar" },
    { tab: "notify", id: "notify", node: notify, title: "Bildirimler" },
    { tab: "power", id: "power", node: powerCard(), title: "Güç" },
    { tab: "power", id: "ups", node: hw, title: "UPS ve pil koruması" },
    { tab: "power", id: "update", node: update, title: "Otomatik güncelleme" },
    { tab: "power", id: "reboot", node: reboot, title: "Otomatik yeniden başlatma" },
    { tab: "links", id: "status", node: statusPage, title: "Durum sayfası" },
    { tab: "links", id: "export", node: exportCard, title: "Dışa aktarma" },
  ], want);
  const target = want && document.getElementById("set-" + want);
  if (target) target.scrollIntoView({ block: "center" });
};

/* Sayfadan cikinca bosalt: donuste eski kartlara yazilanlar yeni veri gelince silinmesin */
addEventListener("hashchange", () => { if (location.hash !== "#settings") { setWant = null; setSeq++; $("#setBody").replaceChildren(); } });

/* ---------- hesap kartlari ---------- */
const setField = (label, ac) => { const i = h("input", { type: "password", autocomplete: ac }); return [h("label", { class: "fld" }, h("span", {}, label), i), i]; };

function panelPasswordCard() {
  const [l1, cur] = setField("Mevcut panel parolası", "current-password"), [l2, nw] = setField("Yeni panel parolası (en az 10 karakter)", "new-password"), [l3, nw2] = setField("Yeni parola (tekrar)", "new-password");
  const msg = h("p", { class: "err", role: "alert" });
  return card("Panel parolası", h("p", { class: "muted small" }, "Panele girişte kullandığınız parola. Değişince diğer tüm oturumlar kapanır."), l1, l2, l3, msg,
    h("button", { class: "btn primary", type: "button", onclick: async () => {
      msg.textContent = ""; if (nw.value !== nw2.value) { msg.textContent = "Parolalar eşleşmiyor."; return; }
      const r = await postJson("/api/settings/panel-password", { current: cur.value, new: nw.value });
      if (r.ok) { toast("Panel parolası değişti. Diğer oturumlar kapatıldı."); cur.value = nw.value = nw2.value = ""; } else msg.textContent = r.error || "Başarısız.";
    } }, "Panel parolasını değiştir"));
}

function linuxPasswordCard(info) {
  const [l1, pp] = setField("Panel parolası (doğrulama)", "current-password"), [l2, lp] = setField("Yeni sunucu parolası (en az 8 karakter)", "new-password");
  const msg = h("p", { class: "err", role: "alert" });
  return card("Sunucu kullanıcı parolası", h("p", { class: "muted small" }, `Kullanıcı: ${info.linux_user || "-"}. SSH, Uzak Masaüstü (RDP) ve Cockpit girişi için geçerlidir.`), l1, l2, msg,
    h("button", { class: "btn primary", type: "button", onclick: async () => {
      msg.textContent = ""; if (!(await confirmBox("Sunucu parolası değişsin mi?", `"${info.linux_user}" kullanıcısının parolası değişir. SSH, Uzak Masaüstü ve Cockpit için yeni parola gerekir.`, "Değiştir", "danger"))) return;
      const r = await postJson("/api/settings/linux-password", { panel_password: pp.value, new: lp.value });
      if (r.ok) { toast("Sunucu parolası değişti"); pp.value = lp.value = ""; } else msg.textContent = r.error || "Başarısız.";
    } }, "Sunucu parolasını değiştir"),
    h("p", { class: "muted small" }, "Kullanıcı adı panelden değiştirilemez: panel, otomatik giriş, Samba ve Docker yolları bu ada bağlıdır. Güvenli adımlar için Yardım > Hesap yönetimi bölümüne bakın."));
}

function sessionsCard(info) {
  const list = info.session_list || [];
  const node = card("Oturumlar", ...sessionRows(list),
    h("p", { class: "muted small" }, "Oturumlar 12 saat sonra kendiliğinden kapanır. Tanımadığınız bir cihaz görürseniz oturumunu kapatın ve panel parolasını değiştirin."),
    info.sessions !== 1 ? h("button", { class: "btn", type: "button", onclick: async () => { const r = await postJson("/api/settings/revoke-sessions", {}); toast(r.ok ? r.closed + " oturum kapatıldı" : "Başarısız"); PAGES.settings(); } }, "Diğer oturumları kapat") : null);
  return info.sessions == null ? node : withStatus(node, setStatus(T(`${info.sessions} oturum açık`, `${info.sessions} open`)));
}
