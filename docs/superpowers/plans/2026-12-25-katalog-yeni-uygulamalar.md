# Katalog: yeni uygulamalar uygulama planı

> Yürütme: bu oturumda, görev görev (superpowers:executing-plans). Commit, kullanıcı isteyince.

**Goal:** 8 güvenilir uygulama, iki kaynak düzeltmesi ve dürüst kurulum sonucu.
**Architecture:** `server/catalog.py` kayıtlarına bildirimsel alanlar; `compose_text` ve yeni `prepare_app` bunları işler.
**Spec:** docs/superpowers/specs/2026-12-25-katalog-yeni-uygulamalar-design.md

## Global Constraints
- Bağlantı noktası yalnız 127.0.0.1'e açılır; gizli değer yalnız `.env` (0600).
- Metinler Türkçe, hepsinin İngilizcesi `web/i18n*.js` içinde.
- Kullanıcının commit edilmemiş değişiklikleri korunur; canlı sunucuya dokunulmaz.

## Review Focus
- Yeniden kurulum: parola/anahtar aynı kalmalı (`test_secrets_survive_reinstall`).
- Konteyner sürekli yeniden başlıyor: "Hazır" denmemeli (`test_wait_ready_*`).
- ufw kurulu değil: uyarı çıkmamalı; ufw hata verirse çıkmalı (`test_firewall_*`).
- Filebrowser zaten kurulu: listede uyarıyla kalmalı, yeniden kurulamamalı (`test_retired_*`).
- Giriş bilgisi ucu panel parolasız yanıt vermemeli (`test_login_*`).

### Task 1: Katalog alanları ve 8 kayıt
Files: `server/catalog.py`, `tests/test_catalog_apps.py`
- [ ] `prepare_app(a, d, url) -> None`: `dirs`, `files`, `secrets` (.env) hazırlar
- [ ] `compose_text(a, hostport, data, media, url="")`: `user` ve env içinde `{url} {uid} {gid}`
- [ ] Her kayıt gerçek Docker ile denenir; çalışmayan çıkarılır

### Task 2: Kurulum sonucu
- [ ] `wait_ready(name, hostport, timeout) -> str` ('' = hazır, yoksa neden)
- [ ] `open_firewall(port, comment) -> bool`

### Task 3: Emekli uygulama ve ilk giriş bilgisi
- [ ] `retired` alanı; `POST /api/catalog/{id}/install` 410 döner
- [ ] `POST /api/catalog/{id}/login` {password} -> {user, password}

### Task 4: Arayüz
Files: `web/pages2.js`, `web/i18n3.js`, `web/icons.js`, `web/logos/`, `web/help2.js`, `web/help_en.js`, `README.md`
- [ ] Logolar, çeviriler, disk bilgisi, emekli uyarısı, giriş bilgisi düğmesi

### Task 5: Doğrulama
- [ ] Tüm testler; atılabilir WSL kopyasında panelden kurulum; arayüze göz atma
