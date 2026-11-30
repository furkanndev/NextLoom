"use strict";
/* Ek sayfalar: uyarilar, Docker bakim, Guvenlik, Ag, Yedekler, Etkinlik, Ayarlar. Sunucu verisi yalnizca DOM dugumleri olarak yazilir. */

const card = (title, ...kids) => h("div", { class: "card sect" }, title ? h("h3", {}, title) : null, ...kids);
const badge = (level, text) => h("span", { class: "badge " + level }, text);
const row = (k, v, level) => h("div", { class: "kv" }, h("span", { class: "k" }, k), h("span", { class: "v" }, level ? badge(level, v) : v));
const fmtSize = (n) => fmtBytes(n);
const fmtTime = (t) => new Date(t * 1000).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "medium" });
async function getJson(path, opts) { const r = await api(path, opts).catch(() => null); if (!r) return null; return r.ok ? r.json() : null; }
async function postJson(path, json) {
  const r = await api(path, { json }).catch(() => null); if (!r) return { ok: false, error: "Sunucuya ulaşılamadı." };
  const j = await r.json().catch(() => ({})); return { ok: r.ok, ...j };
}
function askPassword(title, note) {
  const inp = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "current-password" });
  return modal(title, [note ? h("p", { class: "muted" }, note) : null, inp], [{ label: "Vazgeç", value: "no" }, { label: "Onayla", value: "ok", kind: "primary" }]).then((v) => v === "ok" ? inp.value : null);
}

/* ---------- uyarilar (Genel Bakis) ---------- */
PAGES.loadAlerts = async () => {
  const a = await getJson("/api/alerts"); if (!a) return;
  const box = $("#alerts");
  if (!a.length) { box.replaceChildren(h("div", { class: "alert ok" }, h("span", { class: "dot on" }), "Her şey yolunda görünüyor.")); return; }
  box.replaceChildren(...a.map((x) => h(x.view ? "a" : "div", { class: "alert " + x.level, href: x.view ? "#" + x.view : null },
    h("span", { class: "dot " + (x.level === "bad" ? "bad" : "warn") }), h("b", {}, x.title), x.detail ? h("span", { class: "muted" }, x.detail) : null)));
};

/* ---------- Docker bakim (Servisler sayfasi) ---------- */
PAGES.dockerCard = async () => {
  const rows = await getJson("/api/docker/df"); if (!rows) return;
  const act = (kind, label) => h("button", { class: "btn small", onclick: async () => {
    if (!(await confirmBox(label + "?", "Kullanılmayan veriler kalıcı olarak silinir. Çalışan servisler etkilenmez.", "Temizle", "danger"))) return;
    const r = await postJson("/api/docker/prune", { kind }); toast(r.ok ? "Temizlendi" : "Hata: " + (r.output || r.error)); PAGES.dockerCard();
  } }, label);
  $("#svcExtra").replaceChildren(card("Docker disk kullanımı",
    h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Tür", "Toplam", "Boyut", "Geri kazanılabilir"].map((x) => h("th", {}, x)))),
      h("tbody", {}, ...rows.map((r) => h("tr", {}, h("td", {}, r.Type), h("td", {}, r.TotalCount), h("td", {}, r.Size), h("td", {}, r.Reclaimable))))),
    h("div", { class: "acts-row" }, act("builder", "Derleme önbelleğini temizle"), act("dangling", "Etiketsiz imajları sil"), act("images", "Kullanılmayan tüm imajları sil"))));
};

