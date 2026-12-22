"use strict";
/* Yedekler sayfasi: artimli yedek karti (restic -> USB disk). innerHTML kullanmaz. */

(() => {
  const KIND = { backup: "Gece yedeği", photos: "Fotoğraflar", downloads: "İndirilenler" };
  const when = (s) => fmtTime(new Date(s).getTime() / 1000);
  let listOpen = false;   // kart 4 saniyede bir yeniden cizilir: acik liste kapanmasin

  async function downloadKey() {
    const pw = await askPassword("Kurtarma anahtarını indir", "Bu anahtar olmadan diskteki yedekler açılamaz. Dosyayı sunucudan ve yedek diskinden ayrı bir yerde saklayın."); if (!pw) return;
    const r = await postJson("/api/backups/inc/key-token", { password: pw });
    if (!r.ok) { toast(r.error || "İzin verilmedi"); return; }
    location.assign("/api/backups/inc/key?token=" + encodeURIComponent(r.token));
    setTimeout(bkLoad, 1500);
  }

  async function setup(d) {
    const { drives } = await getJson("/api/backups/drives") || { drives: [] };
    const disk = h("select", {}, h("option", { value: "" }, drives.length ? "Kapalı" : "Takılı disk bulunamadı"),
      ...drives.map((x) => h("option", { value: x.uuid, selected: x.uuid === d.uuid }, `${x.target} (${x.source} · ${x.avail} boş)`)),
      d.uuid && !drives.some((x) => x.uuid === d.uuid) ? h("option", { value: d.uuid, selected: true }, "Ayarlı disk (takılı değil)") : null);
    const sub = h("input", { type: "text", value: d.subdir });
    const photos = h("input", { type: "checkbox", checked: d.sources.includes("photos") });
    const downs = h("input", { type: "checkbox", checked: d.sources.includes("downloads") });
    const key = h("input", { type: "password", autocomplete: "off", placeholder: "Yalnızca diskte eski yedek varsa" });
    const done = await formDialog("Artımlı yedek ayarı", [
      h("label", { class: "fld" }, h("span", {}, "USB disk"), disk),
      h("label", { class: "fld" }, h("span", {}, "Diskteki alt klasör"), sub),
      h("label", { class: "inline" }, photos, " Fotoğrafları da kopyala"),
      h("label", { class: "inline" }, downs, " İndirilenleri de kopyala"),
      h("label", { class: "fld" }, h("span", {}, "Kurtarma anahtarı"), key),
      h("p", { class: "muted small" }, "Diskteki başka dosyalara dokunulmaz. 'Kapalı' seçilirse yeni kopya alınmaz, eskiler diskte kalır. Gerekirse restic programı kurulur."),
    ], "Kaydet", "primary", async (pw) => {
      const r = await postJson("/api/backups/inc/setup", { uuid: disk.value, subdir: sub.value, sources: [photos.checked && "photos", downs.checked && "downloads"].filter(Boolean), key: key.value, password: pw });
      return r.ok ? "" : r.error || "Başarısız";
    });
    if (done) bkLoad();
  }

  async function recover(s) {
    const folder = s.kind !== "backup";
    const pw = await askPassword(folder ? "Klasör geri alınsın mı?" : "Yedek dosyası geri alınsın mı?", folder
      ? "Kopya, İndirilenler içindeki _geri-alinan klasörüne açılır; var olan dosyalar değişmez."
      : "Yedek, yukarıdaki listeye eklenir; oradan 'İçerik / Geri yükle' ile açarsınız. Saklama sayısı doluysa sonraki gece yedeğinde yeniden silinebilir."); if (!pw) return;
    const r = await postJson("/api/backups/inc/recover", { id: s.id, password: pw });
    toast(r.ok ? "Geri alma başladı" : r.error || "Başlatılamadı"); bkLoad();
  }

  window.backupIncCard = (d) => {
    const l = d.last || {}, j = d.job, busy = j.state === "running", snaps = l.snapshots || [];
    const state = !d.uuid ? badge("info", "Kapalı") : !d.key_set ? badge("bad", "Kurtarma anahtarı gerekli") : !d.key_saved ? badge("warn", "Anahtar indirilmedi")
      : l.ok ? badge("ok", "Tamam") : l.error ? badge("bad", "Başarısız") : badge("info", "Henüz kopya alınmadı");
    return card("Artımlı yedek (USB disk)",
      h("div", { class: "kv" }, h("span", { class: "k" }, "Durum"), h("span", { class: "v" }, busy ? badge("info", j.step || "Çalışıyor...") : state)),
      d.uuid && l.ok_at ? row("Son başarılı kopya", fmtTime(l.ok_at)) : null,
      d.uuid && l.size != null ? row("Diskte kapladığı yer", fmtSize(l.size) + (l.free != null ? ` · ${fmtSize(l.free)} ${tr("boş")}` : "")) : null,
      d.uuid && l.check && l.check.at ? row("Bütünlük denetimi", fmtTime(l.check.at)) : null,
      d.uuid && l.error && !busy ? h("p", { class: "err" }, l.error) : null,
      j.state === "error" && j.kind !== "run" ? h("p", { class: "err" }, j.error) : null,
      j.state === "done" && j.kind === "restore" ? h("p", {}, h("span", {}, "Geri alındı:"), " ", h("code", {}, j.result)) : null,
      ...(d.uuid ? l.warnings || [] : []).map((w) => h("p", { class: "muted small" }, w)),
      d.uuid && d.key_set && !d.key_saved ? h("p", {}, "Son adım: kurtarma anahtarını indirip güvenli bir yere koyun. İndirmeden kopya alınmaz.") : null,
      h("div", { class: "acts-row" },
        d.uuid && d.key_set ? h("button", { class: "btn small" + (d.key_saved ? "" : " primary"), disabled: busy, onclick: downloadKey }, "Anahtarı indir") : null,
        d.ready ? h("button", { class: "btn small primary", disabled: busy, onclick: async (e) => { e.target.disabled = true; const r = await postJson("/api/backups/inc/run", {}); toast(r.ok ? "Artımlı yedek başladı" : r.error || "Başlatılamadı"); bkLoad(); } }, "Şimdi kopyala") : null,
        h("button", { class: "btn small" + (d.uuid ? "" : " primary"), disabled: busy, onclick: () => setup(d) }, "Diski ayarla")),
      d.uuid && snaps.length ? h("details", { open: listOpen, ontoggle: (e) => { listOpen = e.target.open; } }, h("summary", {}, `${snaps.length} kopya`),
        h("div", { class: "scroll", style: "max-height:260px" }, h("table", { class: "mini" }, h("tbody", {}, ...snaps.map((s) => h("tr", {}, h("td", {}, when(s.time)), h("td", {}, KIND[s.kind]),
          h("td", { class: "acts" }, h("button", { class: "btn small ghost", disabled: busy || !d.key_set, onclick: () => recover(s) }, "Geri al")))))))) : null,
      h("p", { class: "muted small" }, "Her gece yedeğinden sonra yalnızca değişen parçalar USB diske şifreli olarak eklenir. Son 7 gün, 4 hafta ve 6 aydan birer kopya saklanır. Disk sunucuya takılı kaldıkça hırsızlık ve yangına karşı korumaz."));
  };
})();
