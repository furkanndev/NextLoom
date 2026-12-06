# Sihirbaz: hiç bilmeyen biri sunucu kurabilsin

Tarih: 2026-12-06. Durum: onay bekliyor.

## Amaç

Linux bilmeyen biri, NextLoom uygulamasındaki sihirbazı izleyerek boş bir bilgisayardan işe yarayan bir ev sunucusuna ulaşsın.
Bugün sıfır kurulum yalnızca panel ve Caddy ile biter; temel servisler ancak yedekten geri yüklemeyle gelir.

**Hedef değil:** Linux'un kendisini uzaktan kurmak, evin dışından erişim, sihirbazın İngilizcesi, macOS/Linux sihirbazı, yeni uygulama eklemek.

**Başarısızlık sayılır:** var olan bir kurulumun dosyalarının değişmesi; bir parolanın komut satırında ya da günlükte görünmesi;
seçilmeyen servisin çalışması; Vaultwarden üyeliğinin fark edilmeden açık kalması.

## Yaklaşımlar

| | Nasıl | Artı / eksi |
| :-- | :-- | :-- |
| **A (seçildi)** | Sunucuda Python modülü compose, Caddy, güvenlik duvarı ve ilk ayarları üretir | Sınanabilir, panel de kullanır / daha çok kod |
| B | Bash betiği hazır şablonu doldurur | Kısa / testi zayıf, yalnız sihirbaz |
| (elendi) | Servisler Uygulamalar kataloğuna taşınır | Samba penceresi, Kaldır/Geri kur ve yedek ana compose'daki bugünkü adlara bağlı |

## Sıra

1. Küçük düzeltmeler. 2. Servisler adımı. 3. Linux kurulum rehberi.

## 1. Küçük düzeltmeler

- **Panel parolası:** "Kontrol" adımı parola belirlenmiş mi diye bakar (`config/auth.json`). Yoksa aynı ekranda parola ister ve
  parola kaydedilmeden "paneli aç" çalışmaz. Panel adımında zorlanmaz: yedekten dönenin parolası yedekle gelir.
- **Uyku:** sunucu dizüstüyse (pil ya da kapak algılanırsa) ve uyku engeli kapalıysa Panel adımında belirgin uyarı çıkar,
  "Kontrol" adımında yinelenir. Ayar kendiliğinden değiştirilmez.
- **Sabit IP:** NetworkManager yoksa ya da adım atlanırsa modemde "DHCP rezervasyonu" nasıl yapılır, genel adımlarla anlatılır.
- **Docker adımı** metni Cockpit'in de kurulduğunu söyler.

## 2. Servisler adımı

Sıra: ... Panel → Geri yükle → **Servisler** → Güvenlik → Kontrol.

### Ekran

11 servis kutu olarak listelenir: AdGuard Home, Samba, Vaultwarden, Jellyfin, qBittorrent, Syncthing, Stremio, Uptime Kuma,
Portainer, Open WebUI, Tailscale. Her birinin yanında tek cümlelik açıklama durur. **Yalnızca Samba işaretli gelir.**
Samba seçiliyse kullanıcı adı ve parola, AdGuard seçiliyse yönetici adı ve parola istenir (en az 8 karakter).
Bitince her seçilen servis için adres ve "şimdi ne yapacaksın" cümlesi gösterilir.

`services/docker-compose.yml` zaten varsa (yedekten dönüş ya da eski kurulum) adım "servisler zaten kurulu" der ve hiçbir şeye dokunmaz.
Aynı adlı bir konteyner başka yoldan çalışıyorsa da durur.

### Parçalar

