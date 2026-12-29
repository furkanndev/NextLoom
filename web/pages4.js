"use strict";
/* Gorev Yoneticisi ve Kara Kutu Gecmisi */

(() => {
  const lsGet = (k, d) => { try { const v = localStorage.getItem(k); return v !== null ? v : d; } catch { return d; } };
  const lsSet = (k, v) => { try { localStorage.setItem(k, String(v)); } catch {} };

  let tab = "live";
  let query = "";
  let groupMode = lsGet("hl_tasks_group", "group");
  let showKthreads = lsGet("hl_tasks_kthread", "0") === "1";
  let sortCol = lsGet("hl_tasks_sort", "cpu");
  let sortDir = lsGet("hl_tasks_dir", "desc");
  let collapsed = new Set();
  let expandEventStart = null;
  let lastData = null;
  let historyDay = new Date().toISOString().slice(0, 10);

  const KIND_META = {
    cpu: { label: "İşlemci", cls: "warn" },
    io: { label: "Disk", cls: "warn" },
    mem: { label: "Bellek", cls: "bad" },
    temp: { label: "Sıcaklık", cls: "bad" },
    oom: { label: "OOM", cls: "bad" },
  };

  function fmtDur(sec) {
    if (sec == null) return "-";
    if (sec < 60) return `${sec} sn`;
    const m = Math.round(sec / 60);
    if (m < 60) return `${m} dk`;
    const h = Math.floor(m / 60), rm = m % 60;
    return rm ? `${h} sa ${rm} dk` : `${h} sa`;
  }

  function fmtTime(ts) {
    if (!ts) return "-";
    return new Date(ts * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function fmtRate(bps) {
    if (bps == null) return "bilinmiyor";
    const per = LANG === "en" ? "/s" : "/sn";
    if (bps < 1024) return `${bps} B${per}`;
    return `${fmtBytes(bps)}${per}`;
  }

  function sortProcs(list) {
    const dir = sortDir === "asc" ? 1 : -1;
    return [...list].sort((a, b) => {
      let va = a[sortCol], vb = b[sortCol];
      if (typeof va === "string" || typeof vb === "string") {
        return String(va || "").localeCompare(String(vb || "")) * dir;
      }
      return ((va || 0) - (vb || 0)) * dir;
    });
  }

  function toggleSort(col) {
    if (sortCol === col) sortDir = sortDir === "desc" ? "asc" : "desc";
    else { sortCol = col; sortDir = col === "name" || col === "user" ? "asc" : "desc"; }
    lsSet("hl_tasks_sort", sortCol);
    lsSet("hl_tasks_dir", sortDir);
    if (lastData) renderLive(lastData.procs, lastData.groups);
  }

  function thBtn(col, label) {
    const arrow = sortCol === col ? (sortDir === "desc" ? " ↓" : " ↑") : "";
    return h("th", { class: "tk-sort", onclick: () => toggleSort(col) }, label + arrow);
  }

  async function openDetail(p) {
    const d = await getJson(`/api/procs/${p.pid}`);
    if (!d) { toast("İşlem detayı alınamadı."); return; }
    const portsTxt = d.ports === null ? "yetki yok" : (d.ports.length ? d.ports.join(", ") : "yok");
    const dockerWarn = d.kind === "docker"
      ? h("div", { class: "callout warn" },
          h("b", {}, "Docker konteyneri"),
          h("span", {}, "Bu işlem bir Docker konteynerine ait; sonlandırmak konteyneri durdurabilir ya da yeniden başlatabilir. Bunun yerine Servisler sayfasından yeniden başlatmayı düşünün. "),
          h("a", { href: "#services", onclick: () => { const dlg = $("#dlg"); if (dlg && dlg.open) dlg.close("nav"); } }, "Servisler →"))
      : null;

    const niceChoice = (val, lbl) => h("button", {
      type: "button",
      class: "btn small" + (d.nice === val ? " primary" : ""),
      disabled: d.protected || d.nice === val,
      onclick: () => { const dlg = $("#dlg"); if (dlg && dlg.open) dlg.close("nice:" + val); },
    }, lbl);

    const body = [
      dockerWarn,
      h("div", { class: "tk-det" },
        h("div", {}, h("b", {}, "Grup: "), d.label),
        h("div", {}, h("b", {}, "Kullanıcı: "), `${d.user} (PID ${d.pid})`),
        h("div", {}, h("b", {}, "Çalışma süresi: "), fmtDur(d.uptime_s)),
        h("div", {}, h("b", {}, "İş parçacığı: "), String(d.threads)),
        h("div", {}, h("b", {}, "Öncelik (nice): "), String(d.nice ?? 0)),
        h("div", {}, h("b", {}, "Dinlenen portlar: "), portsTxt),
        h("div", {}, h("b", {}, "Komut: "), h("code", { class: "tk-cmd" }, d.cmd || d.name)),
      ),
      !d.protected ? h("div", { class: "tk-nice" },
        h("div", { class: "row-gap wrap" },
          h("span", { class: "muted small" }, "İşlemci önceliği:"),
          niceChoice(0, "Normal (0)"),
          niceChoice(10, "Düşük (10)"),
          niceChoice(19, "Çok düşük (19)")),
        h("p", { class: "muted small" }, "Öncelik yalnızca işlemci paylaşımını etkiler; bellek ve disk kullanımını değiştirmez."))
        : h("p", { class: "muted small" }, "Korumalı işlem — panelden sonlandırılamaz veya önceliği değiştirilemez."),
    ];

    const acts = [
      ...(!d.protected ? [
        { label: "Sonlandır", value: "term", kind: "danger" },
        { label: "Zorla sonlandır", value: "kill", kind: "danger" },
      ] : []),
      { label: "Kapat", value: "close" },
    ];

    const choice = await modal(`${d.name} (${d.pid})`, body, acts);
    if (!choice || choice === "close" || choice === "nav") return;

    if (choice.startsWith("nice:")) {
      const nv = parseInt(choice.slice(5), 10);
      const pw = await askPassword(`${d.name} (${d.pid}) — Öncelik: ${nv}`, "İşlemci önceliğini değiştirmek için panel parolanızı girin.");
      if (!pw) return;
      const res = await postJson(`/api/procs/${d.pid}/nice`, { starttime: d.starttime, nice: nv, password: pw });
      if (res && res.ok) { toast(`Öncelik ${nv} olarak ayarlandı`); tasksLoad(); }
      else toast((res && res.error) || "Öncelik değiştirilemedi");
      return;
    }

    if (choice === "term" || choice === "kill") {
      const label = choice === "kill" ? "Zorla sonlandır (SIGKILL)" : "Sonlandır (SIGTERM)";
      const pw = await askPassword(`${d.name} (${d.pid}) — ${label}`, "İşlemi sonlandırmak için panel parolanızı girin.");
      if (!pw) return;
      const res = await postJson(`/api/procs/${d.pid}/signal`, { starttime: d.starttime, sig: choice, password: pw });
      if (res && res.ok) { toast("Sinyal gönderildi"); tasksLoad(); }
      else toast((res && res.error) || "Sonlandırılamadı");
    }
  }

  function procRow(p, indent = 0) {
    return h("tr", { class: "tk-row" },
      h("td", { style: indent ? `padding-left:${12 + indent * 16}px` : "" },
        h("span", { class: "tk-name" }, p.name),
        p.kthread ? h("span", { class: "badge muted" }, "çekirdek") : null),
      h("td", { class: "num" }, String(p.pid)),
      h("td", {}, p.user),
      h("td", { class: "num" }, `${p.cpu.toFixed(1)}%`),
      h("td", { class: "num" }, fmtBytes(p.rss)),
      h("td", { class: "num" },
        h("button", {
          class: "btn ghost small",
          title: p.protected ? "Korumalı işlem" : "Detay / Sonlandır",
          onclick: () => openDetail(p),
        }, "⋯")));
  }

  function buildTreeRows(list) {
    const byPid = new Map(list.map((p) => [p.pid, p]));
    const children = new Map();
    const roots = [];
    for (const p of list) {
      if (p.ppid && byPid.has(p.ppid) && p.ppid !== p.pid) {
        if (!children.has(p.ppid)) children.set(p.ppid, []);
        children.get(p.ppid).push(p);
      } else {
        roots.push(p);
      }
    }
    const rows = [];
    const walk = (node, depth) => {
      rows.push(procRow(node, depth));
      for (const ch of sortProcs(children.get(node.pid) || [])) walk(ch, Math.min(depth + 1, 6));
    };
    for (const r of sortProcs(roots)) walk(r, 0);
    return rows;
  }

  function renderLive(procs, groups) {
    const q = query.trim().toLowerCase();
    const filtered = procs.filter((p) => {
      if (!showKthreads && p.kthread) return false;
      if (!q) return true;
      return (p.name || "").toLowerCase().includes(q)
        || (p.cmd || "").toLowerCase().includes(q)
        || (p.label || "").toLowerCase().includes(q)
        || String(p.pid).includes(q);
    });

    $("#tasksMeta").textContent = `${filtered.length} işlem`;

    let rows = [];
    if (groupMode === "flat") {
      rows = sortProcs(filtered).map((p) => procRow(p, 0));
    } else if (groupMode === "tree") {
      rows = buildTreeRows(filtered);
    } else {
      const grpMap = new Map(groups.map((g) => [g.label, g]));
      const buckets = new Map();
      for (const p of filtered) {
        if (!buckets.has(p.label)) buckets.set(p.label, []);
        buckets.get(p.label).push(p);
      }
      const labels = [...buckets.keys()].sort((a, b) => {
        const ga = grpMap.get(a), gb = grpMap.get(b);
        return ((gb ? gb.cpu : 0) - (ga ? ga.cpu : 0));
      });
      for (const lbl of labels) {
        const g = grpMap.get(lbl) || { cpu: 0, rss: 0, read_bps: null, write_bps: null };
        const isClosed = collapsed.has(lbl);
        const ioTxt = g.read_bps == null ? "Disk: bilinmiyor" : `${LANG === "en" ? "R" : "O"} ${fmtRate(g.read_bps)} · ${LANG === "en" ? "W" : "Y"} ${fmtRate(g.write_bps)}`;
        rows.push(h("tr", {
          class: "tk-grp",
          onclick: () => {
            if (isClosed) collapsed.delete(lbl); else collapsed.add(lbl);
            renderLive(procs, groups);
          },
        },
          h("td", { colspan: "3" }, h("b", {}, `${isClosed ? "▸" : "▾"} ${lbl}`), h("span", { class: "muted small tk-io" }, ioTxt)),
          h("td", { class: "num" }, h("b", {}, `${(g.cpu || 0).toFixed(1)}%`)),
          h("td", { class: "num" }, h("b", {}, fmtBytes(g.rss || 0))),
          h("td", {})));
        if (!isClosed) {
          for (const p of sortProcs(buckets.get(lbl))) rows.push(procRow(p, 1));
        }
      }
    }

    const wrap = $("#tasksContent");
    if (!wrap) return;
    wrap.replaceChildren(
      h("div", { class: "scroll" },
        h("table", { class: "mini tk-tbl" },
          h("thead", {}, h("tr", {},
            thBtn("name", "Ad"),
            thBtn("pid", "PID"),
            thBtn("user", "Kullanıcı"),
            thBtn("cpu", "CPU"),
            thBtn("rss", "RAM"),
            h("th", {}, ""))),
          h("tbody", {}, ...(rows.length ? rows : [h("tr", {}, h("td", { colspan: "6", class: "muted" }, "Eşleşen işlem yok."))])))));
  }

  async function renderHistory() {
    const wrap = $("#tasksContent");
    if (!wrap) return;
    const [evRes, hrRes, fcRes] = await Promise.all([
      getJson("/api/blackbox/events"),
      getJson(`/api/blackbox/hourly?day=${encodeURIComponent(historyDay)}`),
      getJson("/api/blackbox/disk-forecast"),
    ]);
    const open = (evRes && evRes.open) || [];
    const events = (evRes && evRes.events) || [];
    const allEvs = [
      ...open.map((e) => ({ ...e, _open: true })),
      ...events.map((e) => ({ ...e, _open: false })),
    ];

    $("#tasksMeta").textContent = `${allEvs.length} olay`;
    const fc = fcRes && fcRes.forecast;
    const fcBanner = fc
      ? h("div", { class: "callout " + (fc.days_left != null && fc.days_left <= 14 ? "warn" : "note") },
          h("b", {}, "Disk dolma tahmini: "),
          fc.days_left != null
            ? `Bu hızla yaklaşık ${fc.days_left} gün sonra dolabilir (${fc.gb_per_day} GB/gün · boş ${fc.avail_gb} GB).`
            : `Günlük değişim ${fc.gb_per_day >= 0 ? "+" : ""}${fc.gb_per_day} GB/gün (yakın dolma riski yok).`)
      : null;

    const evNodes = allEvs.length ? allEvs.map((e) => {
      const m = KIND_META[e.kind] || { label: e.kind, cls: "muted" };
      const dur = fmtDur((e.end || Math.floor(Date.now() / 1000)) - e.start);
      const isExpanded = expandEventStart != null && e.start === expandEventStart;
      return h("details", { class: "tk-ev", open: isExpanded },
        h("summary", {},
          h("span", { class: `badge ${m.cls}` }, m.label),
          e._open ? h("span", { class: "badge bad" }, "sürüyor") : null,
          h("span", { class: "muted small" }, `${fmtTime(e.start)} (${dur})`),
          h("span", { class: "tk-ev-diag" }, e.diagnosis || "")),
        h("div", { class: "tk-ev-body" },
          (e.culprits && e.culprits.length)
            ? h("ul", { class: "tk-culp" }, ...e.culprits.map((c) => h("li", {}, `${c.label} — %${c.share}`)))
            : h("p", { class: "muted small" }, "Suçlu kaydı yok.")));
    }) : [h("p", { class: "muted" }, "Son 30 günde kaydedilmiş yavaşlama olayı yok.")];

    const hours = (hrRes && hrRes.hours) || [];
    const topStr = (arr) => (arr && arr.length) ? arr.slice(0, 3).map((x) => x.label).join(", ") : "-";
    const hrRows = hours.map((r) => {
      const dt = new Date(r.t * 1000);
      const hh = String(dt.getHours()).padStart(2, "0") + ":00";
      return h("tr", {},
        h("td", {}, hh),
        h("td", {}, topStr(r.cpu)),
        h("td", {}, topStr(r.mem)),
        h("td", {}, (r.io && r.io.length) ? topStr(r.io) : "bilinmiyor"));
    });

    const today = new Date().toISOString().slice(0, 10);
    const minDay = new Date(Date.now() - 30 * 86400 * 1000).toISOString().slice(0, 10);

    const grid = h("div", { class: "reorder", "data-reorder": "tasks" },
      ord("events", h("div", { class: "card" }, h("h3", {}, "Yavaşlama olayları"), ...evNodes), true),
      ord("hourly", h("div", { class: "card" },
        h("div", { class: "row-gap wrap" },
          h("h3", { class: "grow" }, "Saatlik özet"),
          h("input", {
            type: "date",
            value: historyDay,
            min: minDay,
            max: today,
            onchange: (e) => { historyDay = e.target.value || today; renderHistory(); },
          })),
        hours.length
          ? h("div", { class: "scroll" },
              h("table", { class: "mini" },
                h("thead", {}, h("tr", {}, ...["Saat", "En çok CPU", "En çok RAM", "En çok disk"].map((x) => h("th", {}, x)))),
                h("tbody", {}, ...hrRows)))
          : h("p", { class: "muted" }, "Bu gün için saatlik özet yok.")), true));
    wrap.replaceChildren(...[fcBanner, grid].filter(Boolean));
    await cardOrder.apply(grid);
  }

  async function tasksLoad() {
    if (tab !== "live") return;
    const [pRes, gRes] = await Promise.all([getJson("/api/procs"), getJson("/api/procs/groups")]);
    if (!pRes || !gRes) return;
    lastData = { procs: pRes.procs || [], groups: gRes.groups || [] };
    if (tab === "live") renderLive(lastData.procs, lastData.groups);
  }

  function renderShell() {
    const controls = tab === "live" ? h("div", { class: "tk-bar row-gap wrap" },
      h("input", {
        type: "search",
        class: "tk-search",
        placeholder: "ara...",
        value: query,
        oninput: (e) => { query = e.target.value; if (lastData) renderLive(lastData.procs, lastData.groups); },
      }),
      h("div", { class: "tk-radios row-gap" },
        ...[["group", "Servise göre"], ["flat", "Düz liste"], ["tree", "Ağaç"]].map(([val, lbl]) =>
          h("label", { class: "tk-rad" },
            h("input", {
              type: "radio",
              name: "tkGroup",
              checked: groupMode === val,
              onchange: () => { groupMode = val; lsSet("hl_tasks_group", val); if (lastData) renderLive(lastData.procs, lastData.groups); },
            }),
            lbl))),
      h("label", { class: "tk-rad" },
        h("input", {
          type: "checkbox",
          checked: showKthreads,
          onchange: (e) => { showKthreads = e.target.checked; lsSet("hl_tasks_kthread", showKthreads ? "1" : "0"); if (lastData) renderLive(lastData.procs, lastData.groups); },
        }),
        "Çekirdek iş parçacıklarını göster")) : null;

    $("#tasksBody").replaceChildren(
      h("div", { class: "tabs row-gap" },
        h("button", { class: "btn " + (tab === "live" ? "primary" : "ghost"), onclick: () => { tab = "live"; renderShell(); tasksLoad(); } }, "Canlı"),
        h("button", { class: "btn " + (tab === "history" ? "primary" : "ghost"), onclick: () => { tab = "history"; renderShell(); renderHistory(); } }, "Geçmiş")),
      controls,
      h("div", { id: "tasksContent" }));
  }

  PAGES.tasks = () => {
    renderShell();
    if (tab === "live") every(tasksLoad, 3000);
    else renderHistory();
  };

  window.openTaskHistory = (eventStart) => {
    tab = "history";
    expandEventStart = eventStart != null ? eventStart : null;
    if (location.hash !== "#tasks") location.hash = "#tasks";
    else { renderShell(); renderHistory(); }
  };
})();
