"use strict";
/* Ingilizce sozluk: kablo teshisi, hiz testi, yedek denemesi, haftalik ozet. */
Object.assign(EN, {
  "Ara": "Search",
  "Sayfa, servis veya işlem ara (Ctrl+K)": "Search pages, services or actions (Ctrl+K)",
  "Sayfa, servis veya işlem ara...": "Search pages, services or actions...",
  "Komut ara": "Search commands",
  "Komutlar": "Commands",
  "Komut paleti": "Command palette",
  "Sayfaya git": "Go to page",
  "↑ ↓ seç": "↑ ↓ select",
  "Enter çalıştır": "Enter run",
  "Esc kapat": "Esc close",
  "Eşleşen komut yok.": "No matching command.",
  "Yeniden başlatana kadar bu servise erişilemez.": "This service will be unavailable until you start it again.",
  "Dışa aktarma (Prometheus / Home Assistant)": "Export (Prometheus / Home Assistant)",
  "CPU, RAM, disk, sıcaklık, ağ, konteynerler, kesinti kontrolleri, bekleyen güncellemeler ve son yedeğin sonucu salt okunur olarak dışarı verilir. Bu anahtarla hiçbir işlem yapılamaz.": "CPU, RAM, disk, temperature, network, containers, uptime checks, pending updates and the last backup result are exposed read-only. Nothing can be changed with this key.",
  "Dışa aktarma açılsın mı?": "Turn on export?",
  "Salt okunur bir anahtar üretilir. Anahtarı bilen, ev ağınızdan sunucunun durumunu okuyabilir.": "A read-only key is created. Anyone who knows it can read the server's status from your home network.",
  "Anahtar": "Key",
  "Göster": "Show",
  "Gizle": "Hide",
  "Anahtar kopyalandı": "Key copied",
  "Ayar kopyalandı (anahtarla birlikte)": "Config copied (key included)",
  "Panel kendi sertifikasını kullandığı için örneklerde sertifika doğrulaması kapalı. Yalnızca ev ağınızda ya da Tailscale üzerinden kullanın.": "The panel uses its own certificate, so the examples skip certificate checks. Use them only on your home network or over Tailscale.",
  "Anahtarı yenile": "Renew key",
  "Anahtar yenilensin mi?": "Renew the key?",
  "Eski anahtarı kullanan Prometheus ve Home Assistant ayarları çalışmayı bırakır; yeni anahtarı oraya yapıştırmanız gerekir.": "Prometheus and Home Assistant setups using the old key stop working; paste the new key there.",
  "Dışa aktarma kapatılsın mı?": "Turn off export?",
  "Anahtar silinir; Prometheus ve Home Assistant veri alamaz.": "The key is deleted; Prometheus and Home Assistant get no data.",
  "Dışa aktarma kapatıldı": "Export turned off",
  "Dışa aktarma açıldı": "Export turned on",
  "Anahtar yenilendi": "Key renewed",
  "Sürüm notları": "Release notes",
  "Sürüm notları alınamadı": "Could not load release notes",
  "Tümünü GitHub'da aç": "Open in full on GitHub",
  "Sürümler sayfasını aç": "Open the releases page",
  "Bu sürüm için not yazılmamış.": "No notes were written for this release.",
  "GitHub'a şu an ulaşılamadı.": "GitHub cannot be reached right now.",
  "Bu sürümün notu GitHub'da bulunamadı ya da saatlik sorgu sınırı doldu.": "No notes for this release were found on GitHub, or the hourly query limit was reached.",
  "Bu imaj sürüm bilgisi yayınlamıyor.": "This image does not publish version information.",
  "En yeni imaj indirilir ve servis yeni sürümle yeniden başlatılır. Verileriniz korunur; birkaç dakika sürebilir. Büyük sürüm atlaması: ayarlar veya veriler değişebilir; önce sürüm notlarını okuyun.": "The newest image is downloaded and the service restarts with it. Your data is kept; this may take a few minutes. Major version jump: settings or data may change; read the release notes first.",
  "Artımlı yedek (USB disk)": "Incremental backup (USB disk)",
  "Durum": "Status",
  "Gece yedeği": "Nightly backup",
  "Fotoğraflar": "Photos",
  "İndirilenler": "Downloads",
  "Kurtarma anahtarını indir": "Download recovery key",
  "Bu anahtar olmadan diskteki yedekler açılamaz. Dosyayı sunucudan ve yedek diskinden ayrı bir yerde saklayın.": "The backups on the disk cannot be opened without this key. Keep the file somewhere other than the server and the backup disk.",
  "Takılı disk bulunamadı": "No connected disk found",
  "Ayarlı disk (takılı değil)": "Configured disk (not connected)",
  "Yalnızca diskte eski yedek varsa": "Only if the disk already has backups",
  "Artımlı yedek ayarı": "Incremental backup settings",
  "USB disk": "USB disk",
  "Fotoğrafları da kopyala": "Also copy photos",
  "İndirilenleri de kopyala": "Also copy downloads",
  "Kurtarma anahtarı": "Recovery key",
  "Diskteki başka dosyalara dokunulmaz. 'Kapalı' seçilirse yeni kopya alınmaz, eskiler diskte kalır. Gerekirse restic programı kurulur.": "Other files on the disk are not touched. With 'Off', no new copies are made and the old ones stay on the disk. The restic program is installed if needed.",
  "Klasör geri alınsın mı?": "Recover this folder?",
  "Yedek dosyası geri alınsın mı?": "Recover this backup file?",
  "Kopya, İndirilenler içindeki _geri-alinan klasörüne açılır; var olan dosyalar değişmez.": "The copy is unpacked into the _geri-alinan folder inside Downloads; existing files do not change.",
  "Yedek, yukarıdaki listeye eklenir; oradan 'İçerik / Geri yükle' ile açarsınız. Saklama sayısı doluysa sonraki gece yedeğinde yeniden silinebilir.": "The backup is added to the list above; open it there with 'Contents / Restore'. If the number of kept backups is reached, the next nightly backup may delete it again.",
  "Geri alma başladı": "Recovery started",
  "Kurtarma anahtarı gerekli": "Recovery key needed",
  "Anahtar indirilmedi": "Key not downloaded",
  "Henüz kopya alınmadı": "No copy yet",
  "Son başarılı kopya": "Last successful copy",
  "Diskte kapladığı yer": "Space used on the disk",
  "Bütünlük denetimi": "Integrity check",
  "Geri alındı:": "Recovered:",
  "Son adım: kurtarma anahtarını indirip güvenli bir yere koyun. İndirmeden kopya alınmaz.": "Last step: download the recovery key and keep it somewhere safe. No copy is made until you do.",
  "Anahtarı indir": "Download key",
  "Artımlı yedek başladı": "Incremental backup started",
  "Şimdi kopyala": "Copy now",
  "Diski ayarla": "Set up disk",
  "Geri al": "Recover",
  "Her gece yedeğinden sonra yalnızca değişen parçalar USB diske şifreli olarak eklenir. Son 7 gün, 4 hafta ve 6 aydan birer kopya saklanır. Disk sunucuya takılı kaldıkça hırsızlık ve yangına karşı korumaz.": "After every nightly backup, only the changed parts are added to the USB disk, encrypted. One copy each is kept for the last 7 days, 4 weeks and 6 months. A disk that stays connected to the server does not protect against theft or fire.",
  "restic kuruluyor...": "Installing restic...",
  "Disk hazırlanıyor...": "Preparing the disk...",
  "Depo açılıyor...": "Opening the repository...",
  "Gece yedeği aktarılıyor...": "Copying the nightly backup...",
  "Eski kopyalar ayıklanıyor...": "Removing old copies...",
  "Bütünlük denetleniyor...": "Checking integrity...",
  "Klasör geri alınıyor...": "Recovering the folder...",
  "Yedek dosyası çıkarılıyor...": "Extracting the backup file...",
  "Seçili USB disk şu an bağlı değil.": "The selected USB disk is not connected.",
  "Depo bu anahtarla açılamadı.": "The repository could not be opened with this key.",
  "Yedek deposu diskte bulunamadı. Disk biçimlendirildiyse kurulumu yeniden yapın.": "The backup repository was not found on the disk. If the disk was formatted, set it up again.",
  "USB diskte yer kalmadı.": "The USB disk is full.",
  "Bu diskte başka bir anahtarla alınmış yedekler var. O yedeklerin kurtarma anahtarını girin ya da başka bir alt klasör seçin.": "This disk has backups made with another key. Enter their recovery key or choose another subfolder.",
  "Bu yedek zaten sunucuda duruyor; yukarıdaki listeden açabilirsiniz.": "This backup is already on the server; open it from the list above.",
  "Sunucunun diskinde bu kopyayı açacak kadar boş yer yok.": "The server's disk does not have enough free space for this copy.",
  "Sunucuda henüz gece yedeği yok; önce 'Şimdi yedekle' deyin.": "The server has no nightly backup yet; press 'Back up now' first.",
  "Yedekleme ya da geri yükleme sürüyor; bitince yeniden deneyin.": "A backup or restore is running; try again when it finishes.",
  "Kablo teşhisi": "Cable diagnosis",
  "Hattın neden yavaş olduğunu Kablo teşhisi kartı gösterir.": "The Cable diagnosis card shows why the link is slow.",
  "Bilinmiyor": "Unknown",
  "Bağlandı": "Connected",
  "Koptu": "Disconnected",
  "Son olaylar": "Recent events",
  "Sunucu kartının en yükseği": "Server adapter maximum",
  "Karşı ucun önerdiği": "Offered by the other end",
  "Son günlerdeki en yüksek hız": "Highest recent speed",
  "Bir dakikadan kısa süren bağlantı": "Connections shorter than a minute",
  "Hat beklenen hızda çalışıyor.": "The link runs at the expected speed.",
  "Kablo takılı değil ya da karşı cihaz kapalı.": "No cable is plugged in, or the other device is off.",
  "Karşı bilgisayar kapalı ya da uykuda görünüyor; 10 Mbps bu durumda normaldir.": "The other computer seems to be off or asleep; 10 Mbps is normal in that case.",
  "Sunucunun kartı daha hızlısını destekliyor ama karşı uç düşük hız öneriyor. Kabloda ya da portta temassızlık varsa kart hızı kendisi düşürmüş olabilir.": "The server's adapter supports more, but the other end offers a lower speed. With a bad contact in the cable or port, an adapter may have lowered the speed by itself.",
  "İki uç da daha hızlısını destekliyor ama hat düşük hızda kurulmuş: büyük olasılıkla kablo ya da port.": "Both ends support more, but the link came up slower: most likely the cable or a port.",
  "Hat, sunucu kartının desteklediği hızın altında; karşı ucun önerdiği hız okunamadı.": "The link is below what the server's adapter supports; the other end's offer could not be read.",
  "Bu ağ kartının en yüksek hızı bu; daha hızlısı için USB 3.0 gigabit ağ adaptörü gerekir.": "This is the adapter's maximum; going faster needs a USB 3.0 gigabit adapter.",
  "Bağlantı bilgisi okunamadı (ethtool kurulu olmayabilir).": "Link details could not be read (ethtool may not be installed).",
  "Sağlam bir Cat5e ya da Cat6 kabloyla deneyin; iki ucu da tık sesiyle oturmalı.": "Try a known-good Cat5e or Cat6 cable; both ends should click into place.",
  "Aynı kabloyla karşı bilgisayarı başka bir gigabit porta (ör. modeme) takın: orada 1000 oluyorsa sorun bu sunucunun portunda, olmuyorsa karşı bilgisayardadır.": "With the same cable, plug the other computer into another gigabit port (e.g. the router): if it reaches 1000 there, this server's port is the problem; if not, the other computer is.",
  "Sorunlu port hangisiyse o tarafa USB 3.0 gigabit ağ adaptörü takın.": "Fit a USB 3.0 gigabit adapter on whichever side has the bad port.",
  "Hız geçmişi okunamadı: panel kullanıcısının sistem günlüğünü okuma izni yok.": "Speed history could not be read: the panel user may not read the system log.",
  "Kabloyu değiştirdiğinizde sonuç birkaç saniyede kendiliğinden yenilenir. Bu kart hiçbir ayarı değiştirmez.": "After you swap the cable, the result refreshes by itself within seconds. This card changes no settings.",
});
{
  const UNIT = { sn: "s", dk: "min", sa: "h" };
  EN_PATTERNS.push(
    [/^Son (\d+) günde hız değişimi kaydı yok\.$/, (m) => `No speed changes recorded in the last ${m[1]} days.`],
    [/^(\d+) Mbps kurulmuş ama en uzun (\d+) (sn|dk|sa) tutunmuş\. .*$/, (m) => `${m[1]} Mbps was reached but held for at most ${m[2]} ${UNIT[m[3]]}. If the same computer was plugged in then, both ends can do this speed; suspect a bad contact.`],
  );
}

