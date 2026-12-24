# Sade Ayarlar Implementation Plan

> **Geçersiz:** beş gruplu düzen kullanıcı tarafından beğenilmedi; yerini üstten sekmeler aldı. Güncel kurallar tasarım notundadır.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ayarlar'ı beş gruplu, durumu dışarıdan görünen sade bir sayfaya çevirmek ve bilgi düğmelerini her sayfada sessizleştirmek.

**Architecture:** Yeni `web/settings_ui.js` gruplamayı, satırları ve seçili grup/açık satır durumunu yönetir; kart içerikleri mevcut kart fonksiyonlarında kalır. Dosyanın üst bölümü DOM'suzdur ve Node ile test edilir (`web/cmdk.js` ile aynı desen).

**Tech Stack:** Çerçevesiz JavaScript ve CSS, Python `unittest` + Node.

**Spec:** `docs/superpowers/specs/2026-12-24-sade-ayarlar-design.md`

## Global Constraints

- Sunucu uçları değişmez; `innerHTML` kullanılmaz, DOM `h()` ile kurulur.
- Metinler kodda Türkçedir, İngilizcesi `web/i18n6.js`'e eklenir.
- Kart başlıkları bilgi panelinin (`web/card_info.js`) anahtarıdır; mevcut başlıklar değişmez.
- "classic" stilde `--radius-lg` ve `--line-strong` yoktur; `var()` yedek değerle yazılır.
- `VERSION` değişmez. Commit yalnızca kullanıcı isteyince.

## Review Focus

- Tarayıcıda bozuk ya da eski kayıt: sayfa yine açılır, ilk grup seçilir.
- Kayıtlı grubun kartları artık gelmiyor: ilk dolu grup gösterilir, boş sayfa çıkmaz.
- Kanal Telegram'dan başka kanala geçince gizlenen alanlar: kayıtlı değer isteğe aynen eklenir.
- Hiç gün seçilmemiş zamanlama: "Kapalı" yazar, "undefined" yazmaz.
- Yeni metnin İngilizcesinin unutulması: test yakalar.

---

### Task 1: Gruplama mantığı ve düzen

**Files:**
- Create: `web/settings_ui.js`
- Modify: `web/index.html`, `web/pages.js`, `web/pages.css`, `web/styles.css`, `web/icons.js`, `web/i18n6.js`
- Modify (durum etiketi): `web/pages5.js`, `web/export_ui.js`, `web/status_ui.js`
- Test: `tests/test_settings_ui.py`

**Interfaces:**
- Produces (DOM'suz):
  - `SET_GROUPS: {id, title, icon}[]`, id'ler `general, account, notify, power, links`
  - `setParse(raw: string|null) -> {group: string, open: {[grup]: satirId}}`
  - `setLayout(items: {group, id, node}[], saved) -> {groups: {id, title, icon, items}[], active: string|null}`
  - `setOpenId(group, saved) -> string|null` (tek satırlı grup açık gelir)
  - `schedLabel(enabled, days: number[], time) -> string`
- Produces (DOM): `setStatus(text, level?) -> span`, `withStatus(node, statusEl) -> node`, `openSetting(grup, satirId)`

- [ ] **Step 1: Testleri yaz** (`tests/test_settings_ui.py`, `test_cmdk.py` deseni):
  - `setParse(null)`, `setParse("{bozuk")`, `setParse("[]")`, `setParse('{"group":5,"open":null}')` → `{group:"", open:{}}`
  - `setLayout`: `node: null` olan satır ve boş kalan grup düşer; bilinmeyen kayıtlı grup → ilk dolu grup; hiç satır yoksa `active === null`
  - `schedLabel(false,[6],"03:00")` ve `schedLabel(true,[],"03:00")` → `Kapalı`; `(true,[4,6],"03:00")` → `Cum, Paz 03:00`; yedi gün → `Her gün 03:00`; beş gün → `Haftada 5 gün 03:00`
  - Yeni metinlerin her biri için `tr(metin) !== metin` (LANG = en)
- [ ] **Step 2: Çalıştır, düştüğünü gör:** `python -m unittest tests.test_settings_ui` → FAIL (dosya yok)
- [ ] **Step 3: `web/settings_ui.js`'i yaz.** Panel parolası, sunucu parolası ve oturum kartları ile `PAGES.settings` `pages.js`'ten buraya taşınır; `SET_SUB` ve `makeCollapsible` silinir. Kartlar `Promise.all` ile alınır. Satır başlığı `h3 > button[aria-expanded]`; bilgi düğmesi düğmenin içinde değil yanında durur.
- [ ] **Step 4: Stil ve simge.** `.set-list` yüzeyi `styles.css`'teki kart kurallarına eklenir; 860px altında gruplar üste geçer.
- [ ] **Step 5: Testler geçer.**

### Task 2: Bildirimleri dört satıra böl

**Files:** Modify: `web/pages3.js`, `web/i18n6.js`

**Interfaces:**
- Produces: `notifyParts() -> Promise<{rows: {id, sub, node}[], footer: Node}>`; satır id'leri `channel, when, limits, blackbox`. `data-card-key="Uyarı eşikleri ve bildirimler"`.

- [ ] **Step 1:** Aynı istek gövdesiyle dört kart ve ortak alt bölüm (parola, hata, Kaydet, Test gönder, Özeti şimdi gönder).
- [ ] **Step 2:** Kanal seçimine göre alan görünürlüğü: ntfy/webhook → adres; Telegram → token, sohbet kimliği, bot komutları.
- [ ] **Step 3:** Tarayıcıda gönderilen istek gövdesinin alanları eskisiyle aynı.

### Task 3: Genel sadeleştirme

**Files:** Modify: `web/card_info.js`, `web/styles.css`, `web/pages.js`, `web/pages2.js`, `web/pages5.js`

- [ ] **Step 1:** `createTrigger()` her yerde yalnızca simge üretir; çerçevesiz, üzerine gelince renklenir.
- [ ] **Step 2:** `window.upsAlert(onDone) -> Promise<Node|null>` ayrılır (acil kapatma geri sayımı); Sistem sayfası bunu, "Güç ve batarya" kartını ve `openSetting("power", "ups")` bağlantısını kullanır.
- [ ] **Step 3:** Ağ sayfası boşken "Yükleniyor..." yazar.

### Task 4: Yardım metinleri

**Files:** Modify: `web/help.js`, `help3.js`-`help8.js`, `card_info.js`, `i18n2.js`, `pages2.js`, `docs/getting-started.md`

- [ ] **Step 1:** Yeni yerlere göre "Ayarlar > ..." yollarını ve "Bu sayfa nedir?" metnini güncelle (TR + EN).

### Task 5: Doğrulama

- [ ] Tam test paketi (WSL, paralel) ve Windows'ta Node testleri.
- [ ] Tarayıcı: beş grup; classic açık/koyu, bold, console, flow; 375px; İngilizce; kayıt sonrası grup/satır korunuyor. Güç, parola, UPS ve UFW formları gönderilmez (test paneli WSL'de root çalışır).
