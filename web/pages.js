"use strict";
/* Ek sayfalar: uyarilar, Docker bakim, Guvenlik, Ag, Yedekler, Etkinlik, Ayarlar. Sunucu verisi yalnizca DOM dugumleri olarak yazilir. */

/* Karti surukle-birak sirasina katar (card_order.js); wide: satirin tamamini kaplar */
const ord = (key, node, wide) => { if (node) { node.dataset.ord = key; if (wide) node.classList.add("wide"); } return node; };
const card = (title, ...kids) => h("div", { class: "card sect" }, title ? h("h3", {}, title) : null, ...kids);
const badge = (level, text) => h("span", { class: "badge " + level }, text);
const row = (k, v, level) => h("div", { class: "kv" }, h("span", { class: "k" }, k), h("span", { class: "v" }, level ? badge(level, v) : v));
const fmtSize = (n) => fmtBytes(n);
const fmtTime = (t) => new Date(t * 1000).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "medium" });
async function getJson(path, opts) { const r = await api(path, opts).catch(() => null); if (!r) return null; return r.ok ? r.json() : null; }
async function postJson(path, json) {
  const r = await api(path, { json }).catch(() => null); if (!r) return { ok: false, error: "Sunucuya ulaşılamadı." };
  const j = await r.json().catch(() => ({})); return { ok: r.ok, ...j };
}
async function askPassword(title, note) {
  const inp = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "current-password" });
  const warn = h("p", { class: "err small", hidden: true }, "Panel parolasını girin.");
  for (;;) {   // bos birakilirsa pencere neden gostererek yeniden acilir
    const v = await modal(title, [note ? h("p", { class: "muted" }, note) : null, inp, warn], [{ label: "Vazgeç", value: "no" }, { label: "Onayla", value: "ok", kind: "primary" }]);
    if (v !== "ok") return null;
    if (inp.value) return inp.value;
    warn.hidden = false;
  }
}

/* ---------- uyarilar (Genel Bakis) ---------- */
PAGES.loadAlerts = async () => {
  const a = await getJson("/api/alerts"); if (!a) return;
  const box = $("#alerts");
  if (!a.length) { box.replaceChildren(h("div", { class: "alert ok" }, h("span", { class: "dot on" }), "Her şey yolunda görünüyor.")); return; }
  const open = PAGES.alertOpen || (PAGES.alertOpen = new Set());   // acik "nasil duzeltilir" kutulari yenilemede kapanmasin
  box.replaceChildren(...a.map((x) => {
    const line = h(x.view ? "a" : "div", { class: "alert " + x.level + (x.fix ? " has-fix" : ""), href: x.view ? "#" + x.view : null },
      h("span", { class: "dot " + (x.level === "bad" ? "bad" : "warn") }), h("b", {}, x.title), x.detail ? h("span", { class: "muted" }, x.detail) : null);
    const caused = x.caused && x.caused.length ? h("div", { class: "alert-caused" }, h("small", { class: "muted" }, T("Muhtemelen bu yüzden:", "Probably because of this:")),
      h("ul", {}, ...x.caused.map((c) => h("li", {}, h("b", {}, c.title), c.detail ? h("span", { class: "muted" }, " · " + c.detail) : null)))) : null;
    if (!x.fix || window.ROLE === "viewer") return caused ? h("div", { class: "alert-wrap" }, line, caused) : line;
    const det = h("details", { class: "alert-fix", open: open.has(x.title) },
      h("summary", {}, T("Nasıl düzeltilir?", "How to fix?")),
      h("ol", {}, ...x.fix.map((s) => h("li", {}, LANG === "en" ? s.en : s.tr))));
    det.addEventListener("toggle", () => { if (det.open) open.add(x.title); else open.delete(x.title); });
    return h("div", { class: "alert-wrap" }, line, caused, det);
  }));
};

/* ---------- Docker bakim (Servisler sayfasi) ---------- */
PAGES.dockerCard = async () => {
  const rows = await getJson("/api/docker/df"); if (!rows) return;
  const act = (kind, label) => h("button", { class: "btn small", onclick: async () => {
    if (!(await confirmBox(label + "?", "Kullanılmayan veriler kalıcı olarak silinir. Çalışan servisler etkilenmez.", "Temizle", "danger"))) return;
    const r = await postJson("/api/docker/prune", { kind }); toast(r.ok ? "Temizlendi" : "Hata: " + (r.output || r.error)); PAGES.dockerCard();
  } }, label);
  $("#svcExtra").replaceChildren(ord("docker", card("Docker disk kullanımı",
    h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Tür", "Toplam", "Boyut", "Geri kazanılabilir"].map((x) => h("th", {}, x)))),
      h("tbody", {}, ...rows.map((r) => h("tr", {}, h("td", {}, r.Type), h("td", {}, r.TotalCount), h("td", {}, r.Size), h("td", {}, r.Reclaimable))))),
    h("div", { class: "acts-row" }, act("builder", "Derleme önbelleğini temizle"), act("dangling", "Etiketsiz imajları sil"), act("images", "Kullanılmayan tüm imajları sil")))));
  await cardOrder.hideOff($("#svcExtra"));   // diger kartlar beklenirken gizlenen kart gorunmesin
  if (window.dockerExtraCards) await window.dockerExtraCards();
  await cardOrder.apply($("#svcExtra"));
};