/* ---------- Guvenlik ---------- */
PAGES.security = () => { secLoad(false); };
async function secLoad(force) {
  $("#secBody").replaceChildren(h("p", { class: "muted" }, "Taranıyor... (güncelleme listesi birkaç saniye sürebilir)"));
  const s = await getJson("/api/security" + (force ? "?force=1" : "")); if (!s) { $("#secBody").textContent = "Veri alınamadı."; return; }
  $("#secMeta").textContent = "Son tarama: " + fmtTime(s.t);
  const ssh = s.ssh || {};
  const checks = [
    ["Güvenlik duvarı (UFW)", s.ufw_active ? "Etkin" : "Kapalı", s.ufw_active ? "ok" : "bad", "Gelen bağlantıları kurallara göre süzer."],
    ["Herkese açık UFW kuralları", s.ufw_open_any.length ? s.ufw_open_any.length + " kural" : "Yok", s.ufw_open_any.length ? "warn" : "ok", "Kaynağı 'Anywhere' olan kurallar. Yalnızca ev ağına açmanız önerilir."],
    ["SSH parola girişi", ssh.passwordauthentication === "yes" ? "Açık" : "Kapalı", ssh.passwordauthentication === "yes" ? "warn" : "ok", "Kapalıyken yalnızca SSH anahtarıyla girilir (daha güvenli)."],
    ["SSH root girişi", ssh.permitrootlogin || "-", ["no", "without-password", "prohibit-password"].includes(ssh.permitrootlogin) ? "ok" : "warn", "Önerilen: no veya yalnızca anahtarla (prohibit-password)."],
    ["Parolasız sudo", s.sudo_nopasswd_all ? "Var" : "Yok", s.sudo_nopasswd_all ? "warn" : "ok", "Sunucu kullanıcısı parola sormadan root olabilir. Panel parolası bu yüzden çok önemlidir."],
    ["fail2ban", s.fail2ban ? "Çalışıyor" : "Kurulu değil", s.fail2ban ? "ok" : "info", "Tekrarlayan başarısız girişleri otomatik engeller."],
    ["Başarısız SSH girişi (7 gün)", String(s.failed_logins), s.failed_logins > 20 ? "warn" : "ok", s.failed_ips.length ? "En çok: " + s.failed_ips.map((x) => x[0] + " (" + x[1] + ")").join(", ") : "Kayıt yok."],
    ["Bekleyen güncellemeler", s.updates + " (" + s.security_updates + " güvenlik)", s.security_updates ? "warn" : s.updates ? "info" : "ok", "Terminalde güncellemek için aşağıdaki düğmeyi kullanın."],
    ["Yeniden başlatma gerekli", s.reboot_required ? "Evet" : "Hayır", s.reboot_required ? "warn" : "ok", "Çekirdek veya kritik kütüphane güncellendiyse gerekir."],
  ];
  const upd = h("button", { class: "btn small", onclick: () => { window.__termPrefill = "sudo apt update && sudo apt upgrade"; location.hash = "#terminal"; } }, "Güncellemeyi terminale yaz");
  $("#secBody").replaceChildren(
    card("Kontrol listesi", ...checks.map(([k, v, lv, d]) => h("div", { class: "check" }, h("div", {}, h("b", {}, k), h("div", { class: "muted small" }, d)), badge(lv, v))), h("div", { class: "acts-row" }, upd)),
    h("div", { class: "grid2" },
      card("UFW kuralları", h("div", { class: "scroll" }, h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Port", "İşlem", "Kaynak", "Not"].map((x) => h("th", {}, x)))),
        h("tbody", {}, ...s.ufw_rules.map((r) => h("tr", {}, h("td", {}, r.to), h("td", {}, r.action), h("td", { class: r.from.startsWith("Anywhere") ? "warn-t" : "" }, r.from), h("td", {}, r.note))))))),
      card("Dinleyen portlar", h("p", { class: "muted small" }, "Yerel = yalnızca sunucunun kendisi; Ağ = diğer cihazlar da erişebilir."),
        h("div", { class: "chips" }, ...s.ports.map((p) => h("span", { class: "chip" }, h("span", { class: "dot " + (p.local ? "on" : "warn") }), p.port + (p.local ? " yerel" : " ağ")))),
        h("h3", { style: "margin-top:14px" }, "Açık oturumlar"),
        s.sessions.length ? h("div", { class: "scroll" }, h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Tür", "Kullanıcı", "Nereden", "Başlangıç"].map((x) => h("th", {}, x)))),
          h("tbody", {}, ...s.sessions.map((x) => h("tr", {}, h("td", {}, x.kind), h("td", {}, x.user), h("td", {}, x.from || "yerel"), h("td", {}, x.since)))))) : h("div", { class: "muted" }, "-"))));
}
PAGES.__secRefresh = () => secLoad(true);

/* ---------- Ag ---------- */
PAGES.network = () => { netLoad(); };
async function netLoad() {
  const n = await getJson("/api/network"); if (!n) { $("#netBody").textContent = "Veri alınamadı."; return; }
  const p = n.ping, w = n.wifi, ev = n.wifi_events;
  const wifiBad = ev.counts.beacon_loss + ev.counts.disconnect;
  $("#netMeta").textContent = n.default_dev ? "Çıkış arayüzü: " + n.default_dev : "";
  const cards = [
    card("Bağlantı sağlığı",
      row("Ağ geçidi (router)", n.gateway || "yok"),
      p ? row("Gecikme (ort./en yüksek)", p.avg + " / " + p.max + " ms", p.avg > 30 ? "warn" : "ok") : null,
      p ? row("Paket kaybı", "%" + p.loss, p.loss > 0 ? "bad" : "ok") : null,
      row("DNS çözümleme", n.dns.ok ? n.dns.ms + " ms" : "Başarısız", n.dns.ok ? (n.dns.ms > 300 ? "warn" : "ok") : "bad")),
    w ? card("Wi-Fi",
      row("Ağ adı", w.essid || "-"), row("Sinyal", (w.signal || "-") + " dBm", w.signal && w.signal < -70 ? "warn" : "ok"),
      row("Frekans", (w.freq || "-") + " GHz" + (w.dfs ? " (DFS kanalı)" : ""), w.dfs ? "warn" : null), row("Hız", (w.rate || "-") + " Mb/s"),
      w.dfs ? h("p", { class: "muted small" }, "DFS kanalları radar algılayınca router tarafından değiştirilir ve bağlantı kısa süre kopar. Router'da 5 GHz kanalını 36-48 arasına sabitlemeniz önerilir.") : null)
      : card("Wi-Fi", h("p", { class: "muted" }, "Bu arayüz kablosuz değil.")),
    card("Wi-Fi olayları (7 gün)",
      row("Sinyal kaybı (beacon loss)", String(ev.counts.beacon_loss), ev.counts.beacon_loss > 3 ? "warn" : "ok"),
      row("Bağlantı kopması", String(ev.counts.disconnect), ev.counts.disconnect > 2 ? "warn" : "ok"),
      row("Kanal değişimi", String(ev.counts.channel_switch)),
      wifiBad > 5 ? h("p", { class: "muted small" }, "Sık kopma var: kanalı değiştirmeyi, USB adaptörü güç tasarrufundan çıkarmayı ya da kabloya geçmeyi deneyin. Yardım > Sorun giderme bölümüne bakın.") : null,
      ev.last.length ? h("pre", { class: "log small" }, ev.last.join("\n")) : null),
    card("Arayüzler", h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Ad", "Durum", "Hız", "Adres"].map((x) => h("th", {}, x)))),
      h("tbody", {}, ...n.ifaces.map((i) => h("tr", {}, h("td", {}, i.name), h("td", {}, i.state), h("td", {}, i.speed ? i.speed + " Mb/s" : "-"), h("td", {}, i.addrs.join(", ") || "-")))))),
    card("Tailscale (evin dışından erişim)", row("Konteyner", n.tailscale.state === "running" ? "Çalışıyor" : n.tailscale.state === "missing" ? "Yok" : "Kapalı", n.tailscale.state === "running" ? "ok" : "info"),
      n.tailscale.status ? h("pre", { class: "log small" }, n.tailscale.status) : h("p", { class: "muted small" }, "Servisler sayfasından Tailscale'i başlatın; kurulum adımları Yardım sayfasında.")),
  ];
  $("#netBody").replaceChildren(h("div", { class: "grid2" }, ...cards.filter(Boolean)));
}

