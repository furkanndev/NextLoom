"""NextLoom - Uygulama Katalogu: secilmis uygulamalari tek tikla kurar/kaldirir.

Her uygulama kendi docker compose projesi olarak ~/ev-sunucusu/apps/<id>/ altinda calisir (proje adi hlapp-<id>).
Ana ag erisimi Caddy uzerinden HTTPS ile (<sunucu-ip>:<port>) acilir; Caddyfile'a isaretli blok eklenir.
"""
import asyncio
import json
import os
import re
import secrets
import shutil
import time
from pathlib import Path

from aiohttp import web

import features as F

APPS_DIR = Path(os.environ.get("HLP_APPS_DIR", str(F.EV / "apps")))
CADDYFILE = Path(os.environ.get("HLP_CADDYFILE", str(F.EV / "caddy" / "Caddyfile")))
FIRST_PUBLIC = 18200
FIRST_HOST = 28200
EXTRA_SOURCES = ("169.254.0.0/16", "100.64.0.0/10")   # kablo-link adresleri ve Tailscale
MARK = "nextloom-app"
LEGACY_MARK = "homelab-app"   # eski surumde eklenen Caddy bloklari da taninir

# Her uygulama: aciklama yeni baslayanlar icindir. compose: {service govdesi}; {data} = veri klasoru, {media} = downloads
# Istege bagli alanlar:
#   env      {ad: deger}; degerde {url} = HTTPS adresi, {uid}/{gid} = panel kullanicisi, ${AD} = .env'deki gizli deger
#   secrets  [ad]: .env'e bir kez uretilir (0600), yeniden kurulumda degismez
#   user     True: konteyner panel kullanicisiyla calisir (kendisi root olmayan ve klasor sahipligini duzeltmeyen imajlar)
#   dirs     [data alti klasor]: Docker olusturursa root'a ait olur
#   files    {data alti yol: icerik}: her kurulumda yazilir (0600); {AD} = gizli deger
#   login    (kullanici, gizli ad): ilk hesabi panel uretir; "Ilk giris bilgisi" dugmesi gosterir
#   disk     imajin diskte kapladigi yer (GB); yalnizca alisilmadik buyukse yazilir
#   retired  neden: gelistirilmesi durmus uygulama; yeni kurulmaz, kurulu olan uyariyla calisir
CATALOG = [
    {"id": "it-tools", "name": "IT-Tools", "category": "Araçlar", "ram": 15, "internal": 80, "image": "corentinth/it-tools:latest",
     "desc": "Geliştiriciler ve ağ meraklıları için 80'den fazla çevrimiçi araç: parola üretici, JSON/Base64 çevirici, IP/alt ağ hesaplayıcı, QR kod ve daha fazlası.",
     "first": "Hesap gerekmez. Kurulumdan sonra doğrudan kullanabilirsiniz.", "volumes": []},
    {"id": "excalidraw", "name": "Excalidraw", "category": "Araçlar", "ram": 25, "internal": 80, "image": "excalidraw/excalidraw:latest",
     "desc": "El çizimi görünümlü beyaz tahta. Ağ şeması, akış diyagramı veya fikir taslağı çizmek için idealdir; kayıt tutmaz, tarayıcıda çalışır.",
     "first": "Hesap gerekmez.", "volumes": []},
    {"id": "openspeedtest", "name": "OpenSpeedTest", "category": "Ağ", "ram": 25, "internal": 3000, "image": "openspeedtest/latest",
     "desc": "Evdeki yerel ağ hız testi. Telefonunuzun Wi-Fi hızını sunucuya karşı ölçer; internet hızını değil, ev ağınızın içini test eder. Wi-Fi sorunlarını bulmak için çok işe yarar.",
     "first": "Hesap gerekmez; sayfayı açıp testi başlatın.", "volumes": []},
    {"id": "memos", "name": "Memos", "category": "Verimlilik", "ram": 60, "internal": 5230, "image": "neosmemo/memos:stable",
     "desc": "Hızlı not alma uygulaması (kısa notlar, yapılacaklar, bağlantılar). Twitter benzeri akışla çalışır, tüm veriler sizde kalır.",
     "first": "İlk açan kişi yönetici olur: kurulumdan hemen sonra siz hesabı oluşturun.", "volumes": ["{data}:/var/opt/memos"]},
    {"id": "navidrome", "name": "Navidrome", "category": "Medya", "ram": 70, "internal": 4533, "image": "deluan/navidrome:latest",
     "desc": "Kendi müzik arşivinizi akıtan hafif müzik sunucusu. Telefon uygulamalarıyla (Subsonic uyumlu) her yerden dinlersiniz. Müzikler 'downloads/music' klasöründen okunur.",
     "first": "İlk açan kişi yönetici olur. Müzik dosyalarını Dosyalar sayfasından downloads/music klasörüne yükleyin.", "volumes": ["{data}:/data", "{media}/music:/music:ro"],
     "mkdir": ["{media}/music"]},
    {"id": "audiobookshelf", "name": "Audiobookshelf", "category": "Medya", "ram": 150, "internal": 80, "image": "ghcr.io/advplyr/audiobookshelf:latest",
     "desc": "Sesli kitap ve podcast sunucusu. İlerlemenizi cihazlar arasında senkronlar. Dosyalar 'downloads/audiobooks' ve 'downloads/podcasts' klasörlerinden okunur.",
     "first": "İlk açan kişi yönetici olur; kurulumdan hemen sonra hesabı oluşturun.", "volumes": ["{data}/config:/config", "{data}/metadata:/metadata", "{media}/audiobooks:/audiobooks", "{media}/podcasts:/podcasts"],
     "mkdir": ["{media}/audiobooks", "{media}/podcasts"]},
    {"id": "freshrss", "name": "FreshRSS", "category": "Verimlilik", "ram": 100, "internal": 80, "image": "freshrss/freshrss:latest",
     "desc": "RSS haber okuyucu. Sevdiğiniz sitelerin yazılarını tek akışta toplar, reklamsız ve takipçisiz okursunuz.",
     "first": "Kurulum sihirbazı açılır: veritabanı olarak SQLite seçin ve yönetici hesabını oluşturun.", "volumes": ["{data}/data:/var/www/FreshRSS/data", "{data}/ext:/var/www/FreshRSS/extensions"],
     "env": {"TZ": "Europe/Istanbul", "CRON_MIN": "3,33"}},
    {"id": "drawio", "name": "draw.io", "category": "Araçlar", "ram": 160, "internal": 8080, "image": "jgraph/drawio:latest",
     "desc": "Akış şeması, ağ haritası ve diyagram çizimi. Hesap istemez, çizimlerinizi tarayıcıdan dosya olarak kaydedersiniz.",
     "first": "Hesap gerekmez.", "volumes": []},
    {"id": "filebrowser", "name": "Filebrowser", "category": "Araçlar", "ram": 30, "internal": 80, "image": "filebrowser/filebrowser:latest",
     "desc": "Tarayıcıdan dosya yöneticisi: 'downloads' klasörünü yükleyin, indirin, paylaşın. Panelin Dosyalar sayfasının çok kullanıcılı, paylaşım bağlantılı hali.",
     "first": "Giriş bilgisi ilk açılışta Servisler > Loglar'da yazar; yoksa admin / admin dener. İlk iş parolayı değiştirin.", "volumes": ["{data}/db:/database", "{media}:/srv"], "env": {"FB_DATABASE": "/database/filebrowser.db"},
     "retired": "Bu uygulamanın geliştirilmesi Eylül 2026'da durdu; artık güvenlik düzeltmesi almıyor. Panelin Dosyalar sayfasını kullanıp bunu kaldırmanız önerilir (indirilenler klasörünüz silinmez)."},
    {"id": "heimdall", "name": "Heimdall", "category": "Araçlar", "ram": 130, "internal": 80, "image": "lscr.io/linuxserver/heimdall:latest",
     "desc": "Tüm servislerinizi tek bir ana sayfada simge olarak toplar. Telefonunuza kısayol ekleyip her uygulamaya tek dokunuşla ulaşın.",
     "first": "Hesap gerekmez; 'Add application' ile servislerinizi ekleyin.", "volumes": ["{data}:/config"]},
    {"id": "homer", "name": "Homer", "category": "Araçlar", "ram": 12, "internal": 8080, "image": "b4bz/homer:latest",
     "desc": "Çok hafif, düz yazı dosyasıyla ayarlanan servis panosu. Heimdall'dan daha sade ve neredeyse hiç bellek kullanmaz.",
     "first": "Ayarlar 'config.yml' dosyasındadır (kurulum klasöründe assets); örnek bir sayfa hazır gelir.", "volumes": ["{data}:/www/assets"]},
    {"id": "changedetection", "name": "Changedetection", "category": "Araçlar", "ram": 70, "internal": 5000, "image": "ghcr.io/dgtlmoon/changedetection.io:latest",
     "desc": "Bir web sayfası değişince sizi uyarır: fiyat düşüşü, stokta ürün, duyuru sayfası. Siteyi periyodik kontrol eder.",
     "first": "Hesap gerekmez; izlemek istediğiniz adresi yazın.", "volumes": ["{data}:/datastore"]},
    {"id": "pairdrop", "name": "PairDrop", "category": "Ağ", "ram": 50, "internal": 3000, "image": "lscr.io/linuxserver/pairdrop:latest",
     "desc": "Aynı ağdaki telefon ve bilgisayarlar arasında dosya ve metin gönderme (AirDrop gibi). Kablo veya bulut gerekmez.",
     "first": "Hesap gerekmez; iki cihazda da sayfayı açın, birbirini görürler.", "volumes": []},
    {"id": "wallos", "name": "Wallos", "category": "Verimlilik", "ram": 25, "internal": 80, "image": "bellamy/wallos:latest",
     "desc": "Abonelik takipçisi: Netflix, bulut, alan adı gibi aylık/yıllık ödemelerinizi listeler, toplam maliyeti ve yenileme tarihlerini gösterir.",
     "first": "Kayıt ekranından hesabı siz oluşturun (ilk hesap yönetici olur).", "volumes": ["{data}:/var/www/html/db"]},
    {"id": "actual", "name": "Actual Budget", "category": "Verimlilik", "ram": 250, "internal": 5006, "image": "actualbudget/actual-server:latest",
     "desc": "Kişisel bütçe ve harcama takibi. Gelir-gider kategorileri, hedefler ve raporlar; verileriniz yalnızca sizde kalır.",
     "first": "İlk açılışta bir sunucu parolası belirlersiniz.", "volumes": ["{data}:/data"]},
    {"id": "mealie", "name": "Mealie", "category": "Ev ve Yaşam", "ram": 270, "internal": 9000, "image": "ghcr.io/mealie-recipes/mealie:latest",
     "desc": "Yemek tarifi arşivi: bir tarif sitesinin adresini yapıştırın, tarif temizce kaydedilir. Haftalık yemek planı ve alışveriş listesi de yapar.",
     "first": "Varsayılan giriş changeme@example.com / MyPassword. İlk iş bu bilgileri değiştirin.", "volumes": ["{data}:/app/data"]},
    {"id": "homebox", "name": "Homebox", "category": "Ev ve Yaşam", "ram": 20, "internal": 7745, "image": "ghcr.io/sysadminsmedia/homebox:latest",
     "desc": "Ev envanteri: eşyalarınızı, garanti ve fatura bilgilerini, nerede durduklarını kaydedin. Etiket ve QR kodla bulun.",
     "first": "Kayıt ekranından hesabı siz oluşturun.", "volumes": ["{data}:/data"],
     "secrets": ["HOMEBOX_PEPPER"], "env": {"TZ": "Europe/Istanbul", "HBOX_AUTH_API_KEY_PEPPER": "${HOMEBOX_PEPPER}"}},
    {"id": "grocy", "name": "Grocy", "category": "Ev ve Yaşam", "ram": 25, "internal": 80, "image": "lscr.io/linuxserver/grocy:latest",
     "desc": "Ev yönetimi: erzak stoğu, alışveriş listesi, temizlik ve bakım görevleri, tarifler. Evdeki her şeyin düzenli takibi.",
     "first": "Varsayılan giriş admin / admin. İlk iş parolayı değiştirin.", "volumes": ["{data}:/config"]},
    {"id": "gitea", "name": "Gitea", "category": "Geliştirme", "ram": 90, "internal": 3000, "image": "gitea/gitea:latest",
     "desc": "Kendi Git sunucunuz: GitHub'a benzer arayüzle kod ve notlarınızı sürüm geçmişiyle saklayın. Hafiftir.",
     "first": "Kurulum sayfası açılır: veritabanı olarak SQLite3'ü seçin, yönetici hesabını oluşturun.", "volumes": ["{data}:/data"]},
    {"id": "kavita", "name": "Kavita", "category": "Medya", "ram": 320, "internal": 5000, "image": "jvmilazz0/kavita:latest",
     "desc": "E-kitap, çizgi roman ve manga okuyucu. Kitaplarınızı tarayıcıdan okur, kaldığınız yeri hatırlar. Dosyalar 'downloads/books' klasöründen okunur.",
     "first": "İlk açan kişi yönetici olur. Kitapları Dosyalar sayfasından downloads/books klasörüne yükleyin.", "volumes": ["{data}:/kavita/config", "{media}/books:/books"], "mkdir": ["{media}/books"]},
    {"id": "ntfy", "name": "ntfy", "category": "Bildirim", "ram": 15, "internal": 80, "image": "binwiederhier/ntfy:latest",
     "desc": "Kendi bildirim sunucunuz: telefonunuza bildirim gönderir. Panelin uyarıları için de kullanabilirsiniz (Ayarlar > Bildirimler).",
     "first": "Bir konu adı seçin ve telefon uygulamasında bu sunucunun adresine abone olun. Panel için adres: https://SUNUCU_IP:PORT/konu-adi", "volumes": ["{data}:/var/cache/ntfy"], "command": ["serve"]},
    {"id": "immich", "name": "Immich", "category": "Medya", "ram": 1800, "internal": 2283, "custom": "immich", "image": "ghcr.io/immich-app/immich-server:v3",
     "desc": "Kendi Google Fotoğraflar'ınız: iPhone/Android uygulamasıyla fotoğraf ve videolarınızı konum ve çekim zamanı bilgileriyle, orijinal kalitede otomatik yedekler; harita, albüm, yüz ve nesne arama sunar. Tek uygulama beş konteyner çalıştırır. Fotoğraflar 'photos' klasöründe durur: uygulamayı verileriyle birlikte kaldırsanız bile bu klasöre dokunulmaz.",
     "first": "İlk açan kişi yönetici olur: hemen hesabı oluşturun. iPhone için önce Caddy kök sertifikasını (caddy/data/caddy/pki/authorities/local/root.crt) telefona kurup Ayarlar > Genel > Hakkında > Sertifika Güven Ayarları'ndan tam güveni açın; yoksa uygulama bağlanamaz.", "volumes": []},
    {"id": "chartfools", "name": "ChartFools", "category": "Finans", "ram": 250, "internal": 3100, "custom": "chartfools", "image": "chartfools:local",
     "desc": "Kripto, döviz, altın, BIST ve ABD borsası için maliyet ve kâr/zarar takibi yapan portföy uygulaması. Kaynak koddan sunucuda derlenir (ilk kurulum birkaç dakika sürer). Veritabanı 'data' klasöründe durur.",
     "first": "Giriş/parola yoktur: yalnızca yerel ağınızdan kullanın. Mevcut veriyi taşımak için kurulumdan önce portfolio.db dosyasını apps/chartfools/data klasörüne koyun.", "volumes": []},
    {"id": "stashnode", "name": "StashNode", "category": "Medya", "ram": 200, "internal": 8484, "custom": "stashnode", "image": "stashnode:local",
     "desc": "Instagram, X ve TikTok video ve fotoğraflarını telefondan gönderdiğiniz bağlantıyla indirir; dosyalar indirilenler klasöründeki StashNode altına kaydedilir. Kaynak koddan sunucuda derlenir.",
     "first": "iPhone Kestirmeler adresine bu sayfadaki HTTPS adresini yazın (telefona kök sertifika kurulu olmalı). İsterseniz apps/stashnode/.env dosyasına API_KEY yazıp o klasörde 'docker compose -p hlapp-stashnode up -d' çalıştırın (yalnızca yeniden başlatmak yetmez).", "volumes": [], "mkdir": ["{media}/StashNode"]},
    {"id": "paperless-ngx", "name": "Paperless-ngx", "category": "Verimlilik", "ram": 800, "internal": 8000, "custom": "paperless-ngx", "image": "ghcr.io/paperless-ngx/paperless-ngx:latest",
     "desc": "Belge arşivi: fatura, sözleşme, garanti belgesi gibi evrakları tarar, içindeki yazıyı okur (OCR, Türkçe ve İngilizce) ve aranabilir hale getirir. İki konteyner çalıştırır.",
     "first": "İlk açılış birkaç dakika sürer (Türkçe OCR paketi indirilir). Açılan sayfada yönetici hesabını hemen siz oluşturun. Belgeleri sayfadan yükleyin ya da 'downloads/paperless-inbox' klasörüne bırakın (alınan dosya bu klasörden silinir). 'Verileri de sil' ile kaldırırsanız arşivdeki belgeler de silinir.", "volumes": [], "mkdir": ["{media}/paperless-inbox"]},
    {"id": "bentopdf", "name": "BentoPDF", "category": "Araçlar", "ram": 20, "internal": 8080, "image": "ghcr.io/alam00000/bentopdf-simple:latest",
     "desc": "PDF araç kutusu: birleştirme, bölme, sıkıştırma, sayfa döndürme, imza ve dönüştürme. İşlemler tarayıcınızda yapılır, dosyanız sunucuya yüklenmez.",
     "first": "Hesap gerekmez; bir araç seçip PDF dosyanızı bırakın.", "volumes": []},
    {"id": "trilium", "name": "Trilium Notes", "category": "Verimlilik", "ram": 200, "internal": 8080, "image": "triliumnext/trilium:latest",
     "desc": "Kapsamlı not defteri ve kişisel bilgi arşivi: iç içe notlar, zengin metin, tablo, çizim ve güçlü arama. Kısa notlar için Memos, büyük arşiv için bu uygundur.",
     "first": "Açılan sayfada yeni belge oluşturmayı seçin ve parolanızı hemen belirleyin; unutulan parola geri getirilemez.", "volumes": ["{data}:/home/node/trilium-data"], "env": {"USER_UID": "{uid}", "USER_GID": "{gid}", "TZ": "Europe/Istanbul"}},
    {"id": "vikunja", "name": "Vikunja", "category": "Verimlilik", "ram": 60, "internal": 3456, "image": "vikunja/vikunja:latest",
     "desc": "Yapılacaklar ve proje takibi: listeler, kanban panosu, takvim görünümü, tekrarlayan görevler ve hatırlatıcılar. Görevleri aile bireyleriyle paylaşabilirsiniz.",
     "first": "Kayıt ekranından hesabınızı oluşturun. Kayıt ev ağınızdaki herkese açıktır.", "volumes": ["{data}/db:/db", "{data}/files:/app/vikunja/files"], "dirs": ["db", "files"], "user": True,
     "secrets": ["VIKUNJA_SECRET"], "env": {"VIKUNJA_SERVICE_PUBLICURL": "{url}", "VIKUNJA_SERVICE_SECRET": "${VIKUNJA_SECRET}", "VIKUNJA_SERVICE_TIMEZONE": "Europe/Istanbul"}},
    {"id": "linkding", "name": "linkding", "category": "Verimlilik", "ram": 240, "internal": 9090, "image": "ghcr.io/sissbruecker/linkding:latest",
     "desc": "Yer imi arşivi: kaydettiğiniz bağlantıları etiketleyin, arayın ve her cihazdan ulaşın. Tarayıcı eklentisiyle tek tıkla kaydeder.",
     "first": "Hesap hazır gelir: kullanıcı adı ve parola için 'İlk giriş bilgisi' düğmesine basın.", "volumes": ["{data}:/etc/linkding/data"],
     "secrets": ["LD_SUPERUSER_PASSWORD"], "login": ("admin", "LD_SUPERUSER_PASSWORD"),
     "env": {"LD_SUPERUSER_NAME": "admin", "LD_SUPERUSER_PASSWORD": "${LD_SUPERUSER_PASSWORD}", "LD_CSRF_TRUSTED_ORIGINS": "{url}"}},
    {"id": "lubelogger", "name": "LubeLogger", "category": "Ev ve Yaşam", "ram": 60, "internal": 8080, "image": "ghcr.io/hargata/lubelogger:latest",
     "desc": "Araç defteri: bakım, onarım, yakıt, sigorta ve vergi kayıtları. Kilometreye ya da tarihe göre bakım hatırlatır, toplam masrafı gösterir.",
     "first": "Başlangıçta parola sormaz: ev ağınızdaki herkes açabilir. Ayarlar (Settings) sayfasından 'Enable Authentication' ile parola koyun.", "volumes": ["{data}/data:/App/data", "{data}/keys:/root/.aspnet/DataProtection-Keys"]},
    {"id": "convertx", "name": "ConvertX", "category": "Araçlar", "ram": 60, "disk": 6, "internal": 3000, "image": "ghcr.io/c4illin/convertx:latest",
     "desc": "Dosya dönüştürücü: resim, video, ses, belge ve e-kitap biçimlerini birbirine çevirir. Dosyalar internetteki bir siteye değil kendi sunucunuza yüklenir. İçinde tüm dönüştürme araçları geldiği için diskte yaklaşık 6 GB yer kaplar.",
     "first": "İlk açan kişi hesabı oluşturur, sonra kayıt kapanır: kurulumdan hemen sonra siz oluşturun.", "volumes": ["{data}:/app/data"],
     "secrets": ["JWT_SECRET"], "env": {"PUID": "{uid}", "PGID": "{gid}", "JWT_SECRET": "${JWT_SECRET}", "TZ": "Europe/Istanbul"}},
    {"id": "privatebin", "name": "PrivateBin", "category": "Araçlar", "ram": 40, "internal": 8080, "image": "privatebin/nginx-fpm-alpine:latest",
     "desc": "Şifreli metin paylaşımı: parola ya da not gibi bir metni süreli veya tek okunuşluk bağlantıyla paylaşın. Metin tarayıcınızda şifrelenir, sunucu içeriği göremez.",
     "first": "Hesap gerekmez. Bağlantılar yalnızca ev ağınızdan (ya da Tailscale ile) açılır.", "volumes": ["{data}/store:/srv/data"], "dirs": ["store"], "user": True},
    {"id": "radicale", "name": "Radicale", "category": "Verimlilik", "ram": 40, "internal": 5232, "image": "ghcr.io/kozea/radicale:stable",
     "desc": "Takvim ve rehber sunucusu: telefon ve bilgisayarlarınız arasında takvim, görev ve kişileri bulut hesabı olmadan eşitler (CalDAV/CardDAV).",
     "first": "'İlk giriş bilgisi' ile girip bir takvim ya da rehber oluşturun, sonra telefonda CalDAV/CardDAV hesabı olarak bu sayfanın adresini ekleyin. Telefonda sunucu sertifikası kurulu olmalıdır.",
     "volumes": ["{data}/config:/etc/radicale:ro", "{data}/collections:/var/lib/radicale"], "dirs": ["config", "collections"], "user": True,
     "secrets": ["RADICALE_PASSWORD"], "login": ("admin", "RADICALE_PASSWORD"),
     "files": {"config/config": "[auth]\ntype = htpasswd\nhtpasswd_filename = /etc/radicale/users\nhtpasswd_encryption = plain\n\n[storage]\nfilesystem_folder = /var/lib/radicale/collections\n",
               "config/users": "admin:{RADICALE_PASSWORD}\n"}},
]
BY_ID = {a["id"]: a for a in CATALOG}