Object.assign(EN, {
  "Yerel hız testi": "Local speed test",
  "Testi başlat": "Start test",
  "Sunucunun kullandığı bağlantı": "Server-side connection",
  "Kablo": "Cable",
  "Sunucunun kendisi": "The server itself",
  "İndirme (sunucudan bu cihaza)": "Download (server to this device)",
  "Yükleme (bu cihazdan sunucuya)": "Upload (this device to server)",
  "İndirme ölçülüyor...": "Measuring download...",
  "Yükleme ölçülüyor...": "Measuring upload...",
  "Test bitti.": "Test finished.",
  "Bağlantı koptu; yeniden deneyin.": "The connection dropped; try again.",
  "Hız testi başlatılamadı.": "The speed test could not start.",
  "Başka bir hız testi sürüyor.": "Another speed test is running.",
  "Bu test sunucunun Wi-Fi bağlantısından geçiyor, kabloyu ölçmez. Kablonun hızı Kablo teşhisi kartındadır.": "This test goes through the server's Wi-Fi and does not measure the cable. The cable's speed is on the Cable diagnosis card.",
  "Bu cihaz ile sunucu arasını yaklaşık 16 saniye ölçer; internet hızınızı göstermez ve diske bir şey yazmaz.": "Measures between this device and the server for about 16 seconds; it does not show your internet speed and writes nothing to disk.",
});
EN_PATTERNS.push(
  [/^([\d.]+ Mbps) \(([\d.]+) MB\/sn\)$/, (m) => `${m[1]} (${m[2]} MB/s)`],
  [/^Test sırasında bir işlemci çekirdeği %(\d+) doldu: .*$/, (m) => `One processor core reached ${m[1]}% during the test: the server's processor handling the encrypted connection may be the limit, not the link.`],
);