/* ---------- Yedekler ---------- */
PAGES.backups = () => { every(bkLoad, 4000); };
async function bkLoad() {
  const b = await getJson("/api/backups"); if (!b) return;
  const running = b.job.state === "running";
  $("#bkRun").disabled = running; $("#bkRun").textContent = running ? "Yedekleniyor..." : "Şimdi yedekle";
  $("#bkMeta").textContent = b.items.length ? `${b.items.length} yedek, ${fmtSize(b.total)}` : "Henüz yedek yok";
  const ret = h("select", { onchange: async (e) => { await postJson("/api/backups/settings", { retention: +e.target.value }); toast("Kaydedildi"); } },
    ...[3, 7, 14, 30].map((n) => h("option", { value: n, selected: n === b.retention }, n + " yedek")));
  const auto = h("input", { type: "checkbox", checked: b.auto_backup, onchange: async (e) => { await postJson("/api/backups/settings", { auto_backup: e.target.checked }); toast(e.target.checked ? "Otomatik yedek açıldı" : "Otomatik yedek kapatıldı"); } });
  $("#bkBody").replaceChildren(
    b.job.state === "error" ? h("div", { class: "alert bad" }, h("span", { class: "dot bad" }), h("b", {}, "Son yedek başarısız"), h("span", { class: "muted" }, b.job.error)) : null,
    card("Zamanlama", h("label", { class: "inline" }, auto, " Otomatik yedekle, her gece saat "), h("select", { "aria-label": "Yedek saati", onchange: async (e) => { const r = await postJson("/api/backups/settings", { auto_hour: +e.target.value }); toast(r.ok ? "Kaydedildi" : r.error || "Başarısız"); } }, ...Array.from({ length: 24 }, (_, i) => h("option", { value: i, selected: i === b.auto_hour }, String(i).padStart(2, "0") + ":00"))),
      h("label", { class: "inline" }, "Saklanacak yedek sayısı: ", ret),
      h("p", { class: "muted small" }, "Yedekler " + b.dir + " klasöründe tutulur (yalnızca sizin kullanıcınız okuyabilir). Bu klasör sunucunun diskindedir; sunucu bozulursa kaybolur. Önemli yedekleri düzenli olarak indirip başka yere saklayın.")),
    card("Yedek dosyaları", h("div", { class: "scroll" }, h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Ad", "Boyut", "Tarih", ""].map((x) => h("th", {}, x)))),
      h("tbody", {}, ...(b.items.length ? b.items.map((it) => h("tr", {}, h("td", {}, it.name), h("td", {}, fmtSize(it.size)), h("td", {}, fmtTime(it.mtime)),
        h("td", { class: "acts" }, h("button", { class: "btn small", onclick: () => bkDownload(it.name) }, "İndir"), " ",
          h("button", { class: "btn small danger", onclick: () => bkDelete(it.name) }, "Sil")))) : [h("tr", {}, h("td", { colspan: 4, class: "muted" }, "Henüz yedek yok."))]))))),
    (b.job.warnings || []).length ? h("div", { class: "alert warn" }, h("span", { class: "dot warn" }), h("b", {}, "Son yedek uyarıları"), ...b.job.warnings.map((w) => h("span", { class: "muted" }, w))) : null,
    card("Bu yedekte neler var?",
      h("b", {}, "Servis ayarları ve panel"), h("ul", { class: "list" }, ...b.includes.map((p) => h("li", {}, p))),
      h("b", {}, "Uygulamalar sayfasından kurulan uygulamalar"),
      (b.apps || []).length ? h("ul", { class: "list" }, ...b.apps.map((a) => h("li", {}, h("b", {}, a.name), h("span", { class: "muted small" }, " " + a.paths.join(", ")),
        a.skipped.length ? h("div", { class: "muted small" }, h("span", {}, "Yedeğe girmeyen:"), " " + a.skipped.join(", ")) : null)))
        : h("p", { class: "muted small" }, "Katalogdan kurulu uygulama yok."),
      h("p", { class: "muted small" }, "Verisi olan uygulamalar, verileri tutarlı kopyalanabilsin diye yedek sırasında birkaç saniye durdurulur ve hemen yeniden başlatılır."),
      h("p", { class: "muted small" }, "Yedek; parola kasası veritabanını, Caddy sertifika anahtarlarını ve Samba parolasını (.env) içerir. İndirmek için panel parolası gerekir; dosyayı güvenli bir yerde saklayın. Geri yükleme adımları Yardım > Yedekleme bölümündedir.")),
    card("Bu yedekte neler YOK?", h("ul", { class: "list" }, ...(b.excludes || []).map((x) => h("li", {}, h("b", {}, x.path), h("div", { class: "muted small" }, x.why)))),
      h("p", { class: "muted small" }, "Bunlar büyük olduğu için yedeğe bilerek alınmaz. Fotoğraflarınızı ve önemli dosyalarınızı ayrıca harici bir diske ya da başka bir bilgisayara kopyalayın (ör. Samba ağ sürücüsünden sürükleyip bırakarak).")));
}
async function bkDownload(name) {
  const pw = await askPassword("Yedeği indir", "Yedek hassas veriler içerir. Devam etmek için panel parolanızı girin."); if (!pw) return;
  const r = await postJson("/api/backups/token", { name, password: pw });
  if (!r.ok) { toast(r.error || "İzin verilmedi"); return; }
  location.assign("/api/backups/download?token=" + encodeURIComponent(r.token));
}
async function bkDelete(name) { if (await confirmBox(name + " silinsin mi?", "Yedek kalıcı olarak silinir.", "Sil")) { await postJson("/api/backups/delete", { name }); bkLoad(); } }