# Cok konteynerli uygulamalar: sablon + .env. @HOSTPORT@ install sirasinda yerlestirilir; sirlar (DB parolasi) sunucuda uretilir, depoda tutulmaz.
IMMICH_LOG = '    logging:\n      driver: json-file\n      options:\n        max-size: "10m"\n        max-file: "3"\n'
IMMICH_COMPOSE = (
    "services:\n"
    "  immich-server:\n"
    "    container_name: hlapp-immich\n"
    "    image: ghcr.io/immich-app/immich-server:${IMMICH_VERSION:-v3}\n"
    "    volumes:\n"
    "      - ${UPLOAD_LOCATION}:/data\n"
    "      - /etc/localtime:/etc/localtime:ro\n"
    "    env_file:\n      - .env\n"
    "    ports:\n"
    '      - "127.0.0.1:@HOSTPORT@:2283"\n'
    "    depends_on:\n      - redis\n      - database\n"
    "    restart: unless-stopped\n" + IMMICH_LOG +
    "\n  immich-machine-learning:\n"
    "    container_name: hlapp-immich-ml\n"
    "    image: ghcr.io/immich-app/immich-machine-learning:${IMMICH_VERSION:-v3}\n"
    "    mem_limit: 2g\n"
    "    volumes:\n      - model-cache:/cache\n"
    "    env_file:\n      - .env\n"
    "    environment:\n      MACHINE_LEARNING_MODEL_REVISION: v2\n"
    "    restart: unless-stopped\n" + IMMICH_LOG +
    "\n  redis:\n"
    "    container_name: hlapp-immich-redis\n"
    "    image: docker.io/valkey/valkey:9@sha256:418652cfb58ef879d4978c33553735d7147016032d5aefaa14c828e611eb9dfd\n"
    "    healthcheck:\n      test: redis-cli ping | grep -q PONG || exit 1\n"
    "    restart: unless-stopped\n" + IMMICH_LOG +
    "\n  database:\n"
    "    container_name: hlapp-immich-db\n"
    "    image: ghcr.io/immich-app/postgres:14-vectorchord0.4.3-pgvectors0.2.0@sha256:bcf63357191b76a916ae5eb93464d65c07511da41e3bf7a8416db519b40b1c23\n"
    "    environment:\n"
    "      POSTGRES_PASSWORD: ${DB_PASSWORD}\n      POSTGRES_USER: ${DB_USERNAME}\n      POSTGRES_DB: ${DB_DATABASE_NAME}\n"
    "      POSTGRES_INITDB_ARGS: '--data-checksums'\n"
    "      DB_STORAGE_TYPE: ${DB_STORAGE_TYPE:-SSD}\n"
    "    volumes:\n      - ${DB_DATA_LOCATION}:/var/lib/postgresql/data\n"
    "    shm_size: 128mb\n"
    "    restart: unless-stopped\n" + IMMICH_LOG +
    "\nvolumes:\n  model-cache:\n"
)


