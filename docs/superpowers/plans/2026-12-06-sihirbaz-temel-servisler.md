# Sihirbazda Temel Servisler Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Linux bilmeyen biri sihirbazla boş bir sunucudan çalışan temel servislere ulaşsın.

**Architecture:** `server/basestack.py` 11 servisin tanımından compose, `.env`, `smb.conf` ve Caddy bloklarını üretir, komut satırından `status` / `request` / `apply` sunar. Sihirbaz bunu SSH ve `run.sh` işi olarak çağırır; panel aynı modülü "Kur" için kullanır.

**Tech Stack:** Python 3.10+, aiohttp (var olan), bash, sade JS. Yeni bağımlılık yok.

**Spec:** `docs/superpowers/specs/2026-12-06-sihirbaz-temel-servisler-design.md`

## Global Constraints

- Var olan bir kurulumun dosyaları değişmez; `services/docker-compose.yml` var ve `basestack.json` işareti yoksa hiçbir şey yazılmaz.
- Parola komut satırında, günlükte, denetim kaydında görünmez; yalnız stdin ve 0600 dosya.
- Sabit IP / UID / kullanıcı adı yazılmaz. Ortak klasör `../files/downloads`.
- Servis kimlikleri: `adguardhome samba vaultwarden jellyfin qbittorrent syncthing stremio-server uptime-kuma portainer open-webui tailscale`. Varsayılan seçili: yalnız `samba`.
- HTTPS portları: adguardhome 18080, qbittorrent 18085, vaultwarden 18086, open-webui 18089, jellyfin 18096, syncthing 18384, portainer 19000, uptime-kuma 13001. Stremio ufw: 8088, 11470, 12470.
- Parola en az 8 karakter, tek tırnaksız, satır sonu içermez. Samba adı `sambacfg.valid_user`; AdGuard adı `svcmanage.ADGUARD_USER`.
- Arayüz metni Türkçe; paneldeki yeni metinler `web/i18n*.js`'e İngilizceleriyle girer. `VERSION` yükseltilmez.
- Testler: `wsl.exe -d Ubuntu-24.04 -- python3 -B -m unittest discover -s tests` (proje klasöründen). Canlı sunucuda deneme yok.

## Review Focus

1. Bir imaj inemez / servis başlamazsa: diğerleri kurulur, yeniden çalıştırma tamamlar (Task 3 testi).
2. Aynı adlı konteyner başka yoldan çalışıyorsa: hiçbir dosya yazılmadan durur (Task 3).
3. Ev ağı adresi bulunamazsa (`127.0.0.1` döner): hiçbir şey yazılmadan açık hata (Task 3).
4. Parolada `$`, boşluk, `#` varsa: `.env`'de olduğu gibi kalır (Task 2).
5. 53 portu başka bir programdaysa: AdGuard başarısız yazılır, diğerleri sürer, AdGuard "Kur" kartında kalır (Task 3).

## Dosya haritası

| Dosya | Sorumluluk |
| :-- | :-- |
| `server/basestack.py` (yeni) | Tanımlar, metin üretimi, `status`/`request`/`apply` |
| `deploy/remote/services.sh` (yeni) | `apply`'ı iş olarak çalıştırır |
| `deploy/remote/run.sh`, `lid.sh` | `services` kilidi; `laptop` alanı |
| `server/svcmanage.py`, `features.py`, `app.py` | "Kur" kartı, AdGuard ilk kurulum, üyelik kapatma, uyarı |
| `desktop/wizard.py`, `shell.py`, `wizard.html` | Servisler adımı, parola ve uyku uyarısı, rehber |
| `web/app.js`, `svc_ui.js`, `i18n*.js` | Kart metni, düğmeler |
| `tests/test_basestack.py` (yeni) ve var olan testler | |

---

### Task 0: Dal ve commit hazırlığı

Planın onayı bu plandaki bütün commit'leri de onaylar. Push yok.

- [ ] `feat/paperless` dalında yalnız Paperless dosyalarını commit et: `server/catalog.py`, `deploy/remote/restore.sh`, `web/help10.js`, `web/help2.js`, `web/help7.js`, `web/help_en.js`, `web/i18n3.js`, `web/icons.js`, `tests/test_catalog_paperless.py` → `feat: Paperless-ngx uygulama katalogunda`
- [ ] O noktadan `feat/sihirbaz-servisler` dalını aç (sunucuda yüklü olan Paperless koduyla uyumlu kalır).
- [ ] Tasarım ve planı commit et → `docs: sihirbaz temel servisler tasarimi ve plani`