/* ---------- Guvenlik ---------- */
PAGES.security = () => { secLoad(false); };
async function secLoad(force) {
  $("#secBody").replaceChildren(h("p", { class: "muted" }, "Taranıyor... (güncelleme listesi birkaç saniye sürebilir)"));
  const s = await getJson("/api/security" + (force ? "?force=1" : "")); if (!s) { $("#secBody").textContent = "Veri alınamadı."; return; }
  $("#secMeta").textContent = "Son tarama: " + fmtTime(s.t);
  const ssh = s.ssh || {};
  const sudoOk = s.ufw_sudo_ok !== false;

  const ufwToggle = async () => {
    const en = !s.ufw_active;
    const msg = en ? "UFW açılmadan önce mevcut SSH ve panel portları ev ağına otomatik izinli eklenir." : "Güvenlik duvarı kapatıldığında tüm gelen bağlantılar filtresiz kalır.";
    const pw = await askPassword(en ? "Güvenlik duvarı açılsın mı?" : "Güvenlik duvarı kapatılsın mı?", msg);
    if (!pw) return;
    const r = await postJson("/api/security/ufw/toggle", { enable: en, password: pw });
    toast(r.ok ? (en ? "UFW açıldı" : "UFW kapatıldı") : (r.error || "Başarısız"));
    if (r.ok) secLoad(true);
  };

  const ufwAdd = async () => {
    const port = h("input", { type: "text", placeholder: "8080 veya 8000:8010" });
    const proto = h("select", {}, h("option", { value: "tcp" }, "TCP"), h("option", { value: "udp" }, "UDP"));
    const act = h("select", {}, h("option", { value: "allow" }, "İzin ver (allow)"), h("option", { value: "limit" }, "Hız sınırla (limit)"), h("option", { value: "deny" }, "Engelle (deny)"));
    const scope = h("select", {}, h("option", { value: "lan" }, "Yalnızca ev ağı (LAN)"), h("option", { value: "cidr" }, "Belirli IP / alt ağ (CIDR)"), h("option", { value: "any" }, "Herkese açık (Anywhere)"));
    const cidr = h("input", { type: "text", placeholder: "192.168.1.50 veya 10.0.0.0/24", hidden: true });
    scope.onchange = () => { cidr.hidden = scope.value !== "cidr"; };
    const note = h("input", { type: "text", placeholder: "Açıklama (isteğe bağlı)" });
    const ok = await modal("UFW kuralı ekle", [
      h("label", { class: "fld" }, h("span", {}, "Port"), port),
      h("label", { class: "fld" }, h("span", {}, "Protokol"), proto),
      h("label", { class: "fld" }, h("span", {}, "Eylem"), act),
      h("label", { class: "fld" }, h("span", {}, "Kaynak"), scope),
      cidr,
      h("label", { class: "fld" }, h("span", {}, "Not"), note),
    ], [{ label: "Vazgeç", value: "no" }, { label: "Ekle", value: "ok", kind: "primary" }]);
    if (ok !== "ok") return;
    const pw = await askPassword("UFW kuralı eklensin mi?", `${port.value}/${proto.value} kuralını onaylayın.`);
    if (!pw) return;
    const r = await postJson("/api/security/ufw/rule", { op: "add", port: port.value, proto: proto.value, action: act.value, scope: scope.value, cidr: cidr.value, comment: note.value, password: pw });
    toast(r.ok ? "Kural eklendi" : (r.error || "Eklenemedi"));
    if (r.ok) secLoad(true);
  };

  const ufwRuleOp = async (op, rule) => {
    const title = op === "delete" ? "Kural silinsin mi?" : "Ev ağına daraltılsın mı?";
    const note = op === "delete" ? `${rule.to} · ${rule.from} kuralı silinecek.` : `${rule.to} için ev ağı kuralları eklenip 'Anywhere' kuralı silinecek.`;
    const pw = await askPassword(title, note);
    if (!pw) return;
    const r = await postJson("/api/security/ufw/rule", { op, num: rule.num, to: rule.to, action: rule.action, from: rule.from, password: pw });
    toast(r.ok ? "Güncellendi" : (r.error || "İşlem başarısız"));
    if (r.ok) secLoad(true);
  };

  const banOp = async (op, ip, jail = "") => {
    const pw = await askPassword(op === "ban" ? `${ip} engellensin mi?` : `${ip} engeli kaldırılsın mı?`, jail ? `Bölüm: ${jail}` : "UFW engelleme kuralı olarak uygulanır.");
    if (!pw) return;
    const r = await postJson("/api/security/fail2ban", { op, ip, jail, password: pw });
    toast(r.ok ? "Uygulandı" : (r.error || "Başarısız"));
    if (r.ok) secLoad(true);
  };

  const checks = [
    ["Güvenlik duvarı (UFW)", s.ufw_active ? "Etkin" : "Kapalı", s.ufw_active ? "ok" : "bad", "Gelen bağlantıları kurallara göre süzer."],
    ["Herkese açık UFW kuralları", s.ufw_open_any.length ? s.ufw_open_any.length + " kural" : "Yok", s.ufw_open_any.length ? "warn" : "ok", "Kaynağı 'Anywhere' olan kurallar. Yalnızca ev ağına açmanız önerilir."],
    ["SSH parola girişi", ssh.passwordauthentication === "yes" ? "Açık" : "Kapalı", ssh.passwordauthentication === "yes" ? "warn" : "ok", "Kapalıyken yalnızca SSH anahtarıyla girilir (daha güvenli)."],
    ["SSH root girişi", ssh.permitrootlogin || "-", ["no", "without-password", "prohibit-password"].includes(ssh.permitrootlogin) ? "ok" : "warn", "Önerilen: no veya yalnızca anahtarla (prohibit-password)."],
    ["Parolasız sudo", s.sudo_nopasswd_all ? "Var" : "Yok", s.sudo_nopasswd_all ? "warn" : "ok", "Sunucu kullanıcısı parola sormadan root olabilir. Panel parolası bu yüzden çok önemlidir."],
    ["fail2ban", s.fail2ban ? "Çalışıyor" : "Kurulu değil", s.fail2ban ? "ok" : "info", "Tekrarlayan başarısız girişleri otomatik engeller."],
    ["Başarısız SSH girişi (7 gün)", String(s.failed_logins), s.failed_logins > 20 ? "warn" : "ok", s.failed_ips.length ? "En çok: " + s.failed_ips.map((x) => x[0] + " (" + x[1] + ")").join(", ") : "Kayıt yok."],
    ["Bekleyen güncellemeler", s.updates + " (" + s.security_updates + " güvenlik)", s.security_updates ? "warn" : s.updates ? "info" : "ok", "Terminalde güncellemek için aşağıdaki düğmeyi kullanın."],
    ["Yeniden başlatma gerekli", s.reboot_required ? "Evet" : "Hayır", s.reboot_required ? "warn" : "ok", "Çekirdek veya kritik kütüphane güncellendiyse gerekir."],
  ];
  const upd = h("button", { class: "btn small", onclick: () => { window.__termPrefill = "sudo apt update && sudo apt upgrade"; location.hash = "#terminal"; } }, "Güncellemeyi terminale yaz");
  const firstJail = (s.fail2ban_jails && s.fail2ban_jails[0] && s.fail2ban_jails[0].jail) || "";

  const f2bCard = s.fail2ban ? ord("fail2ban", card("Fail2ban",
    ...(s.fail2ban_jails && s.fail2ban_jails.length ? s.fail2ban_jails.map((j) =>
      h("div", { class: "check" },
        h("div", {}, h("b", {}, j.jail), h("div", { class: "muted small" }, `Şu an engelli: ${j.currently_banned} · Toplam: ${j.total_banned}`),
          j.banned_ips.length ? h("div", { class: "chips", style: "margin-top:6px" }, ...j.banned_ips.map((ip) =>
            h("span", { class: "chip" }, document.createTextNode(ip), " ",
              h("button", { class: "btn small ghost", onclick: () => banOp("unban", ip, j.jail) }, "Engeli kaldır")))) : null)))
      : [h("p", { class: "muted small" }, "Etkin jail bulunamadı.")]),
    s.failed_ips.length ? h("div", { style: "margin-top:8px" }, h("b", { class: "small" }, "Şüpheli SSH adresleri:"),
      h("div", { class: "chips", style: "margin-top:4px" }, ...s.failed_ips.map(([ip, cnt]) =>
        h("span", { class: "chip" }, `${ip} (${cnt})`, " ",
          h("button", { class: "btn small danger", disabled: !sudoOk, onclick: () => banOp("ban", ip, firstJail) }, "Engelle"))))) : null))
    : (s.failed_ips.length ? ord("failedssh", card("Başarısız SSH adresleri",
        h("div", { class: "chips" }, ...s.failed_ips.map(([ip, cnt]) =>
          h("span", { class: "chip" }, `${ip} (${cnt})`, " ",
            h("button", { class: "btn small danger", disabled: !sudoOk, onclick: () => banOp("ban", ip, "") }, "UFW ile engelle")))))) : null);

  const grid = h("div", { class: "reorder", "data-reorder": "security" },
    ord("checks", card("Kontrol listesi", ...checks.map(([k, v, lv, d]) => h("div", { class: "check" }, h("div", {}, h("b", {}, k), h("div", { class: "muted small" }, d)), badge(lv, v))),
      h("div", { class: "acts-row" },
        h("button", { class: "btn small " + (s.ufw_active ? "danger" : "primary"), disabled: !sudoOk, onclick: ufwToggle }, s.ufw_active ? "UFW'yi kapat" : "UFW'yi aç"),
        h("button", { class: "btn small", disabled: !sudoOk, onclick: ufwAdd }, "Kural ekle"),
        upd),
      !sudoOk ? h("p", { class: "muted small" }, "Parolasız sudo olmadan UFW değişiklikleri devre dışıdır.") : null), true),
      ord("ufw", card("UFW kuralları",
        s.ufw_default_in ? h("p", { class: "muted small" }, `Varsayılan gelen politika: ${s.ufw_default_in}.`) : null,
        h("div", { class: "scroll" }, h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["#", "Port", "İşlem", "Kaynak", "Not", ""].map((x) => h("th", {}, x)))),
          h("tbody", {}, ...s.ufw_rules.map((r) => h("tr", {},
            h("td", {}, String(r.num || "-")),
            h("td", {}, r.to),
            h("td", {}, r.action),
            h("td", { class: r.from.startsWith("Anywhere") ? "warn-t" : "" }, r.from),
            h("td", {}, r.note),
            h("td", { class: "acts" },
              r.from.startsWith("Anywhere") && !r.v6 && r.action.startsWith("ALLOW")
                ? h("button", { class: "btn small ghost", disabled: !sudoOk, onclick: () => ufwRuleOp("restrict_lan", r) }, "Ev ağına daralt") : null,
              " ",
              h("button", { class: "btn small danger", disabled: !sudoOk, onclick: () => ufwRuleOp("delete", r) }, "Sil"))))))),
        h("p", { class: "muted small" }, "Not: 0.0.0.0'a doğrudan yayınlanan Docker portları UFW'yi atlayabilir; NextLoom katalog uygulamaları Caddy arkasında 127.0.0.1'de çalışır."))),
      ord("ports", card("Dinleyen portlar ve aktif bağlantılar", h("p", { class: "muted small" }, "Yerel = yalnızca sunucunun kendisi; Ağ = diğer cihazlar da erişebilir."),
        h("div", { class: "chips" }, ...s.ports.map((p) => h("span", { class: "chip" }, h("span", { class: "dot " + (p.local ? "on" : "warn") }), p.port + (p.local ? " yerel" : " ağ")))),
        h("h3", { style: "margin-top:14px" }, "Açık oturumlar"),
        s.sessions.length ? h("div", { class: "scroll" }, h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Tür", "Kullanıcı", "Nereden", "Başlangıç"].map((x) => h("th", {}, x)))),
          h("tbody", {}, ...s.sessions.map((x) => h("tr", {}, h("td", {}, x.kind), h("td", {}, x.user), h("td", {}, x.from || "yerel"), h("td", {}, x.since)))))) : h("div", { class: "muted" }, "-"),
        h("h3", { style: "margin-top:14px" }, "Aktif bağlantılar"),
        (s.connections && s.connections.length) ? h("div", { class: "scroll" }, h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Port", "Karşı IP", "Süreç", ""].map((x) => h("th", {}, x)))),
          h("tbody", {}, ...s.connections.slice(0, 25).map((c) => h("tr", {},
            h("td", {}, String(c.port)),
            h("td", {}, document.createTextNode(c.peer)),
            h("td", {}, document.createTextNode(c.proc || "-")),
            h("td", { class: "acts" }, !c.peer.startsWith("127.") && c.peer !== "::1"
              ? h("button", { class: "btn small ghost", disabled: !sudoOk, onclick: () => banOp("ban", c.peer, "") }, "Engelle") : null)))))) : h("div", { class: "muted small" }, "Aktif TCP bağlantısı yok."))),
      f2bCard,
      window.sshKeysCard ? ord("sshkeys", await window.sshKeysCard()) : null);
  $("#secBody").replaceChildren(grid);
  await cardOrder.apply(grid);
}
PAGES.__secRefresh = () => secLoad(true);

