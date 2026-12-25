"use strict";
/* Sayfa yardimi: her sayfanin basindaki "Bu sayfa nedir?" dugmesi ve Yardim > Basit sekmesindeki ayni icerik.
   Tek kaynak PAGE_HELP: modal'da da rehberde de ayni bloklar gosterilir. Metinler T(tr, en) ile iki dillidir.
   Metinde [[kimlik|yazi]] bir rehbere, [[#sayfa|yazi]] bir panel sayfasina tiklanabilir baglanti olur. */
const D = (items) => ({ t: "dl", items });

const PAGE_HELP = {
  overview: { guide: "k-genel", blocks: [
    P(T("Genel Bakış sunucunun şu anki sağlığını tek bakışta gösterir: işlemci (CPU), bellek (RAM), disk, sıcaklık ve ağ. Arabadaki gösterge paneli gibi düşünün; yakıta bakıp 'yola çıkabilir miyim?' diye anlarsınız.", "Overview shows the server's current health at a glance: processor (CPU), memory (RAM), disk, temperature and network. Think of a car dashboard: you look at the fuel to know if you can set off.")),
    HH(T("Bu sayfada neleri değiştirebilirsiniz?", "What can you change on this page?")),
    P(T("Bu sayfa yalnızca bakmak içindir; üzerindeki hiçbir şey sunucuyu değiştirmez. Değiştirebileceğiniz tek şey, ne zaman uyarı çıkacağıdır:", "This page is for looking only; nothing on it changes the server. The one thing you can change is when a warning appears:")),
    D([[T("Grafikler", "Charts"), T("Fareyle (telefonda parmakla) grafiğin üstüne gelince o andaki değeri görürsünüz. Son 1 saati gösterir.", "Hover (or touch) a chart to see the value at that moment. They show the last hour.")],
      [T("Uyarı kutuları", "Warning boxes"), T("Kırmızı/turuncu kutu bir şeyin yolunda gitmediğini söyler (disk dolu, servis kapalı...). Kutuya tıklayınca ilgili sayfaya gidersiniz.", "A red/orange box says something is wrong (disk full, a service down...). Click it to jump to the right page.")],
      [T("Uyarı eşikleri", "Warning limits"), T("Disk, sıcaklık ve bellek için 'ne zaman uyarsın?' sınırı [[#settings|Ayarlar sayfası]]nda. Sınırı düşürürseniz uyarı daha erken, yükseltirseniz daha geç çıkar.", "The 'when should it warn?' limits for disk, temperature and memory are on the [[#settings|Settings page]]. Lower a limit and warnings come earlier; raise it and they come later.")]]),
    N(T("Çubuk turuncu ya da kırmızıysa panik yapmayın: önce [[#system|Sistem sayfası]]ndan hangi uygulamanın çok kaynak kullandığına bakın.", "If a bar is orange or red do not panic: first check the [[#system|System page]] to see which app uses the most.")),
  ] },

  services: { guide: "k-servis", blocks: [
    P(T("Servisler sayfası, sunucuda çalışan her Docker uygulamasını (konteyneri) bir kart olarak gösterir. Buradan uygulamayı açar, kapatır, yeniden başlatır ve güncellersiniz. Kullanılmayan uygulamayı kapatmak belleği boşaltır.", "The Services page shows every Docker app (container) running on the server as a card. From here you open, stop, restart and update each app. Stopping an unused app frees memory.")),
    HH(T("Kartın üzerindeki düğmeler", "The buttons on a card")),
    D([[T("Aç", "Open"), T("Uygulamanın kendi web sayfasını yeni sekmede açar. Yalnızca çalışan ve adresi olan uygulamalarda görünür.", "Opens the app's own web page in a new tab. Shown only for running apps that have an address.")],
      [T("Başlat", "Start"), T("Kapalı uygulamayı çalıştırır. Verileriniz olduğu gibi durur.", "Starts a stopped app. Your data is untouched.")],
      [T("Durdur", "Stop"), T("Uygulamayı kapatır; veriler silinmez. Caddy ve AdGuard gibi kritik servisler için panel önce onay ister, çünkü kapanınca panele ya da internete erişim gidebilir.", "Shuts the app down; data is not deleted. For critical services such as Caddy and AdGuard the panel asks first, because stopping them can cut access to the panel or the internet.")],
      [T("Yeniden başlat", "Restart"), T("Kapatıp hemen açar. Takılan ya da yavaşlayan uygulamayı çoğu zaman düzeltir.", "Stops and starts it right away. Often fixes a stuck or slow app.")],
      [T("Ayarlar simgesi (dişli)", "Settings icon (gear)"), T("Diğer bütün işlemler bu pencerededir: Nasıl kullanılır?, İmajı güncelle, Detay / Ayar, Parola, Loglar, Güvenlik taraması, Kabuk, Varsayılana sıfırla ve Kaldır. Simgede sarı nokta varsa bakmanız gereken bir şey vardır (örn. yeni sürüm); kırmızı nokta kritik güncelleme (büyük sürüm ya da taramada çıkan kritik açık) demektir.", "All other actions are in this window: How to use, Update image, Details / Settings, Password, Logs, Security scan, Shell, Reset to default and Remove. A yellow dot on the icon means something needs your attention (e.g. a new version); a red dot means a critical update (major version, or a critical vulnerability found by the scan).")],
      [T("Loglar", "Logs"), T("Uygulamanın tuttuğu günlüğü canlı gösterir. Bir şey bozulunca nedenini burada ararsınız.", "Shows the app's diary live. When something breaks, look for the reason here.")],
      [T("İmajı güncelle", "Update image"), T("Uygulamanın en yeni sürümünü indirip yeniden başlatır (panel parolası ister, birkaç dakika sürebilir). Veriler korunur. Önce bir [[#backups|yedek]] almak iyi olur.", "Downloads the app's newest version and restarts it (asks for the panel password, may take minutes). Data is kept. Taking a [[#backups|backup]] first is a good idea.")],
      [T("Parola", "Password"), T("Uygulamanın giriş parolasını değiştirmeye yardım eder; bazı uygulamalarda doğrudan panelden, bazılarında hangi menüden değiştireceğinizi gösterir.", "Helps change the app's login password; for some apps directly from the panel, for others it shows which menu to use.")]]),
    HH(T("Kartları sıralamak", "Ordering the cards")),
    P(T("Bir kartı fareyle tutup başka bir kartın üzerine bırakın; sıra sunucuda saklanır ve her cihazda aynı görünür.", "Grab a card with the mouse and drop it on another card; the order is saved on the server and looks the same on every device.")),
    HH(T("Listede kaç servis çıkar?", "How many services are listed?")),
    P(T("Sunucuda bulunan bütün konteynerler listelenir; panelde bir üst sınır yoktur. Tanıdığımız uygulamalar kendi adı ve simgesiyle, tanımadıklarımız imaj adıyla görünür.", "Every container on the server is listed; the panel has no upper limit. Apps we know appear with their own name and icon, unknown ones with their image name.")),
    N(T("Sayfanın altındaki 'Docker disk kullanımı' kartı eski imaj ve önbellekleri temizlemenizi sağlar; 'Geri kazanılabilir' sütunu ne kadar yer açılacağını gösterir.", "The 'Docker disk usage' card at the bottom lets you clear old images and caches; the 'Reclaimable' column shows how much space you will get back.")),
  ] },

  monitors: { guide: "k-durum", blocks: [
    P(T("Çalışma Durumu bir 'bekçi'dir. Seçtiğiniz her hedefe (router, internet, bir uygulama...) her 30 saniyede bir 'orada mısın?' diye sorar, cevabı kaydeder. Cevap gelmeyen hedef kırmızı olur ve Genel Bakış'ta uyarı çıkar. Böylece bir şey bozulunca siz fark etmeden önce panel fark eder.", "Uptime is a 'watchman'. Every 30 seconds it asks each target you chose (the router, the internet, an app...) 'are you there?' and records the answer. A target that does not answer turns red and a warning appears on Overview. So when something breaks the panel notices before you do.")),
    HH(T("Karttaki bilgiler", "What a card shows")),
    D([[T("Yeşil/kırmızı noktalar", "Green/red dots"), T("Son kontrollerin geçmişi. Yeşil cevap geldi, kırmızı gelmedi demektir; sağdaki en yeni olandır.", "History of the latest checks. Green means it answered, red means it did not; the rightmost is the newest.")],
      [T("ms", "ms"), T("Son cevabın kaç milisaniyede geldiği. Küçük olan iyidir (router için 1-5 ms, internet için 10-40 ms normaldir).", "How many milliseconds the last answer took. Smaller is better (1-5 ms for the router, 10-40 ms for the internet is normal).")],
      [T("% erişilebilir", "% reachable"), T("Kayıtlı kontrollerin yüzde kaçında cevap geldi. %100 hiç kesinti olmadığı demektir.", "In what percent of recorded checks it answered. 100% means no outage at all.")],
      [T("ort.", "avg."), T("Ortalama cevap süresi. Birden artarsa ağda ya da uygulamada yavaşlama vardır.", "Average answer time. A sudden rise means a slowdown in the network or the app.")]]),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    D([[T("İzleme ekle (sağ üst)", "Add monitor (top right)"), T("Yeni hedef eklersiniz. Üç şey yazarsınız: Ad (kendiniz için bir etiket), Tür ve Hedef. Eklenince hemen kontrol edilmeye başlar.", "Add a new target. You enter three things: Name (a label for you), Type and Target. It is checked right after it is added.")],
      [T("Düzenle", "Edit"), T("Adı, türü ya da hedefi değiştirir. Geçmiş çubukları korunur.", "Changes the name, type or target. The history bars are kept.")],
      [T("Duraklat / Sürdür", "Pause / Resume"), T("Bakımda olan bir hedef için uyarı çıkmasın diye kontrolü geçici durdurur. Duraklatılan hedef gri görünür ve uyarı üretmez.", "Temporarily stops checking, so a target under maintenance does not raise warnings. A paused target looks grey and raises no warnings.")],
      [T("Sil", "Delete"), T("Hedefi ve geçmişini kaldırır. Kontrol aralığı (30 sn) sabittir, değiştirilemez.", "Removes the target and its history. The check interval (30 s) is fixed and cannot be changed.")]]),
    HH(T("Tür seçimi: hangisini kullanmalıyım?", "Which type should I pick?")),
    D([[T("HTTP/HTTPS adresi", "HTTP/HTTPS address"), T("Bir web sayfasını açmayı dener. Jellyfin, Vaultwarden gibi uygulamalar için en iyisidir. Örnek hedef: https://{ip}:18096", "Tries to open a web page. Best for apps like Jellyfin or Vaultwarden. Example target: https://{ip}:18096")],
      [T("Ping", "Ping"), T("'Orada mısın?' sinyali gönderir. Router ya da bir cihaz için uygundur. Örnek: 192.168.1.1", "Sends an 'are you there?' signal. Good for the router or a device. Example: 192.168.1.1")],
      [T("TCP port", "TCP port"), T("Belirli bir kapıyı (port) çalar; uygulama arayüzü olmayan servisler için. Örnek: {ip}:445 (dosya paylaşımı).", "Knocks on one specific door (port); for services without a web page. Example: {ip}:445 (file sharing).")],
      [T("DNS çözümleme", "DNS lookup"), T("Bir internet adının adresini bulabiliyor mu diye bakar. Örnek: example.com. Yanıt vermiyorsa internet var ama isim çözümü bozuk olabilir (AdGuard'ı kontrol edin).", "Checks whether it can find the address of an internet name. Example: example.com. If it fails the internet may be up but name lookup is broken (check AdGuard).")]]),
    N(T("İlk kurulumda router, internet ve DNS için hazır izlemeler gelir. Eklediğiniz bir izleme çok sık kırmızı oluyorsa hedefi yanlış yazmış olabilirsiniz; Düzenle ile kontrol edin. Bildirimleri telefonunuza almak için [[#settings|Ayarlar sayfası]]ndan bir bildirim kanalı seçin.", "On first setup, ready-made monitors for the router, internet and DNS are included. If one you added often turns red you may have mistyped the target; check it with Edit. To get alerts on your phone pick a notification channel on the [[#settings|Settings page]].")),
  ] },

  network: { guide: "k-ag", blocks: [
    P(T("Ağ sayfası sunucunun internete ve eve ne kadar iyi bağlandığını gösterir: router'a gecikme, paket kaybı, DNS hızı, Wi-Fi sinyali ve geçmiş kopmalar. 'İnternet yavaş' dediğinizde ilk bakacağınız yerdir.", "The Network page shows how well the server is connected to the internet and the home: delay to the router, packet loss, DNS speed, Wi-Fi signal and past drops. It is the first place to look when 'the internet is slow'.")),
    HH(T("Rakamlar ne demek?", "What do the numbers mean?")),
    D([[T("Gecikme", "Latency"), T("Router'a ulaşma süresi. 30 ms üstü turuncu olur; kablolu bağlantıda 1-2 ms, Wi-Fi'da 3-15 ms normaldir.", "Time to reach the router. Above 30 ms turns orange; 1-2 ms on a cable and 3-15 ms on Wi-Fi is normal.")],
      [T("Paket kaybı", "Packet loss"), T("Yolda kaybolan sinyal yüzdesi. %0 olmalı; sıfırdan büyükse kablo, Wi-Fi ya da router sorunludur.", "Percent of signals lost on the way. It should be 0%; above zero the cable, Wi-Fi or router has a problem.")],
      [T("DNS çözümleme", "DNS lookup"), T("İsim bulma hızı. 300 ms üstü yavaştır; AdGuard'ın üst sunucularını kontrol edin.", "Name lookup speed. Above 300 ms is slow; check AdGuard's upstream servers.")],
      [T("Sinyal (dBm)", "Signal (dBm)"), T("Eksi sayı ne kadar küçükse o kadar iyi: -50 çok iyi, -70'ten zayıfı sorunlu. Sunucuyu router'a yaklaştırın ya da kabloya geçin.", "The smaller the negative number the better: -50 is great, weaker than -70 is a problem. Move the server closer to the router or use a cable.")],
      [T("Beacon loss / kopma", "Beacon loss / drops"), T("Wi-Fi'ın son 7 günde kaç kez kesildiği. Sık oluyorsa router'da 5 GHz kanalını 36-48 arasına sabitleyin.", "How many times Wi-Fi dropped in the last 7 days. If often, fix the router's 5 GHz channel between 36 and 48.")]]),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    P(T("Bu sayfa da yalnızca okur; tek düğmesi 'Yenile'dir. Düzeltmeler router'da (kanal, DNS) ve sunucunun bağlantısında (kablo/Wi-Fi) yapılır. Evin dışından erişim için sayfadaki Tailscale kartına ve [[tailscale|Tailscale rehberi]]ne bakın.", "This page also only reads; its one button is 'Refresh'. Fixes are done on the router (channel, DNS) and on the server's connection (cable/Wi-Fi). For access from outside home see the Tailscale card here and the [[tailscale|Tailscale guide]].")),
  ] },

  system: { guide: "k-sistem", blocks: [
    P(T("Sistem sayfası sunucunun 'motor bölmesi'dir: sistem servisleri, güç/pil, açık portlar, en çok kaynak yiyen işlemler, diskler ve disk sağlığı. Docker uygulamaları için [[#services|Servisler sayfası]], burada ise Linux'un kendi servisleri vardır. Kartlar beş sekmededir: Sistem servisleri, Diskler, Güç, Günlükler, Portlar ve işlemler.", "The System page is the server's 'engine bay': system services, power/battery, open ports, the processes that use the most resources, disks and disk health. Docker apps are on the [[#services|Services page]]; Linux's own services are here. The cards are in five tabs: System services, Disks, Power, Logs, Ports and processes.")),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    D([[T("Sistem servisleri: Başlat / Durdur / Yeniden başlat", "System services: Start / Stop / Restart"), T("SSH, Docker, NextLoom, Uzak Masaüstü (xrdp), Cockpit ve ekran paylaşımı (x11vnc) servislerini yönetir. SSH, Docker ve panelin kendisi yalnızca yeniden başlatılabilir; çünkü durdurursanız panelden geri açamazdınız. Durdurma ve açılışı kapatma işlemleri panel parolası ister.", "Manages SSH, Docker, NextLoom, Remote Desktop (xrdp), Cockpit and screen sharing (x11vnc). SSH, Docker and the panel itself can only be restarted, because if stopped you could not start them again from the panel. Stopping and disabling ask for the panel password.")],
      [T("Açılışta başlat / başlatma", "Start at boot / do not"), T("Sunucu yeniden başlayınca o servisin kendiliğinden açılıp açılmayacağını seçer.", "Chooses whether that service starts by itself when the server reboots.")],
      [T("Günlük", "Journal"), T("Servisin son kayıtlarını gösterir; hata arıyorsanız buraya bakın.", "Shows the service's latest records; look here when hunting for errors.")],
      [T("En çok kaynak kullananlar", "Top resource users"), T("Belleği ya da işlemciyi en çok yiyen işlemler. Sunucu yavaşladığında suçluyu burada bulursunuz (yalnızca okunur).", "The processes eating the most memory or CPU. When the server slows down, find the culprit here (read-only).")],
      [T("Disk sağlığı (SMART)", "Disk health (SMART)"), T("Diskin kendi kendine yaptığı sağlık raporu. 'smartmontools' kurulu değilse bir düğme terminale kurulum komutunu yazar. 'FAILED' görürseniz yedek alıp diski değiştirin.", "The disk's own health report. If 'smartmontools' is missing a button types the install command into the terminal. If you see 'FAILED', back up and replace the disk.")]]),
    N(T("Bir sistem servisini durdurmadan önce [[#audit|Etkinlik sayfası]]nda işlemin kaydedileceğini bilin; geri almak için aynı yerden Başlat'a basarsınız.", "Before stopping a system service know that the action is recorded on the [[#audit|Activity page]]; to undo it press Start in the same place.")),
  ] },

  security: { guide: "k-guvenlik", blocks: [
    P(T("Güvenlik sayfası sunucunun kilitlerini kontrol listesi olarak gösterir: güvenlik duvarı, SSH ayarları, parolasız sudo, başarısız giriş denemeleri ve bekleyen güncellemeler. Yeşil iyi, turuncu dikkat, kırmızı sorun demektir.", "The Security page shows the server's locks as a checklist: firewall, SSH settings, passwordless sudo, failed login attempts and pending updates. Green is good, orange is attention, red is a problem.")),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    D([[T("Yeniden tara", "Rescan"), T("Kontrol listesini o anki durumla yeniler (güncelleme listesi birkaç saniye sürer).", "Refreshes the checklist with the current state (the update list takes a few seconds).")],
      [T("Güncellemeyi terminale yaz", "Type the update into the terminal"), T("Hazır güncelleme komutunu [[#terminal|Terminal sayfası]]na yazar; Enter'a siz basarsınız, böylece ne olacağını görürsünüz.", "Types the ready update command into the [[#terminal|Terminal page]]; you press Enter yourself, so you see what will happen.")],
      [T("Herkese açık kural uyarısı", "'Open to everyone' warning"), T("Turuncuysa bir güvenlik duvarı kuralı internetteki herkese açıktır. Kuralı yalnızca ev ağına çevirmek için terminalde 'sudo ufw' komutları kullanılır.", "If orange, a firewall rule is open to everyone on the internet. Narrowing it to the home network is done with 'sudo ufw' commands in the terminal.")],
      [T("SSH parola girişi", "SSH password login"), T("Açıksa biri parolayı tahmin etmeyi deneyebilir. Anahtarla girişin çalıştığından emin olduktan sonra kapatmanız önerilir ([[guvenlik|Güvenlik önerileri]]).", "If on, someone could try to guess the password. Turn it off only after key login works ([[guvenlik|Security tips]]).")]]),
    P(T("Sayfadaki 'Açık oturumlar' sunucuya SSH ya da ekrandan şu an kimlerin girdiğini gösterir; tanımadığınız biri varsa hemen parolaları değiştirin. Panele girenler ise [[#settings|Ayarlar sayfası]]nın Oturumlar kartındadır.", "'Open sessions' on this page shows who is currently on the server via SSH or the screen; if you see someone unknown change the passwords immediately. People logged in to the panel are in the Sessions card on the [[#settings|Settings page]].")),
  ] },

  audit: { guide: "k-etkinlik", blocks: [
    P(T("Etkinlik sayfası panelin 'defteri'dir: kim, ne zaman, hangi IP'den, ne yaptı? Giriş denemeleri, servis başlatma/durdurma, parola değişikliği, yedek indirme gibi her önemli işlem buraya yazılır. Parola ve hassas veriler asla yazılmaz.", "The Activity page is the panel's 'ledger': who did what, when and from which IP? Logins, service start/stop, password changes, backup downloads and every important action are written here. Passwords and sensitive data are never written.")),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    P(T("Hiçbir şeyi; panelden kayıt silinemez ya da düzenlenemez, bu yüzden güvenilirdir. Dosya büyüyünce eski kayıtlar otomatik arşivlenir.", "Nothing; records cannot be deleted or edited from the panel, which is why they can be trusted. When the file grows old records are archived automatically.")),
    D([[T("Ne için bakmalı?", "What to look for"), T("Tanımadığınız bir IP'den giriş ya da art arda başarısız denemeler varsa [[#settings|Ayarlar sayfası]]ndan diğer oturumları kapatıp panel parolasını değiştirin.", "If there is a login from an unknown IP or many failed attempts in a row, close the other sessions on the [[#settings|Settings page]] and change the panel password.")],
      [T("Otomatik yeniden başlatma", "Automatic restart"), T("Sunucu gece kendiliğinden yeniden başladıysa nedeni ve kararı buradan okursunuz.", "If the server restarted itself at night you can read the reason and decision here.")]]),
  ] },

  servers: { guide: "k-sunucular", blocks: [
    P(T("Birden fazla sunucunuz varsa (ev, ofis, yedek...) her birinin NextLoom panelini buraya ekleyip tek yerden ayakta olup olmadıklarını görürsünüz. Sunucu başına kart çıkar ve 'Paneli aç' ile o panele geçersiniz.", "If you have several servers (home, office, backup...) add each one's NextLoom panel here and see from one place whether they are up. Each server gets a card and 'Open panel' takes you to that panel.")),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    D([[T("Sunucu ekle", "Add server"), T("Ad ve adres yazarsınız (örn. https://192.168.1.60:18000). En çok 20 sunucu eklenebilir; aynı adres iki kez eklenemez.", "Enter a name and address (e.g. https://192.168.1.60:18000). Up to 20 servers can be added; the same address cannot be added twice.")],
      [T("Paneli aç", "Open panel"), T("O sunucunun panelini yeni sekmede açar; giriş yapmanız gerekir.", "Opens that server's panel in a new tab; you must log in.")],
      [T("Sil", "Remove"), T("Yalnızca bu listeden kaldırır; sunucuya hiçbir şey olmaz.", "Only removes it from this list; nothing happens to the server.")]]),
    N(T("Yeni bir sunucuya panel kurmak için [[baska-sunucu|Başka bir sunucuya kurulum]] rehberine bakın.", "To install the panel on a new server see the [[baska-sunucu|Install on another server]] guide.")),
  ] },

  apps: { guide: "k-uygulama", blocks: [
    P(T("Uygulamalar sayfası hazır uygulamaların bir mağazasıdır: not defteri, fotoğraf yedekleme, müzik, bütçe takibi ve daha fazlası. Kur'a basarsınız; panel imajı indirir, HTTPS adresini hazırlar ve güvenlik duvarını ayarlar.", "The Apps page is a store of ready-made apps: notes, photo backup, music, budgeting and more. You press Install; the panel downloads the image, prepares the HTTPS address and sets the firewall.")),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    D([[T("Kur", "Install"), T("Panel parolanızı ister. Sırasıyla imajı indirir, kapsayıcıyı başlatır, Caddy'ye adres ekler (Caddy birkaç saniye yeniden başlar). Bitince kartta 'Aç' ve adres çıkar.", "Asks for your panel password. Downloads the image, starts the container, adds an address to Caddy (Caddy restarts for a few seconds). When done the card shows 'Open' and the address.")],
      [T("Kaldır", "Remove"), T("Uygulamayı siler. 'Verileri de sil' kutusunu işaretlemezseniz notlarınız/ayarlarınız diskte kalır ve yeniden kurunca geri gelir. Fotoğraf kitaplığı (Immich) bu kutu işaretli olsa bile silinmez.", "Removes the app. If you do not tick 'delete data too' your notes/settings stay on disk and come back when you reinstall. The photo library (Immich) is never deleted, even when ticked.")],
      [T("Arama ve kategori", "Search and category"), T("Çok uygulama arasından ada ya da türe göre süzer.", "Filters many apps by name or kind.")],
      [T("Bellek (RAM) rakamı", "Memory (RAM) figure"), T("Uygulamanın tahmini bellek ihtiyacı. 'Boş belleğe göre ağır' yazıyorsa önce başka bir servisi durdurun ([[#services|Servisler sayfası]]).", "The app's estimated memory need. If it says 'heavy for free memory' stop another service first ([[#services|Services page]]).")]]),
    W(T("Aynı anda çok uygulama kurmayın: birini kurun, çalıştığını görün, sonra sıradakine geçin.", "Do not install many apps at once: install one, see it work, then go to the next.")),
  ] },

  updates: { guide: "k-guncelleme", blocks: [
    P(T("Güncellemeler sayfası Ubuntu/Debian'ın bekleyen yazılım yamalarını listeler. 'Güvenlik' etiketli paketler açıkları kapatır, bu yüzden önceliklidir. Telefonunuzun güncellemeleri gibi düşünün; ayda bir yapmak yeterlidir.", "The Updates page lists the pending software patches of Ubuntu/Debian. Packages tagged 'security' close vulnerabilities and are a priority. Think of your phone's updates; once a month is enough.")),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    D([[T("Yeniden denetle", "Check again"), T("Güncelleme listesini internetten yeniler (hiçbir şey kurmaz).", "Refreshes the update list from the internet (installs nothing).")],
      [T("Tümünü güncelle", "Update all"), T("Panel parolanızı ister ve bekleyen her paketi kurar. Arka planda çalışır, sayfayı kapatabilirsiniz; ilerlemeyi 'Son işlem günlüğü'nde izlersiniz.", "Asks for your panel password and installs every pending package. Runs in the background, you can close the page; follow progress in 'Last operation log'.")],
      [T("Yeniden başlatma gerekli", "Reboot required"), T("Sarı kutu çıkarsa çekirdek güncellenmiştir; sunucuyu uygun bir anda [[#settings|Ayarlar sayfası]]ndaki Güç kartından yeniden başlatın.", "If the yellow box appears the kernel was updated; restart the server at a good moment from the Power card on the [[#settings|Settings page]].")]]),
    N(T("Güncellemeden önce [[#backups|Yedekler sayfası]]ndan bir yedek almak güvenlidir.", "Taking a backup on the [[#backups|Backups page]] before updating is safer.")),
  ] },

  terminal: { guide: "k-terminal", blocks: [
    P(T("Terminal, sunucuya yazı ile komut verdiğiniz siyah ekrandır (tarayıcıda SSH gibi). Dosya silmek, güncelleme yapmak, bir komutu denemek için kullanılır. Bilmediğiniz komutu çalıştırmayın: terminal, sunucuda tam yetkiyle çalışır.", "The terminal is the black screen where you give the server written commands (like SSH in the browser). It is used to delete files, update or try a command. Do not run commands you do not know: the terminal works with full authority on the server.")),
    HH(T("Neleri değiştirebilirsiniz? (üstteki araç çubuğu)", "What can you change? (the toolbar at the top)")),
    D([[T("Kopyala / Yapıştır", "Copy / Paste"), T("Fareyle seçtiğiniz yazıyı panoya alır ya da panodakini terminale yazar (Ctrl+Shift+C / Ctrl+Shift+V). 'Seçince kopyala' açıksa seçmek yeterlidir.", "Copies the text you selected or pastes the clipboard (Ctrl+Shift+C / Ctrl+Shift+V). With 'Copy on select' on, selecting is enough.")],
      [T("Çıktıyı kopyala / indir", "Copy / download output"), T("Ekrandaki tüm yazıyı panoya alır ya da .txt dosyası olarak indirir; bir hatayı birine göstermek için kullanışlıdır.", "Copies all text on screen or downloads it as a .txt file; handy to show an error to someone.")],
      [T("A- / A+", "A- / A+"), T("Yazıyı küçültür ya da büyütür.", "Makes the text smaller or bigger.")],
      [T("Renk şeması, imleç, yazı tipi", "Colour scheme, cursor, font"), T("Yalnızca görünüşü değiştirir; bu tarayıcıda hatırlanır.", "Changes only the look; remembered in this browser.")],
      [T("Yeniden bağlan", "Reconnect"), T("Bağlantı koptuysa yeni bir terminal oturumu açar. Çalışan komutlar kapanır.", "Opens a new terminal session if the connection dropped. Running commands are closed.")]]),
    N(T("Telefonda ekranın altındaki özel tuşlar (Ctrl, Tab, oklar) klavyede olmayan tuşları sağlar.", "On a phone, the special keys at the bottom (Ctrl, Tab, arrows) give you keys the keyboard lacks.")),
  ] },

  screen: { guide: "k-ekran", blocks: [
    P(T("Uzak Ekran, sunucuya bağlı monitörde ne görünüyorsa onu tarayıcınızda gösterir; fare ve klavyeyle kullanabilirsiniz. Masaüstü gerektiren programları (tarayıcı, ayarlar penceresi) buradan açarsınız.", "Remote Screen shows in your browser whatever appears on the monitor attached to the server; you can use it with mouse and keyboard. Programs that need a desktop (a browser, a settings window) are used from here.")),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    D([[T("Kaynak listesi", "Source list"), T("'Monitör' sunucunun fiziksel ekranını, 'RDP oturumu' ise bilgisayarınızdan Uzak Masaüstü ile açtığınız sanal ekranı gösterir.", "'Monitor' shows the server's physical screen; 'RDP session' shows the virtual screen you opened with Remote Desktop from your computer.")],
      [T("Bağlan / Tam ekran", "Connect / Full screen"), T("Bağlantıyı başlatır; tam ekran büyütür (Esc ile çıkarsınız).", "Starts the connection; full screen enlarges it (Esc to leave).")],
      [T("Kurulum / onarım", "Setup / repair"), T("Ekran paylaşımını (x11vnc) kurar, VNC parolasını belirler ve istenirse otomatik girişi açar. Ekran açılmıyorsa ilk bakacağınız yer.", "Installs screen sharing (x11vnc), sets the VNC password and, if wanted, auto-login. The first place to look if the screen will not open.")],
      [T("Servisi yeniden başlat / Otomatik girişi aç-kapat", "Restart service / Auto-login on-off"), T("Takılan paylaşımı düzeltir. Otomatik giriş açıksa sunucuya fiziksel erişimi olan herkes masaüstünü parolasız görür.", "Fixes a stuck share. With auto-login on, anyone with physical access sees the desktop without a password.")]]),
    N(T("Durum kutuları (Servis çalışıyor, Port hazır, Monitörde oturum açık) hepsi yeşilse ekran açılır. Kırmızı olanın yanındaki ipucunu okuyun. Ayrıntı: [[uzak-ekran|Uzak ekran kurulumu]].", "If the status pills (Service running, Port ready, Session open on monitor) are all green the screen opens. Read the hint next to a red one. Details: [[uzak-ekran|Remote screen setup]].")),
  ] },

  files: { guide: "k-terminal", blocks: [
    P(T("Dosyalar, sunucudaki 'downloads' klasörünü tarayıcıdan yönetmenizi sağlar: bilgisayarınızdan dosya yüklemek, indirmek, klasör açmak, ad değiştirmek ya da silmek. Windows'taki bir klasör gibi çalışır. Aynı klasör Windows'ta ağ sürücüsü olarak da bağlanabilir ([[samba|Ağ sürücüsü]]).", "Files lets you manage the server's 'downloads' folder from the browser: upload from your computer, download, create folders, rename or delete. It works like a Windows folder. The same folder can also be mounted in Windows as a network drive ([[samba|Network drive]]).")),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    D([[T("Yükle", "Upload"), T("Bir ya da birkaç dosya seçersiniz; ya da dosyaları sayfaya sürükleyip bırakırsınız. Büyük dosyalarda ilerleme yazısı görünür.", "Pick one or more files, or drag and drop them onto the page. A progress text appears for big files.")],
      [T("Yeni klasör", "New folder"), T("Bulunduğunuz yere klasör açar.", "Creates a folder where you are.")],
      [T("Sürükle-bırak", "Drag and drop"), T("Bir dosyayı ya da klasörü fareyle başka bir klasörün, yol çubuğundaki bir adın veya bir disk kutusunun üzerine bırakınca taşınır; Ctrl basılıysa kopyalanır. Bilgisayarınızdan dosya ve klasör sürükleyip sayfaya bırakmak yükler ('Klasör yükle' düğmesi de var).", "Drop a file or folder onto another folder, a name in the path bar or a disk box to move it; hold Ctrl to copy. Dragging files and folders from your computer onto the page uploads them (there is also an 'Upload folder' button).")],
      [T("Görünüm ve sıralama", "View and sorting"), T("Liste, sıkı liste ve ızgara görünümü; ada, boyuta, tarihe ve türe göre sıralama; tür süzgeci ve gizli dosya anahtarı. Seçiminiz bu tarayıcıda hatırlanır.", "List, compact and grid views; sorting by name, size, date and type; a type filter and a hidden-files switch. Your choice is remembered in this browser.")],
      [T("Seçim ve kısayollar", "Selection and shortcuts"), T("Shift ile aralık, Ctrl ile tek tek seçin; sağ tık menüsü açılır. Ctrl+A tümünü seçer, Esc seçimi kaldırır, Delete siler, F2 adı değiştirir, Enter açar, Backspace üst klasöre çıkar.", "Shift selects a range, Ctrl picks single items; right-click opens a menu. Ctrl+A selects all, Esc clears, Delete deletes, F2 renames, Enter opens, Backspace goes up a folder.")],
      [T("Adını değiştir", "Rename"), T("Dosya ya da klasörün adını değiştirir; içerik aynı kalır.", "Changes the name of a file or folder; the content stays.")],
      [T("Sil", "Delete"), T("Kalıcı siler: çöp kutusu yoktur, geri alınamaz. Klasörde içindeki her şey de silinir; panel önce sorar.", "Deletes for good: there is no recycle bin, it cannot be undone. A folder takes everything inside with it; the panel asks first.")],
      [T("Yol çubuğu", "Path bar"), T("Üstteki klasör adlarına tıklayarak bir üst klasöre dönersiniz.", "Click the folder names at the top to go back up.")]]),
    N(T("Disk dolarsa en büyük tüketiciler bu klasör ve Docker imajlarıdır; eski dosyaları buradan silin.", "If the disk fills up the biggest users are this folder and Docker images; delete old files from here.")),
  ] },

  backups: { guide: "k-yedek", blocks: [
    P(T("Yedekler sayfası kritik ayarları ve verileri (parola kasası, AdGuard, Caddy sertifikaları, Samba, Uygulamalar sayfasından kurduğunuz uygulamaların verileri...) tek bir sıkıştırılmış dosyada saklar. Bir şey bozulursa ya da yanlışlıkla silerseniz bu dosyadan geri dönersiniz. Fotoğraf çekip albüme koymak gibi: çekmediyseniz geri getiremezsiniz. Kartlar dört sekmededir: Yedekler, Harici kopyalar, Geri yükleme, Neler yedekleniyor?", "The Backups page keeps the critical settings and data (password vault, AdGuard, Caddy certificates, Samba, the data of apps installed from the Apps page...) in one compressed file. If something breaks or is deleted by mistake you go back from this file. Like taking a photo for an album: if you did not take it you cannot bring it back.")),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    D([[T("Şimdi yedekle", "Back up now"), T("Hemen bir yedek alır (düşük öncelikle, sunucuyu yavaşlatmadan). Bitince listede görünür.", "Takes a backup right now (at low priority, without slowing the server). It shows in the list when done.")],
      [T("Otomatik yedekle + saat", "Automatic backup + hour"), T("Açıksa her gece seçtiğiniz saatte kendiliğinden yedek alınır. Sunucunun en boş olduğu saati seçin (örn. 03:00).", "If on, a backup is taken by itself every night at the hour you pick. Choose the quietest hour (e.g. 03:00).")],
      [T("Saklanacak yedek sayısı", "Number of backups to keep"), T("3, 7, 14 ya da 30. Sayı dolunca en eski silinir. Çok yedek disk yer; 7 çoğu ev için yeterlidir.", "3, 7, 14 or 30. When the number is reached the oldest is deleted. Many backups use disk; 7 is enough for most homes.")],
      [T("İndir", "Download"), T("Yedeği bilgisayarınıza indirir (panel parolası ister). Yedek sunucu diskindedir; sunucu bozulursa o da gider, bu yüzden önemli yedekleri mutlaka indirip başka yerde saklayın.", "Downloads the backup to your computer (asks for the panel password). The backup lives on the server's disk; if the server breaks it goes too, so always download important ones and keep them elsewhere.")],
      [T("Sil", "Delete"), T("O yedeği kalıcı siler.", "Deletes that backup for good.")]]),
    W(T("Yedek parola kasanızı ve sertifika anahtarlarınızı içerir. İndirdiğiniz dosyayı herkese açık bir yere koymayın. Geri yükleme düğmeleri yedek listesindedir; panel açılmıyorsa terminalden yapılır: [[yedekleme|Yedekleme ve geri yükleme]].", "The backup contains your password vault and certificate keys. Never put the downloaded file somewhere public. The restore buttons are in the backup list; if the panel does not open, restore from the terminal: [[yedekleme|Backup and restore]].")),
  ] },

  settings: { guide: "k-parola", blocks: [
    P(T("Ayarlar, panelin kendisini ve sunucunun güvenliğini ayarladığınız yerdir: parolalar, oturumlar, görünüm, güç, otomatik yeniden başlatma ve uyarı/bildirim ayarları. Üstte beş sekme vardır: Genel, Hesap ve güvenlik, Bildirimler, Güç ve bakım, Bağlantılar. Sekmeye basınca o konunun kartları altta açılır; varsa şu anki durum kart başlığının yanında yazar. Önemli değişiklikler için panel parolanız sorulur.", "Settings is where you adjust the panel itself and the server's security: passwords, sessions, appearance, power, automatic restart and alert/notification settings. There are five tabs at the top: General, Account and security, Notifications, Power and upkeep, Connections. Pick a tab to see its cards below; the current state, if any, is next to the card title. Your panel password is asked for important changes.")),
    HH(T("Neleri değiştirebilirsiniz?", "What can you change?")),
    D([[T("Panel parolası", "Panel password"), T("Panele girişte kullandığınız parola (en az 10 karakter). Değişince diğer tüm cihazların oturumu kapanır.", "The password you use to log in to the panel (at least 10 characters). When it changes every other device is logged out.")],
      [T("Sunucu parolası", "Server password"), T("SSH, Uzak Masaüstü ve Cockpit girişi içindir. Panel parolasından farklı olsun. Kullanıcı adı panelden değişmez ([[hesap|Hesap yönetimi]]).", "For SSH, Remote Desktop and Cockpit login. Keep it different from the panel password. The username cannot be changed here ([[hesap|Account management]]).")],
      [T("Oturumlar", "Sessions"), T("Panele girmiş cihazlar (örn. iPhone · Safari), IP ve son işlem zamanı. Tanımadığınızı 'Kapat' ile düşürün; 'Diğer oturumları kapat' bu cihaz dışında hepsini kapatır. Oturum 12 saat sonra kendiliğinden biter.", "Devices logged in to the panel (e.g. iPhone · Safari), IP and last activity. Drop an unknown one with 'Close'; 'Close other sessions' closes all but this device. A session ends by itself after 12 hours.")],
      [T("Cihaza sertifika kur", "Install certificate on a device"), T("Telefonda 'bağlantı gizli değil' uyarısını kalıcı kaldırır ([[sertifika|Sertifika güveni]]).", "Permanently removes the 'connection is not private' warning on a phone ([[sertifika|Certificate trust]]).")],
      [T("Görünüm ve dil", "Appearance and language"), T("Stil, tema (açık/koyu), vurgu rengi, yoğunluk, animasyon, açılış sayfası ve dil. Yalnızca bu tarayıcıda saklanır; başka cihazı etkilemez.", "Style, theme (light/dark), accent colour, density, animation, start page and language. Stored only in this browser; it does not affect other devices.")],
      [T("Güç", "Power"), T("Sunucuyu hemen kapatır/yeniden başlatır ya da 'X dakika sonra' için zamanlar. Kapatırsanız Wake-on-LAN ile açabilirsiniz; uzaktaysanız kapatmayın.", "Shuts down/restarts the server now or schedules it 'in X minutes'. After a shutdown you can wake it with Wake-on-LAN; do not shut down if you are away.")],
      [T("Otomatik yeniden başlatma", "Automatic restart"), T("Seçtiğiniz gün ve saatte, sunucu kullanımda değilse yeniden başlatır. Terminal, SSH, dosya aktarımı ya da yedek varsa bekler. Disk şifrelemesi (LUKS) kullanıyorsanız açmayın.", "On the days and time you pick, restarts the server if it is idle. Waits if a terminal, SSH, file transfer or backup is active. Do not enable it if you use disk encryption (LUKS).")],
      [T("Bildirimler", "Notifications"), T("Disk, sıcaklık, bellek ve Kara Kutu eşiklerini; ntfy, Telegram (iki yönlü bot komutlarıyla) veya webhook kanalını, sessiz saatleri, yeni IP giriş bildirimini ve haftalık özeti ayarlarsınız. 'Test gönder' deneme bildirimi yollar. Adım adım kurulum için [[bildirimler|Bildirim kurulum rehberi]]ne bakın.", "Configure disk, temperature, memory, and Black Box thresholds; ntfy, Telegram (with two-way bot commands), or webhook delivery; quiet hours; new-IP login alerts; and weekly summaries. 'Send test' verifies delivery. See the [[bildirimler|Notification setup guide]] for step-by-step instructions.")]]),
  ] },
};

