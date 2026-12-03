# Kurulum ve Geri Yükleme Sihirbazı Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sıfırlanmış bir sunucu, NextLoom.exe'den komut yazmadan eski haline getirilebilsin.

**Architecture:** Sunucu işleri `deploy/remote/*.sh` betiklerindedir ve `run.sh` ile arka plan işi olarak çalışır. Exe (`desktop/wizard.py`) bu betikleri Windows OpenSSH ile çağırır ve durumunu sorgular; panel aynı `restore.sh`'ı kullanır.

**Tech Stack:** Python 3 (stdlib + aiohttp sunucuda, pywebview masaüstünde), bash, systemd, NetworkManager, ufw, Docker Compose.

**Spec:** `docs/superpowers/specs/2026-12-04-kurulum-sihirbazi-design.md`

## Global Constraints

- Yeni bağımlılık yok (paramiko dahil); Windows'un `C:\Windows\System32\OpenSSH` araçları kullanılır.
- Hedef sunucu: Ubuntu 22.04+, Debian 12, Linux Mint 21+.
- Parola hiçbir dosyaya, günlüğe ya da komut satırı argümanına yazılmaz.
- Geri yükleme mevcut dosyayı silmez: `~/tasima-oncesi-<zaman>/` altına taşır.
- `.sh` dosyaları LF; arayüz metinleri Türkçe, panel yardımı TR + EN.
- Çalışan ev sunucusunda (192.168.1.10) hiçbir adım denenmez.
- Mevcut testler korunur: `python -m pytest -q` → bugün 49 passed, 8 skipped.
- Her commit mesajı `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` ile biter.

## Review Focus

1. Kullanıcı adı/yol içinde boşluk, tırnak, `;`, `$()` → reddedilir, kabukta çalışmaz (Task 6).
2. Eski ad yeni adın ön eki (`homeuser` → `homeuser-server`) ve ikinci kez çalıştırma → `homeuser-server-server` oluşmaz (Task 1, 3).
3. Yarım inmiş ya da şifreli yedek → hiçbir şey durdurulmadan/taşınmadan açık hata (Task 3).
4. Sihirbaz adım ortasında kapanır → yeniden açılınca süren iş gösterilir, ikinci kopya başlamaz (Task 3, 6).
5. Sabit IP için dolu ya da ağ dışı adres → uygulanmadan reddedilir (Task 4).

---

### Task 1: Yedek biçimi, manifest ve yol çevirme

**Files:** Modify `server/advparse.py`, `server/features.py` (`do_backup`, `backups_download`), `server/backups_ext.py` (`_scan_archive`, `_decrypt_to_temp` sonrası, `api_backup_contents`, `api_backup_restore`); Create `.gitattributes` (`*.sh text eol=lf`, `*.run binary`); Test `tests/test_migrate.py`

**Interfaces — Produces:**
- `advparse.detect_home_user(names: list[str]) -> str | None` (ilk `home/<ad>/` girdisi)
- `advparse.remap_members(members: list[dict], old: str, new_home: str) -> list[dict]` (her üyeye `source` = arşivdeki ad; `name`/hardlink `linkname` = yeni yol)
- Arşivde `home/<user>/.nextloom/nextloom-manifest.json`: `{"version":1,"user":str,"home":str,"ip":str,"running":[konteyner adı]}`

- [ ] **Step 1: Testleri yaz**

```python
def test_detect_home_user(self):
    self.assertEqual(detect_home_user(["etc/ufw/user.rules", "home/homeuser/x"]), "homeuser")
    self.assertIsNone(detect_home_user(["etc/ufw/user.rules"]))

def test_remap_is_anchored_and_idempotent(self):
    m = [{"name": "home/homeuser/ev-sunucusu/.env", "type": "reg"}]
    once = remap_members(m, "homeuser", "/home/homeuser-server")
    self.assertEqual(once[0]["name"], "home/homeuser-server/ev-sunucusu/.env")
    self.assertEqual(once[0]["source"], "home/homeuser/ev-sunucusu/.env")
    self.assertEqual(remap_members(once, "homeuser", "/home/homeuser-server")[0]["name"], once[0]["name"])
```

