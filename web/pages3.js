"use strict";
/* Sunucular, Guncellemeler ve Bildirim ayarlari */

/* ---------- Sunucular ---------- */
PAGES.servers = () => { every(srvLoad, 15000); };
async function srvLoad() {
  const j = await getJson("/api/servers"); if (!j) return;
  const inApp = !!(window.pywebview && window.pywebview.api && window.pywebview.api.switch_server);
  const me = h("div", { class: "card srv", style: "--i:0" },
    h("div", { class: "svc-top" }, h("div", { class: "ava", style: "background:#2563eb" }, iconSvg("servers", 20)),
      h("div", { class: "grow" }, h("b", { class: "ell" }, document.createTextNode(SERVER.hostname || "-")), h("span", { class: "muted ell" }, [SERVER.os, SERVER.ip].filter(Boolean).join(" · "))),
      h("span", { class: "state" }, h("span", { class: "dot on" }), "Bu sunucu")),
    h("div", { class: "res" }, h("span", {}, SERVER.running != null ? `${SERVER.running} / ${SERVER.containers} Docker` : ""), h("span", {}, SERVER.kernel || "")));
  const others = j.servers.map((s, i) => h("div", { class: "card srv", style: `--i:${i + 1}` },
    h("div", { class: "svc-top" }, h("div", { class: "ava", style: `background:${s.ok ? "#16a34a" : "#dc2626"}` }, iconSvg("servers", 20)),
      h("div", { class: "grow", title: s.url }, h("b", { class: "ell" }, document.createTextNode(s.name)), h("span", { class: "muted ell" }, s.url)),
      h("span", { class: "state" }, h("span", { class: "dot " + (s.ok ? "on" : "bad") }), s.ok ? "çevrimiçi" : "yanıt yok")),
    h("div", { class: "res" }, h("span", {}, s.ms != null ? s.ms + " ms" : (s.error || "-"))),
    h("div", { class: "acts" },
      h("a", { class: "btn small primary", href: s.url, target: "_blank", rel: "noopener" }, "Paneli aç"),
      inApp ? h("button", { class: "btn small", onclick: () => window.pywebview.api.switch_server(s.url) }, "Bu uygulamada aç") : null,
      h("button", { class: "btn small danger", onclick: async () => { if (await confirmBox(s.name + " silinsin mi?", "Yalnızca bu listeden kalkar; sunucunun kendisine bir şey olmaz.", "Sil")) { await postJson("/api/servers/delete", { id: s.id }); srvLoad(); } } }, "Sil"))));
  $("#srvMeta").textContent = `${j.servers.filter((s) => s.ok).length + 1} / ${j.servers.length + 1} çevrimiçi`;
  $("#srvBody").replaceChildren(
    h("div", { class: "callout note" }, h("b", {}, "Bilgi"), h("span", {}, "Her sunucu kendi panelini çalıştırır (Yardım > Başka bir sunucuya kurulum). Buraya diğer panellerin adresini eklersiniz; panel yalnızca ayakta olup olmadığını yoklar ve tek tıkla o sunucunun paneline götürür. Başka panellerin parolası bu sunucuda saklanmaz.")),
    h("div", { class: "cards" }, me, ...others));
  markSeen($("#srvBody .cards"));
}
$("#srvAdd").onclick = async () => {
  const name = h("input", { type: "text", placeholder: "Ad (örn. Ofis sunucusu)" }), url = h("input", { type: "text", placeholder: "https://192.168.1.20:18000" });
  const r = await modal("Sunucu ekle", [h("p", { class: "muted" }, "Diğer sunucunun panel adresini girin. Yalnızca ev ağı, Tailscale veya yerel ağ adresleri kabul edilir."), h("label", { class: "fld" }, h("span", {}, "Ad"), name), h("label", { class: "fld" }, h("span", {}, "Adres"), url)],
    [{ label: "Vazgeç", value: "no" }, { label: "Ekle", value: "ok", kind: "primary" }]);
  if (r !== "ok") return;
  const res = await postJson("/api/servers/add", { name: name.value, url: url.value });
  toast(res.ok ? "Eklendi" : res.error || "Eklenemedi"); srvLoad();
};