### Task 1: Küçük düzeltmeler (parola, uyku, sabit IP, Docker metni)

**Files:** Modify `desktop/wizard.py`, `desktop/shell.py`, `desktop/wizard.html`, `deploy/remote/lid.sh`; Test `tests/test_wizard.py`, `tests/test_remote_scripts.py`

**Interfaces — Produces:** `Wizard.password_status() -> {"ok": bool, "set": bool}`; `lid.sh status` → `{"on": bool, "laptop": bool}`; `Api.wiz_password_status()`.

- [ ] **Step 1: Failing tests**
  - `test_password_status`: ssh çıktısı `YES` → `set True`; `NO` → `set False`; rc 255 → `ok False`. Uzak komut yolu `layout.paths().config`'ten almalı (argümanda `layout` geçer, `.nextloom` sabiti geçmez).
  - `test_lid_status_reports_laptop`: `$YT_ROOT/sys/class/power_supply/BAT0` varken `"laptop": true`, yokken `false`.
- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement.** `password_status` sunucuda `app/server` dizinindeki `layout.paths().config / "auth.json"` var mı diye bakar. `lid.sh`: `BAT*` ya da `$ROOT/proc/acpi/button/lid` → laptop. Her `wizard.html` değişikliğinden sonra (Task 1, 6, 7) `<script>` bloğu çıkarılıp `node --check` çalıştırılır. `wiz_finish`: parola yoksa `{"ok": False, "error": "Önce panel parolasını belirleyin."}`.
  `wizard.html`: Kontrol adımında parola yoksa iki parola kutusu + "Parolayı kaydet", "paneli aç" düğmesi kapalı; `laptop && !on` ise Panel ve Kontrol'de uyarı: "Bu bir dizüstü: kapağı kapatınca sunucu uyur. Panel adımındaki kutuyu işaretleyin." IP adımına her durumda açılır başlık "Sabit IP ayarlayamıyorsanız: modemde DHCP rezervasyonu" (modem arayüzüne gir → DHCP / LAN ayarları → "adres rezervasyonu" → sunucunun MAC adresine şu anki IP'yi bağla; menü adları modeme göre değişir). Docker metnine: "Cockpit web konsolunu da kurar."
- [ ] **Step 4: Run, expect PASS**
- [ ] **Step 5: Commit** `fix: sihirbazda parola zorunlulugu, uyku uyarisi ve sabit IP anlatimi`

### Task 2: `basestack` metin üretimi

**Files:** Create `server/basestack.py`, `tests/test_basestack.py`

**Interfaces — Produces:**
- `SERVICES: dict[str, dict]` (anahtar sırası ekran sırası; alanlar `label`, `desc`, `next`, `pubport|None`, `upstream|None`, `ufw: tuple[int,...]`, `data_dirs`)
- `compose_text(ip: str, uid: int, gid: int, samba_user: str) -> str`
- `env_text(samba_pass: str, vw_signups: bool) -> str`
- `smb_conf(user: str) -> str`
- `caddy_blocks(ip: str, current: str) -> str` (var olan bloğu yinelemeden ekler)
- `validate(req: dict, installed: set[str]) -> str` (`""` ya da Türkçe hata). `req = {"services": [..], "samba_user", "samba_pass", "adguard_user", "adguard_pass"}`

Metin kısmı yalnız stdlib. Şablon kaynağı: canlı sunucunun compose'u (aşağıdaki kurallar) + `stack/docker-compose.yml`'deki Tailscale `entrypoint` bloğu aynen.

