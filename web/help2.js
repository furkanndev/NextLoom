"use strict";
/* Yardim: yeni baslayanlar icin NextLoom rehberleri. help.js'in GUIDES ve DIAGRAMS nesnelerini genisletir. */

DIAGRAMS.katman = () => svgBox(720, 300,
  box(110, 236, 500, 44, "Donanım", "dim", "Dizüstü bilgisayar: işlemci, bellek, disk, ağ kartı"),
  box(110, 184, 500, 44, "İşletim sistemi", "", "Linux Mint: sürücüler, ağ, kullanıcılar, güvenlik duvarı"),
  box(110, 132, 500, 44, "Docker", "", "Uygulamaları yalıtılmış konteynerlerde çalıştırır"),
  box(110, 80, 500, 44, "Servisler", "accent", "AdGuard, Jellyfin, Vaultwarden, Samba..."),
  box(110, 28, 500, 44, "Erişim", "accent", "Caddy (HTTPS) + NextLoom + Tailscale"),
  sv("text", { x: 20, y: 150, class: "dg-s", transform: "rotate(-90 20 150)" }, "yukarı çıkıldıkça kullanıcıya yaklaşır"));

DIAGRAMS.ag = () => svgBox(720, 240,
  box(280, 10, 160, 44, "İnternet", "dim", "internet operatörü"), arrow(360, 54, 360, 84),
  box(260, 84, 200, 56, "Router", "accent", "192.168.1.1 (ağ geçidi + DHCP)"),
  arrow(300, 140, 120, 176), arrow(360, 140, 360, 176), arrow(420, 140, 600, 176),
  box(30, 176, 180, 54, "Windows PC", "", "192.168.1.20"), box(270, 176, 180, 54, "Sunucu", "accent", "{ip} + portlar"), box(510, 176, 180, 54, "Telefon", "", "192.168.1.x (DHCP)"));

DIAGRAMS.yol = () => svgBox(720, 130,
  sv("line", { x1: 40, y1: 60, x2: 680, y2: 60, class: "dg-l" }),
  ...[["1. hafta", "Temel", "yedek + parola"], ["2. hafta", "Ağ", "DNS + sabit IP"], ["3. hafta", "Uygulamalar", "katalogdan kur"], ["4. hafta", "Dayanıklılık", "izleme + test"]].flatMap(([a, b, c], i) => [
    sv("circle", { cx: 100 + i * 170, cy: 60, r: 11, class: "dg-n" }),
    sv("text", { x: 100 + i * 170, y: 36, "text-anchor": "middle", class: "dg-t" }, a),
    sv("text", { x: 100 + i * 170, y: 92, "text-anchor": "middle", class: "dg-t" }, b),
    sv("text", { x: 100 + i * 170, y: 108, "text-anchor": "middle", class: "dg-s" }, c)]));

DIAGRAMS.kurtarma = () => svgBox(720, 150,
  box(20, 40, 150, 56, "Sunucu bozuldu", "dim", "disk/işletim sistemi"), arrow(170, 68, 240, 68),
  box(240, 40, 150, 56, "Yeni kurulum", "", "Mint + sunucu_kur.sh"), arrow(390, 68, 460, 68),
  box(460, 40, 120, 56, "Yedeği aç", "accent", "tar -xzf"), arrow(580, 68, 640, 68),
  box(640, 40, 70, 56, "Tamam", "", ""));

