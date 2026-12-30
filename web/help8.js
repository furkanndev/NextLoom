"use strict";
/* Yardim rehberi ekleri: yeni ozellikler (2FA, UPS/pil, dosya paylasimi, ozel Compose, Telegram bot, sifreli yedek). */
(() => {
  if (typeof DIAGRAMS !== "undefined") {
    DIAGRAMS.kDockerSilme = () => svgBox(720, 225,
      box(20, 35, 200, 68, T("1. Konteyner", "1. Container"), "accent", T("çalışan / duran örnek", "running / stopped instance")),
      arrow(220, 69, 260, 69),
      box(260, 35, 200, 68, T("2. İmaj (Image)", "2. Image"), "", T("indirilen uygulama kalıbı", "downloaded app template")),
      arrow(460, 69, 500, 69),
      box(500, 35, 200, 68, T("3. Volume / Klasör", "3. Volume / Folder"), "dim", T("verileriniz ve ayarlar", "your data & settings")),
      box(20, 122, 200, 42, "docker stop + docker rm", "", T("yalnızca konteyneri siler", "removes container only")),
      box(260, 122, 200, 42, "docker image rm", "", T("imajı diskten temizler", "frees image disk space")),
      box(500, 122, 200, 42, "docker volume rm / -v", "", T("DİKKAT: veriyi siler!", "CAUTION: deletes data!")),
      sv("text", { x: 360, y: 198, "text-anchor": "middle", class: "dg-s" },
        T("Compose projelerinde 'docker compose down' konteyneri siler ama veriyi (volume) korur.",
          "For Compose projects, 'docker compose down' removes the container while keeping your data (volumes)."))
    );
  }
  if (typeof GUIDES !== "undefined") {
    GUIDES.push({
      id: "docker-silme",
      group: "tech",
      title: T("Docker servislerini (konteynerleri) sunucudan silme", "Deleting Docker services (containers) from the server"),
      tags: "docker sil silme kaldir kaldirma konteyner container rm compose down volume imaj image prune temizlik servis delete remove uninstall",
      blocks: [
        P(T(
          "[[#services|Servisler sayfası]]nda bir konteyneri durdurduğunuzda uygulama yalnızca durur; kendisi, indirilmiş imajı ve verileri sunucu diskinde kalmaya devam eder. Bir Docker servisini sunucudan tamamen kaldırmak için Docker'daki üç katmanı bilmek önemlidir:",
          "Stopping a container on the [[#services|Services page]] only pauses it; the container, its downloaded image, and its data remain on the server disk. To permanently remove a Docker service, it helps to understand Docker's three layers:"
        )),
        IMG("kDockerSilme", T(
          "Soldan sağa Docker katmanları: Konteyneri silmek verinizi silmez; veriler volume veya bağlı klasörlerde saklanır.",
          "Docker layers left to right: deleting a container does not delete your data; data lives in volumes or bind-mounted folders."
        )),
        D([
          [T("Konteyner (Container)", "Container"), T("Çalışan veya durdurulmuş uygulama örneğidir. Silindiğinde uygulama artık Servisler listesinde görünmez, ancak verileri volume/klasörde durur.", "The running or stopped app instance. Deleting it removes it from the Services list while leaving data in volumes/folders.")],
          [T("İmaj (Image)", "Image"), T("Uygulamanın indirilen kurulum kalıbıdır (yüzlerce MB–birkaç GB yer kaplayabilir). Konteyner silindikten sonra yer açmak için temizlenir.", "The downloaded app template (can take hundreds of MB to several GB). Clean it up after removing the container to reclaim disk space.")],
          [T("Volume / Bağlı Klasör", "Volume / Bind mount"), T("Veritabanı, ayarlar, şifreler ve medya dosyalarınızın tutulduğu alandır. Burayı silerseniz verileriniz kalıcı olarak kaybolur.", "Where your database, settings, passwords, and media live. Deleting this permanently erases your data.")],
        ]),

        HH(T("1. Yöntem: NextLoom Uygulamalar sayfasından kaldırma (En kolay)", "Method 1: Remove from NextLoom Apps page (Easiest)")),
        P(T(
          "Servisi [[#apps|Uygulamalar sayfası]]ndan veya özel Compose yükleyicisinden kurduysanız terminal komutu yazmanıza gerek yoktur:",
          "If you installed the service from the [[#apps|Apps page]] or custom Compose installer, no terminal commands are needed:"
        )),
        S([
          T("[[#apps|Uygulamalar]] sayfasına gidin ve kaldırmak istediğiniz uygulamanın kartını bulun.", "Open the [[#apps|Apps]] page and locate the app card you want to remove."),
          T("'Kaldır' düğmesine tıklayın. Panel arka planda 'docker compose down' çalıştırır, Caddy ters vekil kaydını ve UFW güvenlik duvarı kuralını temizler.", "Click 'Uninstall'. The panel runs 'docker compose down' in the background and cleans up the Caddy reverse-proxy entry and UFW rule."),
          T("Verilerini de silmek istiyorsanız yalnızca emin olduğunuzda 'Verileri de sil' seçeneğini işaretleyin (Immich fotoğrafları varsayılan olarak korunur).", "Only check 'Also delete data' if you are sure you want to wipe volumes/config (Immich photos are preserved by default)."),
        ]),

        HH(T("2. Yöntem: Terminal üzerinden tekil konteyner silme", "Method 2: Delete a standalone container via Terminal")),
        P(T(
          "Uygulamalar kataloğu dışında (örneğin elle 'docker run' ile) kurulmuş bir konteyneri silmek için [[#terminal|Terminal]] sayfasını açın veya SSH ile bağlanıp şu adımları izleyin:",
          "To delete a container created outside the Apps catalog (e.g., via manual 'docker run'), open the [[#terminal|Terminal]] page or connect over SSH and run:"
        )),
        S([
          T("Önce sunucudaki tüm çalışan ve durdurulmuş konteynerleri tam adlarıyla listeleyin: 'docker ps -a'", "First list all running and stopped containers with their exact names: 'docker ps -a'"),
          T("Silmek istediğiniz konteyner hâlâ çalışıyorsa durdurun: 'docker stop KONTEYNER_ADI'", "If the container is still running, stop it: 'docker stop CONTAINER_NAME'"),
          T("Konteyneri silin: 'docker rm KONTEYNER_ADI' (tek adımda zorla silmek için 'docker rm -f KONTEYNER_ADI').", "Delete the container: 'docker rm CONTAINER_NAME' (or force-stop and remove in one step with 'docker rm -f CONTAINER_NAME')."),
        ]),
        C(T(
          "# 1) Tüm konteynerleri ve durumlarını gör\ndocker ps -a\n\n# 2) Durdur ve sil (örnek: test-servisi)\ndocker stop test-servisi\ndocker rm test-servisi\n\n# İsterseniz çalışırken tek komutta zorla silme:\ndocker rm -f test-servisi",
          "# 1) List all containers and their status\ndocker ps -a\n\n# 2) Stop and remove (example: test-service)\ndocker stop test-service\ndocker rm test-service\n\n# Or force-remove in one command while running:\ndocker rm -f test-service"
        )),

        HH(T("3. Yöntem: Docker Compose ile kurulmuş servisleri silme", "Method 3: Remove a Docker Compose service")),
        P(T(
          "Bir servis 'docker-compose.yml' dosyası ile kurulduysa (birden fazla konteyner ve ortak ağ içerebilir), tüm yığını tek seferde temizlemek için Compose klasörüne gidip 'down' komutunu kullanın. Klasörün yerini bilmiyorsanız 'docker inspect' ile doğrudan öğrenebilirsiniz:",
          "If a service was deployed via 'docker-compose.yml' (which may include multiple containers and networks), navigate to its Compose directory and run 'down'. If you don't remember the directory, inspect the container label:"
        )),
        C(T(
          "# Konteynerin hangi klasördeki Compose dosyasından geldiğini bul:\ndocker inspect --format '{{index .Config.Labels \"com.docker.compose.project.working_dir\"}}' KONTEYNER_ADI\n\n# O klasöre gir ve verileri KORUYARAK servisi sil:\ncd /bulunan/klasor/yolu\ndocker compose down\n\n# DİKKAT: Verileri (named volume) de tamamen silmek istersen '-v' ekle:\ndocker compose down -v",
          "# Find the Compose project directory for a container:\ndocker inspect --format '{{index .Config.Labels \"com.docker.compose.project.working_dir\"}}' CONTAINER_NAME\n\n# Enter that folder and remove the service while KEEPING data:\ncd /path/to/compose/dir\ndocker compose down\n\n# CAUTION: Add '-v' only if you also want to delete named volumes/data:\ndocker compose down -v"
        )),

        HH(T("4. Kalan imaj, volume ve disk alanını temizleme", "4. Clean up leftover images, volumes & disk space")),
        P(T(
          "Konteyneri sildikten sonra indirilmiş imaj dosyaları hâlâ diskte yer kaplar. İmajları [[#services|Servisler sayfası]]ndaki 'Docker temizliği' düğmesiyle tek tıkla temizleyebilir veya Terminal'den seçerek silebilirsiniz:",
          "After removing a container, its downloaded image stays on disk. You can clean unused images with one click via 'Docker cleanup' on the [[#services|Services page]], or selectively from the Terminal:"
        )),
        C(T(
          "# Docker'ın ne kadar yer kapladığını gör\ndocker system df\n\n# Yüklü imajları listele ve kullanılmayan bir imajı sil\ndocker images\ndocker image rm IMAJ_ADI_VEYA_ID\n\n# Kullanılmayan tüm eski imajları ve build önbelleğini temizle (verilere dokunmaz)\ndocker image prune -a\n\n# İsimli volume'ları listele ve gereksiz olanı sil (DİKKAT: veri kalıcı silinir!)\ndocker volume ls\ndocker volume rm VOLUME_ADI",
          "# Check Docker disk usage\ndocker system df\n\n# List images and remove an unused image\ndocker images\ndocker image rm IMAGE_NAME_OR_ID\n\n# Prune all unused images (does not touch volumes)\ndocker image prune -a\n\n# List named volumes and delete a specific one (CAUTION: permanent data loss!)\ndocker volume ls\ndocker volume rm VOLUME_NAME"
        )),

        W(T(
          "Güvenlik uyarısı: 'caddy' (HTTPS ters vekil), 'adguardhome' (ağ DNS'i) ve 'tailscale' (uzak VPN erişimi) gibi altyapı konteynerlerini silerseniz panele veya internete erişiminiz kesilebilir. Ayrıca 'docker volume rm' veya 'docker compose down -v' komutları veritabanı ve dosyaları geri dönüşsüz siler; işlem öncesi [[#backups|Yedekler sayfası]]ndan yedek almanız önerilir.",
          "Safety warning: deleting infrastructure containers like 'caddy' (HTTPS proxy), 'adguardhome' (LAN DNS), or 'tailscale' (remote VPN) can cut off access to the panel or internet. Also, 'docker volume rm' and 'docker compose down -v' permanently erase databases and files—take a backup from the [[#backups|Backups page]] first."
        )),
      ],
    });
  }
  if (typeof GUIDE_EN !== "undefined") {
    GUIDES.push({
      id: "bildirimler",
      group: "tech",
      title: T("Bildirimler: Telegram botu, ntfy ve Webhook kurulumu", "Notifications: Telegram bot, ntfy & Webhook setup"),
      tags: "bildirim bildirimler telegram bot botfather chat id sohbet kimligi ntfy webhook esik sessiz saatler haftalik ozet giris ssh notifications alerts quiet hours digest",
      blocks: [
        P(T(
          "NextLoom; disk, sıcaklık, bellek ve Kara Kutu yavaşlama uyarılarını, yeni IP'den panel/SSH girişlerini, otomatik güncelleme sonuçlarını, UPS pil kesintilerini ve haftalık özetleri telefonunuza gönderebilir. Tüm ayarlar [[#settings|Ayarlar sayfası]]ndaki 'Uyarı eşikleri ve bildirimler' kartından yapılır ve kaydetmek/test etmek için panel parolanız sorulur.",
          "NextLoom can send disk, temperature, memory, and Black Box slowdown alerts, new-IP panel/SSH logins, auto-update results, UPS battery events, and weekly summaries to your phone. Configure everything under 'Alert thresholds and notifications' on the [[#settings|Settings page]]; saving and testing require your panel password."
        )),
        IMG("kBildirim", T(
          "Eşik aşılınca veya önemli bir olay oluşunca panel seçtiğiniz kanala bildirim gönderir.",
          "When a threshold is crossed or a key event occurs, the panel notifies your chosen channel."
        )),

        HH(T("1. Yöntem: Telegram Botu ve İki Yönlü Komutlar (Adım Adım)", "Method 1: Telegram Bot & Two-Way Commands (Step by Step)")),
        P(T(
          "Telegram kanalını seçerseniz hem telefonunuza anlık uyarılar alırsınız hem de isteğe bağlı iki yönlü bot komutlarıyla sunucuyu doğrudan Telegram sohbetinden sorgulayıp yönetebilirsiniz. Router'da port açmanız gerekmez.",
          "With Telegram you receive instant phone alerts and can optionally query and control the server directly from Telegram chat using two-way bot commands. No router port forwarding is needed."
        )),
        S([
          T("Telegram uygulamasında resmi '@BotFather' hesabını açın ve '/newbot' komutunu gönderin.", "Open '@BotFather' in Telegram and send '/newbot'."),
          T("Botunuza bir görünen ad verin (örn. 'Ev Sunucusu'), ardından sonu 'bot' ile biten benzersiz bir kullanıcı adı yazın (örn. 'ev_nextloom_bot').", "Enter a display name (e.g. 'Home Server'), then a unique username ending in 'bot' (e.g. 'home_nextloom_bot')."),
          T("@BotFather size '123456789:AAH...' biçiminde bir API Token verecektir; bunu kopyalayın ve kimseyle paylaşmayın.", "@BotFather replies with an API token like '123456789:AAH...'; copy it and keep it secret."),
          T("BotFather'ın verdiği 't.me/...' bağlantısına dokunup bota 'Start' (/start) diyerek ilk mesajı gönderin. Botu başlatmazsanız Telegram size mesaj atmasına izin vermez.", "Tap the 't.me/...' link BotFather sent and press 'Start' (/start). Telegram blocks bots from messaging you until you start them first."),
          T("Sohbet kimliğinizi (Chat ID) öğrenin: En kolay yol olarak Telegram'da '@userinfobot'a '/start' yazıp 'Id:' yanındaki KENDİ kullanıcı numaranızı alın; ya da bota mesaj attıktan sonra tarayıcıda/Terminal'de aşağıdaki Telegram API adresini açıp '\"chat\":{\"id\": ...}' sayısını kopyalayın. Önemli: Buraya botun ID'si değil, sizin kendi kullanıcı ID'niz yazılır (özel sohbette sohbet kimliği sizin kendi ID'nizdir; botlar kendine mesaj gönderemez). Grup bildirimi için botu gruba ekleyip eksi ('-100...') ile başlayan grup ID'sini alın.", "Find your Chat ID: either message '/start' to '@userinfobot' and copy YOUR OWN numeric 'Id:', or after messaging your bot open the Telegram API URL below and read '\"chat\":{\"id\": ...}'. Important: enter YOUR OWN user ID, NOT the bot's ID (in a private chat your user ID is the chat ID; bots cannot message themselves). For a group, add the bot to the group, send a message, and use the negative group ID ('-100...')."),
          T("[[#settings|Ayarlar sayfası]] > 'Uyarı eşikleri ve bildirimler' bölümünde Bildirim kanalı olarak 'Telegram' seçin; Token ve Sohbet kimliği kutularını doldurun.", "On the [[#settings|Settings page]] > 'Alert thresholds and notifications', pick 'Telegram' and paste your Token and Chat ID."),
          T("İsterseniz 'İki yönlü Telegram bot komutları' kutusunu işaretleyin, panel parolanızı yazıp 'Kaydet'e, ardından 'Test gönder'e basın.", "Optionally check 'Two-way Telegram bot commands', enter your panel password, click 'Save', then click 'Send test'."),
        ]),
        C(T(
          "# Bota Start dedikten sonra Chat ID öğrenmek için (TOKEN yerine kendi token'ınızı yazın):\ncurl -s \"https://api.telegram.org/botTOKEN/getUpdates\"",
          "# After pressing Start on your bot, fetch your Chat ID (replace TOKEN):\ncurl -s \"https://api.telegram.org/botTOKEN/getUpdates\""
        )),
        N(T(
          "Token bir kez kaydedildikten sonra kutuda gizlilik için '(kayıtlı; değiştirmek için yazın)' yazar. Diğer ayarları değiştirirken token kutusunu boş bırakırsanız mevcut token korunur.",
          "Once saved, the token field shows '(saved; type to change)'. Leave it blank when updating other settings to keep the saved token."
        )),

        HH(T("Telegram Bot Komutları ve Yetkilendirme", "Telegram Bot Commands & Authorization")),
        P(T(
          "Bot güvenliği gereği yalnızca ayarladığınız 'Telegram sohbet kimliği'nden gelen mesajları işler; Telegram'daki başka kişilerin gönderdiği komutlar tamamen yok sayılır.",
          "For security, the bot only accepts commands from your configured 'Telegram chat ID'; messages from any other Telegram user are ignored."
        )),
        D([
          ["/yardim", T("Kullanılabilir tüm bot komutlarını listeler (/start veya /help de çalışır).", "Lists all available bot commands (/start and /help also work).")],
          ["/durum", T("CPU, disk bekleme (iowait), RAM, disk doluluğu, sıcaklık ve çalışma süresini gösterir (/status).", "Reports CPU, iowait, RAM, disk usage, temperature, and uptime (/status).")],
          ["/uyarilar", T("O anda etkin olan panel uyarılarını seviyesiyle birlikte listeler (/alerts).", "Lists active panel alerts with severity (/alerts).")],
          ["/servisler", T("Sunucudaki Docker konteynerlerinin çalışma durumunu özetler (/services).", "Lists Docker container states (/services).")],
          ["/yedekle", T("Arka planda yeni bir sunucu yedeği başlatır (/backup).", "Triggers a new server backup in the background (/backup).")],
          ["/guncelle", T("Sistem paketlerini (apt) günceller; parametre almaz ve panel parolası sormaz. Bitince sonucu yazar. Servisleri güncellemez, sunucuyu yeniden başlatmaz; gerekiyorsa haber verir (/update).", "Updates system packages (apt); takes no parameter and does not ask for the panel password. Sends the result when finished. It does not update services or reboot the server, but tells you if a reboot is needed (/update).")],
          [T("/yeniden_baslat <ad>", "/yeniden_baslat <name>"), T("Belirtilen Docker konteynerini yeniden başlatır (örn. /yeniden_baslat jellyfin). Güvenlik için 'caddy', 'adguardhome' ve 'tailscale' Telegram üzerinden yeniden başlatılamaz.", "Restarts a container (e.g. /yeniden_baslat jellyfin). 'caddy', 'adguardhome', and 'tailscale' are protected from remote restart.")],
        ]),

        HH(T("2. Yöntem: ntfy Kurulumu (Hesapsız Hızlı Başlangıç veya Kendi Sunucunuz)", "Method 2: ntfy Setup (Quick Public or Self-Hosted)")),
        P(T(
          "ntfy, telefonunuza anlık bildirim yollayan hafif bir bildirim servisidir. İsterseniz ücretsiz genel ntfy.sh sunucusunu kullanabilir, isterseniz tamamen ev ağınızda çalışan kendi ntfy sunucunuzu kurabilirsiniz.",
          "ntfy is a lightweight push notification service. You can use the free public ntfy.sh server or host your own ntfy instance locally inside NextLoom."
        )),
        HH(T("Seçenek A: Genel ntfy.sh ile 1 dakikada kurulum", "Option A: Quick 1-minute setup with public ntfy.sh")),
        S([
          T("Telefonunuza ntfy uygulamasını kurun (Android / iPhone) ve '+' düğmesine basın.", "Install the ntfy app on your phone (Android / iPhone) and tap '+'."),
          T("Kimsenin tahmin edemeyeceği uzun bir konu (topic) adı yazıp abone olun (örn. 'nextloom-ev-9x4k2m').", "Enter a hard-to-guess topic name and subscribe (e.g. 'nextloom-home-9x4k2m')."),
          T("NextLoom'da Ayarlar > Uyarı eşikleri ve bildirimler altında Bildirim kanalı = 'ntfy', adres = 'https://ntfy.sh/nextloom-ev-9x4k2m' yapıp Kaydet ve Test gönder deyin.", "In NextLoom Settings > Notifications set channel = 'ntfy' and URL = 'https://ntfy.sh/nextloom-home-9x4k2m', then Save and Send test."),
        ]),
        W(T(
          "Genel ntfy.sh üzerinde konu adını bilen herkes mesajları okuyabilir. Bu yüzden konu adını mutlaka uzun ve rastgele seçin.",
          "On public ntfy.sh, anyone who guesses the topic name can read messages—always choose a long, random topic name."
        )),
        HH(T("Seçenek B: Kendi sunucunuzda yerel ntfy (Uygulamalar kataloğu)", "Option B: Self-hosted local ntfy (Apps catalog)")),
        S([
          T("[[#apps|Uygulamalar sayfası]]ndan 'ntfy' uygulamasını 'Kur' ile yükleyin (Caddy üzerinden HTTPS ile 18200+ portunda açılır).", "Install 'ntfy' from the [[#apps|Apps page]] (exposed over Caddy HTTPS on port 18200+)."),
          T("Telefon uygulamasının kendi HTTPS sertifikanızı kabul etmesi için önce [[sertifika|Sertifika güveni]] rehberiyle Caddy kök sertifikasını telefona kurun.", "Install the Caddy root certificate on your phone first ([[sertifika|Certificate trust]]) so the mobile app trusts your local HTTPS."),
          T("ntfy telefon uygulamasında 'Use another server' seçeneğine sunucunun adresini (örn. https://{ip}:18200) yazıp bir konu adına abone olun.", "In the ntfy phone app choose 'Use another server', enter https://{ip}:18200 (the installed app port), and subscribe to a topic."),
          T("NextLoom Ayarlar'da adres kutusuna tam konu adresini yazın (örn. https://{ip}:18200/sunucu-uyari), Kaydet ve Test gönder deyin.", "In NextLoom Settings enter the full topic URL (e.g. https://{ip}:18200/server-alerts), Save, and click Send test."),
        ]),

        HH(T("3. Yöntem: Genel Webhook (n8n, Home Assistant ve Özel Otomasyonlar)", "Method 3: Generic Webhook (n8n, Home Assistant & Custom Receivers)")),
        P(T(
          "Kendi otomasyon sunucunuza (n8n, Node-RED, Home Assistant webhook vb.) bildirim aktarmak için 'Genel webhook' kanalını seçin. NextLoom hedef adrese şu JSON gövdesiyle HTTP POST isteği gönderir:",
          "To forward alerts to your own automation endpoint (n8n, Node-RED, Home Assistant webhook, etc.), pick 'Generic webhook'. NextLoom sends an HTTP POST with this JSON body:"
        )),
        C("{\n  \"title\": \"sunucu-adi: Uyarı Başlığı\",\n  \"text\": \"Ayrıntı mesajı\"\n}"),
        N(T(
          "Güvenlik (SSRF koruması) gereği adres 'http://' veya 'https://' ile başlamalı, kullanıcı:parola içermemeli ve '127.0.0.1' / 'localhost' / '169.254.x.x' olmamalıdır; sunucunun yerel ağ IP'sini ({ip}) kullanın. Yerel ağdaki kendi hedeflerinizde özel CA sertifikaları için TLS doğrulaması otomatik olarak atlanır.",
          "For SSRF safety, URLs must start with 'http://' or 'https://', contain no embedded credentials, and cannot target '127.0.0.1', 'localhost', or '169.254.x.x'—use the server LAN IP ({ip}). Self-signed certs on private LAN targets are accepted automatically."
        )),

        HH(T("Eşikler, Sessiz Saatler, Giriş Bildirimi ve Haftalık Özet", "Thresholds, Quiet Hours, Login Alerts & Weekly Digest")),
        D([
          [T("Uyarı ve kritik eşikler", "Alert & critical thresholds"), T("Disk (varsayılan %80 / %90), Sıcaklık (75 °C / 85 °C) ve Bellek (%92). Uyarı eşiği kritik eşikten küçük olmalıdır. Uyarı döngüsü 120 sn'de bir çalışır ve aynı sorun için 6 saatte bir bildirim yollar; sorun düzelirse sayaç sıfırlanır.", "Disk (default 80% / 90%), Temperature (75 °C / 85 °C), and Memory (92%). Warning thresholds must be lower than critical ones. Checks run every 120s with a 6-hour cooldown per alert (resets once resolved).")],
          [T("Kara Kutu eşikleri", "Black Box thresholds"), T("CPU (%85), Disk bekleme / iowait (%25), Düşük boş RAM (%8), En az süre (120 sn) ve Saklama süresi (30 gün). Yavaşlama veya OOM oluşunca suçlu süreç adıyla birlikte bildirim gönderilir.", "CPU (85%), Disk iowait (25%), Low free RAM (8%), Min duration (120s), and Retention (30 days). Slowdowns and OOM events notify with the culprit process.")],
          [T("Sessiz saatler", "Quiet hours"), T("Belirlediğiniz saat aralığında (varsayılan 23:00–08:00) yalnızca kritik olmayan ('warn') uyarılar ve normal olaylar susturulur; kritik ('bad') alarmlar, yeni IP giriş uyarıları ve haftalık özet yine de hemen gönderilir.", "Between the configured hours (default 23:00–08:00), non-critical warnings are muted while critical ('bad') alerts, new-IP login alerts, and weekly summaries still send immediately.")],
          [T("Yeni IP giriş bildirimi", "New-IP login alert"), T("Daha önce görülmemiş bir IP'den panele (son 30 gün) veya SSH ile sunucuya giriş yapıldığında IP ve cihaz/kullanıcı bilgisiyle anında acil bildirim gönderir.", "Sends an urgent notification when a panel login (30-day history) or SSH login occurs from a previously unseen IP address.")],
          [T("Haftalık özet raporu", "Weekly summary report"), T("Seçtiğiniz gün ve saatte çalışma süresini, disk durumunu, son yedeği ve yedek denemesini, haftanın kesintilerini, bekleyen güncellemeleri ve etkin uyarıları gönderir. Beklemeden görmek için Özeti şimdi gönder düğmesini kullanın.", "Sends uptime, disk state, the last backup and backup test, outages of the week, pending updates and active alerts at your chosen weekday and hour. Use Send summary now to see it right away.")],
        ]),

        HH(T("Sorun Giderme", "Troubleshooting")),
        L([
          T("'Test gönder' HTTP 400/403 hatası veriyorsa: Telegram'da bota '/start' deyip konuşmayı başlatmamış olabilirsiniz veya Chat ID yanlıştır.", "If 'Send test' returns HTTP 400/403 on Telegram: make sure you pressed '/start' in the bot chat first and double-check the numeric Chat ID."),
          T("Bot komutlarınıza yanıt vermiyorsa: Bildirim kanalı olarak 'Telegram' seçili, 'İki yönlü Telegram bot komutları' işaretli ve Kaydet'e basılmış olmalı; komutları da kayıtlı aynı sohbetten göndermelisiniz.", "If bot commands don't reply: verify channel is 'Telegram', 'Two-way Telegram bot commands' is checked and saved, and you're messaging from the exact authorized Chat ID."),
          T("Uyarı tetiklenmiyor veya gecikiyorsa: Eşikler çok yüksek olabilir; geçici olarak disk uyarı eşiğini düşürüp 2 dakika içinde test edebilir veya Etkinlik sayfasında 'bildirim.hata' kaydı olup olmadığına bakabilirsiniz.", "If alerts don't fire: thresholds may never be crossed (temporarily lower a threshold and wait 2 minutes to verify), or check the Activity page for 'bildirim.hata' entries."),
        ]),
      ],
    });

    GUIDES.push({
      id: "ileri-ozellikler",
      group: "tech",
      title: "İleri özellikler: 2FA, UPS, Şifreli Yedek ve Bot",
      tags: "2fa totp ups pil sarj siniri docker exec compose domain local telegram bot sifreli yedek cron ssh",
      blocks: [
        ["p", "NextLoom; dizüstü ev sunucusu koruması, iki faktörlü doğrulama, şifreli yedekleme ve iki yönlü uzaktan kontrol araçlarını yerleşik olarak sunar:"],
        ["ul", [
          "İki Faktörlü Doğrulama (2FA / TOTP): Ayarlar > İki faktörlü doğrulama bölümünden Google Authenticator/Bitwarden ile QR kod tarayıp açabilirsiniz. Üretilen tek kullanımlık kurtarma kodlarını güvenli bir yere kaydedin.",
          "Dizüstü / UPS Pil Koruması: Sistem > Donanım ve UPS pil koruması bölümünde elektrik kesilince uyarı, pil %80 şarj tavanı (pil şişmesini önler), kapak kapanınca uykuya geçmeme ve düşük pilde otomatik güvenli kapatma ayarlanabilir.",
          "Dosya Yöneticisi ve Paylaşım: Dosyalar sayfasında medya önizleme, metin dosyası düzenleme, çoklu Zip indirme, arşiv açma ve süreli/parolalı paylaşım bağlantısı (QR kodlu) bulunur. Dosya ve klasörleri fareyle bir klasörün, yol çubuğundaki bir adın ya da bir disk kutusunun üzerine sürükleyip taşıyabilir (Ctrl basılıysa kopyalayabilir), bilgisayarınızdan dosya ve klasör sürükleyip yükleyebilirsiniz ('Klasör yükle' düğmesi de var). Liste, sıkı liste ve ızgara görünümleri; ada, boyuta, tarihe ve türe göre sıralama; tür süzgeci ve gizli dosya anahtarı vardır. Shift ile aralık, Ctrl ile tek tek seçersiniz; sağ tık menüsü ile Ctrl+A, Esc, Delete, F2, Enter ve Backspace kısayolları çalışır. Aynı adlı öğe varsa üzerine yaz, atla ya da ikisini de tut seçeneği sorulur.",
          "Konteyner Kabuğu ve Yerel Alan Adları: Servisler sayfasında kartın ayarlar simgesinden çalışan herhangi bir konteynere 'Kabuk' ile bağlanabilir, 'Detay / Ayar'dan önceki imaja geri dönebilir (rollback) ve 'Alan adı' ile servisi https://jellyfin.ev gibi bir adla açabilirsiniz. Servisler sayfasının altındaki 'Yerel alan adları' kartı bütün servis ve uygulamalara tek seferde ad verir; AdGuard Home kuruluysa DNS kaydı da eklenir.",
          "İki Yönlü Telegram Botu: Ayarlar > Uyarı eşikleri ve bildirimler altında bot komutlarını açarsanız /durum, /uyarilar, /servisler, /yedekle, /guncelle ve /yeniden_baslat komutlarıyla Telegram'dan sunucuyu yönetebilirsiniz.",
          "Şifreli Yedekleme ve Medya Eşitleme: Yedekler sayfasından yedekleri AES-256 ile şifreleyebilir ve büyük photos/downloads klasörlerini harici USB diske rsync ile artımlı kopyalayabilirsiniz.",
        ]],
      ],
    });
  }
  if (typeof GUIDE_EN !== "undefined") {
    GUIDE_EN["ileri-ozellikler"] = {
      title: "Advanced features: 2FA, UPS, Encrypted Backups & Bot",
      tags: "2fa totp ups battery charge limit docker exec compose domain local telegram bot encrypted backup cron ssh",
      tx: [
        "NextLoom includes built-in protection for laptop home servers, two-factor authentication, encrypted backups, and two-way remote control:",
        [
          "Two-Factor Authentication (2FA / TOTP): Enable it in Settings > Two-factor authentication by scanning the QR code with an authenticator app. Store the generated one-time recovery codes safely.",
          "Laptop / UPS Battery Protection: In System > Hardware and UPS battery protection you can configure AC-loss alerts, an 80% charge limit, lid-close ignore, and automatic safe shutdown at low battery.",
          "File Manager & Sharing: Preview media and PDFs, edit text/config files, download multiple items as Zip, extract archives, and create expiring/password-protected share links with QR codes. Drag files and folders with the mouse onto a folder, a name in the path bar or a disk box to move them (hold Ctrl to copy), and drag files and folders from your computer to upload them (there is also an 'Upload folder' button). Choose list, compact or grid view, sort by name, size, date or type, filter by type and toggle hidden files. Shift selects a range and Ctrl picks single items; the right-click menu and the Ctrl+A, Esc, Delete, F2, Enter and Backspace shortcuts work. When a name already exists you are asked to overwrite, skip or keep both.",
          "Container Shell & Local Domains: From the card's settings icon open a shell inside running containers, roll back to the previous image in Details, and map local .local or custom domains over Caddy HTTPS.",
          "Two-Way Telegram Bot: Enable bot commands in Settings > Notifications to run /durum, /uyarilar, /servisler, /yedekle, /guncelle, and /yeniden_baslat directly from your authorized Telegram chat.",
          "Encrypted Backups & Media Sync: Encrypt backups with AES-256 (.tar.gz.enc) and incrementally rsync large photos/downloads folders to an external USB drive.",
        ],
      ],
    };
  }
})();