- [ ] **Step 1: Failing tests**
  - compose: 11 servis adı var, `caddy:` servisi yok; `../files/downloads:/storage`, `:/downloads`, `:/data/media`, `:/var/syncthing/downloads`; `IPADDRESS=10.0.0.5`; `PUID=1234`; `SIGNUPS_ALLOWED=${VW_SIGNUPS:-false}`; `WEBSOCKET_ENABLED=true`; `PASS=${SMB_PASSWORD}`; `homeuser` ve `192.168` geçmez; `yaml` kurulu ise ayrıştırılır.
  - `sambacfg.state(compose_text(...), smb_conf("ali")) == {"user": "ali", "depo": False}` ve `sambacfg.apply(..., "veli", True)` hata vermez.
  - `env_text("a $b #c", True)` içinde `SMB_PASSWORD='a $b #c'\n` ve `VW_SIGNUPS=true\n`.
  - üretilen hiçbir metinde (`compose`, `smb.conf`) `K55VD` geçmez.
  - Samba seçilmeden ilk kurulumda `USER=nextloom`.
  - caddy: seçimden bağımsız **8 bloğun hepsi**, doğru port→upstream; qBittorrent bloğunda `header_up Host {upstream_hostport}`, `Origin`, `Referer`; ikinci çağrı metni değiştirmez; var olan panel bloğu korunur.
  - validate: boş seçim, bilinmeyen kimlik, 7 karakter, tek tırnak, `root` Samba adı → hata; Samba seçili değilken Samba alanları istenmez; `installed` içindekiler için parola istenmez.
- [ ] **Step 2: FAIL** — **Step 3: Implement** (veri klasörleri `svcmanage.DATA_DIRS` ile aynı adlar; test bunu da doğrular: her `data_dirs == DATA_DIRS[ad]`) — **Step 4: PASS**
- [ ] **Step 5: Commit** `feat: temel servis tanimlari ve ayar uretimi`

### Task 3: `status` / `request` / `apply`

**Files:** Modify `server/basestack.py`, `deploy/remote/run.sh`; Create `deploy/remote/services.sh`; Test `tests/test_basestack.py`, `tests/test_remote_scripts.py`

