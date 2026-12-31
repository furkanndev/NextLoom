"use strict";
/* Dosyalar > Sunucu klasörleri: panelin kullanıcısının ev klasörünü SALT OKUNUR gezme (server/srvbrowse.py).
   Silme, düzenleme, yükleme yok; parola/anahtar, panel ayarları ve yedekler gösterilmez. */
(function () {
  const T = (a, en) => (LANG === "en" ? en : a);   // help3.js'teki T bu dosyadan sonra yuklenir
  const filesPage = PAGES.files;
  const IMG = new Set(["png", "jpg", "jpeg", "gif", "webp", "bmp"]);
  const S = { mode: "files", path: "" };

  const q = (p) => encodeURIComponent(p);
  const join = (a, b) => (a ? a + "/" + b : b);

  function tabs() {
    const box = $("#fTabs");
    box.replaceChildren(seg([["files", T("Dosyalar", "Files")], ["srv", T("Sunucu klasörleri (salt okunur)", "Server folders (read-only)")]], S.mode, (v) => { S.mode = v; apply(); }));
  }

  function apply() {
    $("#v-files").classList.toggle("srv-mode", S.mode === "srv");
    $("#srvBox").hidden = S.mode !== "srv";
    if (S.mode === "srv") load(S.path); else filesPage();
  }

  async function preview(full, it) {
    const ext = (it.name.split(".").pop() || "").toLowerCase();
    const dl = h("a", { class: "btn", href: "/api/srv/file?dl=1&path=" + q(full), download: "" }, T("İndir", "Download"));
    if (IMG.has(ext)) {
      await modal(it.name, [h("img", { src: "/api/srv/file?path=" + q(full), alt: it.name, class: "f-prev-img" })], [{ label: T("Kapat", "Close"), value: "x" }]);
      return;
    }
    const r = await fetch("/api/srv/text?path=" + q(full), { credentials: "same-origin" });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) {
      if (r.status === 415) {
        await modal(it.name, [h("p", { class: "muted" }, T("Bu dosya tarayıcıda gösterilemiyor.", "This file cannot be shown in the browser.")), h("div", { class: "acts" }, dl)], [{ label: T("Kapat", "Close"), value: "x" }]);
      } else toast(j.error || T("Açılamadı", "Could not open"));
      return;
    }
    const info = [fmtBytes(j.size), j.truncated ? T("ilk 1 MB gösteriliyor", "showing the first 1 MB") : "",
      j.masked ? j.masked + T(" satırda parola/anahtar değeri gizlendi", " line(s) had password/key values hidden") : ""].filter(Boolean).join(" · ");
    await modal(it.name, [h("p", { class: "muted small" }, info), h("pre", { class: "code srv-text" }, j.content || ""), h("div", { class: "acts" }, dl)],
      [{ label: T("Kapat", "Close"), value: "x" }]);
  }

  async function load(path) {
    const box = $("#srvBox");
    const j = await getJson("/api/srv/list?path=" + q(path));
    if (!j) { if (path) { S.path = ""; load(""); } return; }
    S.path = j.path;
    const parts = j.path ? j.path.split("/") : [];
    const crumbs = h("div", { class: "crumbs", id: "srvCrumbs" },
      h("a", { onclick: () => load("") }, T("Sunucu", "Server")),
      ...parts.flatMap((x, i) => [" / ", h("a", { onclick: () => load(parts.slice(0, i + 1).join("/")) }, document.createTextNode(x))]));
    const rows = j.items.map((it) => {
      const full = join(j.path, it.name);
      return h("tr", { class: "f-row" },
        h("td", { class: "name", onclick: () => (it.dir ? load(full) : preview(full, it)) }, svgIcon(it.dir ? icoDir : icoFile), document.createTextNode(it.name),
          it.link ? h("small", { class: "muted" }, " " + T("(bağlantı)", "(link)")) : null),
        h("td", { class: "r" }, it.dir ? "" : fmtBytes(it.size)),
        h("td", { class: "r" }, fmtTime(it.mtime)));
    });
    const note = h("p", { class: "muted small srv-note" },
      T("Salt okunur: buradan hiçbir şey silinmez, değiştirilmez ya da yüklenmez. ", "Read-only: nothing here can be deleted, changed or uploaded. ") +
      (j.hidden ? j.hidden + T(" öğe gizli (nokta ile başlayanlar, parola/anahtar dosyaları, panel ayarları ve yedekler). ", " items are hidden (dot files, password/key files, panel settings and backups). ") : "") +
      (j.truncated ? T("Çok sayıda öğe var, ilk bölümü gösteriliyor.", "There are many items; only the first part is shown.") : ""));
    box.replaceChildren(
      h("p", { class: "muted small" }, T("Bulunduğunuz yer: ", "You are at: ") + (j.root || "") + (j.path ? "/" + j.path : "")),
      crumbs, note,
      h("div", { class: "card files" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, T("Ad", "Name")), h("th", { class: "r" }, T("Boyut", "Size")), h("th", { class: "r" }, T("Değişme", "Modified")))),
        h("tbody", {}, ...(rows.length ? rows : [h("tr", {}, h("td", { colspan: 3, class: "muted" }, T("Bu klasörde gösterilecek bir şey yok.", "Nothing to show in this folder.")))])))));
  }

  PAGES.files = async () => {
    tabs();
    if (S.mode === "srv") { apply(); return; }
    $("#v-files").classList.remove("srv-mode"); $("#srvBox").hidden = true;
    return filesPage();
  };
})();
