"use strict";
/* Ayarlar: salt okunur kullanici, MCP, ayar surumleri, felaket kurtarma belgesi.
   Etkinlik: arama ve suzme. Calisma Durumu: Homepage'den ice aktarma. Sunucudan gelen veri innerHTML ile yazilmaz. */
(function () {
  const X = (a, b) => (LANG === "en" ? b : a);
  const MASK = "••••••••";

  /* ---------- salt okunur kullanici ---------- */
  window.viewerCard = async function () {
    const st = await getJson("/api/settings/viewer");
    if (!st) return null;
    const what = h("p", { class: "muted small" }, "Ailenize ya da arkadaşınıza ikinci bir parola verin. Bu parolayla giren kişi Genel Bakış, Servisler, Çalışma Durumu, Ağ ve Sistem sayfalarını görür; hiçbir servisi durduramaz, dosya göremez, ayar değiştiremez, terminal açamaz.");
    const set = async () => {
      const nw = h("input", { type: "password", autocomplete: "new-password" });
      const nw2 = h("input", { type: "password", autocomplete: "new-password" });
      const ok = await formDialog(st.enabled ? "Salt okunur parolayı değiştir" : "Salt okunur kullanıcı aç", [
        h("label", { class: "fld" }, h("span", {}, "Salt okunur parola (en az 10 karakter, panel parolasından farklı)"), nw),
        h("label", { class: "fld" }, h("span", {}, "Tekrar"), nw2),
        h("p", { class: "muted small" }, "Değiştirince bu parolayla açık oturumlar kapanır."),
      ], "Kaydet", "primary", async (password) => {
        if (nw.value !== nw2.value) return "Parolalar eşleşmiyor.";
        const r = await postJson("/api/settings/viewer", { password, new: nw.value });
        return r.ok ? null : r.error || "Başarısız.";
      });
      if (ok) { toast("Salt okunur parola kaydedildi"); PAGES.settings(); }
    };
    const remove = async () => {
      const ok = await formDialog("Salt okunur kullanıcı kaldırılsın mı?", [h("p", {}, "Bu parola artık çalışmaz ve açık izleyici oturumları hemen kapanır.")], "Kaldır", "danger", async (password) => {
        const r = await postJson("/api/settings/viewer", { password, remove: true });
        return r.ok ? null : r.error || "Başarısız.";
      });
      if (ok) { toast("Salt okunur kullanıcı kaldırıldı"); PAGES.settings(); }
    };
    return card("Salt okunur kullanıcı", what,
      row("Durum", st.enabled ? "Etkin" : "Kapalı", st.enabled ? "ok" : "off"),
      st.enabled ? row("Açık izleyici oturumu", String(st.sessions)) : null,
      h("p", { class: "muted small" }, "Giriş ekranında aynı parola kutusuna bu parola yazılır. 2FA istenmez; bu yüzden parolayı yalnızca güvendiğiniz kişilere verin."),
      h("div", { class: "acts" },
        h("button", { class: "btn primary", onclick: set }, st.enabled ? "Parolayı değiştir" : "Aç"),
        st.enabled ? h("button", { class: "btn danger", onclick: remove }, "Kaldır") : null));
  };

  /* ---------- MCP ---------- */
  function mcpSamples(origin, tok) {
    return [
      ["Claude Code", `claude mcp add --transport http nextloom ${origin}/api/mcp --header "Authorization: Bearer ${tok}"`],
      ["JSON (Claude Desktop, Cursor ...)", JSON.stringify({ mcpServers: { nextloom: { type: "http", url: origin + "/api/mcp", headers: { Authorization: "Bearer " + tok } } } }, null, 2)],
    ];
  }
  async function mcpAct(action, title, text) {
    const pw = await askPassword(title, text);
    if (!pw) return;
    const r = await postJson("/api/mcp/settings", { password: pw, action });
    if (!r.ok) { toast(r.error || "Başarısız"); return; }
    toast(action === "disable" ? "MCP kapatıldı" : action === "rotate" ? "Anahtar yenilendi" : "MCP açıldı");
    PAGES.settings();
  }
  window.mcpCard = async function () {
    const st = await getJson("/api/mcp/settings");
    if (!st) return null;
    const title = "Yapay zeka erişimi (MCP)";
    const what = h("p", { class: "muted small" }, "Claude gibi yapay zeka araçları Model Context Protocol ile sunucunun durumunu, servisleri, uyarıları, izlemeleri, son etkinliği ve sunucudaki değişiklikleri okuyabilir. Bütün araçlar salt okunurdur: servis durduramaz, dosya okuyamaz, ayar değiştiremez.");
    if (!st.enabled) {
      return card(title, what, row("Durum", "Kapalı", "off"),
        h("div", { class: "acts" }, h("button", { class: "btn primary", onclick: () => mcpAct("enable", "MCP açılsın mı?", "Salt okunur bir anahtar üretilir. Anahtarı bilen, ev ağınızdan sunucunun durumunu ve etkinlik kaydını okuyabilir.") }, "Aç")));
    }
    const tok = st.token, origin = location.origin;
    const tokCode = h("code", { class: "fp" }, MASK);
    let shown = false;
    const showBtn = h("button", { class: "btn small", onclick: () => { shown = !shown; tokCode.textContent = shown ? tok : MASK; showBtn.textContent = tr(shown ? "Gizle" : "Göster"); } }, "Göster");
    const samples = mcpSamples(origin, tok).map(([label, text], i) => h("div", { class: "export-sample" },
      h("div", { class: "row-gap" }, h("b", {}, label),
        h("button", { class: "btn small", onclick: async () => { await termClip(text); toast("Kopyalandı (anahtarla birlikte)"); } }, "Kopyala")),
      h("pre", { class: "code export-cfg" }, mcpSamples(origin, MASK)[i][1])));
    return card(title, what, row("Durum", "Etkin", "ok"), row("Adres", origin + "/api/mcp"),
      h("div", { class: "row-gap" }, h("span", { class: "muted small" }, "Anahtar:"), tokCode, showBtn),
      ...samples,
      h("p", { class: "muted small" }, "Panel kendi sertifikasını kullanır. Araç sertifikayı reddederse önce Caddy kök sertifikasını o bilgisayara kurun (Ayarlar > Cihaza sertifika kur)."),
      h("div", { class: "acts" },
        h("button", { class: "btn", onclick: () => mcpAct("rotate", "Anahtar yenilensin mi?", "Eski anahtar hemen çalışmaz; araçlara yenisini girmeniz gerekir.") }, "Anahtarı yenile"),
        h("button", { class: "btn danger", onclick: () => mcpAct("disable", "MCP kapatılsın mı?", "Anahtar silinir, araçlar bağlanamaz.") }, "Kapat")));
  };

  /* ---------- ayar surumleri ---------- */
  function diffView(lines) {
    if (!lines.length) return h("p", { class: "muted" }, "Bu sürüm şimdiki halle aynı.");
    const head = (ln) => (LANG === "en" && /^(---|\+\+\+) /.test(ln) ? ln.replace(/ sürümü$/, " version").replace(/şimdiki hali$/, "current") : ln);   // sunucu basliklari Turkce yazar
    return h("pre", { class: "code cv-diff" }, ...lines.map((ln) => h("span", { class: ln.startsWith("+") && !ln.startsWith("+++") ? "add" : ln.startsWith("-") && !ln.startsWith("---") ? "del" : ln.startsWith("@@") ? "hunk" : "" }, head(ln) + "\n")));
  }
  async function showVersion(f, idx) {
    const id = f.ids[idx];
    const v = await getJson(`/api/confver/${encodeURIComponent(f.file)}/${id}`);
    if (!v) { toast("Sürüm okunamadı"); return; }
    const when = fmtTime(f.versions[idx]);
    const body = [h("p", { class: "muted small" }, X("Aşağıda bu sürümden şimdiki hale ne değiştiği görünür (- çıkarılan, + eklenen). Parola ve anahtarlar gizlenir.", "Below is what changed from this version to now (- removed, + added). Passwords and keys are hidden.")), diffView(v.diff)];
    const act = await modal(X(f.label, f.en) + " – " + when, body, [{ label: "Kapat", value: "x" }, ...(v.same ? [] : [{ label: "Bu sürüme dön", value: "restore", kind: "danger" }])]);
    if (act !== "restore") return;
    const ok = await formDialog("Bu sürüme dönülsün mü?", [h("p", {}, X(`${f.label} dosyası ${when} haline döner. Şimdiki hal de bir sürüm olarak saklanır; istersen geri alabilirsin.`, `${f.en} goes back to ${when}. The current state is kept as a version too, so you can undo this.`)),
      h("p", { class: "muted small" }, "Bazı ayarlar (alan adları, paylaşımlar gibi) ilgili sayfada bir kez Kaydet'e basınca uygulanır.")], "Geri dön", "danger", async (password) => {
      const r = await postJson("/api/confver/restore", { password, file: f.file, id });
      return r.ok ? null : r.error || "Başarısız.";
    });
    if (ok) { toast("Ayar eski sürüme döndü"); PAGES.settings(); }
  }
  async function listVersions(f) {
    const items = f.ids.map((_, i) => h("button", { class: "btn ghost cv-item", onclick: () => { $("#dlg").close("x"); showVersion(f, i); } },
      fmtTime(f.versions[i]), i === 0 ? h("small", { class: "muted" }, " " + tr("(en yeni)")) : null));
    await modal(X(f.label, f.en), [h("p", { class: "muted small" }, "Bir sürüm seçin; şimdiki halle farkı görünür."), h("div", { class: "cv-list" }, ...items)], [{ label: "Kapat", value: "x" }]);
  }
  window.confverCard = async function () {
    const list = await getJson("/api/confver");
    if (!list) return null;
    const rows = list.map((f) => h("div", { class: "kv" }, h("span", { class: "k" }, X(f.label, f.en)),
      h("span", { class: "v" }, f.versions.length
        ? h("button", { class: "btn small", onclick: () => listVersions(f) }, tr("Sürümler") + " (" + f.versions.length + ")")
        : h("span", { class: "muted" }, "henüz yok"))));
    return card("Ayar sürümleri", h("p", { class: "muted small" }, "Panel ayar dosyaları değiştikçe eski hali saklanır (dosya başına son 30 sürüm, dakikada bir denetlenir). Bir sürüme bakıp farkı görebilir ve geri dönebilirsiniz."),
      ...(rows.length ? rows : [h("p", { class: "muted" }, "Henüz kayıtlı sürüm yok.")]));
  };

  /* ---------- servis dosyasi surumleri (compose, Caddyfile, smb.conf) ---------- */
  const APPLY_NOTE = {
    compose: ["Geri dönünce servis bu dosyayla yeniden başlatılsın (docker compose up -d)", "Restart the service with this file after going back (docker compose up -d)"],
    samba: ["Geri dönünce Samba yeniden başlatılsın", "Restart Samba after going back"],
  };
  async function showFileVersion(f, idx) {
    const vid = f.ids[idx];
    const v = await getJson(`/api/filever/${encodeURIComponent(f.id)}/${vid}`);
    if (!v) { toast("Sürüm okunamadı"); return; }
    const when = fmtTime(f.versions[idx]);
    const act = await modal(X(f.label, f.en) + " – " + when, [h("p", { class: "muted small" }, X("Aşağıda bu sürümden şimdiki hale ne değiştiği görünür (- çıkarılan, + eklenen). Parola ve anahtar gibi görünen değerler gizlenir.", "Below is what changed from this version to now (- removed, + added). Values that look like passwords or keys are hidden.")), diffView(v.diff)],
      [{ label: "Kapat", value: "x" }, ...(v.same ? [] : [{ label: "Bu sürüme dön", value: "restore", kind: "danger" }])]);
    if (act !== "restore") return;
    const apply = APPLY_NOTE[f.kind] ? h("input", { type: "checkbox", checked: true }) : null;
    const body = [h("p", {}, X(`Dosya ${when} haline döner. Şimdiki hal de bir sürüm olarak saklanır; istersen geri alabilirsin.`, `The file goes back to ${when}. The current state is kept as a version too, so you can undo this.`)),
      f.kind === "compose" ? h("p", { class: "muted small" }, "Dosya yazılmadan önce Docker Compose ile denetlenir; geçersizse hiçbir şey değişmez.") : null,
      f.kind === "caddy" ? h("p", { class: "muted small" }, "Caddy önce dosyayı denetler, sonra yeniden başlar; hata olursa eski haline kendiliğinden döner. HTTPS adresleri birkaç saniye kesilir.") : null,
      apply ? h("label", { class: "chk" }, apply, h("span", {}, X(...APPLY_NOTE[f.kind]))) : null].filter(Boolean);
    let res = null;
    const ok = await formDialog("Bu sürüme dönülsün mü?", body, "Geri dön", "danger", async (password) => {
      const r = await postJson("/api/filever/restore", { password, id: f.id, vid, apply: apply ? apply.checked : true });
      res = r;
      return r.ok ? null : r.error || "Başarısız.";
    });
    if (!ok) return;
    if (res && res.applied === false) await modal("Dosya geri döndü ama servis başlatılamadı", [h("p", {}, "Hatayı düzeltin ya da bir önceki sürüme yeniden dönün."), h("pre", { class: "code" }, res.output || "")], [{ label: "Tamam", value: "x" }]);
    else toast("Dosya eski sürüme döndü");
    PAGES.settings();
  }
  async function listFileVersions(f) {
    const items = f.ids.map((_, i) => h("button", { class: "btn ghost cv-item", onclick: () => { $("#dlg").close("x"); showFileVersion(f, i); } },
      fmtTime(f.versions[i]), i === 0 ? h("small", { class: "muted" }, " " + tr("(en yeni)")) : null));
    await modal(X(f.label, f.en), [h("p", { class: "muted small" }, "Bir sürüm seçin; şimdiki halle farkı görünür."), h("div", { class: "cv-list" }, ...items)], [{ label: "Kapat", value: "x" }]);
  }
  window.fileverCard = async function () {
    const list = await getJson("/api/filever");
    if (!list) return null;
    const rows = list.map((f) => h("div", { class: "kv" }, h("span", { class: "k" }, X(f.label, f.en)),
      h("span", { class: "v" }, f.versions.length > 1
        ? h("button", { class: "btn small", onclick: () => listFileVersions(f) }, tr("Sürümler") + " (" + f.versions.length + ")")
        : h("span", { class: "muted" }, "henüz değişmedi"))));
    return card("Servis dosyası sürümleri",
      h("p", { class: "muted small" }, "Servislerin docker-compose.yml dosyaları, Caddyfile ve Samba ayarı değiştikçe eski hali saklanır (dosya başına son 30 sürüm, dakikada bir denetlenir). Elle düzenleyip bir şeyi bozduysanız buradan eski haline dönebilirsiniz. Parola tutan .env dosyaları saklanmaz."),
      ...(rows.length ? rows : [h("p", { class: "muted" }, "İzlenecek dosya bulunamadı.")]));
  };

  /* ---------- felaket kurtarma belgesi ---------- */
  window.drCard = function () {
    return card("Felaket kurtarma belgesi",
      h("p", { class: "muted small" }, "Sunucunun adresi, diskleri (UUID ile), servisleri, alan adları, yedeklerin nerede olduğu ve sunucu tamamen giderse sıfırdan geri kurma adımları tek sayfada. Parola ya da anahtar içermez."),
      h("p", { class: "muted small" }, "Yazdırın ya da PDF olarak kaydedip sunucudan ayrı bir yerde saklayın. Kurulum değiştikçe yenisini alın."),
      h("div", { class: "acts" }, h("a", { class: "btn primary", href: "/api/dr", target: "_blank", rel: "noopener" }, "Belgeyi aç")));
  };

  /* ---------- etkinlik: arama ve suzme ---------- */
  Object.assign(AUDIT_LABELS, {
    "giris.izleyici": "Salt okunur giriş", "ayar.izleyici_parola": "Salt okunur parola ayarlandı", "ayar.izleyici_kaldir": "Salt okunur kullanıcı kaldırıldı",
    "ayar.surum_geri": "Ayar eski sürüme döndü", "sistem.dr_belgesi": "Kurtarma belgesi açıldı", "mcp.ac": "MCP açıldı", "mcp.kapat": "MCP kapatıldı",
    "mcp.anahtar_yenile": "MCP anahtarı yenilendi", "izleme.ice_aktar": "İzlemeler içe aktarıldı", "widget.ayar": "Canlı bilgi ayarı",
    "degisiklik.goruldu": "Sunucu değişikliği uyarıları kapatıldı", "ayar.dosya_geri": "Servis dosyası eski sürüme döndü",
  });
  const CATS = [["", "Bütün işlemler"], ["giris", "Girişler"], ["ayar", "Ayarlar"], ["servis", "Servisler"], ["katalog", "Uygulamalar"], ["yedek", "Yedekler"],
    ["guvenlik", "Güvenlik"], ["dosya", "Dosyalar"], ["ag", "Ağ"], ["guc", "Güç"], ["sistem", "Sistem"], ["izleme", "İzlemeler"], ["docker", "Docker"], ["widget", "Canlı bilgi"], ["mcp", "MCP"], ["degisiklik", "Sunucu değişiklikleri"]];
  const SPANS = [["0", "Her zaman"], ["86400", "Son 24 saat"], ["604800", "Son 7 gün"], ["2592000", "Son 30 gün"]];
  const AU = { q: "", cat: "", span: "0", t: 0 };
  async function auLoad() {
    const p = new URLSearchParams({ limit: "300" });
    if (AU.q) p.set("q", AU.q);
    if (AU.cat) p.set("cat", AU.cat);
    if (AU.span !== "0") p.set("since", String(Math.floor(Date.now() / 1000) - Number(AU.span)));
    const rows = await getJson("/api/audit?" + p); if (!rows) return;
    $("#auBody").replaceChildren(...(rows.length ? rows.map((r) => h("tr", {}, h("td", {}, fmtTime(r.t)), h("td", {}, AUDIT_LABELS[r.action] || r.action), h("td", { class: "wrap" }, r.detail || ""), h("td", {}, r.device || "-"), h("td", {}, r.ip)))
      : [h("tr", {}, h("td", { colspan: 5, class: "muted" }, AU.q || AU.cat || AU.span !== "0" ? "Bu aramaya uyan kayıt yok." : "Henüz kayıt yok."))]));
  }
  PAGES.audit = async () => {
    const box = $("#auFilter");
    if (box && !box.childElementCount) {
      const q = h("input", { type: "search", placeholder: "Ara: servis adı, IP, ayrıntı...", "aria-label": "Etkinlikte ara", value: AU.q });
      const cat = h("select", { "aria-label": "Tür" }, ...CATS.map(([v, l]) => h("option", { value: v }, l)));
      const span = h("select", { "aria-label": "Zaman" }, ...SPANS.map(([v, l]) => h("option", { value: v }, l)));
      q.addEventListener("input", () => { AU.q = q.value.trim(); clearTimeout(AU.t); AU.t = setTimeout(auLoad, 300); });
      cat.onchange = () => { AU.cat = cat.value; auLoad(); };
      span.onchange = () => { AU.span = span.value; auLoad(); };
      box.append(q, cat, span);
    }
    await auLoad();
  };

  /* ---------- Homepage'den ice aktarma ---------- */
  async function homepageImport() {
    const ta = h("textarea", { rows: "12", class: "code", placeholder: "- Medya:\n    - Jellyfin:\n        href: http://192.168.1.10:8096\n        description: Filmler", spellcheck: "false" });
    const v = await modal("Homepage'den içe aktar", [
      h("p", { class: "muted small" }, "Homepage'in services.yaml dosyasının içeriğini yapıştırın. Her servisin adresi (siteMonitor varsa o, yoksa href) bir Çalışma Durumu izlemesi olur. Dosyadaki başka hiçbir şey kullanılmaz."), ta],
      [{ label: "Vazgeç", value: "no" }, { label: "Devam", value: "ok", kind: "primary" }]);
    if (v !== "ok" || !ta.value.trim()) return;
    const r = await postJson("/api/monitors/import-homepage", { text: ta.value });
    if (!r.ok) { toast(r.error || "Okunamadı"); return; }
    if (!r.items.length) { toast("Dosyada adresi olan servis bulunamadı"); return; }
    const boxes = r.items.map((x) => {
      const usable = x.ok && !x.exists;
      return { x, cb: h("input", { type: "checkbox", checked: usable, disabled: !usable }) };
    });
    const list = h("div", { class: "hp-list" }, ...boxes.map(({ x, cb }) => h("label", { class: "chk hp-row" }, cb,
      h("span", {}, h("b", {}, x.name), x.group ? h("small", { class: "muted" }, " · " + x.group) : null, h("br"), h("code", {}, x.url),
        !x.ok ? h("small", { class: "err" }, " " + tr("(adres kullanılamaz)")) : x.exists ? h("small", { class: "muted" }, " " + tr("(zaten izleniyor)")) : null))));
    const v2 = await modal("İçe aktarılacak servisler", [h("p", { class: "muted small" }, tr("Yer var: ") + r.room + tr(" izleme (en fazla 30)")), list],
      [{ label: "Vazgeç", value: "no" }, { label: "Ekle", value: "ok", kind: "primary" }]);
    if (v2 !== "ok") return;
    const pick = boxes.map((b, i) => (b.cb.checked ? i : -1)).filter((i) => i >= 0);
    if (!pick.length) return;
    const a = await postJson("/api/monitors/import-homepage", { text: ta.value, apply: true, pick });
    toast(a.ok ? a.added + tr(" izleme eklendi") + (a.full ? tr(" (30 sınırına ulaşıldı)") : "") : a.error || "Başarısız");
    if (a.ok && typeof monLoad === "function") monLoad();
  }
  const imp = $("#monImport");
  if (imp) imp.onclick = homepageImport;
})();
