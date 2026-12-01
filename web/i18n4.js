"use strict";
/* Ingilizce sozluk: Yardim sayfasi cizimlerindeki etiketler. */
Object.assign(EN, {
  "İnternet": "Internet", "Telefon / Tablet": "Phone / Tablet", "tarayıcı": "browser", "Evin dışı": "Outside home", "Tailscale ile": "via Tailscale", "HTTPS ters vekil": "HTTPS reverse proxy", "API + arayüz (systemd)": "API + interface (systemd)",
  "servisler": "services", "dosyalar": "files", "Panel yalnızca sunucuda 127.0.0.1'i dinler; dışarıya yalnızca Caddy açar.": "The panel listens only on 127.0.0.1 on the server; only Caddy opens to the outside.",
  "Cihazlarınız": "Your devices", "telefon, PC, TV": "phone, PC, TV", "DNS sorgusu :53": "DNS query :53", "temiz alan adı": "clean domain", "reklam / izleyici": "ad / tracker", "şifreli DNS (DoH)": "encrypted DNS (DoH)",
  "Engellendi": "Blocked", "yanıt verilmez": "no answer", "Telefonunuz": "Your phone", "Tailscale uygulaması": "Tailscale app", "Dizüstü bilgisayar": "Laptop", "Tailscale ağı": "Tailscale network", "şifreli (WireGuard)": "encrypted (WireGuard)",
  "Sunucu": "Server", "tailscale konteyneri": "tailscale container", "Router'da port açmanız gerekmez.": "You do not need to open a port on the router.", "vaultwarden, caddy...": "vaultwarden, caddy...",
  "son N yedek": "last N backups", "İndir (parola)": "Download (password)", "Harici disk / bulut": "External disk / cloud", "3-2-1 kuralı: 3 kopya": "3-2-1 rule: 3 copies",
  "36 - 48 (önerilen)": "36 - 48 (recommended)", "52 - 144: DFS (radar algılanırsa kanal değişir)": "52 - 144: DFS (the channel changes if radar is detected)", "5 GHz kanal numaraları. Kopmalar sıksa router'da kanalı DFS dışına sabitleyin.": "5 GHz channel numbers. If disconnects are frequent, pin the router's channel outside DFS.",
  "Parola  ••••••••••": "Password  ••••••••••", "Güvenlik Uyarısı": "Security Warning", "Bu sertifika yetkilisinden (Caddy Local Authority) gelen": "You are about to install a certificate from this", "bir sertifikayı yüklemek üzeresiniz.": "certificate authority (Caddy Local Authority).",
  "Bu bilgisayar": "This PC", "Her gün": "Every day", "Yerel Disk (C:)": "Local Disk (C:)", "Yerel Disk (D:)": "Local Disk (D:)", "Sürücü {ip} üzerinden bağlanır": "The drive connects through {ip}", "Kablo adresi (169.254...) yerine LAN adresini kullanın.": "Use the LAN address instead of the cable address (169.254...).",
  "Tarayıcı": "Browser", "Uzak Ekran sekmesi": "Remote Screen tab", "köprü": "bridge", "monitördeki masaüstü (:0)": "desktop on the monitor (:0)",
  "Donanım": "Hardware", "Dizüstü bilgisayar: işlemci, bellek, disk, ağ kartı": "Computer: processor, memory, disk, network card", "İşletim sistemi": "Operating system", "Linux Mint: sürücüler, ağ, kullanıcılar, güvenlik duvarı": "Linux: drivers, network, users, firewall",
  "Uygulamaları yalıtılmış konteynerlerde çalıştırır": "Runs apps in isolated containers", "AdGuard, Jellyfin, Vaultwarden, Samba...": "AdGuard, Jellyfin, Vaultwarden, Samba...", "Erişim": "Access", "yukarı çıkıldıkça kullanıcıya yaklaşır": "the higher you go, the closer to the user",
  "internet operatörü": "internet provider", "192.168.1.1 (ağ geçidi + DHCP)": "192.168.1.1 (gateway + DHCP)", "{ip} + portlar": "{ip} + ports", "Telefon": "Phone", "192.168.1.x (DHCP)": "192.168.1.x (DHCP)",
  "1. hafta": "Week 1", "2. hafta": "Week 2", "3. hafta": "Week 3", "4. hafta": "Week 4", "Temel": "Basics", "yedek + parola": "backup + password", "DNS + sabit IP": "DNS + fixed IP", "katalogdan kur": "install from the catalog", "Dayanıklılık": "Resilience", "izleme + test": "monitoring + test",
  "Sunucu bozuldu": "Server broke", "disk/işletim sistemi": "disk/operating system", "Yeni kurulum": "Fresh install", "Yedeği aç": "Extract backup",
  "Bilgi": "Info", "Uygulamalar Docker ile kendi klasörlerinde çalışır ve HTTPS ile erişime açılır. Kurulum sırasında Caddy birkaç saniye yeniden başlar. Sunucunuzun belleği sınırlıdır; her kartta tahmini bellek ihtiyacı yazar.": "Apps run with Docker in their own folders and are opened for access over HTTPS. Caddy restarts for a few seconds during installation. Your server's memory is limited; each card shows the estimated memory need.", "Düzenle": "Edit", "İzlemeyi düzenle": "Edit monitor", "Yedek saati": "Backup time", "Otomatik yedekle, her gece saat": "Back up automatically every night at", "Saat 0-23 arasında olmalı.": "The hour must be between 0 and 23.", "Önce basit olanı deneyin.": "Try the simple thing first.",
});

