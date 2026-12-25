"use strict";
/* Ek arayuz bilesenleri: 2FA, UPS/Donanim gucu, Volume/Yerel alan adlari, Ozel Compose, LAN tarayici, SSH anahtarlari, Canli gunluk, Cron ve Sifreli yedek/medya esitleme. */

(() => {
  /* ---------- 1. Iki Faktorlu Dogrulama (2FA / TOTP) ---------- */
  window.totpCard = async function () {
    const st = await getJson("/api/settings/2fa");
    if (!st) return null;

    const enableFlow = async () => {
      const pw = await askPassword("2FA (TOTP) kurulumu", "Devam etmek için panel parolanızı girin.");
      if (!pw) return;
      const setup = await postJson("/api/settings/2fa/setup", { password: pw });
      if (!setup.ok) { toast(setup.error || "Başlatılamadı"); return; }

      const codeInp = h("input", { type: "text", inputmode: "numeric", placeholder: "Uygulamadaki 6 haneli kod", autocomplete: "one-time-code" });
      const res = await modal("2FA QR Kodunu Tarayın", [
        h("p", { class: "muted small" }, "Google Authenticator, Bitwarden, Authy veya Apple Parolalar uygulamanızla QR kodunu tarayın; ardından ürettiği 6 haneli kodu girin."),
        h("div", { class: "center", style: "margin:10px 0" }, h("img", { src: setup.qr_uri, alt: "2FA QR", class: "qr-img" })),
        h("p", { class: "muted small" }, "Elle ekleme anahtarı:"),
        h("code", { class: "fp" }, setup.secret),
        h("label", { class: "fld", style: "margin-top:10px" }, h("span", {}, "Doğrulama kodu"), codeInp),
      ], [{ label: "Vazgeç", value: "no" }, { label: "Etkinleştir", value: "ok", kind: "primary" }]);
      if (res !== "ok") return;

      const en = await postJson("/api/settings/2fa/enable", { code: codeInp.value });
      if (!en.ok) { toast(en.error || "Doğrulanamadı"); return; }

      await modal("2FA Etkinleştirildi — Kurtarma Kodları", [
        h("div", { class: "callout warn" }, h("b", {}, "Önemli: "), h("span", {}, "Telefonunuzu kaybederseniz yalnızca bu tek kullanımlık kodlarla giriş yapabilirsiniz. Güvenli bir yere kaydedin; bir daha gösterilmeyecektir.")),
        h("pre", { class: "code" }, (en.recovery_codes || []).join("\n")),
      ], [{ label: "Kopyala", value: "copy", kind: "primary" }, { label: "Kaydettim, kapat", value: "ok" }]).then(async (a) => {
        if (a === "copy") { await termClip((en.recovery_codes || []).join("\n")); toast("Kurtarma kodları kopyalandı"); }
      });
      PAGES.settings();
    };

    const disableFlow = async () => {
      const pw = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "current-password" });
      const cd = h("input", { type: "text", placeholder: "6 haneli 2FA veya kurtarma kodu", autocomplete: "one-time-code" });
      const res = await modal("2FA devre dışı bırakılsın mı?", [
        h("p", { class: "muted small" }, "Doğrulamak için panel parolanızı ve geçerli bir 2FA/kurtarma kodunu girin."),
        h("label", { class: "fld" }, h("span", {}, "Panel parolası"), pw),
        h("label", { class: "fld" }, h("span", {}, "2FA / Kurtarma kodu"), cd),
      ], [{ label: "Vazgeç", value: "no" }, { label: "Devre dışı bırak", value: "ok", kind: "danger" }]);
      if (res !== "ok") return;
      const r = await postJson("/api/settings/2fa/disable", { password: pw.value, code: cd.value });
      toast(r.ok ? "2FA kapatıldı" : (r.error || "Başarısız"));
      if (r.ok) PAGES.settings();
    };

    const regenFlow = async () => {
      const pw = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "current-password" });
      const cd = h("input", { type: "text", placeholder: "6 haneli 2FA kodu", autocomplete: "one-time-code" });
      const res = await modal("Kurtarma kodlarını yenile", [
        h("p", { class: "muted small" }, "Eski kurtarma kodları geçersiz olur."),
        h("label", { class: "fld" }, h("span", {}, "Panel parolası"), pw),
        h("label", { class: "fld" }, h("span", {}, "2FA kodu"), cd),
      ], [{ label: "Vazgeç", value: "no" }, { label: "Yenile", value: "ok", kind: "primary" }]);
      if (res !== "ok") return;
      const r = await postJson("/api/settings/2fa/recovery", { password: pw.value, code: cd.value });
      if (!r.ok) { toast(r.error || "Başarısız"); return; }
      await modal("Yeni kurtarma kodları", [
        h("pre", { class: "code" }, (r.recovery_codes || []).join("\n")),
      ], [{ label: "Kopyala", value: "copy", kind: "primary" }, { label: "Kapat", value: "ok" }]).then(async (a) => {
        if (a === "copy") { await termClip((r.recovery_codes || []).join("\n")); toast("Kopyalandı"); }
      });
      PAGES.settings();
    };

    return card("İki faktörlü doğrulama (2FA / TOTP)",
      h("p", { class: "muted small" }, "Panele girişte parola sonrasında telefonunuzdaki doğrulama uygulamasından 6 haneli kod ister."),
      row("Durum", st.enabled ? `Etkin (${st.recovery_left} kurtarma kodu kaldı)` : "Kapalı", st.enabled ? "ok" : "info"),
      h("div", { class: "acts-row" },
        st.enabled
          ? [h("button", { class: "btn small", onclick: regenFlow }, "Kurtarma kodlarını yenile"),
             h("button", { class: "btn small danger", onclick: disableFlow }, "2FA'yı kapat")]
          : h("button", { class: "btn small primary", onclick: enableFlow }, "2FA'yı etkinleştir")));
  };

  /* ---------- 2. Donanim, Pil Siniri ve UPS Politikasi ---------- */
  /* Dusuk pilde acil kapatma geri sayimi: Sistem sayfasinda ve Ayarlar'da ayni uyari; geri sayim yoksa null */
  const upsBanner = (us, onDone) => (us && us.shutdown_in > 0
    ? h("div", { class: "alert bad" },
        h("span", { class: "dot bad" }),
        h("b", {}, `Düşük pil: sunucu ${us.shutdown_in} sn içinde kapatılacak!`),
        h("button", { class: "btn small", onclick: async () => {
          await postJson("/api/power/ups/cancel", {});
          toast("Acil kapatma iptal edildi");
          if (onDone) onDone();
        } }, "Kapatmayı iptal et"))
    : null);
  window.upsAlert = async (onDone) => { const hw = await getJson("/api/power/hw"); return hw ? upsBanner(hw.ups_state, onDone) : null; };

  window.hwPowerCard = async function (onDone) {
    const hw = await getJson("/api/power/hw");
    if (!hw) return null;
    const u = hw.ups || {};
    const us = hw.ups_state || {};

    const upsEn = h("input", { type: "checkbox", checked: !!u.enabled });
    const warnAc = h("input", { type: "checkbox", checked: u.warn_on_ac_loss !== false });
    const stopC = h("input", { type: "checkbox", checked: u.stop_containers !== false });
    const stopPct = h("input", { type: "number", min: "10", max: "80", value: String(u.stop_containers_pct ?? 30) });
    const shutPct = h("input", { type: "number", min: "5", max: "50", value: String(u.shutdown_pct ?? 15) });
    const grace = h("input", { type: "number", min: "15", max: "300", value: String(u.grace_sec ?? 60) });

    const saveUps = async () => {
      const pw = await askPassword("UPS / Pil koruması kaydedilsin mi?", "Elektrik kesildiğinde otomatik koruma kuralları uygulanır.");
      if (!pw) return;
      const r = await postJson("/api/power/ups", {
        enabled: upsEn.checked,
        warn_on_ac_loss: warnAc.checked,
        stop_containers: stopC.checked,
        stop_containers_pct: +stopPct.value,
        shutdown_pct: +shutPct.value,
        grace_sec: +grace.value,
        password: pw,
      });
      toast(r.ok ? "UPS ayarları kaydedildi" : (r.error || "Başarısız"));
      if (r.ok && onDone) onDone();
    };

    const lim = hw.battery_limit || {};
    const limInp = h("input", { type: "number", min: "40", max: "100", value: String(lim.current || lim.saved || 80), style: "max-width:90px" });
    const limRow = lim.supported
      ? h("div", { class: "row-gap wrap", style: "margin-top:8px;align-items:center" },
          h("span", {}, "Pil şarj tavanı (%):"), limInp,
          h("button", { class: "btn small", onclick: async () => {
            const pw = await askPassword("Pil şarj sınırı ayarlansın mı?", `7/24 prizde pil ömrünü korumak için şarj %${limInp.value} seviyesinde durdurulur.`);
            if (!pw) return;
            const r = await postJson("/api/power/battery-limit", { limit: +limInp.value, password: pw });
            toast(r.ok ? `Pil sınırı %${limInp.value}` : (r.error || "Ayarlanamadı"));
            if (r.ok && onDone) onDone();
          } }, "Uygula"))
      : h("p", { class: "muted small" }, "Pil şarj sınırı (charge_control_end_threshold) bu donanımda desteklenmiyor.");

    const gov = hw.governor || {};
    const govSel = gov.supported
      ? h("select", {}, ...(gov.available || []).map((g) => h("option", { value: g, selected: g === gov.current }, g)))
      : null;
    const govRow = gov.supported
      ? h("div", { class: "row-gap wrap", style: "margin-top:8px;align-items:center" },
          h("span", {}, "İşlemci güç profili:"), govSel,
          h("button", { class: "btn small", onclick: async () => {
            const pw = await askPassword("CPU güç profili değiştirilsin mi?", `Profil '${govSel.value}' olarak ayarlanır.`);
            if (!pw) return;
            const r = await postJson("/api/power/governor", { governor: govSel.value, password: pw });
            toast(r.ok ? `Profil: ${govSel.value}` : (r.error || "Ayarlanamadı"));
            if (r.ok && onDone) onDone();
          } }, "Uygula"))
      : null;

    const lidChk = h("input", { type: "checkbox", checked: !!hw.lid_ignore });
    const lidRow = h("div", { class: "row-gap wrap", style: "margin-top:8px;align-items:center" },
      h("label", { class: "inline" }, lidChk, " Kapak kapanınca ve boştayken sunucu uyumasın"),
      h("button", { class: "btn small", onclick: async () => {
        const pw = await askPassword("Uyku davranışı güncellensin mi?", "Açıkken kapak kapanınca uyku, askıya alma ve hazırda bekletme tamamen engellenir.");
        if (!pw) return;
        const r = await postJson("/api/power/lid", { ignore_lid: lidChk.checked, password: pw });
        toast(r.ok ? "Kapak ayarı kaydedildi" : (r.error || "Başarısız"));
        if (r.ok && onDone) onDone();
      } }, "Kaydet"));

    return withStatus(card("Donanım ve UPS pil koruması",
      upsBanner(us, onDone),
      h("div", { class: "kv" }, h("span", { class: "k" }, "Şebeke / Pil"),
        h("span", { class: "v" }, hw.ac_online === true ? "AC Bağlı" : hw.ac_online === false ? "Pilde" : "-",
          hw.battery_pct != null ? ` · %${hw.battery_pct} (${hw.battery_status || ""})` : "")),
      h("label", { class: "inline" }, warnAc, " Elektrik kesilince bildirim gönder"),
      h("label", { class: "inline" }, upsEn, " Düşük pilde otomatik koruma etkin"),
      h("label", { class: "inline" }, stopC, " Kritik olmayan konteynerleri şu pilin altında durdur (%): ", stopPct),
      h("label", { class: "inline" }, "Sunucuyu güvenle kapat (pil %): ", shutPct, " bekleme (sn): ", grace),
      h("div", { class: "acts-row" }, h("button", { class: "btn small primary", onclick: saveUps }, "UPS korumasını kaydet")),
      h("hr", { class: "sep-line" }),
      limRow, govRow, lidRow),
      hw.ac_online === false ? setStatus("Pilde" + (hw.battery_pct != null ? ` · %${hw.battery_pct}` : ""), "warn") : u.enabled ? setStatus("Koruma açık", "ok") : setStatus("Koruma kapalı"));
  };

  /* ---------- 3. Docker Volume Gezgini ve Yerel Alan Adlari ---------- */
  window.dockerExtraCards = async function () {
    const box = $("#svcExtra");
    if (!box) return;
    const [volRes, domRes] = await Promise.all([
      getJson("/api/docker/volumes"),
      getJson("/api/domains"),
    ]);

    const vols = (volRes && volRes.volumes) || [];
    const volCard = card("Docker birimleri (Volumes)",
      vols.length ? h("div", { class: "scroll" }, h("table", { class: "mini" },
        h("thead", {}, h("tr", {}, ...["Ad", "Boyut", "Kullanan", ""].map((x) => h("th", {}, x)))),
        h("tbody", {}, ...vols.map((v) => h("tr", {},
          h("td", {}, h("code", {}, v.name)),
          h("td", {}, v.size || "-"),
          h("td", {}, v.used_by && v.used_by.length ? v.used_by.join(", ") : h("span", { class: "warn-t" }, "Yetim (kullanılmıyor)")),
          h("td", { class: "acts" }, (!v.used_by || !v.used_by.length)
            ? h("button", { class: "btn small danger", onclick: async () => {
                const pw = await askPassword(`${v.name} silinsin mi?`, "Kullanılmayan bu Docker volume içindeki veriler kalıcı olarak silinir.");
                if (!pw) return;
                const r = await postJson("/api/docker/volumes/delete", { name: v.name, password: pw });
                toast(r.ok ? "Volume silindi" : (r.error || "Silinemedi"));
                if (PAGES.dockerCard) PAGES.dockerCard();
              } }, "Sil")
            : null))))))
      : h("p", { class: "muted small" }, "Docker volume bulunamadı."));

    const doms = (domRes && domRes.domains) || [];
    const domAdd = async () => {
      const domInp = h("input", { type: "text", placeholder: "jellyfin.ev veya medya.local" });
      const portInp = h("input", { type: "number", min: "1", max: "65535", placeholder: "18096 veya 8096" });
      const lblInp = h("input", { type: "text", placeholder: "Açıklama (isteğe bağlı)" });
      const v = await modal("Yerel alan adı ekle", [
        h("p", { class: "muted small" }, `Caddy HTTPS ters vekil kuralı eklenir. '.local' adresleri Avahi ile ağda otomatik yayınlanır${domRes && domRes.lan_ip ? ` (${domRes.lan_ip})` : ""}; '.ev' gibi özel adlar için AdGuard DNS Yeniden Yazma kuralı ekleyin.`),
        h("label", { class: "fld" }, h("span", {}, "Alan adı"), domInp),
        h("label", { class: "fld" }, h("span", {}, "Yerel hedef port (127.0.0.1)"), portInp),
        h("label", { class: "fld" }, h("span", {}, "Not"), lblInp),
      ], [{ label: "Vazgeç", value: "no" }, { label: "Ekle", value: "ok", kind: "primary" }]);
      if (v !== "ok") return;
      const pw = await askPassword("Alan adı eklensin mi?", `${domInp.value} → 127.0.0.1:${portInp.value}`);
      if (!pw) return;
      const r = await postJson("/api/domains/add", { domain: domInp.value, port: +portInp.value, label: lblInp.value, password: pw });
      toast(r.ok ? "Alan adı eklendi" : (r.error || "Eklenemedi"));
      if (PAGES.dockerCard) PAGES.dockerCard();
    };

    const domCard = card("Yerel alan adları (HTTPS ters vekil)",
      h("p", { class: "muted small" }, `Port ezberlemek yerine https://uygulama.local veya özel yerel adreslerle erişin.${domRes && domRes.avahi_ok ? " mDNS (.local) etkin." : ""}`),
      doms.length ? h("div", { class: "scroll" }, h("table", { class: "mini" },
        h("thead", {}, h("tr", {}, ...["Alan adı", "Hedef port", "Not", ""].map((x) => h("th", {}, x)))),
        h("tbody", {}, ...doms.map((d) => h("tr", {},
          h("td", {}, h("a", { href: `https://${d.domain}`, target: "_blank", rel: "noopener" }, d.domain)),
          h("td", {}, `127.0.0.1:${d.port}`),
          h("td", {}, d.label || "-"),
          h("td", { class: "acts" }, h("button", { class: "btn small danger", onclick: async () => {
            const pw = await askPassword(`${d.domain} silinsin mi?`, "Caddy yönlendirme bloğu kaldırılır.");
            if (!pw) return;
            const r = await postJson("/api/domains/delete", { id: d.id, password: pw });
            toast(r.ok ? "Silindi" : (r.error || "Silinemedi"));
            if (PAGES.dockerCard) PAGES.dockerCard();
          } }, "Sil"))))))) : h("p", { class: "muted small" }, "Tanımlı yerel alan adı yok."),
      h("div", { class: "acts-row" },
        h("button", { class: "btn small primary", disabled: domRes && !domRes.caddy_ok, onclick: domAdd }, "+ Alan adı ekle")));

    box.append(volCard, domCard);
  };

  /* ---------- 4. Ozel Compose Uygulamasi Sihirbazi ---------- */
  window.openCustomAppWizard = async function () {
    const idInp = h("input", { type: "text", placeholder: "my-wiki (küçük harf, rakam, -)" });
    const nameInp = h("input", { type: "text", placeholder: "Benim Wikim" });
    const expChk = h("input", { type: "checkbox", checked: true });
    const portInp = h("input", { type: "number", placeholder: "Boş bırakın (otomatik) veya yerel port" });
    const tmpl = "services:\n  app:\n    image: nginx:alpine\n    restart: unless-stopped\n    ports:\n      - \"127.0.0.1:@HOSTPORT@:80\"\n    volumes:\n      - \"@DATA@:/usr/share/nginx/html\"\n";
    const yamlTa = h("textarea", { class: "tk-yaml", rows: "11", spellcheck: "false" }, tmpl);

    const v = await modal("Özel Docker Compose uygulaması ekle", [
      h("p", { class: "muted small" }, "@HOSTPORT@ ve @DATA@ yer tutucuları otomatik doldurulur; isterseniz Caddy HTTPS + UFW kuralı eklenir."),
      h("label", { class: "fld" }, h("span", {}, "Kimlik (id)"), idInp),
      h("label", { class: "fld" }, h("span", {}, "Görünen ad"), nameInp),
      h("label", { class: "inline" }, expChk, " Caddy HTTPS ile ev ağına aç"),
      h("label", { class: "fld" }, h("span", {}, "Yerel hedef port (isteğe bağlı)"), portInp),
      h("label", { class: "fld" }, h("span", {}, "docker-compose.yml"), yamlTa),
    ], [{ label: "Vazgeç", value: "no" }, { label: "Kur ve başlat", value: "ok", kind: "primary" }]);
    if (v !== "ok") return;
    const pw = await askPassword("Özel uygulama kurulsun mu?", `${nameInp.value || idInp.value} başlatılacak.`);
    if (!pw) return;
    toast("Kuruluyor...");
    const r = await postJson("/api/apps/custom", {
      id: idInp.value,
      name: nameInp.value,
      compose_yaml: yamlTa.value,
      expose_https: expChk.checked,
      target_port: portInp.value ? +portInp.value : null,
      password: pw,
    });
    toast(r.ok ? "Özel uygulama kuruldu" : (r.error || "Kurulamadı"));
    if (r.ok && $("#customAppsBox")) window.renderCustomAppsBlock($("#customAppsBox"));
  };

  /* ---------- Kendi projem: zip yukle, sunucuda derlensin ---------- */
  function projectGuide() {
    const dockerfile = "FROM python:3.12-slim\nWORKDIR /app\nCOPY . .\nRUN pip install -r requirements.txt\nEXPOSE 8000\nCMD [\"python\", \"app.py\"]";
    return h("details", {}, h("summary", {}, "Projemde ne olmalı?"),
      h("p", { class: "muted small" }, "1. Proje klasörünün en üstünde 'Dockerfile' adlı (uzantısız) bir dosya. Python örneği:"),
      h("pre", { class: "log small" }, dockerfile),
      h("p", { class: "muted small" }, "2. EXPOSE satırı uygulamanın dinlediği portu yazar. Uygulama 127.0.0.1 değil 0.0.0.0 adresini dinlemeli."),
      h("p", { class: "muted small" }, "3. Kalıcı veriler (veritabanı, yüklenen dosyalar) /data klasörüne yazılmalı; güncellemede korunur ve yedeğe girer."),
      h("p", { class: "muted small" }, "Dockerfile'a 'USER' satırı eklemeyin: root olmayan kullanıcı /data klasörüne yazamaz."),
      h("p", { class: "muted small" }, "4. Windows'ta proje klasörüne sağ tıklayıp 'ZIP dosyasına sıkıştır' deyin. En fazla 500 MB; node_modules ve .venv klasörlerini çıkarın."),
      h("p", { class: "muted small" }, "Yapay zekâ yardımcısına 'bu projeyi NextLoom'a zip ile yüklenecek şekilde hazırla: Dockerfile ekle, veriyi /data'ya yaz' diyebilirsiniz."));
  }

  async function uploadProject(app) {
    const nameInp = h("input", { type: "text", maxlength: "40", placeholder: "Benim Uygulamam" });
    const fileInp = h("input", { type: "file", accept: ".zip" });
    const portInp = h("input", { type: "number", min: "1", max: "65535", placeholder: "Boş bırakın: Dockerfile'daki EXPOSE" });
    const v = await modal(app ? `${app.name}: yeni sürüm` : "Projemi ekle", [
      app ? null : h("label", { class: "fld" }, h("span", {}, "Uygulama adı"), nameInp),
      h("label", { class: "fld" }, h("span", {}, "Proje zip dosyası"), fileInp),
      h("label", { class: "fld" }, h("span", {}, "Port (isteğe bağlı)"), portInp),
      projectGuide(),
    ].filter(Boolean), [{ label: "Vazgeç", value: "no" }, { label: app ? "Güncelle" : "Kur", value: "ok", kind: "primary" }]);
    if (v !== "ok") return;
    if (!fileInp.files[0]) { toast("Zip dosyası seçilmedi."); return; }
    const pw = await askPassword(app ? "Yeni sürüm kurulsun mu?" : "Proje kurulsun mu?", "Kod sunucuda derlenip çalıştırılır; yalnızca güvendiğiniz kodu yükleyin.");
    if (!pw) return;
    const form = new FormData();
    form.append("password", pw);   // dosyadan once: sunucu parolayi dogrulamadan dosyayi almaz
    if (!app) form.append("name", nameInp.value);
    form.append("port", portInp.value);
    form.append("file", fileInp.files[0]);
    toast("Yükleniyor ve derleniyor; birkaç dakika sürebilir. Sayfayı kapatmayın.");
    await followProject(api(app ? `/api/apps/project/${encodeURIComponent(app.id)}/update` : "/api/apps/project", { method: "POST", body: form }), app ? "Güncellendi" : "Kuruldu");
  }

  /* Baslatilan proje isini bitene kadar izler (zip yukleme ve sihirbazdan gelen projeler) */
  async function followProject(request, doneText) {
    const res = await request.catch((e) => e);
    if (res && res.message === "auth") return;   // yanlis parola / oturum: api() giris ekranini acar
    const j = res && res.json ? await res.json().catch(() => ({})) : {};
    let error = res && res.ok ? "" : (j.error || "Sunucuya ulaşılamadı.");
    // kurulum arka planda surer; Caddy yeniden baslarken sorgu birkac kez basarisiz olabilir
    for (let misses = 0; !error;) {
      await new Promise((done) => setTimeout(done, 3000));
      const s = await getJson("/api/apps/project/status");
      if (!s) { if (++misses > 40) error = "Sunucudan yanıt alınamıyor. Birazdan Uygulamalar sayfasına bakın."; continue; }
      misses = 0;
      if (s.state === "running") { toast(s.step); continue; }
      if (s.state !== "done") error = s.step || "Kurulum yarıda kaldı.";
      break;
    }
    if (error) await modal("Kurulamadı", h("pre", { class: "log small" }, error), [{ label: "Kapat", value: "no" }]);
    else toast(doneText);
    if ($("#customAppsBox")) window.renderCustomAppsBlock($("#customAppsBox"));
  }

  /* ---------- Kurulum sihirbazinin gonderdigi projeler ---------- */
  function incomingBlock(projects) {
    if (!projects.length) return null;
    const sendTo = (p, action, pw) => api(`/api/apps/incoming/${encodeURIComponent(p.id)}/${action}`, { json: { password: pw } });
    return h("div", { class: "incoming" },
      h("h3", {}, "Gönderilen projeler"),
      h("p", { class: "muted small" }, "Kurulum sihirbazından geldi, henüz kurulmadı."),
      h("div", { class: "cards" }, ...projects.map((p) => h("div", { class: "card svc" },
        h("div", { class: "svc-top" }, h("div", {}, h("b", {}, p.name), h("span", { class: "muted small" }, [p.commit, p.date, p.port ? ":" + p.port : ""].filter(Boolean).join(" · ")))),
        h("div", { class: "acts" },
          h("button", { class: "btn small primary", onclick: async () => {
            const pw = await askPassword("Proje kurulsun mu?", "Kod sunucuda derlenip çalıştırılır; yalnızca güvendiğiniz kodu yükleyin.");
            if (!pw) return;
            toast("Derleniyor; birkaç dakika sürebilir. Sayfayı kapatmayın.");
            await followProject(sendTo(p, "install", pw), "Kuruldu");
          } }, "Kur"),
          h("button", { class: "btn small danger", onclick: async () => {
            const pw = await askPassword(`${p.name} silinsin mi?`, "Yalnızca sunucuya gönderilen kopya silinir; bilgisayarınızdaki proje kalır.");
            if (!pw) return;
            const res = await sendTo(p, "delete", pw).catch((e) => e);
            if (res && res.message === "auth") return;
            toast(res && res.ok ? "Silindi" : "Silinemedi");
            if ($("#customAppsBox")) window.renderCustomAppsBlock($("#customAppsBox"));
          } }, "Sil"))))));
  }

  window.renderCustomAppsBlock = async function (container) {
    const [res, inc] = await Promise.all([getJson("/api/apps/custom"), getJson("/api/apps/incoming")]);
    const list = (res && res.apps) || [];
    window.CUSTOM_APPS = list;
    const wrap = h("div", { style: "margin-top:16px" },
      h("div", { class: "row-gap wrap", style: "margin-bottom:8px;align-items:center" },
        h("h3", { class: "grow" }, "Özel uygulamalar"),
        h("button", { class: "btn small primary", onclick: () => uploadProject(null) }, "+ Projemi ekle"),
        h("button", { class: "btn small ghost", onclick: openCustomAppWizard }, "+ Compose ile ekle")),
      incomingBlock((inc && inc.projects) || []),
      list.length ? h("div", { class: "cards" }, ...list.map((a) => h("div", { class: "card svc", "data-id": a.id },
        h("div", { class: "svc-top" }, h("div", {}, h("b", {}, a.name), h("span", { class: "muted small" }, "hlapp-custom-" + a.id + (a.version ? " · " + a.version : "")))),
        h("div", { class: "acts" },
          a.pubport ? h("a", { class: "btn small primary", href: `https://${location.hostname}:${a.pubport}`, target: "_blank", rel: "noopener" }, "Aç") : null,
          a.project ? h("button", { class: "btn small", onclick: () => uploadProject(a) }, "Yeni sürüm yükle") : null,
          h("button", { class: "btn small danger", onclick: async () => {
            const wipe = h("input", { type: "checkbox" });
            const c = await modal(`${a.name} kaldırılsın mı?`, [h("label", { class: "inline" }, wipe, " Verileri kalıcı sil")],
              [{ label: "Vazgeç", value: "no" }, { label: "Kaldır", value: "ok", kind: "danger" }]);
            if (c !== "ok") return;
            const pw = await askPassword("Panel parolası", null); if (!pw) return;
            const r = await postJson(`/api/apps/custom/${encodeURIComponent(a.id)}/remove`, { password: pw, wipe: wipe.checked });
            toast(r.ok ? "Kaldırıldı" : (r.error || "Başarısız"));
            if (r.ok && $("#customAppsBox")) window.renderCustomAppsBlock($("#customAppsBox"));
          } }, "Kaldır"))))) : h("p", { class: "muted small" }, "Henüz özel uygulama eklenmedi."),
      h("p", { class: "muted small", id: "customEmpty", hidden: true }, "Eşleşen uygulama yok."));
    container.replaceChildren(wrap);
    renderMarket();   // sayaclar ve suzgec ozel uygulamalari da kapsasin
  };

  /* ---------- Wi-Fi guc tasarrufu ---------- */
  window.wifiPowerCard = async function () {
    const d = await getJson("/api/network/wifi");
    if (!d || !d.available) return null;
    const toggle = h("button", { class: "btn small" + (d.saving_off ? "" : " primary"), onclick: async () => {
      const pw = await askPassword(d.saving_off ? "Güç tasarrufu varsayılana dönsün mü?" : "Güç tasarrufu kapatılsın mı?",
        "Wi-Fi birkaç saniye kopup yeniden bağlanır.");
      if (!pw) return;
      const r = await postJson("/api/network/wifi", { saving_off: !d.saving_off, password: pw });
      toast(r.ok ? "Ayar kaydedildi; Wi-Fi yeniden bağlanıyor" : (r.error || "Başarısız"));
      if (r.ok) setTimeout(() => { if (PAGES.network) PAGES.network(); }, 15000);
    } }, d.saving_off ? "Varsayılana dön" : "Güç tasarrufunu kapat");
    const again = h("button", { class: "btn small" + (d.auto_reconnect ? "" : " primary"), onclick: async () => {
      const pw = await askPassword(d.auto_reconnect ? "Yeniden bağlanma kapatılsın mı?" : "Yeniden bağlanma açılsın mı?",
        d.auto_reconnect ? "Wi-Fi koparsa sunucu kendiliğinden geri bağlanmayabilir." : "Wi-Fi koparsa sunucu dakikada bir yeniden bağlanmayı dener.");
      if (!pw) return;
      const r = await postJson("/api/network/wifi/reconnect", { on: !d.auto_reconnect, password: pw });
      toast(r.ok ? "Ayar kaydedildi" : (r.error || "Başarısız"));
      if (r.ok && PAGES.network) PAGES.network();
    } }, d.auto_reconnect ? "Yeniden bağlanmayı kapat" : "Yeniden bağlanmayı aç");
    return card("Wi-Fi güç tasarrufu",
      row("Güç tasarrufu", d.saving_off ? "Kapalı" : "Sistem varsayılanı", d.saving_off ? "ok" : "warn"),
      row("Kopunca yeniden bağlanma", d.auto_reconnect ? "Açık" : "Kapalı", d.auto_reconnect ? "ok" : "info"),
      h("p", { class: "muted small" }, "Panel ya da dosya paylaşımı yer yer yavaş yanıt veriyorsa güç tasarrufunu kapatın: uyuyan Wi-Fi adaptörü gelen istekleri geciktirir."),
      h("div", { class: "acts-row" }, toggle, again));
  };

  /* ---------- Dogrudan kablo (sunucu <-> bilgisayar) ---------- */
  window.directLinkCard = async function () {
    const d = await getJson("/api/network/direct");
    if (!d || !d.iface) return null;
    const cmd = (t) => renderBlock({ t: "code", text: t });   // satir kayar, kopyalama dugmesi var
    const toggle = h("button", { class: "btn small" + (d.on ? "" : " primary"), onclick: async () => {
      const pw = await askPassword(d.on ? "Kablo ayarı kaldırılsın mı?" : "Doğrudan kablo ayarlansın mı?",
        d.on ? "Kablolu aygıt yeniden otomatik adres alır." : `Kablolu aygıta ${d.ip} verilir; internet bağlantısı değişmez.`);
      if (!pw) return;
      const r = await postJson("/api/network/direct", { on: !d.on, password: pw });
      toast(r.ok ? "Kablo ayarı güncellendi" : (r.error || "Başarısız"));
      if (r.ok && PAGES.network) PAGES.network();
    } }, d.on ? "Kapat" : "Aç");
    return card("Doğrudan kablo (hızlı dosya paylaşımı)",
      row("Sunucu aygıtı", d.iface), row("Durum", d.on ? `Açık, ${d.ip}` : "Kapalı", d.on ? "ok" : null),
      d.speed ? row("Hat hızı", `${d.speed} Mbps`, d.speed <= 10 ? "info" : d.speed < 1000 ? "warn" : "ok") : null,
      d.speed && d.speed < 1000 && d.speed > 10 ? h("p", { class: "muted small" }, "Hattın neden yavaş olduğunu Kablo teşhisi kartı gösterir.") : null,
      h("div", { class: "acts-row" }, toggle),
      d.on ? h("p", { class: "muted small" }, `Windows'ta Ethernet adresi ${d.pc}, alt ağ maskesi 255.255.255.0, ağ geçidi boş olsun (uygulamada: Kurulum Sihirbazı > Sabit IP). Sonra:`) : null,
      d.on ? cmd(`net use T: \\\\${d.ip}\\NextLoom-Downloads * /user:${d.smb_user || "KULLANICI"} /persistent:yes`) : null);
  };

  /* ---------- 5. LAN Cihaz Tarayici + WoL ---------- */
  window.lanDevicesCard = async function () {
    const data = await getJson("/api/network/devices");
    if (!data) return null;
    const devs = data.devices || [];
    const hiddenCount = data.hidden_count || 0;
    const offlineCount = devs.filter((d) => !d.online).length;

    const editLabel = async (d) => {
      const lbl = h("input", { type: "text", value: d.label || "", placeholder: "Örn. Salondaki TV" });
      const known = h("input", { type: "checkbox", checked: d.known !== false });
      const v = await modal(`Cihazı etiketle (${d.mac})`, [
        h("label", { class: "fld" }, h("span", {}, "Cihaz adı"), lbl),
        h("label", { class: "inline" }, known, " Bilinen güvenilir cihaz"),
      ], [{ label: "Vazgeç", value: "no" }, { label: "Kaydet", value: "ok", kind: "primary" }]);
      if (v !== "ok") return;
      const r = await postJson("/api/network/devices/label", { mac: d.mac, label: lbl.value, known: known.checked });
      toast(r.ok ? "Kaydedildi" : (r.error || "Başarısız"));
      if (r.ok && PAGES.network) PAGES.network();
    };

    const wakeDev = async (d) => {
      const r = await postJson("/api/network/wol", { mac: d.mac, ip: d.ip });
      toast(r.ok ? `Uyandırma paketi gönderildi (${d.mac})` : (r.error || "Gönderilemedi"));
    };

    const delDev = async (d) => {
      const title = `${d.label || d.vendor || d.mac} silinsin mi?`;
      const msg = d.online
        ? "Bu cihaz şu anda ağda aktif görünüyor; listeden kaldırılıp tekrar otomatik eklenmemesi için gizlenir. İstediğiniz zaman 'Gizlenenleri geri yükle' ile geri getirebilirsiniz."
        : "Kayıtlı cihaz bilgisi ve etiketi listeden silinir. Cihaz ağa tekrar bağlanırsa yeniden görünür.";
      if (!(await confirmBox(title, msg, "Sil"))) return;
      const r = await postJson("/api/network/devices/delete", { mac: d.mac });
      toast(r.ok ? "Cihaz silindi" : (r.error || "Silinemedi"));
      if (r.ok && PAGES.network) PAGES.network();
    };

    const clearOffline = async () => {
      if (!(await confirmBox(`${offlineCount} çevrimdışı cihaz silinsin mi?`, "Çevrimdışı tüm kayıtlı cihazlar ve etiketleri listeden kaldırılır.", "Temizle"))) return;
      const r = await postJson("/api/network/devices/delete", { offline: true });
      toast(r.ok ? "Çevrimdışı cihazlar silindi" : (r.error || "Silinemedi"));
      if (r.ok && PAGES.network) PAGES.network();
    };

    const unhideDevs = async () => {
      const r = await postJson("/api/network/devices/unhide", {});
      toast(r.ok ? "Gizlenen cihazlar geri yüklendi" : (r.error || "Başarısız"));
      if (r.ok && PAGES.network) PAGES.network();
    };

    const filterInp = h("input", { type: "search", placeholder: "Cihaz, IP veya MAC ara...", style: "min-width:200px" });
    const tbody = h("tbody", {});

    const renderDevs = () => {
      const q = filterInp.value.trim().toLowerCase();
      const list = q
        ? devs.filter((d) => [d.label, d.vendor, d.ip, d.mac].some((v) => String(v || "").toLowerCase().includes(q)))
        : devs;
      tbody.replaceChildren(...(list.length ? list.map((d) => h("tr", {},
        h("td", {}, badge(d.online ? "ok" : "info", d.online ? "çevrimiçi" : "çevrimdışı")),
        h("td", {},
          h("div", { class: "net-dev-name" },
            h("b", {}, d.label || d.vendor || "Bilinmeyen cihaz"),
            !d.known ? badge("warn", "yeni") : null),
          d.label && d.vendor ? h("div", { class: "net-dev-vendor" }, d.vendor) : null),
        h("td", { class: "num" }, d.ip || "-"),
        h("td", {}, h("span", { class: "net-dev-mac" }, d.mac)),
        h("td", { class: "acts" },
          h("button", { class: "btn small ghost", onclick: () => editLabel(d) }, "Adlandır"),
          " ",
          h("button", { class: "btn small", onclick: () => wakeDev(d) }, "Uyandır"),
          " ",
          h("button", { class: "btn small danger", onclick: () => delDev(d) }, "Sil"))))
        : [h("tr", {}, h("td", { colspan: 5, class: "muted" }, "Eşleşen cihaz yok."))]));
    };

    filterInp.oninput = renderDevs;
    renderDevs();

    const summary = `${devs.filter((d) => d.online).length} aktif · toplam ${devs.length} cihaz` + (hiddenCount ? ` (${hiddenCount} gizli)` : "");

    return card("Yerel ağdaki cihazlar (LAN / ARP)",
      h("div", { class: "row-gap wrap", style: "margin-bottom:10px;align-items:center" },
        h("span", { class: "muted small grow" }, summary),
        filterInp,
        hiddenCount ? h("button", { class: "btn small ghost", onclick: unhideDevs }, "Gizlenenleri geri yükle") : null,
        offlineCount ? h("button", { class: "btn small danger", onclick: clearOffline }, "Çevrimdışıları temizle") : null,
        h("button", { class: "btn small primary", onclick: async (e) => {
          e.target.disabled = true; e.target.textContent = "Taranıyor...";
          await getJson("/api/network/devices?scan=1");
          if (PAGES.network) PAGES.network();
        } }, "Ağı tara")),
      devs.length ? h("div", { class: "scroll" }, h("table", { class: "mini net-dev-tbl" },
        h("thead", {}, h("tr", {}, ...["Durum", "Cihaz / Üretici", "IP adresi", "MAC adresi", ""].map((x) => h("th", {}, x)))),
        tbody))
      : h("p", { class: "muted small" }, "Henüz cihaz bulunamadı; 'Ağı tara' düğmesini deneyin."));
  };

  /* ---------- 6. SSH Anahtar Yoneticisi ---------- */
  window.sshKeysCard = async function () {
    const res = await getJson("/api/security/ssh-keys");
    if (!res) return null;
    const keys = res.keys || [];

    const addKey = async () => {
      const ta = h("textarea", { class: "tk-yaml", rows: "4", placeholder: "ssh-ed25519 AAAA... kullanici@bilgisayar" });
      const v = await modal("SSH genel anahtarı ekle", [
        h("p", { class: "muted small" }, `Anahtar ${res.path} dosyasına eklenir.`),
        ta,
      ], [{ label: "Vazgeç", value: "no" }, { label: "Ekle", value: "ok", kind: "primary" }]);
      if (v !== "ok") return;
      const pw = await askPassword("SSH anahtarı eklensin mi?", "Panel parolanızı doğrulayın.");
      if (!pw) return;
      const r = await postJson("/api/security/ssh-keys/add", { key: ta.value, password: pw });
      toast(r.ok ? "SSH anahtarı eklendi" : (r.error || "Eklenemedi"));
      if (r.ok && PAGES.__secRefresh) PAGES.__secRefresh();
    };

    return card("SSH yetkili anahtarları (authorized_keys)",
      keys.length ? h("div", { class: "scroll" }, h("table", { class: "mini" },
        h("thead", {}, h("tr", {}, ...["Tür", "Açıklama", "Parmak izi", ""].map((x) => h("th", {}, x)))),
        h("tbody", {}, ...keys.map((k) => h("tr", {},
          h("td", {}, k.type),
          h("td", {}, k.comment || "-"),
          h("td", {}, h("code", { class: "small" }, k.fingerprint)),
          h("td", { class: "acts" }, h("button", { class: "btn small danger", onclick: async () => {
            const pw = await askPassword("SSH anahtarı silinsin mi?", `${k.comment || k.fingerprint} SSH erişimini kaybeder.`);
            if (!pw) return;
            const r = await postJson("/api/security/ssh-keys/delete", { fingerprint: k.fingerprint, password: pw });
            toast(r.ok ? "Silindi" : (r.error || "Silinemedi"));
            if (r.ok && PAGES.__secRefresh) PAGES.__secRefresh();
          } }, "Sil")))))))
      : h("p", { class: "muted small" }, "Kayıtlı SSH anahtarı yok."),
      h("div", { class: "acts-row" }, h("button", { class: "btn small primary", onclick: addKey }, "+ SSH anahtarı ekle")));
  };

  /* ---------- 7. Canli Sistem Gunlugu & Cron Duzenleyici ---------- */
  window.journalExplorerCard = function () {
    const unitInp = h("input", { type: "text", placeholder: "Birim (örn. ssh, docker, nextloom)", style: "max-width:210px" });
    const prioSel = h("select", {},
      ...[["", "Tüm seviyeler"], ["3", "Hata ve üstü (err)"], ["4", "Uyarı ve üstü (warn)"], ["6", "Bilgi (info)"]].map(([v, l]) => h("option", { value: v }, l)));
    const sinceSel = h("select", {},
      ...[["15m", "Son 15 dk"], ["1h", "Son 1 saat"], ["24h", "Son 24 saat"], ["7d", "Son 7 gün"]].map(([v, l]) => h("option", { value: v }, l)));
    const qInp = h("input", { type: "search", placeholder: "Günlükte ara...", style: "flex:1 1 160px" });
    const liveChk = h("input", { type: "checkbox" });
    const pre = h("pre", { class: "log small" }, "Yükleniyor...");
    let ws = null;
    let buf = [];

    const loadStatic = async () => {
      const qs = new URLSearchParams({ unit: unitInp.value.trim(), priority: prioSel.value, since: sinceSel.value, q: qInp.value.trim(), limit: "250" });
      const res = await getJson("/api/system/logs?" + qs.toString());
      if (!res) { pre.textContent = "Günlük alınamadı."; return; }
      buf = res.lines || [];
      pre.textContent = buf.join("\n") || "(kayıt yok)";
      pre.scrollTop = pre.scrollHeight;
    };

    const stopWs = () => { if (ws) { try { ws.close(); } catch {} ws = null; } };
    const startWs = () => {
      stopWs();
      buf = [];
      pre.textContent = "";
      const qs = new URLSearchParams({ unit: unitInp.value.trim(), priority: prioSel.value });
      ws = new WebSocket(`${WS}//${location.host}/ws/journal?${qs.toString()}`);
      addEventListener("hashchange", stopWs, { once: true });
      ws.onmessage = (m) => {
        if ($("#v-system") && $("#v-system").hidden) { stopWs(); return; }
        const q = qInp.value.trim().toLowerCase();
        if (q && !m.data.toLowerCase().includes(q)) return;
        buf.push(m.data.replace(/\n$/, ""));
        if (buf.length > 400) buf = buf.slice(-300);
        pre.textContent = buf.join("\n");
        pre.scrollTop = pre.scrollHeight;
      };
    };

    liveChk.onchange = () => { if (liveChk.checked) startWs(); else { stopWs(); loadStatic(); } };
    const reload = () => { if (liveChk.checked) startWs(); else loadStatic(); };
    prioSel.onchange = reload;
    sinceSel.onchange = () => { if (!liveChk.checked) loadStatic(); };
    const goBtn = h("button", { class: "btn small", onclick: reload }, "Getir");

    setTimeout(loadStatic, 50);

    return card("Canlı sistem günlüğü (Journal)",
      h("div", { class: "row-gap wrap", style: "margin-bottom:8px;align-items:center" },
        unitInp, prioSel, sinceSel, qInp, goBtn,
        h("label", { class: "inline" }, liveChk, " Canlı akış")),
      pre);
  };

  window.renderCronEditor = async function (box) {
    const res = await getJson("/api/system/cron");
    if (!res) return;
    const items = res.items || [];

    const addCron = async () => {
      const lbl = h("input", { type: "text", placeholder: "Ad (örn. Haftalık temizlik)" });
      const sch = h("input", { type: "text", value: "0 4 * * 0", placeholder: "0 4 * * 0 veya @daily" });
      const cmd = h("input", { type: "text", placeholder: "docker image prune -f" });
      const v = await modal("Zamanlanmış Cron görevi ekle", [
        h("p", { class: "muted small" }, "Kullanıcı crontab'ına NextLoom etiketiyle eklenir; mevcut diğer görevlere dokunulmaz."),
        h("label", { class: "fld" }, h("span", {}, "Açıklama"), lbl),
        h("label", { class: "fld" }, h("span", {}, "Zamanlama (5 alan veya @daily/@hourly/@reboot)"), sch),
        h("label", { class: "fld" }, h("span", {}, "Komut"), cmd),
      ], [{ label: "Vazgeç", value: "no" }, { label: "Ekle", value: "ok", kind: "primary" }]);
      if (v !== "ok") return;
      const pw = await askPassword("Cron görevi eklensin mi?", `${sch.value} ${cmd.value}`);
      if (!pw) return;
      const r = await postJson("/api/system/cron", { op: "add", label: lbl.value, schedule: sch.value, command: cmd.value, password: pw });
      toast(r.ok ? "Cron görevi eklendi" : (r.error || "Eklenemedi"));
      if (r.ok && PAGES.system) PAGES.system();
    };

    const actCron = async (it, op) => {
      const pw = await askPassword(`Cron görevi (${it.label || it.schedule})`, op === "delete" ? "Görev kalıcı olarak silinir." : "Görev etkinleştirilir/duraklatılır.");
      if (!pw) return;
      const r = await postJson("/api/system/cron", { op, id: it.id, password: pw });
      toast(r.ok ? "Güncellendi" : (r.error || "Başarısız"));
      if (r.ok && PAGES.system) PAGES.system();
    };

    box.append(
      h("div", { class: "row-gap wrap", style: "margin-top:12px;align-items:center" },
        h("b", { class: "grow small" }, "Panelden yönetilen Cron görevleri"),
        h("button", { class: "btn small primary", onclick: addCron }, "+ Cron görevi ekle")),
      items.length ? h("div", { class: "scroll", style: "margin-top:6px" }, h("table", { class: "mini" },
        h("thead", {}, h("tr", {}, ...["Ad", "Zamanlama", "Komut", "Durum", ""].map((x) => h("th", {}, x)))),
        h("tbody", {}, ...items.map((it) => h("tr", {},
          h("td", {}, it.label || "-"),
          h("td", {}, h("code", {}, it.schedule)),
          h("td", {}, h("code", { class: "tk-cmd" }, it.command)),
          h("td", {}, badge(it.enabled ? "ok" : "info", it.enabled ? "etkin" : "duraklatıldı")),
          h("td", { class: "acts" },
            h("button", { class: "btn small ghost", onclick: () => actCron(it, "toggle") }, it.enabled ? "Duraklat" : "Etkinleştir"),
            h("button", { class: "btn small danger", onclick: () => actCron(it, "delete") }, "Sil")))))))
      : h("p", { class: "muted small" }, "Henüz panelden eklenmiş cron görevi yok."));
  };

  /* ---------- 8. Sifreli Yedekleme & Medya Esitleme (rsync) ---------- */
  window.bkEncryptionAndMediaCards = async function (drivesPromise) {
    const [enc, media, drvRes] = await Promise.all([
      getJson("/api/backups/encryption"),
      getJson("/api/backups/media-sync"),
      drivesPromise || getJson("/api/backups/drives"),
    ]);

    const encCard = enc ? (() => {
      const enChk = h("input", { type: "checkbox", checked: !!enc.enabled });
      const passInp = h("input", { type: "password", placeholder: "İsteğe bağlı özel parola (boş = otomatik güçlü anahtar)", autocomplete: "off" });
      const genChk = h("input", { type: "checkbox", checked: false });
      return card("Şifreli yedekleme (AES-256)",
        h("p", { class: "muted small" }, "Açıkken yedekler (.tar.gz.enc) sunucu diskinden çıkmadan önce şifrelenir. Vaultwarden ve .env sırlarını harici disk/SFTP'de korur."),
        row("Anahtar durumu", enc.key_set ? "Kayıtlı" : "Henüz oluşturulmadı", enc.key_set ? "ok" : "warn"),
        h("label", { class: "inline" }, enChk, " Yeni yedekleri şifrele (.tar.gz.enc)"),
        h("label", { class: "inline" }, genChk, " Yeni rastgele anahtar üret"),
        h("label", { class: "fld" }, h("span", {}, "Veya kendi parolanız (en az 10 karakter)"), passInp),
        h("div", { class: "acts-row" },
          h("button", { class: "btn small primary", disabled: !enc.openssl_ok, onclick: async () => {
            const pw = await askPassword("Şifreli yedekleme ayarı", "Değişikliği onaylamak için panel parolanızı girin.");
            if (!pw) return;
            const r = await postJson("/api/backups/encryption", { enabled: enChk.checked, generate: genChk.checked, passphrase: passInp.value, password: pw });
            if (!r.ok) { toast(r.error || "Başarısız"); return; }
            toast("Kaydedildi");
            if (r.created_key) {
              await modal("Yedek şifreleme anahtarınız", [
                h("p", { class: "muted small" }, "Sunucu bozulursa şifreli yedekleri açmak için bu anahtara ihtiyacınız olacak. Güvenli bir yere kaydedin:"),
                h("code", { class: "fp" }, r.created_key),
              ], [{ label: "Kopyala", value: "copy", kind: "primary" }, { label: "Kapat", value: "x" }]).then(async (a) => {
                if (a === "copy") { await termClip(r.created_key); toast("Anahtar kopyalandı"); }
              });
            }
            if (PAGES.backups) PAGES.backups();
          } }, "Kaydet"),
          enc.key_set ? h("button", { class: "btn small", onclick: async () => {
            const pw = await askPassword("Yedek anahtarını indir", "Panel parolanızı doğrulayın.");
            if (!pw) return;
            const r = await postJson("/api/backups/encryption/key-token", { password: pw });
            if (!r.ok) { toast(r.error || "Başarısız"); return; }
            location.assign("/api/backups/encryption/key-download?token=" + encodeURIComponent(r.token));
          } }, "Anahtarı indir (.key)") : null));
    })() : null;

    const mediaCard = media ? (() => {
      const cfg = media.cfg || {};
      const st = media.state || {};
      const drives = (drvRes && drvRes.drives) || [];
      const drvSel = h("select", {},
        h("option", { value: "" }, "(Disk seçin)"),
        ...drives.map((d) => h("option", { value: d.uuid, selected: cfg.uuid === d.uuid }, `${d.target} (${d.source} · ${d.avail} boş)`)));
      const subInp = h("input", { type: "text", value: cfg.subdir || "nextloom-media", placeholder: "nextloom-media" });
      const srcs = new Set(cfg.sources || ["photos"]);
      const chkPhotos = h("input", { type: "checkbox", checked: srcs.has("photos") });
      const chkDown = h("input", { type: "checkbox", checked: srcs.has("downloads") });
      const chkDel = h("input", { type: "checkbox", checked: !!cfg.delete_extra });
      const running = st.state === "running";
      return card("Büyük klasör medya eşitleme (rsync → USB)",
        h("p", { class: "muted small" }, "Normal yedeğe girmeyen büyük fotoğraf/medya klasörlerini harici USB diske artımlı olarak kopyalar."),
        st.state === "error" ? badge("bad", "Hata: " + (st.error || "")) : st.at ? badge("ok", `Son eşitleme: ${fmtTime(st.at)} (${st.summary || "tamam"})`) : null,
        h("label", { class: "fld" }, h("span", {}, "Harici USB disk"), drvSel),
        h("label", { class: "fld" }, h("span", {}, "Diskteki alt klasör"), subInp),
        h("label", { class: "inline" }, chkPhotos, " photos (Immich fotoğrafları)"),
        h("label", { class: "inline" }, chkDown, " downloads (medya ve dosyalar)"),
        h("label", { class: "inline" }, chkDel, " Sunucudan silinen dosyaları USB'den de sil (--delete)"),
        h("div", { class: "acts-row" },
          h("button", { class: "btn small", onclick: async () => {
            const pw = await askPassword("Medya eşitleme ayarı", "Panel parolanızı doğrulayın.");
            if (!pw) return;
            const list = [...(chkPhotos.checked ? ["photos"] : []), ...(chkDown.checked ? ["downloads"] : [])];
            const r = await postJson("/api/backups/media-sync/config", { uuid: drvSel.value, subdir: subInp.value, sources: list, delete_extra: chkDel.checked, password: pw });
            toast(r.ok ? "Kaydedildi" : (r.error || "Başarısız"));
            if (r.ok && PAGES.backups) PAGES.backups();
          } }, "Hedefi kaydet"),
          h("button", { class: "btn small primary", disabled: running || !media.rsync_ok, onclick: async () => {
            const r = await postJson("/api/backups/media-sync/run", {});
            toast(r.ok ? "Medya eşitlemesi başladı" : (r.error || "Başlatılamadı"));
            if (PAGES.backups) PAGES.backups();
          } }, running ? "Eşitleniyor..." : "Şimdi eşitle")));
    })() : null;

    if (encCard) encCard.dataset.tab = "files";
    if (mediaCard) mediaCard.dataset.tab = "copies";
    return [encCard, mediaCard].filter(Boolean);
  };
})();