/* ---------- Guncellemeler ---------- */
PAGES.updates = () => { every(updLoad, 6000); };
async function updLoad() {
  const j = await getJson("/api/updates"); if (!j) { $("#updBody").textContent = "Veri alınamadı."; return; }
  const running = j.job.state === "running";
  $("#updMeta").textContent = j.count ? `${j.count} güncelleme (${j.security} güvenlik)` : "Sistem güncel";
  const run = async () => {
    const pw = await askPassword("Güncellemeler kurulsun mu?", "Bekleyen tüm paketler kurulur. Birkaç dakika sürebilir; işlem sunucuda arka planda çalışır, bu sayfayı kapatabilirsiniz."); if (!pw) return;
    const r = await postJson("/api/updates/upgrade", { password: pw }); toast(r.ok ? "Güncelleme başladı" : r.error || "Başlatılamadı"); updLoad();
  };
  $("#updBody").replaceChildren(
    j.reboot_required ? h("div", { class: "alert warn" }, h("span", { class: "dot bad" }), h("b", {}, "Yeniden başlatma gerekli"), h("span", { class: "muted" }, "Güncellemeler için sunucunun yeniden başlatılması gerekiyor.")) : null,
    h("div", { class: "grid2" },
      card("Bekleyen paketler", j.count ? h("div", { class: "scroll" }, h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Paket", "Sürüm", ""].map((x) => h("th", {}, x)))),
        h("tbody", {}, ...j.packages.map((p) => h("tr", {}, h("td", {}, p.name), h("td", {}, p.version), h("td", {}, p.security ? badge("warn", "güvenlik") : "")))))) : h("p", { class: "muted" }, "Bekleyen güncelleme yok."),
        h("div", { class: "row-gap wrap" },
          h("button", { class: "btn primary", disabled: running || !j.count, onclick: run }, running ? "Çalışıyor..." : "Tümünü güncelle"),
          h("button", { class: "btn", disabled: running, onclick: async () => { const r = await postJson("/api/updates/check", {}); toast(r.ok ? "Denetleniyor" : r.error || "Başarısız"); updLoad(); } }, "Yeniden denetle"))),
      card("Son işlem günlüğü", h("pre", { class: "log small" }, j.log || "Henüz bir işlem yok."),
        h("p", { class: "muted small" }, running ? "İşlem sürüyor..." : j.job.state === "error" ? "Son işlem hata ile bitti; günlüğe bakın." : j.job.state === "done" ? "Son işlem tamamlandı." : ""))));
}
$("#updRefresh").onclick = async () => { const r = await postJson("/api/updates/check", {}); toast(r.ok ? "Denetleniyor" : r.error || "Başarısız"); updLoad(); };

