# Kablo Teşhisi, Hız Testi, Yedek Denemesi, Haftalık Özet Implementation Plan

> **For agentic workers:** bu oturumda superpowers:executing-plans ile satır içi uygulanır.

**Goal:** Panel yavaş hattı, bozuk yedeği ve haftanın sorunlarını kendisi bildirsin.
**Architecture:** Saf ayrıştırıcılar + ince aiohttp uçları; her özellik kendi modülünde. API sayı/kod döner, cümleyi arayüz kurar.
**Tech Stack:** Python 3.10+, aiohttp, düz JavaScript.
**Spec:** docs/superpowers/specs/2026-12-22-teshis-ve-deneme-design.md

## Global Constraints
Yeni bağımlılık yok; VERSION değişmez; TR + EN metin; commit'ler dosya yolu verilerek yapılır.

## Review Focus
1. Günlük okunamıyor -> "bilinmiyor", "hiç" değil. 2. Kapalı bilgisayar (10 Mbps) -> arıza değil.
3. Portainer'ın BoltDB `.db` dosyası -> hata değil. 4. Arşivde `../` ya da bağ -> hedef dışına yazılmaz.
5. Panel yeniden başlarken açık kesinti -> iki kez sayılmaz.

### Task 1: Kablo teşhisi
- Create `server/linkdiag.py`, `tests/test_linkdiag.py`, `web/net_diag.js`, `web/i18n6.js`; Modify `server/app.py`, `web/index.html`, `web/pages.js`
- Produces: `parse_ethtool(text)->dict`, `parse_link_events(text)->dict[str,list]`, `summarize(events,now)->dict`, `verdict(info)->str`, `GET /api/network/link`
### Task 2: Hız testi
- Create `server/speedtest.py`, `tests/test_speedtest.py`; Modify `web/net_diag.js`
- Produces: `GET /api/network/speed`, `GET /api/network/speed/down`, `POST /api/network/speed/up`
### Task 3: Yedek denemesi
- Create `server/backup_test.py`, `tests/test_backup_test.py`, `web/backup_test.js`; Modify `server/features.py`, `server/backups_ext.py`, `web/pages.js`
- Produces: `check_archive(path,dest,panel_dir,panel_files)->dict`, `due(...)->bool`, `core.backup_test_state`, `/api/backups/test`, `/run`, `/settings`
### Task 4: Haftalık özet
- Create `server/weekly.py`, `tests/test_weekly.py`; Modify `server/system.py`, `server/telegram_bot.py`, `server/notify.py`, `server/updates.py`, `web/pages3.js`
- Produces: `OutageLog.note/close/summary`, `build_weekly(d)->str`, `POST /api/settings/notify/weekly`
### Her görev
- [ ] test yaz, başarısız gör · [ ] uygula · [ ] WSL'de testler yeşil · [ ] yol vererek commit