Object.assign(EN, {
  "Kopyala": "Copy", "Yapıştır": "Paste", "Tümünü seç": "Select all", "Çıktıyı kopyala": "Copy output", "Çıktıyı indir": "Download output", "Temizle": "Clear", "Seçince kopyala": "Copy on select",
  "Seçili metni panoya kopyalar (Ctrl+Shift+C)": "Copies the selected text to the clipboard (Ctrl+Shift+C)", "Panodaki metni terminale yapıştırır (Ctrl+Shift+V)": "Pastes the clipboard text into the terminal (Ctrl+Shift+V)",
  "Ekrandaki ve geçmişteki tüm metni seçer": "Selects all text on screen and in history", "Terminal çıktısının tamamını panoya kopyalar": "Copies the whole terminal output to the clipboard",
  "Terminal çıktısını .txt dosyası olarak indirir": "Downloads the terminal output as a .txt file", "Ekranı temizler": "Clears the screen", "Yazıyı küçült": "Smaller text", "Yazıyı büyüt": "Larger text",
  "Fareyle seçtiğiniz metin otomatik panoya kopyalanır": "Text you select with the mouse is copied to the clipboard automatically", "Terminal araçları": "Terminal tools",
  "Önce fareyle metin seçin": "Select some text with the mouse first", "Pano boş": "Clipboard is empty", "Tüm çıktı kopyalandı": "Whole output copied",
  "Tarayıcı panoyu okumaya izin vermedi: Ctrl+V ile yapıştırın": "The browser did not allow reading the clipboard: paste with Ctrl+V",
});

