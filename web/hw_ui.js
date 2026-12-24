"use strict";
/* Genel Bakis: Donanim karti ve tiklanabilir gostergeler (CPU, Bellek, Sicaklik, Disk). innerHTML kullanmaz. */

(() => {
  let hw = null;
  const kv = (k, v) => (v == null || v === "" ? null : h("div", { class: "kv" }, h("span", { class: "k" }, k), h("span", { class: "v" }, String(v))));
  const ghz = (mhz) => (mhz ? (mhz / 1000).toFixed(1) + " GHz" : null);
  const sec = (title, ...kids) => h("div", { class: "hw-sec" }, h("h4", {}, title), ...kids);
  const list = (items) => (items.length ? h("ul", { class: "hw-list" }, ...items.map((x) => h("li", {}, ...[].concat(x)))) : null);
  const CHASSIS = { laptop: "Dizüstü", desktop: "Masaüstü", server: "Sunucu", mini: "Mini PC", "all-in-one": "Hepsi bir arada" };
  const NETKIND = { wifi: "Wi-Fi", ethernet: "Kablo" };
  const STATE = { up: "bağlı", down: "bağlı değil", dormant: "bekliyor", unknown: "bilinmiyor" };

  async function loadHw() {
    const j = await getJson("/api/system/hardware");
    if (j) hw = j;
    return hw;
  }

  function netLine(n) {
    const parts = [n.model || n.driver || "-"];
    if (n.speed) parts.push(n.speed >= 1000 ? n.speed / 1000 + " Gbps" : n.speed + " Mbps");
    parts.push(tr(STATE[n.state] || n.state));
    const out = [h("b", {}, `${n.name} (${tr(NETKIND[n.kind] || n.kind)})`), " ", h("span", { class: "muted" }, parts.join(" · "))];
    // Gigabit kart 100 Mbps'de calisiyorsa kablo ya da karsi port sinirliyordur
    if (n.kind === "ethernet" && n.state === "up" && n.speed > 10 && n.speed < 1000 && /gigabit|rtl81(11|68)|i21\d|i22\d/i.test(n.model || "")) {
      out.push(h("div", { class: "hw-warn" }, `Kart 1000 Mbps destekliyor ama ${n.speed} Mbps'de çalışıyor: kabloyu (Cat5e/Cat6, 8 telli) ve karşı portu kontrol edin.`));
    }
    return out;
  }

  function cardNodes(j) {
    const m = j.machine || {}, c = j.cpu || {}, mem = j.memory || {};
    const name = [m.vendor, m.product].filter(Boolean).join(" ");
    const mods = (mem.modules || []).map((x) => [h("b", {}, `${x.size} ${x.type || ""} ${x.form || ""}`.trim()), " ",
      h("span", { class: "muted" }, [x.configured_speed || x.speed, [x.manufacturer, x.part].filter(Boolean).join(" "), x.locator].filter(Boolean).join(" · "))]);
    const cache = c.cache ? Object.entries(c.cache).filter(([k]) => k !== "L1i").map(([k, v]) => `${k} ${v}`).join(" · ") : null;
    return [
      sec("Makine",
        kv("Model", name ? name + (m.chassis ? ` (${tr(CHASSIS[m.chassis] || m.chassis)})` : "") : null),
        kv("BIOS", m.bios),
        kv("İşletim sistemi", j.os),
        kv("Linux çekirdeği", j.kernel),
        kv("Son açılış", j.boot ? fmtDate(j.boot) : null)),
      sec("İşlemci",
        kv("Model", c.model),
        kv("Çekirdek", c.cores ? `${c.cores} çekirdek / ${c.threads} iş parçacığı` : c.threads ? `${c.threads} iş parçacığı` : null),
        kv("Hız", c.max_mhz ? (c.min_mhz ? `${ghz(c.min_mhz)} – ${ghz(c.max_mhz)}` : ghz(c.max_mhz)) : null),
        kv("Önbellek", cache),
        kv("Sanallaştırma", c.virt),
        kv("Mimari", c.arch)),
      sec("Bellek (RAM)",
        kv("Toplam", mem.total ? fmtBytes(mem.total) : null),
        kv("Yuvalar", mem.slots ? `${(mem.modules || []).length} / ${mem.slots} dolu` : null),
        kv("En çok desteklenen", mem.max_capacity),
        kv("Hata düzeltme (ECC)", mem.ecc),
        list(mods) || h("p", { class: "muted small" }, "Modül ayrıntısı okunamadı (dmidecode ve parolasız sudo gerekir).")),
      sec("Diskler", list((j.disks || []).map((d) => [h("b", {}, `${d.name}: ${[d.vendor, d.model].filter(Boolean).join(" ") || "-"}`), " ",
        h("span", { class: "muted" }, [d.size, d.kind, d.tran && d.tran !== "nvme" ? d.tran.toUpperCase() : null].filter(Boolean).join(" · "))])) || h("p", { class: "muted small" }, "Disk bulunamadı.")),
      sec("Ekran kartı", list(j.gpus || []) || h("p", { class: "muted small" }, "Bulunamadı (lspci yok olabilir).")),
      sec("Ağ kartları", list((j.net || []).map(netLine)) || h("p", { class: "muted small" }, "Fiziksel ağ kartı bulunamadı.")),
    ];
  }

  async function renderCard() {
    const box = $("#hwBody"); if (!box) return;
    const j = await loadHw();
    if (!j) { if (!box.childElementCount) box.textContent = "Donanım bilgisi alınamadı."; return; }
    box.classList.remove("muted");
    box.replaceChildren(...cardNodes(j));
  }

  /* ---------- gosterge pencereleri ---------- */
  // Satirdaki dugme canli pencereyi "proc" degeriyle kapatir; islem pencere disinda yapilir, sonra pencere yeniden acilir.
  let pickedProc = null;
  function procBtn(p) {
    if (p.protected) return h("span", { class: "badge muted", title: "Sistemin ya da panelin çalışması için gerekli; panelden kapatılamaz." }, "korumalı");
    const pick = () => { pickedProc = p; $("#dlg").close("proc"); };
    return p.container
      ? h("button", { type: "button", class: "btn small ghost danger", title: "Bu işlem bir Docker servisine ait; tek işlemi değil servisin tamamını durdurur.", onclick: pick }, "Servisi durdur")
      : h("button", { type: "button", class: "btn small ghost danger", onclick: pick }, "Sonlandır");
  }

  function procTable(procs, key) {
    const rows = procs.filter((p) => !p.kthread && (p[key] || 0) > 0).sort((a, b) => (b[key] || 0) - (a[key] || 0)).slice(0, 15);
    if (!rows.length) return h("p", { class: "muted" }, "İşlem listesi henüz hazır değil; birkaç saniye sonra yenilenir.");
    return h("div", { class: "scroll" }, h("table", { class: "mini hw-procs" },
      h("thead", {}, h("tr", {}, h("th", {}, "İşlem adı"), h("th", {}, "Ait olduğu"), h("th", { class: "num" }, "CPU"), h("th", { class: "num" }, "Bellek"), h("th", {}, ""))),
      h("tbody", {}, ...rows.map((p) => h("tr", {},
        h("td", { title: p.cmd || p.name }, h("b", {}, p.name), " ", h("span", { class: "muted small" }, "#" + p.pid)),
        h("td", {}, p.label || p.user || "-"),
        h("td", { class: "num" }, `${(p.cpu || 0).toFixed(1)}%`),
        h("td", { class: "num" }, fmtBytes(p.rss || 0)),
        h("td", { class: "hw-act" }, procBtn(p)))))));
  }

  async function stopContainer(p) {
    const svcs = (await getJson("/api/services")) || [];
    const x = svcs.find((s) => s.name === p.container) || {};
    const label = x.label || p.container;
    const note = (x.critical ? x.critical + " " : "") + "Servis durdurulur; istediğinizde Servisler sayfasından yeniden başlatabilirsiniz.";
    if (!(await confirmBox(`${label} durdurulsun mu?`, note, "Durdur"))) return;
    const r = await api(`/api/services/${encodeURIComponent(p.container)}/stop`, { method: "POST" }).catch(() => null);
    toast(r && r.ok ? `${label} durduruldu` : "Durdurulamadı");
  }

  async function sendSignal(p, sig) {
    const strong = sig === "kill";
    const note = strong ? "İşlem beklemeden, hemen sonlandırılır. Açık dosyalarındaki kaydedilmemiş veriler kaybolabilir."
      : (p.kind === "service" ? `Bu işlem bir sistem servisine (${p.label}) ait; sistem onu yeniden başlatabilir. Servisi kalıcı durdurmak için Sistem sayfasını kullanın. ` : "")
        + "İşleme kapanma isteği gönderilir; çoğu uygulama işini bitirip kapanır.";
    const pw = await askPassword(`${p.name} (#${p.pid}) ${strong ? "zorla sonlandırılsın mı?" : "sonlandırılsın mı?"}`, note);
    if (!pw) return false;
    const r = await postJson(`/api/procs/${p.pid}/signal`, { starttime: p.starttime, sig, password: pw });
    if (!r.ok) { toast(r.error || "Sonlandırılamadı"); return false; }
    return true;
  }

  async function procAction(p) {
    if (p.container) { await stopContainer(p); return; }
    if (!(await sendSignal(p, "term"))) return;
    toast("Kapanma isteği gönderildi");
    await new Promise((ok) => setTimeout(ok, 2500));
    const d = await getJson(`/api/procs/${p.pid}`);
    if (d && d.starttime === p.starttime && d.state !== "Z") {   // Z (zombi): kapanmis, yalnizca kaydi duruyor
      if (await confirmBox(`${p.name} hâlâ çalışıyor`, "Kapanma isteğine yanıt vermedi. Zorla sonlandırmak ister misiniz?", "Zorla sonlandır")) {
        if (await sendSignal(p, "kill")) toast("İşlem zorla sonlandırıldı");
      }
    } else toast(`${p.name} kapandı`);
  }

  // Canli pencereyi acar; satirdan bir islem secilirse onu yapar ve pencereyi yeniden acar.
  async function procLoop(open) {
    for (;;) {
      const r = await open();
      if (r !== "proc" || !pickedProc) return r;
      const p = pickedProc;
      pickedProc = null;
      await procAction(p);
    }
  }

  // Pencere acikken her 3 sn'de yeniler; pencere kapaninca (ya da baska pencere acilinca) durur.
  async function liveModal(title, draw, actions) {
    const box = h("div", { class: "hw-modal" }, h("p", { class: "muted" }, "Yükleniyor..."));
    const dlg = $("#dlg");
    const mine = () => box.isConnected && dlg.open;
    let busy = false;
    const tick = async () => {
      if (busy || !mine()) return;
      busy = true;
      try { const nodes = await draw(); if (mine() && nodes) box.replaceChildren(...nodes); } finally { busy = false; }
    };
    // Genislik ve yenileme pencerenin o an ne gosterdigine bakar, modal() sozunun ne zaman bittigine degil:
    // ardarda acilan pencerelerde eskisinin gec gelen kapanma olayi yenisini daraltip durdurmasin.
    const stop = () => {
      clearInterval(t); watch.disconnect();
      if (!dlg.open || !$("#dlgBody .hw-modal")) dlg.classList.remove("wide");
    };
    const watch = new MutationObserver(() => { if (!box.isConnected) stop(); });
    const p = modal(title, box, actions);
    dlg.classList.add("wide");
    watch.observe($("#dlgBody"), { childList: true });
    const t = setInterval(() => { if (!mine()) stop(); else if (!document.hidden) tick(); }, 3000);
    tick();
    const res = await p;
    if (!mine()) stop();
    return res;
  }

  const closeAct = { label: "Kapat", value: "close" };
  const tasksAct = { label: "Görevler'de aç", value: "tasks", kind: "primary" };
  const goTasks = (r) => { if (r === "tasks") location.hash = "#tasks"; };

  async function openCpu() {
    if (!hw) loadHw();
    const r = await procLoop(() => liveModal("İşlemci (CPU)", async () => {
      const [live, pr] = await Promise.all([getJson("/api/system/cpu-live"), getJson("/api/procs")]);
      if (!live) return [h("p", { class: "muted" }, "Veri alınamadı.")];
      const total = live.cores.length ? live.cores.reduce((a, b) => a + b, 0) / live.cores.length : 0;
      const c = (hw && hw.cpu) || {};
      return [
        h("div", { class: "hw-sum" },
          kv("Model", c.model),
          kv("Toplam kullanım", total.toFixed(0) + "%"),
          kv("Yük ortalaması (1 / 5 / 15 dk)", live.load ? live.load.join(" / ") : null),
          kv("Hız ayarı", live.governor)),
        h("h4", {}, "Çekirdekler"),
        h("div", { class: "hw-cores" }, ...live.cores.map((v, i) => h("div", { class: "hw-core" },
          h("div", { class: "hw-core-t" }, h("span", {}, `#${i}`), h("b", {}, v.toFixed(0) + "%"), h("span", { class: "muted" }, ghz(live.mhz[i]) || "")),
          h("div", { class: "bar" }, h("i", { class: v > 90 ? "bad" : v > 75 ? "warn" : "", style: `width:${Math.min(100, v)}%` }))))),
        h("h4", {}, "CPU'yu en çok kullanan işlemler"),
        procTable(pr ? pr.procs : [], "cpu"),
        h("p", { class: "muted small" }, `İşlem yüzdeleri Görevler sayfasındaki gibi tek çekirdeğe göredir: ${live.ncpu} iş parçacıklı bu işlemcide bir işlem en çok %${live.ncpu * 100} olabilir.`),
      ];
    }, [closeAct, tasksAct]));
    goTasks(r);
  }

  async function openMem() {
    const r = await procLoop(() => liveModal("Bellek (RAM)", async () => {
      const [m, pr] = await Promise.all([getJson("/api/system/mem-live"), getJson("/api/procs")]);
      if (!m || !m.total) return [h("p", { class: "muted" }, "Veri alınamadı.")];
      const seg = (cls, v, label) => (v > 0 ? h("i", { class: cls, style: `width:${(100 * v / m.total).toFixed(2)}%`, title: `${tr(label)}: ${fmtBytes(v)}` }) : null);
      const cache = Math.min(m.cache + m.buffers, Math.max(0, m.total - m.used - m.free));
      return [
        h("div", { class: "hw-stack" }, seg("u", m.used, "Kullanılan"), seg("c", cache, "Önbellek"), seg("f", m.free, "Boş")),
        h("div", { class: "hw-legend muted small" }, h("span", { class: "u" }, "Kullanılan"), h("span", { class: "c" }, "Önbellek (gerekince boşalır)"), h("span", { class: "f" }, "Boş")),
        h("div", { class: "hw-sum" },
          kv("Toplam", fmtBytes(m.total)),
          kv("Kullanılan (uygulamalar)", fmtBytes(m.used)),
          kv("Kullanılabilir", fmtBytes(m.available)),
          kv("Önbellek ve tampon", fmtBytes(m.cache + m.buffers)),
          kv("Paylaşılan (tmpfs)", fmtBytes(m.shared)),
          kv("Swap", m.swap_total ? `${fmtBytes(m.swap_used)} / ${fmtBytes(m.swap_total)}` : "tanımlı değil")),
        h("h4", {}, "Belleği en çok kullanan işlemler"),
        procTable(pr ? pr.procs : [], "rss"),
        h("p", { class: "muted small" }, "Önbellek, diskten okunan dosyaların kopyasıdır; bir uygulama belleğe ihtiyaç duyunca Linux onu kendiliğinden boşaltır. Asıl dikkat edilecek değer 'Kullanılabilir' ve swap kullanımıdır."),
      ];
    }, [closeAct, tasksAct]));
    goTasks(r);
  }

  const CHIP = [[/^coretemp|^k10temp|^zenpower|^cpu/, "İşlemci"], [/^acpitz/, "Anakart (ACPI)"], [/^nouveau|^amdgpu|^radeon|^nvidia|^i915/, "Ekran kartı"],
    [/^nvme/, "NVMe disk"], [/^drivetemp/, "Disk"], [/^pch/, "Yonga seti"], [/^iwlwifi|^ath|^mt7|^rtw/, "Wi-Fi"], [/^asus|^thinkpad|^dell|^hp|^applesmc/, "Üretici sensörü"]];
  const chipName = (c) => { const hit = CHIP.find(([re]) => re.test(c)); return hit ? `${tr(hit[1])} (${c})` : c; };

  async function openTemp() {
    await liveModal("Sıcaklık ve fanlar", async () => {
      const s = await getJson("/api/system/sensors");
      const list_ = (s && s.sensors) || [];
      if (!list_.length) return [h("p", { class: "muted" }, "Bu sunucuda okunabilen sensör bulunamadı.")];
      return [
        h("div", { class: "scroll" }, h("table", { class: "mini" },
          h("thead", {}, h("tr", {}, h("th", {}, "Kaynak"), h("th", {}, "Sensör"), h("th", { class: "num" }, "Değer"))),
          h("tbody", {}, ...list_.map((x) => h("tr", {},
            h("td", {}, chipName(x.chip)), h("td", {}, x.label),
            h("td", { class: "num" }, x.kind === "temp"
              ? h("b", { class: x.value >= 85 ? "t-bad" : x.value >= 70 ? "t-warn" : "" }, x.value.toFixed(0) + " °C")
              : h("b", {}, x.value + " RPM"))))))),
        h("p", { class: "muted small" }, "İşlemci için 70 °C altı rahat, 85 °C üstü sıcaktır; sürekli yüksekse fan ve havalandırma deliklerini temizleyin. Dizüstü sunucuyu düz ve sert bir yüzeye koymak da ısıyı düşürür."),
      ];
    }, [closeAct]);
  }

  async function openDisk() {
    await liveModal("Diskler", async () => {
      const j = hw || await loadHw();
      const L = (typeof metrics !== "undefined" && metrics && metrics.latest) || {};
      const mounts = [];
      if (L.disk_total) mounts.push({ mount: "/", used: L.disk_used, total: L.disk_total });
      (L.disks || []).filter((d) => d.mount !== "/").forEach((d) => mounts.push(d));
      return [
        h("h4", {}, "Fiziksel diskler"),
        list(((j && j.disks) || []).map((d) => [h("b", {}, `${d.name}: ${[d.vendor, d.model].filter(Boolean).join(" ") || "-"}`), " ",
          h("span", { class: "muted" }, [d.size, d.kind, d.tran ? d.tran.toUpperCase() : null, d.rev ? "rev. " + d.rev : null].filter(Boolean).join(" · "))])) || h("p", { class: "muted" }, "Disk bilgisi alınamadı."),
        h("h4", {}, "Bağlı bölümler"),
        ...mounts.map((d) => {
          const pct = d.total ? 100 * d.used / d.total : 0;
          return h("div", { class: "hw-mount" }, h("div", { class: "kv" }, h("span", { class: "k" }, d.mount), h("span", {}, `${d.used} GB / ${d.total} GB · ${LANG === "en" ? pct.toFixed(0) + "%" : "%" + pct.toFixed(0)}`)),
            h("div", { class: "bar" }, h("i", { class: pct > 90 ? "bad" : pct > 75 ? "warn" : "", style: `width:${Math.min(100, pct)}%` })));
        }),
        h("p", { class: "muted small" }, "Disk sağlığı (SMART), klasör boyutları ve bağlama işlemleri Sistem ve Dosyalar sayfalarındadır."),
      ];
    }, [closeAct, { label: "Sistem sayfası", value: "system", kind: "primary" }]).then((r) => { if (r === "system") { openTab("system", "disks"); location.hash = "#system"; } });
  }

  /* Genel Bakis gostergesinin anahtarina gore tiklama islevi (yoksa null). */
  function statAction(k) {
    if (k === "CPU") return openCpu;
    if (k === "Bellek" || k === "Swap") return openMem;
    if (k === "Sıcaklık") return openTemp;
    if (k === "Disk" || k.startsWith("Disk /")) return openDisk;
    return null;
  }

  window.HW = { renderCard, statAction, openCpu, openMem, openTemp, openDisk };
})();
