"use strict";
/* Sayfalardaki kartlari basligindan surukleyip siralama (servis kartlarinin sirasi app.js icinde), kart gizleme ve sekmeyi sifirlama.
   Gizleme ve sifirlama dugmeleri yalnizca "Kartlari duzenle" acikken gorunur (yanlislikla basilmasin).
   Kap: [data-reorder="sayfa"], kartlar: [data-ord="anahtar"]. Sira ve gizlenenler sunucuda saklanir (tum cihazlarda ayni).
   Servis kartlari: [data-cards="services"], anahtar data-name. */

(() => {
  let orders = null, hidden = {}, loading = null, dragging = null, over = null;
  const HANDLE = "h3, .sect-head, .svc-top";
  const itemOf = (el) => (el && el.closest ? el.closest("[data-reorder] > [data-ord]") : null);

  function load() {
    if (orders) return Promise.resolve();
    loading = loading || getJson("/api/cardorder").then((j) => { if (j) { orders = j.orders || {}; hidden = j.hidden || {}; } loading = null; });
    return loading;
  }

  /* Surukleme sirasinda sayfa yeniden cizildiyse (kart DOM'dan koptu) surukleme bitmis sayilir. */
  const active = () => { if (dragging && !dragging.isConnected) dragging = null; return !!dragging; };

  /* ---------- gizleme ve sifirlama ---------- */
  const pageOf = (box) => box.dataset.reorder || box.dataset.cards;
  const keyOf = (el) => el.dataset.ord || el.dataset.name;
  const seen = new WeakSet(), defaults = {};
  const VIEW_PAGES = { overview: ["stats", "overview"], services: ["services", "svcextra"], apps: ["apps", "customapps", "incoming"] };   // digerlerinde sayfa adi = sekme adi
  const pagesOf = (view) => VIEW_PAGES[view] || [view];
  const boxOf = (page) => document.querySelector(`[data-reorder="${page}"], [data-cards="${page}"]`);
  const hasOrder = (page) => (page === "services" ? svcOrder && svcOrder.length : orders && orders[page] && orders[page].length) > 0;

  /* Gizlenenler DOM'da kalir (sira ve suzgecler bozulmasin), yalnizca gorunmez. */
  function paint(box) {
    const off = hidden[pageOf(box)] || [];
    for (const el of box.children) {
      el.classList.toggle("card-off", off.includes(keyOf(el)));
      if (el.classList.contains("stat") && !el.querySelector(":scope > .card-x")) el.append(hideButton(el));
    }
    const sec = box.closest("section.view");
    if (sec) headButtons(sec);
  }

  const hideOff = (box) => load().then(() => paint(box));

  function hideButton(card) {
    const item = card.closest("[data-reorder] > [data-ord], [data-cards] > [data-name]");
    if (!item) return null;
    const label = T("Bu kartı gizle", "Hide this card");
    const btn = h("button", { type: "button", class: "card-x", title: label, "aria-label": label }, "×");
    for (const ev of ["pointerdown", "mousedown", "keydown"]) btn.addEventListener(ev, (e) => e.stopPropagation());
    btn.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); hideCard(item); });
    return btn;
  }

  async function save(page, body) {
    const r = await postJson("/api/cardorder", { page, ...body });
    if (!r.ok) toast(r.error || "Sıra kaydedilemedi");
    return r.ok;
  }
  async function setHidden(page, keys) {
    if (!(await save(page, { hidden: keys }))) return false;
    hidden = { ...hidden, [page]: keys };
    const box = boxOf(page); if (box) paint(box);
    if (typeof drawCharts === "function") drawCharts();   // geri gelen grafik cizilsin
    return true;
  }
  async function hideCard(item) {
    const page = pageOf(item.parentElement), key = keyOf(item);
    if (await setHidden(page, [...(hidden[page] || []).filter((k) => k !== key), key].slice(-200)))
      toast(T("Kart gizlendi. Geri getirmek için yukarıdaki 'Gizlenenler ve sıra' düğmesini kullanın.", "Card hidden. To bring it back use 'Hidden cards and order' at the top."));
  }

  /* Duzenleme modu: govdedeki sinif carpilari gosterir; sekme degisince kapanir (app.js route). */
  let editing = false;
  function edit(on) {
    if (editing === on) return;
    editing = on;
    document.body.classList.toggle("cards-edit", on);
    document.querySelectorAll("section.view").forEach((sec) => { if (sec.querySelector(".cards-edit-btn")) headButtons(sec); });
  }

  function headButtons(sec) {
    const view = sec.id.slice(2), pages = pagesOf(view), head = sec.querySelector(".head");
    let btn = head.querySelector(".cards-reset"), mode = head.querySelector(".cards-edit-btn");
    if (!btn) {
      btn = h("button", { type: "button", class: "btn ghost small cards-reset", onclick: () => resetDialog(view) });
      mode = h("button", { type: "button", class: "btn small cards-edit-btn", onclick: () => edit(!editing) });
      (head.querySelector(".btn") || { before: (...b) => head.append(...b) }).before(btn, mode);
    }
    const n = pages.reduce((s, p) => s + (hidden[p] || []).length, 0);
    const count = n ? " " + T(`(${n} gizli)`, `(${n} hidden)`) : "";
    btn.hidden = !editing || (!n && !pages.some(hasOrder));
    btn.textContent = T("Gizlenenler ve sıra", "Hidden cards and order") + count;
    mode.textContent = editing ? T("Bitti", "Done") : T("Kartları düzenle", "Edit cards") + count;
    mode.classList.toggle("primary", editing); mode.classList.toggle("ghost", !editing);
    mode.setAttribute("aria-pressed", String(editing));
  }

  const titleOf = (el) => { const t = el.querySelector("h3, .svc-top b, .k"); return t ? (t.firstChild || t).textContent.trim() : keyOf(el); };
  async function resetDialog(view) {
    const pages = pagesOf(view), rows = [];
    for (const page of pages) for (const key of hidden[page] || []) {
      const el = [...(boxOf(page) || { children: [] }).children].find((x) => keyOf(x) === key);
      const line = h("div", { class: "check" }, h("b", {}, document.createTextNode(el ? titleOf(el) : key)),
        h("button", { type: "button", class: "btn small", onclick: async () => { if (await setHidden(page, (hidden[page] || []).filter((k) => k !== key))) line.remove(); } }, T("Geri getir", "Bring back")));
      rows.push(line);
    }
    const r = await modal(T("Bu sekmenin kartları", "Cards on this tab"), [
      rows.length ? h("p", { class: "muted small" }, T("Gizlediğiniz kartlar:", "Cards you have hidden:")) : null, ...rows,
      h("p", { class: "muted small" }, T("'Sekmeyi sıfırla' gizlenen bütün kartları geri getirir ve kartları ilk sırasına dizer. Diğer sekmeler değişmez.", "'Reset tab' brings back every hidden card and restores the original order. Other tabs are not affected."))].filter(Boolean),
    [{ label: T("Kapat", "Close"), value: "no" }, { label: T("Sekmeyi sıfırla", "Reset tab"), value: "ok", kind: "primary" }]);
    if (r !== "ok") return;
    for (const page of pages) {
      if (hasOrder(page)) {
        if (page === "services") {
          const s = await postJson("/api/svcorder", { order: [] }); if (!s.ok) { toast(s.error || "Sıra kaydedilemedi"); return; }
          svcOrder = [];
        } else {
          if (!(await save(page, { order: [] }))) return;
          orders = { ...orders, [page]: [] };
          const box = boxOf(page); if (box && defaults[page]) arrange(box, defaults[page]);
        }
      }
      if ((hidden[page] || []).length && !(await setHidden(page, []))) return;
      const box = boxOf(page); if (box) paint(box);
    }
    if (view === "services") loadServices();
    toast(T("Kartlar sıfırlandı", "Cards reset"));
  }

  /* Kayitli siraya dizer; kayitta olmayan kart (yeni gelen) kendi sirasiyla sona kalir. */
  async function apply(box) {
    if (!box) return;
    await load();
    const page = pageOf(box);
    if (box.dataset.reorder && !seen.has(box)) { seen.add(box); defaults[page] = [...box.children].map(keyOf); }   // ilk cizim: varsayilan sira
    paint(box);
    const saved = orders && orders[page];
    if (!saved || !saved.length || active()) return;
    arrange(box, saved);
  }

  function arrange(box, saved) {
    const rank = (el) => { const i = saved.indexOf(keyOf(el)); return i < 0 ? 1e6 : i; };
    const now = [...box.children], want = [...now].sort((a, b) => rank(a) - rank(b));
    if (want.some((el, i) => el !== now[i])) box.append(...want);   // sira ayniysa DOM'a dokunma (animasyon tekrarlanmasin)
  }

  /* Zamanlayiciyla yenilenen kap: ayni anahtarli kart yerinde degisir, ayni dugum hic oynatilmaz (icindeki form bozulmasin). */
  function sync(box, nodes) {
    const old = new Map([...box.children].map((el) => [el.dataset.ord, el]));
    for (const n of nodes) {
      const o = old.get(n.dataset.ord); old.delete(n.dataset.ord);
      if (!o) box.append(n); else if (o !== n) o.replaceWith(n);
    }
    old.forEach((el) => el.remove());
    seen.add(box); defaults[pageOf(box)] = nodes.map(keyOf);
    return apply(box);
  }

  /* O an sayfada olmayan kartlar (yuklenmemis, kosullu) kayitli sirada onceki komsusunun arkasinda kalir. */
  function merge(saved, now) {
    const out = [...now];
    saved.forEach((k, i) => { if (!out.includes(k)) out.splice(i ? out.indexOf(saved[i - 1]) + 1 : 0, 0, k); });
    return out.slice(0, 200);   // sunucudaki sinir
  }

  /* Yalnizca baslik (istatistik kutusunda tamami) tutulunca suruklenebilir: tablo, gunluk ve grafiklerde secim/tiklama bozulmaz. */
  const disarm = () => document.querySelectorAll("[data-reorder] > [draggable=true]").forEach((el) => { if (el !== dragging) el.removeAttribute("draggable"); });
  document.addEventListener("pointerdown", (e) => {
    const item = itemOf(e.target);
    if (!item || e.button !== 0 || e.target.closest("button, a, input, select, textarea, canvas, label")) return;
    if (item.classList.contains("stat") || e.target.closest(HANDLE)) item.draggable = true;
  });
  document.addEventListener("pointerup", disarm);
  document.addEventListener("dragstart", (e) => {
    const item = itemOf(e.target);
    if (!item || item !== e.target) return;
    dragging = item; over = null; item.classList.add("dragging");
    item.style.animation = "none";   // yeri degisince giris animasyonu bastan oynamasin
    e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", item.dataset.ord);
  });
  document.addEventListener("dragover", (e) => {
    if (!active()) return;
    const box = dragging.parentElement;
    if (!box.contains(e.target)) return;
    e.preventDefault();
    const t = itemOf(e.target);
    if (t === over) return;   // farkli boyutlu kartlarda ileri geri titremesin
    over = t;
    if (!t || t === dragging || t.parentElement !== box) return;
    const after = dragging.compareDocumentPosition(t) & Node.DOCUMENT_POSITION_FOLLOWING;
    box.insertBefore(dragging, after ? t.nextSibling : t);
  });
  document.addEventListener("drop", (e) => { if (dragging) e.preventDefault(); });
  document.addEventListener("dragend", async () => {
    if (!active()) return;
    const box = dragging.parentElement, page = box && box.dataset.reorder;
    dragging.classList.remove("dragging"); dragging = null; disarm();
    if (!page) return;
    const order = merge((orders && orders[page]) || [], [...box.children].map((el) => el.dataset.ord).filter(Boolean));
    orders = { ...(orders || {}), [page]: order };
    if (typeof drawCharts === "function") drawCharts();
    paint(box);   // basliktaki dugmeler guncellensin
    const r = await postJson("/api/cardorder", { page, order });
    toast(r.ok ? "Sıra kaydedildi" : r.error || "Sıra kaydedilemedi");
  });

  window.cardOrder = { apply, edit, hideOff, hideButton, sync, merge, busy: active };
})();