/* ---------- Bildirim ve esik ayarlari (Ayarlar sayfasina eklenir) ---------- */
async function notifyCard() {
  const c = await getJson("/api/settings/notify") || { thresholds: {}, kind: "" };
  const th = c.thresholds;
  const num = (k, label, min = 1, max = 120) => { const i = h("input", { type: "number", value: th[k] ?? "", min: String(min), max: String(max) }); return [h("label", { class: "pref" }, h("span", {}, label), i), i]; };
  const [r1, dw] = num("disk_warn", "Disk uyarı eşiği (%)", 50, 99), [r2, db] = num("disk_bad", "Disk kritik eşiği (%)", 51, 100), [r3, tw] = num("temp_warn", "Sıcaklık uyarı eşiği (°C)", 40, 110), [r4, tb] = num("temp_bad", "Sıcaklık kritik eşiği (°C)", 41, 120), [r5, mw] = num("mem_warn", "Bellek uyarı eşiği (%)", 50, 100), [r6, bcpu] = num("bb_cpu_on", "Kara kutu CPU eşiği (%)", 50, 99), [r7, bio] = num("bb_io_on", "Kara kutu disk bekleme eşiği (%)", 15, 95), [r8, bmem] = num("bb_mem_avail_on", "Kara kutu düşük boş RAM (%)", 2, 40), [r9, bdur] = num("bb_start_after", "Kara kutu en az süre (sn)", 30, 600), [r10, bdays] = num("bb_keep_days", "Kara kutu saklama süresi (gün)", 7, 90);
  const kind = h("select", {}, ...[["", "Kapalı"], ["ntfy", "ntfy"], ["telegram", "Telegram"], ["webhook", "Genel webhook"]].map(([v, l]) => h("option", { value: v, selected: c.kind === v }, l)));
  const url = h("input", { type: "text", value: c.url || "", placeholder: "https://ntfy.sh/konu-adiniz" });
  const token = h("input", { type: "password", placeholder: c.token_set ? "(kayıtlı; değiştirmek için yazın)" : "Bot token", autocomplete: "off" });
  const chat = h("input", { type: "text", value: c.chat || "", placeholder: "Sohbet kimliği" });
  const pw = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "off" });
  const msg = h("p", { class: "err", role: "alert" });
  const body = () => ({ password: pw.value, kind: kind.value, url: url.value, token: token.value, chat: chat.value, thresholds: { disk_warn: dw.value, disk_bad: db.value, temp_warn: tw.value, temp_bad: tb.value, mem_warn: mw.value, bb_cpu_on: bcpu.value, bb_io_on: bio.value, bb_mem_avail_on: bmem.value, bb_start_after: bdur.value, bb_keep_days: bdays.value } });
  return card("Uyarı eşikleri ve bildirimler",
    h("p", { class: "muted small" }, "Eşik aşılınca Genel Bakış'ta uyarı çıkar. Bir bildirim kanalı seçerseniz aynı uyarılar ile Kara Kutu yavaşlama/OOM teşhisleri (suçlusuyla birlikte) telefonunuza gönderilir."),
    r1, r2, r3, r4, r5, r6, r7, r8, r9, r10,
    h("label", { class: "fld" }, h("span", {}, "Bildirim kanalı"), kind),
    h("label", { class: "fld" }, h("span", {}, "ntfy / webhook adresi"), url), h("label", { class: "fld" }, h("span", {}, "Telegram bot token"), token), h("label", { class: "fld" }, h("span", {}, "Telegram sohbet kimliği"), chat),
    h("label", { class: "fld" }, h("span", {}, "Panel parolası (doğrulama)"), pw), msg,
    h("div", { class: "row-gap wrap" },
      h("button", { class: "btn primary", onclick: async () => { msg.textContent = ""; const r = await postJson("/api/settings/notify", body()); if (r.ok) { toast("Kaydedildi"); pw.value = token.value = ""; } else msg.textContent = r.error || "Başarısız."; } }, "Kaydet"),
      h("button", { class: "btn", onclick: async () => { msg.textContent = ""; const r = await postJson("/api/settings/notify/test", { password: pw.value }); if (r.error) msg.textContent = r.error; else toast(r.ok ? "Test bildirimi gönderildi" : "Gönderilemedi: " + r.info); } }, "Test gönder")));
}

/* ---------- Servis parolasi (Servisler sayfasi, "Parola" dugmesi) ---------- */
let SVCPASS = null;
PAGES.svcPassword = async (x) => {
  if (!SVCPASS) SVCPASS = await getJson("/api/svcpass") || { services: {}, generic: "" };
  const m = SVCPASS.services[x.name];
  const open = x.port && x.state === "running" ? h("a", { class: "btn small", href: `${x.scheme}://${location.hostname}:${x.port}`, target: "_blank", rel: "noopener" }, "Uygulamayı aç") : null;
  if (!m || m.mode === "manual") {
    await modal(x.label + " parolası", [h("p", {}, (m && m.hint) || SVCPASS.generic), open], [{ label: "Kapat", value: "x" }]); return;
  }
  const mk = (label, type, ac) => { const i = h("input", { type, autocomplete: ac || "off" }); return [h("label", { class: "fld" }, h("span", {}, label), i), i]; };
  const [lu, user] = m.user ? mk("Uygulamadaki kullanıcı adı", "text") : [null, null];
  const [ln, nw] = mk(`Yeni parola (en az ${m.min || 8} karakter)`, "password", "new-password");
  const [lp, pp] = mk("Panel parolası (doğrulama)", "password", "current-password");
  const note = m.mode === "samba" ? "Samba yeniden oluşturulur ve açık ağ bağlantıları kopar."
    : x.name === "qbittorrent" || x.name === "hlapp-filebrowser" ? "Servis birkaç saniyeliğine durup yeniden başlar." : "Parola hemen değişir.";
  const v = await modal(x.label + " parolasını değiştir", [h("p", { class: "muted" }, note), lu, ln, lp], [{ label: "Vazgeç", value: "no" }, { label: "Değiştir", value: "ok", kind: "primary" }]);
  if (v !== "ok") return;
  if (m.user && !user.value.trim()) { toast("Kullanıcı adı gerekli"); return; }
  toast("Parola değiştiriliyor...");
  const r = m.mode === "samba" ? await postJson("/api/settings/samba-password", { panel_password: pp.value, new: nw.value })
    : await postJson("/api/svcpass/" + x.name, { panel_password: pp.value, new: nw.value, user: user ? user.value.trim() : "" });
  toast(r.ok ? x.label + " parolası değişti" : r.error || "Başarısız");
};
