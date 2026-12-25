# Sihirbaz "Projelerim" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sihirbazdan seçilen proje klasörlerinin son commit'ini sunucuya gönderip panelden kurulabilir yapmak.

**Architecture:** `desktop/wizard.py` git'ten zip üretir ve SSH ile yollar; sunucuda `server/incoming.py` zip'i doğru yere koyar; panel, bekleyen projeyi mevcut proje kurma işiyle (`docker_adv.deploy`) kurar.

**Tech Stack:** Python stdlib, aiohttp, çerçevesiz JavaScript, unittest.

**Spec:** `docs/superpowers/specs/2026-12-25-sihirbaz-projelerim-design.md`

## Global Constraints
- `VERSION` değişmez; commit yalnızca kullanıcı isteyince. Kullanıcının `basestack.py`, `docker-compose.yml`, `docs/brand/` işlerine dokunulmaz.
- Panel metinleri Türkçe, İngilizcesi `web/i18n6.js`'te; sihirbaz yalnızca Türkçe. `innerHTML` yok.

## Review Focus
- Klasör taşınmış/silinmiş: satır hatayı gösterir, sihirbaz açılır.
- Türkçe harfli/boşluklu klasör adı: kabuk metnine karışmaz.
- Yarım kalan aktarım: sunucuda proje görünmez.
- Kurulu uygulama: kaynak ve veri değişmez.
- Kurulumu başarısız proje: listede kalır, yeniden denenir.

### Task 1: Sunucuda karşılama
**Files:** Create `server/incoming.py`; Modify `server/projects.py` (zip'teki çalıştırma izni); Test `tests/test_incoming.py`
**Interfaces:** Produces `receive(upload, meta, inbox, services, config, catalog_ids, source_ids) -> {"id","where"}` (hata: `ValueError`), `pending(inbox) -> list[dict]`, `drop(inbox, aid)`, `INBOX`
- [ ] Testler: katalog kaynağı yerleşir ve eskisi `.onceki` olur; diğeri inbox'a düşer; kurulu/katalog adı/Dockerfile'sız/bozuk zip reddedilir ve yükleme dosyası silinir
- [ ] Uygula, testler geçsin

### Task 2: Sihirbazın gönderme katmanı ve ekranı
**Files:** Modify `desktop/wizard.py`, `desktop/shell.py`, `desktop/wizard.html`; Test `tests/test_wizard.py`
**Interfaces:** Produces `project_info(path)`, `projects()`, `project_add(path)`, `project_remove(path)`, `project_port(path, port)`, `project_send(path)`
- [ ] Testler gerçek geçici git deposuyla: bilgi, commit edilmemiş dosya zip'e girmez, port kaydı, eksik klasör, yarım aktarım, `reset()` listeyi korur
- [ ] Uygula, testler geçsin

### Task 3: Panel
**Files:** Modify `server/docker_adv.py`, `server/catalog.py` (hata metni), `web/pages5.js`, `web/i18n6.js`, `web/help9.js`; Test `tests/test_project_api.py`
**Interfaces:** `GET /api/apps/incoming`, `POST /api/apps/incoming/{id}/install`, `POST /api/apps/incoming/{id}/delete` (ikisi de `{password}`)
- [ ] Testler: listele, kur (inbox boşalır), başarısız kurulumda kalır, yanlış parola 401, sil
- [ ] Uygula; WSL'de tüm testler; panel ve sihirbaz ekranına tarayıcıda bak
