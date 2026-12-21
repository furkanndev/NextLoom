# Donanım bilgisi Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Genel Bakış'a donanım kartı ve tıklanabilir CPU/Bellek/Sıcaklık/Disk pencereleri.
**Architecture:** Saf ayrıştırıcılar `server/hwparse.py`; uçlar `server/hwinfo.py` (önbellekli);
arayüz `web/hw_ui.js`, `app.js` göstergeleri tıklanabilir yapar.
**Tech Stack:** Python 3 + aiohttp, vanilla JS. **Spec:** `docs/superpowers/specs/2026-12-22-donanim-bilgisi-design.md`

## Global Constraints
- VERSION değişmez; commit/push yok (kullanıcı ister); `basestack.py`, `docker-compose.yml` dokunulmaz.
- Yeni Türkçe metinlerin İngilizcesi `web/i18n5.js`'e.
- Seri numarası, MAC adresi gösterilmez.

## Review Focus
- DMI/dmidecode yok (VM/WSL, sudo yok) → kart boş alanları atlar, uç 200 döner.
- `No Module Installed`, `Not Specified`, `Unknown`, sahte "To Be Filled By O.E.M." → elenir.
- Virgüllü ondalık (`3200,0000`) → doğru sayı.
- Çekirdek sayacı geri giderse/ilk çağrı → negatif yüzde yok, 0–100 arası.
- Gösterge sürüklenince pencere açılmaz; klavyeyle (Enter) açılır.

### Task 1: Ayrıştırıcılar — `server/hwparse.py`, `tests/test_hwparse.py`
Produces: `parse_lscpu(text)->dict`, `cpu_model_from_cpuinfo(text)->str|None`,
`parse_dmidecode_memory(text)->dict`, `parse_lsblk(json_text)->list[dict]`, `parse_lspci(text)->dict`,
`parse_cpu_stat(text)->dict[int,tuple[int,int]]`, `core_percents(prev,cur)->list[float]`,
`parse_meminfo(text)->dict`, `read_dmi(root)->dict`, `read_sensors(root)->list[dict]`,
`read_net(root)->list[dict]`. Testler sunucudan alınan gerçek çıktılarla (K55VD, i5-3230M,
2×4 GB DDR3 Elpida, WD5000LPVT, Intel+GF119M, r8169 100 Mbps).

### Task 2: Uçlar — `server/hwinfo.py`, `server/app.py` (register), `tests/test_hwinfo_api.py`
GET `/api/system/hardware` (statik 600 sn, disk 30 sn önbellek, kilitli), `/api/system/cpu-live`,
`/api/system/mem-live`, `/api/system/sensors`. Test: uçlar giriş ister, komutlar yokken 200 döner.

### Task 3: Arayüz — `web/hw_ui.js`, `web/index.html`, `web/app.js`, `web/pages.css`
Donanım kartı + pencereler; göstergeler `clickable`, `tabindex=0`, Enter/Space.

### Task 4: Çeviri + bilgi penceresi — `web/i18n5.js`, `web/card_info.js`; WSL tam test + tarayıcı denemesi.
