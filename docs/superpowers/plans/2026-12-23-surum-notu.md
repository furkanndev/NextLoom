# Güncelleme öncesi sürüm notu - uygulama planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Servis kartında "Yeni sürüm var" yanında `eski → yeni` sürüm, büyük sürüm uyarısı ve sürüm notları.

**Architecture:** Saf mantık ve kayıt defteri/GitHub istemcisi yeni `server/relnotes.py` içinde; `updates.py`
denetimi "available" servisler için `relnotes.remote_labels` çağırır ve sonucu `SVC_UPDATES`'e ekler;
notlar ayrı uçtan, istek üzerine gelir.

**Tech Stack:** Python 3 + aiohttp, düz JS (`h()` ile DOM, innerHTML yok), TR/EN sözlük (`web/i18n6.js`).

**Spec:** `docs/superpowers/specs/2026-12-23-surum-notu-design.md`

## Global Constraints
- Notlar en çok 1500 karakter, düz metin; bulunan not 12 saat (`NOTES_TTL`), bulunamayan 1 saat (`MISS_TTL`) saklanır; GitHub sınırına takılan sorgu saklanmaz.
- Yeni imaj etiketleri uzak özet başına bir kez okunur (Docker Hub GET isteğini girişsiz kotadan sayar).
- Büyük sürüm: ilk sayısal parça artarsa; ilk parça 0 ise ikinci parça; ilk parça >= 2000 ise uyarı yok; `-ls\d+` eki yok sayılır.
- Yetki başlığı yönlendirmede başka alan adına taşınmaz.
- Etiket yoksa tahmin yok: `to` alanı `None`.
- Testler WSL Ubuntu-24.04'te çalışır; VERSION yükseltilmez.

## Review Focus
- Çok mimarili imaj dizininde sunucunun mimarisi yoksa: `None` döner, hata fırlatmaz (Task 1 testi).
- Blob isteği CDN'e yönlenirse yetki başlığı CDN'e gitmez (Task 1 testi).
- GitHub 403 (sınır) veya 404: kullanıcıya deponun sürüm sayfası bağlantısı verilir, panel çökmez (Task 1 testi).
- Kaynak etiketi `https://github.com/o/r.git` veya alt yol içerirse `o/r` çıkarılır; GitHub dışı kaynak → not yok (Task 1 testi).
- Sürüm metninde `v` öneki ya da `version-` öneki: karşılaştırma yine doğru (Task 1 testi).

---

### Task 1: `server/relnotes.py` (saf mantık + istemci)

**Files:** Create `server/relnotes.py`, `tests/test_relnotes.py`

**Interfaces (Produces):**
- `version_of(labels: dict) -> str | None` (anahtarlar: `org.opencontainers.image.version`, `org.label-schema.version`, `build_version` içindeki `version:-`, `version`)
- `source_repo(labels: dict) -> str | None` (`org.opencontainers.image.source`, `org.label-schema.vcs-url`, `org.opencontainers.image.url`; yalnızca github.com, `owner/repo`)
- `is_major(old: str | None, new: str | None) -> bool`
- `async remote_labels(s, reg, repo, tag, arch="amd64", base=None) -> dict | None` (`base` testte `http://127.0.0.1:port`)
- `async fetch_notes(s, owner_repo, version, api="https://api.github.com") -> dict` → `{"title","body","url","found": bool}`

- [ ] Test: `is_major("1.9.3","2.0.0")` True; `("0.3.1","0.4.0")` True; `("2024.12.1","2025.1.0")` False; `("10.9.11-ls120","10.10.0-ls121")` False; `("v1.2","version-2.0")` True; `(None,"2.0")` False.
- [ ] Test: `source_repo({"org.opencontainers.image.source":"https://github.com/jellyfin/jellyfin.git"}) == "jellyfin/jellyfin"`; gitlab → None; `build_version` linuxserver metninden sürüm.
- [ ] Test (sahte kayıt defteri, aiohttp TestServer): 401+bearer → token → dizin → amd64 manifest → config blob → etiketler; blob 307 ile başka adrese yönlenir ve oradaki işleyici `Authorization` görmez; dizinde amd64 yoksa None.
- [ ] Test (sahte GitHub): `releases/tags/v1.2.0` 404, `releases/tags/1.2.0` 200 → found; 403 → found False ve `url` = `https://github.com/o/r/releases`; gövde 1500 karakterde kesilir.
- [ ] Uygula; WSL'de `python3 -m unittest tests.test_relnotes` geçer.

### Task 2: Denetime bağlama ve notlar ucu

**Files:** Modify `server/updates.py`, `server/app.py` (servis listesine `update_info`); Test `tests/test_relnotes.py` (Api sınıfı)

- [ ] `check_containers`: "available" sonuçlara `from` (yerel imaj etiketinden `version_of`), `to`, `major`, `repo` eklenir; hata olursa alanlar eklenmez.
- [ ] `GET /api/svcupdate/{name}/notes`: bilinen konteyner değilse 400; `repo`/`to` yoksa `{"found": false}`; önbellek `core.DATA/relnotes.json`, 12 saat.
- [ ] `app.py` servis çıktısına `"update_info": {k: SVC_UPDATES[name][k] for k in ("from","to","major","repo")}` (yalnızca available).
- [ ] Test: SVC_UPDATES doldurulmuş sahte panelde `/api/services` içinde `update_info`; notes ucu önbellekten okur, ikinci çağrı ağa gitmez.

### Task 3: Arayüz

**Files:** Modify `web/app.js` (`svcCard`, `svcImageUpdate`), `web/pages.css`, `web/i18n6.js`

- [ ] Rozet: `Yeni sürüm var · 10.9.11 → 10.10.0`; `major` ise `svc-upd major` sınıfı ve "Büyük sürüm" etiketi.
- [ ] "Sürüm notları" düğmesi (`repo` varsa): `modal` içinde başlık, düz metin `pre`, "Tümünü GitHub'da aç" bağlantısı; bulunamazsa açıklama + sürümler sayfası bağlantısı.
- [ ] `svcImageUpdate`: `major` ise onay metnine "Büyük sürüm atlaması: ayarlar veya veriler değişebilir; önce sürüm notlarını okuyun." eklenir.
- [ ] EN karşılıkları; tarayıcıda sahte veriyle dene; tüm testler paralel.
