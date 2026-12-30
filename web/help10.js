"use strict";
/* Servis kullanim rehberleri ("kurdum, simdi nasil kullanacagim"). Servis kartindaki "Nasil kullanilir?" buraya gelir.
   {ip} sunucunun adresi, {stremio} Stremio'nun sertifikali adi (yoksa {ip}). Turkce/Ingilizce yan yana: T(tr, en). */
const SVC_HELP_ID = { adguardhome: "adguard", "stremio-server": "stremio", samba: "samba", tailscale: "tailscale", caddy: "sertifika", jellyfin: "jellyfin", qbittorrent: "qbittorrent",
  syncthing: "syncthing", vaultwarden: "vaultwarden", portainer: "portainer", "uptime-kuma": "uptime-kuma", "open-webui": "open-webui", immich: "immich", gitea: "gitea", chartfools: "chartfools", stashnode: "stashnode", "paperless-ngx": "paperless" };
/* Kartin bilgi penceresindeki "Ipucu": tek cumlede nasil kullanilir. */
const SVC_TIP = {
  adguard: ["Modemde ya da cihazda DNS adresi olarak {ip} yazın; kurmak tek başına yetmez.", "Set {ip} as the DNS server on your router or device; installing alone is not enough."],
  stremio: ["Tarayıcıda 'Aç', sonra Settings > Streaming > Add URL ile https://{stremio}:12470 ekleyip seçin.", "Press 'Open', then Settings > Streaming > Add URL: https://{stremio}:12470 and select it."],
  samba: ["Bilgisayarda sürücü olarak bağlayın: karttaki 'Windows'a bağla'.", "Map it as a drive on your PC: 'Connect from Windows' on the card."],
  tailscale: ["Başlatın, giriş bağlantısını onaylayın, sunucu adresini duyurun, telefona Tailscale kurun.", "Start it, approve the sign-in link, advertise the server address, install Tailscale on your phone."],
  sertifika: ["Elle kullanılmaz; yalnızca cihazlarınıza sertifikayı kurun.", "Nothing to operate; just install the certificate on your devices."],
  jellyfin: ["'Aç' ile hesap oluşturun, kütüphane olarak /data/media altını ekleyin.", "Press 'Open', create the account, add a library under /data/media."],
  qbittorrent: ["'Aç' ile girin (ilk parola 'Loglar'da), bağlantı ya da torrent ekleyin.", "Press 'Open' (first password is in 'Logs'), add a link or torrent."],
  syncthing: ["'Aç' ile parola koyun, telefona Syncthing kurup cihaz kimliğini ekleyin.", "Press 'Open', set a password, install Syncthing on your phone and add its ID."],
  vaultwarden: ["Bitwarden uygulamasında 'Kendi barındırdığım' sunucu olarak https://{ip}:{port:vaultwarden|18086} yazın.", "In the Bitwarden app choose self-hosted and enter https://{ip}:{port:vaultwarden|18086}."],
  portainer: ["'Aç' ile hemen yönetici hesabı oluşturun; günlük iş için gerekmez.", "Press 'Open' and create the admin right away; not needed for daily use."],
  "uptime-kuma": ["'Aç' ile hesap oluşturup 'Yeni izleyici ekle' deyin.", "Press 'Open', create an account and add a monitor."],
  "open-webui": ["'Aç' ile hesap oluşturun, Bağlantılar'dan bir model ekleyin.", "Press 'Open', create an account and add a model connection."],
  immich: ["'Aç' ile hesap oluşturun, telefona Immich kurup otomatik yedeklemeyi açın.", "Press 'Open', create the account, install Immich on your phone and enable backup."],
  paperless: ["'Aç' ile yönetici hesabını oluşturup belge yükleyin ya da 'paperless-inbox' klasörüne bırakın.", "Press 'Open', create the admin, then upload documents or drop them into 'paperless-inbox'."],
  gitea: ["'Aç' ile hesap oluşturup yeni depo açın.", "Press 'Open', register and create a repository."],
  chartfools: ["'Aç' ile açın, yatırımlarınızı girin; parola sormaz, yalnız ev ağında kullanın.", "Press 'Open' and enter your holdings; it has no password, use it on your home network only."],
  stashnode: ["iPhone Kestirmeler'e uygulamanın adresini yazın; inenler 'StashNode' klasöründe.", "Put the app address into an iPhone Shortcut; downloads go to the 'StashNode' folder."],
};
const svcTip = (id) => (SVC_TIP[id] ? fillTok(T(...SVC_TIP[id])) : "");
function helpFor(name) {
  const id = SVC_HELP_ID[typeof svcKey === "function" ? svcKey(name) : name];
  return id && GUIDES.some((g) => g.id === id) ? id : null;
}