const OLD_ORDER = GUIDES.map((g) => g.id);
GUIDES.push(
  { id: "giris", title: "NextLoom nedir? (yeni başlayanlar için)", tags: "nextloom nedir homelab başlangıç yeni giriş temel kavram",
    blocks: [
      P("NextLoom, evinizdeki bir bilgisayarı kendi küçük 'bulut'unuza çeviren ve tek bir panelden yöneten sistemdir (buna 'homelab' de denir): dosyalarınız, parola kasanız, filmleriniz, reklam engelleyiciniz ve daha fazlası bir şirketin sunucusunda değil, sizin masanızdaki bilgisayarda durur. Hem öğretici hem de gizliliğiniz için çok değerlidir."),
      IMG("katman", "NextLoom katmanları: altta donanım, üstte size gösterilen arayüzler."),
      HH("Elinizde şu an ne var?"),
      L(["Sunucu: 7/24 çalışan bilgisayarınız ({host}). Ekranı kapalı olabilir; panelden yönetirsiniz.", "Servisler: sunucunuzda Docker ile çalışan uygulamalar (reklam engelleme, medya, parola kasası, dosya paylaşımı vb.). Servisler sayfasında otomatik listelenir.", "Bu panel: hepsini tek yerden yöneten, izleyen ve yedekleyen arayüz."]),
      HH("Neden faydalı?"),
      L(["Gizlilik: verileriniz kendi evinizde kalır.", "Öğrenme: ağ, Linux ve Docker bilgisi iş hayatında da işe yarar.", "Tasarruf: abonelik ücretlerinin birçoğunun (parola yöneticisi, bulut depolama, reklam engelleme) yerini alabilir.", "Kontrol: her şeyi istediğiniz gibi ayarlarsınız."]),
      HH("Dikkat etmeniz gereken üç kural"),
      S(["Yedek alın. Her şey bozulabilir; yedek yoksa veri kaybolur.", "Parolaları güçlü ve birbirinden farklı seçin; sunucuyu doğrudan internete açmayın (uzaktan erişim için Tailscale kullanın).", "Aynı anda çok şey kurmayın. Bir uygulama ekleyin, çalıştığını görün, sonra diğerine geçin."]),
      N("Sıradaki rehberler: Sözlük, Yol haritası (ilk 30 gün), Ağ temelleri, Docker ve Linux temelleri."),
    ] },
  { id: "sozluk", title: "Sözlük: sık geçen terimler", tags: "sözlük terim docker konteyner imaj volume compose dns dhcp vpn nas ssh tls proxy",
    blocks: [
      P("Sunucu dünyasında sık duyacağınız terimler ve bu kurulumdaki karşılıkları:"),
      ...[
        ["Sunucu", "7/24 çalışan, başkalarına hizmet veren bilgisayar. Sizin sunucunuz: {host}."],
        ["IP adresi", "Ağdaki bir cihazın adresi (örn. {ip}). Evdeki adresler genelde 192.168.1.x biçimindedir."],
        ["Port", "Bir IP üzerindeki 'kapı numarası'. Her servis kendi portunu dinler (örn. panel 18000, Samba 445)."],
        ["DNS", "Ad -> IP çevirmeni. google.com yazınca IP'sini bulur. AdGuard bu işi yaparken reklamları da engeller."],
        ["DHCP", "Router'ın cihazlara otomatik IP dağıtması. Sunucuya hep aynı IP'nin verilmesi için router'da 'IP rezervasyonu' yapılır."],
        ["Router / ağ geçidi", "Evdeki cihazları internete bağlayan cihaz (192.168.1.1)."],
        ["Docker", "Uygulamaları 'konteyner' denen yalıtılmış kutularda çalıştıran araç. Kurulum kirliliği olmaz, kaldırmak kolaydır."],
        ["İmaj (image)", "Bir uygulamanın hazır paketi. İndirilir ve içinden konteyner üretilir."],
        ["Konteyner", "Çalışan uygulama örneği. Durdurulabilir, silinebilir, yeniden oluşturulabilir."],
        ["Volume / bağlama", "Konteynerin verisini sunucu diskinde tutan klasör. Konteyner silinse de veri kalır."],
        ["Docker Compose", "Birden çok konteyneri tek bir dosyada (docker-compose.yml) tanımlama yöntemi."],
        ["Ters vekil (reverse proxy)", "Gelen istekleri doğru servise yönlendiren kapı. Caddy bunu yapar ve HTTPS sağlar."],
        ["HTTPS / TLS / sertifika", "Bağlantıyı şifreleyen güvenlik katmanı. Kendi sertifika yetkimiz olduğu için cihazlara bir kez güvendirmeniz gerekir."],
        ["NAS", "Ağ üzerinden dosya paylaşan depolama. Samba ile Windows'ta sürücü olarak görünür."],
        ["SMB / Samba", "Windows'un dosya paylaşım protokolü."],
        ["SSH", "Sunucuya şifreli terminal bağlantısı. Anahtar çiftiyle parolasız ve daha güvenli girilir."],
        ["VPN / Tailscale", "Cihazlarınızı internet üzerinden özel bir ağda birleştirir; evin dışından sunucuya erişirsiniz."],
        ["Güvenlik duvarı (UFW)", "Hangi portlara kimin erişebileceğini belirleyen filtre."],
        ["Wake-on-LAN (WoL)", "Kapalı bilgisayarı ağdan gönderilen özel bir paketle uyandırma."],
        ["Wi-Fi DFS", "5 GHz'te radar yakınlığında router'ın kanal değiştirmesi; kısa kopmalara neden olur."],
        ["Yedek (backup)", "Verinin ayrı bir kopyası. 3-2-1: 3 kopya, 2 ortam, 1 tanesi evin dışında."],
        ["Swap", "Bellek dolunca diskin bellek gibi kullanılması. Yavaştır; çok kullanılıyorsa bellek yetmiyor demektir."],
        ["systemd", "Linux'ta servisleri başlatan ve izleyen sistem. 'systemctl' komutuyla yönetilir."],
      ].map(([k, v]) => ({ t: "svc", id: "", name: k, text: v })),
    ] },
  { id: "yol-haritasi", title: "Yol haritası: ilk 30 gün", tags: "yol haritası plan başlangıç ilk hafta görev liste",
    blocks: [
      P("Bir anda her şeyi yapmaya çalışmayın. Dört haftalık bu plan, güvenli ve sağlam bir temel kurmanızı sağlar."),
      IMG("yol", "Dört haftalık yol haritası."),
      HH("1. hafta: temel ve güvenlik"),
      S(["Panelin Yedekler sayfasından ilk yedeği alın, indirip başka bir diske kopyalayın.", "Ayarlar sayfasından panel, sunucu ve Samba parolalarını birbirinden farklı yapın.", "Güvenlik sayfasındaki kontrol listesini inceleyin; bekleyen güncellemeleri uygulayın.", "Vaultwarden'da hesabınızı oluşturun ve tüm parolalarınızı oraya taşımaya başlayın."]),
      HH("2. hafta: ağ"),
      S(["Router'da sunucunun IP'sini sabitleyin (DHCP rezervasyonu).", "Router'da 5 GHz kanalını 36-48 arasına sabitleyin (Ağ sayfasındaki DFS uyarısı için).", "AdGuard Home'u önerilen ayarlarla yapılandırın ve bir cihazda DNS'i deneyin.", "Çalışma Durumu sayfasına önemli servislerinizi ekleyin."]),
      HH("3. hafta: uygulamalar"),
      S(["Uygulamalar sayfasından bir uygulama kurun (örn. IT-Tools veya OpenSpeedTest).", "Telefonunuza sertifikayı kurup panele telefondan girin.", "Tailscale'i etkinleştirip evin dışından erişimi deneyin."]),
      HH("4. hafta: dayanıklılık"),
      S(["Gece yedeğini açın.", "Bir yedeği geçici bir klasöre açıp geri yüklemeyi deneyin (Yedekleme rehberi).", "Etkinlik sayfasını gözden geçirin; tanımadığınız giriş var mı bakın.", "Bakım takvimini takvimize ekleyin."]),
    ] },
  { id: "ag-temelleri", title: "Ağ temelleri: IP, port, DNS ve DHCP", tags: "ağ temelleri ip port dns dhcp router sabit ip rezervasyon subnet",
    blocks: [
      IMG("ag", "Evdeki tipik ağ: router herkese adres dağıtır, sunucu belirli portlarda hizmet verir."),
      P("Bir cihaza bağlanmak için iki şey gerekir: adres (IP) ve kapı (port). Tarayıcıya https://{ip}:18000 yazdığınızda {ip} sunucunun adresi, 18000 de panelin kapısıdır."),
      HH("Sunucunun IP'si neden sabit olmalı?"),
      P("Router normalde cihazlara her açılışta farklı IP verebilir. Sunucu IP'si değişirse bu panel, Samba sürücüsü ve DNS ayarları bozulur. Çözüm: router yönetim sayfasında sunucunun MAC adresine sabit IP (DHCP rezervasyonu) tanımlamaktır."),
      HH("Alt ağ (subnet) nedir?"),
      P("192.168.1.0/24, 192.168.1.1 ile 192.168.1.254 arasındaki adresleri kapsar; 'ev ağınız' demektir. Güvenlik duvarı kuralları 'yalnızca 192.168.1.0/24'ten gelsin' diyerek dışarıdan erişimi keser."),
      HH("Özel adresler"),
      L(["192.168.x.x, 10.x.x.x, 172.16-31.x.x: yalnızca ev ağında geçerlidir, internete çıkmaz.", "169.254.x.x: DHCP bulunamadığında ya da doğrudan kablo bağlantısında cihazların kendine verdiği geçici adres. Kalıcı işler için kullanmayın.", "100.64.x.x: Tailscale cihazlarının adres aralığı."]),
      HH("Ağ sorunlarında ilk bakılacaklar"),
      L(["Ağ sayfasında router gecikmesi ve paket kaybı.", "Çalışma Durumu sayfasında Router, İnternet ve DNS izlemeleri.", "Wi-Fi sinyali -70 dBm'den zayıfsa cihazı router'a yaklaştırın ya da kabloya geçin."]),
    ] },
  { id: "docker", title: "Docker temelleri ve sık komutlar", tags: "docker compose konteyner imaj komut logs ps restart prune volume",
    blocks: [
      P("Panel Docker'ı sizin yerinize yönetir, ama terminalde de birkaç komutu bilmek işinizi kolaylaştırır. Komutları panelin Terminal sayfasında çalıştırabilirsiniz."),
      HH("Durumu görmek"),
      C("docker ps                      # çalışan konteynerler\ndocker ps -a                   # durmuş olanlar dahil\ndocker stats --no-stream       # CPU ve bellek kullanımı\ndocker logs --tail 50 jellyfin # bir servisin son 50 log satırı"),
      HH("Yönetmek"),
      C("docker restart caddy\ndocker stop qbittorrent\ndocker start qbittorrent"),
      HH("Compose ile (services klasöründe)"),
      C("cd ~/nextloom/services\ndocker compose up -d vaultwarden     # tek servisi başlat\ndocker compose pull jellyfin          # yeni sürümü indir\ndocker compose up -d jellyfin         # yeni sürümle yeniden oluştur"),
      HH("Temizlik"),
      C("docker system df              # neler disk yiyor\ndocker builder prune -f        # derleme önbelleği\ndocker image prune -f          # etiketsiz imajlar"),
      W("'docker system prune -a --volumes' gibi her şeyi silen komutlardan kaçının; verileriniz gidebilir. Panelin Servisler sayfasındaki temizlik düğmeleri güvenli seçeneklerdir."),
      HH("Güncelleme nasıl yapılır?"),
      P("Docker'da uygulama güncellemek imajı yeniden indirip konteyneri yeniden oluşturmaktır; verileriniz volume'da olduğu için korunur. Servisler sayfasında compose ile yönetilen servislerde 'İmajı güncelle' düğmesi de vardır. Önemli bir uygulamayı güncellemeden önce (özellikle Vaultwarden) yedek alın."),
    ] },
  { id: "linux", title: "Linux terminal temelleri", tags: "linux terminal komut cd ls nano systemctl journalctl df free apt sudo",
    blocks: [
      P("Terminal korkutucu görünür ama günlük işlerin çoğu birkaç komuttur. Panelin Terminal sayfası sunucuda doğrudan açılır."),
      HH("Dolaşmak ve dosyalar"),
      C("pwd                 # bulunduğum klasör\nls -la              # dosyaları listele\ncd ~/nextloom/services    # klasöre geç\ncat dosya.txt       # içeriği göster\nnano dosya.txt      # düzenle (kaydet: Ctrl+O, çık: Ctrl+X)"),
      HH("Sistem durumu"),
      C("df -h                       # disk doluluğu\nfree -h                     # bellek ve swap\nuptime                      # ne kadardır açık, yük\nsensors                     # sıcaklıklar\nip -br addr                 # ağ arayüzleri ve IP'ler"),
      HH("Servisler (systemd)"),
      C("sudo systemctl status nextloom\nsudo systemctl restart ssh\njournalctl -u nextloom -n 50 --no-pager   # servis günlüğü"),
      HH("Paketler"),
      C("sudo apt update            # liste yenile\nsudo apt upgrade           # güncellemeleri uygula\nsudo apt install paket     # kur"),
      HH("Altın kurallar"),
      L(["sudo, yönetici yetkisiyle çalıştırır; anlamadığınız komutu sudo ile çalıştırmayın.", "rm -rf silme komutudur ve geri dönüşü yoktur; yolu iki kez kontrol edin.", "Bir şeyi bozacağınızı düşünüyorsanız önce yedek alın.", "Tab tuşu tamamlar, yukarı ok önceki komutu getirir."]),
    ] },
  { id: "katalog", title: "Uygulama Kataloğu ve yeni uygulama fikirleri", tags: "katalog uygulama kur kaldır memos navidrome freshrss home assistant nextcloud immich",
    blocks: [
      P("Uygulamalar sayfası seçilmiş, güvenli ve hafif uygulamaları tek tıkla kurar. Her uygulama kendi klasöründe çalışır (~/nextloom/services/apps/<ad>), yalnızca sunucunun içinden erişilir ve Caddy üzerinden HTTPS ile açılır."),
      S(["Uygulamalar sayfasında kartı inceleyin: açıklama ve tahmini bellek ihtiyacı yazar.", "'Kur'a basın ve panel parolanızı girin. İmaj indirilirken kart 'işleniyor' gösterir.", "Kurulum bitince 'Aç' düğmesi çıkar. İlk açan kişi çoğu uygulamada yönetici olur; hemen hesabınızı oluşturun.", "Kaldırmak için 'Kaldır'ı kullanın; verileri silmek isteyip istemediğinizi sorar."]),
      N("Kurulumda Caddy birkaç saniye yeniden başlar; panele bağlantınız bir an kesilip geri gelir."),
      HH("Bellek konusu"),
      P("Sunucunuzun belleği sınırlıdır ve bir kısmı zaten kullanılıyor. Açık uygulamaların toplam belleği boş belleği aşarsa sistem swap'a (diske) taşar ve her şey yavaşlar. Genel Bakış'ta bellek ve swap çubuklarını izleyin; kullanmadığınız servisleri Servisler sayfasından durdurun."),
      HH("Daha ağır uygulamalar (katalogda yok, bilerek)"),
      L(["Home Assistant: akıllı ev otomasyonu (~400 MB). Cihaz ağına erişim ve ters vekil ayarı ister.", "Nextcloud: kendi Google Drive'ınız (~500 MB+, veritabanı gerekir).", "Immich: fotoğraf yedekleme (Google Photos alternatifi, 2 GB+ bellek). Bu sunucu için ağır.", "Paperless-ngx: belge arşivi ve OCR (~800 MB, veritabanı gerekir).", "Gitea: kendi Git sunucunuz (~150 MB).", "Grafana + Prometheus: ayrıntılı grafikler (~500 MB). Panelin izleme sayfaları çoğu ihtiyacı karşılar."]),
      P("Bunlar için önce bir donanım yükseltmesi (daha fazla RAM ve SSD) düşünün. İsterseniz kataloğa yeni uygulama eklemek için server/catalog.py içindeki CATALOG listesine bir kayıt eklemeniz yeterlidir."),
      HH("Güvenlik"),
      L(["Her uygulama yalnızca ev ağınızdan erişilebilir kurulur.", "Hesap sormayan uygulamalarda (IT-Tools, Excalidraw) veri saklanmaz.", "Güvenmediğiniz bir imajı kurmayın; yalnızca resmi/bilinen imajları kullanın."]),
    ] },
  { id: "izleme", title: "Çalışma Durumu, uyarılar ve sistem sayfası", tags: "izleme uptime çalışma durumu uyarı sistem smart disk sağlığı süreç",
    blocks: [
      P("Çalışma Durumu sayfası, seçtiğiniz hedefleri her 30 saniyede bir dener ve geçmişi renkli çubuklarla gösterir (yeşil: yanıt verdi, kırmızı: vermedi). Bir hedef yanıt vermezse Genel Bakış'ta uyarı çıkar."),
      HH("Ne izlemeli?"),
      L(["Router (ping): ağınız ayakta mı?", "İnternet (1.1.1.1 ping): internet var mı?", "DNS çözümleme: AdGuard/DNS sağlıklı mı?", "Önemli servisler (HTTP): Jellyfin, Vaultwarden adresleri.", "Samba (TCP {ip}:445): ağ paylaşımı açık mı?"]),
      HH("Sistem sayfası"),
      L(["Sistem servisleri: SSH, RDP, Cockpit, Docker, ekran paylaşımı ve panel; tek tıkla başlatılır, durdurulur ya da yeniden başlatılır (SSH, Docker ve panel yalnızca yeniden başlatılabilir).", "En çok kaynak kullananlar: sunucu yavaşladığında suçluyu bulur.", "Diskler ve SMART: mekanik disk ölmeden önce işaret verir. 'Yeniden eşlenen sektör' artıyorsa hemen yedek alın.", "Başarısız servisler: kırmızı uyarı varsa 'journalctl -u servis-adı' ile nedenine bakın."]),
      N("SMART için smartmontools paketi gerekir; Sistem sayfasındaki düğme kurulum komutunu terminale yazar."),
    ] },
  { id: "bakim", title: "Bakım takvimi (kontrol listesi)", tags: "bakım takvim haftalık aylık kontrol liste rutin",
    blocks: [
      P("Düzenli küçük bakım, büyük arızaları önler. Aşağıdaki listeyi takviminize ekleyebilirsiniz."),
      HH("Haftalık (5 dakika)"),
      L(["Genel Bakış: uyarı var mı? Disk, bellek, sıcaklık normal mi?", "Çalışma Durumu: kırmızı çubuk var mı?", "Etkinlik sayfası: tanımadığınız bir giriş var mı?"]),
      HH("Aylık (20 dakika)"),
      L(["Güncellemeler/Güvenlik sayfası: güncellemeleri uygulayın, gerekirse yeniden başlatın.", "Yedekler: son yedek yeni mi? Bir kopyayı harici diske/buluta indirin.", "Servisler: Docker disk temizliği; kullanılmayan imajları silin.", "Sistem: SMART sonuçlarına bakın."]),
      HH("Üç ayda bir"),
      L(["Bir yedeği geçici klasöre açıp geri yüklemeyi deneyin (yedeğiniz gerçekten çalışıyor mu?).", "Parolaları gözden geçirin; sızıntı şüphesi varsa değiştirin.", "Docker imajlarını güncelleyin (önce yedek)."]),
      HH("Yılda bir"),
      L(["Sunucuyu içten temizleyin (toz), fan ve sıcaklığı kontrol edin.", "Donanım yükseltmesi gerekiyor mu? (SSD, RAM)", "Kullanmadığınız uygulamaları ve hesapları kaldırın."]),
    ] },
  { id: "donanim", title: "Donanım, güç ve dayanıklılık", tags: "donanım güç ups pil ssd ram sıcaklık dizüstü kapak wol yükseltme",
    blocks: [
      P("Sunucunuz bir dizüstü bilgisayarsa (ya da eski bir PC ise) bu sürpriz avantajlar ve bazı tuzaklar getirir."),
      HH("Avantajlar"),
      L(["Düşük güç tüketimi (7/24 açık kalması ucuzdur).", "Dahili pil, kısa elektrik kesintilerinde bir tür UPS gibi çalışır.", "Ekranı ve klavyesi hazırdır; sorun olursa doğrudan müdahale edilir."]),
      HH("Dikkat edilecekler"),
      L(["Isı: toz ve sıcak ortam ömrü kısaltır. Sıcaklık 75 C üstündeyse panel uyarır.", "Pil: sürekli şarjda kalan pil şişebilir. Mümkünse pil koruma modunu (şarj sınırı) kullanın.", "Mekanik disk (HDD): yavaştır ve darbeye hassastır. SSD'ye geçmek sunucuyu çok daha akıcı yapar; en etkili yükseltmedir.", "Bellek: 8 GB sınırlı. 16 GB'a çıkmak daha fazla uygulama demektir.", "Wi-Fi: USB adaptör kararsızdır. Mümkünse Ethernet ile router'a bağlayın.", "Wake-on-LAN yalnızca Ethernet ile çalışır."]),
      HH("Elektrik kesintileri"),
      P("Ani kapanmalar dosya sistemini ve veritabanlarını bozabilir. Küçük bir UPS (kesintisiz güç kaynağı) en iyi yatırımlardan biridir. Kapak kapalıyken uyumaması sistem ayarlarında yapılmıştır (lid switch ignore)."),
    ] },
  { id: "kurtarma", title: "Felaket kurtarma: sunucu bozulursa", tags: "felaket kurtarma disk bozuldu yeniden kurulum geri yükleme sunucu_kur",
    blocks: [
      P("Disk bozulsa veya işletim sistemi açılmasa bile verilerinizi geri getirebilmeniz için hazırlıklı olun."),
      IMG("kurtarma", "Kurtarma akışı: yeni kurulum + yedeği açma."),
      HH("Önceden hazırlayın"),
      L(["Düzenli yedek alın ve en az birini harici bir yerde tutun.", "Linux Mint kurulum USB'si hazır bulundurun.", "Örnek yığın klasöründeki (stack/sunucu_kur.sh) betiğin ve nextloom dosyalarının kopyası güvenli bir yerde olsun.", "Router ayarlarını ve sunucu MAC adresini bir yere not edin."]),
      HH("Bozulursa"),
      S(["Yeni bir diske Linux Mint kurun ve aynı kullanıcı adını kullanın; router'da sunucuya eski IP adresini verin.", "sunucu_kur.sh betiğini çalıştırın (Docker, SSH, RDP, Cockpit vb. kurulur).", "Panelin dosyalarını kopyalayıp kurulumunu yapın (Panelin sıfırdan kurulumu rehberi).", "Yedek arşivini sunucuya kopyalayın, paneli durdurup komple açın: sudo tar -xzpf yedek.tar.gz --numeric-owner -C /", "Fotoğrafları ve indirilenleri ayrıca kopyaladığınız yerden geri koyun.", "Güvenlik duvarını yenileyin, servisleri, paneli ve katalog uygulamalarını başlatın. Komutların tamamı [[yedekleme|Yedekleme ve geri yükleme]] rehberindeki 'Sunucu tamamen gitti' bölümündedir.", "Parola kasası ve Caddy sertifikaları geri geldiği için cihazlarınız yeniden sertifika kurmak zorunda kalmaz."]),
      W("Yedekte Caddy sertifika anahtarları ve parolalar vardır. Yedek dosyalarını şifreli diske veya şifreli buluta koyun."),
    ] },
);