# ChartFools: hazir imaj yok, kaynak sunucuda derlenir (kaynak apps/ disinda: "verileri sil" kaynagi silmesin).
CHARTFOOLS_COMPOSE = (
    "services:\n"
    "  chartfools:\n"
    "    container_name: hlapp-chartfools\n"
    "    build:\n      context: @SRC@\n"
    "    image: chartfools:local\n"
    "    environment:\n      PF_DATA_DIR: /data\n      TZ: Europe/Istanbul\n"
    "    volumes:\n      - ./data:/data\n"
    "    ports:\n"
    '      - "127.0.0.1:@HOSTPORT@:3100"\n'
    "    restart: unless-stopped\n" + IMMICH_LOG
)


STASHNODE_COMPOSE = (
    "services:\n"
    "  stashnode:\n"
    "    container_name: hlapp-stashnode\n"
    "    build:\n      context: @SRC@\n"
    "    image: stashnode:local\n"
    "    environment:\n      - PUID=@UID@\n      - PGID=@GID@\n      - TZ=Europe/Istanbul\n      - API_KEY=${API_KEY:-}\n"
    "    volumes:\n      - \"@MEDIA@:/app/downloads\"\n      - ./data/config:/app/config\n      - ./data/db:/app/data\n@DISKS@"
    "    ports:\n"
    '      - "127.0.0.1:@HOSTPORT@:8484"\n'
    "    mem_limit: 512m\n"
    "    restart: unless-stopped\n" + IMMICH_LOG
)
# kaynaktan derlenen uygulamalar: kod services/sources/<id> altinda durur ve yedege girer
SOURCE_APPS = {"chartfools": CHARTFOOLS_COMPOSE, "stashnode": STASHNODE_COMPOSE}