/* ---------- Etkinlik ---------- */
const AUDIT_LABELS = { "giris.basarili": "Giriş yapıldı", "giris.basarisiz": "Başarısız giriş", cikis: "Çıkış yapıldı", "servis.start": "Servis başlatıldı", "servis.stop": "Servis durduruldu",
  "servis.restart": "Servis yeniden başlatıldı", "guc.reboot": "Sunucu yeniden başlatıldı", "guc.poweroff": "Sunucu kapatıldı", "dosya.yukle": "Dosya yüklendi", "dosya.mkdir": "Klasör oluşturuldu",
  "dosya.delete": "Silindi", "dosya.rename": "Yeniden adlandırıldı", "ayar.panel_parolasi": "Panel parolası değişti", "ayar.linux_parolasi": "Sunucu kullanıcı parolası değişti",
  "ayar.samba_parolasi": "Samba parolası değişti", "ayar.oturumlar_kapatildi": "Diğer oturumlar kapatıldı", "ayar.oturum_kapatildi": "Bir oturum kapatıldı", "ayar.servis_parolasi": "Servis parolası değişti", "yedek.olusturuldu": "Yedek alındı", "yedek.silindi": "Yedek silindi",
  "yedek.indirme_izni": "Yedek indirme izni", "yedek.ayar": "Yedek ayarı", "yedek.hata": "Yedek hatası", "docker.temizlik": "Docker temizliği",
  "sistem.start": "Sistem servisi başlatıldı", "sistem.stop": "Sistem servisi durduruldu", "sistem.restart": "Sistem servisi yeniden başlatıldı", "sistem.enable": "Servis açılışa eklendi", "sistem.disable": "Servis açılıştan çıkarıldı",
  "guc.zamanla": "Zamanlı güç işlemi", "guc.zamanlama_iptal": "Zamanlı güç işlemi iptal",
  "otomatik_yeniden_baslat.ayar": "Otomatik yeniden başlatma ayarı", "otomatik_yeniden_baslat.bekliyor": "Otomatik yeniden başlatma bekliyor", "otomatik_yeniden_baslat.baslat": "Otomatik yeniden başlatma başladı",
  "otomatik_yeniden_baslat.iptal": "Otomatik yeniden başlatma iptal", "otomatik_yeniden_baslat.atlandi": "Otomatik yeniden başlatma atlandı", "otomatik_yeniden_baslat.bekleyen_iptal": "Bekleyen yeniden başlatma iptal edildi" };
PAGES.audit = async () => {
  const rows = await getJson("/api/audit?limit=300"); if (!rows) return;
  $("#auBody").replaceChildren(...(rows.length ? rows.map((r) => h("tr", {}, h("td", {}, fmtTime(r.t)), h("td", {}, AUDIT_LABELS[r.action] || r.action), h("td", { class: "wrap" }, r.detail || ""), h("td", {}, r.device || "-"), h("td", {}, r.ip)))
    : [h("tr", {}, h("td", { colspan: 5, class: "muted" }, "Henüz kayıt yok."))]));
};

/* ---------- Ayarlar ---------- */
PAGES.settings = async () => {
  const info = await getJson("/api/settings/info") || {};
  const field = (label, type, ph, ac) => { const i = h("input", { type, placeholder: ph || "", autocomplete: ac || "off" }); return [h("label", { class: "fld" }, h("span", {}, label), i), i]; };
  const msg = () => h("p", { class: "err", role: "alert" });

  // panel parolasi
  const [l1, cur] = field("Mevcut panel parolası", "password", "", "current-password");
  const [l2, nw] = field("Yeni panel parolası (en az 10 karakter)", "password", "", "new-password");
  const [l3, nw2] = field("Yeni parola (tekrar)", "password", "", "new-password");
  const m1 = msg();
  const b1 = h("button", { class: "btn primary", type: "button", onclick: async () => {
    m1.textContent = ""; if (nw.value !== nw2.value) { m1.textContent = "Parolalar eşleşmiyor."; return; }
    const r = await postJson("/api/settings/panel-password", { current: cur.value, new: nw.value });
    if (r.ok) { toast("Panel parolası değişti. Diğer oturumlar kapatıldı."); cur.value = nw.value = nw2.value = ""; } else m1.textContent = r.error || "Başarısız.";
  } }, "Panel parolasını değiştir");

  // linux parolasi
  const [l4, pp] = field("Panel parolası (doğrulama)", "password", "", "current-password");
  const [l5, lp] = field("Yeni sunucu parolası (en az 8 karakter)", "password", "", "new-password");
  const m2 = msg();
  const b2 = h("button", { class: "btn primary", type: "button", onclick: async () => {
    m2.textContent = ""; if (!(await confirmBox("Sunucu parolası değişsin mi?", `"${info.linux_user}" kullanıcısının parolası değişir. SSH, Uzak Masaüstü ve Cockpit için yeni parola gerekir.`, "Değiştir", "danger"))) return;
    const r = await postJson("/api/settings/linux-password", { panel_password: pp.value, new: lp.value });
    if (r.ok) { toast("Sunucu parolası değişti"); pp.value = lp.value = ""; } else m2.textContent = r.error || "Başarısız.";
  } }, "Sunucu parolasını değiştir");


  const rev = h("button", { class: "btn", onclick: async () => { const r = await postJson("/api/settings/revoke-sessions", {}); toast(r.ok ? r.closed + " oturum kapatıldı" : "Başarısız"); PAGES.settings(); } }, "Diğer oturumları kapat");

  $("#setBody").replaceChildren(h("div", { class: "grid2" },
    card("Panel parolası", h("p", { class: "muted small" }, "Panele girişte kullandığınız parola. Değişince diğer tüm oturumlar kapanır."), l1, l2, l3, m1, b1),
    card("Sunucu kullanıcı parolası", h("p", { class: "muted small" }, `Kullanıcı: ${info.linux_user || "-"}. SSH, Uzak Masaüstü (RDP) ve Cockpit girişi için geçerlidir.`), l4, l5, m2, b2,
      h("p", { class: "muted small" }, "Kullanıcı adı panelden değiştirilemez: panel, otomatik giriş, Samba ve Docker yolları bu ada bağlıdır. Güvenli adımlar için Yardım > Hesap yönetimi bölümüne bakın.")),
    card("Oturumlar", row("Açık oturum sayısı", String(info.sessions ?? "-")), ...sessionRows(info.session_list || []), h("p", { class: "muted small" }, "Oturumlar 12 saat sonra kendiliğinden kapanır. Tanımadığınız bir cihaz görürseniz oturumunu kapatın ve panel parolasını değiştirin."), rev),
    await certCard(),
    appearanceCard(), powerCard(), await autoUpdateCard(), await autoRebootCard(), await notifyCard()));
  makeCollapsible($("#setBody"));
};

