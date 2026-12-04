"use strict";
/* Servis kartindan acilan pencereler: Samba ayarlari, kaldir, geri kur, varsayilana sifirla. */

/* Hata olursa yazilanlar kaybolmadan pencere nedenle yeniden acilir. run() hata metni ya da "" dondurur. */
async function formDialog(title, body, label, kind, run) {
  const pw = h("input", { type: "password", autocomplete: "current-password" });
  const err = h("p", { class: "err small", role: "alert", hidden: true });
  for (;;) {
    const v = await modal(title, [...body, h("label", { class: "fld" }, h("span", {}, "Panel parolası"), pw), err],
      [{ label: "Vazgeç", value: "no" }, { label, value: "ok", kind }]);
    if (v !== "ok") return false;
    const message = pw.value ? await run(pw.value) : "Panel parolasını girin.";
    if (!message) return true;
    err.textContent = tr(message); err.hidden = false;
  }
}

/* ---------- Samba ---------- */
async function sambaDialog() {
  const s = await getJson("/api/settings/samba"); if (!s) { toast("Samba ayarları alınamadı."); return; }
  const user = h("input", { type: "text", value: s.user, autocomplete: "off", spellcheck: "false" });
  const depo = h("input", { type: "checkbox", checked: s.depo });
  const nw = h("input", { type: "password", autocomplete: "new-password", placeholder: "Boş bırakırsanız değişmez" });
  const addr = h("div", { class: "addr-list" });
  const showAddr = () => addr.replaceChildren(...["NextLoom-Downloads", ...(depo.checked ? ["Depo"] : [])].map((share) => h("code", {}, `smb://${location.hostname}/${share}`)));
  depo.onchange = showAddr; showAddr();
  const help = typeof helpGo === "function" ? h("button", { class: "btn small ghost", type: "button", onclick: () => { $("#dlg").close("no"); helpGo("samba"); } }, "Nasıl bağlanırım?") : null;
  const body = [
    h("div", { class: "dlg-sect" }, h("b", {}, "Bağlanma adresi"), addr, h("span", { class: "muted small" }, `Windows: \\\\${location.hostname}`), help),
    s.available ? h("label", { class: "fld" }, h("span", {}, "Kullanıcı adı"), user) : h("p", { class: "muted small" }, "Samba ayar dosyaları tanınan biçimde değil; yalnızca parola değiştirilebilir."),
    s.available && s.depo_available ? h("label", { class: "inline" }, depo, " Depo diskini paylaş") : null,
    h("label", { class: "fld" }, h("span", {}, "Yeni Samba parolası (en az 8 karakter)"), nw),
    h("p", { class: "muted small" }, "Kaydedince açık ağ bağlantıları kopar; telefonda ve Windows'ta yeniden bağlanın. Depo paylaşımından silinen dosya geri gelmez."),
  ];
  const done = await formDialog("Samba ayarları", body, "Kaydet", "primary", async (pw) => {
    const settings = s.available && (user.value.trim() !== s.user || depo.checked !== s.depo);
    if (!settings && !nw.value) return "Değiştirilecek bir şey seçmediniz.";
    if (nw.value && nw.value.length < 8) return "Samba parolası en az 8 karakter olmalı.";
    toast("Samba yeniden oluşturuluyor...");
    if (settings) {
      const r = await postJson("/api/settings/samba", { panel_password: pw, user: user.value.trim(), depo: depo.checked });
      if (!r.ok) return r.error || "Başarısız.";
      s.user = user.value.trim(); s.depo = depo.checked;
    }
    if (nw.value) {
      const r = await postJson("/api/settings/samba-password", { panel_password: pw, new: nw.value });
      if (!r.ok) return r.error || "Başarısız.";
    }
    return "";
  });
  if (done) { toast("Samba ayarları kaydedildi"); loadServices(); }
}