/* ---------- ayrintili soru-cevaplar (help6.js) sayfa yardimlarina eklenir ---------- */
for (const page of Object.keys(PAGE_HELP)) {
  const basic = typeof PAGE_BASIC !== "undefined" ? PAGE_BASIC[page] : null, qa = typeof PAGE_QA !== "undefined" ? PAGE_QA[page] : null;
  if (basic) PAGE_HELP[page].blocks.push(HH(T("Temel sorular: ne işe yarar, nasıl kullanılır?", "Basic questions: what is it for, how do I use it?")), QA(basic));
  if (qa) PAGE_HELP[page].blocks.push(HH(T("Ayrıntılı sorular", "Detailed questions")), QA(qa));
}

/* ---------- rehberlere ekle ---------- */
const PH_TITLE = () => T("Bu sayfada neleri değiştirebilirsiniz?", "What can you change on this page?");
function pageHelpBlocks(id) { return (PAGE_HELP[id] || {}).blocks || []; }
{
  // Etkinlik icin ayri bir basit rehber (mevcut rehberlerde yok)
  const at = Math.max(0, GUIDES.findIndex((g) => g.id === "k-guvenlik") + 1);
  GUIDES.splice(at, 0, { id: "k-etkinlik", group: "easy", title: T("Etkinlik (kayıt defteri)", "Activity (the ledger)"), tags: "etkinlik kayıt defteri audit günlük kim ne yaptı activity log ledger", blocks: [] });
  const seen = new Set();
  for (const [page, ph] of Object.entries(PAGE_HELP)) {
    const g = GUIDES.find((x) => x.id === ph.guide); if (!g) continue;
    // ayni rehbere ikinci sayfa (terminal + dosyalar) eklenirken ayirici baslik konur
    const label = (PAGE_NAMES.find((p) => p[0] === page) || [])[LANG === "en" ? 2 : 1];
    g.blocks.push(...(seen.has(g.id) ? [HH(label)] : []), ...ph.blocks);
    seen.add(g.id);
  }
}

