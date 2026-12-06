# NextLoom

Evdeki bir Linux sunucusunu tarayıcıdan ya da Windows uygulamasından yönetmek ve görsel olarak izlemek için web paneli. Tek bir sunucuya bağlı değildir: Debian/Ubuntu tabanlı (Linux Mint, Raspberry Pi OS dahil) herhangi bir sunucuya `deploy/install.sh` ile kurulur; her sunucu kendi panelini çalıştırır, **Sunucular** sayfası ve masaüstü uygulaması birden fazla sunucu arasında geçişi sağlar.

| Parça | Yer | Görev |
| :--- | :--- | :--- |
| `server/` | Sunucu, systemd servisi `nextloom` | API, kimlik doğrulama, metrikler, Docker, terminal, VNC köprüsü, dosyalar, yedekler, güvenlik, ağ, uyarılar ve bildirimler, güncellemeler, sunucu listesi |
| `web/` | Sunucudan sunulur | Arayüz (derleme adımı yok; xterm.js ve noVNC yerel pakettedir). Türkçe ve İngilizce |
| `desktop/shell.py` | Windows | Arayüzü pencerede açar; çoklu sunucu profili, Wake-on-LAN, RDP, ağ sürücüsü, sertifika kurulumu |
| `dist/windows/NextLoom-<sürüm>-build<N>.exe` | Windows | Derlenmiş masaüstü uygulaması |
| `deploy/` | Sunucu | Kurulum betiği ve şablonlar (systemd, Caddy) |
| `stack/` | Referans | Panelin geliştirildiği sunucunun örnek Docker yığını |
| `tools/` | Windows | İsteğe bağlı yardımcılar (SSH anahtar eşleştirme, Windows Wake-on-LAN onarımı) |

## Kurulum (herhangi bir sunucuda)

```bash
scp -r nextloom kullanici@SUNUCU_IP:~
ssh kullanici@SUNUCU_IP
bash ~/nextloom/deploy/install.sh --sudo --caddy
```

Betik: bağımlılığı (`python3-aiohttp`) kurar, systemd servisini kullanıcıya göre üretir, panel parolasını sorar (en az 10 karakter; varsayılan parola yoktur), HTTPS için Docker'da Caddy kurar (`--caddy`) ya da var olan Caddyfile'a blok ekler (`--caddyfile YOL`), UFW açıksa panel portunu yalnızca yerel ağa açar. **Güvenlik duvarını kendiliğinden açmaz.** Tekrar çalıştırmak güvenlidir (parola, izleme listesi, yedekler, uygulamalar korunur). `--sudo` panelin ihtiyaç duyduğu parolasız sudo ayarını doğrulanmış bir sudoers dosyasıyla yapar.

Docker, Caddy, masaüstü ya da apt olmayan sunucularda ilgili sayfalar (Servisler, Uygulamalar, Uzak Ekran, Güncellemeler) menüden otomatik gizlenir; Servisler sayfası sunucudaki **tüm** Docker konteynerlerini kendiliğinden listeler.

Gereksinim: Python 3.10+ ve aiohttp 3.8+ (Debian 12 ve Ubuntu 22.04 temiz kurulumlarında denendi).

### Windows'tan, komut yazmadan (kurulum sihirbazı)

Masaüstü uygulamasındaki **Kurulum sihirbazı** SSH ile şu adımları yapar: Bağlan, Güncelle, Docker, Sabit IP, Panel, Geri yükle, **Servisler**, Güvenlik, Kontrol. Bilgisayarda henüz Linux yoksa menüdeki **Sıfırdan başlıyorum** rehberiyle başlanır.

**Servisler** adımı yalnızca boş bir sunucuda çalışır ve seçtiğiniz temel servisleri kurar: AdGuard Home, Samba (varsayılan seçili), Vaultwarden, Jellyfin, qBittorrent, Syncthing, Stremio, Uptime Kuma, Portainer, Open WebUI, Tailscale. Seçilmeyenler panelde **Kur** düğmesiyle sonradan eklenir. `~/nextloom/services/docker-compose.yml` sihirbazın kurduğu dosya değilse (var olan kurulum, yedekten dönüş) hiçbir şeye dokunmaz. Parolalar yalnızca SSH girdisiyle gider; sunucuda `services/.env` (0600) içinde durur. Vaultwarden ilk hesap açılabilsin diye üyeliğe açık kurulur; hesabınızı açtıktan sonra kartından **Üyeliği kapat**'a basın. Güvenlik duvarı kuralları eklenir, duvarı **Güvenlik** adımı açar.

## Özellikler

