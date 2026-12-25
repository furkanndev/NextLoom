"use strict";
/* Servis kartindan acilan pencereler: ayarlar menusu, Samba ayarlari, kaldir, geri kur, varsayilana sifirla. */

/* Kritik guncelleme: calisan imajin taramasinda duzeltmesi olan kritik acik ("vuln") ya da buyuk surum atlamasi ("major"). Nokta ve satir kirmizi olur. */
const svcUpdCritical = (x) => { const u = (x.update === "available" && x.update_info) || {}; return u.vulns ? "vuln" : u.major ? "major" : ""; };
function svcUpdText(x) {
  const u = x.update_info || {};
  return [u.vulns && T(`${u.vulns} kritik güvenlik açığı`, `${u.vulns} critical ${u.vulns === 1 ? "vulnerability" : "vulnerabilities"}`), u.major && T("Büyük sürüm", "Major version"), !u.vulns && !u.major && T("Yeni sürüm var", "New version available"), u.to && (u.from ? u.from + " → " : "") + u.to].filter(Boolean).join(" · ");
}
/* Ayarlar simgesindeki islemler (DOM'suz; tests/test_svc_menu.py). can: bu panelde bulunan ozellikler. */
function svcMenuItems(x, can) {
  const on = x.state === "running", missing = x.state === "missing", upd = x.update === "available";
  return [
    [can.help && { id: "help", label: "Nasıl kullanılır?", sub: T("Adım adım ilk kullanım", "First steps, one by one") },
      x.name === "samba" && { id: "samba", label: "Samba ayarları", sub: T("Kullanıcı adı, parola, paylaşımlar", "Username, password, shares") },
      x.name === "samba" && { id: "guide", label: "Windows'a bağla", sub: T("Hazır adres ve komut", "Ready address and command") }],
    [x.signups && { id: "signups", label: "Üyeliği kapat", sub: T("Şu an herkes hesap açabilir", "Right now anyone can sign up"), mark: true },
      x.compose && { id: "update", label: "İmajı güncelle", sub: upd ? svcUpdText(x) : T("En yeni sürümü indirir", "Downloads the newest version"), mark: upd, crit: !!svcUpdCritical(x) },
      upd && x.update_info && x.update_info.repo && { id: "notes", label: "Sürüm notları", sub: T("Yeni sürümde neler değişti", "What changed in the new version") },
      !missing && { id: "details", label: "Detay / Ayar", sub: T("Bilgiler, ayar dosyası, önceki sürüme dönüş", "Information, configuration, roll back") },
      !missing && x.movable && { id: "port", label: "Portu değiştir", sub: T(`Şu an ${x.port}`, `Currently ${x.port}`) },
      !missing && can.password && x.name !== "samba" && { id: "password", label: "Parola", sub: T("Giriş parolasını değiştirme", "Changing the login password") }],
    [!missing && { id: "logs", label: "Loglar", sub: T("Uygulamanın günlüğü", "The app's log") },
      !missing && can.scan && { id: "scan", label: "Güvenlik taraması", sub: T("Bilinen açıkları arar", "Looks for known vulnerabilities") },
      on && can.shell && { id: "shell", label: "Kabuk", sub: T("Konteynerin içinde komut satırı", "Command line inside the container") }],
    [x.removable && x.resettable && { id: "reset", label: "Varsayılana sıfırla", sub: T("İlk kurulduğu hâle döner", "Returns it to its first-install state"), danger: true },
      x.removable && { id: "remove", label: "Kaldır", sub: T("Verileriniz silinmez", "Your data is not deleted"), danger: true }],
  ].map((g) => g.filter(Boolean)).filter((g) => g.length);
}

/* ---------- DOM ---------- */
const SVC_MENU_ICON = { help: "help", samba: "set-gear", guide: "link", signups: "security", update: "updates", notes: "audit", details: "set-gear", port: "network", password: "vaultwarden", logs: "tasks", scan: "security", shell: "terminal", reset: "set-restore", remove: "set-trash" };
const svcCan = (x) => ({ help: typeof helpFor === "function" && !!helpFor(x.name), shell: !!window.openContainerShell, scan: !!window.svcScan, password: !!PAGES.svcPassword });
async function svcMenu(x) {
  const run = {
    help: () => helpGo(helpFor(x.name)), samba: () => sambaDialog(), guide: () => sambaGuide(), signups: () => svcCloseSignups(x), update: () => svcImageUpdate(x), notes: () => svcNotes(x), details: () => openSvcDetails(x),
    port: () => svcPort(x), password: () => PAGES.svcPassword(x), logs: () => showLogs(x), scan: () => window.svcScan(x), shell: () => window.openContainerShell(x.name), reset: () => svcReset(x), remove: () => svcRemove(x),
  };
  let picked = null;
  const item = (m) => h("button", { type: "button", class: "svc-mi" + (m.danger ? " danger" : m.crit ? " mark crit" : m.mark ? " mark" : ""), onclick: () => { picked = m.id; $("#dlg").close("go"); } },
    iconSvg(SVC_MENU_ICON[m.id]), h("span", {}, h("b", {}, m.label), h("small", {}, m.sub)));
  await modal(tr(x.label) + " · " + tr("Ayarlar"), h("div", { class: "svc-menu" }, ...svcMenuItems(x, svcCan(x)).map((g) => h("div", {}, ...g.map(item)))), [{ label: "Kapat", value: "x" }]);
  if (picked) run[picked]();
}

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