- [ ] **Step 2:** `python -m pytest tests/test_migrate.py -q` → FAIL (ImportError)
- [ ] **Step 3:** İki işlevi yaz. `backups_ext` içinde `tarfile.open(path, "r:*")`; içerik/geri yükleme üyeleri `remap_members` sonrası eşleştirir; tar `-xpf` ile `source` adlarını alır ve `--transform=s|^home/OLD/|<yeni home>/|` uygular; açılan `docker-compose.yml`, `.env`, panel `*.json` dosyalarında `/home/OLD/` çevrilir. `do_backup` manifesti ekler. `backups_download` dosyayı `StreamResponse` ile `application/octet-stream`, `Content-Encoding` olmadan yollar.
- [ ] **Step 4:** WSL'de (aiohttp kurulu kopya) indirme testi: yanıtta `Content-Encoding` yok ve gövde `1f 8b` ile başlıyor. `python -m pytest -q` → hepsi geçer.
- [ ] **Step 5:** Commit `fix: yedek indirme bicimi; kullanici adi cevirerek geri yukleme`

### Task 2: Panelde yedek yükleme ve toplu taşıma

**Files:** Modify `server/backups_ext.py`, `web/pages.js`; Test `tests/test_migrate.py`

**Interfaces:**
- Consumes: Task 1; Task 3'ün `run.sh` / `restore.sh` sözleşmesi.
- Produces: `POST /api/backups/upload` (multipart; `.part`'a yazar, `NAME_RE` değilse `nextloom-<mtime>.tar.gz` adı verir, `tarfile` açamazsa siler ve 400); `GET /api/backups/{name}/plan` (`restore.sh --plan` JSON'u); `POST /api/backups/{name}/migrate {password, services:[str]}`; `GET /api/backups/migrate/status`.
- `advparse.upload_backup_name(original: str, mtime: float) -> str`

- [ ] **Step 1:** Test: `upload_backup_name("nextloom-20261203-040026 (1).tar.gz", 0)` ve `"../../x"` sonuçları `NAME_RE` kalıbına uyar, `/` içermez; geçerli ad aynen döner.
- [ ] **Step 2:** FAIL gör. **Step 3:** İşlevi ve uçları yaz; Yedekler sayfasına "Yedek yükle" ve "Tamamını geri yükle" (servis onay listesi, günlük görünümü) ekle. Migrate parola ister (`F.reauth`).
- [ ] **Step 4:** Testler geçer; panel WSL'de açılıp yükleme tarayıcıdan denenir.
- [ ] **Step 5:** Commit `feat: panelde yedek yukleme ve tasima`

### Task 3: İş çalıştırıcı ve `restore.sh`

