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

  function renderRows(items, isSearch = false) {
    updateBatchBar();
    const rows = items.map((it) => {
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

  let diskNames = new Set();   // en ustte gorunen disk klasorleri
  /* Disk ekle: sunucuda bagli diskler listelenir, yol yazilmaz. */
  async function disksDialog() {
    const d = await getJson("/api/files/folders");
    if (!d) { toast("Disk listesi alınamadı."); return; }
    let chosen = null;
    // type=button: ad kutusunda Enter'a basmak ilk "Ekle/Kaldir" dugmesini tetiklemesin
    const act = (value, run) => h("button", { type: "button", class: "btn small" + (value.op === "add" ? " primary" : " danger"), onclick: () => { chosen = run(); $("#dlg").close(); } },
      value.op === "add" ? "Ekle" : "Kaldır");
    const rows = [h("h3", {}, "Görünen diskler")];
    if (!d.added.length) rows.push(h("p", { class: "muted small" }, "Henüz disk eklenmedi."));
    d.added.forEach((x) => rows.push(h("div", { class: "row-gap wrap" },
      h("span", { class: "grow" }, `${x.name} — ${x.path}` + (x.mounted ? "" : " (takılı değil)")),
      x.auto ? h("span", { class: "muted small" }, "kendiliğinden") : act({ op: "remove" }, () => ({ op: "remove", name: x.name })))));
    rows.push(h("h3", {}, "Eklenebilecek diskler"));
    if (!d.candidates.length) rows.push(h("p", { class: "muted small" }, "Eklenebilecek başka disk yok. Diskin sunucuya takılı ve bağlanmış olması gerekir."));
    d.candidates.forEach((c) => {
      const name = h("input", { type: "text", maxlength: "30", value: c.path.split("/").pop(), "aria-label": "Klasör adı" });
      rows.push(h("div", { class: "row-gap wrap" },
        h("span", { class: "grow" }, `${c.path} — ${fmtBytes(c.free)} boş / ${fmtBytes(c.total)}` + (c.writable ? "" : " (yalnızca okunabilir)")),
        name, act({ op: "add" }, () => ({ op: "add", path: c.path, name: name.value }))));
    });
    rows.push(h("p", { class: "muted small" }, "Kaldırmak yalnızca listeden çıkarır; diskteki dosyalar silinmez."));
    await modal("Disk ekle", rows, [{ label: "Kapat", value: "no" }]);
    if (!chosen) return;
    const pw = await askPassword(chosen.op === "add" ? "Disk eklensin mi?" : "Disk listeden kaldırılsın mı?", chosen.name);
    if (!pw) return;
    const r = await postJson("/api/files/folders", { ...chosen, password: pw });
    toast(r.ok ? "Kaydedildi" : (r.error || "Başarısız"));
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
    if (!curPath) diskNames = new Set((j.items || []).filter((it) => it.root).map((it) => it.name));
    const atDisk = diskNames.has(parts[0]) || parts[0] === "Depo";
    $("#crumbs").replaceChildren(
      h("a", { onclick: () => { searchMode = false; loadFilesUpgraded(""); } }, atDisk ? "Dosyalar" : "downloads"),
      ...parts.flatMap((x, i) => [" / ", h("a", { onclick: () => { searchMode = false; loadFilesUpgraded(parts.slice(0, i + 1).join("/")); } }, document.createTextNode(x))]),
    );
    $("#fMeta").textContent = `${fmtBytes(j.free)} boş / ${fmtBytes(j.total)}`;
    curItems = (j.items || []).map((it) => ({ ...it, _full: (curPath ? curPath + "/" : "") + it.name }));
    renderRows(curItems, false);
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

  async function batchMoveCopy(op) {
    const paths = [...selected];
    const dest = h("input", { type: "text", value: curPath, placeholder: "Hedef klasör (boş = downloads kökü)" });
    const v = await modal(op === "move" ? "Seçilenleri taşı" : "Seçilenleri kopyala", [
      h("p", { class: "muted small" }, `${paths.length} öğe için downloads içindeki hedef klasör yolunu yazın (örn. movies/arsiv).`),
      dest,
    ], [{ label: "Vazgeç", value: "no" }, { label: op === "move" ? "Taşı" : "Kopyala", value: "ok", kind: "primary" }]);
    if (v !== "ok") return;
    const r = await postJson("/api/files/batch", { op, paths, dest_dir: dest.value.trim() });
    toast(r.ok ? `${r.count} öğe işlendi` : (r.error || "Başarısız"));
    loadFilesUpgraded(curPath);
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