- `server/basestack.py`: 11 servisin tanımı. Metin üreten kısım yalnız stdlib'dir; AdGuard ilk kurulumu gibi sunucuda çalışan
  kısım `svcmanage.adguard_setup`'ı (aiohttp) geç ithal eder. Modül compose, `.env`, `smb.conf`, Caddy blokları ve güvenlik duvarı
  kurallarını üretir; komut satırı: `status`, `request` (istek stdin'den), `apply`.
- `deploy/remote/services.sh`: `apply`'ı diğer adımlar gibi `run.sh` işi olarak çalıştırır. `services` adımı `run.sh`'ın
  "aynı anda çalışmaz" listesine ve `wizard.py`'deki `STEPS` / `JOBS`'a eklenir.
- Parolalar stdin ile gelir, panelin ayar klasöründe (yolu `layout` verir, sabit yazılmaz) 0600 geçici dosyada bekler. `apply`
  okur okumaz siler; iş başlatılamazsa sihirbaz sildirir ve sonraki `request` eskisinin üzerine yazar. Samba parolası bugünkü
  gibi `services/.env` içinde kalır.
- Denetimler panelinkilerdir: Samba adı `sambacfg.valid_user`, parola en az 8 karakter ve tek tırnaksız; AdGuard adı
  `svcmanage.ADGUARD_USER`.

### Kurallar

- Şablon canlı sunucudaki taşınmış compose'dur, `stack/` değil: ortak klasör `../files/downloads`'tır (panelin Dosyalar
  sayfasının gördüğü yer). Samba, Jellyfin, qBittorrent ve Syncthing bunu bağlar. `/depo` yalnız Samba ayarlarından eklenir.
- Compose'a 11 servisin **hepsi** yazılır; yalnız seçilenler başlatılır. Seçilmeyenler `removed.json`'a yazılır (proje adı `services`),
  böylece Servisler sayfasında "Geri kur" kartı olarak durur.
- Caddy compose'a girmez (panel kurulumu zaten ayrı kurar). Var olan Caddyfile'a servis blokları eklenir; portlar bugünküler
  (18080, 18085, 18086, 18089, 18096, 18384, 19000, 13001). qBittorrent bloğu üç `header_up` satırını (Host, Origin,
  Referer) taşır; yoksa girişi büyük olasılıkla bozulur. Doğrulama tutmazsa eski dosya geri gelir.
- Güvenlik duvarı kuralları yalnız ev ağına eklenir: yukarıdaki portlar ve Stremio'nun 8088, 11470, 12470'i. Güvenlik
  duvarı o anda kurulu olmayabileceği için `apply` ufw'yi **kurar ama açmaz**; açmak yine Güvenlik adımının işidir.
- Sabit değer yoktur: IP, kullanıcı numarası (UID/GID) ve kullanıcı adları sunucudan gelir.
- Bir servis başlamazsa diğerleri sürer; sonuçta hangisinin başarısız olduğu yazılır. Adım yeniden çalıştırılabilir:
  kendi yazdığı kurulumu `basestack.json` işaretinden tanır. İkinci çalıştırma **yalnız ekler**: yeni işaretlenenleri
  başlatır, hiçbirini durdurmaz, var olan dosyaları baştan yazmaz; gereken parolalar yeniden sorulur.
- Hiç kurulmamış servisler `removed.json`'da ayrıca işaretlenir; kartlarında "kaldırıldı / Geri kur" yerine "Kur" yazar.

### Özel durumlar

- **Samba:** seçilmezse `.env`'e rastgele parola yazılır; "Geri kur" sonrası kullanıcı parolayı Samba ayarlarından belirler.
- **AdGuard:** başlamadan önce 53 numaralı port boşaltılır (`restore.sh` ile aynı yöntem), sonra ilk kurulum var olan
  `adguard_setup` ile tamamlanır. Sonradan "Geri kur" denirse panel ad ve parola sorar, aynı işlemleri yapar.
  Modemde DNS ayarı kullanıcıya kalır; ekran bunu söyler.
- **Vaultwarden:** bugünkü ayar (`SIGNUPS_ALLOWED=false`) ilk hesabın açılmasını engeller. Yeni kurulumda üyelik açık başlar
  (`.env`'de `VW_SIGNUPS=true`). Panel, üyelik açık olduğu sürece uyarı verir; Vaultwarden kartındaki **"Üyeliği kapat"**
  düğmesi kapatır. Canlıdaki `WEBSOCKET_ENABLED=true` satırı korunur (gerekli olup olmadığı doğrulanmadı).
- **Elle tamamlananlar:** Tailscale (giriş bağlantısı), Open WebUI (model), Stremio (sunucu adresi), qBittorrent (ilk parola
  günlükte), Portainer (yönetici hesabı hemen açılmalı), Jellyfin, Syncthing, Uptime Kuma (hesap). Ekran bunları söyler.

## 3. Linux kurulum rehberi

Sihirbazda Wi-Fi rehberinin yanında "Sıfırdan başlıyorum" rehberi: gerekenler (USB bellek, boşaltılacak bilgisayar),
Linux Mint indirme, USB'ye yazma, USB'den açma tuşları, **diskin tamamen silineceği uyarısı**, kurulum soruları, SSH açma,
IP bulma. Ekran adları gerçek bir kurulumda denenmeden "denendi" denmez.

## Doğrulama

- Birim testleri: üretilen compose/Caddy/`smb.conf` metni (üretilen compose'un `sambacfg` tarafından okunabildiği dahil),
  var olan kuruluma dokunmama, parolanın argümanlarda ve günlükte olmaması, seçilmeyenlerin başlatılmaması.
- **Bunlar gerçek Docker'ı sınamaz.** Gerçek deneme, `Ubuntu-24.04` WSL'inin atılabilir bir kopyasında yapılır (systemd
  açık); içine Docker kurmadan önce onay istenir. Orada Samba, Vaultwarden, Jellyfin, qBittorrent, Syncthing, Uptime Kuma ve
  Portainer başlatılıp Caddy üzerinden yoklanır. AdGuard (port 53), Stremio, Tailscale ve Open WebUI (ağ ayrıntısı / büyük
  imaj) ile güvenlik duvarının gerçek davranışı WSL'de kanıtlanamayabilir; bunlar için boş bir makine gerekir.
- Canlı sunucuda denenmez. Denenmeyen hiçbir servis için "çalışıyor" denmez.

## Uygulayana kalanlar

Servis açıklama metinleri, ekran yerleşimi, modül içi yapı, test düzeni.