/* ---------- Ag ---------- */
PAGES.network = () => { netLoad(); };
async function netLoad() {
  const n = await getJson("/api/network"); if (!n) { $("#netBody").textContent = "Veri alınamadı."; return; }
  const p = n.ping, w = n.wifi, ev = n.wifi_events;
  const wifiBad = ev.counts.beacon_loss + ev.counts.disconnect;
  $("#netMeta").textContent = n.default_dev ? "Çıkış arayüzü: " + n.default_dev : "";
  const cards = [
    card("Bağlantı sağlığı",
      row("Ağ geçidi (router)", n.gateway || "yok"),
      p ? row("Gecikme (ort./en yüksek)", p.avg + " / " + p.max + " ms", p.avg > 30 ? "warn" : "ok") : null,
      p ? row("Paket kaybı", "%" + p.loss, p.loss > 0 ? "bad" : "ok") : null,
      row("DNS çözümleme", n.dns.ok ? n.dns.ms + " ms" : "Başarısız", n.dns.ok ? (n.dns.ms > 300 ? "warn" : "ok") : "bad")),
    w ? card("Wi-Fi",
      row("Ağ adı", w.essid || "-"), row("Sinyal", (w.signal || "-") + " dBm", w.signal && w.signal < -70 ? "warn" : "ok"),
      row("Frekans", (w.freq || "-") + " GHz" + (w.dfs ? " (DFS kanalı)" : ""), w.dfs ? "warn" : null), row("Hız", (w.rate || "-") + " Mb/s"),
      w.dfs ? h("p", { class: "muted small" }, "DFS kanalları radar algılayınca router tarafından değiştirilir ve bağlantı kısa süre kopar. Router'da 5 GHz kanalını 36-48 arasına sabitlemeniz önerilir.") : null)
      : card("Wi-Fi", h("p", { class: "muted" }, "Bu arayüz kablosuz değil.")),
    card("Wi-Fi olayları (7 gün)",
      row("Sinyal kaybı (beacon loss)", String(ev.counts.beacon_loss), ev.counts.beacon_loss > 3 ? "warn" : "ok"),
      row("Bağlantı kopması", String(ev.counts.disconnect), ev.counts.disconnect > 2 ? "warn" : "ok"),
      row("Kanal değişimi", String(ev.counts.channel_switch)),
      wifiBad > 5 ? h("p", { class: "muted small" }, "Sık kopma var: kanalı değiştirmeyi, USB adaptörü güç tasarrufundan çıkarmayı ya da kabloya geçmeyi deneyin. Yardım > Sorun giderme bölümüne bakın.") : null,
      ev.last.length ? h("pre", { class: "log small" }, ev.last.join("\n")) : null),
    card("Arayüzler", h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Ad", "Durum", "Hız", "Adres"].map((x) => h("th", {}, x)))),
      h("tbody", {}, ...n.ifaces.map((i) => h("tr", {}, h("td", {}, i.name), h("td", {}, i.state), h("td", {}, i.speed ? i.speed + " Mb/s" : "-"), h("td", {}, i.addrs.join(", ") || "-")))))),
    card("Tailscale (evin dışından erişim)", row("Konteyner", n.tailscale.state === "running" ? "Çalışıyor" : n.tailscale.state === "missing" ? "Yok" : "Kapalı", n.tailscale.state === "running" ? "ok" : "info"),
      n.tailscale.status ? h("pre", { class: "log small" }, n.tailscale.status) : h("p", { class: "muted small" }, "Servisler sayfasından Tailscale'i başlatın; kurulum adımları Yardım sayfasında.")),
  ];
  const lanCard = window.lanDevicesCard ? await window.lanDevicesCard() : null;
  const direct = window.directLinkCard ? await window.directLinkCard() : null;
  const power = window.wifiPowerCard ? await window.wifiPowerCard() : null;
  const link = window.linkDiagCard ? await window.linkDiagCard() : null;
  const speed = window.speedTestCard ? await window.speedTestCard() : null;
  const keyed = [[cards[0], "health"], [link, "link"], [speed, "speed"], [cards[1], "wifi"], [power, "wifipower"], [cards[2], "events"], [cards[3], "ifaces"], [cards[4], "tailscale"], [direct, "direct"], [lanCard, "lan"]].filter(([node]) => node);
  for (const [node, key] of keyed) node.dataset.ord = key;
  if (lanCard) lanCard.classList.add("wide");
  const grid = h("div", { class: "reorder", "data-reorder": "network" }, ...keyed.map(([node]) => node));
  $("#netBody").replaceChildren(grid);
  await cardOrder.apply(grid);
}

/* ---------- Yedekler ---------- */
let bkExtra = [];   // sifreleme ve medya kartlari: bir kez cizilir, yenilemede ayni dugum kalir (form silinmesin)
PAGES.backups = () => {
  bkExtra = [];
  $("#bkBody").replaceChildren(h("div", { id: "bkAlerts" }), h("div", { id: "bkGrid", class: "reorder", "data-reorder": "backups" }));
  every(bkLoad, 4000);
  if (window.bkEncryptionAndMediaCards) {
    window.bkEncryptionAndMediaCards().then((cards) => {
      bkExtra = cards || [];
      bkLoad();
    });
  }
};
const bkItem = (a) => h("li", {}, h("b", {}, a.name), h("span", { class: "muted small" }, " " + a.paths.join(", ")),
  a.skipped.length ? h("div", { class: "muted small" }, h("span", {}, "Yedeğe girmeyen:"), " " + a.skipped.join(", ")) : null);
