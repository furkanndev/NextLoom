"use strict";
/* Yardim: kurulum sihirbazi, sabit IP, guncelleme, Docker, yedekten geri yukleme, guvenlik duvari. */
(() => {
  if (typeof GUIDES === "undefined") return;
  GUIDES.push({
    id: "kurulum-sihirbazi",
    group: "tech",
    title: T("Sıfırlanan sunucuyu sihirbazla kurma", "Setting up a reset server with the wizard"),
    tags: "sihirbaz kurulum sifirdan statik sabit ip guncelleme docker geri yukleme kullanici adi ufw guvenlik duvari wizard setup static ip update restore username firewall",
    blocks: [
      P(T("Windows'taki NextLoom uygulamasında 'Yeni sunucu kur ya da yedekten geri yükle' bölümündeki sihirbaz, sunucuyu komut yazmadan hazırlar. Her adım tekrar çalıştırılabilir; uygulama kapansa bile sunucudaki iş sürer.",
        "The wizard under 'set up a new server or restore from a backup' in the NextLoom Windows app prepares the server without typing commands. Every step can be run again; work on the server continues even if the app is closed.")),
      HH(T("Başlamadan önce", "Before you start")),
      S([
        T("Sunucuya Linux Mint, Ubuntu 22.04+ ya da Debian 12 kurun ve ağa bağlayın.", "Install Linux Mint, Ubuntu 22.04+ or Debian 12 on the server and connect it to the network."),
        T("Sunucunun kendi ekranında bir kez Terminal açıp SSH'yi kurun: sudo apt install -y openssh-server", "Once, on the server's own screen, open a Terminal and install SSH: sudo apt install -y openssh-server"),
        T("IP adresini öğrenin: hostname -I", "Find the IP address: hostname -I"),
      ]),
      HH(T("1-3. Bağlan, güncelle, Docker", "1-3. Connect, update, Docker")),
      P(T("Bağlan adımında açılan pencereye sunucu parolanızı yazarsınız. Bilgisayarınızın anahtarı sunucuya eklenir ve kullanıcıya parolasız sudo verilir (panelin servis ve güç işlemleri için gerekir). Sunucuyu yeniden kurduysanız 'kimlik değişti' uyarısı normaldir. Güncelle adımı sistem paketlerini günceller; Docker adımı resmi depodan Docker ve Compose kurar.",
        "In the Connect step you type the server password into the window that opens. Your computer's key is added and the user gets passwordless sudo (needed for the panel's service and power actions). If you reinstalled the server, an 'identity changed' warning is expected. Update upgrades system packages; Docker installs Docker and Compose from the official repository.")),
      HH(T("4. Sabit IP", "4. Static IP")),
      P(T("Sunucunun adresi değişmesin diye ağ ayarına yazılır. Eski sunucuyla aynı adresi verin. Sihirbaz yeni adresten bağlanıp onaylar; bağlanamazsa sunucu 90 saniye sonra eski ayara döner. NetworkManager olmayan sistemlerde bunun yerine router'da DHCP rezervasyonu yapın.",
        "The address is written into the network settings so it never changes. Use the same address as the old server. The wizard reconnects on the new address to confirm; if it cannot, the server returns to the old setting after 90 seconds. On systems without NetworkManager, make a DHCP reservation on the router instead.")),
      HH(T("5-6. Panel ve yedekten geri yükleme", "5-6. Panel and restore from backup")),
      P(T("Panel adımı NextLoom ve Caddy'yi kurar. Geri yükle adımında bilgisayarınızdaki yedeği seçersiniz; yedekteki kullanıcı adı farklıysa tüm yollar yeni kullanıcıya çevrilir. Çalışacak servisleri siz işaretlersiniz. Mevcut dosyalar silinmez, sunucuda tasima-oncesi-... klasörüne taşınır. Panel parolası yedekteki eski parola olur.",
        "The Panel step installs NextLoom and Caddy. In Restore you pick the backup on your computer; if its username differs, all paths are converted to the new user. You tick which services should run. Existing files are not deleted, they are moved to a tasima-oncesi-... folder. The panel password becomes the old one from the backup.")),
      N(T("Panel zaten kuruluysa aynı işi Yedekler sayfasından yapabilirsiniz: 'Yedek yükle', ardından 'Tamamını geri yükle'. Şifreli (.enc) yedekler tam geri yüklemede desteklenmez.",
        "If the panel is already installed you can do the same on the Backups page: 'Upload backup', then 'Restore everything'. Encrypted (.enc) backups are not supported for a full restore.")),
      HH(T("7-8. Güvenlik duvarı ve kontrol", "7-8. Firewall and check")),
      P(T("Yedekten gelen ufw kuralları gösterilir ve duvar açılır; bu bilgisayarın SSH ve panel erişimi için kural yoksa eklenir. Docker'ın doğrudan yayınladığı portlar (Samba, DNS) ufw'den etkilenmez. Kontrol adımı hangi servislerin çalıştığını gösterir ve sertifikayı bilgisayarınıza kurar.",
        "The ufw rules from the backup are shown and the firewall is enabled; if there is no rule for this computer's SSH and panel access, one is added. Ports that Docker publishes directly (Samba, DNS) are not affected by ufw. The Check step shows which services run and installs the certificate on your computer.")),
      W(T("Fotoğraflar, indirilenler ve medya yedeğe girmez. Sunucuyu sıfırlamadan önce bunları ayrıca kopyalayın.",
        "Photos, downloads and media are not part of the backup. Copy them separately before resetting the server.")),
    ],
  });
})();