/* Ayarlar kartlari: tek sutunlu liste; basliga tiklayinca acilir/kapanir, durum bu tarayicida hatirlanir (varsayilan: kapali) */
const SET_SUB = () => Object.fromEntries(Object.entries({
  "Panel parolası": T("Panele giriş parolanızı değiştirin", "Change the password you use to log in to the panel"),
  "Sunucu kullanıcı parolası": T("SSH, Uzak Masaüstü ve Cockpit girişi", "SSH, Remote Desktop and Cockpit login"),
  "Oturumlar": T("Panele giren cihazlar; tanımadığınızı kapatın", "Devices logged in to the panel; close any you do not know"),
  "Cihaza sertifika kur (Android / iPhone)": T("Telefondaki 'bağlantı gizli değil' uyarısını kaldırır", "Removes the 'connection is not private' warning on a phone"),
  "Görünüm ve dil": T("Tema, renk, yoğunluk, açılış sayfası, dil", "Theme, colour, density, start page, language"),
  "Güç": T("Sunucuyu kapat / yeniden başlat ya da zamanla", "Shut down / restart the server or schedule it"),
  "Boşta otomatik yeniden başlatma": T("Seçtiğiniz gün ve saatte, sunucu boştaysa", "On the days and time you pick, if the server is idle"),
  "Uyarı eşikleri ve bildirimler": T("Ne zaman uyarılsın, telefona bildirim gitsin mi", "When to warn and whether to notify your phone"),
}).map(([k, v]) => [tr(k), v]));   // basliklar h() ile cevrilmis olabilir
function makeCollapsible(root) {
  const subs = SET_SUB();
  const cards = [...root.querySelectorAll(".card.sect")].filter((c) => c.firstElementChild && c.firstElementChild.tagName === "H3");
  const set = (c, open, save = true) => { c.classList.toggle("open", open); c._head.setAttribute("aria-expanded", open ? "true" : "false"); if (save) store.set(c._key, open ? "1" : "0"); };
  for (const c of cards) {
    const rest = [...c.children].slice(1), title = c.firstElementChild, name = title.textContent; c._key = "hl_sect_" + name;
    const head = h("div", { class: "sect-head", role: "button", tabindex: "0" }, h("div", { class: "sect-text" }, title, subs[name] ? h("p", { class: "sect-sub" }, subs[name]) : null));
    const body = h("div", { class: "sect-body" }, ...rest);
    c.replaceChildren(head, body); c._head = head; c.classList.add("collapsible");
    head.onclick = () => set(c, !c.classList.contains("open"));
    head.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); head.onclick(); } };
    set(c, store.get(c._key) === "1", false);
  }
  root.prepend(h("div", { class: "set-tools" }, h("button", { class: "btn ghost small", type: "button", onclick: () => cards.forEach((c) => set(c, true)) }, "Tümünü aç"),
    h("button", { class: "btn ghost small", type: "button", onclick: () => cards.forEach((c) => set(c, false)) }, "Tümünü kapat")));
}

function ago(t) {
  if (!t) return "-"; const d = Math.max(0, Date.now() / 1000 - t);
  return d < 60 ? "az önce" : d < 3600 ? Math.floor(d / 60) + " dk önce" : d < 86400 ? Math.floor(d / 3600) + " sa önce" : fmtTime(t);
}
function sessionRows(list) {
  return list.map((s) => h("div", { class: "check sess" },
    h("div", { class: "grow" }, h("b", {}, s.device + (s.current ? " (bu cihaz)" : "")),
      h("div", { class: "muted small" }, "Adres: " + s.ip + " · Giriş: " + fmtTime(s.login) + " · Son işlem: " + ago(s.seen))),
    s.current ? badge("ok", "Bu oturum") : h("button", { class: "btn small danger", onclick: async () => {
      const r = await postJson("/api/settings/revoke-session", { id: s.id }); toast(r.ok ? "Oturum kapatıldı" : r.error || "Başarısız"); PAGES.settings();
    } }, "Kapat")));
}