/* ---------- Adres portu ---------- */
async function svcPort(x) {
  const addr = (p) => `https://${location.hostname}:${p}`;
  const port = h("input", { type: "number", min: "1024", max: "32767", value: x.port, inputmode: "numeric" });
  let to = 0;
  const ok = await formDialog(x.label + ": " + tr("Portu değiştir"), [
    h("p", { class: "muted small" }, tr("Şimdiki adres") + ": " + addr(x.port)),
    h("label", { class: "fld" }, h("span", {}, "Yeni port (1024 ile 32767 arası)"), port),
    h("p", { class: "muted small" }, "Verilerinize dokunulmaz. Bütün web adresleri birkaç saniye kesilir; yeni adres açılmazsa eski porta dönülür."),
    h("p", { class: "warnbox" }, "Eski adres artık açılmaz. Yer imlerini ve bu adresin kayıtlı olduğu telefon uygulaması, eklenti ya da kısayolları yeni adresle güncelleyin."),
  ], "Değiştir", "primary", async (password) => {
    to = Number(port.value);
    const r = await postJson("/api/svcport/" + x.name, { password, port: port.value });
    if (!r.ok) return r.error || "Başarısız.";
    svcBusy.add(x.name); loadServices(); toast("Port değiştiriliyor...");
    let s = null;
    for (let i = 0; i < 300; i++) {   // Caddy yeniden baslarken istekler bir sure bosa duser
      await new Promise((done) => setTimeout(done, 2000));
      s = await getJson("/api/svcport");
      if (s && s.state !== "running") break;
    }
    svcBusy.delete(x.name); loadServices();
    return s && s.state === "done" ? "" : (s && s.state === "error" && s.step) || "Sonuç alınamadı. Sayfayı yenileyip karttaki porta bakın.";
  });
  if (!ok) return;
  SERVER.ports = { ...SERVER.ports, [x.name]: to };
  await modal(x.label + ": " + tr("port değişti"), [h("p", {}, "Yeni adres:"), h("p", {}, h("a", { href: addr(to), target: "_blank", rel: "noopener" }, addr(to)))], [{ label: "Kapat", value: "x", kind: "primary" }]);
}

