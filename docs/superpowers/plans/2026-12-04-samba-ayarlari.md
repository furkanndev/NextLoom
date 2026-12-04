# Panelden Samba Ayarları Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Panelden Samba kullanıcı adını değiştirmek ve depo diskini `Depo` adıyla paylaşmak.

**Architecture:** Dosya metnini dönüştüren saf işlevler `server/sambacfg.py` içinde durur (Windows'ta da sınanır). `server/features.py` bunları iki uçla sunar ve hata olursa geri alır. Masaüstü uygulaması Depo paylaşımını `directlink.sh status` çıktısından öğrenir.

**Tech Stack:** Python standart kütüphanesi + aiohttp, bash, düz JavaScript, unittest.

**Spec:** `docs/superpowers/specs/2026-12-04-samba-ayarlari-design.md`

## Global Constraints

- Kullanıcı adı: küçük harf, rakam, `-`, `_` (`^[a-z_][a-z0-9_-]{0,31}$`); `root` olamaz. Samba parolası değişmez.
- Paylaşım adı `Depo`, yol `/depo`, okuma-yazma, yalnızca Samba kullanıcısı. Sunucuda `/depo` yoksa seçenek görünmez.
- Uygulama Depo'yu `P:` harfine bağlar; harf başka şeyde kullanılıyorsa dokunmaz ve söyler.
- `VERSION` değişmez (1.7.2); derleme adı `NextLoom-1.7.2-build<N>.exe`.
- Sunucu tarafı yalnızca standart kütüphane + aiohttp. Parolalar günlüğe ve komut satırına yazılmaz.
- Kullanıcı istemeden commit yok. Her görev sonunda yalnızca testler çalıştırılır.
- Test komutu: `python -m unittest discover -s tests` (Windows'ta Linux testleri atlanır; onlar atılabilir `Ubuntu-24.04` WSL kopyasında çalıştırılır).

## Review Focus

1. Ayrılmış ya da geçersiz ad (`root`, `nobody`, `daemon`, `bin`, `smb`, `Ali Veli`): reddedilir, dosyalar değişmez.
2. Beklenmeyen compose biçimi (samba servisi yok, `USER=` satırı yok): anlaşılır hata, hiçbir dosya yazılmaz.
3. Samba yeniden oluşturulunca ayakta kalmıyor: iki dosya geri gelir, Samba eski ayarla açılır.
4. Aynı ayarı iki kez kaydetmek: `[Depo]` bölümü ve `/depo` bağlaması çoğalmaz.
5. `P:` başka bir sürücü: bağlantısı silinmez.

---

### Task 1: Dosya dönüştürücüler

**Files:**
- Create: `server/sambacfg.py`
- Test: `tests/test_sambacfg.py`

**Interfaces:**
- Produces:
  - `valid_user(name) -> bool`
  - `state(compose: str, conf: str) -> dict` → `{"user": str, "depo": bool}`
  - `apply(compose: str, conf: str, user: str, depo: bool) -> tuple[str, str]`; biçim tanınmazsa `ValueError` (Türkçe mesaj)

- [ ] **Step 1: Başarısız testleri yaz.** Örnek girdi: iki servisli compose (başka bir serviste de `- USER=keep` satırı) ve `[global]` + `[NextLoom-Downloads]` içeren smb.conf.

```python
def test_apply_renames_only_samba(self):
    c, s = sambacfg.apply(COMPOSE, CONF, "homeuser-server", False)
    self.assertIn("- USER=homeuser-server", c); self.assertIn("- USER=keep", c)
    self.assertIn("valid users = homeuser-server", s); self.assertIn("force user = homeuser-server", s)
    self.assertEqual(sambacfg.state(c, s), {"user": "homeuser-server", "depo": False})

def test_depo_on_twice_then_off(self):
    c, s = sambacfg.apply(*sambacfg.apply(COMPOSE, CONF, "homeuser", True), "homeuser", True)
    self.assertEqual(c.count("- /depo:/depo"), 1); self.assertEqual(s.count("[Depo]"), 1)
    self.assertIn("veto files = /lost+found/", s)
    self.assertEqual(sambacfg.apply(c, s, "homeuser", False), (COMPOSE, CONF))

def test_bad_names(self):
    for n in ("", "root", "nobody", "daemon", "bin", "smb", "Ali", "a b", "a\nb", "x" * 33):
        self.assertFalse(sambacfg.valid_user(n), n)

def test_unknown_format(self):
    for compose in ("services:\n  caddy:\n    image: caddy\n", "services:\n  samba:\n    image: x\n"):
        with self.assertRaises(ValueError):
            sambacfg.apply(compose, CONF, "homeuser", True)
```

- [ ] **Step 2:** `python -m unittest tests.test_sambacfg` → FAIL (`No module named 'sambacfg'`).
- [ ] **Step 3: `server/sambacfg.py` yaz.** Satır tabanlı; yalnızca `  samba:` servis bloğu içinde çalışır. `[Depo]` bölümü `[NextLoom-Downloads]` ile aynı `browseable/read only/guest ok/valid users/force user/force group/create mask/directory mask` satırlarını taşır, ek olarak `path = /depo`, `veto files = /lost+found/`.
- [ ] **Step 4:** Aynı komut → PASS.

### Task 2: Panel uçları

**Files:**
- Modify: `server/features.py` (`set_samba_password` yanı, rota listesi `:286-291`)
- Test: `tests/test_samba_api.py` (Linux + aiohttp; kurulum `tests/test_backup_api.py` gibi, `HOME` geçici klasör, `HLP_DRYRUN=1`, `HLP_DEPO=<geçici>`)

**Interfaces:**
- Consumes: `sambacfg.valid_user/state/apply`
- Produces:
  - `GET /api/settings/samba` → `{"available": bool, "user": str, "depo": bool, "depo_available": bool}`
  - `POST /api/settings/samba` `{panel_password, user, depo}` → `{"ok": true}` ya da `{"error": str}`
  - `features.DEPO = Path(os.environ.get("HLP_DEPO", "/depo"))`

- [ ] **Step 1: Testler.**
  - `test_get_reports_current`: `user == "homeuser"`, `depo is False`, `depo_available is True`.
  - `test_post_writes_both_files_and_recreates`: 200; dosyalarda yeni ad; dry log'da `["docker","compose","--project-directory",EV,"up","-d","--force-recreate","--no-deps","samba"]`.
  - `test_wrong_password_and_bad_name_change_nothing`: 401 ve 400; dosyalar bayt bayt aynı.
  - `test_failed_start_restores_files`: `features.samba_running` yerine `False` döndüren sahte; yanıt 500, dosyalar eski, dry log'da iki kez yeniden oluşturma.
- [ ] **Step 2:** WSL'de `python3 -m unittest tests.test_samba_api` → FAIL (404).
- [ ] **Step 3: Uçları yaz.** `reauth` → doğrulama → `apply` (`ValueError` → 400, yazma yok) → `.tmp` + `replace` ile izinleri koruyarak yaz → yeniden oluştur → `async def samba_running() -> bool` (5 sn bekle, `docker inspect -f '{{.State.Running}} {{.RestartCount}}' samba` = `true 0`; DRYRUN'da `True`) → başarısızsa eski metinleri yaz ve yeniden oluştur. Denetim kaydı: `audit(request, "ayar.samba", f"kullanıcı {user}, depo {'açık' if depo else 'kapalı'}: tamam|hata")`. `depo=True` ve `/depo` yoksa 400.
- [ ] **Step 4:** WSL'de testler PASS.

### Task 3: Ayarlar arayüzü, çeviri, yardım

**Files:**
- Modify: `web/pages.js` (Ayarlar sayfası `:435-470`, denetim etiketleri `:406`), `web/i18n2.js`, `web/help.js:246-247`, `web/help_en.js`

**Interfaces:**
- Consumes: Task 2 uçları, mevcut `card`, `h`, `postJson`, `getJson`, `toast`.

- [ ] **Step 1:** `available` ise "Samba" kartı: "Samba kullanıcı adı" alanı, `depo_available` ise "Depo diskini paylaş" kutusu, "Panel parolası (doğrulama)", "Kaydet". Not metni: "Samba yeniden oluşturulur ve açık ağ bağlantıları kopar; Windows'ta sürücüyü yeniden bağlayın. Depo paylaşımından silinen dosya geri gelmez." Kayıt sürerken düğme pasif.
- [ ] **Step 2:** `"ayar.samba": "Samba ayarları değişti"`; yeni metinlerin İngilizcesi `i18n2.js`'e; Yardım'daki Samba paragrafı TR ve EN güncellenir.
- [ ] **Step 3:** `node --check web/pages.js web/i18n2.js web/help.js web/help_en.js` (her dosya ayrı) → çıktı yok. Görsel kontrol Task 6'da canlı panelde.

### Task 4: Uygulamada Depo sürücüsü ve build numarası

**Files:**
- Modify: `deploy/remote/directlink.sh` (`status`), `desktop/wizard.py` (`_net_use`, `mount`, `direct_mount`), `desktop/make_bundle.py`, `desktop/build.py`, `README.md:10,64`
- Test: `tests/test_wizard.py`, `tests/test_remote_scripts.py:425` yanı

**Interfaces:**
- Produces:
  - `status` JSON'una `"depo": true|false` (samba konteynerinde `/depo` bağlama noktası var mı)
  - `Wizard._net_use(host, drive, share, user, depo: bool = False)`
  - `Wizard._depo_letter_free() -> bool`: `net use P:` çıktısı `\\...\Depo` ise ya da `P:` hiç yoksa `True`
  - `make_bundle.next_build(version: str, folder: Path) -> int`

- [ ] **Step 1: Testler.**
  - `test_depo_is_mapped_after_downloads`: `depo=True`, harf boş → komutta `net use P: \\10.0.0.9\Depo /persistent:yes`, parola sorusu (`*`) yalnızca ilk satırda.
  - `test_depo_letter_in_use_is_left_alone`: harf dolu → komutta `net use P:` yok, `P: harfi dolu` var. Profil harfi `P` ise de Depo bağlanmaz.
  - `test_next_build`: boş klasör → 1; `NextLoom-1.7.2.exe` → 2; ayrıca `-build5.exe` → 6; başka sürümün dosyaları sayılmaz.
  - `test_remote_scripts`: status `depo` alanı sahte docker mount çıktısına göre.
- [ ] **Step 2:** Testler FAIL.
- [ ] **Step 3: Yaz.** Depo komutu ilk bağlantı başarılıysa çalışır (`&&` grubu içinde); `P:` bizimse önce `/delete /y`. `build.py` adı `NextLoom-{ver}-build{N}` yapar.
- [ ] **Step 4:** Testler PASS.

### Task 5: Tüm testler ve derleme

- [ ] **Step 1:** Windows'ta `python -m unittest discover -s tests` → OK.
- [ ] **Step 2:** Atılabilir WSL kopyasında (`wsl --export/--import`, `python3-aiohttp`) aynı komut → OK; iş bitince kopya silinir.
- [ ] **Step 3:** `python desktop/build.py` → `dist/windows/NextLoom-1.7.2-build2.exe`.

### Task 6: Sunucuya kurulum ve bir kereye mahsus işler

Her adım canlı sunucuyu değiştirir; başlamadan kullanıcıya söylenir.

- [ ] **Step 1:** `dist/linux/nextloom-1.7.2.run` gönder; `bash nextloom-1.7.2.run --extract`, `bash ~/nextloom/app/deploy/install.sh --skip-password` → `Hazir:`.
- [ ] **Step 2:** `/depo/tasima-oncesi-yedek-*.tar` → `~/nextloom/backups/` (boyut ve `sha256sum` önce/sonra aynı; izin 600). Hafıza notundaki yol güncellenir.
- [ ] **Step 3:** AdGuard: konteyneri durdur, `AdGuardHome.yaml` dosyasını yanına kopyala, yalnızca `users:` altındaki `name:` değerini `homeuser-server` yap, başlat. Doğrulama: `nslookup example.com 192.168.1.10` yanıt verir; parola özeti değişmedi.
- [ ] **Step 4:** Kullanıcı panelden Ayarlar → Samba'da adı `homeuser-server` yapar, Depo'yu açar (panel parolasını kendisi yazar). Sonra `docker ps` samba `Up`, `smb.conf` içinde `[Depo]`.
- [ ] **Step 5:** Kullanıcı yeni exe'den "Ağ sürücüsüne bağlan" der → `T:` ve `P:` açılır.
