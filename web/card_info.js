"use strict";
/* Her kartin uzerinde ne is yaptigini, avantajlarini ve ipuclarini gosteren bilgi paneli. innerHTML kullanmaz. */

(() => {
  const isEn = () => typeof LANG !== "undefined" && LANG === "en";
  const _c = (trText, enText) => (isEn() ? enText : trText);

  const spec = (key, en, cat, whatTr, whatEn, prosTr, prosEn, tipTr, tipEn) => ({
    key,
    en,
    catTr: cat[0],
    catEn: cat[1],
    whatTr,
    whatEn,
    prosTr,
    prosEn,
    tipTr,
    tipEn,
  });

  const CATS = {
    ov: ["Genel Bakış", "Overview"],
    svc: ["Servisler & Docker", "Services & Docker"],
    app: ["Uygulama Kataloğu", "App Catalog"],
    files: ["Dosyalar", "Files"],
    mon: ["Çalışma Durumu", "Uptime"],
    scr: ["Uzak Ekran", "Remote Screen"],
    net: ["Ağ", "Network"],
    sys: ["Sistem & Donanım", "System & Hardware"],
    tasks: ["Görevler & Geçmiş", "Tasks & History"],
    sec: ["Güvenlik", "Security"],
    srv: ["Çoklu Sunucu", "Multi-Server"],
    upd: ["Güncellemeler", "Updates"],
    bk: ["Yedekleme", "Backups"],
    aud: ["Denetim", "Audit"],
    set: ["Ayarlar", "Settings"],
  };

  /* Tum sabit ve bolum kartlarinin aciklama sozlugu */
  const CARD_SPECS = [
    /* Genel Bakis */
    spec(
      "CPU ve bellek",
      "CPU and memory",
      CATS.ov,
      "Son 1 saatteki işlemci (CPU) yükü ile RAM kullanım yüzdesini canlı grafik üzerinde gösterir.",
      "Displays live CPU load and RAM utilization percentages over the last hour on a single chart.",
      [
        "Anlık yoğunlukların kalıcı mı yoksa kısa pikler mi olduğunu hemen ayırt edersiniz.",
        "Bellek şişmesi veya sızıntısı (swap taşması) başlamadan önce erken uyarı sağlar.",
        "Fareyle üzerine gelerek saniye bazlı kesin değerleri okuyabilirsiniz.",
      ],
      [
        "Quickly distinguish brief CPU spikes from sustained resource saturation.",
        "Helps detect memory leaks before swapping slows down the server.",
        "Hover anywhere on the timeline for exact timestamped values.",
      ],
      "Sürekli %85 üstü RAM görüyorsanız Görevler sayfasından en çok bellek tüketen süreci inceleyin.",
      "If RAM stays above 85%, open the Tasks view to pinpoint which process is consuming memory."
    ),
    spec(
      "Ağ trafiği",
      "Network traffic",
      CATS.ov,
      "Sunucunun anlık indirme (download) ve yükleme (upload) hızlarını son 1 saat boyunca çizer.",
      "Plots incoming (download) and outgoing (upload) network throughput across the past hour.",
      [
        "Arka planda çalışan yedekleme, torrent veya medya akışının bant genişliğini ne kadar kullandığını gösterir.",
        "Beklenmedik yüksek yükleme (upload) trafiğini erken fark etmenizi sağlar.",
        "Ağ yavaşladığında sorunun sunucudan mı yoksa internet hattından mı kaynaklandığını netleştirir.",
      ],
      [
        "Reveals how much bandwidth backups, downloads, or media streams consume.",
        "Helps catch unexpected outbound traffic spikes early.",
        "Separates server-side saturation from ISP or router bottlenecks.",
      ],
      "Aşırı upload görüyorsanız Security > Aktif bağlantılar kartından dış IP adreslerini kontrol edin.",
      "If outbound traffic jumps unexpectedly, inspect active peers under Security > Listening ports & connections."
    ),
    spec(
      "Servis özeti",
      "Service summary",
      CATS.ov,
      "Kurulu Docker servislerinin ve temel arka plan servislerinin çalışıp çalışmadığını renkli etiketlerle özetler.",
      "Summarizes the live running state of every configured service with status chips.",
      [
        "Tek bakışta tüm servislerin (yeşil = aktif, gri/kırmızı = durmuş) nabzını tutarsınız.",
        "Etiketlere tıklayarak doğrudan Servisler sayfasına geçip müdahale edebilirsiniz.",
        "Sunucu yeniden başladığında eksik kalan servisi anında yakalar.",
      ],
      [
        "Shows a clean pulse check across every service at a glance.",
        "Lets you jump straight to Services to inspect or restart any unit.",
        "Makes containers that failed to auto-start after reboot immediately obvious.",
      ],
      "Bir servis sık sık duruyorsa Servisler > Günlükler üzerinden hata satırlarını kontrol edin.",
      "If a service keeps stopping, open its container logs from the Services view."
    ),
    spec(
      "Donanım",
      "Hardware",
      CATS.ov,
      "Sunucunun parçalarını listeler: makine ve BIOS, işlemci, RAM modülleri ve yuvaları, diskler, ekran kartı ve ağ kartlarının bağlantı hızı.",
      "Lists the server's parts: machine and BIOS, processor, RAM modules and slots, disks, graphics card and the link speed of network adapters.",
      [
        "RAM eklemeden önce kaç yuvanın boş olduğunu ve en çok kaç GB desteklendiğini kasayı açmadan görürsünüz.",
        "Gigabit ağ kartı 100 Mbps'de çalışıyorsa uyarır; sorun çoğu zaman kablodadır.",
        "Üstteki CPU, Bellek, Sıcaklık ve Disk kutularına tıklayınca canlı ayrıntı penceresi açılır.",
      ],
      [
        "See how many RAM slots are free and the maximum supported size before opening the case.",
        "Warns when a gigabit adapter runs at 100 Mbps; the cable is usually the cause.",
        "Click the CPU, Memory, Temperature and Disk boxes above for a live detail window.",
      ],
      "Bilgiler 10 dakikada bir yenilenir; yeni disk takınca 30 saniye içinde listede görünür.",
      "Details refresh every 10 minutes; a newly plugged disk appears within 30 seconds."
    ),

    /* Servisler & Docker */
    spec(
      "Docker disk kullanımı",
      "Docker disk usage",
      CATS.svc,
      "Docker imajları, durmuş konteynerler, build önbelleği ve kullanılmayan birimlerin diskte kapladığı alanı gösterir.",
      "Shows disk space used by Docker images, stopped containers, build cache, and unused volumes.",
      [
        "Eski güncellemelerden kalan artık imaj ve önbellekleri tek tıkla güvenle temizlersiniz.",
        "Root diskin (/) aniden dolup sistemin kilitlenmesini engeller.",
        "Geri kazanılacak megabayt/gigabayt miktarını önceden net gösterir.",
      ],
      [
        "Safely reclaims space left behind by old container image layers and build cache.",
        "Prevents root partition exhaustion caused by Docker cache growth.",
        "Displays reclaimable space clearly before running cleanup.",
      ],
      "Kullanılmayan konteyner ve imajları temizlemek verilerinize dokunmaz; yine de önemli verileriniz için volume adını kontrol edin.",
      "Pruning unused images leaves active container volumes untouched; still keep active data volumes backed up."
    ),
    spec(
      "Docker birimleri (Volumes)",
      "Docker volumes",
      CATS.svc,
      "Konteynerlerin kalıcı verilerini (veritabanı, medya, ayarlar) tutan Docker volume'lerini listeler ve tar.gz olarak indirip temizlemenizi sağlar.",
      "Lists persistent Docker volumes holding databases and app state, allowing direct tar.gz export or cleanup.",
      [
        "Bir uygulamayı taşımadan veya sıfırlamadan önce verisini tek tıkla yedekleyebilirsiniz.",
        "Bağlı konteyneri kalmamış 'sahipsiz' volume'leri görüp disk alanı açabilirsiniz.",
        "Klasör yolu aramadan doğrudan panel üzerinden hacim yönetimi sunar.",
      ],
      [
        "Download any persistent app volume as a compressed archive before upgrades or migrations.",
        "Spot orphaned volumes left behind after removing stacks.",
        "Inspect mount points without SSHing into `/var/lib/docker`.",
      ],
      "Adı 'kullanımda' olmayan bir volume'ü silmeden önce içinde eski bir projenizin verisi olup olmadığından emin olun.",
      "Before deleting an unreferenced volume, make sure it does not hold data from a stopped stack."
    ),
    spec(
      "Yerel alan adları (HTTPS ters vekil)",
      "Local domains (HTTPS reverse proxy)",
      CATS.svc,
      "Caddy ters vekil kuralları tanımlayarak port numarası yerine 'jellyfin.ev' veya 'panel.local' gibi yerel HTTPS adresleri oluşturur.",
      "Configures Caddy reverse proxy routes so local services use friendly HTTPS domains instead of raw port numbers.",
      [
        "Port ezberlemeden tüm uygulamalara şifreli (HTTPS) ve temiz adreslerden erişirsiniz.",
        "İç ağda modern tarayıcıların gerektirdiği güvenli bağlamı (WebCrypto, PWA, parola yöneticisi otomatik doldurma) sağlar.",
        "Ayar değişikliğinde Caddy yapılandırmasını otomatik uygular.",
      ],
      [
        "Access NextLoom apps via memorable HTTPS hostnames instead of port numbers.",
        "Enables secure-context features like password autofill and PWA installs on LAN.",
        "Reloads Caddy cleanly without manually editing Caddyfiles.",
      ],
      "Bu adreslerin evdeki cihazlarda otomatik açılması için NextLoom yerleşik DNS/AdGuard Home veya router DNS'ini kullanabilirsiniz.",
      "Pair custom local domains with AdGuard Home or router DNS rewrites so every LAN device resolves them."
    ),

    /* Dosyalar */
    spec(
      "Dosya yöneticisi",
      "File manager",
      CATS.files,
      "Sunucu üzerindeki klasörlerde gezmenizi, sürükle-bırak ile dosya yüklemenizi, metin/kod düzenlemenizi, medya önizlemenizi ve arşiv açmanızı sağlar.",
      "Lets you browse server directories, drag-and-drop upload files, preview media/PDFs, edit text/code, and extract archives.",
      [
        "SCP/FTP istemcisi kurmadan doğrudan tarayıcıdan hızlı dosya aktarımı yaparsınız.",
        "Resim, video, ses ve PDF dosyalarını indirmeden tarayıcı içinde anında görüntülersiniz.",
        "Çoklu seçimle toplu ZIP indirme ve chmod/izin düzenleme imkânı sunar.",
      ],
      [
        "Transfer files cleanly via browser drag-and-drop without setting up FTP/SFTP.",
        "Preview images, video, audio, PDFs, and edit config files in place.",
        "Supports multi-select ZIP downloads, chmod permissions, and archive extraction.",
      ],
      "Hassas sistem dosyalarını (ör. /etc altında) düzenlerken önce mevcut halinin yedeğini almanız önerilir.",
      "When editing critical config files under `/etc`, download or copy a backup first."
    ),

    spec(
      "Sunucu klasörleri",
      "Server folders",
      CATS.files,
      "Panelin kullanıcısının ev klasörünü ve içindeki nextloom klasörünü salt okunur gezmenizi sağlar: servislerin compose dosyaları, Caddyfile, Samba ayarı gibi.",
      "Lets you browse the panel user's home folder and the nextloom folder in it, read-only: the services' compose files, the Caddyfile, the Samba settings and so on.",
      [
        "Terminale girmeden bir servisin hangi ayarla çalıştığına bakabilirsiniz.",
        "Hiçbir şey silinmez ya da değiştirilmez; parola, anahtar, panel ayarları ve yedekler gösterilmez.",
      ],
      [
        "Check how a service is configured without opening the Terminal.",
        "Nothing can be deleted or changed; passwords, keys, panel settings and backups are not shown.",
      ],
      "Metin dosyalarında parola gibi görünen değerler gizlenir; yine de her gizli bilgiyi tanıyamaz.",
      "Values that look like passwords are hidden in text files, but not every secret can be recognised."
    ),

    /* Uzak Ekran */
    spec(
      "Uzak ekran (VNC / Masaüstü)",
      "Remote screen (VNC / Desktop)",
      CATS.scr,
      "Sunucudaki grafik masaüstü ortamını (XFCE + x11vnc + noVNC) yönetir; masaüstünü açıp kapatmanızı ve tarayıcıdan ekran kontrolünü sağlar.",
      "Manages the server desktop session (XFCE + x11vnc + noVNC), letting you toggle GUI mode, autologin, and browser screen access.",
      [
        "Sunucu sadece terminalde çalışırken (GUI kapalı) yüzlerce MB RAM tasarrufu elde edersiniz.",
        "İhtiyaç duyduğunuzda tek tıkla grafik arayüzü ve VNC oturumunu başlatabilirsiniz.",
        "Ek port açmadan panelin güvenli HTTPS tüneli üzerinden masaüstüne bağlanır.",
      ],
      [
        "Turn off the graphical desktop when unused to free hundreds of megabytes of RAM.",
        "Enable desktop mode and x11vnc repair in one click whenever visual access is needed.",
        "Streams VNC over HTTPS without exposing raw VNC ports on the LAN/WAN.",
      ],
      "Sunucuyu yalnızca Docker ve servisler için kullanıyorsanız grafik arayüzü kapatarak RAM ve CPU yükünü düşürebilirsiniz.",
      "If you run headless containers, disabling GUI keeps significant RAM free for workloads."
    ),

    /* Ag */
    spec(
      "Bağlantı sağlığı",
      "Connection health",
      CATS.net,
      "Yönlendirici (modem/gateway), genel internet erişimi ve DNS çözümlemesinin anlık sağlık ve gecikme durumunu ölçer.",
      "Continuously probes the local router, external internet reachability, and DNS resolution latency.",
      [
        "İnternet kesildiğinde sorunun modemde mi, ISS hattında mı yoksa DNS'te mi olduğunu hemen görürsünüz.",
        "DNS gecikmelerini erkenden fark edip tarama yavaşlıklarının nedenini anlarsınız.",
        "Tüm ağ servislerinin temel bağlantı sağlığını tek satırda doğrular.",
      ],
      [
        "Pinpoints whether outages lie in your router, ISP link, or DNS resolver.",
        "Highlights high DNS latency that slows down container pulls and web requests.",
        "Gives instant connectivity triage before debugging individual apps.",
      ],
      "Modem 'çevrimiçi' ama DNS 'yanıt yok' görünüyorsa AdGuard Home veya /etc/resolv.conf DNS ayarlarını kontrol edin.",
      "If Router is OK while DNS fails, verify AdGuard Home or upstream DNS resolver settings."
    ),
    spec(
      "Wi-Fi",
      "Wi-Fi",
      CATS.net,
      "Kablosuz ağ bağdaştırıcısının bağlı olduğu SSID'yi, sinyal kalitesini (dBm), link hızını ve frekans bilgisini gösterir.",
      "Shows the active wireless SSID, signal strength (dBm), link bitrate, and Wi-Fi controls.",
      [
        "Sinyal zayıflığından kaynaklanan kopma ve hız düşüşlerini ölçersiniz.",
        "Modem/AP konumunu iyileştirirken sinyal değişimini canlı takip edersiniz.",
        "Kablo bağlantısı olmayan ortamlarda kablosuz geçişi kolaylaştırır.",
      ],
      [
        "Measures wireless signal quality to diagnose packet loss or slow speeds.",
        "Lets you compare signal gain when repositioning your server or router.",
        "Provides quick Wi-Fi network switching from the web UI.",
      ],
      "Mümkünse sunucuyu Ethernet kablosuyla bağlamak çok daha düşük ping ve kesintisiz servis kararlılığı sağlar.",
      "Whenever possible, Ethernet offers much lower latency and higher stability for a 24/7 server."
    ),
    spec(
      "Wi-Fi olayları (7 gün)",
      "Wi-Fi events (7 days)",
      CATS.net,
      "Son 7 gün içinde kablosuz bağlantıda yaşanan kopma, yeniden bağlanma veya kimlik doğrulama hatalarını kronolojik listeler.",
      "Logs wireless disconnects, reconnects, and roaming/auth events recorded over the last 7 days.",
      [
        "Gece saatlerinde yaşanan görünmez bağlantı kopmalarını kanıtlarıyla ortaya çıkarır.",
        "Güç tasarrufu kaynaklı Wi-Fi uyku sorunlarını teşhis etmenizi sağlar.",
        "Servis kesintilerinin ağ kaynaklı olup olmadığını netleştirir.",
      ],
      [
        "Reveals silent overnight Wi-Fi drops that otherwise go unnoticed.",
        "Helps identify Wi-Fi power-saving sleep bugs or weak AP handoffs.",
        "Correlates service interruptions with exact network drop timestamps.",
      ],
      "Sık kopma görüyorsanız ağ kartının güç tasarrufu (Wi-Fi powersave) ayarını kapatmayı değerlendirin.",
      "Frequent drops often stem from Wi-Fi power-saving mode or channel interference."
    ),
    spec(
      "Kablo teşhisi",
      "Cable diagnosis",
      CATS.net,
      "Kablolu hattın kurulan hızını, sunucu kartının ve karşı ucun desteklediği hızı ve son 7 günün hız geçmişini gösterir; hat yavaşsa sırayla ne deneneceğini yazar.",
      "Shows the wired link speed, what the server's adapter and the other end support, and seven days of speed history; if the link is slow, it lists what to try in order.",
      [
        "Yavaşlığın kablodan mı, porttan mı, karşı bilgisayardan mı geldiğini adım adım ayırırsınız.",
        "Kısa süre kurulup kopan gigabit bağlantıyı, yani temassızlığı görürsünüz.",
      ],
      [
        "Tell step by step whether the cable, a port or the other computer is slow.",
        "Spot gigabit links that come up and drop again, a sign of a bad contact.",
      ],
      "10 Mbps, karşı bilgisayar kapalı ya da uykudayken normaldir.",
      "10 Mbps is normal while the other computer is off or asleep."
    ),
    spec(
      "Yerel hız testi",
      "Local speed test",
      CATS.net,
      "Tarayıcınızla sunucu arasındaki gerçek indirme ve yükleme hızını ölçer ve sunucunun hangi bağlantıyı (kablo, Wi-Fi, VPN) kullandığını yazar.",
      "Measures real download and upload speed between your browser and the server, and names the connection the server uses (cable, Wi-Fi, VPN).",
      [
        "Dosya kopyalama yavaşsa sorunun ağda mı diskte mi olduğunu ayırırsınız: bu test diski kullanmaz.",
        "Aynı testi farklı cihazlardan ya da odalardan yapıp sonuçları karşılaştırabilirsiniz.",
      ],
      [
        "If copying files is slow, tell the network from the disk: this test does not use the disk.",
        "Run it from different devices or rooms and compare the results.",
      ],
      "Yalnızca paneli açtığınız adresin yolu ölçülür.",
      "Only the path of the address you opened the panel with is measured."
    ),
    spec(
      "Artımlı yedek (USB disk)",
      "Incremental backup (USB disk)",
      CATS.bk,
      "Her gece yedeğinin içeriğini, isterseniz fotoğraf ve indirilenleri de, USB diske şifreli ikinci kopya olarak yazar. Yalnızca değişen parçalar eklenir.",
      "Writes an encrypted second copy of every nightly backup, and optionally photos and downloads, to a USB disk. Only changed parts are added.",
      [
        "Sunucunun diski bozulsa bile yedekleriniz durur; aylar önceki bir kopyaya dönebilirsiniz.",
        "'Geri al' yedeği üstteki listeye ekler, klasörleri ise ayrı bir klasöre açar.",
        "Yeni bir sunucuda aynı diski seçip kurtarma anahtarını girerek eski kopyalara ulaşırsınız.",
      ],
      [
        "Your backups survive a failure of the server's disk, and you can go back months.",
        "'Recover' adds a backup to the list above, and unpacks folders into a separate folder.",
        "On a new server, choose the same disk and enter the recovery key to reach the old copies.",
      ],
      "Kurtarma anahtarı kaybolursa ve sunucu da bozulursa bu yedekler açılamaz. Anahtarı ayrı bir yerde saklayın.",
      "If the recovery key is lost and the server also fails, these backups cannot be opened. Keep the key somewhere else."
    ),
    spec(
      "Yedek denemesi",
      "Backup test",
      CATS.bk,
      "Son yedeği geçici bir klasöre gerçekten açar; dosya boyutlarını, SQLite veritabanlarını ve panel ayarlarını denetler, sonra klasörü siler.",
      "Really unpacks the latest backup into a temporary folder, checks file sizes, SQLite databases and panel settings, then deletes the folder.",
      [
        "Yedeğin bozuk olduğunu ihtiyaç duyduğunuz gün değil, önceden öğrenirsiniz.",
        "Ayda bir kendiliğinden çalışır; sorun çıkarsa seçtiğiniz bildirim kanalına haber verir.",
      ],
      [
        "Learn that a backup is damaged before the day you need it.",
        "Runs once a month by itself and notifies your chosen channel on a problem.",
      ],
      "Uygulamaları yedekten başlatmaz; dosyaların sağlam olduğunu gösterir.",
      "It does not start apps from the backup; it shows that the files are intact."
    ),
    spec(
      "Arayüzler",
      "Interfaces",
      CATS.net,
      "Sunucudaki tüm fiziksel ve sanal ağ arayüzlerini (eth0, wlan0, docker0, tailscale0), bağlantı durumlarını, hızlarını ve IP adreslerini listeler.",
      "Lists all physical and virtual network interfaces alongside link state, speed, and assigned IP addresses.",
      [
        "Sunucunun yerel ağdaki (LAN) ve VPN üzerindeki tüm IP adreslerini tek yerde görürsünüz.",
        "Ethernet portunun 100 Mbps yerine gerçek 1000 Mbps (Gigabit) hızında çalışıp çalışmadığını doğrularsınız.",
        "Docker köprü ağları ile fiziksel kartları kolayca ayırt edersiniz.",
      ],
      [
        "View every LAN, bridge, and VPN IP address in one clean table.",
        "Verify whether Ethernet negotiated full Gigabit (1000Mb/s) instead of 100Mb/s.",
        "Quickly confirm which interface carries your primary default route.",
      ],
      "Gigabit modemde hız '100Mb/s' görünüyorsa Cat5e/Cat6 kabloyu veya switch portunu kontrol edin.",
      "If a Gigabit port negotiates at 100Mb/s, inspect your Ethernet cable or switch port."
    ),
    spec(
      "Tailscale (evin dışından erişim)",
      "Tailscale (remote access)",
      CATS.net,
      "Modemden port yönlendirmeden ev dışındayken sunucunuza şifreli WireGuard ağı üzerinden güvenli erişim kurar.",
      "Provides zero-port-forwarding encrypted WireGuard remote access to your home server from anywhere.",
      [
        "CGNAT arkasında kalsanız bile telefonunuzdan veya dizüstünüzden panele ve dosyalara güvenle bağlanırsınız.",
        "İnternete doğrudan açık port bırakmadığı için dış saldırı yüzeyini minimumda tutar.",
        "Kurulumu QR / bağlantı linki ile dakikalar içinde tamamlanır.",
      ],
      [
        "Works even behind ISP CGNAT without touching router port-forwarding rules.",
        "Keeps your services invisible to public port scanners.",
        "Links phone, laptop, and home server in an encrypted mesh VPN.",
      ],
      "Dış ağdan bağlanırken en yüksek güvenlik için Tailscale açıkken gereksiz harici port yönlendirmelerini kapatın.",
      "For best security, keep public router ports closed and reach admin panels through Tailscale."
    ),
    spec(
      "Yerel ağdaki cihazlar (LAN / ARP)",
      "Local network devices (LAN / ARP)",
      CATS.net,
      "Aynı yerel ağda keşfedilen cihazların IP, MAC adresi, üretici (vendor), son görülme bilgilerini gösterir ve Wake-on-LAN paketi yollar.",
      "Discovers devices on your local subnet showing IP, MAC address, hardware vendor, last-seen state, and Wake-on-LAN actions.",
      [
        "Ağınıza izinsiz veya tanımsız yeni bir cihaz bağlanıp bağlanmadığını kontrol edersiniz.",
        "Cihazlara özel isim vererek karmaşık IP adresleri yerine kolayca takip sağlarsınız.",
        "Destekleyen bilgisayarları/NAS cihazlarını tek tıkla (Wake-on-LAN) uzaktan uyandırabilirsiniz.",
      ],
      [
        "Spotted unknown devices quickly using MAC vendor lookup and custom labels.",
        "Helps catalog static LAN devices without remembering raw IP/MAC addresses.",
        "Wake sleeping PCs or secondary servers remotely via Magic Packets (WoL).",
      ],
      "Sık kullandığınız bilgisayarlara 'Adlandır' ile isim verin ve sabit IP için router'dan DHCP rezervasyonu atayın.",
      "Label familiar hardware once so unknown newcomers stand out immediately."
    ),

    /* Sistem & Donanim */
    spec(
      "Sistem servisleri",
      "System services",
      CATS.sys,
      "Linux işletim sisteminin temel arka plan servislerini (Docker, SSH, Caddy, NetworkManager vb.) ve çalışma durumlarını yönetir.",
      "Monitors and controls core systemd host units (Docker, SSH, Caddy, NetworkManager, etc.).",
      [
        "Panel veya konteyner altyapısı aksadığında alttaki sistem servisini SSH açmadan yeniden başlatabilirsiniz.",
        "Hangi sistem bileşeninin pasif veya hatalı (failed) kaldığını anında gösterir.",
        "Kritik daemon'ların sağlığını hızlıca doğrulamanızı sağlar.",
      ],
      [
        "Restart essential system daemons safely from the browser without SSH.",
        "Highlights any failed or inactive systemd service immediately.",
        "Keeps core infrastructure health visible alongside containers.",
      ],
      "SSH veya Docker servisini yeniden başlatırken o esnada çalışan oturumların birkaç saniye kesilebileceğini unutmayın.",
      "Restarting `docker` temporarily restarts running containers; pick a quiet window."
    ),
    spec(
      "Donanım ve UPS pil koruması",
      "Hardware and UPS battery protection",
      CATS.sys,
      "Laptop bataryası veya USB/NUT kesintisiz güç kaynağı (UPS) durumunu izler; elektrik kesintisinde kritik pil eşiğini bekleyip sistemi güvenle kapatır.",
      "Monitors laptop battery or USB/NUT UPS power telemetry and executes a graceful auto-shutdown when battery charge drops critically.",
      [
        "Elektrik kesintilerinde veritabanı ve dosya sistemi bozulmalarını (ani güç kesintisi) önler.",
        "Pil yüzdesini, şarj durumunu ve güç kaynağını gerçek zamanlı takip eder.",
        "Eşik yüzdeyi kendi pil kapasitenize göre özelleştirmenize izin verir.",
      ],
      [
        "Protects databases and disks from corruption during prolonged power outages.",
        "Displays live AC/battery state, charge percentage, and connected UPS metrics.",
        "Allows configuring custom critical shutdown thresholds.",
      ],
      "Eski bir dizüstü bilgisayarı sunucu olarak kullanıyorsanız bu özelliği aktif bırakıp eşiği %15–20 aralığında tutmanız idealdir.",
      "On laptop servers, enabling auto-shutdown around 15–20% preserves battery health and prevents sudden power loss."
    ),
    spec(
      "Güç ve batarya",
      "Power and battery",
      CATS.sys,
      "Cihazın priz (AC) / batarya durumunu, doluluk yüzdesini ve temel güç profilini gösterir.",
      "Displays live AC adapter state, battery percentage, and power profile telemetry.",
      [
        "Adaptör çıkması veya güç dalgalanmasını anında fark edersiniz.",
        "Taşınabilir/yedek pilli donanımlarda kalan enerjiyi görürsünüz.",
      ],
      [
        "Alerts you immediately if AC power drops or battery drains.",
        "Shows remaining battery charge cleanly in real time.",
      ],
      "Gelişmiş UPS eşik ayarları için Ayarlar > Donanım ve UPS pil koruması bölümünü kullanabilirsiniz.",
      "For automatic low-battery shutdown thresholds, open Settings > Hardware & UPS protection."
    ),
    spec(
      "Güç tüketimi ve maliyet",
      "Power use and cost",
      CATS.sys,
      "Sunucunun anlık watt değerini, günlük ve aylık kWh tüketimini ve girdiğiniz fiyata göre elektrik maliyetini gösterir.",
      "Shows the server's current wattage, daily and monthly kWh use, and the electricity cost at the price you enter.",
      [
        "Sunucunun ayda faturaya ne kadar eklediğini görürsünüz.",
        "Bir servisi kapatmanın ya da güç profilini değiştirmenin etkisini grafikte izlersiniz.",
      ],
      [
        "See how much the server adds to your electricity bill each month.",
        "Watch the effect of stopping a service or changing the power profile on the chart.",
      ],
      "İşlemci kendi sayacıyla ölçülür; geri kalanı için taban değeri bir priz ölçerle karşılaştırıp düzeltin.",
      "The CPU is measured by its own counter; calibrate the base for everything else against a plug-in power meter."
    ),
    spec(
      "Dinlenen portlar",
      "Listening ports",
      CATS.sys,
      "Sunucu üzerinde şu anda bağlantılara açık olan tüm TCP/UDP portlarını ve bu portları açan süreç adlarını listeler.",
      "Lists every open listening TCP/UDP port on the host along with its owning process or service.",
      [
        "İki servis aynı portu kullanmaya çalıştığında çakışmayı (port conflict) saniyeler içinde bulursunuz.",
        "Hangi uygulamanın hangi porttan erişilebilir olduğunu doğrulamanızı sağlar.",
        "Bilginiz dışında açılmış bir port olup olmadığını kolayca denetlersiniz.",
      ],
      [
        "Resolves port conflicts in seconds when deploying new containers.",
        "Verifies exact listening ports for every running service.",
        "Lets you audit exposed sockets without memorizing `ss`/`netstat` flags.",
      ],
      "Yalnızca 127.0.0.1 üzerinde dinleyen portlara dış cihazlar erişemez; ağa açmak için ters vekil veya 0.0.0.0 gerekir.",
      "Ports bound to `127.0.0.1` accept local traffic only; LAN clients cannot reach them directly."
    ),
    spec(
      "En çok kaynak kullananlar",
      "Top resource users",
      CATS.sys,
      "Canlı işlemci, bellek ve disk G/Ç tüketen süreçlerin detaylı yönetimi için Görevler sayfasına hızlı geçiş bağlantısı sunar.",
      "Provides direct navigation to the live process explorer, service groups, and slowdown history in the Tasks view.",
      [
        "Aynı sayfa içinde gereksiz karmaşa yaratmadan detaylı işlem tablosuna geçiş sağlar.",
        "Süreç bazlı CPU/RAM sınırlandırma (nice) ve sonlandırma araçlarına ulaştırır.",
      ],
      [
        "Takes you straight to live grouped processes and kill/renice controls.",
        "Connects system metrics directly to historical slowdown diagnostics.",
      ],
      "Sunucu yavaşladığında Görevler > Geçmiş sekmesinden 'kara kutu' yavaşlama kayıtlarını da görebilirsiniz.",
      "Check Tasks > History for 'black-box' records of past CPU, RAM, or disk spikes."
    ),
    spec(
      "Diskler",
      "Disks",
      CATS.sys,
      "Bağlı tüm disk bölümlerini (mount noktaları), dosya sistemi türlerini, toplam boyutu ve doluluk oranlarını tablo halinde sunar.",
      "Shows all mounted filesystems, partition types, total size, used space, and fill percentages.",
      [
        "Kök disk veya medya diski %90 sınırına yaklaşmadan temizlik/genişletme yapmanızı sağlar.",
        "Harici USB disklerin sisteme düzgün bağlanıp (mount) bağlanmadığını hemen teyit edersiniz.",
        "Her bölümün kapasitesini tek ekranda karşılaştırırsınız.",
      ],
      [
        "Catch partitions approaching full capacity before apps start crashing.",
        "Verify whether external USB drives mounted at their expected paths.",
        "Compare disk types and capacity utilization in one view.",
      ],
      "Sistem diski (% / ) %90 üzerine çıkarsa Docker disk kullanımı ve Yer kaplayanlar kartlarından büyük dosyaları inceleyin.",
      "When `/` exceeds 90%, use Docker Disk Usage and Disk Usage Breakdown to locate large folders."
    ),
    spec(
      "Disk sağlığı (SMART)",
      "Disk health (SMART)",
      CATS.sys,
      "HDD, SSD ve NVMe disklerin donanım düzeyindeki SMART sensörlerinden sıcaklık, çalışma süresi, aşınma ve bozuk sektör verilerini okur.",
      "Reads hardware SMART diagnostics (temperature, power-on hours, wear level, bad sectors) from HDD, SSD, and NVMe drives.",
      [
        "Disk tamamen bozulup veri kaybı yaşanmadan haftalar önce erken arıza sinyallerini yakalarsınız.",
        "Yüksek sıcaklık kaynaklı performans düşüşlerini ve fan ihtiyacını ortaya çıkarır.",
        "SSD yıpranma oranını görerek disk ömrünü takip edebilirsiniz.",
      ],
      [
        "Catches failing sectors and SSD wear long before sudden drive failure.",
        "Tracks drive temperatures to detect inadequate airflow early.",
        "Confirms overall drive pass/fail health without terminal commands.",
      ],
      "Sıcaklık sürekli 55–60 °C üzerindeyse veya bozuk sektör (reallocated) artıyorsa acilen harici yedek alın.",
      "If temperatures stay above 55–60°C or reallocated sectors appear, create an off-disk backup immediately."
    ),
    spec(
      "Canlı sistem günlüğü (Journal)",
      "Live system journal",
      CATS.sys,
      "Linux `journalctl` günlüklerini servis, öncelik seviyesi (hata/uyarı) veya anahtar kelimeyle filtreleyip canlı takip etmenizi sağlar.",
      "Filters and streams Linux `journalctl` system logs by unit, severity priority, and keyword search.",
      [
        "Hataları terminal komutları yazmadan renkli, okunaklı biçimde analiz edersiniz.",
        "Canlı akış modu sayesinde ayar değiştirirken gelen logları anlık izleyebilirsiniz.",
        "Belirli bir servisin çökme nedenini saniyeler içinde bulmanızı sağlar.",
      ],
      [
        "Search and filter `journalctl` logs cleanly without memorizing CLI flags.",
        "Live-follow logs while restarting services or testing config changes.",
        "Isolate errors and warnings cleanly from routine background noise.",
      ],
      "Çok fazla kayıt varsa Öncelik filtresini 'Hata (Error)' konumuna getirerek asıl soruna odaklanabilirsiniz.",
      "Filter by 'Error' severity first to strip routine info messages when troubleshooting."
    ),
    spec(
      "Son açılış/kapanışlar",
      "Recent boots and shutdowns",
      CATS.sys,
      "Sunucunun son açılma, yeniden başlama ve kapanma zamanlarının sistem çekirdeği geçmişini listeler.",
      "Lists kernel boot and shutdown history timestamps recorded by systemd.",
      [
        "Siz evde yokken elektrik kesintisi veya otomatik yeniden başlatma olup olmadığını kontrol edersiniz.",
        "Servislerin ne kadar süredir kesintisiz çalıştığını (uptime geçmişi) doğrularsınız.",
      ],
      [
        "Spot unexpected reboots caused by power cuts or thermal shutdowns while away.",
        "Verify planned maintenance or idle auto-reboot executions.",
      ],
      "Beklenmedik kısa aralıklarla açılış görüyorsanız güç adaptörü/UPS durumunu ve Journal hata günlüklerini inceleyin.",
      "Frequent unplanned boots suggest checking PSU/UPS stability and error logs."
    ),
    spec(
      "Yer kaplayanlar",
      "Disk usage breakdown",
      CATS.sys,
      "Klasörleri etkileşimli olarak tarayarak en çok yer kaplayan dizinleri boyut çubuklarıyla sıralar ve içine girerek incelemenizi sağlar.",
      "Interactively scans directories and ranks subfolders by disk consumption with drill-down navigation.",
      [
        "Disni dolduran unutulmuş büyük log, yedek veya indirme klasörlerini saniyeler içinde bulursunuz.",
        "Alt klasörlere tıklayarak kaynağa kadar inebilirsiniz.",
        "Docker alan özetini de aynı görünümde kıyaslamanızı sağlar.",
      ],
      [
        "Track down forgotten logs, backups, or downloads eating storage space.",
        "Drill cleanly into subfolders without running slow shell commands.",
        "Includes quick root shortcuts and Docker space context.",
      ],
      "Büyük klasörlerin taraması 15–45 sn sürebilir; sonuçları gördükten sonra Dosyalar sekmesinden gereksiz veriyi temizleyebilirsiniz.",
      "Scanning deep trees can take 15–45s; once located, delete obsolete files via the Files tab."
    ),
    spec(
      "Zamanlanmış görevler",
      "Scheduled tasks",
      CATS.sys,
      "Sistemde çalışan `systemd` zamanlayıcılarını (timers) gösterir ve görsel/hazır şablonlu Cron görev düzenleyicisi sunar.",
      "Displays active `systemd` timers alongside an interactive Cron job builder with presets and validation.",
      [
        "Otomatik bakım, yedek veya script görevlerinin ne zaman çalıştığını tek ekranda görürsünüz.",
        "Sözdizimi hatası yapmadan (hazır saatlik/günlük/haftalık şablonlarla) yeni Cron görevleri tanımlarsınız.",
      ],
      [
        "Inspect when built-in systemd maintenance tasks last ran and run next.",
        "Create and manage custom Cron jobs safely with built-in schedule presets.",
      ],
      "Özel bir Cron komutu eklediğinizde tam dosya yolu (/usr/bin/...) kullanmanız beklenmedik PATH hatalarını önler.",
      "Use absolute executable paths (e.g. `/usr/bin/...`) inside Cron commands to avoid PATH issues."
    ),

    /* Gorevler */
    spec(
      "Yavaşlama olayları",
      "Slowdown events",
      CATS.tasks,
      "NextLoom 'kara kutu' kaydedicisinin otomatik yakaladığı yüksek CPU, bellek dolması (OOM), aşırı disk G/Ç veya ısınma olaylarını gösterir.",
      "Lists historical slowdowns captured by the black-box recorder when CPU, memory pressure, I/O, or temperature spiked.",
      [
        "Olay anında başınızda değilseniz bile sunucuyu o saatte hangi sürecin yavaşlattığını kanıtıyla görürsünüz.",
        "Tekrarlayan darboğazları tespit edip donanım veya kaynak planlamasını iyileştirirsiniz.",
      ],
      [
        "Even if you were away during a hang, see the exact culprit process and metrics.",
        "Distinguishes thermal throttling, disk I/O wait, CPU spikes, and OOM events.",
      ],
      "Bir olay satırına tıklayarak o an en çok yük bindiren süreçleri ayrıntılı genişletebilirsiniz.",
      "Expand any slowdown entry to inspect the exact top processes captured during the spike."
    ),
    spec(
      "Saatlik özet",
      "Hourly summary",
      CATS.tasks,
      "Seçilen gündeki her saat dilimi için sistemde en çok CPU, RAM ve disk kullanan ilk süreçleri tarihçeli tablo olarak sunar.",
      "Summarizes the top CPU, RAM, and disk consumers hour by hour for any selected day in the past 30 days.",
      [
        "Gece veya mesai saatlerindeki kaynak kullanım desenlerini karşılaştırırsınız.",
        "Geçmiş günlere dönerek hangi servisin gün içinde ağırlaştığını kolayca saptarsınız.",
      ],
      [
        "Compare resource habits hour by hour across up to 30 days of history.",
        "Identify scheduled jobs or containers spiking at specific times of day.",
      ],
      "Sağ üstteki tarih seçiciyi değiştirerek son 30 güne ait herhangi bir günün saatlik raporuna bakabilirsiniz.",
      "Use the date picker to review hourly activity for any day over the past 30 days."
    ),

    /* Guvenlik */
    spec(
      "Kontrol listesi",
      "Security checklist",
      CATS.sec,
      "Root SSH girişi, güvenlik duvarı (UFW), Fail2ban, otomatik güncellemeler ve parola/2FA durumunu otomatik puanlayıp özetler.",
      "Audits core Linux server hardening controls including root SSH policy, UFW firewall, Fail2ban, and update posture.",
      [
        "Sunucu güvenliğindeki kritik açıkları tek bakışta yeşil/turuncu/kırmızı olarak yakalarsınız.",
        "Her madde yanında açık anlaşılır tavsiye ve düzeltme yönlendirmesi görürsünüz.",
      ],
      [
        "Highlights weak spots in firewall, SSH, or brute-force defense immediately.",
        "Explains why each security control matters without requiring sysadmin jargon.",
      ],
      "Tüm maddelerin yeşil veya bilgi seviyesinde kalması dış ağa açık sistemlerde saldırı riskini ciddi oranda düşürür.",
      "Aim to turn every warning or critical check green before exposing services outside your LAN."
    ),
    spec(
      "UFW kuralları",
      "UFW rules",
      CATS.sec,
      "Ubuntu/Linux UFW güvenlik duvarının aktiflik durumunu ve izin verilen/engellenen port kurallarını yönetir.",
      "Controls host firewall (UFW) activation and lets you add or remove allowed/blocked port rules.",
      [
        "Sadece kullandığınız servis portlarına izin verip gerisini ağa kapatarak saldırı yüzeyini daraltırsınız.",
        "Karmaşık `iptables` kuralları yazmadan güvenli port yönetimi sağlar.",
      ],
      [
        "Block unintended open ports while keeping trusted service ports reachable.",
        "Manage firewall allow/deny rules cleanly without raw `iptables` commands.",
      ],
      "Güvenlik duvarını açmadan önce kullandığınız SSH (22) ve panel (18000) portlarına izin verdiğinizden emin olun.",
      "Always verify SSH (22) and panel (18000) allow rules before enabling UFW to avoid lockout."
    ),
    spec(
      "Dinleyen portlar ve aktif bağlantılar",
      "Listening ports and active connections",
      CATS.sec,
      "Sunucuda ağa veya yerele açık dinlenen portları, açık kullanıcı oturumlarını ve kurulu dış TCP bağlantılarını gösterir.",
      "Displays host listening sockets (local-only vs network-exposed), open shell sessions, and established TCP peers.",
      [
        "'Yerel' ve 'Ağ' ayrımı sayesinde hangi portun gerçekten dış cihazlara açık olduğunu hemen görürsünüz.",
        "Şu anda sunucunuza bağlı olan uzak IP adreslerini gerçek zamanlı izlersiniz.",
      ],
      [
        "Clearly marks loopback-only (`127.0.0.1`) ports vs LAN/publicly exposed ports.",
        "Monitor currently logged-in sessions and live external TCP connections.",
      ],
      "Beklemediğiniz bir 'Ağ' portu görürseniz ilgili uygulamayı yapılandırın veya UFW ile erişimi kısıtlayın.",
      "Review any unfamiliar 'Network' socket and restrict unused public ports via UFW."
    ),
    spec(
      "Fail2ban",
      "Fail2ban",
      CATS.sec,
      "SSH ve giriş servislerine ardışık hatalı parola denemesi yapan saldırgan IP'leri otomatik yasaklayan Fail2ban durumunu gösterir ve engeli kaldırmanıza yarar.",
      "Displays Fail2ban brute-force jail status, active IP bans, and one-click IP unban controls.",
      [
        "Botnet'lerin otomatik parola kırma (brute-force) saldırılarını anında durdurur.",
        "Yanlışlıkla kendi cihazınızı engellediyseniz tek tıkla ban'ı kaldırabilirsiniz.",
      ],
      [
        "Blocks automated password-guessing scanners automatically.",
        "Lets you unban a trusted local IP cleanly if you locked yourself out.",
      ],
      "SSH erişimi için parola yerine SSH anahtarları kullanmak Fail2ban ile birleşince en yüksek korumayı verir.",
      "Combining Fail2ban with SSH public keys effectively eliminates password brute-force risk."
    ),
    spec(
      "Başarısız SSH adresleri",
      "Failed SSH addresses",
      CATS.sec,
      "Sunucuya en çok hatalı SSH giriş denemesi yapan IP adreslerini listeler ve şüpheli IP'leri tek tıkla engelleme imkânı verir.",
      "Lists top remote IP addresses attempting failed SSH logins, with quick one-click UFW block actions.",
      [
        "Sunucuyu tarayan saldırgan IP'leri gerçek zamanlı tespit edersiniz.",
        "Tekrarlayan saldırı kaynaklarını anında bloklayabilirsiniz.",
      ],
      [
        "Exposes which external IP addresses are actively probing SSH.",
        "Block repeat offenders immediately without manual log parsing.",
      ],
      "SSH portunuzu (22) dış internete doğrudan açmak yerine Tailscale üzerinden bağlanmak bu denemeleri sıfıra indirir.",
      "Accessing SSH through Tailscale instead of public port 22 stops internet scan noise entirely."
    ),
    spec(
      "SSH yetkili anahtarları (authorized_keys)",
      "SSH authorized keys (authorized_keys)",
      CATS.sec,
      "Sunucu kullanıcısının `~/.ssh/authorized_keys` dosyasındaki açık anahtarları görüntüler, yeni cihaz anahtarı ekler veya eski erişimi iptal eder.",
      "Manages `~/.ssh/authorized_keys` public keys so you can register or revoke passwordless SSH devices safely.",
      [
        "Parola sormadan şifreli anahtarla hızlı ve kırılamaz SSH girişi kurarsınız.",
        "Kayıp veya eski bir cihazın SSH yetkisini saniyeler içinde silebilirsiniz.",
      ],
      [
        "Enable strong key-based SSH authentication across your computers.",
        "Audit and immediately revoke access from old or lost laptops.",
      ],
      "Yeni anahtar ekleyip girişi test ettikten sonra SSH parola girişini kapatmak güvenliği maksimuma çıkarır.",
      "Once a key login is tested and verified, disabling SSH password auth provides peak security."
    ),

    /* Guncellemeler */
    spec(
      "Bekleyen paketler",
      "Pending packages",
      CATS.upd,
      "Linux `apt` depolarında bu sunucu için yayınlanmış güvenlik ve yazılım paket güncellemelerini listeler.",
      "Lists pending `apt` security patches and package upgrades available for the host system.",
      [
        "Bilinen güvenlik açıklarını tek tıkla güncelleyerek sistemi yamalı tutarsınız.",
        "Güncellenecek paketleri ve sürümlerini kurulum öncesinde şeffafça incelersiniz.",
      ],
      [
        "Apply OS security patches in one click without logging into a terminal.",
        "Preview package names and target versions before upgrading.",
      ],
      "Çekirdek (kernel) güncellemelerinden sonra nadiren yeniden başlatma gerekebilir; yoğun saat dışında güncelleyin.",
      "Kernel updates may prompt a reboot; install big OS batches when services can briefly pause."
    ),
    spec(
      "Son işlem günlüğü",
      "Recent update log",
      CATS.upd,
      "El ile başlatılan veya otomatik gerçekleşen son paket güncelleme işlemlerinin tam çıktısını gösterir.",
      "Displays the full console output from recent manual or automated package update jobs.",
      [
        "Hangi paketlerin güncellendiğini veya bir hata oluştuysa tam satırını inceleyebilirsiniz.",
        "Otomatik gece güncellemelerinin sorunsuz tamamlandığını doğrularsınız.",
      ],
      [
        "Audit exactly which packages upgraded or diagnose interrupted apt runs.",
        "Verify overnight automatic security updates completed cleanly.",
      ],
      "Bir paket yarıda kaldıysa sistemdeki uyumluluk durumunu günlük sonundaki apt mesajlarından okuyabilirsiniz.",
      "If an upgrade fails, check the bottom lines of the log for locked or held package notes."
    ),

    /* Yedekleme */
    spec(
      "Zamanlama",
      "Schedule",
      CATS.bk,
      "NextLoom'un her gece belirlediğiniz saatte otomatik yapılandırma ve servis verisi yedeği almasını yönetir.",
      "Schedules automated nightly backups at your chosen hour.",
      [
        "Siz hatırlamasanız bile her gece düzenli kurtarma noktası oluşturulur.",
        "Güncelleme veya hatalı ayar değişikliği sonrasında güvenli dönüş noktası hazır olur.",
      ],
      [
        "Builds reliable restore points automatically every night.",
        "Ensures a recent snapshot always exists before accidental misconfigurations.",
      ],
      "Otomatik yedeklemeyi sunucu trafiğinin en sakin olduğu gece saatlerine (ör. 03:00–04:00) ayarlamanız önerilir.",
      "Pick a quiet late-night hour (like 03:00–04:00) so backups don't compete with active streaming."
    ),
    spec(
      "Yedek dosyaları",
      "Backup files",
      CATS.bk,
      "Oluşturulmuş yedek arşivlerini listeler; içeriği önizleme, bilgisayara indirme, geri yükleme ve eski arşivleri silme işlemleri sunar.",
      "Lists stored backup archives with controls to inspect contents, download, restore, or delete.",
      [
        "Hangi tarihin yedeğinde hangi dosyaların olduğunu geri yüklemeden önce görebilirsiniz.",
        "Arşivi bilgisayarınıza veya buluta indirerek donanım arızalarına karşı fiziksel kopya saklarsınız.",
      ],
      [
        "Inspect archive contents safely before running a restore.",
        "Download snapshots off-device to survive hardware or drive failure.",
      ],
      "Önemli değişikliklerden önce mutlaka güncel bir yedeği bilgisayarınıza da indirin; disk bozulursa sunucu içi yedek tek başına yetmez.",
      "Always keep at least one copy off the server (USB or another PC) in case the main disk fails."
    ),
    spec(
      "Harici / uzak kopya",
      "External / remote copy",
      CATS.bk,
      "Yedek arşivlerinin sunucu dışındaki bir USB diske, ağ paylaşımına (SMB/NFS) veya uzak SSH sunucusuna otomatik/tek tıkla kopyalanmasını ayarlar.",
      "Configures off-machine replication of backup archives to an attached USB drive, SMB/NFS share, or remote SSH target.",
      [
        "3-2-1 yedekleme kuralını uygulayarak sunucu tamamen bozulsa dahi verilerinizi kurtarırsınız.",
        "Ekstra script yazmadan otomatik dış kopyalama zinciri kurar.",
      ],
      [
        "Protects data even if the server's primary disk dies completely.",
        "Automates off-device backup syncing cleanly from the UI.",
      ],
      "Harici USB disk kullanıyorsanız yedek klasör yolunun disk takılı olmadığında root diski doldurmamasına dikkat edin.",
      "When targeting USB drives, keep the drive consistently mounted so backups don't write to the root partition."
    ),
    spec(
      "Bu yedekte neler var?",
      "What's in this backup?",
      CATS.bk,
      "Alınan yedek paketlerinin içine otomatik dahil edilen NextLoom ayarları, servis tanımları ve kritik uygulama verilerini şeffafça listeler.",
      "Shows the exact NextLoom configurations, Compose stacks, and app data directories included in each snapshot.",
      [
        "Nelerin koruma altında olduğunu tahmin etmek zorunda kalmazsınız.",
        "Yeni sunucuya taşırken eksiksiz kurtarma kapsamını önceden bilirsiniz.",
      ],
      [
        "Gives full clarity on which configs and volumes are protected.",
        "Removes guesswork when planning disaster recovery or server migration.",
      ],
      "Listede yer almayan ekstra bir medya klasörünüz varsa aşağıdaki medya rsync kartını kullanabilirsiniz.",
      "For huge photo/video folders excluded here, pair with the Media Sync (rsync -> USB) card below."
    ),
    spec(
      "Bu yedekte neler YOK?",
      "What's NOT in this backup?",
      CATS.bk,
      "Arşivlerin şişmemesi ve hızlı tamamlanması için yedek dışı bırakılan geçici önbellekleri, işletim sistemi dosyalarını ve dev medya dizinlerini açıklar.",
      "Lists temporary caches, OS binaries, and large media paths excluded from snapshots, along with the reason why.",
      [
        "Yedeklerin gigabaytlarca önbellekle dolup diski taşırmasını önler.",
        "Hangi büyük klasörleri ayrıca senkronize etmeniz gerektiğini açıkça gösterir.",
      ],
      [
        "Keeps snapshots compact, fast, and free of disposable cache bloat.",
        "Explicitly documents what needs separate media replication.",
      ],
      "Film/fotoğraf arşivleri gibi büyük statik klasörler için 'Büyük klasör medya eşitleme' kartı çok daha hızlıdır.",
      "Use incremental rsync for large media libraries instead of packing them into compressed tarballs."
    ),
    spec(
      "Şifreli yedekleme (AES-256)",
      "Encrypted backups (AES-256)",
      CATS.bk,
      "Yedek arşivlerini güçlü OpenSSL AES-256-CBC algoritması ve anahtar dosyasıyla şifreleyip geri çözmenizi sağlar.",
      "Encrypts and decrypts backup snapshots using OpenSSL AES-256-CBC encryption.",
      [
        "Bulut diskine veya taşınabilir USB belleğe attığınız yedekler başkalarının eline geçse bile açılamaz.",
        "İçindeki parolalar, veritabanları ve SSH/2FA verileri güvenle korunur.",
      ],
      [
        "Keeps backup contents unreadable if a USB drive or cloud sync is compromised.",
        "Safely protects stored app credentials, databases, and secrets.",
      ],
      "'Anahtarı indir (.key)' ile şifre anahtarını ayrı ve güvenli bir yerde (ör. parola yöneticinizde) mutlaka saklayın.",
      "Always store your downloaded `.key` file separately in a password manager; lost keys cannot be recovered."
    ),
    spec(
      "Büyük klasör medya eşitleme (rsync → USB)",
      "Large media folder sync (rsync → USB)",
      CATS.bk,
      "Fotoğraf, video, Immich arşivi veya medya klasörlerini sıkıştırmadan yalnızca değişen dosyaları kopyalayarak harici USB diske eşitler.",
      "Uses incremental `rsync` mirroring to synchronize large media or photo libraries to a USB drive.",
      [
        "Sadece yeni eklenen veya değişen dosyaları aktardığı için yüzlerce gigabaytlık medyayı dakikalar içinde günceller.",
        "Tar.gz oluşturmadığından geçici ek disk alanına ihtiyaç duymaz.",
      ],
      [
        "Transfers only changed files, making huge photo/video backups dramatically faster.",
        "Requires zero temporary archive space on the main OS drive.",
      ],
      "Hedef USB diskinizin dosya sisteminin ext4/exFAT/NTFS olduğundan ve yeterince boş alan içerdiğinden emin olun.",
      "Verify the target USB mount point is active and has enough free space before running."
    ),

    /* Denetim */
    spec(
      "Etkinlik günlüğü",
      "Activity log",
      CATS.aud,
      "Panele girişler, başarısız oturum denemeleri, servis başlatma/durdurma, ayar değişiklikleri ve güvenlik işlemlerini tarih-IP-cihaz bilgisiyle kaydeder.",
      "Records panel sign-ins, failed login attempts, service actions, and config changes alongside browser and IP metadata.",
      [
        "Panelde ne zaman hangi değişikliğin kim tarafından yapıldığını geriye dönük denetlersiniz.",
        "Şüpheli giriş veya yetkisiz işlem denemelerini IP ve cihaz adıyla anında yakalarsınız.",
      ],
      [
        "Full audit trail of who changed what setting or service and from which IP.",
        "Helps detect unfamiliar device logins or unauthorized modifications quickly.",
      ],
      "Tanımadığınız bir cihaz veya IP görürseniz Ayarlar > Oturumlar üzerinden tüm oturumları kapatıp parolanızı değiştirin.",
      "If an unrecognized IP appears, revoke all sessions in Settings and rotate your password immediately."
    ),

    /* Ayarlar */
    spec(
      "Panel parolası",
      "Panel password",
      CATS.set,
      "NextLoom web ve masaüstü paneline giriş yaparken kullandığınız yönetici parolasını değiştirir.",
      "Changes the administrator password used to access the NextLoom web and desktop dashboard.",
      [
        "Parola değiştirildiğinde güvenlik amacıyla diğer tüm açık oturumları otomatik kapatır.",
        "Sunucu kullanıcı parolasından ayrı yönetilebildiği için ekstra güvenlik katmanı sağlar.",
      ],
      [
        "Automatically signs out all other active sessions upon password rotation.",
        "Isolates dashboard access credentials from Linux SSH user passwords.",
      ],
      "Harf, rakam ve sembollerden oluşan güçlü bir parola kullanın; mümkünse aşağıdaki 2FA kartını da etkinleştirin.",
      "Pair a strong passphrase with 2FA (TOTP) below for maximum dashboard security."
    ),
    spec(
      "Sunucu kullanıcı parolası",
      "Server user password",
      CATS.set,
      "Altındaki Linux kullanıcısının işletim sistemi parolasını (SSH, sudo, RDP ve Cockpit girişleri dahil) günceller.",
      "Updates the underlying Linux user password used for SSH, sudo, Remote Desktop (RDP), and system logins.",
      [
        "Terminale girip `passwd` komutu çalıştırmadan güvenli şifre yenilemesi yapar.",
        "SSH ve fiziksel oturum güvenliğini güncel tutmanızı sağlar.",
      ],
      [
        "Update your Linux system password safely without opening a terminal shell.",
        "Applies uniformly across SSH, sudo elevation, and desktop login.",
      ],
      "Panel parolasından farklı bir parola seçmek 'savunmada derinlik' sağlar.",
      "Using a distinct password from your panel login adds an extra defense-in-depth layer."
    ),
    spec(
      "Oturumlar",
      "Sessions",
      CATS.set,
      "Şu anda NextLoom paneline bağlı olan tüm tarayıcı ve cihaz oturumlarını gösterir ve hepsini tek tuşla sonlandırmanızı sağlar.",
      "Shows active dashboard login sessions with browser/IP info and lets you revoke all sessions at once.",
      [
        "Başka bir bilgisayarda açık unuttuğunuz oturumu uzaktan güvenli şekilde kapatabilirsiniz.",
        "Oturumların 12 saat sonunda otomatik zaman aşımına uğradığını takip edersiniz.",
      ],
      [
        "Remotely log out devices left signed in elsewhere.",
        "Inspect currently authenticated browsers and source IP addresses.",
      ],
      "Ortak veya iş yerindeki bir cihazdan giriş yaptıysanız ayrılırken 'Tüm diğer oturumları kapat' kullanmanız iyi alışkanlıktır.",
      "Use 'Revoke other sessions' whenever you signed in from a shared or temporary computer."
    ),
    spec(
      "İki faktörlü doğrulama (2FA / TOTP)",
      "Two-factor authentication (2FA / TOTP)",
      CATS.set,
      "Google Authenticator, Authy veya Bitwarden/Vaultwarden uyumlu 6 haneli tek kullanımlık doğrulama kodu (TOTP) korumasını açar.",
      "Adds TOTP 6-digit authenticator verification (compatible with Google Authenticator, Authy, Vaultwarden) to panel logins.",
      [
        "Parolanız ele geçirilse dahi telefonunuzdaki 6 haneli anlık kod olmadan kimse panele giremez.",
        "QR kod ile saniyeler içinde kolayca kurulur.",
      ],
      [
        "Stops logins even if your password is leaked or shoulder-surfed.",
        "Takes seconds to set up via standard authenticator QR code.",
      ],
      "2FA kurduktan sonra kurtarma kodlarını veya gizli anahtarı güvenli bir parola kasasına kaydedin.",
      "Save the setup secret or recovery details safely so changing phones doesn't lock you out."
    ),
    spec(
      "Cihaza sertifika kur (Android / iPhone)",
      "Install certificate on device (Android / iPhone)",
      CATS.set,
      "Sunucunun kendi imzaladığı HTTPS kök sertifikasını indirip Android, iPhone, Windows veya macOS cihazlara güvenilir olarak tanıtmanızı sağlar.",
      "Provides certificate downloads and QR links to trust your server's local HTTPS certificate on phones and computers.",
      [
        "Tarayıcıda her seferinde çıkan 'Bu bağlantı güvenli değil' uyarısını kalıcı olarak ortadan kaldırır.",
        "Yerel ağda parola yöneticisi, kamera/pano ve PWA kurulum özelliklerinin sorunsuz çalışmasını açar.",
      ],
      [
        "Eliminates recurring browser security warnings on your local HTTPS dashboard.",
        "Unlocks clean PWA home-screen install and password autofill on phones.",
      ],
      "QR kodu telefon kamerasıyla okutarak sertifika dosyasını bilgisayara kablo bağlamadan anında telefona indirebilirsiniz.",
      "Scan the built-in QR code with your phone camera to install the root certificate wirelessly."
    ),
    spec(
      "Görünüm ve dil",
      "Appearance and language",
      CATS.set,
      "Panel arayüz stilini (Klasik, Masaüstü, Terminal, Kokpit, Mozaik, Cam, Retro, Defter, İstasyon, Taslak, Gözlem, Vitrin, Tablo, Raf, Pastil), Açık/Koyu temayı, arayüz rengini ve Türkçe/English dilini değiştirir.",
      "Customizes visual layout style, Light/Dark mode, interface color, and Türkçe/English interface language.",
      [
        "Gece kullanımında Koyu tema ile göz yorgunluğunu azaltır, gündüz yüksek kontrast sağlar.",
        "Beğendiğiniz stile ve masaüstü/mobil alışkanlıklarınıza göre arayüzü kişiselleştirir.",
      ],
      [
        "Switch between 15 layouts (Classic, Desktop, Terminal, Cockpit, Mosaic, Glass, Retro, Notebook, Station, Blueprint, Observe, Showcase, Table, Rack, Tiles), light/dark modes, and custom interface colors.",
        "Instant bilingual switching between Turkish and English.",
      ],
      "Tema ayarları bu tarayıcıda ve uygulama penceresinde anında uygulanır.",
      "Style and accent changes take effect immediately without restarting the server."
    ),
    spec(
      "Güç",
      "Power",
      CATS.set,
      "Sunucuyu uzaktan yeniden başlatma/kapatma butonları, enerji tasarrufu modları (ekran karartma, güç profili) ve zamanlı kapatma ayarlarını içerir.",
      "Contains safe host Reboot/Shutdown controls, power/screen-blanking profiles, and scheduled power actions.",
      [
        "Sunucu kasasına gitmeden veya fiş çekmeden işletim sistemini diskleri zarar görmeden kapatırsınız.",
        "Ekranı sürekli karartarak veya tasarruf profili seçerek elektrik tüketimini düşürür.",
      ],
      [
        "Perform clean, corruption-free shutdowns and reboots from anywhere.",
        "Lower idle electricity usage using screen blanking and power saver profiles.",
      ],
      "Sunucuyu fiziksel düğmeden kapatmak yerine daima buradaki Kapat komutunu kullanın.",
      "Always shut down through this card instead of cutting power abruptly."
    ),
    spec(
      "Otomatik güncelleme",
      "Automatic updates",
      CATS.set,
      "Linux güvenlik yamalarının ve seçtiğiniz Docker servis imajlarının belirlenen takvimle otomatik güncellenmesini yapılandırır.",
      "Schedules unattended OS security upgrades and automatic image updates for selected Docker containers.",
      [
        "Siz ilgilenmeseniz de kritik güvenlik açıklarının otomatik kapatılmasını sağlar.",
        "Yalnızca güvendiğiniz servisleri seçerek riskli büyük güncellemeleri kontrollü tutabilirsiniz.",
      ],
      [
        "Keeps OS security patches and chosen containers fresh automatically.",
        "Lets you opt in per service instead of blindly updating fragile stacks.",
      ],
      "Yalnızca kararlı servisler için otomatik Docker güncellemesi seçin; kritik veritabanlarını önceden yedekleyerek elle güncellemek daha güvenlidir.",
      "Enable auto-update selectively on stateless apps while testing database upgrades manually after a backup."
    ),
    spec(
      "Boşta otomatik yeniden başlatma",
      "Automatic idle reboot",
      CATS.set,
      "Sunucu uzun süre açık kaldığında (isteğe bağlı gün aralığıyla) tüm servislerin boşta olduğu saatte planlı yeniden başlatma yapar.",
      "Schedules periodic automatic reboots during quiet hours when no active sessions or heavy transfers are running.",
      [
        "Yeni çekirdek güncellemelerini aktif eder ve bellek parçalanmasını temizler.",
        "Aktif stream veya yüksek CPU/ağ kullanımı algıladığında yeniden başlatmayı akıllıca erteler.",
      ],
      [
        "Activates pending kernel updates and keeps long-running systems fresh.",
        "Smartly defers rebooting if media streaming or heavy disk/network load is active.",
      ],
      "7/24 kesintisiz indirme veya canlı medya sunucusu işletiyorsanız kapalı tutabilir ya da haftalık sakin bir gece saati seçebilirsiniz.",
      "Disable if running 24/7 downloads, or restrict to an empty early-morning maintenance window."
    ),
    spec(
      "Dışa aktarma (Prometheus / Home Assistant)",
      "Export (Prometheus / Home Assistant)",
      CATS.set,
      "Sunucunun anlık durumunu Prometheus metin biçiminde ve Home Assistant'ın okuyabileceği JSON olarak, salt okunur bir anahtarla verir.",
      "Exposes the server's current status as Prometheus text and as JSON for Home Assistant, protected by a read-only key.",
      [
        "Grafana'da uzun dönem grafik tutar, Home Assistant'ta 'disk dolunca bildir' gibi otomasyonlar kurarsınız.",
        "Kopyala düğmesi, anahtarı içeren hazır ayarı panoya alır.",
      ],
      [
        "Keep long-term graphs in Grafana, or build automations like 'notify when the disk fills' in Home Assistant.",
        "The Copy button puts a ready config, key included, on the clipboard.",
      ],
      "Anahtar sızarsa 'Anahtarı yenile'ye basın; eskisi hemen geçersiz olur.",
      "If the key leaks, press 'Renew key'; the old one stops working at once."
    ),
    spec(
      "Durum sayfası",
      "Status page",
      CATS.set,
      "Panele giriş yapmadan açılan /status sayfasında seçtiğiniz kontrol ve servislerin durumunu gösterir.",
      "Shows the state of the checks and services you pick on a /status page that opens without logging in.",
      [
        "Evdekiler bir şey çalışmadığında paneli açmadan neyin kapalı olduğunu görür.",
        "Yalnızca ad, durum ve çalışma oranı görünür; adres ve sürüm bilgisi gizli kalır.",
      ],
      [
        "Others at home can see what is down without opening the panel.",
        "Only names, state and uptime are shown; addresses and versions stay hidden.",
      ],
      "Sayfa panelin adresinden açılır; ev ağı dışına açmadıysanız yalnızca evden erişilir.",
      "The page uses the panel's address; unless you exposed it, it is reachable only from home."
    ),
    spec(
      "Uyarı eşikleri ve bildirimler",
      "Alert thresholds and notifications",
      CATS.set,
      "CPU, RAM, disk doluluk ve sıcaklık alarm eşiklerini; Webhook, e-posta, sessiz saatler ve çift yönlü Telegram botunu yapılandırır.",
      "Configures CPU, RAM, disk, and thermal alert thresholds alongside Webhook, quiet hours, weekly reports, and two-way Telegram bot.",
      [
        "Disk dolduğunda, sıcaklık yükseldiğinde veya sunucu kapandığında telefonunuza anında Telegram/Webhook bildirimi alırsınız.",
        "İki yönlü Telegram botu üzerinden `/durum`, `/servisler`, `/yedekle` gibi komutlarla sunucuyu uzaktan yönetirsiniz.",
      ],
      [
        "Receive instant Telegram or Webhook alerts on overheat, full disks, or down services.",
        "Control and query your server directly from Telegram chat using built-in bot commands.",
      ],
      "Telegram ayarını kaydettikten sonra 'Test mesajı gönder' butonunu kullanarak bildirimin ulaştığını mutlaka doğrulayın.",
      "After configuring Telegram or Webhook, click 'Send test' to confirm delivery works."
    ),
  ];

  const SVC_HINTS = {
    adguardhome: [
      "Tüm ev ağındaki reklamları, takipçileri ve zararlı alan adlarını DNS katmanında engeller.",
      "Blocks ads, trackers, and malicious domains network-wide at the DNS level.",
    ],
    caddy: [
      "Yerel servislere otomatik TLS/HTTPS sağlayan hızlı web sunucusu ve ters vekildir.",
      "Fast reverse proxy managing automatic local HTTPS certificates and custom domains.",
    ],
    samba: [
      "Sunucu klasörlerini Windows, macOS ve telefonlarda ağ sürücüsü (SMB) olarak paylaşır.",
      "Shares server folders as native SMB network drives across Windows, macOS, and mobile.",
    ],
    jellyfin: [
      "Film, dizi ve müzik arşivinizi tüm TV, telefon ve tarayıcılara akıtan kişisel medya sunucusudur.",
      "Streams your personal movie, TV, and music library cleanly to phones, TVs, and browsers.",
    ],
    qbittorrent: [
      "Web arayüzünden kontrol edilen sürekli açık torrent ve dosya indirme istemcisidir.",
      "Always-on web-controlled torrent client keeping downloads off your personal laptop.",
    ],
    vaultwarden: [
      "Tüm parolalarınızı kendi sunucunuzda saklayan açık kaynaklı Bitwarden uyumlu parola kasasıdır.",
      "Self-hosted Bitwarden-compatible password manager keeping every credential under your control.",
    ],
    syncthing: [
      "Bilgisayar ve telefon klasörlerinizi buluta yüklemeden doğrudan cihazlar arasında eşler.",
      "Peer-to-peer continuous file sync across your computers and phones without cloud limits.",
    ],
    portainer: [
      "Docker konteyner, imaj, ağ ve Compose yığınlarını görsel arayüzle yönetmenizi sağlar.",
      "Visual Docker administration dashboard for containers, images, networks, and stacks.",
    ],
    "uptime-kuma": [
      "Web siteleri ve ağ servislerinin kesintilerini izleyen modern durum ve bildirim panelidir.",
      "Feature-rich monitoring dashboard with incident timelines and multi-channel alerting.",
    ],
    immich: [
      "Google Photos benzeri kişisel fotoğraf ve video yedekleme, yüz/nesne arama platformudur.",
      "High-performance self-hosted Google Photos alternative with automatic mobile backup.",
    ],
    "open-webui": [
      "Yerel veya API tabanlı yapay zekâ modellerini modern sohbet arayüzünde çalıştırır.",
      "Modern ChatGPT-like web interface for local and private AI models.",
    ],
    "stremio-server": [
      "Stremio uygulamaları için arka plan akış ve eklenti köprü sunucusu sağlar.",
      "Provides streaming server backend and local bridge support for Stremio clients.",
    ],
  };

  /* Baslik esleme tablosu (TR + EN + tr() uretimi) */
  const SPEC_MAP = new Map();
  const norm = (s) => String(s || "").replace(/\s+/g, " ").trim().toLowerCase();
  for (const sp of CARD_SPECS) {
    SPEC_MAP.set(norm(sp.key), sp);
    SPEC_MAP.set(norm(sp.en), sp);
    if (typeof tr === "function") {
      try {
        const translated = tr(sp.key);
        if (translated) SPEC_MAP.set(norm(translated), sp);
      } catch {
        /* tr hazir degilse yok say */
      }
    }
  }

  function directTitle(h3) {
    if (!h3) return "";
    let out = "";
    for (const n of h3.childNodes) if (n.nodeType === 3) out += n.nodeValue;
    return out.trim() || h3.textContent.trim();
  }

  function findSpecByTitle(titleText) {
    const n = norm(titleText);
    if (!n) return null;
    if (SPEC_MAP.has(n)) return SPEC_MAP.get(n);
    for (const [k, sp] of SPEC_MAP.entries()) {
      if (n.startsWith(k) || k.startsWith(n)) return sp;
    }
    return null;
  }

  function formatSpec(sp) {
    return {
      key: sp.key,
      title: _c(sp.key, sp.en),
      cat: _c(sp.catTr, sp.catEn),
      what: _c(sp.whatTr, sp.whatEn),
      pros: isEn() ? sp.prosEn : sp.prosTr,
      tip: _c(sp.tipTr, sp.tipEn),
    };
  }

  function resolveServiceCard(cardEl) {
    const inCustom = !!cardEl.closest("#customAppsBox");
    const name = (cardEl.querySelector(".svc-top b")?.textContent || "").trim() || "Docker";
    const sub = (cardEl.querySelector(".svc-top .muted")?.textContent || "").trim();
    const state = (cardEl.querySelector(".svc-top .state")?.textContent || "").trim();

    if (inCustom) {
      return {
        key: "custom:" + name,
        title: name,
        cat: _c("Özel Compose Uygulaması", "Custom Compose App"),
        what: _c(
          `${name} sizin özel Docker Compose tanımınızla kuruldu (${sub || "izole konteyner"}). İzole yığın olarak çalışır ve gerekirse HTTPS ile yayına alınabilir.`,
          `${name} runs from your custom Docker Compose definition (${sub || "isolated stack"}) with optional local HTTPS exposure.`
        ),
        pros: isEn()
          ? [
              "Deploy any Docker image outside the built-in catalog directly from the panel.",
              "Runs cleanly in its own dedicated directory without cluttering the host OS.",
              "Optional automatic HTTPS reverse-proxy routing and one-click teardown.",
            ]
          : [
              "Katalogda olmayan herhangi bir Docker projesini doğrudan panelden yönetirsiniz.",
              "İşletim sistemini kirletmeden kendi yalıtılmış klasöründe çalışır.",
              "İsterseniz otomatik HTTPS adresine bağlanır veya verisiyle tek tıkla kaldırılır.",
            ],
        tip: _c(
          "Kaldırırken tüm veritabanı ve ayarların silinmesini istemiyorsanız 'Verileri kalıcı sil' kutucuğunu işaretlemeyin.",
          "Leave 'Delete persistent data' unchecked during removal if you want to preserve volumes."
        ),
      };
    }

    const rawId = (cardEl.getAttribute("data-name") || "").toLowerCase();
    const cleanKey = (typeof svcKey === "function" ? svcKey(rawId || name) : rawId || name.toLowerCase());
    const known = SVC_HINTS[cleanKey];
    const roleDesc = known
      ? _c(known[0], known[1])
      : _c(
          `${name} (${sub || "Docker servisi"}) sunucu üzerinde yalıtılmış konteyner olarak çalışır.`,
          `${name} (${sub || "Docker service"}) runs inside an isolated container on this server.`
        );

    return {
      key: "svc:" + (rawId || name),
      title: name,
      cat: _c("Docker Servisi", "Docker Service") + (state ? " · " + state : ""),
      what: roleDesc + " " + _c(
        "Bu kart üzerinden anlık CPU/RAM kullanımını, portunu görüp web arayüzü, günlükler, terminal ve YAML düzenleyicisine tek tıkla ulaşırsınız.",
        "This card surfaces live CPU/RAM usage and listening ports, plus direct actions for Web UI, logs, shell, and Compose YAML."
      ),
      pros: isEn()
        ? [
            "Start, stop, restart, or update containers safely without typing Docker CLI commands.",
            "Built-in live logs, environment/Compose editor, and interactive container shell.",
            "Drag cards to customize service order on the dashboard.",
          ]
        : [
            "Terminal komutu yazmadan başlatma, durdurma, yeniden başlatma ve güncelleme yaparsınız.",
            "Canlı log akışı, ortam değişkeni / Compose YAML düzenleyici ve konteyner kabuğu dahildir.",
            "Kartları sürükleyip bırakarak öncelikli servislerinizi üste alabilirsiniz.",
          ],
      tip: _c(
        "Ayarlar simgesindeki sarı nokta yeni sürümü, kırmızı nokta kritik güncellemeyi (büyük sürüm ya da taramada çıkan kritik açık) gösterir; güncellemeden önce önemli verilerinizi yedekleyin.",
        "A yellow dot on the settings icon means a new version, a red dot a critical update (major version, or a critical vulnerability found by the scan); back up important data before updating."
      ),
    };
  }

  function resolveAppCard(cardEl) {
    const name = (cardEl.querySelector(".svc-top b")?.textContent || "").trim() || _c("Uygulama", "App");
    const cat = (cardEl.querySelector(".svc-top .muted")?.textContent || "").trim();
    const desc = (cardEl.querySelector(".app-desc")?.textContent || "").trim();
    const resText = (cardEl.querySelector(".res")?.textContent || "").trim();
    const isHeavy = !!cardEl.querySelector(".warn-t");

    return {
      key: "app:" + name,
      title: name,
      cat: _c("Uygulama Kataloğu", "App Catalog") + (cat ? " · " + cat : ""),
      what: (desc ? desc + " " : "") + _c(
        `NextLoom bu uygulamayı kendi yalıtılmış Docker Compose klasörüne kurar ve Caddy HTTPS yönlendirmesini otomatik hazırlar (${resText || "düşük kaynak"}).`,
        `NextLoom deploys this app into its own isolated Docker Compose stack and configures automatic Caddy HTTPS access (${resText || "lightweight"}).`
      ),
      pros: isEn()
        ? [
            "Zero-hassle one-click installation — no manual Compose YAML editing needed.",
            "Displays estimated RAM requirements against free memory before installing.",
            "Clean uninstall or stop/start lifecycle anytime from the same card.",
          ]
        : [
            "Compose YAML yazmadan ve port çakışmasıyla uğraşmadan tek tıkla kurulum yapar.",
            "Kurulum öncesi tahmini bellek ihtiyacını boş RAM'e göre uyararak donmayı önler.",
            "Beğenmediğinizde tek tıkla başlatıp durdurabilir veya temizce kaldırabilirsiniz.",
          ],
      tip: isHeavy
        ? _c(
            "Bu uygulama şu anki boş belleğinize göre ağır görünüyor; kurmadan önce kullanılmayan servisleri durdurmanız önerilir.",
            "This app looks heavy relative to free RAM — consider pausing unused apps before installing."
          )
        : _c(
            "Kurulum tamamlandıktan sonra karttaki 'Aç' düğmesinden uygulamaya güvenli HTTPS ile ulaşabilirsiniz.",
            "Once installed, click 'Open' on the card to launch the app cleanly over HTTPS."
          ),
    };
  }

  function resolveMonitorCard(cardEl) {
    const name = (cardEl.querySelector(".svc-top b")?.textContent || "").trim() || _c("İzleme", "Monitor");
    const endpoint = (cardEl.querySelector(".svc-top .muted")?.textContent || "").trim();
    const stats = (cardEl.querySelector(".res")?.textContent || "").trim();

    return {
      key: "mon:" + name + ":" + endpoint,
      title: name,
      cat: _c("Çalışma Durumu İzleme", "Uptime Monitor"),
      what: _c(
        `${name} (${endpoint || "hedef"}) adresini arka planda her 30 saniyede bir yoklar, tepki süresini (ms) ve son 30 kontrolün yeşil/kırmızı grafiğini çizer${stats ? ` (${stats})` : ""}.`,
        `Probes ${name} (${endpoint || "target"}) every 30 seconds in the background, charting response latency and a 30-check history bar${stats ? ` (${stats})` : ""}.`
      ),
      pros: isEn()
        ? [
            "Immediate alerts in Overview and Telegram/Webhook when a site or port stops responding.",
            "30-bar visual timeline helps detect brief intermittent drops at a glance.",
            "Supports HTTP/HTTPS, Ping, TCP port, and DNS targets.",
          ]
        : [
            "Hedef yanıt vermediğinde Genel Bakış'ta ve Telegram/Webhook üzerinden anında uyarı alırsınız.",
            "30 çubuklu grafikle kalıcı kesintileri ve kısa süreli takılmaları kolayca ayırt edersiniz.",
            "Web sitesi (HTTP), Ping, TCP port ve DNS çözümleme denetimlerini tek yerden yönetirsiniz.",
          ],
      tip: _c(
        "Planlı bakım yapacaksanız silmek yerine 'Duraklat' düğmesini kullanın; geçmiş uptime istatistiğiniz korunur.",
        "Use 'Pause' during planned maintenance instead of deleting so you keep uptime history intact."
      ),
    };
  }

  function resolveServerCard(cardEl) {
    const name = (cardEl.querySelector(".svc-top b")?.textContent || "").trim() || _c("Sunucu", "Server");
    const state = (cardEl.querySelector(".svc-top .state")?.textContent || "").trim();
    const isLocal = state.includes("Bu sunucu") || state.toLowerCase().includes("this server");

    if (isLocal) {
      return {
        key: "srv:local",
        title: name,
        cat: _c("Ana Sunucu (Bu Cihaz)", "Local Server (This Node)"),
        what: _c(
          "Şu anda tarayıcınızla yönettiğiniz birincil NextLoom sunucusunu, donanım özetini, çekirdek sürümünü, aktif Docker sayısını ve bu makinenin salt-okunur durum anahtarını gösterir.",
          "Represents this active NextLoom host alongside its OS, IP, kernel version, running Docker count, and this node's read-only status token."
        ),
        pros: isEn()
          ? [
              "Always visible as the anchor node when managing multiple machines.",
              "Enables multi-node health monitoring without handing out admin passwords.",
              "Rotate the status token anytime to revoke previously paired panels.",
            ]
          : [
              "Birden fazla cihazı izlerken yerel sunucunun özetini her an sabit başlıkta gösterir.",
              "Yönetim parolanızı paylaşmadan diğer NextLoom panellerinin buradan CPU/RAM/disk özeti çekmesini sağlar.",
              "İhtiyaç halinde durum anahtarını tek tıkla yenileyip (rotate) önceki bağlantıları kesebilirsiniz.",
            ],
        tip: _c(
          "Kartın altındaki salt-okunur durum anahtarı yalnızca okuma yetkisi verir; dosya erişimi, terminal veya ayar değiştirme yetkisi kesinlikle vermez.",
          "The read-only status token on this card grants telemetry read access only—zero terminal, file, or control permissions."
        ),
      };
    }

    return {
      key: "srv:" + name,
      title: name,
      cat: _c("Bağlı Uzak Sunucu", "Peer NextLoom Node"),
      what: _c(
        `Evdeki veya uzaktaki ${name} NextLoom sunucusunun erişilebilirliğini (ms), durumunu ve salt-okunur anahtar bağlandıysa CPU/RAM/disk özetini uzaktan yoklar.`,
        `Polls peer server ${name} for reachability latency and, when paired with a status token, displays its CPU, RAM, disk, temperature, and alert summary.`
      ),
      pros: isEn()
        ? [
            "Monitor all your NextLoom servers from a single dashboard without switching browser tabs.",
            "One-click 'Open panel' or desktop app node switching.",
            "Live alert counters let you jump only to servers that need attention.",
          ]
        : [
            "Tüm ev sunucularınızı ayrı sekmeler açmadan tek merkezden sağlık kontrolünden geçirirsiniz.",
            "Tek tıkla 'Paneli aç' veya masaüstü uygulamasında doğrudan bu sunucuya geçiş yaparsınız.",
            "Uyarı sayacını görerek sadece sorun çıkan sunucuya odaklanabilirsiniz.",
          ],
      tip: _c(
        "Uzak sunucuda CPU/RAM yüzdeleri görünmüyorsa o paneldeki Sunucular > Durum anahtarını kopyalayıp 'Durum anahtarı' düğmesine yapıştırın.",
        "If peer CPU/RAM metrics aren't visible yet, attach its read-only Status Token using the button on this card."
      ),
    };
  }

  function resolveCardInfo(cardEl) {
    if (cardEl.classList.contains("appc")) return resolveAppCard(cardEl);
    if (cardEl.classList.contains("svc")) return resolveServiceCard(cardEl);
    if (cardEl.classList.contains("mon")) return resolveMonitorCard(cardEl);
    if (cardEl.classList.contains("srv")) return resolveServerCard(cardEl);
    if (cardEl.classList.contains("scr-status")) {
      return formatSpec(SPEC_MAP.get(norm("Uzak ekran (VNC / Masaüstü)")));
    }
    if (cardEl.id === "fDrop") {
      return formatSpec(SPEC_MAP.get(norm("Dosya yöneticisi")));
    }
    if (cardEl.closest("#srvBox")) return formatSpec(SPEC_MAP.get(norm("Sunucu klasörleri")));
    if (cardEl.closest("#v-audit") && cardEl.classList.contains("files")) {
      return formatSpec(SPEC_MAP.get(norm("Etkinlik günlüğü")));
    }

    const rawKey = cardEl.getAttribute("data-card-key");
    if (rawKey && SPEC_MAP.has(norm(rawKey))) {
      return formatSpec(SPEC_MAP.get(norm(rawKey)));
    }

    const h3 = cardEl.querySelector(":scope > h3, :scope > .sect-head h3, :scope > .row-gap > h3");
    const h3Text = directTitle(h3);
    const sp = findSpecByTitle(h3Text) || findSpecByTitle(h3?.textContent);
    if (sp) return formatSpec(sp);

    const fallbackTitle = h3Text || _c("Bilgi Kartı", "Dashboard Card");
    return {
      key: "card:" + norm(fallbackTitle),
      title: fallbackTitle,
      cat: _c("Panel Bileşeni", "Panel Card"),
      what: _c(
        `${fallbackTitle} kartı ilgili modüle ait canlı verileri ve hızlı yönetim kontrollerini bir arada sunar.`,
        `The ${fallbackTitle} card surfaces live metrics and quick management actions for this section.`
      ),
      pros: isEn()
        ? [
            "Groups status telemetry and immediate controls in one focused card.",
            "Eliminates manual terminal lookups during routine server care.",
          ]
        : [
            "İlgili durum bilgisini ve işlem butonlarını tek noktada toplar.",
            "Terminal komutu yazmadan hızlı inceleme ve kontrol imkânı verir.",
          ],
      tip: _c(
        "Sayfa düzeyindeki detaylı kullanım senaryoları için sağ üstteki 'Bu sayfa nedir?' düğmesini de kullanabilirsiniz.",
        "For broader workflow walkthroughs, also check the 'What is this page?' guide in the page header."
      ),
    };
  }

  /* ---------- Yuzen Bilgi Paneli Yonetimi ---------- */
  let popEl = null;
  let activeTrigger = null;
  let activeCard = null;
  let activeKey = null;

  function closePanel() {
    if (popEl) { popEl.remove(); popEl = null; }
    if (activeTrigger) activeTrigger.setAttribute("aria-expanded", "false");
    if (activeCard) activeCard.classList.remove("card-info-on");
    activeTrigger = null;
    activeCard = null;
    activeKey = null;
  }

  function positionPanel() {
    if (!popEl || !activeCard || !activeTrigger || !activeCard.isConnected) {
      closePanel();
      return;
    }
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const pad = 12;
    const cRect = activeCard.getBoundingClientRect();
    const bRect = activeTrigger.getBoundingClientRect();

    const maxW = Math.min(395, vw - pad * 2);
    popEl.style.width = maxW + "px";

    const pRect = popEl.getBoundingClientRect();
    const prefLeft = Math.min(bRect.right + 10, cRect.right) - pRect.width;
    const left = Math.max(pad, Math.min(vw - pRect.width - pad, prefLeft));

    let pos = "above";
    let top = cRect.top - pRect.height - 10;
    if (top < pad) {
      const belowBtn = bRect.bottom + 8;
      if (belowBtn + pRect.height <= vh - pad || cRect.top < 120) {
        pos = "below";
        top = Math.min(vh - pRect.height - pad, Math.max(pad, belowBtn));
      } else {
        top = Math.max(pad, cRect.top - pRect.height - 10);
      }
    }

    const caretCenter = (bRect.left + bRect.width / 2) - left;
    const clampedCaret = Math.max(18, Math.min(pRect.width - 18, caretCenter));

    popEl.setAttribute("data-pos", pos);
    popEl.style.left = Math.round(left) + "px";
    popEl.style.top = Math.round(top) + "px";
    popEl.style.setProperty("--caret-x", Math.round(clampedCaret) + "px");
  }

  function buildPanelDom(info) {
    const closeBtn = h("button", {
      type: "button",
      class: "card-pop-x",
      "aria-label": _c("Kapat", "Close"),
      title: _c("Kapat (Esc)", "Close (Esc)"),
      onclick: (e) => { e.stopPropagation(); closePanel(); },
    }, "×");

    const head = h("div", { class: "card-pop-hd" },
      h("div", { class: "card-pop-meta" },
        h("span", { class: "card-pop-cat" }, info.cat),
        h("h4", {}, info.title)),
      closeBtn);

    const whatSec = h("div", { class: "card-pop-sec" },
      h("div", { class: "card-pop-lbl" }, _c("Ne iş yapar?", "What does it do?")),
      h("p", {}, info.what));

    const prosSec = h("div", { class: "card-pop-sec" },
      h("div", { class: "card-pop-lbl" }, _c("Avantajları", "Advantages")),
      h("ul", {}, ...(info.pros || []).map((p) => h("li", {}, p))));

    const tipSec = info.tip ? h("div", { class: "card-pop-tip" },
      h("b", {}, _c("İpucu: ", "Tip: ")),
      h("span", {}, info.tip)) : null;

    const guideBtn = info.guide ? h("button", { type: "button", class: "btn small primary card-pop-guide", onclick: () => { closePanel(); helpGo(info.guide); } },
      _c("Nasıl kullanılır? (Yardım)", "How to use (Help)")) : null;

    const el = h("aside", {
      class: "card-pop",
      role: "dialog",
      "aria-label": info.title,
      onclick: (e) => e.stopPropagation(),
    }, head, whatSec, prosSec, tipSec, guideBtn);

    return el;
  }

  function openPanel(cardEl, triggerEl) {
    const info = resolveCardInfo(cardEl);
    const app = cardEl.classList.contains("appc") ? (cardEl.querySelector(".svc-top b")?.textContent || "").trim().toLowerCase() : "";
    const svc = app || (cardEl.classList.contains("svc") ? cardEl.getAttribute("data-name") : "");
    info.guide = svc && typeof helpFor === "function" ? helpFor(svc) : null;
    if (info.guide && svcTip(info.guide)) info.tip = svcTip(info.guide) + " " + (isEn() ? "Step by step: the blue button below." : "Adım adım anlatım: aşağıdaki mavi düğme.");
    if (!cardEl.getAttribute("data-card-key")) cardEl.setAttribute("data-card-key", info.key);

    if (activeTrigger && activeTrigger !== triggerEl) activeTrigger.setAttribute("aria-expanded", "false");
    if (activeCard && activeCard !== cardEl) activeCard.classList.remove("card-info-on");
    if (popEl) popEl.remove();

    activeCard = cardEl;
    activeTrigger = triggerEl;
    activeKey = info.key;

    activeTrigger.setAttribute("aria-expanded", "true");
    activeCard.classList.add("card-info-on");

    popEl = buildPanelDom(info);
    document.body.append(popEl);
    positionPanel();
  }

  /* ---------- Kart Tetikleyici Yerlestirme ---------- */
  function createTrigger() {
    const icon = typeof iconSvg === "function"
      ? iconSvg("help", 14)
      : svgIcon("M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M9.6 9.4a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1.1 1-1.1 1.8 M12 17h.01");

    const btn = h("button", {
      type: "button",
      class: "card-q",
      draggable: "false",
      "aria-expanded": "false",
      "aria-label": _c("Kart hakkında bilgi", "Card information"),
      title: _c("Bu kart ne iş yapar? Avantajları ve ipuçları", "What this card does, advantages & tips"),
    }, icon);

    const stopOnly = (e) => e.stopPropagation();
    btn.addEventListener("mousedown", stopOnly);
    btn.addEventListener("pointerdown", stopOnly);
    btn.addEventListener("dragstart", (e) => { e.preventDefault(); e.stopPropagation(); });

    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const card = btn.closest(".card");
      if (!card) return;
      if (popEl && activeTrigger === btn) closePanel();
      else openPanel(card, btn);
    });

    return btn;
  }

  function decorateCard(cardEl) {
    if (!cardEl || cardEl.querySelector(":scope > .card-q, .sect-head > .card-q, .svc-top > .card-q, .row-gap > .card-q, .card-files-hd > .card-q")) return;

    const sectHead = cardEl.querySelector(":scope > .sect-head");
    const svcTop = cardEl.querySelector(":scope > .svc-top");
    const directRowHdr = cardEl.querySelector(":scope > .row-gap");
    const directH3 = cardEl.querySelector(":scope > h3");

    if (sectHead) {
      const btn = createTrigger();
      btn.classList.add("in-sect");
      sectHead.append(btn);
    } else if (svcTop) {
      const btn = createTrigger();
      btn.classList.add("in-svc");
      if (!svcTop.querySelector(".state")) btn.classList.add("push-r");
      svcTop.append(btn);
    } else if (cardEl.classList.contains("files")) {
      const label = cardEl.id === "fDrop"
        ? _c("Dosya tarayıcısı ve yükleme alanı", "File browser and drag-drop upload")
        : cardEl.closest("#srvBox")
          ? _c("Sunucu klasörleri (salt okunur)", "Server folders (read-only)")
          : _c("Sistem ve panel etkinlik kayıtları", "System & panel audit records");
      const btn = createTrigger();
      const bar = h("div", { class: "card-files-hd" }, h("span", {}, label), btn);
      cardEl.prepend(bar);
    } else if (directRowHdr && directRowHdr.querySelector(":scope > h3")) {
      const btn = createTrigger();
      btn.classList.add("in-row");
      directRowHdr.append(btn);
    } else {
      cardEl.classList.add("has-cardq");
      if (!directH3) cardEl.classList.add("has-cardq-nohdr");
      const btn = createTrigger();
      btn.classList.add("abs");
      cardEl.append(btn);
    }

    const hide = window.cardOrder && cardOrder.hideButton(cardEl);
    if (hide) { if (sectHead) cardEl.querySelector(".card-q").before(hide); else cardEl.append(hide); }

    const info = resolveCardInfo(cardEl);
    cardEl.setAttribute("data-card-key", info.key);

    /* Arka plan yenilemesinde acik panelin ayni kart uzerinde kalmasini sagla */
    if (popEl && activeKey && activeKey === info.key && (!activeCard || !activeCard.isConnected)) {
      const btn = cardEl.querySelector(".card-q");
      if (btn) openPanel(cardEl, btn);
    }
  }

  function decorateAll() {
    document.querySelectorAll("#app .card").forEach(decorateCard);
    if (popEl && activeCard && !activeCard.isConnected) {
      /* Yenileme sirasinda ayni key ile geri gelmediyse paneli kapat */
      setTimeout(() => {
        if (popEl && activeCard && !activeCard.isConnected) closePanel();
      }, 60);
    }
  }

  let rafPending = false;
  function scheduleDecorate() {
    if (rafPending) return;
    rafPending = true;
    requestAnimationFrame(() => {
      rafPending = false;
      decorateAll();
    });
  }

  function init() {
    decorateAll();
    const target = document.getElementById("app") || document.body;
    new MutationObserver(scheduleDecorate).observe(target, { childList: true, subtree: true });

    document.addEventListener("click", (e) => {
      if (!popEl) return;
      if (e.target.closest(".card-pop, .card-q")) return;
      closePanel();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && popEl) closePanel();
    });
    document.addEventListener("dragstart", closePanel);
    window.addEventListener("hashchange", closePanel);
    window.addEventListener("resize", () => { if (popEl) positionPanel(); });
    window.addEventListener("scroll", () => { if (popEl) positionPanel(); }, true);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