/* ---------- "Bu sayfa nedir?" dugmesi ---------- */
function pageHelpOpen(id) {
  const ph = PAGE_HELP[id]; if (!ph) return;
  const label = (PAGE_NAMES.find((p) => p[0] === id) || [])[LANG === "en" ? 2 : 1] || id;
  const body = h("div", { class: "doc pagehelp", onclick: (e) => { if (e.target.closest("a.xref")) $("#dlg").close("x"); } }, ...ph.blocks.map(renderBlock));
  modal(label, body, [{ label: T("Kapat", "Close"), value: "x" }, { label: T("Yardım menüsünde aç", "Open in Help"), value: "open", kind: "primary" }]).then((v) => {
    if (v === "open") { helpTab = "easy"; helpHist.length = 0; helpCur = ph.guide; location.hash = "#help"; }
  });
}
for (const id of Object.keys(PAGE_HELP)) {
  const head = document.querySelector(`#v-${id} .head`); if (!head) continue;
  head.append(h("button", { class: "btn ghost small help-q", type: "button", title: T("Bu sayfa ne işe yarar, neleri değiştirebilirim?", "What is this page for and what can I change?"), onclick: () => pageHelpOpen(id) },
    iconSvg("help", 16), h("span", {}, T("Bu sayfa nedir?", "About this page"))));
}
