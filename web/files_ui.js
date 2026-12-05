"use strict";
/* Gelismis dosya yoneticisi: coklu secim, zip/tasima/kopyalama/arsiv acma, onizleme/metin duzenleyici, arama ve paylasim. */

(() => {
  let curPath = "";
  let selected = new Set();
  let curItems = [];
  let inited = false;
  let searchMode = false;

  const IMG_EXT = new Set(["png", "jpg", "jpeg", "gif", "webp", "bmp", "ico"]);
  const VID_EXT = new Set(["mp4", "m4v", "webm", "mov", "mkv"]);
  const AUD_EXT = new Set(["mp3", "wav", "ogg", "flac", "m4a", "aac"]);
  const ARCH_EXT = new Set(["zip", "tar", "gz", "tgz"]);
  const TEXT_EXT = new Set([
    "txt", "md", "log", "json", "yml", "yaml", "toml", "ini", "conf", "cfg",
    "env", "sh", "bash", "py", "js", "css", "html", "htm", "xml", "svg", "csv", "sql",
  ]);

  const extOf = (name) => {
    const l = (name || "").toLowerCase();
    if (l.endsWith(".tar.gz")) return "tgz";
    const i = l.lastIndexOf(".");
    return i >= 0 ? l.slice(i + 1) : "";
  };

  function ensureToolbar() {
    if (inited) return;
    inited = true;

    const head = $("#v-files .head");
    const newFileBtn = h("button", { class: "btn ghost small", type: "button", onclick: createTextFile }, "Yeni dosya");
    const sharesBtn = h("button", { class: "btn ghost small", type: "button", onclick: openSharesModal }, "Paylaşımlar");
    head.append(newFileBtn, sharesBtn);

    const searchInp = h("input", {
      type: "search",
      id: "fSearch",
      placeholder: "Dosyalarda ara (en az 2 harf)...",
      style: "max-width:260px",
    });
    let stmr = null;
    searchInp.oninput = () => {
      clearTimeout(stmr);
      const q = searchInp.value.trim();
      if (q.length < 2) {
        if (searchMode) { searchMode = false; loadFilesUpgraded(curPath); }
        return;
      }
      stmr = setTimeout(() => runSearch(q), 280);
    };

    const topBar = h("div", { id: "fExtraBar", class: "row-gap wrap", style: "margin-bottom:10px;align-items:center" },
      searchInp,
      h("div", { id: "fBatchBar", class: "row-gap wrap", hidden: true }));
    $("#crumbs").after(topBar);

    // Tablo basligina secim kutusu ekle
    const tr = $("#fDrop thead tr");
    if (tr && !tr.querySelector(".f-chk-th")) {
      const selAll = h("input", { type: "checkbox", "aria-label": "Tümünü seç", onchange: (e) => {
        selected.clear();
        if (e.target.checked) curItems.forEach((it) => { if (!it.root) selected.add(it._full); });
        renderRows(curItems);
      } });
      tr.prepend(h("th", { class: "f-chk-th", style: "width:30px" }, selAll));
    }
  }

  function updateBatchBar() {
    const bar = $("#fBatchBar");
    if (!bar) return;
    const n = selected.size;
    bar.hidden = n === 0;
    if (!n) { bar.replaceChildren(); return; }
    bar.replaceChildren(
      h("span", { class: "muted small" }, `${n} seçili`),
      h("button", { class: "btn small", onclick: batchZip }, "Zip indir"),
      h("button", { class: "btn small", onclick: () => batchMoveCopy("move") }, "Taşı"),
      h("button", { class: "btn small", onclick: () => batchMoveCopy("copy") }, "Kopyala"),
      h("button", { class: "btn small danger", onclick: batchDelete }, "Sil"),
      h("button", { class: "btn small ghost", onclick: () => { selected.clear(); renderRows(curItems); } }, "Temizle"),
    );
  }

  async function runSearch(q) {
    searchMode = true;
    const j = await getJson(`/api/files/search?path=${encodeURIComponent(curPath)}&q=${encodeURIComponent(q)}`);
    if (!j) return;
    const items = (j.items || []).map((it) => ({ ...it, _full: it.path }));
    curItems = items;
    renderRows(items, true);
  }

  /* Diskler klasor gibi listelenmez: tablonun ustunde, turu ve dolulugu yazan kutular. */
  const DISK_KIND = { main: "Linux'un bölümü, indirmeler burada", system: "Sunucunun diskinde ayrı bölüm", usb: "Harici USB disk", internal: "Ayrı disk" };
  const DISK_ICON = "M4 5h16v14H4zM4 13h16M8 16h.01M12 16h.01";
  function renderDisks(disks, current) {
    let box = $("#fDiskCards");
    if (!box) { box = h("div", { id: "fDiskCards" }); $("#crumbs").before(box); }
    if (!disks.length) { box.replaceChildren(); return; }
    box.replaceChildren(
      h("h3", { class: "f-sect" }, "Diskler"),
      h("div", { class: "f-disks" }, ...disks.map((d) => {
        const used = d.total ? Math.round(100 * (d.total - d.free) / d.total) : 0, on = d.name === current;
        return h("button", { type: "button", class: "f-disk" + (on ? " sel" : ""), "aria-pressed": String(on), onclick: () => { searchMode = false; if ($("#fSearch")) $("#fSearch").value = ""; loadFilesUpgraded(d.name); } },
          h("div", { class: "f-disk-top" }, svgIcon(DISK_ICON), h("b", { class: "ell" }, document.createTextNode(d.name || tr("Ana bölüm")))),
          h("span", { class: "muted small" }, DISK_KIND[d.kind] || "Disk"),
          h("div", { class: "bar" }, h("i", { class: used >= 90 ? "bad" : used >= 75 ? "warn" : "", style: `width:${used}%` })),
          h("span", { class: "muted small" }, d.total ? `${fmtBytes(d.free)} ${tr("boş")} / ${fmtBytes(d.total)}` : ""));
      })));
  }

  function renderRows(items, isSearch = false) {
    updateBatchBar();
    const rows = items.filter((it) => isSearch || !it.root).map((it) => {
      const full = it._full;
      const ext = extOf(it.name);
      const isImg = !it.dir && IMG_EXT.has(ext);
      const isVid = !it.dir && VID_EXT.has(ext);
      const isAud = !it.dir && AUD_EXT.has(ext);
      const isPdf = !it.dir && ext === "pdf";
      const isTxt = !it.dir && (TEXT_EXT.has(ext) || it.size === 0);
      const isArch = !it.dir && ARCH_EXT.has(ext);
      const canPrev = isImg || isVid || isAud || isPdf;

      const chk = h("input", {
        type: "checkbox",
        checked: selected.has(full),
        disabled: !!it.root,
        onchange: (e) => {
          if (e.target.checked) selected.add(full);
          else selected.delete(full);
          updateBatchBar();
        },
      });

      const onNameClick = () => {
        if (it.dir) { searchMode = false; if ($("#fSearch")) $("#fSearch").value = ""; loadFilesUpgraded(full); }
        else if (canPrev) openPreview(full, it.name, ext);
        else if (isTxt && it.size <= 2 * 1024 * 1024) openTextEditor(full, it.name);
        else location.assign("/api/files/download?path=" + encodeURIComponent(full));
      };

      return h("tr", {},
        h("td", { style: "width:30px" }, chk),
        h("td", { class: "name", onclick: onNameClick },
          svgIcon(it.dir ? icoDir : icoFile),
          document.createTextNode(isSearch ? full : it.name)),
        h("td", { class: "r" }, it.dir ? "" : fmtBytes(it.size)),
        h("td", { class: "r" }, fmtDate(it.mtime)),
        h("td", { class: "acts" }, ...(it.root ? [] : [
          !it.dir ? h("button", { class: "btn ghost", onclick: () => location.assign("/api/files/download?path=" + encodeURIComponent(full)) }, "İndir") : null,
          canPrev ? h("button", { class: "btn ghost", onclick: () => openPreview(full, it.name, ext) }, "Önizle") : null,
          isTxt && it.size <= 2 * 1024 * 1024 ? h("button", { class: "btn ghost", onclick: () => openTextEditor(full, it.name) }, "Düzenle") : null,
          isArch ? h("button", { class: "btn ghost", onclick: () => extractArchive(full, it.name) }, "Arşivi aç") : null,
          h("button", { class: "btn ghost", onclick: () => shareItem(full, it.name) }, "Paylaş"),
          h("button", { class: "btn ghost", onclick: () => fRename(full, it.name) }, "Adını değiştir"),
          h("button", { class: "btn ghost danger", onclick: () => fDelete(full, it.name, it.dir) }, "Sil")])));
    });

    $("#fBody").replaceChildren(...(rows.length ? rows : [h("tr", {}, h("td", { colspan: 5, class: "muted" }, isSearch ? "Eşleşen dosya yok." : "Bu klasör boş."))]));
  }

  /* Disk ekle: yol yazilmaz. Bagli olmayan diski panel baglar; bagli olani yalnizca listeye ekler. */
  const SAMBA_DROP = "Samba yeniden başlar; açık ağ bağlantıları kısa süre kopar.";
  async function disksDialog() {
    const [d, sys] = await Promise.all([getJson("/api/files/folders"), getJson("/api/disks")]);
    if (!d) { toast("Disk listesi alınamadı."); return; }
    const managed = new Map(((sys && sys.managed) || []).map((m) => [m.name, m]));
    let chosen = null;
    // type=button: ad kutusunda Enter'a basmak ilk dugmeyi tetiklemesin
    const btn = (label, kind, run) => h("button", { type: "button", class: "btn small " + kind, onclick: () => { chosen = run(); $("#dlg").close(); } }, label);
    const files = (body, title, text) => ({ url: "/api/files/folders", body, title, text });
    const disk = (body, title, text) => ({ url: "/api/disks", body, title, text });
    const rows = [h("h3", {}, "Görünen diskler")];
    if (!d.added.length) rows.push(h("p", { class: "muted small" }, "Henüz disk eklenmedi."));
    d.added.forEach((x) => {
      const m = managed.get(x.name);
      const acts = x.auto ? [h("span", { class: "muted small" }, "kendiliğinden")]
        : !m ? [btn("Kaldır", "danger", () => files({ op: "remove", name: x.name }, "Disk listeden kaldırılsın mı?", x.name))]
        : [
          m.mounted ? null : btn("Yeniden bağla", "primary", () => disk({ op: "remount", name: x.name }, "Disk yeniden bağlansın mı?", x.name)),
          m.shared ? btn("Paylaşımı kapat", "", () => disk({ op: "share", name: x.name, on: false }, "Samba paylaşımı kapatılsın mı?", SAMBA_DROP))
            : m.mounted ? btn("Samba'da paylaş", "", () => disk({ op: "share", name: x.name, on: true }, "Disk Samba'da paylaşılsın mı?", SAMBA_DROP)) : null,
          btn("Ayır", "danger", () => disk({ op: "detach", name: x.name }, "Disk ayrılsın mı?", "Disk çözülür ve listeden çıkar; içindeki dosyalar silinmez. Paylaşılıyorsa Samba yeniden başlar.")),
        ];
      rows.push(h("div", { class: "row-gap wrap" },
        h("span", { class: "grow" }, `${x.name} — ${x.path}` + (x.mounted ? "" : ` (${tr("takılı değil")})`)),
        m && m.shared ? h("span", { class: "muted small" }, "Samba'da paylaşılıyor") : null, ...acts));
    });

    rows.push(h("h3", {}, "Takılı ama bağlı olmayan diskler"));
    const loose = (sys && sys.candidates) || [];
    if (!loose.length) rows.push(h("p", { class: "muted small" }, "Bağlanmayı bekleyen disk yok. Diski taktıktan sonra bu pencereyi yeniden açın."));
    loose.forEach((c) => {
      const title = [c.label || c.model || c.device, fmtBytes(c.size), c.fstype].filter(Boolean).join(" · ");
      if (!c.usable) { rows.push(h("div", { class: "row-gap wrap" }, h("span", { class: "grow" }, title), h("span", { class: "muted small" }, c.reason))); return; }
      const name = h("input", { type: "text", maxlength: "30", value: (c.label || "Disk").replace(/[^A-Za-z0-9_-]/g, "").slice(0, 30) || "Disk", "aria-label": "Disk adı" });
      const share = h("input", { type: "checkbox" }), own = h("input", { type: "checkbox" });
      rows.push(h("div", { class: "disk-add" },
        h("b", {}, title),
        h("div", { class: "row-gap wrap" }, name, h("label", { class: "inline" }, share, " Samba'da paylaş"),
          c.fstype === "ext4" ? h("label", { class: "inline" }, own, " Yazılabilir yap (yalnız en üst klasörün sahibi değişir)") : null,
          btn("Bağla", "primary", () => disk({ op: "attach", uuid: c.uuid, name: name.value.trim(), share: share.checked, own: own.checked },
            "Disk bağlansın mı?", share.checked ? SAMBA_DROP : "Disk biçimlendirilmez; içindeki dosyalara dokunulmaz.")))));
    });

    if (d.candidates.length) rows.push(h("h3", {}, "Başka yoldan bağlanmış diskler"));
    d.candidates.forEach((c) => {
      const name = h("input", { type: "text", maxlength: "30", value: c.path.split("/").pop(), "aria-label": "Klasör adı" });
      rows.push(h("div", { class: "row-gap wrap" },
        h("span", { class: "grow" }, `${c.path} — ${fmtBytes(c.free)} / ${fmtBytes(c.total)}` + (c.writable ? "" : ` (${tr("yalnızca okunabilir")})`)),
        name, btn("Ekle", "primary", () => files({ op: "add", path: c.path, name: name.value }, "Disk eklensin mi?", name.value))));
    });
    await modal("Disk ekle", rows, [{ label: "Kapat", value: "no" }]);
    if (!chosen) return;
    const pw = await askPassword(chosen.title, chosen.text);
    if (!pw) return;
    toast("İşleniyor...");
    const r = await postJson(chosen.url, { ...chosen.body, password: pw });
    toast(r.ok ? r.warning || "Kaydedildi" : r.error || "Başarısız");
    loadFilesUpgraded("");
  }
  if ($("#fDisks")) $("#fDisks").onclick = disksDialog;   // eski onbellekteki sayfada dugme olmayabilir

  async function loadFilesUpgraded(p) {
    ensureToolbar();
    const r = await api("/api/files?path=" + encodeURIComponent(p || "")).catch(() => null);
    if (!r) return;
    if (!r.ok) { toast("Klasör açılamadı"); return; }
    const j = await r.json();
    curPath = j.path || "";
    fpath = curPath;
    selected.clear();
    const parts = curPath ? curPath.split("/") : [];
    const disks = j.disks || [];
    const kinds = new Map(disks.filter((d) => d.name).map((d) => [d.name, d.kind]));
    const atDisk = kinds.has(parts[0]);
    renderDisks(disks, atDisk ? parts[0] : "");
    $("#crumbs").replaceChildren(
      h("a", { onclick: () => { searchMode = false; loadFilesUpgraded(""); } }, atDisk ? "Dosyalar" : "downloads"),
      ...parts.flatMap((x, i) => [" / ", h("a", { onclick: () => { searchMode = false; loadFilesUpgraded(parts.slice(0, i + 1).join("/")); } }, document.createTextNode(x))]),
    );
    $("#fMeta").textContent = (atDisk ? tr(DISK_KIND[kinds.get(parts[0])] || "Disk") + " · " : "") + `${fmtBytes(j.free)} ${tr("boş")} / ${fmtBytes(j.total)}`;
    curItems = (j.items || []).map((it) => ({ ...it, _full: (curPath ? curPath + "/" : "") + it.name }));
    renderRows(curItems, false);
    renderClip();
  }

  async function openPreview(full, name, ext) {
    const url = "/api/files/view?path=" + encodeURIComponent(full);
    let node;
    if (IMG_EXT.has(ext)) {
      node = h("img", { src: url, alt: name, class: "f-prev-img" });
    } else if (VID_EXT.has(ext)) {
      node = h("video", { src: url, controls: true, autoplay: false, class: "f-prev-vid" });
    } else if (AUD_EXT.has(ext)) {
      node = h("audio", { src: url, controls: true, style: "width:100%" });
    } else if (ext === "pdf") {
      node = h("iframe", { src: url, class: "f-prev-pdf" });
    } else {
      node = h("a", { class: "btn primary", href: url, target: "_blank" }, "Yeni sekmede aç");
    }
    await modal(name, [node], [
      { label: "İndir", value: "dl", kind: "primary" },
      { label: "Kapat", value: "x" },
    ]).then((v) => {
      if (VID_EXT.has(ext) || AUD_EXT.has(ext)) {
        try { node.pause(); node.removeAttribute("src"); node.load(); } catch {}
      }
      if (v === "dl") location.assign("/api/files/download?path=" + encodeURIComponent(full));
    });
  }

  async function openTextEditor(full, name) {
    const res = await getJson("/api/files/text?path=" + encodeURIComponent(full));
    if (!res) { toast("Dosya okunamadı veya metin değil."); return; }
    const ta = h("textarea", { class: "tk-yaml", rows: "18", spellcheck: "false" }, res.content || "");
    const v = await modal(name + " — Düzenle", [
      h("p", { class: "muted small" }, `${fmtBytes(res.size)} · UTF-8`),
      ta,
    ], [{ label: "Vazgeç", value: "no" }, { label: "Kaydet", value: "ok", kind: "primary" }]);
    if (v !== "ok") return;
    const r = await postJson("/api/files/text", { path: full, content: ta.value });
    toast(r.ok ? "Kaydedildi" : (r.error || "Kaydedilemedi"));
    loadFilesUpgraded(curPath);
  }

  async function createTextFile() {
    const inp = h("input", { type: "text", placeholder: "notlar.txt" });
    const v = await modal("Yeni metin dosyası", inp, [{ label: "Vazgeç", value: "no" }, { label: "Oluştur", value: "ok", kind: "primary" }]);
    if (v !== "ok") return;
    const nm = inp.value.trim();
    if (!nm || /[\\/]/.test(nm)) { toast("Geçersiz dosya adı."); return; }
    const full = (curPath ? curPath + "/" : "") + nm;
    const r = await postJson("/api/files/text", { path: full, content: "" });
    if (!r.ok) { toast(r.error || "Oluşturulamadı"); return; }
    await loadFilesUpgraded(curPath);
    openTextEditor(full, nm);
  }

  async function extractArchive(full, name) {
    if (!(await confirmBox(`${name} arşivi açılsın mı?`, "Dosyalar aynı klasörde bir alt klasöre çıkarılır.", "Arşivi aç", "primary"))) return;
    toast("Arşiv açılıyor...");
    const r = await postJson("/api/files/batch", { op: "extract", path: full });
    toast(r.ok ? `${r.count} dosya çıkarıldı` : (r.error || "Arşiv açılamadı"));
    loadFilesUpgraded(curPath);
  }

  async function batchZip() {
    const paths = [...selected];
    const r = await postJson("/api/files/zip-token", { paths });
    if (!r.ok) { toast(r.error || "Zip hazırlanamadı"); return; }
    location.assign("/api/files/zip?token=" + encodeURIComponent(r.token));
  }

  /* Tasi / kopyala: yol yazilmaz. Secilenler "pano"ya alinir, istenen klasore gidilip "Buraya tasi" denir. */
  let clip = null;   // { op, paths, from }
  function batchMoveCopy(op) {
    clip = { op, paths: [...selected], from: curPath };
    selected.clear();
    renderRows(curItems);
    renderClip();
  }

  function renderClip() {
    let bar = $("#fClipBar");
    if (!bar) {
      if (!clip || !$("#fExtraBar")) return;
      bar = h("div", { id: "fClipBar", class: "f-clip" });
      $("#fExtraBar").after(bar);
    }
    bar.hidden = !clip;
    if (!clip) { bar.replaceChildren(); return; }
    const move = clip.op === "move";
    const names = clip.paths.map((p) => p.split("/").pop());
    const inside = clip.paths.some((p) => curPath === p || curPath.startsWith(p + "/"));
    const why = clip.busy ? "İşleniyor..."
      : curPath === clip.from ? "Başka bir klasöre gidin (disk kutuları ve klasör adlarıyla)."
      : inside ? "Bir klasör kendi içine taşınamaz." : "";
    bar.replaceChildren(
      h("div", { class: "grow" },
        h("b", {}, `${clip.paths.length} ${tr(move ? "öğe taşınacak" : "öğe kopyalanacak")}`),
        h("div", { class: "muted small ell" }, document.createTextNode(names.slice(0, 4).join(", ") + (names.length > 4 ? " …" : ""))),
        h("div", { class: "muted small" }, why || "İstediğiniz klasöre geldiğinizde yapıştırın.")),
      h("button", { type: "button", class: "btn small primary", disabled: !!why, onclick: pasteClip }, move ? "Buraya taşı" : "Buraya kopyala"),
      h("button", { type: "button", class: "btn small ghost", disabled: !!clip.busy, onclick: () => { clip = null; renderClip(); } }, "Vazgeç"));
  }

  async function pasteClip() {
    const job = clip;
    if (!job || job.busy) return;
    job.busy = true;
    renderClip();
    toast("İşleniyor...");
    try {
      const r = await postJson("/api/files/batch", { op: job.op, paths: job.paths, dest_dir: curPath });
      toast(r.ok ? `${r.count} öğe işlendi` : (r.error || "Başarısız"));
      if (r.ok && clip === job) clip = null;
    } finally {
      job.busy = false;
      loadFilesUpgraded(curPath);
    }
  }

  async function batchDelete() {
    const paths = [...selected];
    if (!(await confirmBox(`${paths.length} öğe silinsin mi?`, "Seçili dosya ve klasörler kalıcı olarak silinir.", "Sil", "danger"))) return;
    const r = await postJson("/api/files/batch", { op: "delete", paths });
    toast(r.ok ? `${r.count} öğe silindi` : (r.error || "Silinemedi"));
    loadFilesUpgraded(curPath);
  }

  async function shareItem(full, name) {
    const hours = h("input", { type: "number", min: "1", max: "720", value: "24" });
    const maxDl = h("input", { type: "number", min: "0", max: "1000", value: "0" });
    const pw = h("input", { type: "password", placeholder: "İsteğe bağlı parola", autocomplete: "off" });
    const v = await modal(`${name} — Paylaşım bağlantısı`, [
      h("p", { class: "muted small" }, "Ev ağınızdaki cihazlarla tek kullanımlık veya süreli indirme bağlantısı paylaşın."),
      h("label", { class: "fld" }, h("span", {}, "Geçerlilik süresi (saat)"), hours),
      h("label", { class: "fld" }, h("span", {}, "En fazla indirme (0 = sınırsız)"), maxDl),
      h("label", { class: "fld" }, h("span", {}, "Paylaşım parolası (isteğe bağlı)"), pw),
    ], [{ label: "Vazgeç", value: "no" }, { label: "Bağlantı üret", value: "ok", kind: "primary" }]);
    if (v !== "ok") return;
    const r = await postJson("/api/shares/create", { path: full, hours: +hours.value, max_downloads: +maxDl.value, password: pw.value });
    if (!r.ok) { toast(r.error || "Oluşturulamadı"); return; }
    const absUrl = `${location.origin}${r.url}`;
    const urlInp = h("input", { type: "text", value: absUrl, readonly: true });
    await modal("Paylaşım bağlantısı hazır", [
      urlInp,
      r.qr_uri ? h("div", { class: "center", style: "margin-top:12px" }, h("img", { src: r.qr_uri, alt: "Paylaşım QR", class: "qr-img" })) : null,
    ], [{ label: "Kopyala", value: "copy", kind: "primary" }, { label: "Kapat", value: "x" }]).then(async (act) => {
      if (act === "copy") { await termClip(absUrl); toast("Bağlantı kopyalandı"); }
    });
  }

  async function openSharesModal() {
    const res = await getJson("/api/shares");
    const list = (res && res.shares) || [];
    const body = list.length
      ? list.map((s) => h("div", { class: "check" },
          h("div", { class: "grow" },
            h("b", {}, s.path),
            h("div", { class: "muted small" }, `${location.origin}/s/${s.token} · İndirme: ${s.downloads}${s.max_downloads ? "/" + s.max_downloads : ""} · Bitiş: ${fmtDate(s.expires)}${s.protected ? " · Parolalı" : ""}`)),
          h("button", { class: "btn small danger", onclick: async () => {
            await postJson("/api/shares/delete", { token: s.token });
            const dlg = $("#dlg"); if (dlg && dlg.open) dlg.close("x");
            toast("Paylaşım iptal edildi");
            openSharesModal();
          } }, "İptal")))
      : [h("p", { class: "muted" }, "Etkin paylaşım bağlantısı yok.")];
    await modal("Etkin dosya paylaşımları", body, [{ label: "Kapat", value: "x" }]);
  }

  // app.js yardimcilarinin guncel listeyi yenilemesi icin bagla
  window.loadFiles = loadFilesUpgraded;
  PAGES.files = () => loadFilesUpgraded(curPath);
})();
