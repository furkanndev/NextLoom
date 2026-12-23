// NextLoom - herkese acik durum sayfasi. Oturum gerektirmez; /api/status-page'i dakikada bir okur.
(function () {
  "use strict";
  const EN = !/^tr\b/i.test(navigator.language || "tr");
  const T = EN ? {
    up: "Running", down: "Down", unknown: "No data yet", maintenance: "Maintenance",
    allUp: "All systems running", someDown: (n) => n + " item(s) down", none: "Nothing to show yet",
    off: "This status page is turned off.", fail: "Status could not be loaded.", updated: "Updated ",
    d1: "24 h", d7: "7 days", title: "Status",
  } : {
    up: "Çalışıyor", down: "Kapalı", unknown: "Henüz veri yok", maintenance: "Bakımda",
    allUp: "Tüm sistemler çalışıyor", someDown: (n) => n + " öğe kapalı", none: "Henüz gösterilecek öğe yok",
    off: "Bu durum sayfası kapalı.", fail: "Durum yüklenemedi.", updated: "Güncellendi: ",
    d1: "24 sa", d7: "7 gün", title: "Durum",
  };
  if (EN) document.documentElement.lang = "en";
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const pct = (v) => v == null ? "–" : (v >= 99.995 ? "100" : v.toFixed(2)) + "%";

  function setOverall(cls, text) { const o = $("spOverall"); o.className = "sp-overall " + cls; o.textContent = text; }

  function render(d) {
    const title = d.title && d.title !== "Durum" ? d.title : T.title;
    $("spTitle").textContent = title;
    document.title = title;
    const list = $("spList");
    list.replaceChildren();
    if (!d.items.length) setOverall("unknown", T.none);
    else if (d.down) setOverall("down", T.someDown(d.down));
    else setOverall("up", T.allUp);
    for (const it of d.items) {
      const li = el("li", "sp-item " + it.state);
      li.append(el("span", "sp-dot"), el("span", "sp-name", it.name), el("span", "sp-state", T[it.state] || it.state));
      const up = el("span", "sp-up");
      up.append(el("span", null, T.d1 + " " + pct(it.up24)), el("span", null, T.d7 + " " + pct(it.up7)));
      li.append(up);
      list.append(li);
    }
    $("spUpdated").textContent = T.updated + new Date(d.updated * 1000).toLocaleTimeString(EN ? "en" : "tr", { hour: "2-digit", minute: "2-digit" });
  }

  async function load() {
    try {
      const r = await fetch("/api/status-page", { cache: "no-store" });
      if (r.status === 404) { $("spList").replaceChildren(); setOverall("unknown", T.off); return; }
      if (!r.ok) throw new Error(r.status);
      render(await r.json());
    } catch (e) {
      setOverall("unknown", T.fail);
    }
  }
  load();
  setInterval(load, 60000);
})();