/* ---------- Samba ---------- */
async function sambaDialog() {
  const [s, direct, info] = await Promise.all([getJson("/api/settings/samba"), getJson("/api/network/direct"), getJson("/api/info")]);
  if (!s) { toast("Samba ayarları alınamadı."); return; }
  const cable = direct && direct.on ? direct.ip : "";
  const lan = cable && location.hostname === cable ? (info && info.ip) || "" : location.hostname;   // panel kablodan acildiysa ev agi adresi ayrica alinir
  const user = h("input", { type: "text", value: s.user, autocomplete: "off", spellcheck: "false" });
  const depo = h("input", { type: "checkbox", checked: s.depo });
  const nw = h("input", { type: "password", autocomplete: "new-password", placeholder: "Boş bırakırsanız değişmez" });
  const addr = h("div", { class: "addr-groups" });
  const shares = () => ["NextLoom-Downloads", ...(depo.checked ? ["Depo"] : []), ...(s.disks || [])];
  const group = (title, ip) => h("div", { class: "addr-list" }, h("span", { class: "small" }, title), ...shares().map((share) => h("code", {}, `smb://${ip}/${share}`)), h("span", { class: "muted small" }, `Windows: \\\\${ip}`));
  const showAddr = () => addr.replaceChildren(...[lan && group("Ev ağından (Wi-Fi, telefon)", lan), cable && group("Kabloyla (yalnız kabloya bağlı bilgisayardan)", cable)].filter(Boolean));
  depo.onchange = showAddr; showAddr();
  const help = typeof helpGo === "function" ? h("button", { class: "btn small ghost", type: "button", onclick: () => { $("#dlg").close("no"); helpGo("samba"); } }, "Nasıl bağlanırım?") : null;
  const body = [
    h("div", { class: "dlg-sect" }, h("b", {}, "Bağlanma adresi"), addr, help),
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

/* Windows'ta baglama rehberi: adimlar yardim sayfasindaki Samba rehberinden gelir (ceviri dahil), adresler bu sunucuya gore. */
async function sambaGuide() {
  const [s, direct] = await Promise.all([getJson("/api/settings/samba"), getJson("/api/network/direct")]);
  const guide = GUIDES.find((g) => g.id === "samba");
  const user = (s && s.user) || "KULLANICI", shares = ["NextLoom-Downloads", ...(s && s.depo ? ["Depo"] : []), ...((s && s.disks) || [])];
  const code = (text) => renderBlock({ t: "code", text });
  // Indirilenler ve Depo harfleri sabit (yardim sayfasi da bunlari yazar); eklenen diskler sonraki harfleri alir
  const group = (title, host, fixed, extra) => h("div", { class: "dlg-codes" }, h("b", {}, title), ...shares.flatMap((share) => {
    const disks = (s && s.disks) || [];
    const letter = share === "NextLoom-Downloads" ? fixed[0] : share === "Depo" ? fixed[1] : extra[disks.indexOf(share) % extra.length];
    return [
      h("span", { class: "muted small" }, `${share}: ${tr("adres")}`), code(`\\\\${host}\\${share}`),
      h("span", { class: "muted small" }, `${share}: ${tr("sürücü komutu")} (${letter}:)`), code(`net use ${letter}: \\\\${host}\\${share} * /user:${user} /persistent:yes`),
    ];
  }));
  const v = await modal("Windows'ta Samba'ya bağlanma", [
    h("p", { class: "muted small" }, "Adresi aşağıdaki adımlarda kullanın ya da komutu Komut İstemi'ne yapıştırın (her seferinde tek komut; parola yazarken görünmez)."),
    group("Ev ağından (Wi-Fi)", fillTok("{ip}"), "TU", "XZSPNLJ"),
    direct && direct.on ? group("LAN kablosuyla (yalnız kabloya bağlı bilgisayardan)", direct.ip, "VW", "YRQOMKI") : null,
    s && !s.depo ? h("p", { class: "muted small" }, "Depo diski paylaşıma kapalı; 'Samba ayarları' penceresinden açabilirsiniz.") : null,
    h("div", { class: "dlg-doc" }, ...guide.blocks.filter((b) => b.win).map(renderBlock)),
  ], [{ label: "Tüm rehber", value: "help" }, { label: "Kapat", value: "x", kind: "primary" }]);
  if (v === "help") helpGo("samba");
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
  const ag = x.never && x.name === "adguardhome";
  const user = h("input", { type: "text", autocomplete: "off", spellcheck: "false" });
  const nw = h("input", { type: "password", autocomplete: "new-password" });
  const ok = await formDialog(x.label + (x.never ? " kurulsun mu?" : " geri kurulsun mu?"), [
    h("p", {}, x.never ? "Servis indirilip başlatılır; birkaç dakika sürebilir." : "Servis yeniden kurulup başlatılır; birkaç dakika sürebilir."),
    x.never && x.name === "samba" ? h("p", { class: "warnbox" }, "Kurulduktan sonra 'Samba ayarları'ndan kullanıcı adı ve parola belirleyin.") : null,
    ag ? h("label", { class: "fld" }, h("span", {}, "Yeni AdGuard kullanıcı adı"), user) : null,
    ag ? h("label", { class: "fld" }, h("span", {}, "Yeni AdGuard parolası (en az 8 karakter)"), nw) : null,
  ], x.never ? "Kur" : "Geri kur", "primary", async (password) => {
    if (ag && (!user.value.trim() || nw.value.length < 8)) return "AdGuard için yeni kullanıcı adı ve en az 8 karakterlik parola girin.";
    return svcRun(x, "reinstall", ag ? { password, user: user.value.trim(), new: nw.value } : { password }, "Kuruluyor...");
  });
  if (ok) toast(x.label + (x.never ? " kuruldu" : " geri kuruldu"));
}

async function svcCloseSignups(x) {
  const ok = await formDialog("Üyelik kapatılsın mı?", [
    h("p", {}, "Önce kendi hesabınızı açın. Kapattıktan sonra yeni hesap açılamaz; var olan hesaplar çalışmaya devam eder."),
  ], "Üyeliği kapat", "primary", (password) => svcRun(x, "close-signups", { password }, "Kaydediliyor..."));
  if (ok) toast("Üyelik kapatıldı");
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