/* ---------- Kaldir / geri kur / sifirla ---------- */
const REMOVE_WARN = {
  adguardhome: "Bu sunucuyu DNS olarak kullanan cihazlarda internet siteleri açılmaz. Önce o cihazlarda ya da modemde DNS ayarını 'Otomatik' yapın.",
  samba: "Ağ sürücüsü ve telefondan dosya aktarımı çalışmaz.",
  vaultwarden: "Parola kasanız kapanır; kayıtlı parolalarınıza bu sunucudan ulaşamazsınız.",
  tailscale: "Evin dışından Tailscale ile erişim kesilir.",
};
const RESET_WARN = {
  adguardhome: "Sıfırlama sürerken DNS kısa süre durur. Engelleme listeleriniz ve ayarlarınız ilk haline döner.",
  qbittorrent: "Giriş için geçici bir parola üretilir; kartta 'Loglar' içinde yazar. İndirilen dosyalara dokunulmaz.",
  portainer: "Sıfırladıktan hemen sonra 'Aç' ile yeni yönetici hesabı oluşturun; birkaç dakika sonra güvenlik için kapanır.",
  syncthing: "Eşleştirdiğiniz cihazlarla yeniden eşleştirmeniz gerekir. Dosyalarınıza dokunulmaz.",
  tailscale: "Tailscale hesabına yeniden giriş yapmanız gerekir; o zamana kadar uzaktan erişim çalışmaz.",
  jellyfin: "Kurulum sihirbazı yeniden açılır; kütüphaneleri baştan eklersiniz. Film ve dizi dosyalarınıza dokunulmaz.",
  "uptime-kuma": "İzleme listeniz boşalır.",
  "open-webui": "Hesabınız ve sohbet geçmişiniz boşalır.",
  "stremio-server": "Önbellek boşalır.",
};

async function svcRun(x, op, body, message) {
  svcBusy.add(x.name); loadServices(); toast(message);
  const r = await postJson(`/api/svcmanage/${x.name}/${op}`, body);
  svcBusy.delete(x.name); loadServices();
  return r.ok ? "" : r.error || "Başarısız.";
}

async function svcRemove(x) {
  const wipe = h("input", { type: "checkbox" });
  const ok = await formDialog(x.label + " kaldırılsın mı?", [
    h("p", {}, "Servis durdurulup kaldırılır. Kartı burada kalır; 'Geri kur' ile geri gelir."),
    REMOVE_WARN[x.name] ? h("p", { class: "warnbox" }, REMOVE_WARN[x.name]) : null,
    x.name === "samba" ? null : h("label", { class: "inline" }, wipe, " Verileri de ayır (geri kurunca boş başlar)"),
    x.name === "samba" ? null : h("p", { class: "muted small" }, "İşaretlemezseniz ayarlarınız ve verileriniz olduğu gibi kalır. İşaretlerseniz silinmez, sunucuda ~/nextloom/old klasörüne taşınır."),
  ], "Kaldır", "danger", (password) => svcRun(x, "remove", { password, wipe: wipe.checked }, "Kaldırılıyor..."));
  if (ok) toast(x.label + " kaldırıldı");
}

async function svcReinstall(x) {
  const ok = await formDialog(x.label + " geri kurulsun mu?", [h("p", {}, "Servis yeniden kurulup başlatılır; birkaç dakika sürebilir.")],
    "Geri kur", "primary", (password) => svcRun(x, "reinstall", { password }, "Kuruluyor..."));
  if (ok) toast(x.label + " geri kuruldu");
}

async function svcReset(x) {
  const ag = x.name === "adguardhome";
  const user = h("input", { type: "text", autocomplete: "off", spellcheck: "false" });
  const nw = h("input", { type: "password", autocomplete: "new-password" });
  let moved = "";
  const ok = await formDialog(x.label + " sıfırlansın mı?", [
    h("p", {}, "Servis ilk kurulduğu haline döner. Şimdiki veriler silinmez; sunucuda ~/nextloom/old klasörüne taşınır."),
    RESET_WARN[x.name] ? h("p", { class: "warnbox" }, RESET_WARN[x.name]) : null,
    ag ? h("label", { class: "fld" }, h("span", {}, "Yeni AdGuard kullanıcı adı"), user) : null,
    ag ? h("label", { class: "fld" }, h("span", {}, "Yeni AdGuard parolası (en az 8 karakter)"), nw) : null,
  ], "Sıfırla", "danger", async (password) => {
    if (ag && (!user.value.trim() || nw.value.length < 8)) return "AdGuard için yeni kullanıcı adı ve en az 8 karakterlik parola girin.";
    svcBusy.add(x.name); loadServices(); toast("Sıfırlanıyor...");
    const r = await postJson(`/api/svcmanage/${x.name}/reset`, { password, user: user.value.trim(), new: nw.value });
    svcBusy.delete(x.name); loadServices();
    moved = r.moved || "";
    return r.ok ? "" : r.error || "Başarısız.";
  });
  if (!ok) return;
  await modal(x.label + " sıfırlandı", [h("p", {}, "Servis ilk haliyle çalışıyor."), moved ? h("p", { class: "muted small" }, "Eski verileriniz burada: " + moved) : null], [{ label: "Kapat", value: "x", kind: "primary" }]);
}
