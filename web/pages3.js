"use strict";
/* Sunucular, Guncellemeler ve Bildirim ayarlari */

/* ---------- Sunucular ---------- */
PAGES.servers = () => { every(srvLoad, 15000); };
async function srvLoad() {
  const [j, myTok] = await Promise.all([getJson("/api/servers"), getJson("/api/servers/my-token")]);
  if (!j) return;
  const inApp = !!(window.pywebview && window.pywebview.api && window.pywebview.api.switch_server);
  const tokBox = myTok && myTok.token ? h("div", { class: "srv-tok" },
    h("div", { class: "srv-tok-title" }, "Bu sunucunun salt-okunur durum anahtarı"),
    h("p", { class: "muted small" }, "Başka bir NextLoom sunucusunun bu makinenin CPU, RAM, disk ve uyarı özetini görebilmesi için bu anahtarı kullanabilirsiniz. İşlem veya dosya yetkisi vermez."),
    h("code", { class: "fp" }, myTok.token),
    h("div", { class: "acts" },
      h("button", { class: "btn small", onclick: async () => { await termClip(myTok.token); toast("Anahtar kopyalandı"); } }, "Kopyala"),
      h("button", { class: "btn small danger", onclick: async () => {
        const pw = await askPassword("Durum anahtarı yenilensin mi?", "Eski anahtarı kullanan diğer sunucular özeti göremez.");
        if (!pw) return;
        const r = await postJson("/api/servers/my-token/rotate", { password: pw });
        toast(r.ok ? "Anahtar yenilendi" : (r.error || "Başarısız"));
        srvLoad();
      } }, "Yenile"))) : null;

  const me = h("div", { class: "card srv", style: "--i:0", "data-ord": "local" },
    h("div", { class: "svc-top" }, h("div", { class: "ava", style: "background:#2563eb" }, iconSvg("servers", 20)),
      h("div", { class: "grow" }, h("b", { class: "ell" }, document.createTextNode(SERVER.hostname || "-")), h("span", { class: "muted ell" }, [SERVER.os, SERVER.ip].filter(Boolean).join(" · "))),
      h("span", { class: "state" }, h("span", { class: "dot on" }), "Bu sunucu")),
    h("div", { class: "res" }, h("span", {}, SERVER.running != null ? `${SERVER.running} / ${SERVER.containers} Docker` : ""), h("span", {}, SERVER.kernel || "")),
    tokBox);

  const setTok = async (s) => {
    const inp = h("input", { type: "password", placeholder: "Diğer sunucunun durum anahtarı (boş = kaldır)", autocomplete: "off" });
    const v = await modal(`${s.name} — Durum anahtarı`, [
      h("p", { class: "muted small" }, "Diğer sunucunun Sunucular sayfasındaki salt-okunur durum anahtarını yapıştırırsanız CPU, RAM ve disk özeti burada görünür."),
      inp,
    ], [{ label: "Vazgeç", value: "no" }, { label: "Kaydet", value: "ok", kind: "primary" }]);
    if (v !== "ok") return;
    const r = await postJson("/api/servers/token", { id: s.id, token: inp.value });
    toast(r.ok ? "Güncellendi" : (r.error || "Başarısız"));
    srvLoad();
  };

  const others = j.servers.map((s, i) => {
    const sum = s.summary;
    const sumEl = sum ? h("div", { class: "res wrap" },
      sum.cpu != null ? h("span", {}, `CPU %${sum.cpu}`) : null,
      sum.mem_pct != null ? h("span", {}, `RAM %${sum.mem_pct}`) : null,
      sum.disk_pct != null ? h("span", {}, `Disk %${sum.disk_pct}`) : null,
      sum.temp != null ? h("span", {}, `${Math.round(sum.temp)} °C`) : null,
      sum.containers_total != null ? h("span", {}, `${sum.containers_running}/${sum.containers_total} Docker`) : null,
      sum.alerts_count ? h("span", { class: "warn-t" }, `${sum.alerts_count} uyarı`) : null) : null;
    return h("div", { class: "card srv", style: `--i:${i + 1}`, "data-ord": s.id },
      h("div", { class: "svc-top" }, h("div", { class: "ava", style: `background:${s.ok ? "#16a34a" : "#dc2626"}` }, iconSvg("servers", 20)),
        h("div", { class: "grow", title: s.url }, h("b", { class: "ell" }, document.createTextNode(s.name)), h("span", { class: "muted ell" }, s.url)),
        h("span", { class: "state" }, h("span", { class: "dot " + (s.ok ? "on" : "bad") }), s.ok ? "çevrimiçi" : "yanıt yok")),
      h("div", { class: "res" }, h("span", {}, s.ms != null ? s.ms + " ms" : (s.error || "-")), s.has_token ? h("span", {}, "Özet bağlı") : null),
      sumEl,
      h("div", { class: "acts" },
        h("a", { class: "btn small primary", href: s.url, target: "_blank", rel: "noopener" }, "Paneli aç"),
        inApp ? h("button", { class: "btn small", onclick: () => window.pywebview.api.switch_server(s.url) }, "Bu uygulamada aç") : null,
        h("button", { class: "btn small ghost", onclick: () => setTok(s) }, s.has_token ? "Anahtarı değiştir" : "Durum anahtarı"),
        h("button", { class: "btn small danger", onclick: async () => { if (await confirmBox(s.name + " silinsin mi?", "Yalnızca bu listeden kalkar; sunucunun kendisine bir şey olmaz.", "Sil")) { await postJson("/api/servers/delete", { id: s.id }); srvLoad(); } } }, "Sil")));
  });

  $("#srvMeta").textContent = `${j.servers.filter((s) => s.ok).length + 1} / ${j.servers.length + 1} çevrimiçi`;
  if (cardOrder.busy()) return;   // surukleme sirasinda liste yenilenmesin
  $("#srvBody").replaceChildren(
    h("div", { class: "callout note" }, h("b", {}, "Bilgi"), h("span", {}, "Her sunucu kendi panelini çalıştırır (Yardım > Başka bir sunucuya kurulum). Buraya diğer panellerin adresini eklersiniz; panel yalnızca ayakta olup olmadığını (ve durum anahtarı verilirse temel sağlık özetini) yoklar.")),
    h("div", { class: "cards", "data-reorder": "servers" }, me, ...others));
  await cardOrder.apply($("#srvBody .cards"));
  markSeen($("#srvBody .cards"));
}
$("#srvAdd").onclick = async () => {
  const name = h("input", { type: "text", placeholder: "Ad (örn. Ofis sunucusu)" }), url = h("input", { type: "text", placeholder: "https://192.168.1.20:18000" });
  const tok = h("input", { type: "password", placeholder: "İsteğe bağlı salt-okunur durum anahtarı", autocomplete: "off" });
  const r = await modal("Sunucu ekle", [h("p", { class: "muted" }, "Diğer sunucunun panel adresini girin. Yalnızca ev ağı, Tailscale veya yerel ağ adresleri kabul edilir."), h("label", { class: "fld" }, h("span", {}, "Ad"), name), h("label", { class: "fld" }, h("span", {}, "Adres"), url), h("label", { class: "fld" }, h("span", {}, "Durum anahtarı (isteğe bağlı)"), tok)],
    [{ label: "Vazgeç", value: "no" }, { label: "Ekle", value: "ok", kind: "primary" }]);
  if (r !== "ok") return;
  const res = await postJson("/api/servers/add", { name: name.value, url: url.value, token: tok.value });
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
  const sec = await getJson("/api/secupdates");
  if (cardOrder.busy()) return;   // surukleme sirasinda liste yenilenmesin
  const grid = h("div", { class: "reorder", "data-reorder": "updates" }, ...[
      ord("security", secUpdCard(sec, updLoad), true),
      ord("packages", card("Bekleyen paketler", j.count ? h("div", { class: "scroll" }, h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Paket", "Sürüm", ""].map((x) => h("th", {}, x)))),
        h("tbody", {}, ...j.packages.map((p) => h("tr", {}, h("td", {}, p.name), h("td", {}, p.version), h("td", {}, p.security ? badge("warn", "güvenlik") : "")))))) : h("p", { class: "muted" }, "Bekleyen güncelleme yok."),
        h("div", { class: "row-gap wrap" },
          h("button", { class: "btn primary", disabled: running || !j.count, onclick: run }, running ? "Çalışıyor..." : "Tümünü güncelle"),
          h("button", { class: "btn", disabled: running, onclick: async () => { const r = await postJson("/api/updates/check", {}); toast(r.ok ? "Denetleniyor" : r.error || "Başarısız"); updLoad(); } }, "Yeniden denetle")))),
      ord("log", card("Son işlem günlüğü", h("pre", { class: "log small" }, j.log || "Henüz bir işlem yok."),
        h("p", { class: "muted small" }, running ? "İşlem sürüyor..." : j.job.state === "error" ? "Son işlem hata ile bitti; günlüğe bakın." : j.job.state === "done" && j.job.left ? "Son işlem tamamlandı ama bazı paketler bekletildi. Ubuntu bazı güncellemeleri kademeli dağıtır; başka bir paketin kaldırılmasını gerektirenler de atlanır."
          : j.job.state === "done" ? "Son işlem tamamlandı." : "")))].filter(Boolean));
  $("#updBody").replaceChildren(...[j.reboot_required ? h("div", { class: "alert warn" }, h("span", { class: "dot bad" }), h("b", {}, "Yeniden başlatma gerekli"), h("span", { class: "muted" }, "Güncellemeler için sunucunun yeniden başlatılması gerekiyor.")) : null, grid].filter(Boolean));
  await cardOrder.apply(grid);
}
/* Otomatik guvenlik guncellemeleri (unattended-upgrades) */
function secUpdCard(s, reload) {
  if (!s || !s.has_apt) return null;
  const busy = s.job.state === "running";
  const toggle = async (on) => {
    const pw = await askPassword(on ? "Otomatik güvenlik güncellemeleri açılsın mı?" : "Otomatik güvenlik güncellemeleri kapatılsın mı?",
      on ? "Gerekirse 'unattended-upgrades' paketi kurulur. Bundan sonra yalnızca güvenlik yamaları her gün kendiliğinden kurulur; sunucu yeniden başlatılmaz." : "Güvenlik yamaları artık kendiliğinden kurulmaz; elle güncellemeniz gerekir.");
    if (!pw) return;
    const r = await postJson("/api/secupdates", { enabled: on, password: pw });
    toast(r.ok ? "Uygulanıyor" : r.error || "Başarısız"); reload();
  };
  const state = s.enabled ? badge("ok", "açık") : badge("warn", "kapalı");
  return card("Otomatik güvenlik güncellemeleri",
    h("p", { class: "muted small" }, "Yalnızca güvenlik yamaları her gün arka planda kendiliğinden kurulur (Debian/Ubuntu'nun kendi unattended-upgrades aracıyla). Diğer güncellemelere ve servislere dokunulmaz, sunucu kendiliğinden yeniden başlatılmaz. Yeniden başlatma gerekirse bu sayfa uyarır; 'Otomatik yeniden başlatma' ayarı bunu uygun bir saate bırakabilir."),
    h("div", { class: "row-gap wrap" }, h("span", {}, "Durum: "), state,
      !s.supported ? h("span", { class: "muted small" }, "Bu dağıtım tanınmadı, açılamaz.") : null,
      s.enabled && !s.timers ? h("span", { class: "muted small" }, "Sistem zamanlayıcıları kapalı; kapatıp yeniden açın.") : null),
    s.job.state !== "idle" ? h("p", { class: s.job.state === "error" ? "err small" : "muted small" }, (busy ? "Sürüyor: " : "Son işlem: ") + s.job.msg) : null,
    s.log && s.log.length ? h("pre", { class: "log small" }, s.log.join("\n")) : null,
    h("div", { class: "row-gap" },
      s.enabled ? h("button", { class: "btn", disabled: busy, onclick: () => toggle(false) }, "Kapat")
        : h("button", { class: "btn primary", disabled: busy || !s.supported, onclick: () => toggle(true) }, s.installed ? "Aç" : "Kur ve aç")));
}
$("#updRefresh").onclick = async () => { const r = await postJson("/api/updates/check", {}); toast(r.ok ? "Denetleniyor" : r.error || "Başarısız"); updLoad(); };