async function certCard() {
  const ca = await getJson("/api/ca-info");
  if (!ca || !ca.ok) return null;
  const steps = {
    iphone: [T("Aşağıdaki 'Sertifikayı indir' düğmesine Safari'den basın ve 'İzin ver' deyin.", "Tap the 'Download certificate' button below in Safari and choose 'Allow'."),
      T("Ayarlar > Genel > VPN ve Aygıt Yönetimi > NextLoom/Caddy Local Authority profilini yükleyin.", "Settings > General > VPN & Device Management > install the NextLoom/Caddy Local Authority profile."),
      T("Ayarlar > Genel > Hakkında > Sertifika Güven Ayarları'nda sertifikayı açın.", "Settings > General > About > Certificate Trust Settings > turn the certificate on.")],
    android: [T("Aşağıdaki 'Sertifikayı indir' düğmesine Chrome'dan basın (NextLoom-Caddy-CA.crt dosyası iner).", "Tap the 'Download certificate' button below in Chrome (the NextLoom-Caddy-CA.crt file downloads)."),
      T("Ayarlar > Güvenlik ve gizlilik > Diğer güvenlik ayarları > Şifreleme ve kimlik bilgileri > Sertifika yükle > CA sertifikası'nı açın (menü adı marka/sürüme göre değişir; arama kutusuna 'sertifika' yazın).", "Settings > Security & privacy > More security settings > Encryption & credentials > Install a certificate > CA certificate (the menu name varies by brand/version; search 'certificate' in Settings)."),
      T("'Yine de yükle' uyarısını onaylayıp indirilen dosyayı seçin.", "Confirm the 'Install anyway' warning and pick the downloaded file.")],
  };
  const list = h("ol", { class: "steps" }); const show = (k) => list.replaceChildren(...steps[k].map((x) => h("li", {}, h("span", {}, x))));
  const dev = /Android/i.test(navigator.userAgent) ? "android" : "iphone"; show(dev);
  return card("Cihaza sertifika kur (Android / iPhone)",
    h("p", { class: "muted small" }, "Tarayıcının 'bağlantı gizli değil' uyarısını kalıcı olarak kaldırır. Bu genel sertifikadır; özel anahtar sunucuda kalır."),
    seg([["iphone", "iPhone / iPad"], ["android", "Android"]], dev, show), list,
    h("div", { class: "acts-row" }, h("a", { class: "btn primary", href: "/ca.crt" }, "Sertifikayı indir")),
    h("p", { class: "muted small" }, "Parmak izi (SHA-256), kurarken karşılaştırabilirsiniz:"), h("code", { class: "fp" }, ca.sha256));
}

/* ---------- Gorunum + Dil + Guc (Ayarlar) ---------- */
function seg(options, current, onPick) {
  const wrap = h("div", { class: "seg", role: "group" });
  for (const [v, label] of options) wrap.append(h("button", { type: "button", class: "seg-b" + (v === current ? " on" : ""), "aria-pressed": v === current ? "true" : "false", onclick: () => { onPick(v); wrap.querySelectorAll(".seg-b").forEach((b) => { const on = b.dataset.v === v; b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); }); }, "data-v": v }, label));
  return wrap;
}
function prefRow(label, control) { return h("div", { class: "pref" }, h("span", {}, label), control); }
function appearanceCard() {
  const startOpts = [["overview", "Genel Bakış"], ["services", "Servisler"], ["monitors", "Çalışma Durumu"], ["terminal", "Terminal"], ["files", "Dosyalar"]];
  const sel = h("select", { onchange: (e) => setPref("start", e.target.value) }, ...startOpts.map(([v, l]) => h("option", { value: v, selected: prefs.start === v }, l)));
  const lang = h("select", { onchange: (e) => setLang(e.target.value) }, ...Object.entries(LANGS).map(([v, l]) => h("option", { value: v, selected: LANG === v }, l)));
  const dots = h("div", { class: "swatches" }, ...Object.entries(ACCENTS).map(([k, c]) => h("button", { type: "button", class: "sw" + (prefs.accent === k ? " on" : ""), style: `background:${c[0]}`, title: k, "aria-label": k,
    onclick: (e) => { setPref("accent", k); dots.querySelectorAll(".sw").forEach((b) => b.classList.remove("on")); e.currentTarget.classList.add("on"); } })));
  return card("Görünüm ve dil",
    h("p", { class: "muted small" }, "Bu tarayıcıda saklanır. Dil değişince sayfa yenilenir."),
    prefRow("Görünüm stili", seg([["classic", "Klasik"], ["calm", "Sakin"], ["console", "Konsol"], ["bold", "Cesur"], ["apple", "Apple"], ["stone", "Taş"], ["flow", "Akış"]], prefs.style, (v) => setPref("style", v))),
    prefRow("Tema", seg([["auto", "Otomatik (sistem)"], ["light", "Açık tema"], ["dark", "Koyu tema"]], prefs.theme, (v) => setPref("theme", v))),
    prefRow("Vurgu rengi", dots),
    prefRow("Yoğunluk", seg([["comfortable", "Rahat"], ["compact", "Sıkışık"]], prefs.density, (v) => setPref("density", v))),
    prefRow("Animasyonlar", seg([["on", "Animasyon açık"], ["off", "Animasyon kapalı"]], prefs.motion, (v) => setPref("motion", v))),
    prefRow("Açılış sayfası", sel),
    prefRow("Dil", lang));
}
function powerCard() {
  const mins = h("input", { type: "number", min: "1", max: "1440", value: "30", "aria-label": "Dakika sonra" });
  const pw = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "off" });
  const kind = h("select", {}, h("option", { value: "poweroff" }, "Sunucuyu kapat"), h("option", { value: "reboot" }, "Yeniden başlat"));
  const msg = h("p", { class: "err", role: "alert" });
  const call = async (body) => { msg.textContent = ""; const r = await postJson("/api/powersched", { ...body, password: pw.value }); if (r.ok) { toast(body.mode === "cancel" ? "İptal edildi" : "Zamanlandı"); pw.value = ""; } else msg.textContent = r.error || "Başarısız."; };
  return card("Güç",
    h("p", { class: "muted small" }, "Sunucuyu hemen yeniden başlatın ya da kapatın. Kapatırsanız Wake-on-LAN ile açabilirsiniz."),
    h("div", { class: "row-gap" }, h("button", { class: "btn danger", onclick: powerDialog }, "Şimdi yeniden başlat / kapat")),
    h("h3", { class: "sub" }, "Zamanlı kapatma / yeniden başlatma"),
    h("div", { class: "row-gap wrap" }, kind, h("span", { class: "muted" }, "Dakika sonra"), mins),
    h("label", { class: "fld" }, h("span", {}, "Panel parolası"), pw), msg,
    h("div", { class: "row-gap" }, h("button", { class: "btn primary", onclick: () => call({ mode: kind.value, minutes: +mins.value }) }, "Zamanla"), h("button", { class: "btn", onclick: () => call({ mode: "cancel" }) }, "Zamanlamayı iptal et")));
}