async function bkLoad() {
  const b = await getJson("/api/backups"); if (!b) return;
  const mig = await getJson("/api/backups/migrate/status") || { state: "none" };
  const trial = await getJson("/api/backups/test");
  const inc = await getJson("/api/backups/inc");
  const grid = $("#bkGrid"); if (!grid || cardOrder.busy()) return;   // surukleme sirasinda liste yenilenmesin
  const running = b.job.state === "running";
  $("#bkRun").disabled = running; $("#bkRun").textContent = running ? "Yedekleniyor..." : "Şimdi yedekle";
  $("#bkMeta").textContent = b.items.length ? `${b.items.length} yedek, ${fmtSize(b.total)}` : "Henüz yedek yok";
  const ret = h("select", { onchange: async (e) => { await postJson("/api/backups/settings", { retention: +e.target.value }); toast("Kaydedildi"); } },
    ...[3, 7, 14, 30].map((n) => h("option", { value: n, selected: n === b.retention }, n + " yedek")));
  const auto = h("input", { type: "checkbox", checked: b.auto_backup, onchange: async (e) => { await postJson("/api/backups/settings", { auto_backup: e.target.checked }); toast(e.target.checked ? "Otomatik yedek açıldı" : "Otomatik yedek kapatıldı"); } });
  $("#bkAlerts").replaceChildren(...[
    b.job.state === "error" ? h("div", { class: "alert bad" }, h("span", { class: "dot bad" }), h("b", {}, "Son yedek başarısız"), h("span", { class: "muted" }, b.job.error)) : null,
    (b.job.warnings || []).length ? h("div", { class: "alert warn" }, h("span", { class: "dot warn" }), h("b", {}, "Son yedek uyarıları"), ...b.job.warnings.map((w) => h("span", { class: "muted" }, w))) : null].filter(Boolean));
  await cardOrder.sync(grid, [
    ord("schedule", card("Zamanlama", h("label", { class: "inline" }, auto, " Otomatik yedekle, her gece saat "), h("select", { "aria-label": "Yedek saati", onchange: async (e) => { const r = await postJson("/api/backups/settings", { auto_hour: +e.target.value }); toast(r.ok ? "Kaydedildi" : r.error || "Başarısız"); } }, ...Array.from({ length: 24 }, (_, i) => h("option", { value: i, selected: i === b.auto_hour }, String(i).padStart(2, "0") + ":00"))),
      h("label", { class: "inline" }, "Saklanacak yedek sayısı: ", ret),
      h("p", { class: "muted small" }, "Yedekler " + b.dir + " klasöründe tutulur (yalnızca sizin kullanıcınız okuyabilir). Bu klasör sunucunun diskindedir; sunucu bozulursa kaybolur. Önemli yedekleri düzenli olarak indirip başka yere saklayın.")), true),
    ord("files", card("Yedek dosyaları", h("div", { class: "scroll" }, h("table", { class: "mini" }, h("thead", {}, h("tr", {}, ...["Ad", "Boyut", "Tarih", ""].map((x) => h("th", {}, x)))),
      h("tbody", {}, ...(b.items.length ? b.items.map((it) => h("tr", {}, h("td", {}, it.name, it.name.endsWith(".enc") ? [" ", badge("ok", "şifreli")] : null), h("td", {}, fmtSize(it.size)), h("td", {}, fmtTime(it.mtime)),
        h("td", { class: "acts" },
          h("button", { class: "btn small ghost", onclick: () => bkInspect(it.name) }, "İçerik / Geri yükle"), " ",
          it.name.endsWith(".enc") ? null : [h("button", { class: "btn small ghost", onclick: () => bkMigrate(it.name) }, "Tamamını geri yükle"), " "],
          h("button", { class: "btn small", onclick: () => bkDownload(it.name) }, "İndir"), " ",
          h("button", { class: "btn small danger", onclick: () => bkDelete(it.name) }, "Sil")))) : [h("tr", {}, h("td", { colspan: 4, class: "muted" }, "Henüz yedek yok."))]))))), true),
    trial && window.backupTestCard ? ord("test", window.backupTestCard(trial), true) : null,
    inc && window.backupIncCard ? ord("incremental", window.backupIncCard(inc), true) : null,
    ord("move", bkMoveCard(mig), true),
    ord("remote", bkRemoteCard(b), true),
    ord("includes", card("Bu yedekte neler var?",
      h("b", {}, "Servis ayarları ve panel"), h("ul", { class: "list" }, ...b.includes.map((p) => h("li", {}, p))),
      (b.services || []).length ? [h("b", {}, "Temel servislerin verisi"), h("ul", { class: "list" }, ...b.services.map(bkItem))] : null,
      h("b", {}, "Uygulamalar sayfasından kurulan uygulamalar"),
      (b.apps || []).length ? h("ul", { class: "list" }, ...b.apps.map(bkItem))
        : h("p", { class: "muted small" }, "Katalogdan kurulu uygulama yok."),
      h("p", { class: "muted small" }, "Bu servisler ve verisi olan uygulamalar, verileri tutarlı kopyalanabilsin diye yedek sırasında kısa süre durdurulur ve hemen yeniden başlatılır."),
      h("p", { class: "muted small" }, "Yedek; parola kasası veritabanını, Caddy sertifika anahtarlarını ve Samba parolasını (.env) içerir. İndirmek için panel parolası gerekir; dosyayı güvenli bir yerde saklayın. Geri yükleme adımları Yardım > Yedekleme bölümündedir.")), true),
    ord("excludes", card("Bu yedekte neler YOK?", h("ul", { class: "list" }, ...(b.excludes || []).map((x) => h("li", {}, h("b", {}, x.path), h("div", { class: "muted small" }, x.why)))),
      h("p", { class: "muted small" }, "Bunlar büyük olduğu için yedeğe bilerek alınmaz. Fotoğraflarınızı ve önemli dosyalarınızı ayrıca harici bir diske ya da başka bir bilgisayara kopyalayın (ör. Samba ağ sürücüsünden sürükleyip bırakarak).")), true),
    ...bkExtra].filter(Boolean));
}
let bkUploadText = "";
function bkUpload(file) {
  const x = new XMLHttpRequest(), fd = new FormData(); fd.append("file", file, file.name);
  x.open("POST", "/api/backups/upload");
  x.upload.onprogress = (e) => { bkUploadText = `${file.name}: %${Math.round(100 * e.loaded / e.total)}`; const el = $("#bkUpText"); if (el) el.textContent = bkUploadText; };
  x.onloadend = () => {
    let r = {}; try { r = JSON.parse(x.responseText); } catch {}
    bkUploadText = ""; toast(x.status === 200 ? "Yedek yüklendi: " + r.name : r.error || "Yedek yüklenemedi"); bkLoad();
  };
  x.send(fd);
}
function bkMoveCard(mig) {
  const inp = h("input", { type: "file", accept: ".gz,.tar,.enc", style: "display:none", onchange: (e) => { if (e.target.files[0]) bkUpload(e.target.files[0]); } });
  const label = { running: "Geri yükleme sürüyor. Panel bir süre kapanıp açılabilir.", done: "Son geri yükleme tamamlandı.", error: "Son geri yükleme başarısız ya da eksik." }[mig.state];
  return card("Başka sunucudan geri yükleme",
    h("p", { class: "muted small" }, "Bilgisayarınıza indirdiğiniz yedeği yükleyin, ardından listede 'Tamamını geri yükle'ye basın. Kullanıcı adı farklıysa yollar otomatik çevrilir. Mevcut dosyalar silinmez, kenara taşınır."),
    inp, h("button", { class: "btn small", onclick: () => inp.click() }, "Yedek yükle"), " ", h("span", { class: "muted small", id: "bkUpText" }, bkUploadText),
    label ? h("p", {}, h("b", {}, label)) : null,
    label ? h("pre", { class: "mono small", style: "max-height:220px;overflow:auto;white-space:pre-wrap" }, mig.log || "") : null);
}
async function bkMigrate(name) {
  toast("Yedek inceleniyor...");
  const plan = await getJson(`/api/backups/${encodeURIComponent(name)}/plan`);
  if (!plan || !plan.services) { toast("Yedek incelenemedi."); return; }
  const picks = plan.services.map((s) => h("select", { "aria-label": s }, ...[["run", "Çalışsın"], ["stop", "Kapalı kalsın"], ["skip", "Kurma"]].map(([v, l]) =>
    h("option", { value: v, selected: v === (plan.default_services.includes(s) ? "run" : "stop") }, l))));
  const ans = await modal("Tamamını geri yükle", [
    h("p", { class: "muted small" }, `Yedekteki kullanıcı: ${plan.old_user}. Başlatılacak servisleri seçin. Panel parolası yedekteki eski parolaya döner.`),
    plan.photos_missing ? h("p", { class: "muted small" }, "Immich fotoğrafları yedekte yok; /depo/photos boşken Immich açılmayabilir.") : null,
    ...plan.services.map((s, i) => h("label", { class: "inline" }, picks[i], " " + s)),
  ], [{ label: "Vazgeç", value: "no" }, { label: "Devam", value: "ok", kind: "danger" }]);
  const pick = (v) => plan.services.filter((s, i) => picks[i].value === v);
  const services = pick("run"), stopped = pick("stop");
  if (ans !== "ok" || !(services.length || stopped.length)) return;
  const pw = await askPassword("Geri yüklemeyi başlat", "Servisler durdurulacak ve yedekteki veriler yerine konacak.");
  if (!pw) return;
  const r = await postJson(`/api/backups/${encodeURIComponent(name)}/migrate`, { services, stopped, password: pw });
  toast(r.ok ? "Geri yükleme başladı" : r.error || "Başlatılamadı");
  bkLoad();
}
async function bkDownload(name) {
  const pw = await askPassword("Yedeği indir", "Yedek hassas veriler içerir. Devam etmek için panel parolanızı girin."); if (!pw) return;
  const r = await postJson("/api/backups/token", { name, password: pw });
  if (!r.ok) { toast(r.error || "İzin verilmedi"); return; }
  location.assign("/api/backups/download?token=" + encodeURIComponent(r.token));
}
async function bkDelete(name) { if (await confirmBox(name + " silinsin mi?", "Yedek kalıcı olarak silinir.", "Sil")) { await postJson("/api/backups/delete", { name }); bkLoad(); } }
function bkRemoteCard(b) {
  const rem = b.remote || { mode: "", retention: 7 };
  const sync = b.sync || { state: "idle" };
  const syncing = sync.state === "running";
  const desc = rem.mode === "usb"
    ? `USB disk (UUID: ${rem.uuid}) · klasör: ${rem.subdir} · son ${rem.retention} yedek`
    : rem.mode === "sftp"
      ? `SFTP: ${rem.user}@${rem.host}:${rem.port} → ${rem.remote_dir} · son ${rem.retention} yedek`
      : "Kapalı (yedekler yalnızca bu diskte tutulur)";
  const syncBadge = sync.state === "error" ? badge("bad", "Hata: " + (sync.error || ""))
    : syncing ? badge("info", "Eşitleniyor...")
    : sync.at ? badge("ok", `Son eşitleme: ${fmtTime(sync.at)} (${sync.copied || 0} yeni)`) : null;
  return card("Harici / uzak kopya",
    h("p", {}, desc),
    syncBadge ? h("p", {}, syncBadge) : null,
    h("div", { class: "row-gap wrap" },
      h("button", { class: "btn small primary", onclick: () => bkRemoteModal(rem) }, "Uzak hedefi ayarla"),
      rem.mode ? h("button", { class: "btn small", onclick: async () => { toast("Sınanıyor..."); const r = await postJson("/api/backups/remote/test", {}); toast(r.ok ? (r.info || "Bağlantı tamam") : (r.error || "Başarısız")); } }, "Bağlantıyı sına") : null,
      rem.mode ? h("button", { class: "btn small", disabled: syncing, onclick: async () => { const r = await postJson("/api/backups/remote/sync", {}); toast(r.ok ? "Eşitleme başladı" : (r.error || "Başlatılamadı")); bkLoad(); } }, syncing ? "Eşitleniyor..." : "Şimdi eşitle") : null));
}
async function bkRemoteModal(rem) {
  const drivesRes = await getJson("/api/backups/drives") || { drives: [] };
  const mode = h("select", {}, ...[["", "Kapalı"], ["usb", "Harici USB / ikinci disk"], ["sftp", "Uzak sunucu (SFTP / SSH)"]].map(([v, l]) => h("option", { value: v, selected: (rem.mode || "") === v }, l)));
  const drvSel = h("select", {}, ...(drivesRes.drives.length
    ? drivesRes.drives.map((d) => h("option", { value: d.uuid, selected: rem.uuid === d.uuid }, `${d.target} (${d.source} · ${d.avail} boş)`))
    : [h("option", { value: rem.uuid || "" }, rem.uuid ? `Kayıtlı UUID: ${rem.uuid}` : "Bağlı harici disk bulunamadı")]));
  const subdir = h("input", { type: "text", value: rem.subdir || "nextloom-backups", placeholder: "nextloom-backups" });
  const host = h("input", { type: "text", value: rem.host || "", placeholder: "192.168.1.200 veya nas.local" });
  const port = h("input", { type: "number", value: rem.port || 22, min: "1", max: "65535" });
  const user = h("input", { type: "text", value: rem.user || "", placeholder: "backup" });
  const rdir = h("input", { type: "text", value: rem.remote_dir || "", placeholder: "/volume1/nextloom-backups" });
  const ret = h("input", { type: "number", value: rem.retention || 7, min: "1", max: "60" });
  const pubPre = h("pre", { class: "log small" }, "SSH genel anahtarı alınıyor...");
  const usbBox = h("div", {}, h("label", { class: "fld" }, h("span", {}, "Harici disk"), drvSel), h("label", { class: "fld" }, h("span", {}, "Diskteki alt klasör"), subdir));
  const sftpBox = h("div", {},
    h("label", { class: "fld" }, h("span", {}, "Sunucu adresi"), host),
    h("label", { class: "fld" }, h("span", {}, "SSH portu"), port),
    h("label", { class: "fld" }, h("span", {}, "SSH kullanıcı adı"), user),
    h("label", { class: "fld" }, h("span", {}, "Uzak klasör"), rdir),
    h("p", { class: "muted small" }, "Bu sunucunun genel SSH anahtarı (uzak makinede ~/.ssh/authorized_keys dosyasına ekleyin):"),
    pubPre);
  const syncVis = () => {
    usbBox.hidden = mode.value !== "usb";
    sftpBox.hidden = mode.value !== "sftp";
    if (mode.value === "sftp" && pubPre.textContent.startsWith("SSH")) {
      getJson("/api/backups/sshkey").then((k) => { pubPre.textContent = (k && k.pubkey) || "Anahtar alınamadı."; });
    }
  };
  mode.onchange = syncVis;
  syncVis();
  const ok = await modal("Harici / uzak yedek ayarı", [
    h("label", { class: "fld" }, h("span", {}, "Hedef türü"), mode),
    usbBox, sftpBox,
    h("label", { class: "fld" }, h("span", {}, "Uzak hedefte saklanacak yedek sayısı"), ret),
  ], [{ label: "Vazgeç", value: "no" }, { label: "Kaydet", value: "ok", kind: "primary" }]);
  if (ok !== "ok") return;
  const pw = await askPassword("Uzak yedek ayarını kaydet", "Değişikliği onaylamak için panel parolanızı girin.");
  if (!pw) return;
  const payload = { mode: mode.value, retention: +ret.value, uuid: drvSel.value, subdir: subdir.value, host: host.value, port: +port.value, user: user.value, remote_dir: rdir.value, password: pw };
  const r = await postJson("/api/backups/remote", payload);
  toast(r.ok ? "Kaydedildi" : (r.error || "Kaydedilemedi"));
  if (r.ok) bkLoad();
}
async function bkInspect(name, dkey = "") {
  const qs = dkey ? "?key=" + encodeURIComponent(dkey) : "";
  const r = await api(`/api/backups/${encodeURIComponent(name)}/contents${qs}`).catch(() => null);
  const res = r && r.ok ? await r.json().catch(() => null) : null;
  if (!res) {
    if (name.endsWith(".enc") && !dkey) {
      const kInp = h("input", { type: "password", placeholder: "Şifre çözme anahtarı / parolası", autocomplete: "off" });
      const ans = await modal("Şifreli yedek anahtarı", [
        h("p", { class: "muted small" }, "Arşiv sunucudaki mevcut anahtarla açılamadı. Başka sunucuya ait bir anahtarınız varsa girin."),
        kInp,
      ], [{ label: "Vazgeç", value: "no" }, { label: "Aç", value: "ok", kind: "primary" }]);
      if (ans === "ok" && kInp.value) return bkInspect(name, kInp.value);
      return;
    }
    toast("Arşiv içeriği okunamadı.");
    return;
  }
  const units = res.units || [];
  const restoreUnit = async (u) => {
    const dlg = $("#dlg"); if (dlg && dlg.open) dlg.close("restore");
    if (!(await confirmBox(`${u.label} geri yüklensin mi?`, `${name} arşivinden yalnızca "${u.label}" geri yüklenir. Mevcut dosyalar kenara alınır ve ilgili servis durdurulup yeniden başlatılır.`, "Geri yükle", "danger"))) return;
    const pw = await askPassword(`Geri yükle: ${u.label}`, "Bu işlem mevcut servis verisini arşivdeki kopyayla değiştirir.");
    if (!pw) return;
    toast("Geri yükleniyor...");
    const r2 = await postJson(`/api/backups/${encodeURIComponent(name)}/restore`, { unit: u.id, password: pw, decrypt_key: dkey || undefined });
    toast(r2.ok ? `${u.label} geri yüklendi (${r2.files} öğe)` : (r2.error || "Geri yükleme başarısız"));
  };
  const body = units.length ? [
    h("p", { class: "muted small" }, "Arşivdeki birimler aşağıdadır. Tüm diski ezmeden yalnızca bozulan tek bir uygulamayı veya ayarı geri yükleyebilirsiniz."),
    ...units.map((u) => h("div", { class: "check" },
      h("div", {}, h("b", {}, u.label), h("div", { class: "muted small" }, `${u.files} öğe · ${fmtSize(u.bytes)}`)),
      h("button", { type: "button", class: "btn small danger", onclick: () => restoreUnit(u) }, "Geri yükle"))),
  ] : [h("p", { class: "muted" }, "Tanınan geri yükleme birimi bulunamadı.")];
  await modal(`${name} içeriği`, body, [{ label: "Kapat", value: "x" }]);
}