(() => {
  const open = (port) => T(`Adres: https://{ip}:${port} (Servisler sayfasında karttaki 'Aç' düğmesi de buraya götürür). Sertifika uyarısı için Sertifika rehberine bakın.`,
    `Address: https://{ip}:${port} (the 'Open' button on the service card goes here too). For the certificate warning see the Certificate trust guide.`);
  const add = (id, title, tags, blocks) => {
    const g = { id, group: "easy", title, tags, blocks };
    const i = GUIDES.findIndex((x) => x.id === id);
    if (i < 0) GUIDES.push(g); else GUIDES[i] = g;
  };

  add("adguard", T("AdGuard Home: kullanım ve cihazları bağlama", "AdGuard Home: using it and connecting devices"), "adguard dns reklam engelleme router modem telefon bilgisayar tv", [
    P(T("AdGuard Home evdeki cihazlar için bir DNS sunucusudur: cihaz bir site adresini ona sorar, reklam ve takip adresleri cevapsız bırakılır. Kurmak tek başına yetmez; cihazların DNS ayarında sunucunun adresini ({ip}) göstermeniz gerekir.",
      "AdGuard Home is a DNS server for your home: devices ask it for site addresses and it refuses ad and tracker domains. Installing it is not enough; devices must use the server's address ({ip}) as their DNS.")),
    IMG("dns", T("Cihazlar DNS sorgusunu AdGuard'a sorar; temiz olanlar şifreli DNS ile çözülür.", "Devices ask AdGuard; clean domains are resolved over encrypted DNS.")),
    HH(T("1. Yönetim sayfası", "1. Admin page")),
    P(open("{port:adguardhome|18080}")),
    P(T("AdGuard'ın kendi kullanıcı adı ve parolası vardır (kurarken ya da sıfırlarken belirlediğiniz).", "AdGuard has its own username and password (chosen when it was installed or reset).")),
    HH(T("2. Bütün ev ağı için: modemde ayarlayın (en kolayı)", "2. For the whole home: set it in the router (easiest)")),
    S([T("Tarayıcıda modemin sayfasını açın (çoğunlukla http://192.168.1.1) ve modem parolasıyla girin.", "Open your router's page (often http://192.168.1.1) and sign in."),
      T("Yerel ağ (LAN) altındaki DHCP ayarını bulun.", "Find the DHCP setting under LAN."),
      T("Birincil DNS kutusuna {ip} yazıp kaydedin. İkinci DNS'i boş bırakın.", "Put {ip} in the primary DNS box and save. Leave the secondary DNS empty."),
      T("Cihazların Wi-Fi'ını kapatıp açın; yeni ayarı alırlar.", "Turn Wi-Fi off and on on your devices so they pick it up.")]),
    N(T("Bazı operatör modemleri DNS'i değiştirmeye izin vermez. O zaman aşağıdaki gibi cihaz cihaz ayarlayın.", "Some provider routers do not allow changing DNS. Then configure each device as below.")),
    HH(T("3. Tek tek cihazlarda", "3. Per device")),
    L([T("Windows 11: Ayarlar > Ağ ve internet > Wi-Fi > donanım özellikleri > DNS sunucusu ataması > Düzenle > El ile > IPv4 açık > Tercih edilen DNS: {ip}.", "Windows 11: Settings > Network & internet > Wi-Fi > hardware properties > DNS server assignment > Edit > Manual > IPv4 on > Preferred DNS: {ip}."),
      T("iPhone / iPad: Ayarlar > Wi-Fi > ağın yanındaki (i) > DNS'yi Yapılandır > Elle > eski kayıtları silin, {ip} ekleyin.", "iPhone / iPad: Settings > Wi-Fi > (i) next to the network > Configure DNS > Manual > remove old entries, add {ip}."),
      T("Android: Wi-Fi > ağın ayarları > IP ayarları: Statik > DNS 1: {ip} (IP adresi ve ağ geçidi kutularında gördüğünüz mevcut değerleri koruyun). 'Özel DNS' kutusu burada işe yaramaz, IP adresi kabul etmez.", "Android: Wi-Fi > network settings > IP settings: Static > DNS 1: {ip} (keep the current IP and gateway). The 'Private DNS' box does not work here; it does not accept an IP address."),
      T("Televizyon / konsol: Ağ ayarlarında DNS'i elle {ip} yapın.", "TV / console: set DNS manually to {ip} in network settings.")]),
    HH(T("4. Çalıştığını denetleyin", "4. Check that it works")),
    P(T("Ayarı yaptığınız Windows bilgisayarda aşağıdaki komutu çalıştırın. Cevap 0.0.0.0 ise reklam adresi engelleniyor demektir. Yönetim sayfasındaki 'Sorgu günlüğü'nde de cihazın sorguları görünmeli.", "On the Windows PC you configured, run the command below. An answer of 0.0.0.0 means the ad domain is blocked. The device's queries should also appear in the 'Query log'.")),
    C("nslookup doubleclick.net"),
    HH(T("Bir site ya da uygulama bozulursa", "If a site or app breaks")),
    L([T("Yönetim sayfası > Sorgu günlüğü: kırmızı (engellenen) satırda 'Engeli kaldır'a basın.", "Admin page > Query log: press 'Unblock' on the red (blocked) line."),
      T("Emin olmak için Gösterge panelinden korumayı kısa süre kapatıp deneyin.", "To confirm, pause protection from the dashboard and try again."),
      T("Reklam hâlâ görünüyorsa: tarayıcının 'güvenli DNS' ayarını kapatın. Modem IPv6 DNS dağıtıyorsa cihaz AdGuard'ı atlayabilir. YouTube içi reklamlar DNS ile engellenemez.", "If ads still show: turn off the browser's 'secure DNS'. If the router hands out IPv6 DNS, devices may bypass AdGuard. In-video YouTube ads cannot be blocked by DNS.")]),
    HH(T("Önerilen ayarlar", "Recommended settings")),
    L([T("Ayarlar > DNS ayarları > Üst sunucular: https://dns.quad9.net/dns-query ve https://cloudflare-dns.com/dns-query, 'Paralel istekler'. Yedek DNS: 9.9.9.9 ve 1.1.1.1.", "Settings > DNS settings > Upstreams: https://dns.quad9.net/dns-query and https://cloudflare-dns.com/dns-query, 'Parallel requests'. Fallback: 9.9.9.9 and 1.1.1.1."),
      T("Aynı sayfada hız sınırı (rate limit): 0. Önbellek: 16 MB, 'iyimser önbellek' açık.", "On the same page rate limit: 0. Cache: 16 MB, 'optimistic caching' on."),
      T("Filtreler > DNS engelleme listeleri: AdGuard DNS filter, HaGeZi Pro, TUR: turk-adlist, URLHaus. Daha fazlası site bozar.", "Filters > DNS blocklists: AdGuard DNS filter, HaGeZi Pro, TUR: turk-adlist, URLHaus. More lists tend to break sites."),
      T("Servisler sayfasında kartın ayarlar simgesinden 'Varsayılana sıfırla' derseniz bu ayarlar silinir; buradan yeniden girin. Yedekten geri yüklemede korunur.", "'Reset to default' on the Services page erases these settings; enter them again. A backup restore keeps them.")]),
    HH("Pi-hole"),
    P(T("Pi-hole aynı işi yapar ve aynı 53 numaralı portu kullanır. AdGuard varken kurmayın.", "Pi-hole does the same job on the same port 53. Do not install it alongside AdGuard.")),
    W(T("Sunucu kapanır ya da Wi-Fi'ı koparsa, DNS'i {ip} olan cihazlarda internet siteleri açılmaz. Böyle olursa cihazın ya da modemin DNS ayarını 'Otomatik' yapın. İkinci DNS olarak 1.1.1.1 eklemek interneti ayakta tutar, ama o zaman bazı reklamlar geçer.", "If the server is off or loses Wi-Fi, devices using {ip} as DNS cannot open sites. Set their DNS (or the router's) back to 'Automatic'. Adding 1.1.1.1 as a second DNS keeps the internet working, but some ads then get through.")),
  ]);

  add("stremio", T("Stremio: kullanım ve cihazları bağlama", "Stremio: using it and connecting devices"), "stremio film dizi tv telefon akis sunucu streaming server", [
    P(T("Sunucudaki Stremio iki şey verir: tarayıcıdan açılan Stremio sayfası ve akış işini sunucuya yaptıran 'akış sunucusu'. İçerik hazır gelmez; Stremio hesabınıza eklediğiniz eklentilerden (Add-ons) gelir.", "Stremio on the server gives you a Stremio web page and a 'streaming server' that does the streaming work. It ships without content; that comes from the add-ons in your Stremio account.")),
    HH(T("En kolayı: tarayıcıdan (bilgisayar, telefon, tablet, TV tarayıcısı)", "Easiest: in a browser (PC, phone, tablet, TV browser)")),
    P(T("1. Evdeki ağa bağlıyken bu adresi açın:", "1. While on your home network, open this address:")),
    C("https://{stremio}:8088"),
    P(T("2. İlk açılışta altta 'Streaming server is not available' (akış sunucusu yok) uyarısı çıkar; 'Install' demeyin. Soldaki dişli (Settings) > Streaming > 'Add URL' düğmesine basıp aşağıdaki adresi yazın, ✓ ile kaydedin, sonra yanındaki yuvarlağı seçin. 'Online' yazmalı.",
      "2. On first open a 'Streaming server is not available' bar appears; do not press 'Install'. Gear icon (Settings) > Streaming > 'Add URL', enter the address below, confirm with ✓, then select the circle next to it. It should say 'Online'.")),
    C("https://{stremio}:12470"),
    S([T("Stremio hesabınızla giriş yapın (Log in or Sign up). Kütüphaneniz ve eklentileriniz her cihaza gelir.", "Sign in with a Stremio account (Log in or Sign up). Your library and add-ons follow you."),
      T("Addons bölümünden istediğiniz eklentileri kurun, bir içerik seçip oynatın.", "Install the add-ons you want under Addons, pick something and play."),
      T("Sunucu adresi ayarı tarayıcıya kaydedilir: her cihazda 2. adımı bir kez yapın.", "The server address is saved per browser: do step 2 once on each device.")]),
    N(T("Adres stremio.rocks ile bitiyorsa sertifika uyarısı çıkmaz. Yalnızca IP adresi görüyorsanız uyarıyı 'Gelişmiş > devam' ile geçin.", "If the address ends in stremio.rocks there is no certificate warning. If you only see an IP, continue past the warning.")),
    HH(T("Telefon, TV ve masaüstü uygulamaları", "Phone, TV and desktop apps")),
    P(T("Aynı Stremio hesabıyla girerseniz kütüphane ve eklentiler gelir. Uygulamanın ayarlarında Streaming bölümünde 'akış sunucusu adresini değiştir' seçeneği varsa aşağıdaki adresi yazın; yoksa uygulama kendi motorunu kullanır. Bunu her uygulama sunmaz.", "Sign in with the same account to get your library and add-ons. If the app offers 'override streaming server URL' under Streaming settings, enter the address below; otherwise the app uses its own engine. Not every app offers it.")),
    C("http://{ip}:11470"),
    HH(T("Bilmeniz gerekenler", "Good to know")),
    L([T("Evin dışından bu adresler çalışmaz.", "These addresses do not work from outside your home."),
      T("İzlenenler sunucuda önbelleğe yazılır. Boyutu Settings > Streaming > Cache size'dan sınırlayın.", "Played video is cached on the server. Limit the size under Settings > Streaming > Cache size.")]),
  ]);

  add("jellyfin", T("Jellyfin: kendi film ve müzik arşiviniz", "Jellyfin: your own media library"), "jellyfin film dizi muzik tv", [
    P(T("Jellyfin sunucudaki kendi video ve müziklerinizi televizyona, telefona ve tarayıcıya akıtır.", "Jellyfin streams your own video and music from the server to TVs, phones and browsers.")),
    P(open("{port:jellyfin|18096}")),
    S([T("İlk açılışta dil seçin ve yönetici hesabı oluşturun.", "On first run pick a language and create the admin account."),
      T("Kütüphane eklerken klasör olarak /data/media altını seçin. Burası paneldeki indirme klasörüdür.", "When adding a library pick a folder under /data/media. That is the panel's downloads folder."),
      T("Filmleri Dosyalar sayfasından ya da Samba sürücüsünden bu klasöre koyun.", "Copy films there from the Files page or the Samba drive."),
      T("Telefon / TV'ye Jellyfin uygulamasını kurun, sunucu adresi olarak https://{ip}:{port:jellyfin|18096} yazın.", "Install the Jellyfin app on phone / TV and enter https://{ip}:{port:jellyfin|18096} as the server.")]),
    N(T("Bazı TV uygulamaları panelin yerel sertifikasını kabul etmez; o cihazda tarayıcı kullanın.", "Some TV apps reject the local certificate; use a browser on those devices.")),
  ]);

  add("qbittorrent", T("qBittorrent: indirme merkezi", "qBittorrent: download centre"), "qbittorrent torrent indirme", [
    P(T("İndirmeleri bilgisayarınız yerine sunucu yapar; siz kapatsanız da sürer.", "The server downloads instead of your PC, even when the PC is off.")),
    P(open("{port:qbittorrent|18085}")),
    S([T("Kullanıcı adı çoğunlukla admin. İlk parolayı bilmiyorsanız kartın ayarlar simgesindeki 'Loglar'da 'temporary password' satırına bakın.", "The username is usually admin. If you do not know the first password, look for 'temporary password' in 'Logs' under the card's settings icon."),
      T("Girdikten sonra Araçlar > Seçenekler > WebUI'den kalıcı parola belirleyin.", "After signing in set a permanent password under Tools > Options > WebUI."),
      T("Bağlantı ya da .torrent dosyası ekleyin. İnen dosyalar Dosyalar sayfasında ve Samba sürücüsünde görünür.", "Add a link or .torrent file. Downloads appear on the Files page and the Samba drive.")]),
  ]);

  add("syncthing", T("Syncthing: cihazlar arası dosya eşitleme", "Syncthing: keep folders in sync"), "syncthing esitleme senkron telefon klasor", [
    P(T("Telefon ya da bilgisayardaki bir klasörü sunucuyla otomatik aynı tutar.", "Keeps a folder on your phone or PC identical to one on the server.")),
    P(open("{port:syncthing|18384}")),
    S([T("İlk iş: Eylemler > Ayarlar > GUI'den kullanıcı adı ve parola koyun.", "First set a username and password under Actions > Settings > GUI."),
      T("Telefona / bilgisayara Syncthing kurun; 'Kimliği göster' ile cihaz kimliğini alın.", "Install Syncthing on your phone / PC and copy its device ID ('Show ID')."),
      T("Sunucuda 'Uzak cihaz ekle'ye o kimliği yazın, karşı cihazda isteği onaylayın.", "On the server choose 'Add remote device', paste the ID, then accept on the other device."),
      T("Cihazda klasörü paylaşın; sunucuda kaydedilecek yer olarak /var/syncthing/downloads altını seçin.", "Share a folder from the device; on the server save it under /var/syncthing/downloads.")]),
    N(T("Eşitleme yedek değildir: bir tarafta silinen dosya diğerinde de silinir.", "Sync is not backup: deleting on one side deletes on the other.")),
  ]);

  add("vaultwarden", T("Vaultwarden: parola kasası", "Vaultwarden: password vault"), "vaultwarden bitwarden parola kasasi sifre", [
    P(T("Parolalarınızı kendi sunucunuzda saklar; telefonda ve tarayıcıda resmi Bitwarden uygulamaları kullanılır.", "Stores your passwords on your own server; use the official Bitwarden apps and extensions.")),
    P(open("{port:vaultwarden|18086}")),
    W(T("Bitwarden uygulamaları güvenilmeyen sertifikayla bağlanmaz. Önce her cihaza sertifikayı kurun (Sertifika rehberi).", "Bitwarden apps refuse untrusted certificates. Install the certificate on each device first (Certificate trust guide).")),
    HH(T("İlk hesabı açmak (kayıt kapalı gelir)", "Creating the first account (sign-up is off)")),
    S([T("Karttaki 'Detay / Ayar' > 'Ayar / .env' sekmesinde compose dosyasını açın, vaultwarden altındaki SIGNUPS_ALLOWED=false değerini true yapıp kaydedin.", "Card > 'Details' > settings tab: open the compose file, change SIGNUPS_ALLOWED=false to true under vaultwarden and save."),
      T("Kasa sayfasında hesabınızı oluşturun.", "Create your account on the vault page."),
      T("Aynı yerden değeri yeniden false yapıp kaydedin; başkası hesap açamasın.", "Set it back to false and save, so nobody else can sign up.")]),
    HH(T("Cihazları bağlamak", "Connecting devices")),
    P(T("Bitwarden uygulamasında giriş ekranında sunucu olarak 'Kendi barındırdığım' seçip https://{ip}:{port:vaultwarden|18086} yazın.", "In the Bitwarden app choose 'Self-hosted' on the sign-in screen and enter https://{ip}:{port:vaultwarden|18086}.")),
    N(T("Ana parolayı unutursanız kasa açılamaz. Yedek almayı unutmayın.", "If you forget the master password the vault cannot be opened. Keep backups.")),
  ]);

  add("portainer", T("Portainer: Docker'ı görsel yönetmek", "Portainer: visual Docker management"), "portainer docker konteyner", [
    P(T("Konteynerleri ayrıntılı yönetmek içindir. Günlük işler için Servisler sayfası yeterlidir.", "For detailed container management. The Services page is enough for daily use.")),
    P(open("{port:portainer|19000}")),
    S([T("İlk açılışta yönetici hesabı oluşturun. Süre dolduysa Servisler'den yeniden başlatıp hemen açın.", "Create the admin account on first open. If it timed out, restart the service and open it right away."),
      T("'local' ortamını seçin; konteynerler, imajlar ve loglar orada.", "Pick the 'local' environment to see containers, images and logs.")]),
    W(T("Panelin kurduğu konteynerleri buradan silmeyin ya da değiştirmeyin.", "Do not delete or edit containers the panel created from here.")),
  ]);

  add("uptime-kuma", T("Uptime Kuma: kesinti izleme", "Uptime Kuma: uptime monitoring"), "uptime kuma izleme kesinti bildirim", [
    P(T("Sitelerinizin ve servislerinizin ayakta olup olmadığını düzenli denetler, kesilince haber verir.", "Checks your sites and services regularly and notifies you when they go down.")),
    P(open("{port:uptime-kuma|13001}")),
    S([T("İlk açılışta yönetici hesabı oluşturun.", "Create the admin account on first open."),
      T("'Yeni izleyici ekle': tür HTTP(s) ya da Ping, adres olarak izlemek istediğinizi yazın.", "'Add new monitor': type HTTP(s) or Ping, enter what to watch."),
      T("Bildirim için Ayarlar > Bildirimler'den Telegram vb. ekleyin.", "Add Telegram etc. under Settings > Notifications.")]),
    N(T("Sunucu kapanırsa bu da kapanır; sunucunun kendisini haber veremez.", "It cannot report the server's own outage, since it runs on it.")),
  ]);

  add("open-webui", T("Open WebUI: yapay zeka sohbeti", "Open WebUI: AI chat"), "open webui yapay zeka ollama model", [
    P(T("Yapay zeka modelleriyle sohbet arayüzüdür. Arayüz tek başına cevap vermez; bir model bağlantısı gerekir.", "A chat interface for AI models. It needs a model connection to answer.")),
    P(open("{port:open-webui|18089}")),
    S([T("İlk açtığınız hesap yönetici olur.", "The first account you create is the admin."),
      T("Yönetici paneli > Ayarlar > Bağlantılar'dan bir Ollama adresi ya da API anahtarı ekleyin.", "Admin panel > Settings > Connections: add an Ollama address or an API key.")]),
    N(T("Modeli sunucuda çalıştırmak çok RAM ister.", "Running a model on the server needs a lot of RAM.")),
  ]);

  add("immich", T("Immich: fotoğraf ve video yedekleme", "Immich: photo and video backup"), "immich foto fotograf video telefon yedek", [
    P(T("Telefonunuzdaki fotoğrafları kendi sunucunuza yedekler.", "Backs up your phone's photos to your own server.")),
    P(T("Adres için karttaki 'Aç' düğmesine basın (genellikle https://{ip}:18200).", "Press 'Open' on the card for the address (usually https://{ip}:18200).")),
    S([T("İlk hesap yöneticidir; evdeki diğer kişiler için Yönetim > Kullanıcılar'dan hesap açın.", "The first account is the admin; add family members under Administration > Users."),
      T("Telefona sertifikayı kurun (Sertifika rehberi), sonra Immich uygulamasını yükleyin.", "Install the certificate on the phone (Certificate trust guide), then install the Immich app."),
      T("Uygulamada sunucu adresini yazıp giriş yapın, yedeklenecek albümleri seçip otomatik yedeklemeyi açın.", "Enter the server address, sign in, choose albums and enable automatic backup.")]),
    W(T("Fotoğraflar panel yedeğine girmez; ayrıca kopyalayın.", "Photos are not in panel backups; copy them separately.")),
  ]);

  add("chartfools", T("ChartFools: yatırım takibi", "ChartFools: portfolio tracking"), "chartfools portfoy yatirim kripto doviz altin borsa", [
    P(T("Kripto, döviz, altın, BIST ve ABD borsası için maliyet ve kâr/zarar takibi yapar.", "Tracks cost and profit/loss for crypto, FX, gold, BIST and US stocks.")),
    P(T("Adres için karttaki 'Aç' düğmesine basın.", "Press 'Open' on the card for the address.")),
    S([T("Telefon ya da bilgisayardan evdeki ağda açın.", "Open it on your phone or PC while on the home network."),
      T("Varlıklarınızı alış fiyatı ve miktarıyla ekleyin.", "Add your holdings with buy price and amount.")]),
    W(T("Giriş ve parola yoktur: yalnızca ev ağında kullanın.", "There is no login: use it on your home network only.")),
  ]);

  add("stashnode", T("StashNode: bağlantıyla indirme", "StashNode: download from a link"), "stashnode instagram x tiktok indirme iphone kestirme", [
    P(T("Instagram, X ve TikTok paylaşımlarını bağlantısından kendi diskinize indirir.", "Downloads Instagram, X and TikTok posts to your own disk from a link.")),
    P(T("Adres için karttaki 'Aç' düğmesine basın.", "Press 'Open' on the card for the address.")),
    S([T("Sayfaya paylaşımın bağlantısını yapıştırın.", "Paste the post link on the page."),
      T("iPhone'dan paylaşmak için Kestirmeler'e uygulamanın HTTPS adresini yazın.", "To share from an iPhone, put the app's HTTPS address into a Shortcut."),
      T("İnen dosyalar Dosyalar sayfasında ve Samba sürücüsünde 'StashNode' klasöründedir.", "Files land in the 'StashNode' folder on the Files page and the Samba drive.")]),
  ]);

  add("paperless", T("Paperless-ngx: belge arşivi", "Paperless-ngx: document archive"), "paperless belge evrak fatura ocr tarama arsiv", [
    P(T("Evraklarınızı saklar, içindeki yazıyı okur ve aratmanızı sağlar.", "Keeps your paperwork, reads the text in it and lets you search it.")),
    P(T("Adres için karttaki 'Aç' düğmesine basın.", "Press 'Open' on the card for the address.")),
    S([T("İlk açılışta birkaç dakika bekleyin, sonra yönetici hesabını oluşturun.", "Wait a few minutes on the first start, then create the admin account."),
      T("Sayfaya belge sürükleyin ya da Dosyalar / Samba ile 'paperless-inbox' klasörüne bırakın.", "Drag documents onto the page, or drop them into 'paperless-inbox' via Files or Samba."),
      T("İşlenen belge arşive alınır; arama kutusuna içindeki bir kelimeyi yazın.", "Once processed it is in the archive; search for any word inside it.")]),
    W(T("Belgeler panel yedeğine girer. Uygulamayı 'verileri de sil' ile kaldırmak belgeleri de siler.", "Documents are included in panel backups. Removing with 'delete data too' deletes them.")),
  ]);

  add("gitea", T("Gitea: kendi kod deponuz", "Gitea: your own Git server"), "gitea git kod depo", [
    P(T("Kod projelerinizi kendi sunucunuzda saklar.", "Hosts your code repositories on your own server.")),
    P(T("Adres için karttaki 'Aç' düğmesine basın.", "Press 'Open' on the card for the address.")),
    S([T("Kurulum ekranı gelirse onaylayın, sonra hesap açın; ilk hesap yöneticidir.", "Confirm the setup screen if shown, then register; the first account is the admin."),
      T("'Yeni depo' oluşturun ve sayfada gösterilen HTTPS adresiyle projenizi gönderin.", "Create a repository and push using the HTTPS address it shows.")]),
  ]);
})();