/* ---------- Bildirim ve esik ayarlari (Ayarlar sayfasina eklenir) ---------- */
async function notifyCard() {
  const c = await getJson("/api/settings/notify") || { thresholds: {}, kind: "" };
  const th = c.thresholds;
  const num = (k, label, min = 1, max = 120) => { const i = h("input", { type: "number", value: th[k] ?? "", min: String(min), max: String(max) }); return [h("label", { class: "pref" }, h("span", {}, label), i), i]; };
  const [r1, dw] = num("disk_warn", "Disk uyarı eşiği (%)", 50, 99), [r2, db] = num("disk_bad", "Disk kritik eşiği (%)", 51, 100), [r3, tw] = num("temp_warn", "Sıcaklık uyarı eşiği (°C)", 40, 110), [r4, tb] = num("temp_bad", "Sıcaklık kritik eşiği (°C)", 41, 120), [r5, mw] = num("mem_warn", "Bellek uyarı eşiği (%)", 50, 100), [r6, bcpu] = num("bb_cpu_on", "Kara kutu CPU eşiği (%)", 50, 99), [r7, bio] = num("bb_io_on", "Kara kutu disk bekleme eşiği (%)", 15, 95), [r8, bmem] = num("bb_mem_avail_on", "Kara kutu düşük boş RAM (%)", 2, 40), [r9, bdur] = num("bb_start_after", "Kara kutu en az süre (sn)", 30, 600), [r10, bdays] = num("bb_keep_days", "Kara kutu saklama süresi (gün)", 7, 90);
  const kind = h("select", {}, ...[["", "Kapalı"], ["ntfy", "ntfy"], ["telegram", "Telegram"], ["discord", "Discord"], ["slack", "Slack"], ["gotify", "Gotify"], ["email", "E-posta (SMTP)"], ["webhook", "Genel webhook"]].map(([v, l]) => h("option", { value: v, selected: c.kind === v }, l)));
  const url = h("input", { type: "text", value: c.url || "", placeholder: "https://ntfy.sh/konu-adiniz" });
  const token = h("input", { type: "password", placeholder: c.token_set ? "(kayıtlı; değiştirmek için yazın)" : "Bot token", autocomplete: "off" });
  const chat = h("input", { type: "text", value: c.chat || "", placeholder: "Sohbet kimliği" });
  const gTok = h("input", { type: "password", placeholder: c.gotify_token_set ? "(kayıtlı; değiştirmek için yazın)" : "Gotify uygulama anahtarı", autocomplete: "off" });
  const sHost = h("input", { type: "text", value: c.smtp_host || "", placeholder: "smtp.gmail.com" });
  const sPort = h("input", { type: "number", value: c.smtp_port || 587, min: "1", max: "65535" });
  const sTls = h("select", {}, ...[["starttls", "STARTTLS (genelde 587)"], ["ssl", "SSL (genelde 465)"]].map(([v, l]) => h("option", { value: v, selected: (c.smtp_tls || "starttls") === v }, l)));
  const sUser = h("input", { type: "text", value: c.smtp_user || "", placeholder: "kullanici@ornek.com", autocomplete: "off" });
  const sPass = h("input", { type: "password", placeholder: c.smtp_pass_set ? "(kayıtlı; değiştirmek için yazın)" : "SMTP parolası / uygulama parolası", autocomplete: "off" });
  const mFrom = h("input", { type: "text", inputmode: "email", value: c.mail_from || "", placeholder: "sunucu@ornek.com" });
  const mTo = h("input", { type: "text", inputmode: "email", value: c.mail_to || "", placeholder: "siz@ornek.com" });
  const fld = (label, el) => h("label", { class: "fld" }, h("span", {}, label), el);
  const grp = {
    url: fld("Adres (ntfy, Discord, Slack, Gotify ya da webhook)", url),
    tg: h("div", {}, fld("Telegram bot token", token), fld("Telegram sohbet kimliği", chat)),
    gotify: fld("Gotify uygulama anahtarı", gTok),
    email: h("div", {}, fld("SMTP sunucusu", sHost), fld("SMTP portu", sPort), fld("Bağlantı", sTls), fld("SMTP kullanıcı adı", sUser), fld("SMTP parolası", sPass), fld("Gönderen adres", mFrom), fld("Alıcı adres", mTo),
      h("p", { class: "muted small" }, "Gmail ve Outlook için hesabınızda bir uygulama parolası oluşturup onu yazın; sertifika her zaman doğrulanır.")),
  };
  const PH = { ntfy: "https://ntfy.sh/konu-adiniz", discord: "https://discord.com/api/webhooks/...", slack: "https://hooks.slack.com/services/...", gotify: "http://192.168.1.10:8070", webhook: "https://ornek.com/kanca" };
  const showFor = () => {
    const k = kind.value;
    grp.url.hidden = !["ntfy", "discord", "slack", "gotify", "webhook"].includes(k);
    grp.tg.hidden = k !== "telegram";
    grp.gotify.hidden = k !== "gotify";
    grp.email.hidden = k !== "email";
    url.placeholder = tr(PH[k] || "");
  };
  kind.addEventListener("change", showFor);
  const botEn = h("input", { type: "checkbox", checked: !!c.bot_enabled });
  const qEn = h("input", { type: "checkbox", checked: !!c.quiet_enabled });
  const qStart = h("input", { type: "time", value: c.quiet_start || "23:00" });
  const qEnd = h("input", { type: "time", value: c.quiet_end || "08:00" });
  const nLogin = h("input", { type: "checkbox", checked: !!c.notify_login });
  const wEn = h("input", { type: "checkbox", checked: !!c.weekly_enabled });
  const wDay = h("select", {}, ...["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"].map((d, idx) => h("option", { value: idx, selected: (c.weekly_day ?? 6) === idx }, d)));
  const wHour = h("select", {}, ...Array.from({ length: 24 }, (_, i) => h("option", { value: i, selected: (c.weekly_hour ?? 20) === i }, String(i).padStart(2, "0") + ":00")));
  const pw = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "off" });
  const msg = h("p", { class: "err", role: "alert" });
  const body = () => ({
    password: pw.value, kind: kind.value, url: url.value, token: token.value, chat: chat.value,
    gotify_token: gTok.value, smtp_host: sHost.value, smtp_port: +sPort.value, smtp_tls: sTls.value, smtp_user: sUser.value, smtp_pass: sPass.value, mail_from: mFrom.value, mail_to: mTo.value,
    bot_enabled: botEn.checked, quiet_enabled: qEn.checked, quiet_start: qStart.value, quiet_end: qEnd.value,
    notify_login: nLogin.checked, weekly_enabled: wEn.checked, weekly_day: +wDay.value, weekly_hour: +wHour.value,
    thresholds: { disk_warn: dw.value, disk_bad: db.value, temp_warn: tw.value, temp_bad: tb.value, mem_warn: mw.value, bb_cpu_on: bcpu.value, bb_io_on: bio.value, bb_mem_avail_on: bmem.value, bb_start_after: bdur.value, bb_keep_days: bdays.value },
  });
  showFor();
  return card("Uyarı eşikleri ve bildirimler",
    h("p", { class: "muted small" }, "Eşik aşılınca Genel Bakış'ta uyarı çıkar. Bir bildirim kanalı seçerseniz aynı uyarılar ile Kara Kutu yavaşlama/OOM teşhisleri (suçlusuyla birlikte) telefonunuza gönderilir."),
    r1, r2, r3, r4, r5, r6, r7, r8, r9, r10,
    h("label", { class: "fld" }, h("span", {}, "Bildirim kanalı"), kind),
    grp.url, grp.tg, grp.gotify, grp.email,
    h("label", { class: "inline" }, botEn, " İki yönlü Telegram bot komutları (/durum, /uyarilar, /servisler, /yedekle, /guncelle, /yeniden_baslat)"),
    h("label", { class: "inline" }, nLogin, " Yeni IP'den panel veya SSH girişi olduğunda anında bildir"),
    h("div", { class: "row-gap wrap", style: "margin:6px 0;align-items:center" },
      h("label", { class: "inline" }, qEn, " Sessiz saatler (kritik dışı uyarıları sustur)"), qStart, h("span", { class: "muted" }, "–"), qEnd),
    h("div", { class: "row-gap wrap", style: "margin:6px 0;align-items:center" },
      h("label", { class: "inline" }, wEn, " Haftalık özet raporu"), wDay, wHour),
    h("label", { class: "fld" }, h("span", {}, "Panel parolası (doğrulama)"), pw), msg,
    h("div", { class: "row-gap wrap" },
      h("button", { class: "btn primary", onclick: async () => { msg.textContent = ""; const r = await postJson("/api/settings/notify", body()); if (r.ok) { toast("Kaydedildi"); pw.value = token.value = gTok.value = sPass.value = ""; } else msg.textContent = r.error || "Başarısız."; } }, "Kaydet"),
      h("button", { class: "btn", onclick: async () => { msg.textContent = ""; const r = await postJson("/api/settings/notify/test", { password: pw.value }); if (r.error) msg.textContent = r.error; else toast(r.ok ? "Test bildirimi gönderildi" : "Gönderilemedi: " + r.info); } }, "Test gönder"),
      h("button", { class: "btn", onclick: async () => { msg.textContent = ""; const r = await postJson("/api/settings/notify/weekly", { password: pw.value }); if (r.ok) toast("Haftalık özet gönderildi"); else msg.textContent = r.error || "Başarısız."; } }, "Özeti şimdi gönder")));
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
  const note = x.name === "qbittorrent" || x.name === "hlapp-filebrowser" ? "Servis birkaç saniyeliğine durup yeniden başlar." : "Parola hemen değişir.";
  const v = await modal(x.label + " parolasını değiştir", [h("p", { class: "muted" }, note), lu, ln, lp], [{ label: "Vazgeç", value: "no" }, { label: "Değiştir", value: "ok", kind: "primary" }]);
  if (v !== "ok") return;
  if (m.user && !user.value.trim()) { toast("Kullanıcı adı gerekli"); return; }
  toast("Parola değiştiriliyor...");
  const r = await postJson("/api/svcpass/" + x.name, { panel_password: pp.value, new: nw.value, user: user ? user.value.trim() : "" });
  toast(r.ok ? x.label + " parolası değişti" : r.error || "Başarısız");
};