/* ---------- Etkinlik ---------- */
const AUDIT_LABELS = { "giris.basarili": "Giriş yapıldı", "giris.basarisiz": "Başarısız giriş", cikis: "Çıkış yapıldı", "servis.start": "Servis başlatıldı", "servis.stop": "Servis durduruldu",
  "servis.restart": "Servis yeniden başlatıldı", "guc.reboot": "Sunucu yeniden başlatıldı", "guc.poweroff": "Sunucu kapatıldı", "dosya.yukle": "Dosya yüklendi", "dosya.mkdir": "Klasör oluşturuldu",
  "dosya.delete": "Silindi", "dosya.rename": "Yeniden adlandırıldı", "ayar.panel_parolasi": "Panel parolası değişti", "ayar.linux_parolasi": "Sunucu kullanıcı parolası değişti",
  "ayar.samba_parolasi": "Samba parolası değişti", "ayar.samba": "Samba ayarları değişti", "ayar.oturumlar_kapatildi": "Diğer oturumlar kapatıldı", "ayar.oturum_kapatildi": "Bir oturum kapatıldı", "ayar.servis_parolasi": "Servis parolası değişti", "yedek.olusturuldu": "Yedek alındı", "yedek.silindi": "Yedek silindi",
  "yedek.indirme_izni": "Yedek indirme izni", "yedek.ayar": "Yedek ayarı", "yedek.hata": "Yedek hatası", "docker.temizlik": "Docker temizliği",
  "sistem.start": "Sistem servisi başlatıldı", "sistem.stop": "Sistem servisi durduruldu", "sistem.restart": "Sistem servisi yeniden başlatıldı", "sistem.enable": "Servis açılışa eklendi", "sistem.disable": "Servis açılıştan çıkarıldı",
  "guc.zamanla": "Zamanlı güç işlemi", "guc.zamanlama_iptal": "Zamanlı güç işlemi iptal",
  "otomatik_yeniden_baslat.ayar": "Otomatik yeniden başlatma ayarı", "otomatik_yeniden_baslat.bekliyor": "Otomatik yeniden başlatma bekliyor", "otomatik_yeniden_baslat.baslat": "Otomatik yeniden başlatma başladı",
  "otomatik_yeniden_baslat.iptal": "Otomatik yeniden başlatma iptal", "otomatik_yeniden_baslat.atlandi": "Otomatik yeniden başlatma atlandı", "otomatik_yeniden_baslat.bekleyen_iptal": "Bekleyen yeniden başlatma iptal edildi",
  "yedek.uzak_ayar": "Uzak yedek ayarı", "yedek.uzak_esitle": "Uzak yedek eşitlendi", "yedek.uzak_hata": "Uzak yedek hatası", "yedek.geri_yukle": "Yedekten geri yükleme",
  "guvenlik.ufw": "UFW durumu değişti", "guvenlik.ufw_ekle": "UFW kuralı eklendi", "guvenlik.ufw_sil": "UFW kuralı silindi", "guvenlik.ufw_daralt": "UFW ev ağına daraltıldı",
  "guvenlik.ip_engelle": "IP engellendi", "guvenlik.ip_ac": "IP engeli kaldırıldı", "servis.ayar": "Servis ayarı kaydedildi", "servis.ayar_uygula": "Servis ayarı uygulandı",
  "islem.sonlandir": "İşlem sonlandırıldı", "islem.oncelik": "İşlem önceliği değişti", "zamanlayici.enable": "Zamanlayıcı açıldı", "zamanlayici.disable": "Zamanlayıcı kapatıldı", "zamanlayici.start": "Zamanlayıcı çalıştırıldı",
  "giris.2fa_basarisiz": "Başarısız 2FA girişi", "giris.kurtarma_kodu": "Kurtarma koduyla giriş", "ayar.2fa_etkin": "2FA etkinleştirildi", "ayar.2fa_kapali": "2FA kapatıldı", "ayar.2fa_kurtarma": "2FA kurtarma kodları yenilendi",
  "ayar.durum_anahtari_yenile": "Sunucu durum anahtarı yenilendi", "guc.ups_ayar": "UPS pil koruması ayarı", "guc.ups_iptal": "UPS kapatması iptal edildi", "guc.pil_siniri": "Pil şarj sınırı ayarlandı",
  "guc.islemci_profili": "CPU güç profili değişti", "guc.kapak_ayari": "Dizüstü kapak ayarı değişti", "guc.elektrik_kesildi": "Elektrik kesildi (pilde)", "guc.elektrik_geldi": "Şebeke gücü geri geldi",
  "guc.ups_konteyner_durdur": "Düşük pil: servisler durduruldu", "guc.ups_kapanma": "Düşük pil: güvenli kapatma", "sistem.smart_test": "SMART disk testi başlatıldı",
  "sistem.cron_ekle": "Cron görevi eklendi", "sistem.cron_toggle": "Cron görevi durumu değişti", "sistem.cron_delete": "Cron görevi silindi",
  "dosya.duzenle": "Dosya düzenlendi", "dosya.move": "Dosya taşındı", "dosya.copy": "Dosya kopyalandı", "dosya.toplu_sil": "Toplu silme", "dosya.arsiv_ac": "Arşiv çıkarıldı",
  "dosya.paylas": "Dosya paylaşım bağlantısı", "dosya.paylas_iptal": "Paylaşım iptal edildi", "servis.kabuk": "Konteyner kabuğu açıldı", "servis.geri_al": "Servis önceki sürüme döndü",
  "docker.volume_sil": "Docker volume silindi", "katalog.ozel_kur": "Özel uygulama kuruldu", "katalog.ozel_kaldir": "Özel uygulama kaldırıldı",
  "ag.alan_adi_ekle": "Yerel alan adı eklendi", "ag.alan_adi_sil": "Yerel alan adı silindi", "ag.alan_adi_hata": "Yerel alan adı ayarlanamadı", "ag.alan_adi_esitle": "Yerel alan adları güncellendi", "ag.cihaz_etiket": "Ağ cihazı etiketlendi", "ag.cihaz_sil": "Ağ cihazı silindi", "ag.cihaz_temizle": "Çevrimdışı ağ cihazları temizlendi", "ag.cihaz_geri_yukle": "Gizli ağ cihazları geri yüklendi", "ag.wol": "Wake-on-LAN paketi", "ag.wifi_guc": "Wi-Fi güç tasarrufu", "katalog.proje_kur": "Proje kuruldu", "katalog.proje_guncelle": "Proje güncellendi", "katalog.proje_hata": "Proje kurulamadı", "dosya.disk_ekle": "Dosyalar'a disk eklendi", "dosya.disk_kaldir": "Dosyalar'dan disk kaldırıldı", "ag.wifi_yeniden": "Wi-Fi yeniden bağlanma",
  "guvenlik.ssh_anahtar_ekle": "SSH anahtarı eklendi", "guvenlik.ssh_anahtar_sil": "SSH anahtarı silindi", "yedek.sifreleme": "Yedek şifreleme ayarı",
  "yedek.anahtar_indir": "Yedek şifreleme anahtarı indirildi", "yedek.medya_ayar": "Medya eşitleme ayarı", "yedek.medya_esitle": "Medya eşitleme tamamlandı", "yedek.yukle": "Yedek yüklendi", "yedek.tasima": "Yedekten tam geri yükleme", "sunucu.anahtar": "Sunucu durum anahtarı güncellendi" };
PAGES.audit = async () => {
  const rows = await getJson("/api/audit?limit=300"); if (!rows) return;
  $("#auBody").replaceChildren(...(rows.length ? rows.map((r) => h("tr", {}, h("td", {}, fmtTime(r.t)), h("td", {}, AUDIT_LABELS[r.action] || r.action), h("td", { class: "wrap" }, r.detail || ""), h("td", {}, r.device || "-"), h("td", {}, r.ip)))
    : [h("tr", {}, h("td", { colspan: 5, class: "muted" }, "Henüz kayıt yok."))]));
};

