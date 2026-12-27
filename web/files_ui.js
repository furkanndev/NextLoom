"use strict";
/* Gelismis dosya yoneticisi: coklu secim, surukle-birak, gorunum/siralama, zip/tasima/kopyalama/arsiv acma, onizleme/metin duzenleyici, arama ve paylasim. */

(() => {
  let curPath = "";
  const selected = new Set();
  let curItems = [];
  let inited = false;
  let searchMode = false;
  let lastClicked = null;   // _full; Shift ile aralik secimi icin
  let vItems = [];          // ekranda gorunen (suzulmus/siralanmis) ogeler
  const els = new Map();    // _full -> { el, chk }
  const tb = {};            // arac cubugu ogeleri

  const IMG_EXT = new Set(["png", "jpg", "jpeg", "gif", "webp", "bmp", "ico"]);
  const VID_EXT = new Set(["mp4", "m4v", "webm", "mov", "mkv"]);
  const AUD_EXT = new Set(["mp3", "wav", "ogg", "flac", "m4a", "aac"]);
  const ARCH_EXT = new Set(["zip", "tar", "gz", "tgz"]);
  const TEXT_EXT = new Set([
    "txt", "md", "log", "json", "yml", "yaml", "toml", "ini", "conf", "cfg",
    "env", "sh", "bash", "py", "js", "css", "html", "htm", "xml", "svg", "csv", "sql",
  ]);
  const DOC_EXT = new Set([...TEXT_EXT, "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods"]);
  const MAX_EDIT = 2 * 1024 * 1024, MAX_THUMB = 8 * 1024 * 1024;
  const DND_TYPE = "application/x-nextloom-paths";

  const extOf = (name) => {
    const l = (name || "").toLowerCase();
    if (l.endsWith(".tar.gz")) return "tgz";
    const i = l.lastIndexOf(".");
    return i >= 0 ? l.slice(i + 1) : "";
  };

  /* ---------- gorunum, siralama, suzme ---------- */
  const SORT_KEYS = ["name", "size", "mtime", "type"];
  const VIEW = (() => {
    const mode = store.get("hl_files_view");
    const [key, dir] = String(store.get("hl_files_sort") || "name:asc").split(":");
    return {
      mode: ["list", "compact", "grid"].includes(mode) ? mode : "list",
      key: SORT_KEYS.includes(key) ? key : "name",
      dir: dir === "desc" ? "desc" : "asc",
      type: "all",
      hidden: store.get("hl_files_hidden") === "1",
    };
  })();
  function saveView() {
    store.set("hl_files_view", VIEW.mode);
    store.set("hl_files_sort", VIEW.key + ":" + VIEW.dir);
    store.set("hl_files_hidden", VIEW.hidden ? "1" : "0");
  }

  function typeOf(it) {
    if (it.dir) return "dir";
    const ext = extOf(it.name);
    if (IMG_EXT.has(ext)) return "img";
    if (VID_EXT.has(ext)) return "vid";
    if (AUD_EXT.has(ext)) return "aud";
    if (ARCH_EXT.has(ext)) return "arch";
    if (DOC_EXT.has(ext)) return "doc";
    return "other";
  }

  function visibleItems(items, isSearch) {
    let list = items.filter((it) => isSearch || !it.root);
    if (!VIEW.hidden) list = list.filter((it) => !String(it.name).startsWith("."));
    if (VIEW.type !== "all") list = list.filter((it) => typeOf(it) === VIEW.type);
    const coll = new Intl.Collator(typeof LANG === "string" && LANG === "en" ? "en" : "tr", { numeric: true, sensitivity: "base" });
    const sign = VIEW.dir === "desc" ? -1 : 1;
    const byName = (a, b) => coll.compare(a.name, b.name);
    const cmp = (a, b) => {
      if (!!a.dir !== !!b.dir) return a.dir ? -1 : 1;   // klasorler her zaman once
      if (a.dir) {
        if (VIEW.key === "mtime") return sign * ((a.mtime || 0) - (b.mtime || 0)) || byName(a, b);
        return VIEW.key === "name" ? sign * byName(a, b) : byName(a, b);
      }
      let c;
      if (VIEW.key === "size") c = (a.size || 0) - (b.size || 0);
      else if (VIEW.key === "mtime") c = (a.mtime || 0) - (b.mtime || 0);
      else if (VIEW.key === "type") c = coll.compare(extOf(a.name), extOf(b.name));
      else return sign * byName(a, b);
      return c !== 0 ? sign * c : byName(a, b);
    };
    return list.slice().sort(cmp);
  }

  function flags(it) {
    const ext = extOf(it.name), file = !it.dir;
    const isImg = file && IMG_EXT.has(ext), isVid = file && VID_EXT.has(ext), isAud = file && AUD_EXT.has(ext), isPdf = file && ext === "pdf";
    return { ext, isImg, isTxt: file && (TEXT_EXT.has(ext) || it.size === 0), isArch: file && ARCH_EXT.has(ext), canPrev: isImg || isVid || isAud || isPdf };
  }

  const dlUrl = (full) => "/api/files/download?path=" + encodeURIComponent(full);
  function navTo(p) {
    searchMode = false;
    const s = $("#fSearch"); if (s) s.value = "";
    loadFilesUpgraded(p);
  }
  function openItem(it) {
    const f = flags(it), full = it._full;
    if (it.dir) navTo(full);
    else if (f.canPrev) openPreview(full, it.name, f.ext);
    else if (f.isTxt && it.size <= MAX_EDIT) openTextEditor(full, it.name);
    else location.assign(dlUrl(full));
  }

  /* Her ogenin islemleri tek yerde: liste dugmeleri de, sag tik / "..." menusu de bundan uretilir. */
  function itemActions(it) {
    const f = flags(it), full = it._full, a = [];
    const only = () => { selected.clear(); selected.add(full); };
    a.push({ label: "Aç", run: () => openItem(it) });
    if (!it.dir) a.push({ label: "İndir", inline: true, run: () => location.assign(dlUrl(full)) });
    if (f.canPrev) a.push({ label: "Önizle", inline: true, run: () => openPreview(full, it.name, f.ext) });
    if (f.isTxt && it.size <= MAX_EDIT) a.push({ label: "Düzenle", inline: true, run: () => openTextEditor(full, it.name) });
    if (f.isArch) a.push({ label: "Arşivi aç", inline: true, run: () => extractArchive(full, it.name) });
    a.push({ label: "Paylaş", inline: true, run: () => shareItem(full, it.name) });
    a.push({ label: "Adını değiştir", inline: true, run: () => fRename(full, it.name) });
    a.push({ label: "Taşı", run: () => { only(); batchMoveCopy("move"); } });
    a.push({ label: "Kopyala", run: () => { only(); batchMoveCopy("copy"); } });
    a.push({ label: "Sil", inline: true, danger: true, run: () => fDelete(full, it.name, it.dir) });
    return a;
  }
  const multiActions = () => [
    { label: "Zip indir", run: batchZip },
    { label: "Taşı", run: () => batchMoveCopy("move") },
    { label: "Kopyala", run: () => batchMoveCopy("copy") },
    { label: "Sil", danger: true, run: batchDelete },
  ];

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

    const VIEW_ICONS = {
      list: ["Liste", "M4 6h16M4 12h16M4 18h16"],
      compact: ["Sıkı liste", "M4 5h16M4 9h16M4 13h16M4 17h16M4 21h16"],
      grid: ["Izgara", "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z"],
    };
    tb.views = {};
    const viewGroup = h("div", { class: "f-vgroup", role: "group", "aria-label": "Görünüm" },
      ...Object.entries(VIEW_ICONS).map(([mode, [label, d]]) => {
        const b = h("button", { type: "button", class: "btn ghost small f-vbtn", title: label, "aria-label": label, onclick: () => { VIEW.mode = mode; saveView(); render(); } }, svgIcon(d));
        tb.views[mode] = b;
        return b;
      }));
    tb.sort = h("select", { "aria-label": "Sırala", onchange: (e) => { VIEW.key = e.target.value; saveView(); render(); } },
      h("option", { value: "name" }, "Ad"), h("option", { value: "size" }, "Boyut"),
      h("option", { value: "mtime" }, "Değişme"), h("option", { value: "type" }, "Tür"));
    tb.dir = h("button", { type: "button", class: "btn ghost small", onclick: () => { VIEW.dir = VIEW.dir === "asc" ? "desc" : "asc"; saveView(); render(); } });
    tb.type = h("select", { "aria-label": "Tür süzgeci", onchange: (e) => { VIEW.type = e.target.value; render(); } },
      h("option", { value: "all" }, "Tümü"), h("option", { value: "dir" }, "Klasör"), h("option", { value: "img" }, "Resim"),
      h("option", { value: "vid" }, "Video"), h("option", { value: "aud" }, "Ses"), h("option", { value: "doc" }, "Belge"), h("option", { value: "arch" }, "Arşiv"));
    tb.hidden = h("input", { type: "checkbox", onchange: (e) => { VIEW.hidden = e.target.checked; saveView(); render(); } });

    const topBar = h("div", { id: "fExtraBar", class: "row-gap wrap", style: "margin-bottom:10px;align-items:center" },
      searchInp, viewGroup, tb.sort, tb.dir, tb.type,
      h("label", { class: "inline small" }, tb.hidden, " Gizli dosyalar"),
      h("div", { id: "fBatchBar", class: "row-gap wrap", hidden: true }));
    $("#crumbs").after(topBar);

    // Tablo basligi: secim kutusu ve tiklayinca siralama
    const headRow = $("#fDrop thead tr");
    if (headRow && !headRow.querySelector(".f-chk-th")) {
      const ths = [...headRow.children];
      [["name", ths[0]], ["size", ths[1]], ["mtime", ths[2]]].forEach(([key, th]) => {
        if (!th) return;
        th.classList.add("f-sort");
        th.tabIndex = 0;
        th.dataset.sort = key;
        th.append(h("span", { class: "f-arrow", "aria-hidden": "true" }));
        const go = () => {
          if (VIEW.key === key) VIEW.dir = VIEW.dir === "asc" ? "desc" : "asc";
          else { VIEW.key = key; VIEW.dir = "asc"; }
          saveView(); render();
        };
        th.onclick = go;
        th.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } };
        (tb.ths = tb.ths || []).push(th);
      });
      tb.selAll = h("input", { type: "checkbox", "aria-label": "Tümünü seç", onchange: (e) => {
        selected.clear();
        if (e.target.checked) vItems.forEach((it) => { if (!it.root) selected.add(it._full); });
        refreshSel();
      } });
      headRow.prepend(h("th", { class: "f-chk-th", style: "width:30px" }, tb.selAll));
    }
    $("#fDrop").append(h("div", { id: "fGrid", class: "f-grid", hidden: true }));
  }

  function syncToolbar() {
    for (const [m, b] of Object.entries(tb.views || {})) b.setAttribute("aria-pressed", String(VIEW.mode === m));
    if (tb.sort) tb.sort.value = VIEW.key;
    if (tb.dir) {
      tb.dir.textContent = VIEW.dir === "asc" ? "↑" : "↓";
      const t = tr(VIEW.dir === "asc" ? "Artan" : "Azalan");
      tb.dir.title = t; tb.dir.setAttribute("aria-label", t);
    }
    if (tb.type) tb.type.value = VIEW.type;
    if (tb.hidden) tb.hidden.checked = VIEW.hidden;
    (tb.ths || []).forEach((th) => {
      const on = th.dataset.sort === VIEW.key;
      th.setAttribute("aria-sort", on ? (VIEW.dir === "asc" ? "ascending" : "descending") : "none");
      th.querySelector(".f-arrow").textContent = on ? (VIEW.dir === "asc" ? " ▲" : " ▼") : "";
    });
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
      h("button", { class: "btn small ghost", onclick: () => { selected.clear(); refreshSel(); } }, "Temizle"),
    );
  }

  async function runSearch(q) {
    searchMode = true;
    const j = await getJson(`/api/files/search?path=${encodeURIComponent(curPath)}&q=${encodeURIComponent(q)}`);
    if (!j) return;
    const items = (j.items || []).map((it) => ({ ...it, _full: it.path }));
    curItems = items;
    render(true);
  }

  /* Diskler klasor gibi listelenmez: tablonun ustunde, turu ve dolulugu yazan kutular. */
  const DISK_KIND = { main: "Linux'un bölümü, indirmeler burada", system: "Sunucunun diskinde ayrı bölüm", usb: "Harici USB disk", internal: "Ayrı disk" };
  const DISK_ICON = "M4 5h16v14H4zM4 13h16M8 16h.01M12 16h.01";
  function renderDisks(disks, current) {
    let box = $("#fDiskCards");
    if (!box) { box = h("div", { id: "fDiskCards" }); $("#crumbs").before(box); }
    if (!disks.length) { box.replaceChildren(); return; }
    box.replaceChildren(
      h("div", { class: "row-gap f-sect" }, h("h3", {}, "Diskler"), h("button", { type: "button", class: "btn ghost small", onclick: () => renameDisk(current) }, "Adını değiştir")),
      h("div", { class: "f-disks" }, ...disks.map((d) => {
        const used = d.total ? Math.round(100 * (d.total - d.free) / d.total) : 0, on = d.name === current;
        return h("button", { type: "button", class: "f-disk" + (on ? " sel" : ""), "data-dpath": d.name, "aria-pressed": String(on), onclick: () => { searchMode = false; if ($("#fSearch")) $("#fSearch").value = ""; loadFilesUpgraded(d.name); } },
          h("div", { class: "f-disk-top" }, svgIcon(DISK_ICON), h("b", { class: "ell" }, document.createTextNode(d.name || tr("Ana bölüm")))),
          h("span", { class: "muted small" }, DISK_KIND[d.kind] || "Disk"),
          h("div", { class: "bar" }, h("i", { class: used >= 90 ? "bad" : used >= 75 ? "warn" : "", style: `width:${used}%` })),
          h("span", { class: "muted small" }, d.total ? `${fmtBytes(d.free)} ${tr("boş")} / ${fmtBytes(d.total)}` : ""));
      })));
  }

  /* Diskin yalnizca paneldeki adi degisir; diskteki klasor (/depo) ve Samba paylasimi ayni kalir. */
  async function renameDisk(current) {
    const d = await getJson("/api/files/folders");
    if (!d) { toast("Disk listesi alınamadı."); return; }
    const list = d.added.filter((x) => !x.managed && x.mounted);
    const managed = d.added.some((x) => x.managed) ? h("p", { class: "muted small" }, "Panelden bağladığınız disklerin adı burada çıkmaz: 'Disk ekle' penceresinde 'Ayır' deyip yeni adla bağlayın.") : null;
    if (!list.length) { await modal("Diskin görünen adı", managed || h("p", {}, "Adı değiştirilebilecek disk yok."), [{ label: "Kapat", value: "no" }]); return; }
    const sel = h("select", {}, ...list.map((x) => h("option", { value: x.name, selected: x.name === current }, document.createTextNode(`${x.name} (${x.path})`))));
    const inp = h("input", { type: "text", maxlength: "30", value: sel.value });
    sel.onchange = () => { inp.value = sel.value; };
    const ok = await modal("Diskin görünen adı", [
      h("label", { class: "fld" }, h("span", {}, "Disk"), sel), h("label", { class: "fld" }, h("span", {}, "Yeni ad"), inp),
      h("p", { class: "muted small" }, "Yalnızca paneldeki ad değişir. Diskteki klasör, dosyalar ve Windows'taki ağ sürücüsü (Samba) aynı kalır."), managed,
    ], [{ label: "Vazgeç", value: "no" }, { label: "Kaydet", value: "ok", kind: "primary" }]);
    const old = sel.value, to = inp.value.trim();
    if (ok !== "ok" || !to || to === old) return;
    const pw = await askPassword("Diskin adı değişsin mi?", `${old} → ${to}`);
    if (!pw) return;
    const r = await postJson("/api/files/folders", { op: "rename", name: old, to, password: pw });
    toast(r.ok ? "Kaydedildi" : r.error || "Başarısız");
    if (r.ok) loadFilesUpgraded(curPath === old || curPath.startsWith(old + "/") ? to + curPath.slice(old.length) : curPath);
  }

  /* ---------- liste / izgara cizimi ---------- */
  const modKey = (e) => e.ctrlKey || e.metaKey || e.shiftKey;

  function refreshSel() {
    for (const [full, o] of els) {
      const on = selected.has(full);
      o.el.classList.toggle("sel", on);
      o.chk.checked = on;
    }
    if (tb.selAll) {
      const rows = vItems.filter((it) => !it.root);
      tb.selAll.checked = rows.length > 0 && rows.every((it) => selected.has(it._full));
    }
    updateBatchBar();
  }

  /* Satir / kutucuk tiklamasi: Ctrl = ekle/cikar, Shift = aralik, duz tik = yalniz bu */
  function pick(e, it) {
    const full = it._full, ctrl = e.ctrlKey || e.metaKey;
    const idx = (f) => vItems.findIndex((x) => x._full === f);
    if (e.shiftKey && lastClicked != null && idx(lastClicked) >= 0) {
      const a = idx(lastClicked), b = idx(full), lo = Math.min(a, b), hi = Math.max(a, b);
      if (!ctrl) selected.clear();
      for (let i = lo; i <= hi; i++) if (!vItems[i].root) selected.add(vItems[i]._full);
    } else if (ctrl) {
      if (selected.has(full)) selected.delete(full); else selected.add(full);
      lastClicked = full;
    } else {
      selected.clear(); selected.add(full);
      lastClicked = full;
    }
    try { getSelection().removeAllRanges(); } catch { /* yok say */ }
    refreshSel();
  }

  function itemClick(e, it) {
    if (e.target.closest("button,a,input,.name,.f-tname")) return;
    pick(e, it);
  }

  function ctxMenu(e, it) {
    e.preventDefault();
    if (!selected.has(it._full)) { selected.clear(); selected.add(it._full); lastClicked = it._full; refreshSel(); }
    openMenu(e.clientX, e.clientY, it);
  }

  function itemCheck(it) {
    return h("input", {
      type: "checkbox",
      "aria-label": "Seç",
      disabled: !!it.root,
      onclick: (e) => e.stopPropagation(),
      onchange: (e) => {
        if (e.target.checked) selected.add(it._full); else selected.delete(it._full);
        lastClicked = it._full;
        refreshSel();
      },
    });
  }

  function menuBtn(it) {
    return h("button", { type: "button", class: "btn ghost f-menu-btn", "aria-label": "Menü", "aria-haspopup": "menu", onclick: (e) => {
      e.stopPropagation();
      const r = e.currentTarget.getBoundingClientRect();
      if (!selected.has(it._full)) { selected.clear(); selected.add(it._full); lastClicked = it._full; refreshSel(); }
      openMenu(r.left, r.bottom, it);
    } }, "⋯");
  }

  function dragAttrs(it, full) {
    return { "data-full": full, draggable: it.root ? null : "true", "data-dpath": it.dir ? full : null };
  }

  function row(it, isSearch) {
    const full = it._full, label = isSearch ? full : it.name;
    const chk = itemCheck(it);
    const acts = VIEW.mode === "compact" ? [menuBtn(it)]
      : itemActions(it).filter((a) => a.inline).map((a) => h("button", { type: "button", class: "btn ghost" + (a.danger ? " danger" : ""), onclick: () => a.run() }, a.label));
    const tr_ = h("tr", { class: "f-row", ...dragAttrs(it, full), onclick: (e) => itemClick(e, it), oncontextmenu: (e) => ctxMenu(e, it) },
      h("td", { style: "width:30px" }, chk),
      h("td", { class: "name", onclick: (e) => { if (modKey(e)) pick(e, it); else openItem(it); } },
        svgIcon(it.dir ? icoDir : icoFile), document.createTextNode(label)),
      h("td", { class: "r" }, it.dir ? "" : fmtBytes(it.size)),
      h("td", { class: "r" }, fmtDate(it.mtime)),
      h("td", { class: "acts" }, ...(it.root ? [] : acts)));
    els.set(full, { el: tr_, chk });
    return tr_;
  }

  function tile(it, isSearch) {
    const full = it._full, label = isSearch ? full : it.name, f = flags(it);
    const chk = itemCheck(it);
    const icon = () => svgIcon(it.dir ? icoDir : icoFile);
    const thumb = h("div", { class: "f-thumb" }, f.isImg && it.size <= MAX_THUMB
      ? h("img", { loading: "lazy", alt: "", src: "/api/files/view?path=" + encodeURIComponent(full), onerror: (e) => e.target.replaceWith(icon()) })
      : icon());
    const nm = h("div", { class: "f-tname ell", onclick: (e) => { if (modKey(e)) pick(e, it); else openItem(it); } }, document.createTextNode(label));
    nm.title = label;
    const el = h("div", { class: "f-tile", ...dragAttrs(it, full), onclick: (e) => itemClick(e, it), oncontextmenu: (e) => ctxMenu(e, it),
      ondblclick: (e) => { if (!e.target.closest("button,a,input,.f-tname")) openItem(it); } },
      chk, it.root ? null : menuBtn(it), thumb, nm, h("div", { class: "muted small f-tmeta" }, it.dir ? "" : fmtBytes(it.size)));
    els.set(full, { el, chk });
    return el;
  }

  function render(isSearch) {
    if (isSearch === undefined) isSearch = searchMode;
    ensureToolbar();
    vItems = visibleItems(curItems, isSearch);
    const vis = new Set(vItems.map((it) => it._full));
    for (const f of [...selected]) if (!vis.has(f)) selected.delete(f);   // gizlenen ogeler secimden duser
    els.clear();
    const grid = VIEW.mode === "grid";
    const table = $("#fDrop table"), g = $("#fGrid");
    table.style.display = grid ? "none" : "";
    table.classList.toggle("compact", VIEW.mode === "compact");
    g.hidden = !grid;
    const hasAny = curItems.some((it) => isSearch || !it.root);
    const empty = vItems.length ? null : !hasAny ? (isSearch ? "Eşleşen dosya yok." : "Bu klasör boş.") : "Süzgece uyan öğe yok.";
    if (grid) {
      g.replaceChildren(...(empty ? [h("p", { class: "muted" }, empty)] : vItems.map((it) => tile(it, isSearch))));
      $("#fBody").replaceChildren();
    } else {
      $("#fBody").replaceChildren(...(empty ? [h("tr", {}, h("td", { colspan: 5, class: "muted" }, empty))] : vItems.map((it) => row(it, isSearch))));
      g.replaceChildren();
    }
    syncToolbar();
    refreshSel();
  }

  /* ---------- sag tik / "..." menusu ---------- */
  let menuEl = null, menuOff = null;
  function closeMenu() {
    if (!menuEl) return;
    menuEl.remove(); menuEl = null;
    if (menuOff) { menuOff(); menuOff = null; }
  }
  function openMenu(x, y, it) {
    closeMenu();
    const acts = selected.size > 1 && selected.has(it._full) ? multiActions() : itemActions(it);
    const m = h("div", { class: "f-menu", role: "menu" },
      ...acts.map((a) => h("button", { type: "button", role: "menuitem", class: "f-mi" + (a.danger ? " danger" : ""), onclick: () => { closeMenu(); a.run(); } }, a.label)));
    m.style.left = x + "px"; m.style.top = y + "px";
    document.body.append(m);
    menuEl = m;
    const r = m.getBoundingClientRect();
    m.style.left = Math.max(4, Math.min(x, innerWidth - r.width - 4)) + "px";
    m.style.top = Math.max(4, Math.min(y, innerHeight - r.height - 4)) + "px";
    const btns = [...m.querySelectorAll("button")];
    const onDown = (e) => { if (!m.contains(e.target)) closeMenu(); };
    const onScroll = (e) => { if (!m.contains(e.target)) closeMenu(); };
    const onClose = () => closeMenu();
    const onKey = (e) => {
      const i = btns.indexOf(document.activeElement);
      let to = null;
      if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); closeMenu(); return; }
      if (e.key === "Tab") { closeMenu(); return; }
      if (e.key === "ArrowDown") to = btns[(i + 1) % btns.length];
      else if (e.key === "ArrowUp") to = btns[(i - 1 + btns.length) % btns.length];
      else if (e.key === "Home") to = btns[0];
      else if (e.key === "End") to = btns[btns.length - 1];
      if (to) { e.preventDefault(); e.stopImmediatePropagation(); to.focus(); }
    };
    document.addEventListener("mousedown", onDown, true);
    document.addEventListener("keydown", onKey, true);
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", onClose);
    window.addEventListener("blur", onClose);
    menuOff = () => {
      document.removeEventListener("mousedown", onDown, true);
      document.removeEventListener("keydown", onKey, true);
      window.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", onClose);
      window.removeEventListener("blur", onClose);
    };
    if (btns[0]) btns[0].focus();
  }

  /* ---------- klavye kisayollari (yalniz Dosyalar acikken) ---------- */
  function oneSelected() {
    if (selected.size !== 1) return null;
    const f = [...selected][0];
    return curItems.find((it) => it._full === f) || null;
  }
  document.addEventListener("keydown", (e) => {
    const v = $("#v-files");
    if (!v || v.hidden || menuEl || e.defaultPrevented || e.isComposing) return;
    const dlg = $("#dlg");
    if (dlg && dlg.open) return;
    const a = document.activeElement;
    if (a && a.matches && a.matches("input:not([type=checkbox]):not([type=radio]),textarea,select,[contenteditable]")) return;
    const k = e.key, mod = e.ctrlKey || e.metaKey;
    if (mod && !e.altKey && k.toLowerCase() === "a") {
      e.preventDefault();
      vItems.forEach((it) => { if (!it.root) selected.add(it._full); });
      refreshSel();
      return;
    }
    if (mod) return;
    if (k === "Escape") { if (selected.size) { selected.clear(); refreshSel(); } }
    else if (k === "Delete") { if (selected.size) { e.preventDefault(); batchDelete(); } }
    else if (k === "F2") { const it = oneSelected(); if (it) { e.preventDefault(); fRename(it._full, it.name); } }
    else if (k === "Enter") { const it = oneSelected(); if (it && !(a && a.closest && a.closest("button,a"))) { e.preventDefault(); openItem(it); } }
    else if (k === "Backspace" || (k === "ArrowUp" && e.altKey)) {
      e.preventDefault();
      if (searchMode || curPath) navTo(searchMode ? curPath : curPath.split("/").slice(0, -1).join("/"));
    }
  });

  /* Disk ekle: yol yazilmaz. Bagli olmayan diski panel baglar; bagli olani yalnizca listeye ekler. */
  const SAMBA_DROP = "Samba yeniden başlar; açık ağ bağlantıları kısa süre kopar.";
  const FORMAT_WARN = "Diskteki HER ŞEY kalıcı olarak silinir ve geri alınamaz. Panel yalnızca boş görünen diskleri sunar; ama VeraCrypt gibi iz bırakmayan şifreli diskler de boş görünür. Doğru disk olduğundan emin olun.";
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
      if (!c.usable && !c.format_id) { rows.push(h("div", { class: "row-gap wrap" }, h("span", { class: "grow" }, title), h("span", { class: "muted small" }, c.reason))); return; }
      const name = h("input", { type: "text", maxlength: "30", value: (c.label || "Disk").replace(/[^A-Za-z0-9_-]/g, "").slice(0, 30) || "Disk", "aria-label": "Disk adı" });
      const share = h("input", { type: "checkbox" }), own = h("input", { type: "checkbox" });
      if (c.format_id) {   // bos disk: once ext4 yapilir, sonra baglanir
        const id = [c.model, fmtBytes(c.size), c.device].filter(Boolean).join(" · ");
        rows.push(h("div", { class: "disk-add" },
          h("b", {}, id),
          h("p", { class: "muted small" }, "Boş disk. Kullanmak için ext4 olarak biçimlendirilmesi gerekir (Linux'un kendi dosya sistemi; diski Windows'a doğrudan takarsanız okunmaz)."),
          h("div", { class: "row-gap wrap" }, name, h("label", { class: "inline" }, share, " Samba'da paylaş"),
            btn("Biçimlendir ve bağla", "danger", () => disk({ op: "format", format_id: c.format_id, name: name.value.trim(), share: share.checked },
              "Disk biçimlendirilsin mi?", id + " — " + tr(FORMAT_WARN))))));
        return;
      }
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
    lastClicked = null;
    searchMode = false;   // klasor listesi geldi; arama sonuclari artik gecersiz
    const sInp = $("#fSearch"); if (sInp && sInp.value.trim().length >= 2) sInp.value = "";   // tek harf yazilirken silinmesin
    const parts = curPath ? curPath.split("/") : [];
    const disks = j.disks || [];
    const kinds = new Map(disks.filter((d) => d.name).map((d) => [d.name, d.kind]));
    const atDisk = kinds.has(parts[0]);
    renderDisks(disks, atDisk ? parts[0] : "");
    $("#crumbs").replaceChildren(
      h("a", { "data-dpath": "", onclick: () => { searchMode = false; loadFilesUpgraded(""); } }, atDisk ? "Dosyalar" : "downloads"),
      ...parts.flatMap((x, i) => [" / ", h("a", { "data-dpath": parts.slice(0, i + 1).join("/"), onclick: () => { searchMode = false; loadFilesUpgraded(parts.slice(0, i + 1).join("/")); } }, document.createTextNode(x))]),
    );
    $("#fMeta").textContent = (atDisk ? tr(DISK_KIND[kinds.get(parts[0])] || "Disk") + " · " : "") + `${fmtBytes(j.free)} ${tr("boş")} / ${fmtBytes(j.total)}`;
    curItems = (j.items || []).map((it) => ({ ...it, _full: (curPath ? curPath + "/" : "") + it.name }));
    render(false);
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
    refreshSel();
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
    try {
      if (await transfer(job.op, job.paths, curPath) && clip === job) clip = null;
    } finally {
      job.busy = false;
      renderClip();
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

  /* ---------- cakisma penceresi (yukleme, tasima, kopyalama icin ortak) ---------- */
  async function askConflict(names, { files }) {
    const shown = names.slice(0, 6);
    const v = await modal("Aynı adlı öğeler var", [
      h("p", {}, "Hedefte şu adlar zaten var:"),
      h("ul", { class: "f-conf" }, ...shown.map((n) => h("li", {}, document.createTextNode(n)))),
      names.length > 6 ? h("p", { class: "muted small" }, `+${names.length - 6} ${tr("daha")}`) : null,
      h("p", { class: "muted small" }, files
        ? "Aynı adlı klasörlerin içeriği birleştirilir; klasörün kendisinin üzerine yazılmaz."
        : "Klasörlerin üzerine yazılmaz; böyle bir çakışmada klasör atlanır."),
    ], [
      { label: "Vazgeç", value: "no" },
      { label: "Atla", value: "skip" },
      { label: "İkisini de tut", value: "rename" },
      { label: "Üzerine yaz", value: "overwrite", kind: "danger" },
    ]);
    return v === "skip" || v === "rename" || v === "overwrite" ? v : null;
  }

  /* Taşı / kopyala: once on_conflict=fail ile dener, cakisma varsa sorar. */
  async function transfer(op, paths, destDir) {
    if (!paths.length) return false;
    toast("İşleniyor...");
    const body = { op, paths, dest_dir: destDir, on_conflict: "fail" };
    let r = await postJson("/api/files/batch", body);
    if (!r.ok && Array.isArray(r.conflicts) && r.conflicts.length) {
      const ch = await askConflict(r.conflicts, { files: false });
      if (!ch) { toast("Vazgeçildi"); return false; }
      r = await postJson("/api/files/batch", { ...body, on_conflict: ch });
    }
    if (r.ok) {
      let m = `${r.count} ${tr(op === "move" ? "öğe taşındı" : "öğe kopyalandı")}`;
      if (r.skipped && r.skipped.length) m += ` · ${r.skipped.length} ${tr("öğe atlandı")}`;
      toast(m);
    } else toast(r.error || "Başarısız");
    selected.clear();
    await loadFilesUpgraded(curPath);
    return !!r.ok;
  }

  /* ---------- surukle-birak ---------- */
  let dragPaths = null;   // dragover'da dataTransfer okunamaz; kaynak yollar burada tutulur
  let markEl = null;
  const dragKind = (e) => {
    const t = e.dataTransfer ? [...e.dataTransfer.types] : [];
    if (t.includes(DND_TYPE)) return dragPaths ? "int" : null;
    return t.includes("Files") ? "ext" : null;   // dragend kacsa da (liste yenilendi) disaridan birakma calisir
  };
  const targetOf = (e) => (e.target && e.target.closest ? e.target.closest("[data-dpath]") : null);
  function unmark() {
    if (markEl) { markEl.classList.remove("drop-ok", "copy"); markEl = null; }
    const d = $("#fDrop"); if (d) d.classList.remove("drag");
  }
  function mark(el, copy) {
    if (markEl !== el) { unmark(); markEl = el; el.classList.add("drop-ok"); }
    el.classList.toggle("copy", !!copy);
  }
  /* Klasoru kendi icine / altina ya da ogelerin zaten bulundugu klasore birakmak gecersiz */
  function validDest(dest) {
    if (!dragPaths || !dragPaths.length) return false;
    const parent = (p) => p.split("/").slice(0, -1).join("/");
    if (dragPaths.every((p) => parent(p) === dest)) return false;
    return !dragPaths.some((p) => dest === p || dest.startsWith(p + "/"));
  }

  function setupDnd() {
    const sec = $("#v-files");
    if (!sec) return;
    const over = (e) => {
      const kind = dragKind(e);
      if (!kind) return;
      const t = targetOf(e);
      if (kind === "int") {
        if (!t || !validDest(t.dataset.dpath)) { unmark(); return; }   // preventDefault yok: birakilamaz
        const copy = e.ctrlKey || e.metaKey;
        e.preventDefault();
        e.dataTransfer.dropEffect = copy ? "copy" : "move";
        mark(t, copy);
      } else {
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
        if (t) mark(t, false);
        else { unmark(); $("#fDrop").classList.add("drag"); }
      }
    };
    sec.addEventListener("dragenter", over);
    sec.addEventListener("dragover", over);
    sec.addEventListener("dragleave", (e) => { if (!sec.contains(e.relatedTarget)) unmark(); });
    sec.addEventListener("dragstart", (e) => {
      const el = e.target && e.target.closest ? e.target.closest("[data-full][draggable=true]") : null;
      if (!el || !sec.contains(el)) return;
      const full = el.dataset.full;
      const paths = selected.has(full) ? [...selected] : [full];
      dragPaths = paths;
      e.dataTransfer.effectAllowed = "copyMove";
      e.dataTransfer.setData(DND_TYPE, JSON.stringify(paths));
      e.dataTransfer.setData("text/plain", paths.map((p) => p.split("/").pop()).join("\n"));
      if (paths.length > 1) {
        const g = h("div", { class: "f-ghost" }, `${paths.length} ${tr("öğe")}`);
        document.body.append(g);
        e.dataTransfer.setDragImage(g, 10, 10);
        setTimeout(() => g.remove(), 0);
      }
      paths.forEach((p) => { const o = els.get(p); if (o) o.el.classList.add("f-dragging"); });
    });
    sec.addEventListener("dragend", () => {
      dragPaths = null;
      unmark();
      els.forEach((o) => o.el.classList.remove("f-dragging"));
    });
    sec.addEventListener("drop", (e) => {
      const kind = dragKind(e);
      if (!kind) return;
      e.preventDefault();
      const t = targetOf(e), dest = t ? t.dataset.dpath : curPath;
      unmark();
      if (kind === "int") {
        if (!t || !validDest(dest)) return;
        transfer(e.ctrlKey || e.metaKey ? "copy" : "move", dragPaths.slice(), dest);
      } else {
        entriesFromDataTransfer(e.dataTransfer).then((en) => {   // dataTransfer senkron okunur, sonra beklenir
          if (!en.length) { toast("Yüklenecek dosya bulunamadı."); return; }
          uploadEntries(en, dest);
        });
      }
    });
  }

  /* Birakilan dosya ve klasorleri [{file, rel}] listesine cevirir (klasor agaci dolasilir). */
  function entriesFromDataTransfer(dt) {
    const roots = [], loose = [];
    const items = dt.items ? [...dt.items] : [];
    if (items.length && items[0].webkitGetAsEntry) {
      for (const it of items) {
        if (it.kind !== "file") continue;
        const en = it.webkitGetAsEntry();
        if (en) roots.push(en);
        else { const f = it.getAsFile(); if (f) loose.push(f); }
      }
    } else loose.push(...dt.files);
    const out = loose.map((file) => ({ file, rel: "" }));
    const LIMIT = 20000;
    const readAll = async (reader) => {
      const all = [];
      for (;;) {
        const batch = await new Promise((res, rej) => reader.readEntries(res, rej)).catch(() => []);
        if (!batch.length) break;
        all.push(...batch);
      }
      return all;
    };
    const walk = async (en, parentRel) => {
      if (out.length >= LIMIT) return;
      if (en.isFile) {
        const file = await new Promise((res) => en.file(res, () => res(null)));
        if (file) out.push({ file, rel: parentRel });
      } else if (en.isDirectory) {
        const rel = parentRel ? parentRel + "/" + en.name : en.name;
        for (const child of await readAll(en.createReader())) await walk(child, rel);
      }
    };
    return (async () => {
      for (const en of roots) await walk(en, "");
      return out;
    })();
  }

  /* ---------- yukleme kuyrugu ---------- */
  const uq = { items: [], pos: 0, n: 0, fin: 0, bytes: 0, doneBytes: 0, skipN: 0, errs: [], running: false, cancelled: false, xhr: null, cur: null, hideT: null, elTotal: null, elCur: null };

  function uniqueTop(name, taken) {
    let stem = name, ext = "";
    if (name.toLowerCase().endsWith(".tar.gz") && name.length > 7) { stem = name.slice(0, -7); ext = name.slice(-7); }
    else { const i = name.lastIndexOf("."); if (i > 0) { stem = name.slice(0, i); ext = name.slice(i); } }
    let n = 1;
    while (taken.has(`${stem} (${n})${ext}`)) n++;
    return `${stem} (${n})${ext}`;
  }

  function updateProgress() {
    if (uq.elTotal) uq.elTotal.value = uq.doneBytes + (uq.cur ? uq.cur.loaded : 0);
    if (uq.elCur && uq.cur) uq.elCur.value = uq.cur.loaded;
  }

  function renderQueue() {
    const box = $("#fQueue");
    if (!box) return;
    box.hidden = false;
    const cur = uq.cur;
    uq.elTotal = h("progress", { class: "f-q-total", max: String(uq.bytes || 1), value: String(uq.doneBytes) });
    uq.elCur = cur ? h("progress", { class: "f-q-cur", max: String(cur.file.size || 1), value: String(cur.loaded) }) : null;
    const title = uq.running ? "Yükleniyor" : uq.cancelled ? "Yükleme iptal edildi" : uq.errs.length ? "Yükleme bitti, bazı dosyalar yüklenemedi" : "Yükleme bitti";
    box.replaceChildren(
      h("div", { class: "f-q-head" },
        h("b", {}, title),
        h("span", { class: "muted small grow" }, `${uq.fin} / ${uq.n} ${tr("dosya")}`),
        uq.running
          ? h("button", { type: "button", class: "btn small danger", onpointerdown: cancelUpload, onclick: cancelUpload }, "İptal")
          : h("button", { type: "button", class: "btn small ghost", onclick: () => { box.hidden = true; } }, "Kapat")),
      uq.elTotal,
      cur ? h("div", { class: "f-q-row" }, h("span", { class: "ell" }, document.createTextNode(cur.rel ? cur.rel + "/" + cur.file.name : cur.file.name)), uq.elCur) : null,
      uq.skipN ? h("div", { class: "muted small" }, `${uq.skipN} ${tr("öğe atlandı")}`) : null,
      ...uq.errs.slice(0, 20).map((x) => h("div", { class: "f-q-err small" }, document.createTextNode(`${x.name}: ${tr(x.msg)}`))),
      uq.errs.length > 20 ? h("div", { class: "muted small" }, `+${uq.errs.length - 20} ${tr("daha")}`) : null);
    updateProgress();
  }

  function cancelUpload() {
    uq.cancelled = true;
    if (uq.cur) uq.cur.st = "cancel";
    if (uq.xhr) uq.xhr.abort();
  }

  function sendOne(it) {
    return new Promise((res) => {
      const x = new XMLHttpRequest(), fd = new FormData();
      uq.xhr = x;
      fd.append("file", it.file, it.file.name);
      let url = "/api/files/upload?path=" + encodeURIComponent(it.dest) + "&on_conflict=" + it.mode;
      if (it.rel) url += "&rel=" + encodeURIComponent(it.rel);
      x.open("POST", url);
      x.upload.onprogress = (e) => { it.loaded = e.loaded; updateProgress(); };
      x.onloadend = () => {
        uq.xhr = null;
        let j = {};
        try { j = JSON.parse(x.responseText); } catch { /* yok say */ }
        if (it.st === "cancel") { /* kullanici iptal etti */ }
        else if (x.status === 200) {
          it.st = "done";
          uq.fin++; uq.doneBytes += it.file.size;
          if (j.skipped && j.skipped.length) uq.skipN++;
        } else {
          it.st = "err";
          uq.fin++; uq.doneBytes += it.file.size;
          uq.errs.push({ name: it.rel ? it.rel + "/" + it.file.name : it.file.name, msg: j.error || "Yüklenemedi" });
        }
        res();
      };
      x.send(fd);
    });
  }

  async function runQueue() {
    uq.running = true;
    try {
      while (!uq.cancelled && uq.pos < uq.items.length) {
        const it = uq.items[uq.pos++];
        it.st = "up"; uq.cur = it;
        renderQueue();
        await sendOne(it);
        uq.cur = null;
      }
    } finally {
      uq.running = false; uq.cur = null;
    }
    uq.items = []; uq.pos = 0;   // bellegi birak
    renderQueue();
    toast(uq.cancelled ? "Yükleme iptal edildi" : uq.errs.length ? "Bazı dosyalar yüklenemedi" : "Yükleme bitti");
    if (!uq.cancelled && !uq.errs.length) uq.hideT = setTimeout(() => { const b = $("#fQueue"); if (b && !uq.running) b.hidden = true; }, 4000);
    loadFilesUpgraded(curPath);
  }

  async function uploadEntries(entries, destDir) {
    entries = (entries || []).filter((e) => e && e.file);
    if (!entries.length) return;
    let existing;
    if (destDir === curPath && !searchMode) existing = new Set(curItems.map((i) => i.name));
    else {
      const j = await getJson("/api/files?path=" + encodeURIComponent(destDir));
      existing = new Set(((j && j.items) || []).map((i) => i.name));
    }
    const topOf = (e) => (e.rel ? e.rel.split("/")[0] : e.file.name);
    const conflicts = [...new Set(entries.map(topOf).filter((n) => existing.has(n)))];
    let mode = "rename";   // cakisma yoksa bile arada olusan ayni ada karsi hicbir seyin uzerine yazilmaz
    let list = entries, skippedN = 0;
    if (conflicts.length) {
      const ch = await askConflict(conflicts, { files: true });
      if (!ch) return;
      mode = ch;
      if (mode === "skip") {
        list = entries.filter((e) => !conflicts.includes(topOf(e)));
        skippedN = entries.length - list.length;
      } else if (mode === "rename") {
        const taken = new Set(existing), map = new Map();
        for (const e of entries) {
          const top = e.rel ? e.rel.split("/")[0] : null;
          if (!top || !existing.has(top)) continue;
          if (!map.has(top)) { const nn = uniqueTop(top, taken); taken.add(nn); map.set(top, nn); }
        }
        list = entries.map((e) => (e.rel && map.has(e.rel.split("/")[0]) ? { file: e.file, rel: map.get(e.rel.split("/")[0]) + e.rel.slice(e.rel.split("/")[0].length) } : e));
      }
    }
    if (!list.length) { toast(`${skippedN} ${tr("öğe atlandı")}`); return; }
    clearTimeout(uq.hideT);
    if (!uq.running) Object.assign(uq, { items: [], pos: 0, n: 0, fin: 0, bytes: 0, doneBytes: 0, skipN: 0, errs: [], cancelled: false });
    for (const e of list) {
      uq.items.push({ file: e.file, rel: e.rel, dest: destDir, mode, st: "wait", loaded: 0 });
      uq.n++; uq.bytes += e.file.size;
    }
    uq.skipN += skippedN;
    renderQueue();
    if (!uq.running) runQueue();
  }

  if ($("#fUpload")) $("#fUpload").onchange = (e) => {
    const files = [...e.target.files];
    e.target.value = "";
    uploadEntries(files.map((file) => ({ file, rel: "" })), curPath);
  };
  if ($("#fUploadDir")) $("#fUploadDir").onchange = (e) => {
    const files = [...e.target.files];
    e.target.value = "";
    uploadEntries(files.map((file) => ({ file, rel: (file.webkitRelativePath || "").split("/").slice(0, -1).join("/") })), curPath);
  };
  setupDnd();

  // app.js yardimcilarinin guncel listeyi yenilemesi icin bagla
  window.loadFiles = loadFilesUpgraded;
  PAGES.files = () => loadFilesUpgraded(curPath);
})();