**Interfaces**
- Consumes: Task 2; `catalog.caddy_apply(text)`, `catalog.lan_ip()`, `catalog.lan_sources()`, `features.sh`, `features.EV`, `svcmanage.adguard_setup(user, pw) -> str`, `svcmanage.save_removed(core, data)` (core yerine `.DATA` taşıyan nesne), `layout.paths().config`.
- Produces:
  - `status() -> {"state": "fresh"|"partial"|"existing", "services": [{"id","label","desc","next","installed": bool,"url": str}]}`
  - `async apply(req: dict) -> {"ok": [..], "failed": {id: neden}}`
  - `async prepare_adguard() -> None` (53 portu: `restore.sh`'taki resolved ayarı)
  - CLI: `python3 basestack.py status` (tek satır JSON), `request` (stdin JSON → `<config>/basestack-request.json`, 0600), `drop-request`, `apply` (dosyayı okur okumaz siler; başarısız servis varsa çıkış 1)
  - `<config>/removed.json` girdisi: `{"project": "services", "never": true}`; işaret `<EV>/basestack.json` (compose'un yanında; geri yükleme `services/docker-compose.yml`'i değiştirince eskisi kalırsa diye işaret compose'un SHA-256'sını da tutar, tutmuyorsa `existing`): `{"installed": [..], "compose_sha": ".."}`

- [ ] **Step 1: Failing tests** (`features.sh` sahte, komutlar kaydedilir)
  - taze kurulum `samba` seçili: compose, `.env` (0600), `smb.conf`, veri klasörleri yazılır; `up -d --no-deps` yalnız samba için; diğer 10'u `removed.json`'da `never`.
  - compose var, işaret yok → `status` `existing`, `apply` hiçbir dosyayı değiştirmeden hata.
  - aynı adlı yabancı konteyner → hata, dosya yazılmaz; `lan_ip` `127.0.0.1` → hata, dosya yazılmaz.
  - jellyfin `up` başarısız → `failed` içinde, `removed.json`'da kalır, diğerleri kurulur; ikinci `apply` onu kurar.
  - ikinci çalıştırma yalnız ekler: hiç `rm`/`stop` çağrısı yok, compose/`.env`/`smb.conf` baytları aynı.
  - **tek istisna, Samba sonradan eklenirse:** ad `sambacfg.apply` ile compose ve `smb.conf`'a, parola `.env`'deki `SMB_PASSWORD` satırına yazılır (`set_samba_password` ile aynı biçim); diğer satırlar aynı kalır.
  - `up`'tan önce `files/downloads` ve bütün `data_dirs` (ve `syncthing-data`) kullanıcıya ait olarak vardır; `samba/smb.conf` klasör değil dosyadır.
  - `layout.paths().legacy` → `status` `existing`, `apply` hata, dosya yazılmaz.
  - `prepare_adguard` / `adguard_setup` yalnız adguard seçiliyken; AdGuard `up` başarısızsa diğerleri sürer.
  - `ufw`: yoksa `apt-get install -y ufw`; `ufw enable` hiç çağrılmaz; seçimden bağımsız tüm HTTPS ve Stremio portları için (böylece "Kur" yalnız `up` çalıştırır); `ufw allow from <lan>`.
  - parola hiçbir komut argümanında yok; `apply` sonrası istek dosyası yok.
  - `test_remote_scripts`: `nl-restore` etkinken `run.sh start services ...` çıkış 5 ve tersi.
- [ ] **Step 2: FAIL**
- [ ] **Step 3: Implement.** Sıra: denetle (mevcut kurulum, yabancı konteyner, IP, `validate`) → dosyalar → Caddy → ufw → servis servis başlat → işaret ve `removed.json`. Compose çağrısı `docker compose -p services --project-directory <EV> -f <EV>/docker-compose.yml up -d --no-deps <ad>`, zaman aşımı 1800. `services.sh`: `exec python3 "$(dirname "$0")/../../server/basestack.py" apply`. `run.sh` kilit listesine `services`.
- [ ] **Step 4: PASS** — **Step 5: Commit** `feat: temel servisleri sunucuda kuran modul`

### Task 4: Panelde "Kur" kartı ve AdGuard ilk kurulumu

**Files:** Modify `server/svcmanage.py` (`reinstall`), `server/app.py` (`api_services`), `web/app.js` (`svcCard`), `web/svc_ui.js` (`svcReinstall`), `web/i18n5.js`; Test `tests/test_svcmanage.py`

**Interfaces — Produces:** `/api/services` kartında `"never": bool`; `reinstall` isteği AdGuard `never` iken `user`, `new` alır.

- [ ] **Step 1: Failing tests:** `never` girdisi kartta `never True`; adguard `never` + parolasız reinstall → 400, `up` yok; geçerli bilgiyle → `prepare_adguard`, `up`, `adguard_setup(user, pw)` sırasıyla; `never` olmayan (kaldırılmış) AdGuard eskisi gibi bilgisiz geri kurulur.
- [ ] **Step 2: FAIL** — **Step 3: Implement.** Kart: `never` ise durum "kurulu değil", metin "Henüz kurulmadı. İstediğiniz zaman kurabilirsiniz.", düğme "Kur". AdGuard için `svcReset`'teki iki kutu. — **Step 4: PASS**, `node --check web/app.js web/svc_ui.js web/i18n5.js`
- [ ] **Step 5: Commit** `feat: kurulmamis servisler panelden Kur ile eklenir`

### Task 5: Vaultwarden üyelik uyarısı ve "Üyeliği kapat"

**Files:** Modify `server/svcmanage.py`, `server/features.py` (`alerts_compute`), `server/app.py`, `web/app.js`, `web/svc_ui.js`, `web/i18n5.js`; Test `tests/test_svcmanage.py`

**Interfaces — Produces:** `svcmanage.signups_open() -> bool` (`EV/.env` içinde `VW_SIGNUPS=true`); `POST /api/svcmanage/vaultwarden/close-signups {password}`; kartta `"signups": bool`.

- [ ] **Step 1: Failing tests:** `.env` açık + vaultwarden kurulu → uyarı "Vaultwarden üyeliği açık" ve kartta `signups True`; kaldırılmışsa uyarı yok; `VW_SIGNUPS` satırı olmayan (eski) `.env` → uyarı yok; kapatma: yalnız o satır `false` olur, diğer satırlar ve dosya izni aynı, `up -d --no-deps vaultwarden` çağrılır; yanlış parola → değişiklik yok.
- [ ] **Step 2: FAIL** — **Step 3: Implement** (`features.write_keeping_mode`) — **Step 4: PASS**
- [ ] **Step 5: Commit** `feat: Vaultwarden uyeligi acikken uyari ve kapatma dugmesi`

### Task 6: Sihirbazda "Servisler" adımı

**Files:** Modify `desktop/wizard.py`, `desktop/shell.py`, `desktop/wizard.html`; Test `tests/test_wizard.py`

**Interfaces**
- Consumes: Task 3 CLI.
- Produces: `STEPS` = `connect, update, docker, ip, panel, restore, services, firewall, verify`; `JOBS` + `services`; `Wizard.services_status() -> dict`; `Wizard.services_start(req: dict) -> {"ok","running","error"}`; `Api.wiz_services_status`, `Api.wiz_services_start`.

- [ ] **Step 1: Failing tests:** istek yalnız stdin'de, hiçbir argv'de ve `wizard.json`'da parola yok; `request` başarısızsa iş başlatılmaz; iş başlatılamazsa `drop-request` çağrılır; "zaten sürüyor" (rc 3) → `running True` ve istek dosyasına dokunulmaz; bu yüzden `services_start` önce `status("services")` sorar, sürüyorsa `request` göndermez.
- [ ] **Step 2: FAIL**
- [ ] **Step 3: Implement.** Ekran: `existing` → "Servisler zaten kurulu; bu adımı geçin." Aksi halde 11 kutu (`fresh`'te yalnız Samba işaretli, `partial`'da kurulular işaretli ve kapalı), Samba/AdGuard seçilince ad + parola (iki kez), düğme "Seçilenleri kur", günlük `job()` ile aynı biçimde; bitince `installed` her servis için adres ve `next` cümlesi. Adım atlanabilir. Başlıklar yeniden numaralanır.
- [ ] **Step 4: PASS** — **Step 5: Commit** `feat: sihirbaza Servisler adimi`

### Task 7: "Sıfırdan başlıyorum" rehberi

**Files:** Modify `desktop/wizard.html`, `desktop/offline.html` (bir cümle yönlendirme)

- [ ] **Step 1:** `wifiGuide()` ile aynı kalıpta `startGuide()`, menüde Wi-Fi rehberinin üstünde. Başlıklar: Gerekenler (en az 8 GB USB bellek, boşaltılacak bilgisayar, ağ kablosu) · Linux Mint indirme (linuxmint.com) · USB'ye yazma (balenaEtcher ya da Rufus) · USB'den açma (açılışta F12 / F9 / Esc, markaya göre) · **UYARI: "Diski sil ve kur" bilgisayardaki her şeyi siler** · Kurulum soruları · SSH açma ve IP bulma (var olan komutlar) · "1. Bağlan'a dön".
- [ ] **Step 2:** Satır içi betik söz dizimi: HTML'deki `<script>` bloğunu çıkarıp `node --check`. Ekran adları gerçek kurulumda denenmedi; rehber bunu kesin dille iddia etmez.
- [ ] **Step 3: Commit** `docs: sihirbaza sifirdan kurulum rehberi`

### Task 8: Gerçek Docker denemesi ve belgeler

**Files:** Modify `README.md`

- [ ] **Step 1:** Tüm testler: beklenen `OK`.
- [ ] **Step 2:** **Kullanıcıdan onay al** (Docker kurulumu ve birkaç GB indirme). `wsl --export/--import` ile `Ubuntu-24.04`'ün atılabilir kopyası; içinde Docker, `install.sh --sudo --caddy`, `basestack.py request/apply`: samba, vaultwarden, jellyfin, qbittorrent, syncthing, uptime-kuma, portainer.
- [ ] **Step 3:** Her biri için Caddy adresinden HTTP yanıtı; Samba paylaşımına içinde `$`, `#` ve boşluk olan parolayla erişim; her servise `https://<IP>:<port>` ile (yeni Caddyfile'da canlıdaki `default_sni` satırı yok); Vaultwarden üyeliği kapatma; seçilmemiş bir servisi panel ucundan "Kur" (`compose up` dosyayı `--project-directory` ile buluyor mu; bulmuyorsa `svcmanage.compose()`'a `-f` ekle ve testini yaz).
- [ ] **Step 4:** Kopyayı sil (`wsl --unregister` yalnız kopya adı). README'ye sihirbaz adımları. Denenemeyenleri (AdGuard, Stremio, Tailscale, Open WebUI, ufw davranışı) raporda açıkça yaz.
- [ ] **Step 5: Commit** `docs: sihirbaz servis adimi`