/* ---------- Ayarlar ---------- */
PAGES.settings = async () => {
  const info = await getJson("/api/settings/info") || {};
  const field = (label, type, ph, ac) => { const i = h("input", { type, placeholder: ph || "", autocomplete: ac || "off" }); return [h("label", { class: "fld" }, h("span", {}, label), i), i]; };
  const msg = () => h("p", { class: "err", role: "alert" });

  // panel parolasi
  const [l1, cur] = field("Mevcut panel parolası", "password", "", "current-password");
  const [l2, nw] = field("Yeni panel parolası (en az 10 karakter)", "password", "", "new-password");
  const [l3, nw2] = field("Yeni parola (tekrar)", "password", "", "new-password");
  const m1 = msg();
  const b1 = h("button", { class: "btn primary", type: "button", onclick: async () => {
    m1.textContent = ""; if (nw.value !== nw2.value) { m1.textContent = "Parolalar eşleşmiyor."; return; }
    const r = await postJson("/api/settings/panel-password", { current: cur.value, new: nw.value });
    if (r.ok) { toast("Panel parolası değişti. Diğer oturumlar kapatıldı."); cur.value = nw.value = nw2.value = ""; } else m1.textContent = r.error || "Başarısız.";
  } }, "Panel parolasını değiştir");

  // linux parolasi
  const [l4, pp] = field("Panel parolası (doğrulama)", "password", "", "current-password");
  const [l5, lp] = field("Yeni sunucu parolası (en az 8 karakter)", "password", "", "new-password");
  const m2 = msg();
  const b2 = h("button", { class: "btn primary", type: "button", onclick: async () => {
    m2.textContent = ""; if (!(await confirmBox("Sunucu parolası değişsin mi?", `"${info.linux_user}" kullanıcısının parolası değişir. SSH, Uzak Masaüstü ve Cockpit için yeni parola gerekir.`, "Değiştir", "danger"))) return;
    const r = await postJson("/api/settings/linux-password", { panel_password: pp.value, new: lp.value });
    if (r.ok) { toast("Sunucu parolası değişti"); pp.value = lp.value = ""; } else m2.textContent = r.error || "Başarısız.";
  } }, "Sunucu parolasını değiştir");


  const rev = h("button", { class: "btn", onclick: async () => { const r = await postJson("/api/settings/revoke-sessions", {}); toast(r.ok ? r.closed + " oturum kapatıldı" : "Başarısız"); PAGES.settings(); } }, "Diğer oturumları kapat");

  $("#setBody").replaceChildren(h("div", { class: "grid2", "data-reorder": "settings" }, ...[
    ord("panelpw", card("Panel parolası", h("p", { class: "muted small" }, "Panele girişte kullandığınız parola. Değişince diğer tüm oturumlar kapanır."), l1, l2, l3, m1, b1)),
    ord("linuxpw", card("Sunucu kullanıcı parolası", h("p", { class: "muted small" }, `Kullanıcı: ${info.linux_user || "-"}. SSH, Uzak Masaüstü (RDP) ve Cockpit girişi için geçerlidir.`), l4, l5, m2, b2,
      h("p", { class: "muted small" }, "Kullanıcı adı panelden değiştirilemez: panel, otomatik giriş, Samba ve Docker yolları bu ada bağlıdır. Güvenli adımlar için Yardım > Hesap yönetimi bölümüne bakın."))),
    ord("sessions", card("Oturumlar", row("Açık oturum sayısı", String(info.sessions ?? "-")), ...sessionRows(info.session_list || []), h("p", { class: "muted small" }, "Oturumlar 12 saat sonra kendiliğinden kapanır. Tanımadığınız bir cihaz görürseniz oturumunu kapatın ve panel parolasını değiştirin."), rev)),
    window.totpCard ? ord("totp", await window.totpCard()) : null,
    ord("cert", await certCard()),
    ord("appearance", appearanceCard()), ord("power", powerCard()), window.hwPowerCard ? ord("hwpower", await window.hwPowerCard(() => PAGES.settings())) : null,
    ord("autoupdate", await autoUpdateCard()), ord("autoreboot", await autoRebootCard()), ord("notify", await notifyCard()),
    window.exportCard ? ord("export", await window.exportCard()) : null,
    window.statusPageCard ? ord("statuspage", await window.statusPageCard()) : null,
    window.viewerCard ? ord("viewer", await window.viewerCard()) : null,
    window.mcpCard ? ord("mcp", await window.mcpCard()) : null,
    window.confverCard ? ord("confver", await window.confverCard()) : null,
    window.fileverCard ? ord("filever", await window.fileverCard()) : null,
    window.drCard ? ord("dr", window.drCard()) : null].filter(Boolean)));
  makeCollapsible($("#setBody"));
  await cardOrder.apply($("#setBody .grid2"));
};

/* Ayarlar kartlari: tek sutunlu liste; basliga tiklayinca acilir/kapanir, durum bu tarayicida hatirlanir (varsayilan: kapali) */
const SET_SUB = () => Object.fromEntries(Object.entries({
  "Panel parolası": T("Panele giriş parolanızı değiştirin", "Change the password you use to log in to the panel"),
  "Salt okunur kullanıcı": T("Ailenize ya da arkadaşınıza yalnızca izleme izni verin", "Give family or a friend a view-only login"),
  "Yapay zeka erişimi (MCP)": T("Claude gibi araçlar sunucunun durumunu okuyabilsin", "Let tools like Claude read the server's status"),
  "Ayar sürümleri": T("Ayarların eski hallerine bakın ve geri dönün", "See earlier versions of settings and roll back"),
  "Servis dosyası sürümleri": T("docker-compose.yml, Caddyfile ve smb.conf'un eski halleri", "Earlier versions of docker-compose.yml, Caddyfile and smb.conf"),
  "Felaket kurtarma belgesi": T("Sunucuyu sıfırdan geri kurmak için yazdırılabilir özet", "Printable summary for rebuilding the server"),
  "Sunucu kullanıcı parolası": T("SSH, Uzak Masaüstü ve Cockpit girişi", "SSH, Remote Desktop and Cockpit login"),
  "Oturumlar": T("Panele giren cihazlar; tanımadığınızı kapatın", "Devices logged in to the panel; close any you do not know"),
  "İki faktörlü doğrulama (2FA / TOTP)": T("Authenticator uygulamasıyla 6 haneli ek doğrulama", "6-digit authenticator verification on login"),
  "Cihaza sertifika kur (Android / iPhone)": T("Telefondaki 'bağlantı gizli değil' uyarısını kaldırır", "Removes the 'connection is not private' warning on a phone"),
  "Görünüm ve dil": T("Tema, renk, yoğunluk, açılış sayfası, dil", "Theme, colour, density, start page, language"),
  "Güç": T("Sunucuyu kapat / yeniden başlat ya da zamanla", "Shut down / restart the server or schedule it"),
  "Donanım ve UPS pil koruması": T("Elektrik kesintisi, pil şarj sınırı, işlemci profili ve kapak", "Power outage protection, battery limit, CPU profile and lid"),
  "Boşta otomatik yeniden başlatma": T("Seçtiğiniz gün ve saatte, sunucu boştaysa", "On the days and time you pick, if the server is idle"),
  "Uyarı eşikleri ve bildirimler": T("Ne zaman uyarılsın, telefona bildirim gitsin mi", "When to warn and whether to notify your phone"),
  "Dışa aktarma (Prometheus / Home Assistant)": T("Sunucu verilerini Grafana'ya veya akıllı eve aktarın", "Send server data to Grafana or your smart home"),
  "Durum sayfası": T("Girişsiz, salt okunur çalışıyor/kapalı sayfası", "Public read-only up/down page, no login"),
}).map(([k, v]) => [tr(k), v]));   // basliklar h() ile cevrilmis olabilir
function makeCollapsible(root) {
  const subs = SET_SUB();
  const cards = [...root.querySelectorAll(".card.sect")].filter((c) => c.firstElementChild && c.firstElementChild.tagName === "H3");
  const set = (c, open, save = true) => { c.classList.toggle("open", open); c._head.setAttribute("aria-expanded", open ? "true" : "false"); if (save) store.set(c._key, open ? "1" : "0"); };
  for (const c of cards) {
    const rest = [...c.children].slice(1), title = c.firstElementChild, name = title.textContent; c._key = "hl_sect_" + name;
    const head = h("div", { class: "sect-head", role: "button", tabindex: "0" }, h("div", { class: "sect-text" }, title, subs[name] ? h("p", { class: "sect-sub" }, subs[name]) : null));
    const body = h("div", { class: "sect-body" }, ...rest);
    c.replaceChildren(head, body); c._head = head; c.classList.add("collapsible");
    head.onclick = () => set(c, !c.classList.contains("open"));
    head.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); head.onclick(); } };
    set(c, store.get(c._key) === "1", false);
  }
  root.prepend(h("div", { class: "set-tools" }, h("button", { class: "btn ghost small", type: "button", onclick: () => cards.forEach((c) => set(c, true)) }, "Tümünü aç"),
    h("button", { class: "btn ghost small", type: "button", onclick: () => cards.forEach((c) => set(c, false)) }, "Tümünü kapat")));
}

function ago(t) {
  if (!t) return "-"; const d = Math.max(0, Date.now() / 1000 - t);
  return d < 60 ? "az önce" : d < 3600 ? Math.floor(d / 60) + " dk önce" : d < 86400 ? Math.floor(d / 3600) + " sa önce" : fmtTime(t);
}
function sessionRows(list) {
  return list.map((s) => h("div", { class: "check sess" },
    h("div", { class: "grow" }, h("b", {}, s.device + (s.current ? " (bu cihaz)" : "")),
      h("div", { class: "muted small" }, "Adres: " + s.ip + " · Giriş: " + fmtTime(s.login) + " · Son işlem: " + ago(s.seen))),
    s.current ? badge("ok", "Bu oturum") : h("button", { class: "btn small danger", onclick: async () => {
      const r = await postJson("/api/settings/revoke-session", { id: s.id }); toast(r.ok ? "Oturum kapatıldı" : r.error || "Başarısız"); PAGES.settings();
    } }, "Kapat")));
}

