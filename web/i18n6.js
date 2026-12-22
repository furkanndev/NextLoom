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
EN_PATTERNS.push([/^(\d+) dosya, (\d+) veritabanı$/, (m) => `${m[1]} files, ${m[2]} databases`]);
