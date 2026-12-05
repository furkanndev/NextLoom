"use strict";
/* Genel Bakis, Calisma Durumu, Ag, Sistem ve Sunucular kartlarini basligindan surukleyip siralama.
   Kap: [data-reorder="sayfa"], kartlar: [data-ord="anahtar"]. Sira sunucuda saklanir (tum cihazlarda ayni). */

(() => {
  let orders = null, loading = null, dragging = null, over = null;
  const HANDLE = "h3, .sect-head, .svc-top";
  const itemOf = (el) => (el && el.closest ? el.closest("[data-reorder] > [data-ord]") : null);

  function load() {
    if (orders) return Promise.resolve();
    loading = loading || getJson("/api/cardorder").then((j) => { if (j) orders = j.orders || {}; loading = null; });
    return loading;
  }

  /* Surukleme sirasinda sayfa yeniden cizildiyse (kart DOM'dan koptu) surukleme bitmis sayilir. */
  const active = () => { if (dragging && !dragging.isConnected) dragging = null; return !!dragging; };

  /* Kayitli siraya dizer; kayitta olmayan kart (yeni gelen) kendi sirasiyla sona kalir. */
  async function apply(box) {
    if (!box) return;
    await load();
    const saved = orders && orders[box.dataset.reorder];
    if (!saved || active()) return;
    const rank = (el) => { const i = saved.indexOf(el.dataset.ord); return i < 0 ? 1e6 : i; };
    const now = [...box.children], want = [...now].sort((a, b) => rank(a) - rank(b));
    if (want.some((el, i) => el !== now[i])) box.append(...want);   // sira ayniysa DOM'a dokunma (animasyon tekrarlanmasin)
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
    const order = [...box.children].map((el) => el.dataset.ord).filter(Boolean);
    orders = { ...(orders || {}), [page]: order };
    if (typeof drawCharts === "function") drawCharts();
    const r = await postJson("/api/cardorder", { page, order });
    toast(r.ok ? "Sıra kaydedildi" : r.error || "Sıra kaydedilemedi");
  });

  window.cardOrder = { apply, busy: active };
})();