/* ---------- Zamanli otomatik guncelleme (sistem paketleri + secilen servisler) ---------- */
async function autoUpdateCard() {
  const a = await getJson("/api/autoupdate"); if (!a) return null;
  const DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
  const days = new Set(a.days), picked = new Set(a.containers);
  const en = h("input", { type: "checkbox", checked: a.enabled });
  const dayBtns = DAYS.map((d, i) => h("button", { type: "button", class: "seg-b" + (days.has(i) ? " on" : ""), "aria-pressed": days.has(i) ? "true" : "false",
    onclick: (e) => { days.has(i) ? days.delete(i) : days.add(i); e.currentTarget.classList.toggle("on", days.has(i)); e.currentTarget.setAttribute("aria-pressed", days.has(i)); } }, d));
  const everyDay = h("button", { type: "button", class: "btn ghost small", onclick: () => { const all = days.size < 7; days.clear(); if (all) for (let i = 0; i < 7; i++) days.add(i); dayBtns.forEach((b, i) => { b.classList.toggle("on", days.has(i)); b.setAttribute("aria-pressed", days.has(i)); }); } }, "Her gün");
  const time = h("input", { type: "time", value: a.time, "aria-label": "Saat" });
  const idle = h("input", { type: "number", min: "1", max: "120", value: String(a.idle_minutes), "aria-label": "Boşta kalma süresi (dakika)" });
  const apt = h("input", { type: "checkbox", checked: a.apt, disabled: !a.has_apt });
  const stateTxt = { available: "yeni sürüm var", current: "güncel", unknown: "denetlenemiyor" };
  const svcList = a.compose.length ? h("div", { class: "chips" }, ...a.compose.map((n) => h("label", { class: "chip" },
    h("input", { type: "checkbox", checked: picked.has(n), onchange: (e) => { e.target.checked ? picked.add(n) : picked.delete(n); } }), " " + n,
    a.updates[n] ? h("span", { class: "muted small" }, " (" + (stateTxt[a.updates[n]] || a.updates[n]) + ")") : null)))
    : h("p", { class: "muted small" }, "docker compose ile yönetilen servis yok.");
  const pw = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "off" });
  const msg = h("p", { class: "err", role: "alert" });
  const call = async (body, ok) => { msg.textContent = ""; const r = await postJson("/api/autoupdate", { ...body, password: pw.value }); if (r.ok) { toast(ok); pw.value = ""; PAGES.settings(); } else msg.textContent = r.error || "Başarısız."; };
  let status;
  if (a.running) status = h("div", { class: "alert warn" }, h("span", { class: "dot bad" }), h("b", {}, "Otomatik güncelleme şu an çalışıyor"));
  else if (a.pending_since) status = h("div", { class: "alert warn" }, h("span", { class: "dot bad" }), h("b", {}, "Güncelleme bekliyor"),
    h("span", { class: "muted" }, a.reasons.length ? "Şu an kullanımda: " + a.reasons.join(", ") : `Sunucu boşta; ${Math.max(0, a.idle_minutes * 60 - a.idle_for)} sn sonra başlayacak.`));
  else status = h("p", { class: "muted small" }, a.enabled && a.next ? "Sonraki zamanlanan an: " + fmtDate(a.next) : "Kapalı.");
  return card("Otomatik güncelleme",
    h("p", { class: "muted small" }, "Seçtiğiniz gün ve saatte, sunucu boştaysa sistem paketleri ve işaretlediğiniz servisler güncellenir. Sunucu kullanımdaysa beklenir (otomatik yeniden başlatmadaki ölçütlerle aynı). Sonuç, bildirim kanalınız varsa telefonunuza gönderilir."),
    status,
    a.last_at ? h("p", { class: "muted small" }, "Son çalışma (" + fmtDate(a.last_at) + "): " + a.last_result) : null,
    h("label", { class: "inline" }, en, " Otomatik güncelleme açık"),
    h("div", { class: "seg", role: "group" }, ...dayBtns), everyDay,
    h("div", { class: "row-gap wrap" }, h("span", { class: "muted" }, "Saat"), time, h("span", { class: "muted" }, "Boşta kalma süresi (dakika)"), idle),
    h("label", { class: "inline" }, apt, " Sistem paketlerini (apt) güncelle"),
    h("h3", { class: "sub" }, "Otomatik güncellenecek servisler"),
    h("p", { class: "muted small" }, "Yalnızca işaretlediklerinize dokunulur. Veritabanı içeren ya da sık bozulan uygulamaları (örn. Immich) işaretlemeyin; onları sürüm notlarını okuyup Servisler sayfasından elle güncelleyin. Her servis ayrı güncellenir; çok konteynerli bir uygulamada (sunucu + veritabanı gibi) ya tüm parçalarını işaretleyin ya da hiçbirini. Durdurduğunuz servisler başlatılmaz."),
    svcList,
    h("label", { class: "fld" }, h("span", {}, "Panel parolası"), pw), msg,
    h("div", { class: "row-gap" },
      h("button", { class: "btn primary", onclick: () => call({ enabled: en.checked, days: [...days].sort(), time: time.value, idle_minutes: +idle.value, apt: apt.checked, containers: [...picked].sort() }, "Kaydedildi") }, "Kaydet"),
      a.pending_since ? h("button", { class: "btn", onclick: () => call({ cancel: true }, "Bekleyen güncelleme iptal edildi") }, "Bekleyeni iptal et") : null),
    h("p", { class: "muted small" }, "İpucu: güncellemeyi yeniden başlatmadan yaklaşık 1 saat önceye koyun (örn. 03:00 güncelleme, 04:00 yeniden başlatma) ve aşağıda 'Yalnızca güncelleme yeniden başlatma istiyorsa' seçeneğini açın. Böylece sunucu yalnızca gerektiğinde yeniden başlar."));
}