# Paperless-ngx: web sunucusu + Valkey. Belgeler ./data altinda (yedege girer); Valkey yalnizca is kuyrugudur, birimi yoktur.
# PAPERLESS_URL olmadan Caddy arkasinda giris CSRF hatasi verir; port her kurulumda degisebildigi icin .env'de degil buradadir.
PAPERLESS_COMPOSE = (
    "services:\n"
    "  paperless:\n"
    "    container_name: hlapp-paperless-ngx\n"
    "    image: ghcr.io/paperless-ngx/paperless-ngx:latest\n"
    "    depends_on:\n      - broker\n"
    "    environment:\n"
    "      - PAPERLESS_REDIS=redis://broker:6379\n"
    "      - PAPERLESS_DBENGINE=sqlite\n"
    "      - PAPERLESS_SECRET_KEY=${PAPERLESS_SECRET_KEY}\n"
    "      - PAPERLESS_URL=@URL@\n"
    "      - PAPERLESS_TIME_ZONE=Europe/Istanbul\n"
    "      - PAPERLESS_OCR_LANGUAGES=tur\n"
    "      - PAPERLESS_OCR_LANGUAGE=tur+eng\n"
    "      - PAPERLESS_WEBSERVER_WORKERS=1\n"
    "      - PAPERLESS_TASK_WORKERS=1\n"
    "      - USERMAP_UID=@UID@\n"
    "      - USERMAP_GID=@GID@\n"
    "    volumes:\n"
    "      - ./data/data:/usr/src/paperless/data\n"
    "      - ./data/media:/usr/src/paperless/media\n"
    "      - ./data/export:/usr/src/paperless/export\n"
    '      - "@CONSUME@:/usr/src/paperless/consume"\n'
    "    ports:\n"
    '      - "127.0.0.1:@HOSTPORT@:8000"\n'
    "    restart: unless-stopped\n" + IMMICH_LOG +
    "\n  broker:\n"
    "    container_name: hlapp-paperless-ngx-redis\n"
    "    image: docker.io/valkey/valkey:9-alpine\n"
    "    restart: unless-stopped\n" + IMMICH_LOG
)


