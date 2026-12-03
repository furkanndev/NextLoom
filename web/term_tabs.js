"use strict";
/* Coklu terminal sekmesi ve tek tikla konteyner kabugu (docker exec). */

(() => {
  const tabs = [];
  let activeId = null;
  let seq = 0;
  let toolsInited = false;

  const activeTab = () => tabs.find((t) => t.id === activeId) || null;

  function activeTerm() {
    const t = activeTab();
    return t ? t.term : null;
  }

  function sendResize(tab) {
    if (tab && tab.ws && tab.ws.readyState === 1 && tab.term) {
      tab.ws.send(JSON.stringify({ resize: [tab.term.cols, tab.term.rows] }));
    }
  }

  function applyLookToAll() {
    const th = TERM_THEMES[termPref.theme].t;
    const box = $("#term");
    if (box) box.style.background = th.background;
    for (const t of tabs) {
      t.term.options.theme = th;
      t.term.options.cursorStyle = termPref.cursor;
      t.term.options.cursorBlink = termPref.blink;
      t.term.options.cursorWidth = 2;
      t.term.options.cursorInactiveStyle = "outline";
      t.term.options.fontFamily = TERM_FONTS[termPref.font][1];
      t.term.options.fontSize = termPref.size;
      if (t.id === activeId) {
        try { t.fit.fit(); sendResize(t); } catch {}
      }
    }
  }

  function allText(term) {
    if (!term) return "";
    const b = term.buffer.active;
    const out = [];
    for (let i = 0; i < b.length; i++) out.push(b.getLine(i).translateToString(true));
    while (out.length && !out[out.length - 1].trim()) out.pop();
    return out.join("\n");
  }

  async function pasteNow() {
    const tm = activeTerm();
    if (!tm) return;
    try {
      const txt = await navigator.clipboard.readText();
      if (txt) tm.paste(txt); else toast("Pano boş");
    } catch {
      toast("Tarayıcı panoyu okumaya izin vermedi: Ctrl+Shift+V ile yapıştırın");
    }
    tm.focus();
  }

  function renderTabs() {
    const bar = $("#termTabs");
    if (!bar) return;
    bar.replaceChildren(
      ...tabs.map((t) => h("div", {
        class: "term-tab" + (t.id === activeId ? " on" : ""),
        role: "tab",
        "aria-selected": t.id === activeId ? "true" : "false",
        onclick: () => switchTab(t.id),
      },
        h("span", {}, t.title),
        tabs.length > 1 || t.kind === "docker"
          ? h("button", {
              type: "button",
              class: "term-tab-x",
              title: "Sekmeyi kapat",
              "aria-label": "Sekmeyi kapat",
              onclick: (e) => { e.stopPropagation(); closeTab(t.id); },
            }, "×")
          : null)),
      h("button", {
        type: "button",
        class: "btn ghost small",
        onclick: () => createTab({ kind: "host" }),
      }, "+ Yeni sekme"),
    );
  }

  function connectTab(t) {
    if (t.ws) { try { t.ws.close(); } catch {} }
    const path = t.kind === "docker"
      ? `/ws/exec/${encodeURIComponent(t.container)}`
      : "/ws/terminal";
    const ws = new WebSocket(`${WS}//${location.host}${path}`);
    ws.binaryType = "arraybuffer";
    ws.onopen = () => {
      try { t.fit.fit(); } catch {}
      sendResize(t);
      if (t.id === activeId) t.term.focus();
    };
    ws.onmessage = (e) => t.term.write(new Uint8Array(e.data));
    ws.onclose = () => {
      t.term.write("\r\n\x1b[90m[bağlantı kapandı - 'Yeniden bağlan' ile devam edin]\x1b[0m\r\n");
    };
    t.ws = ws;
  }

  function switchTab(id) {
    activeId = id;
    for (const t of tabs) {
      t.pane.hidden = t.id !== id;
    }
    renderTabs();
    const curTab = activeTab();
    if (curTab) {
      setTimeout(() => {
        try { curTab.fit.fit(); sendResize(curTab); curTab.term.focus(); } catch {}
      }, 20);
    }
  }

  function closeTab(id) {
    const idx = tabs.findIndex((t) => t.id === id);
    if (idx < 0) return;
    const t = tabs[idx];
    if (t.ws) { try { t.ws.close(); } catch {} }
    if (t.ro) { try { t.ro.disconnect(); } catch {} }
    try { t.term.dispose(); } catch {}
    t.pane.remove();
    tabs.splice(idx, 1);
    if (!tabs.length) {
      createTab({ kind: "host" });
      return;
    }
    if (activeId === id) {
      const next = tabs[Math.min(idx, tabs.length - 1)];
      switchTab(next.id);
    } else {
      renderTabs();
    }
  }

  function createTab(opts = {}) {
    seq += 1;
    const kind = opts.kind || "host";
    const container = opts.container || "";
    const title = opts.title || (kind === "docker" ? `🐳 ${container}` : `Kabuk ${seq}`);
    const id = "t" + seq;
    const pane = h("div", { class: "term-pane" });
    $("#term").append(pane);

    const tm = new Terminal({
      fontFamily: TERM_FONTS[termPref.font][1],
      fontSize: termPref.size,
      cursorBlink: termPref.blink,
      cursorStyle: termPref.cursor,
      scrollback: 10000,
      rightClickSelectsWord: true,
      theme: TERM_THEMES[termPref.theme].t,
    });
    const ft = new FitAddon.FitAddon();
    tm.loadAddon(ft);
    tm.open(pane);

    const tabObj = { id, kind, container, title, pane, term: tm, fit: ft, ws: null, ro: null };

    tm.onData((d) => {
      if (termCtrl && d.length === 1) {
        const c = d.toUpperCase().charCodeAt(0);
        if (c >= 64 && c <= 95) d = String.fromCharCode(c - 64);
      }
      if (termAlt) d = "\x1b" + d;
      if (termCtrl || termAlt) { termCtrl = false; termAlt = false; termKeyState(); }
      if (tabObj.ws && tabObj.ws.readyState === 1) tabObj.ws.send(new TextEncoder().encode(d));
    });
    tm.onBinary((d) => {
      if (tabObj.ws && tabObj.ws.readyState === 1) tabObj.ws.send(Uint8Array.from(d, (c) => c.charCodeAt(0)));
    });
    pane.addEventListener("mouseup", () => {
      if (termPref.auto) {
        const s = tm.getSelection();
        if (s) termClip(s);
      }
    });
    tm.attachCustomKeyEventHandler((e) => {
      if (e.type !== "keydown") return true;
      const k = e.key.toLowerCase();
      if (e.ctrlKey && e.shiftKey && !e.altKey && k === "c") {
        e.preventDefault();
        const s = tm.getSelection();
        if (s) termClip(s).then((ok) => toast(ok ? "Kopyalandı" : "Kopyalanamadı"));
        return false;
      }
      if (e.ctrlKey && e.shiftKey && !e.altKey && k === "v") return false;
      if (e.shiftKey && !e.ctrlKey && !e.altKey && k === "insert") return false;
      if (e.ctrlKey && !e.shiftKey && !e.altKey && k === "insert") {
        e.preventDefault();
        const s = tm.getSelection();
        if (s) termClip(s);
        return false;
      }
      return true;
    });
    pane.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      const s = tm.getSelection();
      if (s) { termClip(s).then(() => toast("Kopyalandı")); tm.clearSelection(); }
      else pasteNow();
    });
    tabObj.ro = new ResizeObserver(() => {
      if (cur === "terminal" && tabObj.id === activeId) {
        try { tabObj.fit.fit(); sendResize(tabObj); } catch {}
      }
    });
    tabObj.ro.observe(pane);

    tabs.push(tabObj);
    switchTab(id);
    applyLookToAll();
    connectTab(tabObj);
    return tabObj;
  }

  function initToolsOnce() {
    if (toolsInited) return;
    toolsInited = true;

    $("#termCopy").onclick = async () => {
      const tm = activeTerm(); if (!tm) return;
      const s = tm.getSelection(); if (!s) { toast("Önce fareyle metin seçin"); return; }
      toast((await termClip(s)) ? "Kopyalandı" : "Kopyalanamadı"); tm.focus();
    };
    $("#termPaste").onclick = pasteNow;
    $("#termSelAll").onclick = () => { const tm = activeTerm(); if (tm) { tm.selectAll(); tm.focus(); } };
    $("#termCopyAll").onclick = async () => {
      const tm = activeTerm(); if (!tm) return;
      toast((await termClip(allText(tm))) ? "Tüm çıktı kopyalandı" : "Kopyalanamadı"); tm.focus();
    };
    $("#termSave").onclick = () => {
      const tm = activeTerm(); if (!tm) return;
      const url = URL.createObjectURL(new Blob([allText(tm) + "\n"], { type: "text/plain" }));
      const a = h("a", { href: url, download: "terminal-" + new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-") + ".txt" });
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    };
    $("#termClear").onclick = () => { const tm = activeTerm(); if (tm) { tm.clear(); tm.focus(); } };
    $("#termFontMinus").onclick = () => {
      termPref.size = Math.max(10, Math.min(28, termPref.size - 1));
      store.set("hl_term_size", String(termPref.size));
      applyLookToAll();
    };
    $("#termFontPlus").onclick = () => {
      termPref.size = Math.max(10, Math.min(28, termPref.size + 1));
      store.set("hl_term_size", String(termPref.size));
      applyLookToAll();
    };
    const ac = $("#termAutoCopy"); ac.checked = termPref.auto;
    ac.onchange = () => { termPref.auto = ac.checked; store.set("hl_term_auto", ac.checked ? "1" : "0"); };
    const th = $("#termTheme");
    th.replaceChildren(...Object.entries(TERM_THEMES).map(([k, v]) => h("option", { value: k }, v.name)));
    th.value = termPref.theme;
    th.onchange = () => { termPref.theme = th.value; store.set("hl_term_theme", th.value); applyLookToAll(); activeTerm()?.focus(); };
    const cu = $("#termCursor"); cu.value = termPref.cursor;
    cu.onchange = () => { termPref.cursor = cu.value; store.set("hl_term_cursor", cu.value); applyLookToAll(); activeTerm()?.focus(); };
    const bl = $("#termBlink"); bl.checked = termPref.blink;
    bl.onchange = () => { termPref.blink = bl.checked; store.set("hl_term_blink", bl.checked ? "1" : "0"); applyLookToAll(); activeTerm()?.focus(); };
    const fo = $("#termFont");
    fo.replaceChildren(...Object.entries(TERM_FONTS).map(([k, v]) => h("option", { value: k }, v[0])));
    fo.value = termPref.font;
    fo.onchange = () => { termPref.font = fo.value; store.set("hl_term_font", fo.value); applyLookToAll(); activeTerm()?.focus(); };
    $("#termFull").onclick = () => {
      const box = $("#v-terminal");
      if (document.fullscreenElement) document.exitFullscreen();
      else if (box.requestFullscreen) box.requestFullscreen().catch(() => toast("Tam ekran açılamadı"));
      else toast("Tam ekran bu tarayıcıda desteklenmiyor");
    };
    document.addEventListener("fullscreenchange", () => {
      if (cur === "terminal") setTimeout(() => { const t = activeTab(); if (t) { try { t.fit.fit(); sendResize(t); } catch {} } }, 120);
    });
    $("#termReconnect").onclick = () => {
      const t = activeTab(); if (!t) return;
      t.term.reset();
      connectTab(t);
    };

    const btns = TERM_KEYS.map(([label, val, tip]) => {
      const b = h("button", { class: "btn ghost small", type: "button", title: tip || label }, label);
      b.addEventListener("pointerdown", (e) => e.preventDefault());
      b.onclick = () => {
        const t = activeTab();
        if (!t) return;
        if (val === "ctrl") termCtrl = !termCtrl;
        else if (val === "alt") termAlt = !termAlt;
        else {
          if (t.ws && t.ws.readyState === 1) t.ws.send(new TextEncoder().encode((termAlt ? "\x1b" : "") + val));
          termAlt = false; termCtrl = false;
        }
        termKeyState();
        t.term.focus();
      };
      return b;
    });
    $("#termKeys").replaceChildren(...btns);
    if (window.visualViewport) {
      visualViewport.addEventListener("resize", () => {
        document.documentElement.style.setProperty("--vvh", visualViewport.height + "px");
      });
    }
  }

  PAGES.terminal = () => {
    initToolsOnce();
    if (!tabs.length) createTab({ kind: "host" });
    else switchTab(activeId || tabs[0].id);
    if (window.__termPrefill) {
      const msg = window.__termPrefill;
      window.__termPrefill = null;
      setTimeout(() => activeTerm()?.paste(msg), 700);
    }
  };

  window.openContainerShell = (name) => {
    initToolsOnce();
    const existing = tabs.find((t) => t.kind === "docker" && t.container === name && t.ws && t.ws.readyState <= 1);
    if (location.hash !== "#terminal") location.hash = "#terminal";
    if (existing) {
      switchTab(existing.id);
    } else {
      createTab({ kind: "docker", container: name });
    }
  };
})();
