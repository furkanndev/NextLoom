# Dışa aktarma - uygulama planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prometheus ve Home Assistant'ın salt okunur anahtarla okuyabileceği iki uç ve Ayarlar kartı.

**Architecture:** `server/export.py` (`register(app, core)`): saf `snapshot(raw) -> dict` ve `to_prometheus(d) -> str`,
anahtar dosyası, uçlar. `app.py` PUBLIC kümesine iki yol eklenir; doğrulamayı uç kendisi yapar.
Arayüz `web/export_ui.js` içinde `window.exportCard()`.

**Tech Stack:** Python 3 + aiohttp, düz JS, TR/EN sözlük.

**Spec:** `docs/superpowers/specs/2026-12-23-disa-aktarma-design.md`

## Global Constraints
- Kapalıyken 404; yanlış/eksik anahtar 401; açma/kapama/yenileme `F.reauth` + `core.audit`.
- `secrets.token_urlsafe(32)`, dosya 0600, `hmac.compare_digest`.
- apt sayısı arka planda `APT_EVERY = 600` sn; okuma beklemez.
- Bilinmeyen değer Prometheus'ta yazılmaz, JSON'da `null`.

## Review Focus
- Etiket değerinde `"`, `\` veya satır sonu (konteyner/kontrol adı): kaçışlanır, çıktı bozulmaz.
- `Authorization` başlığı yok, `Bearer ` boş ya da başka şema: 401, istisna yok.
- Kesinti kontrolü hiç çalışmamış (`ok` None) veya duraklatılmış: `up` satırı yazılmaz / JSON'da null.
- Disk ya da bellek toplamı 0: yüzde hesaplanmaz (bölme hatası yok).
- Kapatıp yeniden açınca eski anahtar artık çalışmaz.

---

### Task 1: `server/export.py` + uçlar
**Files:** Create `server/export.py`, `tests/test_export.py`; Modify `server/app.py` (import, register, PUBLIC)

**Produces:** `snapshot(raw: dict) -> dict`; `to_prometheus(d: dict) -> str`;
`GET /api/export/prometheus`, `GET /api/export/json`, `GET /api/export/settings`, `POST /api/export/settings {password, action: enable|disable|rotate}`.

- [ ] Saf testler: örnek ham veriden yüzde/bayt dönüşümleri; tırnak ve satır sonu içeren adın kaçışı; `temp=None` satırı yok; toplam 0'da yüzde None.
- [ ] API testleri: kapalıyken 404; aç → anahtar döner; doğru Bearer 200 ve `text/plain; version=0.0.4`; yanlış/eksik 401; yenileyince eski 401; kapatınca 404; yanlış parola hiçbir şeyi değiştirmez.
- [ ] Uygula; WSL'de geçer.

### Task 2: Ayarlar kartı
**Files:** Create `web/export_ui.js`; Modify `web/index.html`, `web/pages.js`, `web/i18n6.js`, `web/card_info.js`

- [ ] Kapalı: açıklama + "Aç" (parola). Açık: anahtar (gizli, Göster/Kopyala), Prometheus ve HA örnek ayarları (kopyalanabilir `pre`), "Anahtarı yenile", "Kapat".
- [ ] Tarayıcıda dene; `curl` ile iki ucu oku; tüm testler paralel.