async def is_rotational(path: Path) -> bool:
    """Veri klasorunun bulundugu disk donen (HDD) mi? Bilinmiyorsa False."""
    rc, out = await F.sh("df", "--output=source", str(path), timeout=5)
    src = out.strip().splitlines()[-1].strip() if rc == 0 and out.strip() else ""
    if not src.startswith("/dev/"):
        return False
    rc, out = await F.sh("lsblk", "-sno", "ROTA", src, timeout=5)
    return rc == 0 and "1" in out.split()


def read_env(p: Path) -> dict:
    env = {}
    try:
        for ln in p.read_text().splitlines():
            k, sep, v = ln.partition("=")
            if sep and not k.startswith("#"):
                env[k.strip()] = v.strip()
    except OSError:
        pass
    return env


def stashnode_disks() -> str:
    """StashNode'un indirebilecegi diskler. Her kurulumda yazilir: elle eklenen satir yeniden kurulumda kayboluyordu.
    /depo gercekten bagli degilse verilmez (dosyalar sessizce sistem diskine giderdi). Panelden baglanan diskler rslave
    sayesinde sonradan da gorunur."""
    lines = "      - /mnt/nextloom:/app/diskler:rslave\n"
    if os.path.ismount(F.DEPO):
        folder = F.DEPO / "StashNode"
        try:
            folder.mkdir(exist_ok=True)   # Docker olusturursa root'a ait olur
        except OSError:
            return lines
        lines = f'      - "{folder}:/app/depo"\n' + lines
    return lines


async def write_custom(a: dict, hostport: int, d: Path, library: Path, url: str = ""):
    """Cok konteynerli uygulamanin compose + .env dosyalarini yazar. Var olan .env'e (ozellikle DB parolasina) dokunmaz:
    kaldir-sonra-yeniden-kur akisinda veritabani parolasi degisirse mevcut veritabani acilmaz."""
    if a["custom"] in SOURCE_APPS:
        src = F.EV / "sources" / a["custom"]
        if not (src / "Dockerfile").exists():
            raise RuntimeError("Kaynak kod sunucuda yok. Windows uygulamasında Kurulum Sihirbazı > Projelerim adımından proje klasörünü gönderin, sonra yeniden 'Kur' deyin.")
        text = SOURCE_APPS[a["custom"]]
        for mark, value in (("@HOSTPORT@", hostport), ("@SRC@", src), ("@MEDIA@", F.DOWNLOADS / "StashNode"), ("@DISKS@", stashnode_disks() if a["custom"] == "stashnode" else ""), ("@UID@", os.getuid()), ("@GID@", os.getgid())):
            text = text.replace(mark, str(value))
        (d / "docker-compose.yml").write_text(text)
        return
    if a["custom"] == "paperless-ngx":
        for name in ("data", "media", "export"):   # Docker olusturursa root'a ait olur
            (d / "data" / name).mkdir(parents=True, exist_ok=True)
        text = PAPERLESS_COMPOSE
        for mark, value in (("@HOSTPORT@", hostport), ("@URL@", url), ("@CONSUME@", F.DOWNLOADS / "paperless-inbox"), ("@UID@", os.getuid()), ("@GID@", os.getgid())):
            text = text.replace(mark, str(value))
        (d / "docker-compose.yml").write_text(text)
        envp = d / ".env"
        if not read_env(envp).get("PAPERLESS_SECRET_KEY"):
            write_private(envp, f"PAPERLESS_SECRET_KEY={secrets.token_urlsafe(48)}\n")
        return
    (d / "docker-compose.yml").write_text(IMMICH_COMPOSE.replace("@HOSTPORT@", str(hostport)))
    envp = d / ".env"
    if envp.exists() and read_env(envp).get("DB_PASSWORD"):
        return
    lines = [f"UPLOAD_LOCATION={library}", f"DB_DATA_LOCATION={d / 'data' / 'postgres'}", "TZ=Europe/Istanbul", "IMMICH_VERSION=v3",
             f"DB_PASSWORD={secrets.token_hex(16)}", "DB_USERNAME=postgres", "DB_DATABASE_NAME=immich"]
    if await is_rotational(d):
        lines.append("DB_STORAGE_TYPE=HDD")
    write_private(envp, "\n".join(lines) + "\n")


def write_private(p: Path, text: str):
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)


def prepare_app(a: dict, d: Path, url: str = ""):
    """Bildirimsel alanlarin dosyalarini hazirlar: data alti klasorler, .env'deki gizli degerler, ayar dosyalari."""
    data = d / "data"
    for name in a.get("dirs", []):
        (data / name).mkdir(parents=True, exist_ok=True)
    envp = d / ".env"
    env = read_env(envp)
    missing = [k for k in a.get("secrets", []) if not env.get(k)]
    if missing:   # var olan deger korunur: hesap parolasi ve oturum anahtari yeniden kurulumda degismemeli
        env.update({k: secrets.token_urlsafe(24) for k in missing})
        write_private(envp, "".join(f"{k}={v}\n" for k, v in env.items()))
    for name, text in a.get("files", {}).items():
        for k in a.get("secrets", []):
            text = text.replace("{" + k + "}", env[k])
        (data / name).parent.mkdir(parents=True, exist_ok=True)
        write_private(data / name, text)


