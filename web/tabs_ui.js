"use strict";
/* Sayfa ustundeki sekmeler (Ayarlar, Sistem, Yedekler). Kartlar data-tab ile isaretlidir; secilen sekmeninkiler gorunur.
   Kartlar DOM'dan cikmaz: kart siralamasi ve arka plan yenilemesi sekmelerden etkilenmez. */

/* Istenenlerden ilk gecerli sekme, yoksa ilk sekme (DOM'suz; tests/test_tabs_ui.py) */
const tabPick = (ids, ...wanted) => wanted.find((id) => ids.includes(id)) || ids[0] || null;

/* ---------- DOM ---------- */
/* Baska sayfadan belirli bir sekmeyi acmak icin: once bu, sonra location.hash */
const openTab = (page, id) => store.set("hl_tab_" + page, id);

/* boxes: kartlarin durdugu kap(lar). Kap icerigi yenilenince apply() cagrilir. */
function pageTabs(page, label, tabs, boxes) {
  let cur = null;
  const btns = tabs.map((t) => h("button", { type: "button", class: "ptab", id: `tab-${page}-${t.id}`, role: "tab", onclick: () => { openTab(page, t.id); pick(t.id); } }, iconSvg(t.icon), h("span", {}, t.title)));
  const bar = h("div", { class: "ptabs", role: "tablist", "aria-label": label, onkeydown: (e) => {
    const i = btns.indexOf(document.activeElement), n = btns.length, to = { ArrowRight: (i + 1) % n, ArrowLeft: (i + n - 1) % n, Home: 0, End: n - 1 }[e.key];
    if (i < 0 || to === undefined) return;
    e.preventDefault(); btns[to].click(); btns[to].focus();
  } }, ...btns);
  function apply() {
    for (const box of boxes) {
      let shown = 0;
      for (const el of box.children) { el.hidden = !!el.dataset.tab && el.dataset.tab !== cur; if (!el.hidden) shown++; }
      box.classList.toggle("one", shown === 1);
      box.setAttribute("role", "tabpanel"); box.setAttribute("aria-labelledby", `tab-${page}-${cur}`);
    }
  }
  function pick(id) {
    cur = tabPick(tabs.map((t) => t.id), id, store.get("hl_tab_" + page));
    tabs.forEach((t, i) => {
      const on = t.id === cur;
      btns[i].setAttribute("aria-selected", on ? "true" : "false"); btns[i].tabIndex = on ? 0 : -1;
      if (on && bar.scrollWidth > bar.clientWidth) bar.scrollLeft = btns[i].offsetLeft - (bar.clientWidth - btns[i].offsetWidth) / 2;   // telefonda secili sekme gorunsun
    });
    apply();
  }
  return { bar, pick, apply };
}
