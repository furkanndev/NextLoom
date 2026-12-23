"use strict";
/* Ayarlar > Disa aktarma (Prometheus / Home Assistant): ac/kapat, salt okunur anahtar, hazir ayar ornekleri */
(function () {
  const MASK = "••••••••";

  function promCfg(host, scheme, tok) {
    return [
      "scrape_configs:",
      "  - job_name: nextloom",
      "    scrape_interval: 60s",
      "    scheme: " + scheme,
      "    metrics_path: /api/export/prometheus",
      "    authorization:",
      "      credentials: " + tok,
      "    tls_config:",
      "      insecure_skip_verify: true",
      "    static_configs:",
      '      - targets: ["' + host + '"]',
    ].join("\n");
  }

  function haCfg(origin, tok) {
    const s = (name, key, unit, extra) => [
      '      - name: "NextLoom ' + name + '"',
      '        value_template: "{{ value_json.' + key + ' }}"',
      unit ? '        unit_of_measurement: "' + unit + '"' : null,
      extra || null,
    ].filter(Boolean).join("\n");
    return [
      "rest:",
      "  - resource: " + origin + "/api/export/json",
      "    headers:",
      '      Authorization: "Bearer ' + tok + '"',
      "    verify_ssl: false",
      "    scan_interval: 60",
      "    sensor:",
      s("CPU", "cpu", "%"),
      s("RAM", "mem_pct", "%"),
      s("disk", "disk_pct", "%"),
      s("sıcaklık", "temp", "°C", '        device_class: temperature'),
      s("bekleyen güncelleme", "updates_apt", null),
      "    binary_sensor:",
      '      - name: "NextLoom yedek sorunu"',
      '        value_template: "{{ value_json.backup_ok == false }}"',
      "        device_class: problem",
    ].join("\n");
  }

  async function act(action, title, text) {
    const pw = await askPassword(title, text);
    if (!pw) return;
    const r = await postJson("/api/export/settings", { password: pw, action });
    if (!r.ok) { toast(r.error || "Başarısız"); return; }
    toast(action === "disable" ? "Dışa aktarma kapatıldı" : action === "rotate" ? "Anahtar yenilendi" : "Dışa aktarma açıldı");
    PAGES.settings();
  }

  function sample(label, build, tok) {
    const pre = h("pre", { class: "code export-cfg" }, build(MASK));
    return h("div", { class: "export-sample" },
      h("div", { class: "row-gap" }, h("b", {}, label),
        h("button", { class: "btn small", onclick: async () => { await termClip(build(tok)); toast("Ayar kopyalandı (anahtarla birlikte)"); } }, "Kopyala")),
      pre);
  }

  window.exportCard = async function () {
    const st = await getJson("/api/export/settings");
    if (!st) return null;
    const title = "Dışa aktarma (Prometheus / Home Assistant)";
    const what = h("p", { class: "muted small" }, "CPU, RAM, disk, sıcaklık, ağ, konteynerler, kesinti kontrolleri, bekleyen güncellemeler ve son yedeğin sonucu salt okunur olarak dışarı verilir. Bu anahtarla hiçbir işlem yapılamaz.");
    if (!st.enabled) {
      return card(title, what,
        row("Durum", "Kapalı", "off"),
        h("div", { class: "acts" }, h("button", { class: "btn primary", onclick: () => act("enable", "Dışa aktarma açılsın mı?", "Salt okunur bir anahtar üretilir. Anahtarı bilen, ev ağınızdan sunucunun durumunu okuyabilir.") }, "Aç")));
    }
    const tok = st.token, host = location.host, origin = location.origin;
    const tokCode = h("code", { class: "fp" }, MASK);
    let shown = false;
    const showBtn = h("button", { class: "btn small", onclick: () => { shown = !shown; tokCode.textContent = shown ? tok : MASK; showBtn.textContent = tr(shown ? "Gizle" : "Göster"); } }, "Göster");
    return card(title, what,
      row("Durum", "Etkin", "ok"),   // "Açık" tema sözlüğünde "Light" olarak çevriliyor
      h("div", { class: "kv" }, h("span", { class: "k" }, "Anahtar"), h("span", { class: "v" }, tokCode)),
      h("div", { class: "acts" }, showBtn,
        h("button", { class: "btn small", onclick: async () => { await termClip(tok); toast("Anahtar kopyalandı"); } }, "Kopyala")),
      h("p", { class: "muted small" }, "Adresler: " + origin + "/api/export/prometheus ve " + origin + "/api/export/json. İstekte 'Authorization: Bearer <anahtar>' başlığı gerekir."),
      sample("Prometheus (prometheus.yml)", (t) => promCfg(host, location.protocol.replace(":", ""), t), tok),
      sample("Home Assistant (configuration.yaml)", (t) => haCfg(origin, t), tok),
      h("p", { class: "muted small" }, "Panel kendi sertifikasını kullandığı için örneklerde sertifika doğrulaması kapalı. Yalnızca ev ağınızda ya da Tailscale üzerinden kullanın."),
      h("div", { class: "acts" },
        h("button", { class: "btn small", onclick: () => act("rotate", "Anahtar yenilensin mi?", "Eski anahtarı kullanan Prometheus ve Home Assistant ayarları çalışmayı bırakır; yeni anahtarı oraya yapıştırmanız gerekir.") }, "Anahtarı yenile"),
        h("button", { class: "btn small danger", onclick: () => act("disable", "Dışa aktarma kapatılsın mı?", "Anahtar silinir; Prometheus ve Home Assistant veri alamaz.") }, "Kapat")));
  };
})();