Object.assign(EN, {
  "Boşta otomatik yeniden başlatma": "Automatic restart when idle", "Otomatik yeniden başlatma açık": "Automatic restart enabled",
  "Seçtiğiniz gün ve saatte sunucu kullanımda değilse yeniden başlatılır. Kullanımdaysa beklenir ve boşalır boşalmaz yeniden başlatılır. Kullanım: açık terminal, SSH/RDP/VNC bağlantısı, Samba'da açık dosya, yoğun işlemci ya da ağ trafiği, yedekleme veya güncelleme.":
    "At the day and time you choose, the server is restarted if it is not in use. If it is in use, it waits and restarts as soon as it is free. In use means: an open terminal, an SSH/RDP/VNC connection, an open file on Samba, heavy CPU or network traffic, a backup or an update.",
  "Pzt": "Mon", "Sal": "Tue", "Çar": "Wed", "Per": "Thu", "Cum": "Fri", "Cmt": "Sat", "Paz": "Sun", "Saat": "Time", "Boşta kalma süresi (dakika)": "Idle time before restart (minutes)",
  "Yalnızca güncelleme yeniden başlatma istiyorsa": "Only if an update needs a restart", "Bekleyeni iptal et": "Cancel pending restart", "Bekleyen yeniden başlatma iptal edildi": "Pending restart cancelled",
  "Sunucu 1 dakika içinde yeniden başlıyor": "The server restarts within 1 minute", "Yeniden başlatma bekliyor": "Restart is waiting", "Kapalı.": "Off.",
  "Disk şifrelemesi (LUKS) kullanıyorsanız açılışta parola istenir; bu durumda otomatik yeniden başlatma kullanmayın.": "If you use disk encryption (LUKS), a password is asked at boot; do not use automatic restart in that case.",
  "Panel terminali açık": "Panel terminal is open", "Paket güncellemesi (apt) çalışıyor": "Package update (apt) is running", "Yedekleme sürüyor": "Backup in progress", "İşlemci yoğun": "CPU is busy",
  "Samba'da açık dosya var": "Open file on Samba", "Otomatik yeniden başlatma ayarı": "Automatic restart setting", "Otomatik yeniden başlatma bekliyor": "Automatic restart waiting", "Otomatik yeniden başlatma başladı": "Automatic restart started",
  "Otomatik yeniden başlatma iptal": "Automatic restart cancelled", "Otomatik yeniden başlatma atlandı": "Automatic restart skipped",
});
EN_PATTERNS.push(
  [/^Şu an kullanımda: (.+)$/, (m) => "In use right now: " + m[1].split(", ").map((x) => EN[x] || x.replace(/^(.+) bağlantısı \((\d+)\)$/, "$1 connection ($2)").replace(/^Ağ trafiği yüksek \((.+)\)$/, "High network traffic ($1)")).join(", ")],
  [/^Sunucu boşta; (\d+) sn sonra yeniden başlayacak\.$/, (m) => `The server is idle; it restarts in ${m[1]} s.`],
  [/^Sonraki zamanlanan an: (.+)$/, (m) => `Next scheduled time: ${m[1]}`],
);

Object.assign(EN, {
  "Renk şeması": "Color scheme", "İmleç": "Cursor", "Blok": "Block", "Çubuk": "Bar", "Alt çizgi": "Underline", "İmleç yanıp sönsün": "Blinking cursor", "Yazı tipi": "Font", "Sistem (varsayılan)": "System (default)",
  "Açık": "Light", "Tam ekran": "Fullscreen", "Terminali tam ekran yapar (Esc ile çıkılır)": "Makes the terminal fullscreen (press Esc to exit)", "Terminal görünümü": "Terminal appearance", "Özel tuşlar": "Special keys",
  "Sonraki harfle birlikte Ctrl olarak gönderilir": "Sent as Ctrl together with the next letter", "Sonraki tuşla birlikte Alt olarak gönderilir": "Sent as Alt together with the next key",
  "Çalışan komutu durdurur (Ctrl+C)": "Stops the running command (Ctrl+C)", "Oturumu kapatır / giriş sonu (Ctrl+D)": "Ends the session / end of input (Ctrl+D)", "Komutu arka plana atar (Ctrl+Z)": "Suspends the command (Ctrl+Z)", "Ekranı temizler (Ctrl+L)": "Clears the screen (Ctrl+L)",
  "Tam ekran açılamadı": "Could not open fullscreen", "Tam ekran bu tarayıcıda desteklenmiyor": "Fullscreen is not supported in this browser",
  "Tarayıcı panoyu okumaya izin vermedi: Ctrl+Shift+V ile yapıştırın": "The browser did not allow reading the clipboard: paste with Ctrl+Shift+V",
});