async def answers(port: int) -> bool:
    """Uygulama HTTP'ye yanit veriyor mu? Docker baglantiyi uygulama hazir olmadan da kabul eder; bu yuzden yanitin kendisi okunur."""
    w = None
    try:
        rd, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), 3)
        w.write(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        await w.drain()
        return (await asyncio.wait_for(rd.read(5), 10)).startswith(b"HTTP/")
    except (OSError, asyncio.TimeoutError):
        return False
    finally:
        if w:
            w.close()


async def wait_ready(name: str, port: int, timeout: float) -> str:
    """Uygulama yanit verene kadar bekler. '' = hazir, yoksa kullaniciya gosterilecek neden."""
    end = time.monotonic() + timeout
    while True:
        if await answers(port):
            return ""
        rc, out = await F.sh("docker", "inspect", "-f", "{{.State.Status}} {{.RestartCount}}", name, timeout=10)
        state, _, count = out.strip().partition(" ")
        if rc == 0 and state in ("exited", "dead"):
            return "Kuruldu ama uygulama açılırken kapandı. Servisler sayfasından loglarına bakın."
        if rc == 0 and count.isdigit() and int(count) >= 3:
            return "Kuruldu ama uygulama sürekli yeniden başlıyor. Servisler sayfasından loglarına bakın."
        if time.monotonic() >= end:
            return "Kuruldu ama henüz yanıt vermiyor. Birkaç dakika sonra 'Aç' ile deneyin; açılmazsa Servisler sayfasından loglarına bakın."
        await asyncio.sleep(2)


async def open_firewall(port: int, comment: str) -> bool:
    """Ev agina izin kurali ekler. ufw kurulu degilse sorun yoktur (True); ufw hata verirse False."""
    ok = True
    for src in await lan_sources():
        rc, out = await F.sh("ufw", "allow", "from", src, "to", "any", "port", str(port), "proto", "tcp", "comment", comment, sudo=True, mut=True)
        if rc != 0 and "bulunamadı" not in out and "command not found" not in out:
            ok = False
    return ok


JOBS: dict[str, dict] = {}


def state_file(core) -> Path:
    return core.DATA / "apps.json"


def load_state(core) -> dict:
    try:
        return json.loads(state_file(core).read_text())
    except (OSError, ValueError):
        return {}


def save_state(core, st: dict):
    core.DATA.mkdir(parents=True, exist_ok=True)
    tmp = state_file(core).with_suffix(".tmp")
    tmp.write_text(json.dumps(st))
    os.chmod(tmp, 0o600)
    tmp.replace(state_file(core))


def svc_name(app_id: str) -> str:
    return f"hlapp-{app_id}"


def backup_plan(core) -> list:
    """Kurulu katalog uygulamalarinin yedege girecek dosyalari (kurulu olmayanlar atlanir).

    Kullanici verisi: apps/<id>/docker-compose.yml, .env (Immich DB parolasi) ve apps/<id>/data ({data} baglamalarinin hepsi
    buradadir; Immich'in Postgres klasoru de). {media} baglamalari (~/ev-sunucusu/downloads) ve Immich fotograf kutuphanesi
    (~/ev-sunucusu/photos) apps/ disindadir ve buyuk olduklari icin yedege girmez.
    stop=True: verisi olan uygulama, arsivlenirken kisa sure durdurulur (SQLite/Postgres dosyalari tutarli kopyalansin).
    """
    out = []
    for aid in load_state(core):
        a = BY_ID.get(aid)
        d = APPS_DIR / aid
        if not a or not d.exists():
            continue
        paths = [p for p in (d / "docker-compose.yml", d / ".env", d / "data") if p.exists()]
        extra = []   # durdurmadan kopyalanabilen ek dosyalar
        if a.get("custom") in SOURCE_APPS and (F.EV / "sources" / aid).exists():
            extra.append(F.EV / "sources" / aid)   # derleme kaynagi: yeni sunucuda imaj bundan yeniden derlenir
        skipped = []
        if a.get("custom") == "immich":
            skipped.append(str(F.PHOTOS))
        skipped += [x.format(media=F.DOWNLOADS) for x in a.get("mkdir", []) if a.get("custom")]
        skipped += sorted({str(Path(v.split(":")[0].format(data="", media=F.DOWNLOADS))) for v in a.get("volumes", []) if "{media}" in v})
        out.append({"id": aid, "name": a["name"], "dir": d, "paths": paths, "extra": extra, "skipped": skipped,
                    "stop": bool(a.get("volumes") or a.get("custom")) and (d / "data").exists()})
    # zip ile yuklenen kendi projeleri: veri + kaynak (imaj geri yuklemede kaynaktan derlenir)
    try:
        customs = json.loads((core.DATA / "custom_apps.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        customs = {}
    for aid, rec in customs.items():
        d, src = APPS_DIR / f"custom-{aid}", F.EV / "sources" / f"custom-{aid}"
        if rec.get("project") and d.exists():
            out.append({"id": f"custom-{aid}", "name": rec.get("name", aid), "dir": d,
                        "paths": [p for p in (d / "docker-compose.yml", d / ".env", d / "data") if p.exists()],
                        "extra": [src] if src.exists() else [], "skipped": [], "stop": (d / "data").exists()})
    return out


def register_services(core):
    """Kurulu katalog uygulamalarini Servisler listesine ekler."""
    for aid, st in load_state(core).items():
        a = BY_ID.get(aid)
        if a:
            core.SERVICES[svc_name(aid)] = {"label": a["name"], "desc": a["desc"][:60], "port": st["pubport"], "critical": None}


def compose_text(a: dict, hostport: int, data: Path, media: Path, url: str = "") -> str:
    vols = [v.format(data=data, media=media) for v in a.get("volumes", [])]
    lines = ["services:", f"  {a['id']}:", f"    image: {a['image']}", f"    container_name: {svc_name(a['id'])}", "    restart: unless-stopped",
             "    logging:", "      driver: json-file", "      options:", '        max-size: "10m"', '        max-file: "3"',
             "    ports:", f'      - "127.0.0.1:{hostport}:{a["internal"]}"']
    if a.get("user"):
        lines.append(f'    user: "{os.getuid()}:{os.getgid()}"')
    if a.get("command"):
        lines.append("    command: [" + ", ".join(json.dumps(c) for c in a["command"]) + "]")
    env = a.get("env")
    if env:
        lines.append("    environment:")
        for k, v in env.items():
            for mark, value in (("{url}", url), ("{uid}", os.getuid()), ("{gid}", os.getgid())):
                v = v.replace(mark, str(value))
            lines.append(f"      - {k}={v}")
    if vols:
        lines.append("    volumes:")
        lines += [f'      - "{v}"' for v in vols]
    return "\n".join(lines) + "\n"


def caddy_block(app_id: str, ip: str, pubport: int, hostport: int) -> str:
    return (f"# BEGIN {MARK} {app_id}\n{ip}:{pubport} {{\n\ttls internal {{\n\t\tprotocols tls1.2 tls1.3\n\t}}\n\treverse_proxy 127.0.0.1:{hostport}\n"
            f"\theader {{\n\t\tStrict-Transport-Security \"max-age=31536000\"\n\t\t-Server\n\t}}\n}}\n# END {MARK} {app_id}\n")


def strip_block(text: str, app_id: str) -> str:
    for mk in (MARK, LEGACY_MARK):
        text = re.sub(rf"\n?# BEGIN {mk} {re.escape(app_id)}\n.*?# END {mk} {re.escape(app_id)}\n", "\n", text, flags=re.S)
    return text


async def lan_ip() -> str:
    rc, out = await F.sh("ip", "route", "get", "1.1.1.1", timeout=5)
    m = re.search(r"src (\S+)", out)
    return m.group(1) if m else "127.0.0.1"


async def lan_sources() -> list:
    """Guvenlik duvari kurallarinin kaynagi: bu sunucunun bagli oldugu ozel (LAN) alt aglar + Tailscale/link-local."""
    import ipaddress
    rc, out = await F.sh("ip", "-o", "-4", "addr", "show", "scope", "global", timeout=5)
    nets = []
    for m in re.finditer(r"^\d+:\s+(\S+)\s+inet (\d+\.\d+\.\d+\.\d+/\d+)", out, re.M):
        if m.group(1).startswith(("docker", "br-", "veth", "virbr", "tailscale", "lo")):   # konteyner koprulerini dis agdan ayir
            continue
        try:
            n = ipaddress.ip_interface(m.group(2)).network
        except ValueError:
            continue
        if n.is_private and n.prefixlen >= 16 and str(n) not in nets:
            nets.append(str(n))
    return nets + list(EXTRA_SOURCES)


async def tailscale_ip() -> str:
    """Bu sunucunun Tailscale (100.64.0.0/10) adresi; Tailscale kapali ya da giris yapilmamissa ''."""
    import ipaddress
    rc, out = await F.sh("ip", "-o", "-4", "addr", "show", "dev", "tailscale0", timeout=5)
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/", out) if rc == 0 else None
    if m and ipaddress.ip_address(m.group(1)) in ipaddress.ip_network("100.64.0.0/10"):
        return m.group(1)
    return ""


_SITE_LINE = re.compile(r"^(?P<ip>\d+\.\d+\.\d+\.\d+):(?P<port>\d+)(?:, \d+\.\d+\.\d+\.\d+:(?P=port))? \{$", re.M)


def add_tailscale(text: str, ts_ip: str) -> str:
    """'<LAN-ip>:<port> {' bloklarina Tailscale adresini ekler: Caddy sertifikayi her iki adres icin de uretir
    (yoksa telefon 100.x ile baglanirken sertifika adi uyusmaz). Yinelenen cagrilarda degismez; ts_ip '' ise dokunmaz."""
    if not ts_ip:
        return text

    def repl(m):
        if m["ip"].startswith(("100.", "127.")) or m["ip"] == ts_ip:   # Tailscale/loopback blogu zaten tek adres
            return m[0]
        return f"{m['ip']}:{m['port']}, {ts_ip}:{m['port']} {{"
    return _SITE_LINE.sub(repl, text)


async def local_ips() -> set:
    rc, out = await F.sh("ip", "-o", "-4", "addr", "show", timeout=5)
    return set(re.findall(r"inet (\d+\.\d+\.\d+\.\d+)/", out)) if rc == 0 else set()


_SITE_REST = re.compile(r"^(?P<ip>\d+\.\d+\.\d+\.\d+):(?P<port>\d+)(?P<rest>(?:, \d+\.\d+\.\d+\.\d+:(?P=port))?) \{$", re.M)


def fix_lan_ip(text: str, lan: str, local: set) -> str:
    """Bu makinede artik bulunmayan ozel (LAN) adresle yazilmis blok basliklarini guncel LAN adresine cevirir.
    Hala makinede olan adreslere (ornegin dogrudan kablo 10.10.10.1) ve Tailscale/loopback'e dokunmaz."""
    import ipaddress
    if not lan or lan.startswith("127."):
        return text

    def repl(m):
        ip = m["ip"]
        if ip in local or ip == lan or ip.startswith(("100.", "127.")) or not ipaddress.ip_address(ip).is_private:
            return m[0]
        return f"{lan}:{m['port']}{m['rest']} {{"
    return _SITE_REST.sub(repl, text)


async def sync_addresses():
    """Var olan Caddyfile'i guncel adreslere uydurur: degisen LAN adresi + Tailscale adresi. Degisiklik yoksa Caddy'ye dokunmaz."""
    if not CADDYFILE.exists():
        return False
    text = CADDYFILE.read_text()
    new = fix_lan_ip(text, await lan_ip(), await local_ips())
    lan_changed = new != text
    new = add_tailscale(new, await tailscale_ip())
    if new == text:
        return False
    await caddy_apply(new)
    if lan_changed:   # yeni alt agdan erisim icin guvenlik duvari kurallari da eksik olabilir (ayni kural varsa ufw atlar)
        ports = sorted({int(m["port"]) for m in _SITE_REST.finditer(new)})
        for src in await lan_sources():
            for port in ports:
                await F.sh("ufw", "allow", "from", src, "to", "any", "port", str(port), "proto", "tcp", "comment", "NextLoom LAN adresi", sudo=True, mut=True)
    return True


async def caddy_apply(new_text: str):
    """Caddyfile'i yazar, dogrular, Caddy'yi yeniden baslatir. Gecersizse eski haline doner."""
    new_text = add_tailscale(new_text, await tailscale_ip())
    old = CADDYFILE.read_text()
    bak = CADDYFILE.with_name(CADDYFILE.name + ".bak-nextloom")
    shutil.copy2(CADDYFILE, bak)
    CADDYFILE.write_text(new_text)
    rc, out = await F.sh("docker", "run", "--rm", "-v", f"{CADDYFILE}:/etc/caddy/Caddyfile:ro", "caddy:2", "caddy", "validate", "--config", "/etc/caddy/Caddyfile", timeout=90)
    if rc != 0 and not F.DRYRUN:
        CADDYFILE.write_text(old)
        raise RuntimeError("Caddy ayarı geçersiz, eski haline döndürüldü: " + out.strip()[-200:])
    rc, out = await F.sh("docker", "restart", "caddy", timeout=60, mut=True)
    if rc != 0:
        CADDYFILE.write_text(old)
        await F.sh("docker", "restart", "caddy", timeout=60, mut=True)
        raise RuntimeError("Caddy yeniden başlatılamadı: " + out.strip()[-200:])


def free_port(start: int, used: set, probe_listen: set) -> int:
    p = start
    while p in used or p in probe_listen:
        p += 1
    return p


async def listening_ports() -> set:
    rc, out = await F.sh("ss", "-tlnH", timeout=8)
    s = set()
    for ln in out.splitlines():
        c = ln.split()
        if len(c) >= 4 and c[3].rpartition(":")[2].isdigit():
            s.add(int(c[3].rpartition(":")[2]))
    return s


def register(app, core):
    r = app.router
    audit = core.audit
    register_services(core)

    async def install(aid: str, request):
        a = BY_ID[aid]
        job = JOBS[aid]
        st = load_state(core)
        try:
            used_pub = {v["pubport"] for v in st.values()}
            used_host = {v["hostport"] for v in st.values()}
            listen = await listening_ports()
            pub = free_port(FIRST_PUBLIC, used_pub, listen)
            host = free_port(FIRST_HOST, used_host, listen)
            d = APPS_DIR / aid
            data = d / "data"
            media = F.DOWNLOADS
            library = F.PHOTOS   # apps/<id> disinda: "verileri sil" secenegi fotograflari silmesin
            for p in [data] + [Path(x.format(media=media)) for x in a.get("mkdir", [])] + ([library] if a.get("custom") == "immich" else []):
                p.mkdir(parents=True, exist_ok=True)
            ip = await lan_ip()
            if a.get("custom"):
                await write_custom(a, host, d, library, f"https://{ip}:{pub}")
            else:
                prepare_app(a, d, f"https://{ip}:{pub}")
                (d / "docker-compose.yml").write_text(compose_text(a, host, data, media, f"https://{ip}:{pub}"))
            job.update(state="running", step="İmaj indiriliyor ve konteyner başlatılıyor...")
            build = ["--build"] if a.get("custom") in SOURCE_APPS else []   # eski imaj duruyorsa yeni kaynak yok sayilmasin
            rc, out = await F.sh("docker", "compose", "-p", svc_name(aid), "-f", str(d / "docker-compose.yml"), "up", "-d", *build, timeout=1800 if a.get("custom") else 900, mut=True)
            if rc != 0:
                raise RuntimeError("Konteyner başlatılamadı: " + out.strip()[-300:])
            job.update(step="HTTPS erişimi hazırlanıyor (Caddy yeniden başlayacak)...")
            text = strip_block(CADDYFILE.read_text(), aid).rstrip("\n") + "\n\n" + caddy_block(aid, ip, pub, host)
            await caddy_apply(text)
            fw_ok = await open_firewall(pub, f"NextLoom App {aid}")
            st[aid] = {"pubport": pub, "hostport": host, "installed": int(time.time())}
            save_state(core, st)
            register_services(core)
            audit(request, "katalog.kuruldu", f"{aid} :{pub}")
            job.update(step="Uygulamanın açılması bekleniyor...")
            problem = "" if F.DRYRUN else await wait_ready(svc_name(aid), host, 420 if a.get("custom") else 120)
            if not problem and not fw_ok:
                problem = "Kuruldu ama güvenlik duvarı kuralı eklenemedi; başka cihazlardan açılmayabilir. Güvenlik sayfasına bakın."
            job.update(state="error" if problem else "done", step=problem or "Hazır")
            if problem:
                audit(request, "katalog.uyari", f"{aid}: {problem[:120]}")
        except Exception as e:  # noqa: BLE001
            job.update(state="error", step=str(e)[:300])
            audit(request, "katalog.hata", f"{aid}: {str(e)[:120]}")

    async def remove(aid: str, request, wipe: bool):
        job = JOBS[aid]
        st = load_state(core)
        try:
            d = APPS_DIR / aid
            if (d / "docker-compose.yml").exists():
                args = ["docker", "compose", "-p", svc_name(aid), "-f", str(d / "docker-compose.yml"), "down"] + (["-v"] if wipe else [])
                await F.sh(*args, timeout=120, mut=True)
            info = st.get(aid)
            if CADDYFILE.exists() and any(f"BEGIN {mk} {aid}" in CADDYFILE.read_text() for mk in (MARK, LEGACY_MARK)):
                await caddy_apply(strip_block(CADDYFILE.read_text(), aid).rstrip("\n") + "\n")
            if info:
                for src in await lan_sources():
                    await F.sh("ufw", "delete", "allow", "from", src, "to", "any", "port", str(info["pubport"]), "proto", "tcp", sudo=True, mut=True)
            if wipe and d.exists():
                await F.sh("rm", "-rf", str(d), sudo=True, mut=True)
            st.pop(aid, None)
            save_state(core, st)
            core.SERVICES.pop(svc_name(aid), None)
            await core.domains_sync()   # uygulamanin alan adi da gider
            job.update(state="done", step="Kaldırıldı")
            audit(request, "katalog.kaldirildi", f"{aid} veri_silindi={wipe}")
        except Exception as e:  # noqa: BLE001
            job.update(state="error", step=str(e)[:300])

    async def api_catalog(request):
        from advparse import extract_container_version, image_tag
        ps, _ = await core.docker_state()
        st = load_state(core)  # docker_state beklerken degisebilir; durumu en son oku
        by = {c.get("Names"): c for c in ps}
        m = core.METRICS.latest
        free = (m.get("mem_total", 0) - m.get("mem_used", 0)) if m else None
        out = []
        for a in CATALOG:
            i = st.get(a["id"])
            if a.get("retired") and not i:
                continue
            c = by.get(svc_name(a["id"]))
            ver = extract_container_version(c) if c else image_tag(a.get("image", ""))
            out.append({k: a[k] for k in ("id", "name", "category", "desc", "ram", "first")} | {
                "installed": bool(i), "running": bool(c and c.get("State") == "running"),
                "port": i["pubport"] if i else None, "version": ver,
                "retired": a.get("retired"), "disk": a.get("disk"), "login": bool(i and a.get("login")),
                "job": JOBS.get(a["id"], {}).get("state"), "step": JOBS.get(a["id"], {}).get("step")})
        return web.json_response({"apps": out, "free_ram": free, "disk_free": shutil.disk_usage(F.EV).free if F.EV.exists() else None})

    async def api_install(request):
        aid = request.match_info["id"]
        if aid not in BY_ID:
            return F.bad("Bilinmeyen uygulama.", 404)
        if BY_ID[aid].get("retired"):
            return F.bad("Bu uygulamanın geliştirilmesi durdu; yeni kurulum yapılmıyor.", 410)
        b = await request.json()
        await F.reauth(core, request, b.get("password", ""))
        if aid in load_state(core):
            return F.bad("Zaten kurulu.", 409)
        if JOBS.get(aid, {}).get("state") == "running":
            return F.bad("İşlem sürüyor.", 409)
        JOBS[aid] = {"state": "running", "step": "Başlıyor..."}
        asyncio.create_task(install(aid, request))
        return web.json_response({"ok": True})

    async def api_remove(request):
        aid = request.match_info["id"]
        if aid not in BY_ID or aid not in load_state(core):
            return F.bad("Kurulu değil.", 404)
        b = await request.json()
        await F.reauth(core, request, b.get("password", ""))
        if JOBS.get(aid, {}).get("state") == "running":
            return F.bad("İşlem sürüyor.", 409)
        JOBS[aid] = {"state": "running", "step": "Kaldırılıyor..."}
        asyncio.create_task(remove(aid, request, bool(b.get("wipe"))))
        return web.json_response({"ok": True})

    async def api_login_info(request):
        """Panelin urettigi ilk hesabin bilgisi. Kullanici parolayi uygulamada degistirdiyse eski deger gorunur."""
        aid = request.match_info["id"]
        login = BY_ID.get(aid, {}).get("login")
        if not login or aid not in load_state(core):
            return F.bad("Bu uygulama için kayıtlı giriş bilgisi yok.", 404)
        b = await request.json()
        await F.reauth(core, request, b.get("password", ""))
        pw = read_env(APPS_DIR / aid / ".env").get(login[1])
        if not pw:
            return F.bad("Giriş bilgisi dosyası bulunamadı.", 404)
        audit(request, "katalog.giris_bilgisi", aid)
        return web.json_response({"user": login[0], "password": pw})

    r.add_get("/api/catalog", api_catalog)
    r.add_post("/api/catalog/{id}/login", api_login_info)
    r.add_post("/api/catalog/{id}/install", api_install)
    r.add_post("/api/catalog/{id}/remove", api_remove)

    async def address_sync_ctx(_app):
        async def loop():
            await asyncio.sleep(30)   # Caddy ve Tailscale konteynerleri acilista ayaga kalksin
            while True:
                try:
                    if await sync_addresses():
                        core.audit_sys("katalog.adresler", "Caddy blok adresleri guncellendi")
                except Exception as e:  # noqa: BLE001
                    core.audit_sys("katalog.adresler_hata", type(e).__name__)
                await asyncio.sleep(600)   # Tailscale sonradan kurulur/giris yapilirsa da yakalansin
        t = asyncio.create_task(loop())
        yield
        t.cancel()

    app.cleanup_ctx.append(address_sync_ctx)