**Files:** Create `deploy/remote/run.sh`, `deploy/remote/restore.sh`; Delete `tools/yedek_tasi.sh`; Test `tests/test_remote_scripts.py` (bash yoksa skip; sahte `docker/sudo/systemctl/id/getent` PATH'te, `YT_ROOT` sahte kök)

**Interfaces — Produces:**
- `run.sh start <iş> <betik> [arg...]` → `systemd-run --unit=nl-<iş>` ile kullanıcı olarak; iş zaten sürüyorsa çıkış 3. `run.sh status <iş>` → tek satır JSON `{"state":"none|running|done|error","rc":int|null,"log":"son 40 satır"}`. Dosyalar `~/.nextloom-setup/<iş>.{log,rc}`. `<iş>` `^[a-z]+$`.
- `restore.sh <arşiv> --plan` → JSON `{"old_user","apps":[],"services":[],"default_services":[],"photos_missing":bool}`; hiçbir şeyi değiştirmez.
- `restore.sh <arşiv> --apply --services a,b,hlapp-x` → etkileşimsiz.

- [ ] **Step 1:** Bu oturumdaki sahte-sunucu senaryosunu teste çevir: `test_plan_changes_nothing`, `test_apply_remaps_and_keeps_old_files` (eski içerik `tasima-oncesi-*` altında; `homeuser-server-server` yok, iki kez çalıştırınca da), `test_truncated_archive_stops_nothing` (çıkış≠0 ve sahte günlükte `systemctl stop` yok), `test_only_selected_services_started`.
- [ ] **Step 2:** FAIL gör. **Step 3:** `yedek_tasi.sh`'tan taşı; ek olarak: `.enc` ise açık hata; manifestten `default_services`; seçilmeyen servis başlatılmaz; AdGuard seçiliyse ve 53 doluysa `DNSStubListener=no` drop-in + `resolv.conf` bağlantısı; Caddyfile'daki eski IP (manifest ya da `default_sni`) sunucunun IP'sinden farklıysa değiştirilir; imaj indirme 3 kez denenir. ufw dosyaları açılır, etkinleştirme Task 5'tedir.
- [ ] **Step 4:** Testler geçer. **Step 5:** Commit `feat: arka plan is calistirici ve restore.sh`

### Task 4: `docker.sh` ve `staticip.sh`

**Files:** Create `deploy/remote/docker.sh`, `deploy/remote/update.sh`, `deploy/remote/staticip.sh`; Test `tests/test_remote_scripts.py`

**Interfaces — Produces:**
- `update.sh` (apt update + `upgrade -y`, `DPkg::Lock::Timeout=600`); `docker.sh` (`stack/sunucu_kur.sh` adım 3'ün mantığı; kuruluysa "zaten kurulu", çıkış 0)
- `staticip.sh info` → JSON `{"supported":bool,"iface","ip","prefix","gateway","dns":[]}`; `staticip.sh apply <ip>/<prefix> <gw> <dns,dns>`; `staticip.sh confirm`

- [ ] **Step 1:** Testler (sahte `nmcli`, `ping`, `systemd-run`): ağ dışı adres ve ping'e yanıt veren yabancı adres → çıkış≠0, `nmcli con mod` çağrılmaz; `apply` önce geri dönüş zamanlayıcısını (`--on-active=90`) kurar, sonra değiştirir; `confirm` zamanlayıcıyı durdurur; `nmcli` yoksa `info` `supported:false`.
- [ ] **Step 2:** FAIL. **Step 3:** Yaz; `apply` değişikliği kendi bağlantısı kopmadan arka planda yapar. **Step 4:** PASS; `docker.sh` ve `update.sh` ayrıca Task 8'de gerçek çalışır. **Step 5:** Commit `feat: guncelleme, Docker ve sabit IP betikleri`

### Task 5: `firewall.sh` ve etkileşimsiz panel kurulumu

**Files:** Create `deploy/remote/firewall.sh`; Modify `server/app.py` (`set_password_cli`), `deploy/install.sh`; Test `tests/test_remote_scripts.py`

**Interfaces — Produces:**
- `firewall.sh show` (`ufw show added`); `firewall.sh enable <istemci_ip>`: SSH_PORT için istemciyi kapsayan kural yoksa `ufw allow from <istemci_ip> to any port <port> proto tcp` ekler, sonra `ufw --force enable`; panel portu için de aynısı.
- `app.py set-password --stdin` (parola stdin'den tek satır); `install.sh --skip-password`.

- [ ] **Step 1:** Testler: kural yokken `allow` çağrısı `enable`'dan önce; kural varken eklenmez; geçersiz IP reddedilir; `set-password --stdin` 10 karakterden kısayı reddeder, uzunu `auth.json`'a yazar (WSL/Linux, aksi halde skip).
- [ ] **Step 2:** FAIL. **Step 3:** Yaz. **Step 4:** PASS. **Step 5:** Commit `feat: guvenlik duvari adimi ve etkilesimsiz parola`

### Task 6: `desktop/wizard.py`

**Files:** Create `desktop/wizard.py`; Test `tests/test_wizard.py`

**Interfaces:**
- Consumes: Task 3-5 betik sözleşmeleri.
- Produces: `Target(host: str, user: str, port: int=22)` (geçersizse `ValueError`; kullanıcı `^[a-z_][a-z0-9_-]{0,31}$`); `ssh_argv(t, remote_args: list[str]) -> list[str]` (`BatchMode=yes`, her argüman `shlex.quote`); `connect_script(t, pubkey_path) -> str` (görünen konsolda çalışacak `.cmd`: anahtar ekler, `ssh -t` ile sudoers yazar ve `visudo -cf` ile doğrular); `class Wizard` yöntemleri `connect_start(host,user)`, `connect_check()`, `forget_host_key()`, `start(step, params)`, `status(step)`, `upload_backup()`, `restore_plan()`, `set_panel_password(pw)`, `state()`; durum `%APPDATA%/NextLoom/wizard.json` (parola içermez).

- [ ] **Step 1:** Testler: `Target("192.168.1.10; rm -rf /", "a")` ve `Target("h", "a b")`, `Target("h", "$(x)")` → `ValueError`; `ssh_argv` içindeki `a'b;c` tek tırnaklı tek argüman; `set_panel_password` parolayı argv'ye koymaz (sahte `subprocess.run` ile stdin'de); `state()` JSON'unda parola yok; `connect_check` "REMOTE HOST IDENTIFICATION" çıktısında `{"ok":False,"reason":"hostkey"}`.
- [ ] **Step 2:** FAIL. **Step 3:** Yaz; bağlanınca `.run` `scp` edilip `--extract` edilir. **Step 4:** PASS. **Step 5:** Commit `feat: sihirbazin SSH katmani`

### Task 7: Sihirbaz arayüzü ve rehber

**Files:** Create `desktop/wizard.html`; Modify `desktop/shell.py` (`Api` → `Wizard` yöntemleri, `on_loaded` yerel dosyaya izin zaten var), `desktop/offline.html` ("Yeni sunucu kur" bölümü sihirbaz düğmesi + rehber olur), `desktop/build.py` (`--add-data desktop/wizard.html;.`), `web/help.js` (`yedekleme` bölümü), `web/help_en.js`, `VERSION` (1.4.0)

- [ ] **Step 1:** 8 adımı spec tablosundaki sırayla kur; her adım: ne yapacağı, Başlat, canlı günlük, hata halinde Tekrar dene; atlanabilir adımlar: Güncelle, Sabit IP, Geri yükle, Güvenlik. Rehber metni: Linux kurulumu + SSH açma (`sudo apt install -y openssh-server`) ve her adımın açıklaması.
- [ ] **Step 2:** Yardımdaki `tar -xzpf` ve "aynı kullanıcı adı şart" ifadelerini yeni akışla değiştir (TR ve EN); sabit IP, güncelleme, Docker, ufw geri yükleme başlıklarını ekle.
- [ ] **Step 3:** `wizard.html`'i sahte `window.pywebview.api` ile tarayıcı panelinde aç; 8 adım gezilir, konsol hatası yok.
- [ ] **Step 4:** `python desktop/build.py` → `dist/windows/NextLoom-1.4.0.exe` oluşur. **Step 5:** Commit `feat: kurulum sihirbazi arayuzu ve rehber`

### Task 8: Uçtan uca sınama (WSL kopyası)

- [ ] **Step 1:** `wsl --export Ubuntu-24.04` → `wsl --import nl-test`; kopyada normal kullanıcı (`deneme`), openssh-server.
- [ ] **Step 2:** `Wizard` ile bağlan → güncelle → Docker → panel → sentetik yedekten (eski kullanıcı `eski`) geri yükle → ufw → kontrol. Beklenen: panel `/api/ping` 200, seçilen konteyner `Up`, `/home/eski` yolu kalmamış.
- [ ] **Step 3:** Bulunan hataları testiyle düzelt. **Step 4:** `wsl --unregister nl-test` (yalnızca kopya). `python -m pytest -q` geçer.
- [ ] **Step 5:** Commit; sınanamayanları (sabit IP, konsol parola penceresinin elle kullanımı) raporla.