async function certCard() {
  const [ca, qrRes] = await Promise.all([getJson("/api/ca-info"), getJson("/api/ca-qr")]);
  if (!ca || !ca.ok) return null;
  const steps = {
    iphone: [T("Aşağıdaki 'Sertifikayı indir' düğmesine Safari'den basın ve 'İzin ver' deyin.", "Tap the 'Download certificate' button below in Safari and choose 'Allow'."),
      T("Ayarlar > Genel > VPN ve Aygıt Yönetimi > NextLoom/Caddy Local Authority profilini yükleyin.", "Settings > General > VPN & Device Management > install the NextLoom/Caddy Local Authority profile."),
      T("Ayarlar > Genel > Hakkında > Sertifika Güven Ayarları'nda sertifikayı açın.", "Settings > General > About > Certificate Trust Settings > turn the certificate on.")],
    android: [T("Aşağıdaki 'Sertifikayı indir' düğmesine Chrome'dan basın (NextLoom-Caddy-CA.crt dosyası iner).", "Tap the 'Download certificate' button below in Chrome (the NextLoom-Caddy-CA.crt file downloads)."),
      T("Ayarlar > Güvenlik ve gizlilik > Diğer güvenlik ayarları > Şifreleme ve kimlik bilgileri > Sertifika yükle > CA sertifikası'nı açın (menü adı marka/sürüme göre değişir; arama kutusuna 'sertifika' yazın).", "Settings > Security & privacy > More security settings > Encryption & credentials > Install a certificate > CA certificate (the menu name varies by brand/version; search 'certificate' in Settings)."),
      T("'Yine de yükle' uyarısını onaylayıp indirilen dosyayı seçin.", "Confirm the 'Install anyway' warning and pick the downloaded file.")],
  };
  const list = h("ol", { class: "steps" }); const show = (k) => list.replaceChildren(...steps[k].map((x) => h("li", {}, h("span", {}, x))));
  const dev = /Android/i.test(navigator.userAgent) ? "android" : "iphone"; show(dev);
  const qrBox = qrRes ? h("div", { class: "qr-pair", style: "margin-top:12px" },
    h("div", { class: "qr-card" }, h("img", { src: qrRes.ca_qr, alt: "CA QR", class: "qr-img" }), h("span", { class: "muted small" }, "Sertifika indirme QR")),
    h("div", { class: "qr-card" }, h("img", { src: qrRes.panel_qr, alt: "Panel QR", class: "qr-img" }), h("span", { class: "muted small" }, "Panel adresi QR"))) : null;
  return card("Cihaza sertifika kur (Android / iPhone)",
    h("p", { class: "muted small" }, "Tarayıcının 'bağlantı gizli değil' uyarısını kalıcı olarak kaldırır. Bu genel sertifikadır; özel anahtar sunucuda kalır."),
    seg([["iphone", "iPhone / iPad"], ["android", "Android"]], dev, show), list,
    h("div", { class: "acts-row" }, h("a", { class: "btn primary", href: "/ca.crt" }, "Sertifikayı indir")),
    qrBox,
    h("p", { class: "muted small" }, "Parmak izi (SHA-256), kurarken karşılaştırabilirsiniz:"), h("code", { class: "fp" }, ca.sha256));
}

/* ---------- Gorunum + Dil + Guc (Ayarlar) ---------- */
function seg(options, current, onPick) {
  const wrap = h("div", { class: "seg", role: "group" });
  for (const [v, label] of options) wrap.append(h("button", { type: "button", class: "seg-b" + (v === current ? " on" : ""), "aria-pressed": v === current ? "true" : "false", onclick: () => { onPick(v); wrap.querySelectorAll(".seg-b").forEach((b) => { const on = b.dataset.v === v; b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); }); }, "data-v": v }, label));
  return wrap;
}
function prefRow(label, control) { return h("div", { class: "pref" }, h("span", {}, label), control); }
/* Stil secici: her dugmede stilin yerlesimini gosteren kucuk cizim (styles.css .lk) */
const LOOKS = [["classic", "Klasik"], ["masaustu", "Masaüstü"], ["terminal", "Terminal"], ["kokpit", "Kokpit"], ["mozaik", "Mozaik"],
  ["cam", "Cam"], ["retro", "Retro"], ["defter", "Defter"], ["istasyon", "İstasyon"], ["taslak", "Taslak"],
  ["gozlem", "Gözlem"], ["vitrin", "Vitrin"], ["tablo", "Tablo"], ["raf", "Raf"], ["pastil", "Pastil"]];
function lookPicker() {
  const box = seg(LOOKS, prefs.style, (v) => setPref("style", v));
  box.className = "looks"; box.setAttribute("aria-label", tr("Görünüm stili"));
  box.querySelectorAll(".seg-b").forEach((b) => b.prepend(h("span", { class: "lk lk-" + b.dataset.v, "aria-hidden": "true" }, h("i"), h("i"), h("i"), h("i"), h("i"))));
  return box;
}
function appearanceCard() {
  const startOpts = [["overview", "Genel Bakış"], ["services", "Servisler"], ["monitors", "Çalışma Durumu"], ["terminal", "Terminal"], ["files", "Dosyalar"]];
  const sel = h("select", { onchange: (e) => setPref("start", e.target.value) }, ...startOpts.map(([v, l]) => h("option", { value: v, selected: prefs.start === v }, l)));
  const lang = h("select", { onchange: (e) => setLang(e.target.value) }, ...Object.entries(LANGS).map(([v, l]) => h("option", { value: v, selected: LANG === v }, l)));
  const names = { auto: "Stile uygun", blue: "Mavi", green: "Yeşil", teal: "Turkuaz", purple: "Mor", pink: "Pembe", red: "Kırmızı", orange: "Turuncu", amber: "Sarı", gray: "Gri" };
  const mark = (el) => dots.querySelectorAll(".sw").forEach((b) => { b.classList.toggle("on", b === el); if (b.tagName === "BUTTON") b.setAttribute("aria-pressed", b === el ? "true" : "false"); });
  const own = h("input", { type: "color", value: prefs.custom, "aria-label": "Kendi rengim", oninput: () => { prefs.custom = own.value; setPref("accent", "custom"); wrap.style.setProperty("--own", own.value); mark(wrap); } });
  own.addEventListener("click", () => { setPref("accent", "custom"); mark(wrap); });
  const wrap = h("label", { class: "sw sw-own" + (prefs.accent === "custom" ? " on" : ""), title: "Kendi rengim", style: `--own:${prefs.custom}` }, own);
  const dots = h("div", { class: "swatches", role: "group", "aria-label": "Arayüz rengi" }, ...["auto", ...Object.keys(ACCENTS)].map((k) => h("button", { type: "button", class: "sw" + (k === "auto" ? " sw-auto" : "") + (prefs.accent === k ? " on" : ""), "aria-pressed": prefs.accent === k ? "true" : "false",
    style: k === "auto" ? null : `background:${ACCENTS[k][0]}`, title: names[k], "aria-label": names[k], onclick: (e) => { setPref("accent", k); mark(e.currentTarget); } })), wrap);
  return card("Görünüm ve dil",
    h("p", { class: "muted small" }, "Bu tarayıcıda saklanır. Dil değişince sayfa yenilenir."),
    prefRow("Görünüm stili", lookPicker()),
    prefRow("Tema", seg([["auto", "Otomatik (sistem)"], ["light", "Açık tema"], ["dark", "Koyu tema"]], prefs.theme, (v) => setPref("theme", v))),
    prefRow("Arayüz rengi", dots),
    h("p", { class: "muted small" }, "Seçtiğiniz renk zemini, panelleri ve duvar kağıdını da boyar. İlk daire stilin kendi rengine döner; son daireden istediğiniz rengi seçebilirsiniz."),
    prefRow("Yoğunluk", seg([["comfortable", "Rahat"], ["compact", "Sıkışık"]], prefs.density, (v) => setPref("density", v))),
    prefRow("Animasyonlar", seg([["on", "Animasyon açık"], ["off", "Animasyon kapalı"]], prefs.motion, (v) => setPref("motion", v))),
    prefRow("Açılış sayfası", sel),
    prefRow("Dil", lang));
}
function powerCard() {
  const mins = h("input", { type: "number", min: "1", max: "1440", value: "30", "aria-label": "Dakika sonra" });
  const pw = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "off" });
  const kind = h("select", {}, h("option", { value: "poweroff" }, "Sunucuyu kapat"), h("option", { value: "reboot" }, "Yeniden başlat"));
  const msg = h("p", { class: "err", role: "alert" });
  const call = async (body) => { msg.textContent = ""; const r = await postJson("/api/powersched", { ...body, password: pw.value }); if (r.ok) { toast(body.mode === "cancel" ? "İptal edildi" : "Zamanlandı"); pw.value = ""; } else msg.textContent = r.error || "Başarısız."; };
  return card("Güç",
    h("p", { class: "muted small" }, "Sunucuyu hemen yeniden başlatın ya da kapatın. Kapatırsanız Wake-on-LAN ile açabilirsiniz."),
    h("div", { class: "row-gap" }, h("button", { class: "btn danger", onclick: powerDialog }, "Şimdi yeniden başlat / kapat")),
    h("h3", { class: "sub" }, "Zamanlı kapatma / yeniden başlatma"),
    h("div", { class: "row-gap wrap" }, kind, h("span", { class: "muted" }, "Dakika sonra"), mins),
    h("label", { class: "fld" }, h("span", {}, "Panel parolası"), pw), msg,
    h("div", { class: "row-gap" }, h("button", { class: "btn primary", onclick: () => call({ mode: kind.value, minutes: +mins.value }) }, "Zamanla"), h("button", { class: "btn", onclick: () => call({ mode: "cancel" }) }, "Zamanlamayı iptal et")));
}