Object.assign(EN, {
  "Yedek denemesi": "Backup test",
  "Ayda bir kendiliğinden dene": "Test automatically once a month",
  "Son yedeği şimdi dene": "Test the latest backup now",
  "Deneniyor...": "Testing...",
  "Yedek denemesi başladı": "Backup test started",
  "Henüz denenmedi": "Not tested yet",
  "Sağlam": "Healthy",
  "Sorun bulundu": "Problem found",
  "Yapılamadı": "Could not run",
  "Son deneme": "Last test",
  "Denenen yedek": "Tested backup",
  "Denetlenen": "Checked",
  "Yedeğin içinde bozuk dosya var. 'Şimdi yedekle' ile yeni yedek alıp yeniden deneyin; sorun sürerse dosyanın aslı bozuk olabilir.": "The backup contains damaged files. Take a new backup with 'Back up now' and test again; if it persists, the original file may be damaged.",
  "Yedek arşivi açılamadı; dosya bozuk olabilir. Yeni bir yedek alın.": "The backup archive could not be opened; it may be damaged. Take a new backup.",
  "Şifreli yedek kayıtlı anahtarla açılamadı. Bu yedeğin anahtarını sakladığınızdan emin olun.": "The encrypted backup could not be opened with the saved key. Make sure you kept the key of this backup.",
  "Diskte yedeği açacak kadar boş yer yok; yedeğin kendisiyle ilgili bir sorun bulunmuş değil.": "Not enough free disk space to unpack the backup; no problem was found with the backup itself.",
  "Son yedek geçici bir klasöre açılır, dosyalar ve veritabanları denetlenir, sonra klasör silinir. Çalışan servislere dokunulmaz. Uygulamalar yedekten başlatılmaz: bu deneme dosyaların sağlam olduğunu gösterir.": "The latest backup is unpacked into a temporary folder, its files and databases are checked, and the folder is deleted. Running services are not touched. Apps are not started from the backup: this test shows that the files are intact.",
  "Denenecek yedek yok.": "There is no backup to test.",
  "Yedekleme, geri yükleme ya da deneme sürüyor; bitince yeniden deneyin.": "A backup, restore or test is running; try again when it finishes.",
  "Özeti şimdi gönder": "Send summary now",
  "Haftalık özet gönderildi": "Weekly summary sent",
  "Gönderilemedi; kanal ayarlarını 'Test gönder' ile sınayın.": "Could not send; check the channel with 'Send test'.",
});
EN_PATTERNS.push([/^Adresler: (\S+) ve (\S+)\. İstekte 'Authorization: Bearer <anahtar>' başlığı gerekir\.$/, (m) => `Addresses: ${m[1]} and ${m[2]}. Requests need an 'Authorization: Bearer <key>' header.`]);
EN_PATTERNS.push([/^(.+) · sürüm notları$/, (m) => `${m[1]} · release notes`]);
EN_PATTERNS.push([/^(\d+) kopya$/, (m) => (m[1] === "1" ? "1 copy" : `${m[1]} copies`)]);
EN_PATTERNS.push([/^(photos|downloads) kopyalanıyor\.\.\.$/, (m) => `Copying ${m[1]}...`]);
EN_PATTERNS.push([/^(\d+) dosya, (\d+) veritabanı$/, (m) => `${m[1]} files, ${m[2]} databases`]);
Object.assign(EN, {
  "Durum sayfası": "Status page",
  "Giriş gerektirmeyen, salt okunur bir sayfa: seçtiğiniz kontrol ve servislerin çalışıp çalışmadığını ve son 24 saat / 7 günlük çalışma oranını gösterir. Kontrol hedefleri (IP, adres) ve sürümler gösterilmez; adlar sizin yazdığınız gibi görünür. Evdekilere ‘internet mi gitti, sunucu mu?’ sorusunun cevabı için.": "A read-only page that needs no login: shows whether the checks and services you pick are running, with uptime for the last 24 hours and 7 days. Check targets (IPs, addresses) and versions are not shown; names appear as you typed them. Handy when someone at home asks 'is it the internet or the server?'.",
  "Durum sayfası açık": "Status page on",
  "Sayfa başlığı": "Page title",
  "İzleme kontrolleri": "Monitoring checks",
  "Servisler": "Services",
  "Henüz izleme kontrolü yok.": "No monitoring checks yet.",
  "Konteyner bulunamadı.": "No containers found.",
  "Çalışma oranı, öğe sayfaya eklendiği andan itibaren hesaplanır.": "Uptime is counted from the moment an item is added to the page.",
  "Adres kopyalandı": "Address copied",
});
Object.assign(EN, {
  "Güç tüketimi ve maliyet": "Power use and cost",
  "Bu işlemcide enerji sayacı (Intel RAPL) okunamadı; tüketim ölçülemiyor.": "The CPU energy counter (Intel RAPL) could not be read, so power use cannot be measured.",
  "Şu an": "Now", "Ölçülüyor…": "Measuring…", "Bugün": "Today", "Bu ay": "This month",
  "Ay sonu tahmini": "End-of-month estimate", "Biraz daha ölçüm gerekiyor": "Needs a bit more data",
  "Maliyeti görmek için aşağıya elektrik faturanızdaki kWh fiyatını girin.": "Enter the kWh price from your electricity bill below to see the cost.",
  "Son 30 gün": "Last 30 days", "Son 30 günün günlük tüketimi": "Daily use over the last 30 days",
  "Tahmindir: işlemci kendi sayacıyla ölçülür, ekran, disk ve kart gibi geri kalan parçalar için sabit bir taban eklenir. Prizdeki gerçek tüketimi bir priz ölçeriyle karşılaştırıp tabanı ona göre ayarlayabilirsiniz.": "This is an estimate: the CPU is measured by its own counter, and a fixed base is added for the rest (screen, disk, board). Compare with a plug-in power meter and adjust the base to match.",
  "Taban güç (W)": "Base power (W)", "kWh fiyatı": "Price per kWh", "Para birimi": "Currency", "örn. 3,20": "e.g. 3.20",
});
EN_PATTERNS.push([/^İşlemci (\S+) W \+ taban (\S+) W$/, (m) => `CPU ${m[1]} W + base ${m[2]} W`]);
Object.assign(EN, {
  "Güvenlik taraması": "Security scan", "Kritik": "Critical", "Yüksek": "High", "Önem": "Severity",
  "Paket": "Package", "Kurulu": "Installed", "Düzeltildiği sürüm": "Fixed in", "Düzeltme yok": "No fix yet",
  "Trivy ile imajdaki paketlerde bilinen güvenlik açıkları (CVE) aranır; yalnızca kritik ve yüksek önemdekiler listelenir. Tarama sunucunuzda yapılır, imaj dışarı gönderilmez.": "Trivy looks for known vulnerabilities (CVEs) in the image's packages; only critical and high ones are listed. The scan runs on your server and the image is not sent anywhere.",
  "Taranıyor…": "Scanning…",
  "İlk taramada açık veritabanı indirildiği için birkaç dakika sürebilir. Pencereyi kapatabilirsiniz; tarama arka planda sürer.": "The first scan downloads the vulnerability database, so it may take a few minutes. You can close this window; the scan keeps running.",
  "Bu servisin imajı henüz taranmadı.": "This service's image has not been scanned yet.",
  "Tarama tamamlanamadı": "The scan did not finish",
  "Kritik veya yüksek önemde bilinen açık bulunmadı.": "No known critical or high vulnerabilities found.",
  "Yeniden tara": "Rescan", "Tara": "Scan", "Alınamadı.": "Could not load.",
});
EN_PATTERNS.push([/^(\d+) kritik$/, (m) => `${m[1]} critical`]);
EN_PATTERNS.push([/^(\d+) yüksek$/, (m) => `${m[1]} high`]);
EN_PATTERNS.push([/^Şu an (.+) taranıyor\.$/, (m) => `${m[1]} is being scanned right now.`]);
EN_PATTERNS.push([/^(.+) · güvenlik taraması$/, (m) => `${m[1]} · security scan`]);
EN_PATTERNS.push([/^İlk (\d+) açık gösteriliyor \(toplam (\d+)\)\.$/, (m) => `Showing the first ${m[1]} (${m[2]} in total).`]);
EN_PATTERNS.push([/^(\d+) tanesinin düzeltilmiş sürümü var\. .*$/, (m) => `${m[1]} have a fixed version. These usually go away when you update the image; try 'Update image'. For the rest, wait for the maker's update.`]);
Object.assign(EN, {
  "korumalı": "protected",
  "Sistemin ya da panelin çalışması için gerekli; panelden kapatılamaz.": "Needed by the system or the panel; it cannot be ended from here.",
  "Servisi durdur": "Stop service",
  "Bu işlem bir Docker servisine ait; tek işlemi değil servisin tamamını durdurur.": "This process belongs to a Docker service; this stops the whole service, not just the process.",
  "Servis durdurulur; istediğinizde Servisler sayfasından yeniden başlatabilirsiniz.": "The service is stopped; you can start it again from the Services page whenever you like.",
  "Durduruldu": "Stopped", "Durdurulamadı": "Could not stop",
  "İşlem beklemeden, hemen sonlandırılır. Açık dosyalarındaki kaydedilmemiş veriler kaybolabilir.": "The process is ended at once without waiting. Unsaved data in its open files may be lost.",
  "İşleme kapanma isteği gönderilir; çoğu uygulama işini bitirip kapanır.": "The process is asked to close; most programs finish their work and exit.",
  "Sonlandırılamadı": "Could not end", "Kapanma isteği gönderildi": "Close request sent",
  "Kapanma isteğine yanıt vermedi. Zorla sonlandırmak ister misiniz?": "It did not respond to the close request. Do you want to force it to end?",
  "İşlem zorla sonlandırıldı": "Process force-ended",
});
EN_PATTERNS.push([/^(.+) durdurulsun mu\?$/, (m) => `Stop ${m[1]}?`]);
EN_PATTERNS.push([/^(.+) durduruldu$/, (m) => `${m[1]} stopped`]);
EN_PATTERNS.push([/^(.+) \(#(\d+)\) zorla sonlandırılsın mı\?$/, (m) => `Force-end ${m[1]} (#${m[2]})?`]);
EN_PATTERNS.push([/^(.+) \(#(\d+)\) sonlandırılsın mı\?$/, (m) => `End ${m[1]} (#${m[2]})?`]);
EN_PATTERNS.push([/^(.+) hâlâ çalışıyor$/, (m) => `${m[1]} is still running`]);
EN_PATTERNS.push([/^(.+) kapandı$/, (m) => `${m[1]} has closed`]);
EN_PATTERNS.push([/^Bu işlem bir sistem servisine \((.+)\) ait; sistem onu yeniden başlatabilir\. Servisi kalıcı durdurmak için Sistem sayfasını kullanın\. İşleme kapanma isteği gönderilir; çoğu uygulama işini bitirip kapanır\.$/, (m) => `This process belongs to a system service (${m[1]}); the system may start it again. To stop the service for good, use the System page. The process is asked to close; most programs finish their work and exit.`]);
Object.assign(EN, {
  "Genel": "General", "Hesap ve güvenlik": "Account and security", "Güç ve bakım": "Power and upkeep", "Bağlantılar": "Connections",
  "Bildirimler": "Notifications", "İki faktörlü doğrulama": "Two-factor authentication", "UPS ve pil koruması": "UPS and battery protection", "Otomatik yeniden başlatma": "Automatic restart", "Sunucu parolası": "Server password", "Cihaza sertifika kur": "Install certificate on device", "Dışa aktarma": "Export",
  "Başarısız.": "Failed.", "Sunucu parolası değişsin mi?": "Change the server password?",
  "Oturumlar 12 saat sonra kendiliğinden kapanır. Tanımadığınız bir cihaz görürseniz oturumunu kapatın ve panel parolasını değiştirin.": "Sessions end by themselves after 12 hours. If you see a device you do not know, close its session and change the panel password.",
  "Bekliyor": "Waiting", "Koruma açık": "Protection on", "Koruma kapalı": "Protection off", "Pilde": "On battery", "AC Bağlı": "Plugged in", "Pil ve UPS ayarları →": "Battery and UPS settings →",
  "Nereye gönderilsin": "Where to send", "Ne zaman haber verilsin": "When to notify", "Uyarı eşikleri": "Alert thresholds", "Gelişmiş: kara kutu": "Advanced: black box",
  "Bir kanal seçerseniz uyarılar ve Kara Kutu yavaşlama teşhisleri telefonunuza gönderilir. Seçmezseniz yalnızca Genel Bakış'ta görünür.": "Pick a channel to get alerts and Black Box slowdown findings on your phone. Without one they only appear on Overview.",
  "Değer bu sınırı aşınca Genel Bakış'ta uyarı çıkar.": "An alert appears on Overview when a value goes over its limit.",
});
EN_PATTERNS.push([/^Haftada (\d+) gün$/, (m) => `${m[1]} days a week`]);
EN_PATTERNS.push([/^Pilde · %(\d+)$/, (m) => `On battery · ${m[1]}%`]);
/* Servis karti ayarlar penceresi */
Object.assign(EN, {
  "Diskler": "Disks", "Günlükler": "Logs", "Portlar ve işlemler": "Ports and processes",
  "Harici kopyalar": "Off-site copies", "Geri yükleme": "Restore", "Neler yedekleniyor?": "What is backed up?",
  "Ayarlar: yeni sürüm var": "Settings: new version available", "Ayarlar: kritik güncelleme (güvenlik açığı) var": "Settings: critical update (security vulnerability) available", "Ayarlar: kritik güncelleme (büyük sürüm) var": "Settings: critical update (major version) available", "Ayarlar: üyelik herkese açık": "Settings: anyone can sign up",
  "Bilgisayarınıza indirdiğiniz yedeği yükleyin, ardından Yedekler sekmesindeki listede 'Tamamını geri yükle'ye basın. Kullanıcı adı farklıysa yollar otomatik çevrilir. Mevcut dosyalar silinmez, kenara taşınır.": "Upload a backup you downloaded to your computer, then press 'Restore everything' in the list on the Backups tab. If the username differs, paths are converted automatically. Existing files are not deleted; they are moved aside.",
});
/* Kurulum sihirbazindan gelen projeler */
Object.assign(EN, {
  "Gönderilen projeler": "Sent projects", "Kurulum sihirbazından geldi, henüz kurulmadı.": "Sent by the setup wizard, not installed yet.",
  "Derleniyor; birkaç dakika sürebilir. Sayfayı kapatmayın.": "Building; this can take a few minutes. Keep this page open.",
  "Yalnızca sunucuya gönderilen kopya silinir; bilgisayarınızdaki proje kalır.": "Only the copy sent to the server is deleted; the project on your computer stays.",
  "Kaynak kod sunucuda yok. Windows uygulamasında Kurulum Sihirbazı > Projelerim adımından proje klasörünü gönderin, sonra yeniden 'Kur' deyin.": "The source code is not on the server. In the Windows app, send the project folder from Setup Wizard > Projelerim, then press 'Install' again.",
});
/* Servis portunu degistirme */
Object.assign(EN, {
  "Portu değiştir": "Change the port", "port değişti": "port changed", "Şimdiki adres": "Current address", "Yeni adres:": "New address:", "Değiştir": "Change",
  "Yeni port (1024 ile 32767 arası)": "New port (1024 to 32767)", "Port değiştiriliyor...": "Changing the port...",
  "Verilerinize dokunulmaz. Bütün web adresleri birkaç saniye kesilir; yeni adres açılmazsa eski porta dönülür.": "Your data is not touched. All web addresses drop for a few seconds; if the new address does not open, the old port is restored.",
  "Eski adres artık açılmaz. Yer imlerini ve bu adresin kayıtlı olduğu telefon uygulaması, eklenti ya da kısayolları yeni adresle güncelleyin.": "The old address stops working. Update bookmarks and any phone app, extension or shortcut that has this address saved.",
  "Sonuç alınamadı. Sayfayı yenileyip karttaki porta bakın.": "No result received. Reload the page and check the port on the card.",
  "Port 1024 ile 32767 arasında bir sayı olmalı.": "The port must be a number between 1024 and 32767.",
  "Tarayıcılar bu portu güvenlik nedeniyle açmaz; başka bir port seçin.": "Browsers refuse to open this port for security reasons; choose another one.",
  "Bu port kullanılıyor; başka bir port seçin.": "This port is in use; choose another one.",
  "Servis zaten bu portu kullanıyor.": "The service already uses this port.", "Bu servisin portu panelden değiştirilemez.": "This service's port cannot be changed from the panel.",
  "Başka bir işlem sürüyor; bitmesini bekleyin.": "Another operation is running; wait for it to finish.",
  "Bir servisin portu değiştiriliyor; bitmesini bekleyin.": "A service's port is being changed; wait for it to finish.",
});
/* Dosyalar: bos diski bicimlendirme; Guncellemeler: bekletilen paketler */
Object.assign(EN, {
  "Biçimlendirilmemiş.": "Not formatted.", "Biçimlendir ve bağla": "Format and connect", "Disk biçimlendirilsin mi?": "Format this disk?",
  "Boş disk. Kullanmak için ext4 olarak biçimlendirilmesi gerekir (Linux'un kendi dosya sistemi; diski Windows'a doğrudan takarsanız okunmaz).": "Empty disk. It must be formatted as ext4 before use (Linux's own file system; Windows cannot read it if you plug the disk in directly).",
  "Diskteki HER ŞEY kalıcı olarak silinir ve geri alınamaz. Panel yalnızca boş görünen diskleri sunar; ama VeraCrypt gibi iz bırakmayan şifreli diskler de boş görünür. Doğru disk olduğundan emin olun.": "EVERYTHING on the disk is permanently erased and cannot be recovered. The panel only offers disks that look empty, but encrypted disks that leave no trace, such as VeraCrypt, look empty too. Make sure this is the right disk.",
  "Bu boş disk listede yok. Pencereyi kapatıp yeniden açın.": "This empty disk is not in the list. Close and reopen the window.",
  "Son işlem tamamlandı ama bazı paketler bekletildi. Ubuntu bazı güncellemeleri kademeli dağıtır; başka bir paketin kaldırılmasını gerektirenler de atlanır.": "The last operation finished, but some packages were held back. Ubuntu rolls some updates out gradually; updates that would remove another package are skipped too.",
});
/* Dosyalar: diskin gorunen adi */
Object.assign(EN, {
  "Diskin görünen adı": "Displayed disk name", "Yeni ad": "New name", "Diskin adı değişsin mi?": "Change the disk name?", "Adı değiştirilebilecek disk yok.": "There is no disk that can be renamed.",
  "Yalnızca paneldeki ad değişir. Diskteki klasör, dosyalar ve Windows'taki ağ sürücüsü (Samba) aynı kalır.": "Only the name in the panel changes. The folder on the disk, the files and the network drive in Windows (Samba) stay the same.",
  "Panelden bağladığınız disklerin adı burada çıkmaz: 'Disk ekle' penceresinde 'Ayır' deyip yeni adla bağlayın.": "Disks you connected from the panel are not listed here: in 'Add disk' choose 'Detach' and connect again with the new name.",
  "Bu diski panel bağladı; adını değiştirmek için 'Ayır' deyip yeni adla bağlayın.": "The panel connected this disk; to rename it choose 'Detach' and connect it again with the new name.",
});
/* Yerel alan adlari */
Object.assign(EN, {
  "Alan adı": "Domain name", "Hedef": "Target", "Not": "Note", "Adları ver": "Assign names", "Nasıl yapılır?": "How do I do this?", "Adları toplu düzenle": "Edit all names", "Hepsinin uzantısı (örnek: ev ya da home)": "Ending for all names (for example ev or home)", "Hiçbir ad değişmedi.": "No name was changed.",
  "Uzantıyı değiştirirseniz ve Tailscale kullanıyorsanız, Tailscale'in DNS sayfasındaki alanı da yeni uzantıyla değiştirin.": "If you change the ending and use Tailscale, also change the domain on Tailscale's DNS page to the new ending.", "Alan adını sil": "Delete the domain name", "Alan adları hazır": "Domain names are ready", "Alan adları ayarlanıyor...": "Setting up domain names...",
  "Servis ve uygulamalara ad ver": "Name services and apps", "Başka bir porta ad ver": "Name another port", "En az bir servis seçin.": "Select at least one service.", "Alan adı bilgisi alınamadı.": "Could not load domain names.",
  "Tanımlı yerel alan adı yok.": "No local domain names yet.", "Yerel hedef port (127.0.0.1)": "Local target port (127.0.0.1)",
  "Port ezberlemek yerine servisleri https://jellyfin.ev gibi adlarla açın. Adlar yalnızca ev ağınızda çalışır.": "Open services by names such as https://jellyfin.ev instead of remembering ports. The names work only on your home network.",
  "AdGuard Home'a kayıt otomatik eklenir. Adlar, DNS olarak AdGuard kullanan cihazlarda açılır. İşlem sırasında web adresleri ve DNS birkaç saniye kesilir.": "The record is added to AdGuard Home automatically. The names open on devices that use AdGuard as their DNS. Web addresses and DNS pause for a few seconds during the change.",
  "AdGuard Home kurulu değil: adları DNS sunucunuzda bu sunucunun IP adresine kendiniz yönlendirmeniz gerekir.": "AdGuard Home is not installed: you need to point the names to this server's IP address on your own DNS server.",
  "İlk açılışta adresi https:// ile yazın; yoksa tarayıcı arama yapabilir. Eski IP ve port adresleri de çalışmaya devam eder.": "Type the address with https:// the first time, or the browser may search for it. The old IP and port addresses keep working.",
  "Bu uygulama yalnızca kendi IP adresiyle çalışır; alan adı sizi o adrese yönlendirir.": "This app works only at its own IP address; the domain name redirects you there.",
  "Listede olmayan bir program için. Programın sunucuda 127.0.0.1 üzerinde HTTP ile dinlediği portu yazın.": "For a program that is not in the list. Enter the port it listens on over HTTP at 127.0.0.1 on the server.",
  "Servise ve verilerine dokunulmaz; IP ve port adresi çalışmaya devam eder.": "The service and its data are not touched; the IP and port address keeps working.",
  "Sonuç alınamadı. Sayfayı yenileyip alan adları kartına bakın.": "No result received. Refresh the page and check the domain names card.",
  "Canlı bilgi": "Live info",
  "Yerel alan adı ayarlanamadı": "Local domain name setup failed", "Yerel alan adları güncellendi": "Local domain names updated",
});