Object.assign(EN, {
  "Parola": "Password", "Kapat": "Close", "Bu oturum": "This session", "Oturum kapatıldı": "Session closed", "Uygulamayı aç": "Open app", "Kullanıcı": "User", "Nereden": "From", "Başlangıç": "Since", "yerel": "local",
  "Uygulamadaki kullanıcı adı": "Username in the app", "Kullanıcı adı gerekli": "Username required", "Parola değiştiriliyor...": "Changing password...", "Değiştir": "Change", "Tür": "Type",
  "Tanımadığınız bir cihaz görürseniz oturumunu kapatın ve panel parolasını değiştirin.": "If you see a device you do not recognise, close its session and change the panel password.",
  "Servis birkaç saniyeliğine durup yeniden başlar.": "The service stops for a few seconds and restarts.", "Parola hemen değişir.": "The password changes immediately.",
  "Samba yeniden oluşturulur ve açık ağ bağlantıları kopar.": "Samba is recreated and open network connections drop.",
  "Bu uygulamanın parolası kendi arayüzünde (profil veya ayarlar sayfası) değiştirilir; panel bu uygulamanın veritabanına güvenli biçimde ulaşamıyor.": "This app's password is changed in its own interface (profile or settings page); the panel cannot safely reach its database.",
  "Jellyfin'i açın: sağ üstte profil simgesi > Profil > Parola.": "Open Jellyfin: profile icon at top right > Profile > Password.",
  "Portainer'ı açın: sol altta kullanıcı adınız > Account > Change password.": "Open Portainer: your username at bottom left > Account > Change password.",
  "Open WebUI'yi açın: sol altta adınız > Ayarlar > Hesap > Parolayı değiştir.": "Open Open WebUI: your name at bottom left > Settings > Account > Change password.",
  "Uptime Kuma'yı açın: sağ üstte profil > Ayarlar > Güvenlik > Parolayı değiştir.": "Open Uptime Kuma: profile at top right > Settings > Security > Change password.",
  "Syncthing'i açın: Eylemler > Ayarlar > Arayüz > GUI Kimlik Doğrulama Kullanıcısı/Parolası.": "Open Syncthing: Actions > Settings > GUI > GUI Authentication User/Password.",
  "Tailscale'in parolası yoktur; hesabınıza tarayıcıdan giriş yapılır (tailscale.com).": "Tailscale has no password; you sign in to your account in the browser (tailscale.com).",
  "Bu servisin ayrı bir parolası yoktur.": "This service has no separate password.", "Caddy'nin parolası yoktur.": "Caddy has no password.",
});
Object.assign(EN, { "Monitör (x11vnc)": "Monitor (x11vnc)", "RDP oturumu (xrdp)": "RDP session (xrdp)", "RDP oturumu": "RDP session", "Ekran kaynağı": "Screen source",
  "Açık bir RDP oturumu yok. Önce bir cihazdan Uzak Masaüstü (RDP) ile bağlanın.": "There is no open RDP session. Connect first from a device with Remote Desktop (RDP).", "Sık sorulan sorular": "Frequently asked questions" });
Object.assign(EN, { "Cihaza sertifika kur (Android / iPhone)": "Install certificate on device (Android / iPhone)", "Sertifikayı indir": "Download certificate", "iPhone / iPad": "iPhone / iPad",
  "Tarayıcının 'bağlantı gizli değil' uyarısını kalıcı olarak kaldırır. Bu genel sertifikadır; özel anahtar sunucuda kalır.": "Permanently removes the browser's 'connection is not private' warning. This is the public certificate; the private key stays on the server.",
  "Parmak izi (SHA-256), kurarken karşılaştırabilirsiniz:": "Fingerprint (SHA-256), which you can compare while installing:", "Güvenlik uyarısı mı alıyorsunuz? Sertifikayı indirin": "Getting a security warning? Download the certificate" });