- **Genel Bakış, Çalışma Durumu, Ağ, Sistem, Güvenlik, Etkinlik:** metrik grafikleri, kendi izlemeleriniz (duraklatılabilir), Wi-Fi/DNS sağlığı, sistem servislerini başlat/durdur/yeniden başlat, SMART, açık portlar, pil durumu, olay günlüğü.
- **Servisler:** otomatik keşfedilen konteynerler; başlat/durdur/yeniden başlat, canlı loglar, compose servisleri için imaj güncelleme, Docker disk temizliği.
- **Uygulamalar:** seçilmiş uygulamaları tek tıkla kurma/kaldırma (HTTPS ve güvenlik duvarı kuralları otomatik). Çok konteynerli uygulamalar da desteklenir (katalogda `custom` alanı): **Immich** (telefon fotoğraf/video yedekleme; konum ve zaman bilgisi korunur) veritabanı parolasını kurulumda sunucuda üretir (`apps/immich/.env`, 0600), fotoğrafları `~/ev-sunucusu/photos` altında tutar (verileri silerken dokunulmaz) ve "kaldır, sonra yeniden kur" akışında mevcut parolayı korur. iPhone uygulaması Caddy'nin dahili CA'sına güvenmeyi gerektirir: `root.crt` telefona kurulup "Sertifika Güven Ayarları"ndan tam güven açılmalıdır.
- **Sunucular:** diğer sunucuların panellerini listeler, ayakta olup olmadığını yoklar (yalnızca özel/Tailscale adresleri; başka panellerin parolası saklanmaz).
- **Güncellemeler:** bekleyen apt paketlerini listeler ve arka planda kurar. Servisler sayfası her 12 saatte bir (ya da "Güncellemeleri denetle" ile) konteynerlerin yeni sürümü olup olmadığına bakar: imaj indirilmez, kayıt defterine (Docker Hub, ghcr.io, lscr.io) yalnızca etiketin özeti (digest) sorulur; yeni sürüm olan kartta "Yeni sürüm var" çıkar ve bildirim kanalına haber verilir.
- **Otomatik güncelleme (Ayarlar):** seçilen gün ve saatte, sunucu boşta kalınca sistem paketlerini ve yalnızca işaretlenen, yeni sürümü olan compose servislerini tek tek günceller (proje adı ve dosyaları konteyner etiketlerinden alınır). Boşta ölçütü otomatik yeniden başlatmayla aynıdır; ikisi birbirini bekler (güncelleme sürerken yeniden başlatma yapılmaz).
- **Terminal, Dosyalar, Uzak Ekran (x11vnc sihirbazı), Yedekler.**
- **Ayarlar:** görünüm (tema, renk, yoğunluk, animasyon, açılış sayfası), dil, güç (anında ve zamanlı), uyarı eşikleri ve bildirimler (ntfy, Telegram, webhook), parolalar.
- **Yardım:** çizimli rehberler: panelin her sayfası basitçe anlatılır, ayrıca teknik rehberler. Türkçe ve İngilizce.

## Güvenlik

- Parola scrypt ile özetlenir (`~/.nextloom/auth.json`, 0600). Depoda parola yoktur.
- Oturum çerezi: HttpOnly, Secure, SameSite=Strict, 12 saat. Girişte 5 hatalı denemede 5 dakika kilit.
- Tüm durum değiştiren isteklerde ve WebSocket bağlantılarında Origin denetimi yapılır; durdurma, güncelleme, güç ve bildirim ayarları panel parolasını yeniden ister.
- Servis/konteyner adları isteğe göre sunucudaki gerçek listeyle doğrulanır; sistem servisleri için sabit bir izin listesi vardır (SSH, Docker ve panel durdurulamaz).
- Terminal, kurulumu yapan kullanıcıdır; `--sudo` ile parolasız sudo verilirse panel parolanız sunucunun anahtarı gibidir.

## Bakım

```bash
sudo systemctl status nextloom
journalctl -u nextloom -n 50 --no-pager
```

Güncelleme: yeni dosyaları sunucuya kopyalayıp `bash deploy/install.sh` çalıştırın.

**Masaüstü uygulamasını ve kurulum dosyasını derlemek** (proje klasöründen):

```bash
python desktop/build.py
```

Bu komut önce `dist/linux/nextloom-<sürüm>.run` dosyasını üretir (server, web ve deploy tek dosyada; Ubuntu/Debian'da `bash nextloom-<sürüm>.run` kendini açıp kurulumu yapar, `--extract` yalnızca açar), sonra bu dosyayı `dist/windows/NextLoom-<sürüm>-build<N>.exe` içine gömer (sürüm aynı kaldıkça N her derlemede artar). Uygulamada sunucu yokken açılan sayfadaki **Yeni sunucu kur** bölümü dosyayı kaydettirir ve `scp`/`ssh` adımlarını gösterir; böylece proje klasörü olmasa da exe tek başına bir kurulum yedeğidir.