/* ---------- Bosta otomatik yeniden baslatma ---------- */
async function autoRebootCard() {
  const a = await getJson("/api/autoreboot"); if (!a) return null;
  const DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
  const days = new Set(a.days);
  const en = h("input", { type: "checkbox", checked: a.enabled });
  const dayBtns = DAYS.map((d, i) => h("button", { type: "button", class: "seg-b" + (days.has(i) ? " on" : ""), "aria-pressed": days.has(i) ? "true" : "false",
    onclick: (e) => { days.has(i) ? days.delete(i) : days.add(i); e.currentTarget.classList.toggle("on", days.has(i)); e.currentTarget.setAttribute("aria-pressed", days.has(i)); } }, d));
  const everyDay = h("button", { type: "button", class: "btn ghost small", onclick: () => { const all = days.size < 7; days.clear(); if (all) for (let i = 0; i < 7; i++) days.add(i); dayBtns.forEach((b, i) => { b.classList.toggle("on", days.has(i)); b.setAttribute("aria-pressed", days.has(i)); }); } }, "Her gün");
  const time = h("input", { type: "time", value: a.time, "aria-label": "Saat" });
  const idle = h("input", { type: "number", min: "1", max: "120", value: String(a.idle_minutes), "aria-label": "Boşta kalma süresi (dakika)" });
  const need = h("input", { type: "checkbox", checked: a.only_if_required });
  const pw = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "off" });
  const msg = h("p", { class: "err", role: "alert" });
  const call = async (body, ok) => { msg.textContent = ""; const r = await postJson("/api/autoreboot", { ...body, password: pw.value }); if (r.ok) { toast(ok); pw.value = ""; PAGES.settings(); } else msg.textContent = r.error || "Başarısız."; };
  let status;
  if (a.firing) status = h("div", { class: "alert warn" }, h("span", { class: "dot bad" }), h("b", {}, "Sunucu 1 dakika içinde yeniden başlıyor"));
  else if (a.pending_since) status = h("div", { class: "alert warn" }, h("span", { class: "dot bad" }), h("b", {}, "Yeniden başlatma bekliyor"),
    h("span", { class: "muted" }, a.reasons.length ? "Şu an kullanımda: " + a.reasons.join(", ") : `Sunucu boşta; ${Math.max(0, a.idle_minutes * 60 - a.idle_for)} sn sonra yeniden başlayacak.`));
  else status = h("p", { class: "muted small" }, a.enabled && a.next ? "Sonraki zamanlanan an: " + fmtDate(a.next) : "Kapalı.");
  return card("Boşta otomatik yeniden başlatma",
    h("p", { class: "muted small" }, "Seçtiğiniz gün ve saatte sunucu kullanımda değilse yeniden başlatılır. Kullanımdaysa beklenir ve boşalır boşalmaz yeniden başlatılır. Kullanım: açık terminal, SSH/RDP/VNC bağlantısı, Samba'da açık dosya, yoğun işlemci ya da ağ trafiği, yedekleme veya güncelleme."),
    status,
    h("label", { class: "inline" }, en, " Otomatik yeniden başlatma açık"),
    h("div", { class: "seg", role: "group" }, ...dayBtns), everyDay,
    h("div", { class: "row-gap wrap" }, h("span", { class: "muted" }, "Saat"), time, h("span", { class: "muted" }, "Boşta kalma süresi (dakika)"), idle),
    h("label", { class: "inline" }, need, " Yalnızca güncelleme yeniden başlatma istiyorsa"),
    h("label", { class: "fld" }, h("span", {}, "Panel parolası"), pw), msg,
    h("div", { class: "row-gap" },
      h("button", { class: "btn primary", onclick: () => call({ enabled: en.checked, days: [...days].sort(), time: time.value, idle_minutes: +idle.value, only_if_required: need.checked }, "Kaydedildi") }, "Kaydet"),
      a.pending_since || a.firing ? h("button", { class: "btn", onclick: () => call({ cancel: true }, "Bekleyen yeniden başlatma iptal edildi") }, "Bekleyeni iptal et") : null),
    h("p", { class: "muted small" }, "Disk şifrelemesi (LUKS) kullanıyorsanız açılışta parola istenir; bu durumda otomatik yeniden başlatma kullanmayın."));
}

/* ---------- baglantilar ---------- */
$("#secRefresh").onclick = () => secLoad(true);
$("#netRefresh").onclick = () => netLoad();
$("#bkRun").onclick = async () => { const r = await postJson("/api/backups/run", {}); toast(r.ok ? "Yedekleme başladı" : r.error || "Başlatılamadı"); bkLoad(); };
