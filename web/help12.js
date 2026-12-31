"use strict";
/* Yardim: canli bilgi (widget), salt okunur kullanici, ayar surumleri, felaket kurtarma belgesi, MCP, demo modu,
   Homepage'den ice aktarma, bildirim kanallari. Turkce/Ingilizce yan yana: T(tr, en). */
(() => {
  if (typeof GUIDES === "undefined") return;
  const add = (g) => { const i = GUIDES.findIndex((x) => x.id === g.id); if (i < 0) GUIDES.push(g); else GUIDES[i] = g; };

  add({ id: "canli-bilgi", group: "easy", title: T("Servis kartlarında canlı bilgi", "Live info on service cards"),
    tags: "widget canli bilgi sayi kart api anahtari adguard jellyfin qbittorrent syncthing immich paperless navidrome gitea linkding mealie audiobookshelf grocy live info",
    blocks: [
      P(T("Bazı uygulamaların kartında, uygulamanın kendisinden okunan birkaç sayı görünür: AdGuard'da engellenen sorgular, Jellyfin'de film ve dizi sayısı, qBittorrent'te indirme hızı gibi. Yanındaki küçük çizgi, ilk sayının son ölçümlerdeki eğilimidir.",
        "Some app cards show a few numbers read from the app itself: blocked queries in AdGuard, movies and series in Jellyfin, download speed in qBittorrent and so on. The small line next to them is the trend of the first number over recent readings.")),
      HH(T("Açmak", "Turning it on")),
      S([T("Servisler sayfasında kartta '+ Canlı bilgi ekle'ye ya da kartın dişlisinden 'Canlı bilgi'ye basın.", "On Services press '+ Add live info' on the card, or 'Live info' in the card's gear menu."),
        T("Pencerede yazan yerden uygulamanın API anahtarını (ya da kullanıcı adı ve parolasını) alıp yapıştırın.", "Copy the app's API key (or username and password) from the place the dialog names and paste it."),
        T("Panel parolanızı girip kaydedin. Sayılar birkaç saniyede kartta görünür.", "Enter your panel password and save. The numbers appear on the card in a few seconds.")]),
      L([T("Desteklenenler: AdGuard Home, Jellyfin, qBittorrent, Syncthing, Uptime Kuma, Immich, Paperless-ngx, Navidrome, Gitea, linkding, Changedetection, Mealie, Audiobookshelf, Grocy.",
        "Supported: AdGuard Home, Jellyfin, qBittorrent, Syncthing, Uptime Kuma, Immich, Paperless-ngx, Navidrome, Gitea, linkding, Changedetection, Mealie, Audiobookshelf, Grocy."),
        T("Panel yalnızca okur ve uygulamaya yalnızca sunucunun kendi içinden (127.0.0.1) gider.", "The panel only reads, and talks to the app only from inside the server (127.0.0.1)."),
        T("Anahtarlar sunucuda, yalnızca sizin okuyabileceğiniz bir dosyada durur; tarayıcıya geri gönderilmez.", "Keys stay on the server in a file only you can read; they are never sent back to the browser.")]),
      N(T("Kartta 'Giriş bilgisi kabul edilmedi' yazıyorsa panel o bilgiyle bir daha denemez (bazı uygulamalar tekrar eden hatalı girişte adresi engeller). Bilgiyi düzeltip kaydedince yeniden dener.",
        "If the card says the credentials were not accepted, the panel does not try them again (some apps block an address after repeated failed logins). It tries again once you fix and save them.")),
    ] });

  add({ id: "salt-okunur", group: "easy", title: T("Salt okunur kullanıcı (aileye izleme izni)", "View-only user (letting family watch)"),
    tags: "salt okunur izleyici aile arkadas ikinci parola misafir viewer read only guest family",
    blocks: [
      P(T("Panel parolasını vermeden birine sunucunun durumunu gösterebilirsiniz. Ayarlar > Salt okunur kullanıcı kartından ikinci bir parola belirleyin; bu parolayla giren kişi giriş ekranındaki aynı kutuya bu parolayı yazar.",
        "You can show someone the server's status without giving them the panel password. Set a second password in Settings > View-only user; they type it into the same box on the login screen.")),
      L([T("Görebildikleri: Genel Bakış, Çalışma Durumu, Ağ, Sistem, Güvenlik özeti, Sunucular, Servisler, Güncellemeler, Yardım.", "They see: Overview, Uptime, Network, System, the Security summary, Servers, Services, Updates, Help."),
        T("Yapamadıkları: servis başlatma/durdurma, dosyalar, yedekler, terminal, uzak ekran, ayarlar, etkinlik kaydı, kayıtlar (log). Sunucu bu istekleri kendisi reddeder.", "They cannot: start/stop services, use files, backups, the terminal, remote screen, settings, the activity log or logs. The server itself refuses these requests.")]),
      W(T("Bu girişte 2FA sorulmaz. Parolayı yalnızca güvendiğiniz kişilere verin; artık gerekmediğinde kartta 'Kaldır'a basın, açık oturumlar hemen kapanır.",
        "This login does not ask for 2FA. Give the password only to people you trust; when it is no longer needed press 'Remove' on the card and open sessions close at once.")),
    ] });

  add({ id: "ayar-surumleri", group: "easy", title: T("Ayar sürümleri: eski ayara dönmek", "Settings versions: going back to an old setting"),
    tags: "ayar surum gecmis geri al eski hali fark config version history rollback undo diff",
    blocks: [
      P(T("Panel, kendi ayar dosyalarını (bildirimler, izlemeler, alan adları, uygulamalar, paylaşımlar...) dakikada bir denetler. Bir dosya değiştiyse eski hali saklanır; her dosya için son 30 sürüm tutulur.",
        "The panel checks its own settings files (notifications, monitors, domains, apps, shares...) every minute. When a file changed, the old state is kept; the last 30 versions of each file are stored.")),
      S([T("Ayarlar > Ayar sürümleri kartında ilgili satırdaki 'Sürümler'e basın.", "In Settings > Settings versions press 'Versions' on the row you want."),
        T("Bir tarih seçin: o sürümden şimdiye ne değiştiği görünür (- çıkarılan, + eklenen). Parola ve anahtarlar gizlenir.", "Pick a date: you see what changed from that version until now (- removed, + added). Passwords and keys are hidden."),
        T("'Bu sürüme dön' ve panel parolası ile geri dönün. Şimdiki hal de sürüm olarak saklandığı için bu işlem de geri alınabilir.", "Go back with 'Go back to this version' and your panel password. The current state is kept as a version too, so this can be undone.")]),
      N(T("Alan adları ve paylaşımlar gibi bazı ayarlar, dosya geri gelince kendiliğinden uygulanmaz; ilgili sayfada bir kez Kaydet'e basın.", "Some settings such as domains and shares are not applied on their own when the file comes back; press Save once on their page.")),
    ] });

  add({ id: "kurtarma-belgesi", group: "easy", title: T("Felaket kurtarma belgesi", "Disaster recovery document"),
    tags: "felaket kurtarma belge yazdir pdf disk uuid sifirdan geri kur dr disaster recovery print",
    blocks: [
      P(T("Ayarlar > Felaket kurtarma belgesi > 'Belgeyi aç', sunucunun bugünkü kurulumunu tek sayfada toplar: adresi, diskleri ve UUID'leri, servisler ve portları, yerel alan adları, yedeklerin nerede durduğu, izlemeler ve sunucu tamamen giderse adım adım yeniden kurma.",
        "Settings > Disaster recovery document > 'Open document' puts today's setup on one page: the address, disks and their UUIDs, services and ports, local domains, where backups are, monitors and step-by-step rebuilding if the server is lost.")),
      S([T("Belgeyi açın, Ctrl+P ile yazdırın ya da PDF olarak kaydedin.", "Open it and print it with Ctrl+P, or save it as a PDF."),
        T("Kopyayı sunucudan ayrı bir yerde (telefon, bulut, kâğıt) saklayın.", "Keep the copy away from the server (phone, cloud, paper)."),
        T("Yeni disk ya da uygulama ekledikçe yenisini alın.", "Make a new one whenever you add a disk or app.")]),
      W(T("Belgede parola yoktur. Panel parolasını, parola kasasının ana parolasını ve yedek şifreleme anahtarını ayrıca saklamazsanız belge tek başına yetmez.", "The document holds no passwords. Without the panel password, the password vault's master password and the backup encryption key kept elsewhere, it is not enough on its own.")),
    ] });

  add({ id: "mcp", group: "tech", title: T("Yapay zeka erişimi (MCP)", "AI access (MCP)"),
    tags: "mcp model context protocol claude yapay zeka ai cursor anahtar token salt okunur",
    blocks: [
      P(T("MCP açıkken Claude gibi araçlar sunucuya 'disk ne durumda?', 'hangi servis çalışmıyor?' gibi soruları kendisi sorup cevaplayabilir. Araçlar şunlardır: get_status, list_services, get_alerts, list_monitors, recent_activity, recent_changes. Hepsi okur; hiçbiri bir şey değiştirmez.",
        "With MCP on, tools such as Claude can ask the server questions like 'how is the disk?' or 'which service is down?' themselves. The tools are get_status, list_services, get_alerts, list_monitors, recent_activity and recent_changes. All of them read; none changes anything.")),
      S([T("Ayarlar > Yapay zeka erişimi (MCP) > Aç.", "Settings > AI access (MCP) > Turn on."),
        T("Kartta aracınıza uygun satırı 'Kopyala' ile alın (Claude Code komutu ya da JSON ayarı) ve aracın MCP ayarına yapıştırın.", "Copy the line for your tool with 'Copy' (the Claude Code command or the JSON setting) and paste it into the tool's MCP settings."),
        T("Araç sertifika hatası verirse o bilgisayara Caddy kök sertifikasını kurun.", "If the tool reports a certificate error, install the Caddy root certificate on that computer.")]),
      C("claude mcp add --transport http nextloom https://<panel-adresi>/api/mcp --header \"Authorization: Bearer <anahtar>\""),
      N(T("Anahtarı bilen ev ağınızdan durumu ve etkinlik kaydını (IP adresleri dahil) okuyabilir. Anahtar sızdıysa 'Anahtarı yenile'ye basın.", "Anyone with the key can read the status and activity log (including IP addresses) from your home network. If it leaked, press 'Renew key'.")),
    ] });

  add({ id: "demo-modu", group: "tech", title: T("Demo modu (tanıtım ve ekran görüntüsü)", "Demo mode (showing off and screenshots)"),
    tags: "demo tanitim ekran goruntusu sahte veri deneme screenshot fake",
    blocks: [
      P(T("Paneli gerçek sunucuya dokunmadan göstermek için demo modunda çalıştırabilirsiniz. Servis listesi ve canlı bilgiler sahtedir, CPU/RAM gibi ölçümler çalıştığı makineden gelir. Her oturum salt okunurdur; panel parolası yoktur.",
        "To show the panel without touching a real server, run it in demo mode. The service list and live info are fake; CPU/RAM readings come from the machine it runs on. Every session is view-only; there is no panel password.")),
      C("HLP_DEMO=1 HLP_DATA=/tmp/nextloom-demo HLP_PORT=8790 HLP_DEMO_PASSWORD=gosterim python3 server/app.py"),
      N(T("HLP_DATA verilmezse demo başlamaz: gerçek ayar klasörünüz bu yüzden korunur. Parola verilmezse 'demo' olur.", "Demo refuses to start without HLP_DATA, which protects your real settings folder. Without a password it is 'demo'.")),
    ] });

  add({ id: "homepage-aktar", group: "easy", title: T("Homepage'den izlemeleri içe aktarma", "Importing monitors from Homepage"),
    tags: "homepage services.yaml ice aktar izleme calisma durumu import monitors",
    blocks: [
      P(T("Daha önce Homepage kullandıysanız, services.yaml dosyanızdaki servis adresleri tek seferde Çalışma Durumu izlemesi olabilir.", "If you used Homepage before, the service addresses in your services.yaml can become uptime monitors in one go.")),
      S([T("Çalışma Durumu sayfasında 'Homepage'den aktar'a basın.", "Press 'Import from Homepage' on the Uptime page."),
        T("services.yaml dosyasının içeriğini yapıştırıp Devam deyin.", "Paste the contents of services.yaml and press Continue."),
        T("Listeden eklemek istediklerinizi işaretleyip Ekle'ye basın. Zaten izlenen adresler ve şablon değişkeni içerenler atlanır.", "Tick the ones you want and press Add. Addresses already monitored and those with template variables are skipped.")]),
      N(T("Her servisin siteMonitor adresi, yoksa href adresi kullanılır. En fazla 30 izleme olabilir.", "Each service's siteMonitor address is used, otherwise its href. There can be at most 30 monitors.")),
    ] });

  add({ id: "bildirim-kanallari", group: "easy", title: T("Bildirim kanalları: ntfy, Telegram, Discord, Slack, Gotify, e-posta", "Notification channels: ntfy, Telegram, Discord, Slack, Gotify, email"),
    tags: "bildirim kanal ntfy telegram discord slack gotify eposta email smtp webhook uyari notification",
    blocks: [
      P(T("Ayarlar > Uyarı eşikleri ve bildirimler kartında bir kanal seçin; uyarılar ve Kara Kutu teşhisleri oraya gider. 'Test gönder' ile hemen deneyin.", "Pick a channel in Settings > Alert thresholds and notifications; alerts and Black Box diagnoses go there. Try it at once with 'Send test'.")),
      L([T("Discord: kanal ayarları > Entegrasyonlar > Webhook oluştur; adresi yapıştırın.", "Discord: channel settings > Integrations > Create webhook; paste the address."),
        T("Slack: bir 'Incoming Webhook' oluşturup hooks.slack.com adresini yapıştırın.", "Slack: create an 'Incoming Webhook' and paste the hooks.slack.com address."),
        T("Gotify: sunucu adresini ve Gotify'da Uygulamalar > Oluştur ile aldığınız anahtarı yazın.", "Gotify: enter the server address and the token from Apps > Create in Gotify."),
        T("E-posta: SMTP sunucusu, port, kullanıcı ve parola. Gmail/Outlook'ta normal parola değil, bir uygulama parolası gerekir.", "Email: SMTP server, port, user and password. Gmail/Outlook need an app password, not your normal password.")]),
    ] });

  add({ id: "dosya-surumleri", group: "tech", title: T("Servis dosyası sürümleri: compose ve Caddyfile'ı geri almak", "Service file versions: rolling back compose and the Caddyfile"),
    tags: "compose docker-compose.yml caddyfile smb.conf samba surum geri al eski hali fark bozuldu yaml rollback version diff",
    blocks: [
      P(T("Panel dakikada bir temel servislerin ve her uygulamanın docker-compose.yml dosyasına, Caddyfile'a ve Samba'nın smb.conf dosyasına bakar. Bir dosya değiştiyse eski hali saklanır; dosya başına son 30 sürüm tutulur. Dosyayı panel değiştirmiş ya da siz terminalden elle düzenlemiş olmanız fark etmez.",
        "Every minute the panel looks at the docker-compose.yml of the core services and of every app, the Caddyfile and Samba's smb.conf. When a file changed, the old state is kept; the last 30 versions per file are stored. It does not matter whether the panel changed the file or you edited it by hand in a terminal.")),
      S([T("Ayarlar > Servis dosyası sürümleri kartında dosyanın satırındaki 'Sürümler'e basın.", "In Settings > Service file versions press 'Versions' on the file's row."),
        T("Bir sürüm seçin: o sürümden şimdiki hale ne değiştiği görünür.", "Pick a version: you see what changed from it to now."),
        T("'Bu sürüme dön' deyip panel parolanızı girin. Compose dosyası önce denetlenir, istenirse servis yeni dosyayla yeniden başlatılır.", "Press 'Go back to this version' and enter your panel password. A compose file is checked first, and the service is restarted with it if you want.")]),
      L([T("Caddyfile geri dönerken Caddy önce dosyayı denetler; hata olursa eski haline kendiliğinden döner.", "When the Caddyfile goes back, Caddy checks it first and goes back by itself on an error."),
        T("Parola tutan .env dosyaları saklanmaz. Farkta parola ya da anahtar gibi görünen değerler gizlenir; geri dönüşte gerçek değerler kullanılır.", ".env files, which hold passwords, are not kept. Values that look like passwords or keys are hidden in the diff; going back uses the real values."),
        T("Geri dönmeden önce şimdiki hal de saklanır, yani geri dönüşü de geri alabilirsiniz.", "The current state is kept before going back, so you can undo the rollback too.")]),
      N(T("Servis yeni dosyayla başlamazsa dosya yine de geri dönmüş olur; pencerede hatanın son satırları görünür. Bir önceki sürüme dönerek eski haline getirebilirsiniz.",
        "If the service does not start with the file, the file has still gone back; the dialog shows the last lines of the error. Go back to the previous version to restore it.")),
    ] });

  add({ id: "sunucu-klasorleri", group: "easy", title: T("Sunucu klasörlerine bakmak (salt okunur)", "Looking at the server's folders (read-only)"),
    tags: "dosyalar sunucu klasorleri ev klasoru ust klasor salt okunur gezin nextloom services home folders browse read-only",
    blocks: [
      P(T("Dosyalar sayfası normalde yalnızca 'downloads' klasörünü ve takılı diskleri gösterir. Üstteki 'Sunucu klasörleri' sekmesi sunucudaki kullanıcının ev klasörünü (ve içindeki nextloom klasörünü) salt okunur gezmenizi sağlar: servislerin compose dosyaları, Caddyfile, Samba ayarı, uygulamaların klasörleri gibi.",
        "The Files page normally shows only the 'downloads' folder and the attached disks. The 'Server folders' tab lets you browse the server user's home folder (and the nextloom folder in it) read-only: the services' compose files, the Caddyfile, the Samba settings, the apps' folders and so on.")),
      L([T("Buradan hiçbir şey silinmez, değiştirilmez, taşınmaz ya da yüklenmez.", "Nothing can be deleted, changed, moved or uploaded here."),
        T("Metin dosyalarını açıp okuyabilir, resimlere bakabilir, diğer dosyaları indirebilirsiniz.", "You can open and read text files, view images and download other files."),
        T("Görünmeyenler: nokta ile başlayan her şey (.ssh, .env, .docker ...), panelin ayar klasörü, yedekler, eski sürüm yedekleri, gönderim işleri, veritabanı dosyaları (.db, .sqlite, .state) ve adında parola/anahtar geçen ya da .pem/.key gibi dosyalar. Klasörün altında kaç öğenin gizlendiği yazar.", "Not shown: everything starting with a dot (.ssh, .env, .docker ...), the panel's settings folder, backups, old-version backups, deploy jobs, database files (.db, .sqlite, .state) and files whose name contains password/key or that end in .pem/.key. The page says how many items are hidden."),
        T("Metin dosyalarında parola ya da anahtar gibi görünen değerler önizlemede gizlenir. İçinde böyle değer olan küçük metin dosyaları buradan indirilemez.", "In text files, values that look like passwords or keys are hidden in the preview. Small text files that contain such values cannot be downloaded from here."),
        T("Salt okunur kullanıcı bu sekmeyi göremez.", "The view-only user cannot see this tab.")]),
      N(T("Bu sekme yalnızca panelin kullanıcısının okuyabildiği yerleri gösterir ve her gizli bilgiyi tanıyamaz: parola gibi görünmeyen değerler (örneğin bir adresin içine gömülü anahtar) ve ikili dosyalar olduğu gibi görünür ya da indirilebilir. Uygulama kaynak kodlarında da 'token', 'key' gibi adlı satırlar gizlenir ve bu dosyalar buradan indirilemez. Bir klasörün içeriğinden emin değilseniz açmayın.",
        "This tab only shows what the panel's user can read and cannot recognise every secret: values that do not look like passwords (such as a key embedded in an address) and binary files are shown or downloadable as they are. Lines named 'token', 'key' and so on are also hidden in apps' source code, and those files cannot be downloaded from here. If you are unsure about a folder's contents, do not open it.")),
    ] });

  add({ id: "uyari-gruplama", group: "easy", title: T("Uyarılar neden birlikte görünüyor? (kök neden)", "Why are alerts shown together? (root cause)"),
    tags: "uyari grup kok neden muhtemelen bu yuzden disk dolu bellek caddy adguard izleme dustu ag internet bildirim alert root cause grouped",
    blocks: [
      P(T("Bir sorun başka sorunlara yol açtığında panel hepsini ayrı ayrı göstermez. Asıl sorun üstte durur; onun yüzünden olması muhtemel uyarılar altında 'Muhtemelen bu yüzden' başlığıyla listelenir. Bildirim de yalnızca asıl sorun için gelir, yani beş servis düştü diye altı bildirim almazsınız.",
        "When one problem causes others, the panel does not show them all separately. The main problem stays on top; the alerts it probably caused are listed under it as 'Probably because of this'. Only the main problem sends a notification, so five services going down does not send six notifications.")),
      HH(T("Hangi sorun neyi altına alır", "What groups under what")),
      L([T("Disk dolu: duran servisler, sunucunun kendi adreslerine bakan izlemeler ve başarısız yedekler.", "Disk full: stopped services, monitors that check the server's own addresses and failed backups."),
        T("Bellek dolu: duran servisler ve yerel izlemeler (Linux bellek bitince servisleri kapatabilir).", "Memory full: stopped services and local monitors (Linux can stop services when memory runs out)."),
        T("Caddy çalışmıyor: sunucunun HTTPS adreslerine bakan izlemeler.", "Caddy not running: monitors that check the server's HTTPS addresses."),
        T("AdGuard çalışmıyor: DNS izlemeleri. Başka bir kritik servis durunca da o servisin portuna bakan izlemeler.", "AdGuard not running: DNS monitors. When another critical service stops: monitors that check that service's port."),
        T("İzlemelerin çoğu (en az 3 ve üçte ikisi) aynı anda düşerse: 'Birçok izleme aynı anda yanıt vermiyor'. Bu genellikle ağ ya da internet bağlantısının koptuğunu gösterir.", "Most monitors (at least 3 and two thirds) failing at once: 'Many monitors are failing at the same time'. This usually means the network or internet link is down.")]),
      N(T("'Muhtemelen' denmesinin sebebi: panel nedeni tahmin eder, kesin bilemez. Asıl sorunu çözdükten sonra alttaki uyarılar kendiliğinden kaybolmuyorsa onlara ayrıca bakın.",
        "It says 'probably' because the panel guesses the cause; it cannot be sure. If the alerts underneath do not go away once the main problem is fixed, look at them separately.")),
    ] });

  add({ id: "sunucu-degisiklikleri", group: "easy", title: T("Sunucudaki değişiklikler: dün ne değişti?", "Server changes: what changed yesterday?"),
    tags: "degisiklik gecmis dun ne degisti konteyner port guvenlik duvari paket kullanici sudo acilis servisi changes drift what changed container port firewall package user",
    blocks: [
      P(T("Panel beş dakikada bir sunucunun durumunu kaydeder ve bir önceki kayıtla karşılaştırır. Farklar Etkinlik > Sunucudaki değişiklikler sekmesinde gün gün listelenir. Panelden yapılmayanlar (terminalden kurulan bir paket, elle başlatılan bir konteyner) da görünür.",
        "Every five minutes the panel records the server's state and compares it with the previous record. The differences are listed day by day on Activity > Server changes. Things not done from the panel (a package installed in a terminal, a container started by hand) show up too.")),
      HH(T("Neler izlenir", "What is tracked")),
      L([T("Konteynerler: eklenen, silinen ve imajı (sürümü) değişen.", "Containers: added, removed and those whose image (version) changed."),
        T("Dinlenen portlar: ev ağına açık mı, yalnız bu makineye mi; hangi işlem dinliyor.", "Listening ports: open to the home network or only to this machine, and which process listens."),
        T("Güvenlik duvarı: açıldı mı kapandı mı, eklenen ve silinen kurallar.", "Firewall: turned on or off, rules added and removed."),
        T("Açılışta başlayan systemd servisleri ve zamanlayıcılar.", "systemd services and timers that start at boot."),
        T("Kurulu paketler: kurulan, kaldırılan, güncellenen. Bir güncellemede çok paket değişirse tek satırda toplanır.", "Installed packages: installed, removed, upgraded. When an upgrade changes many packages they are grouped in one line."),
        T("Kullanıcılar ve sudo/docker grubu üyeleri.", "Users and members of the sudo/docker groups.")]),
      HH(T("Etiketler ve uyarılar", "Tags and alerts")),
      L([T("'panelden': aynı sırada panelde bununla ilgili bir işlem yapılmış (örneğin uygulamayı panelden kurdunuz).", "'via panel': a related action was done in the panel at that time (for example you installed the app from the panel)."),
        T("'dikkat': panelden yapılmamış, ev ağına yeni açılan bir port, yeni bir kullanıcı, yönetici grubuna yeni üye ya da kapatılan güvenlik duvarı. Bunlar 24 saat uyarılarda görünür ve bildirim kanalınız varsa bildirim gelir.", "'check': not done from the panel; a port newly open to the home network, a new user, a new admin group member or a firewall turned off. These show in alerts for 24 hours and send a notification if you set up a channel."),
        T("Tanıdığınız bir değişiklikse 'Gördüm, uyarıyı kapat'a basın.", "If you recognise the change, press 'Seen, close the alert'.")]),
      N(T("Bir değişiklik ancak üst üste iki taramada görülürse yazılır; bu yüzden listede 5-10 dakika sonra çıkar. Hemen görmek için 'Şimdi tara'ya iki kez basabilirsiniz. Docker gibi bir kaynak o an okunamazsa o tür atlanır, 'hepsi silindi' diye yazılmaz.",
        "A change is written only after two scans in a row see it, so it appears 5-10 minutes later. To see it at once press 'Scan now' twice. If a source such as Docker cannot be read at that moment, that kind is skipped instead of showing everything as removed.")),
    ] });
})();