/* ---------- Zamanli otomatik guncelleme (sistem paketleri + secilen servisler) ---------- */
async function autoUpdateCard() {
  const a = await getJson("/api/autoupdate"); if (!a) return null;
  const DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
  const days = new Set(a.days), picked = new Set(a.containers);
  const en = h("input", { type: "checkbox", checked: a.enabled });
  const dayBtns = DAYS.map((d, i) => h("button", { type: "button", class: "seg-b" + (days.has(i) ? " on" : ""), "aria-pressed": days.has(i) ? "true" : "false",
    onclick: (e) => { days.has(i) ? days.delete(i) : days.add(i); e.currentTarget.classList.toggle("on", days.has(i)); e.currentTarget.setAttribute("aria-pressed", days.has(i)); } }, d));
  const everyDay = h("button", { type: "button", class: "btn ghost small", onclick: () => { const all = days.size < 7; days.clear(); if (all) for (let i = 0; i < 7; i++) days.add(i); dayBtns.forEach((b, i) => { b.classList.toggle("on", days.has(i)); b.setAttribute("aria-pressed", days.has(i)); }); } }, "Her gün");
  const time = h("input", { type: "time", value: a.time, "aria-label": "Saat" });
  const idle = h("input", { type: "number", min: "1", max: "120", value: String(a.idle_minutes), "aria-label": "Boşta kalma süresi (dakika)" });
  const apt = h("input", { type: "checkbox", checked: a.apt, disabled: !a.has_apt });
  const stateTxt = { available: "yeni sürüm var", current: "güncel", unknown: "denetlenemiyor" };
  const svcList = a.compose.length ? h("div", { class: "chips" }, ...a.compose.map((n) => h("label", { class: "chip" },
    h("input", { type: "checkbox", checked: picked.has(n), onchange: (e) => { e.target.checked ? picked.add(n) : picked.delete(n); } }), " " + n,
    a.updates[n] ? h("span", { class: "muted small" }, " (" + (stateTxt[a.updates[n]] || a.updates[n]) + ")") : null)))
    : h("p", { class: "muted small" }, "docker compose ile yönetilen servis yok.");
  const pw = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "off" });
  const msg = h("p", { class: "err", role: "alert" });
  const call = async (body, ok) => { msg.textContent = ""; const r = await postJson("/api/autoupdate", { ...body, password: pw.value }); if (r.ok) { toast(ok); pw.value = ""; PAGES.settings(); } else msg.textContent = r.error || "Başarısız."; };
  let status;
  if (a.running) status = h("div", { class: "alert warn" }, h("span", { class: "dot bad" }), h("b", {}, "Otomatik güncelleme şu an çalışıyor"));
  else if (a.pending_since) status = h("div", { class: "alert warn" }, h("span", { class: "dot bad" }), h("b", {}, "Güncelleme bekliyor"),
    h("span", { class: "muted" }, a.reasons.length ? "Şu an kullanımda: " + a.reasons.join(", ") : `Sunucu boşta; ${Math.max(0, a.idle_minutes * 60 - a.idle_for)} sn sonra başlayacak.`));
  else status = h("p", { class: "muted small" }, a.enabled && a.next ? "Sonraki zamanlanan an: " + fmtDate(a.next) : "Kapalı.");
  return card("Otomatik güncelleme",
    h("p", { class: "muted small" }, "Seçtiğiniz gün ve saatte, sunucu boştaysa sistem paketleri ve işaretlediğiniz servisler güncellenir. Sunucu kullanımdaysa beklenir (otomatik yeniden başlatmadaki ölçütlerle aynı). Sonuç, bildirim kanalınız varsa telefonunuza gönderilir."),
    status,
    a.last_at ? h("p", { class: "muted small" }, "Son çalışma (" + fmtDate(a.last_at) + "): " + a.last_result) : null,
    h("label", { class: "inline" }, en, " Otomatik güncelleme açık"),
    h("div", { class: "seg", role: "group" }, ...dayBtns), everyDay,
    h("div", { class: "row-gap wrap" }, h("span", { class: "muted" }, "Saat"), time, h("span", { class: "muted" }, "Boşta kalma süresi (dakika)"), idle),
    h("label", { class: "inline" }, apt, " Sistem paketlerini (apt) güncelle"),
    h("h3", { class: "sub" }, "Otomatik güncellenecek servisler"),
    h("p", { class: "muted small" }, "Yalnızca işaretlediklerinize dokunulur. Veritabanı içeren ya da sık bozulan uygulamaları (örn. Immich) işaretlemeyin; onları sürüm notlarını okuyup Servisler sayfasından elle güncelleyin. Her servis ayrı güncellenir; çok konteynerli bir uygulamada (sunucu + veritabanı gibi) ya tüm parçalarını işaretleyin ya da hiçbirini. Durdurduğunuz servisler başlatılmaz."),
    svcList,
    h("label", { class: "fld" }, h("span", {}, "Panel parolası"), pw), msg,
    h("div", { class: "row-gap" },
      h("button", { class: "btn primary", onclick: () => call({ enabled: en.checked, days: [...days].sort(), time: time.value, idle_minutes: +idle.value, apt: apt.checked, containers: [...picked].sort() }, "Kaydedildi") }, "Kaydet"),
      a.pending_since ? h("button", { class: "btn", onclick: () => call({ cancel: true }, "Bekleyen güncelleme iptal edildi") }, "Bekleyeni iptal et") : null),
    h("p", { class: "muted small" }, "İpucu: güncellemeyi yeniden başlatmadan yaklaşık 1 saat önceye koyun (örn. 03:00 güncelleme, 04:00 yeniden başlatma) ve aşağıda 'Yalnızca güncelleme yeniden başlatma istiyorsa' seçeneğini açın. Böylece sunucu yalnızca gerektiğinde yeniden başlar."));
}

/* ---------- Bosta otomatik yeniden baslatma ---------- */
async function autoRebootCard() {
  const a = await getJson("/api/autoreboot"); if (!a) return null;
  const DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
  const days = new Set(a.days);
  const en = h("input", { type: "checkbox", checked: a.enabled });
  const dayBtns = DAYS.map((d, i) => h("button", { type: "button", class: "seg-b" + (days.has(i) ? " on" : ""), "aria-pressed": days.has(i) ? "true" : "false",
    onclick: (e) => { days.has(i) ? days.delete(i) : days.add(i); e.currentTarget.classList.toggle("on", days.has(i)); e.currentTarget.setAttribute("aria-pressed", days.has(i)); } }, d));
  const everyDay = h("button", { type: "button", class: "btn ghost small", onclick: () => { const all = days.size < 7; days.clear(); if (all) for (let i = 0; i < 7; i++) days.add(i); dayBtns.forEach((b, i) => { b.classList.toggle("on", days.has(i)); b.setAttribute("aria-pressed", days.has(i)); }); } }, "Her gün");
  const time = h("input", { type: "time", value: a.time, "aria-label": "Saat" });
  const idle = h("input", { type: "number", min: "1", max: "120", value: String(a.idle_minutes), "aria-label": "Boşta kalma süresi (dakika)" });
  const need = h("input", { type: "checkbox", checked: a.only_if_required });
  const pw = h("input", { type: "password", placeholder: "Panel parolası", autocomplete: "off" });
  const msg = h("p", { class: "err", role: "alert" });
  const call = async (body, ok) => { msg.textContent = ""; const r = await postJson("/api/autoreboot", { ...body, password: pw.value }); if (r.ok) { toast(ok); pw.value = ""; PAGES.settings(); } else msg.textContent = r.error || "Başarısız."; };
  let status;
  if (a.firing) status = h("div", { class: "alert warn" }, h("span", { class: "dot bad" }), h("b", {}, "Sunucu 1 dakika içinde yeniden başlıyor"));
  else if (a.pending_since) status = h("div", { class: "alert warn" }, h("span", { class: "dot bad" }), h("b", {}, "Yeniden başlatma bekliyor"),
    h("span", { class: "muted" }, a.reasons.length ? "Şu an kullanımda: " + a.reasons.join(", ") : `Sunucu boşta; ${Math.max(0, a.idle_minutes * 60 - a.idle_for)} sn sonra yeniden başlayacak.`));
  else status = h("p", { class: "muted small" }, a.enabled && a.next ? "Sonraki zamanlanan an: " + fmtDate(a.next) : "Kapalı.");
  return card("Boşta otomatik yeniden başlatma",
    h("p", { class: "muted small" }, "Seçtiğiniz gün ve saatte sunucu kullanımda değilse yeniden başlatılır. Kullanımdaysa beklenir ve boşalır boşalmaz yeniden başlatılır. Kullanım: açık terminal, SSH/RDP/VNC bağlantısı, Samba'da açık dosya, yoğun işlemci ya da ağ trafiği, yedekleme veya güncelleme."),
    status,
    h("label", { class: "inline" }, en, " Otomatik yeniden başlatma açık"),
    h("div", { class: "seg", role: "group" }, ...dayBtns), everyDay,
    h("div", { class: "row-gap wrap" }, h("span", { class: "muted" }, "Saat"), time, h("span", { class: "muted" }, "Boşta kalma süresi (dakika)"), idle),
    h("label", { class: "inline" }, need, " Yalnızca güncelleme yeniden başlatma istiyorsa"),
    h("label", { class: "fld" }, h("span", {}, "Panel parolası"), pw), msg,
    h("div", { class: "row-gap" },
      h("button", { class: "btn primary", onclick: () => call({ enabled: en.checked, days: [...days].sort(), time: time.value, idle_minutes: +idle.value, only_if_required: need.checked }, "Kaydedildi") }, "Kaydet"),
      a.pending_since || a.firing ? h("button", { class: "btn", onclick: () => call({ cancel: true }, "Bekleyen yeniden başlatma iptal edildi") }, "Bekleyeni iptal et") : null),
    h("p", { class: "muted small" }, "Disk şifrelemesi (LUKS) kullanıyorsanız açılışta parola istenir; bu durumda otomatik yeniden başlatma kullanmayın."));
}

/* ---------- baglantilar ---------- */
$("#secRefresh").onclick = () => secLoad(true);
$("#netRefresh").onclick = () => netLoad();
$("#bkRun").onclick = async () => { const r = await postJson("/api/backups/run", {}); toast(r.ok ? "Yedekleme başladı" : r.error || "Başlatılamadı"); bkLoad(); };
