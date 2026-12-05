# Uygulama Logoları Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Servis ve uygulama kartlarında gerçek logoları göstermek.

**Architecture:** Logolar `web/logos/` altında statik dosya; `web/icons.js` içindeki `LOGOS` haritası ve `svcTile` onları kullanır.

**Tech Stack:** düz JS, CSS, unittest.

**Spec:** `docs/superpowers/specs/2026-12-05-uygulama-logolari-design.md`

## Global Constraints
- Dış istek yok; CSP `img-src 'self'`.
- VERSION değişmez, sunucuya dağıtım yok, istenmeden commit yok.

## Review Focus
- Logosu olmayan servis: çizgi simge kalır, kırık resim çıkmaz.
- Veritabanı yan konteyneri (`immich-db`, `x-postgres`): ürün logosu değil `database` simgesi.
- `hlapp-<kimlik>` konteyner adı: aynı logo.
- Koyu temada koyu renkli logo: açık zeminde okunur.
- `.run` paketi `web/logos/` klasörünü içerir.

### Task 1: Logo dosyaları ve bağlantısı

**Files:** Create `web/logos/*`, `web/logos/NOTICE.txt`, `tests/test_logos.py`; Modify `web/icons.js`, `web/style.css`, `server/app.py` (logolara max-age)

**Interfaces:** `const LOGOS = {"<svcKey>": "<dosya adı>", ...};` tek satırda anahtar/değer JSON biçiminde; `svcTile(name, label)` imzası aynı, logo varsa `div.ava.logo > img[src="/logos/<dosya>"][alt=""]`.

- [ ] `tests/test_logos.py`: `LOGOS` dosyaları ile `web/logos/` içeriği birebir eşit; her anahtar `ICON_PATHS` içinde; `database`, `chartfools`, `stashnode`, `vault-sync` haritada yok; hiçbir SVG `<script`, `\son\w+=`, `foreignObject`, `data:` ya da `#` olmayan `href`/`url(` içermez. Çalıştır: `python -m unittest tests.test_logos` → FAIL.
- [ ] Logoları sabit commit `a3b1928ca23eb004d33577c7473474aeb0d58bef` üzerinden karalama klasörüne indir, denetle, `web/logos/` içine kopyala; NOTICE yaz.
- [ ] `LOGOS`, `svcTile`, `.ava.logo` stili; testi çalıştır → PASS.
- [ ] Karalama klasöründeki deneme sayfasıyla tarayıcıda iki temada bak.
- [ ] `python desktop/make_bundle.py` çıktısında `web/logos/` var.