// uzak ekran rehberine panelden kurulum notu ekle
{
  const g = GUIDES.find((x) => x.id === "uzak-ekran");
  if (g) g.blocks.splice(1, 0, N("Kolay yol: Uzak Ekran sayfasındaki 'Kurulum / onarım' düğmesi x11vnc'yi kurar, parolayı belirler (ya da parolasız modu seçtirir), servisi başlatır ve istenirse otomatik girişi açar. Aşağıdaki elle kurulum yalnızca bilgi içindir."));
  const sorun = GUIDES.find((x) => x.id === "sorun");
  if (sorun) sorun.blocks.push(HH("Uzak ekran bağlanmıyor"), L(["Uzak Ekran sayfasındaki durum kartına bakın: servis çalışıyor mu, port hazır mı, monitörde oturum açık mı?", "'Monitörde oturum yok' ise 'Otomatik girişi aç' deyin ve sunucuyu yeniden başlatın.", "'VNC parolası kabul edilmedi' ise sihirbazdan 1-8 karakterlik yeni parola belirleyin (Türkçe harf ve boşluk kullanmayın) ya da parolasız modu seçin."]), HH("Panel parolamı unuttum"), L(["SSH ile sunucuya bağlanıp şunu çalıştırın: python3 ~/nextloom/app/server/app.py set-password."]));
  // yeni baslayanlari one al
  const order = ["giris", "sozluk", "yol-haritasi", "baslarken", "kurulum", "sertifika", "masaustu", "ag-temelleri", "uzak-ekran", "rdp", "samba", "adguard", "tailscale", "docker", "linux", "katalog", "izleme", "yedekleme", "guvenlik", "hesap", "bakim", "donanim", "kurtarma", "sorun", "servisler"];
  const byId = Object.fromEntries(GUIDES.map((x) => [x.id, x]));
  GUIDES.splice(0, GUIDES.length, ...order.map((id) => byId[id]).filter(Boolean), ...GUIDES.filter((x) => !order.includes(x.id)));
}