Object.assign(EN, { "Göster": "Show", "Gizle": "Hide", "Parolayı göster veya gizle": "Show or hide password" });
Object.assign(EN, { "Sıra kaydedildi": "Order saved", "Sıra kaydedilemedi": "Could not save the order", "Sıralamak için sürükleyin": "Drag to reorder" });
Object.assign(EN, { "Cihaz / tarayıcı": "Device / browser", "Adres (IP)": "Address (IP)" });
Object.assign(EN, { "Tümünü aç": "Expand all", "Tümünü kapat": "Collapse all" });
Object.assign(EN, { "Güncellemeleri denetle": "Check for updates", "Servislerin yeni sürümü var mı diye bakar (imaj indirmez)": "Checks whether services have a new version (does not download images)",
  "Yeni sürüm var": "New version available", "Denetleniyor...": "Checking...", "Tüm servisler güncel": "All services are up to date",
  "Aşağıdaki 'İmajı güncelle' düğmesiyle güncelleyebilirsiniz.": "You can update it with the 'Update image' button below.",
  "Bu konteyner docker compose ile yönetilmediği için panelden güncellenemez.": "This container is not managed by docker compose, so the panel cannot update it.",
  "Otomatik güncelleme": "Automatic updates", "Otomatik güncelleme açık": " Automatic updates on", " Otomatik güncelleme açık": " Automatic updates on",
  "Sistem paketlerini (apt) güncelle": " Update system packages (apt)", " Sistem paketlerini (apt) güncelle": " Update system packages (apt)",
  "Otomatik güncellenecek servisler": "Services to update automatically", "docker compose ile yönetilen servis yok.": "No services managed by docker compose.",
  "Otomatik güncelleme şu an çalışıyor": "Automatic update is running now", "Güncelleme bekliyor": "Update pending", "Bekleyen güncelleme iptal edildi": "Pending update cancelled",
  "Seçtiğiniz gün ve saatte, sunucu boştaysa sistem paketleri ve işaretlediğiniz servisler güncellenir. Sunucu kullanımdaysa beklenir (otomatik yeniden başlatmadaki ölçütlerle aynı). Sonuç, bildirim kanalınız varsa telefonunuza gönderilir.": "On the days and time you choose, system packages and the services you tick are updated if the server is idle. If it is in use, it waits (same criteria as automatic restart). If you have a notification channel, the result is sent to your phone.",
  "Yalnızca işaretlediklerinize dokunulur. Veritabanı içeren ya da sık bozulan uygulamaları (örn. Immich) işaretlemeyin; onları sürüm notlarını okuyup Servisler sayfasından elle güncelleyin. Her servis ayrı güncellenir; çok konteynerli bir uygulamada (sunucu + veritabanı gibi) ya tüm parçalarını işaretleyin ya da hiçbirini. Durdurduğunuz servisler başlatılmaz.": "Only the ones you tick are touched. Do not tick apps with databases or that break often (e.g. Immich); update those by hand from the Services page after reading the release notes. Each service is updated on its own; for a multi-container app (such as server + database) tick all of its parts or none. Services you stopped are not started.",
  "İpucu: güncellemeyi yeniden başlatmadan yaklaşık 1 saat önceye koyun (örn. 03:00 güncelleme, 04:00 yeniden başlatma) ve aşağıda 'Yalnızca güncelleme yeniden başlatma istiyorsa' seçeneğini açın. Böylece sunucu yalnızca gerektiğinde yeniden başlar.": "Tip: schedule updates about 1 hour before the restart (e.g. update at 03:00, restart at 04:00) and turn on 'Only if an update requires a restart' below. The server then restarts only when needed.",
  "yeni sürüm var": "new version", "güncel": "up to date", "denetleniyor": "checking", "denetlenemiyor": "cannot check",
  "Görevler": "Tasks", "Canlı": "Live", "Geçmiş": "History", "ara...": "search...",
  "Servise göre": "By service", "Düz liste": "Flat list", "Ağaç": "Tree",
  "Çekirdek iş parçacıklarını göster": "Show kernel threads",
  "Ad": "Name", "Kullanıcı": "User", "Sonlandır": "Terminate", "Zorla sonlandır": "Force kill",
  "Korumalı işlem": "Protected process", "Korumalı işlem — panelden sonlandırılamaz.": "Protected process — cannot be terminated from the panel.",
  "Yavaşlama olayları": "Slowdown events", "Saatlik özet": "Hourly summary",
  "Saat": "Hour", "En çok CPU": "Top CPU", "En çok RAM": "Top RAM", "En çok disk": "Top disk",
  "sürüyor": "ongoing", "bilinmiyor": "unknown", "yetki yok": "no permission",
  "Eşleşen işlem yok.": "No matching processes.",
  "Son 30 günde kaydedilmiş yavaşlama olayı yok.": "No slowdown events recorded in the last 30 days.",
  "Bu gün için saatlik özet yok.": "No hourly summary for this day.",
  "Suçlu kaydı yok.": "No culprits recorded.",
  "Tüm işlemler için Görevler →": "Tasks for all processes →",
  "Bu an için kayıt yok": "No record for this moment",
  "Ayrıntılar": "Details",
  "Öncelik (nice): ": "Priority (nice): ", "İşlemci önceliği:": "CPU priority:",
  "Normal (0)": "Normal (0)", "Düşük (10)": "Low (10)", "Çok düşük (19)": "Very low (19)",
  "Öncelik yalnızca işlemci paylaşımını etkiler; bellek ve disk kullanımını değiştirmez.": "Priority only affects CPU scheduling; it does not limit memory or disk usage.",
  "Korumalı işlem — panelden sonlandırılamaz veya önceliği değiştirilemez.": "Protected process — cannot be terminated or reprioritized from the panel.",
  "Disk dolma tahmini: ": "Disk full forecast: ",
  "Kara kutu CPU eşiği (%)": "Blackbox CPU threshold (%)",
  "Kara kutu disk bekleme eşiği (%)": "Blackbox disk iowait threshold (%)",
  "Kara kutu düşük boş RAM (%)": "Blackbox low free RAM (%)",
  "Kara kutu en az süre (sn)": "Blackbox minimum duration (s)",
  "Kara kutu saklama süresi (gün)": "Blackbox retention (days)",
  "Yer kaplayanlar": "Disk usage analyzer",
  "Zamanlanmış görevler": "Scheduled jobs",
  "↑ Üst klasör": "↑ Parent folder",
  "Yeniden tara": "Rescan",
  "Alt klasör bulunamadı.": "No subdirectories found.",
  "Disk kullanımı okunamadı.": "Could not read disk usage.",
  "Disk kullanımı okunamadı veya zaman aşımına uğradı.": "Could not read disk usage or timed out.",
  "Klasörü tara": "Scan folder",
  "Diski yormamak için otomatik tam tarama yapılmaz; incelemek istediğiniz klasöre veya 'Klasörü tara' düğmesine tıklayın.": "Automatic full-disk scans are skipped to avoid disk load; click a folder or 'Scan folder' to inspect.",
  "Kısmi sonuç (bazı klasörler zaman aşımı veya izin sınırı nedeniyle atlandı).": "Partial result (some folders skipped due to timeout or permissions).",
  "Systemd zamanlayıcısı yok.": "No systemd timers found.",
  "Kayıtlı cron görevi yok.": "No cron jobs found.",
  "Çalıştır": "Run", "Zaman": "Schedule", "Kaynak": "Source", "Komut": "Command",
  "Tıklayınca o anki işlemleri gör": "Click to see processes at this time" });
