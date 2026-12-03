# Kurulum ve geri yükleme sihirbazı: tasarım

## Amaç
Sunucu sıfırlandığında, kullanıcı Windows'taki NextLoom.exe'yi açıp komut yazmadan sunucuyu eski haline getirebilsin.
2026-12-04'teki elle taşıma sırasında takılınan her nokta bir sihirbaz adımı ya da denetimi olur.

## Hedefler
- Exe içinde 8 adımlı sihirbaz; yarıda kalırsa kaldığı adımdan devam eder, her adım tekrar çalıştırılabilir.
- Panelde yedek dosyası yükleme ve kullanıcı adı değişmiş yedekten geri yükleme.
- İndirilen yedeğin biçimi adıyla uyumlu olsun; daha önce inmiş "düz tar" yedekler de okunsun.
- Rehber: hem exe içinde (panel yokken) hem panel yardımında (TR ve EN).

## Hedef olmayanlar
- Linux'un kendisini kurmak ve ilk SSH sunucusunu açmak (rehberde anlatılır).
- Debian/Ubuntu/Mint dışındaki dağıtımlar. NetworkManager dışındaki ağ yapılandırmalarında sabit IP (netplan+networkd: adım açıklama gösterip atlar).
- Yedekte olmayan veriler (fotoğraflar, indirilenler).

## Başarısızlık sayılacaklar
- Kullanıcının terminale komut yazmak zorunda kalması (sihirbazın açtığı tek parola penceresi hariç).
- Sabit IP adımının sunucuyu erişilemez bırakması.
- Geri yüklemenin mevcut veriyi silmesi.
- ufw açılırken SSH erişiminin kesilmesi.

## Yaklaşımlar
- **A. Exe'de sihirbaz, SSH üzerinden (seçildi).** İlk kurulumu çözer; aynı sunucu betikleri panelden de kullanılır.
- B. Sunucuda menülü betik: az iş, ama sunucuda komut yazmak gerekir.
- C. Her şey panelde: panel kurulmadan açılamaz.

## Adımlar
| # | Adım | Yaptığı | Güvenlik |
|---|------|---------|----------|
| 1 | Bağlan | SSH anahtarı üretir/kurar, eski host anahtarını onayla temizler, parolasız sudo kurar | Parola yalnızca görünen konsol penceresinde sorulur, saklanmaz |
| 2 | Güncelle | apt update + upgrade | apt kilidi bekler |
| 3 | Docker | Resmi depodan Engine + Compose, kullanıcıyı docker grubuna ekler | Kuruluysa atlar |
| 4 | Sabit IP | NetworkManager ile elle IP | Onay gelmezse 90 sn sonra eski ayara döner |
| 5 | Panel | Gömülü .run kurulumu; panel parolası | Geri yükleme yapılacaksa parola yedekten gelir |
| 6 | Geri yükle | Yedeği yükler, eski kullanıcı adını bulur, seçilen servisleri başlatır, 53 portunu açar | Mevcut dosyalar kenara taşınır |
| 7 | Güvenlik | Yedekteki ufw kurallarını gösterir, açar | Bağlanılan adrese SSH kuralı yoksa önce ekler |
| 8 | Kontrol | Konteyner ve panel erişim durumu | Salt okunur |

Sabit IP panelden önce gelir: kurulum betiği IP'yi Caddyfile'a yazar. Geri yüklenen Caddyfile'daki eski IP farklıysa yenisiyle değiştirilir.

## Parçalar
- `deploy/remote/` : sunucuda çalışan betikler (`docker.sh`, `staticip.sh`, `restore.sh`, `firewall.sh`, `run.sh`). `.run` paketine girer.
  `run.sh` bir adımı `systemd-run` ile arka planda çalıştırır, günlük ve durum dosyası yazar; böylece bağlantı ya da panel kapansa da iş sürer.
- `desktop/wizard.py` : SSH işlemleri ve adım durumu. `desktop/wizard.html` : arayüz.
- Panel: `/api/backups/upload`, `/api/backups/{name}/migrate` (aynı `restore.sh`), seçmeli geri yüklemede yol çevirme.
- Yedeğe `nextloom-manifest.json` eklenir: kullanıcı, ana dizin, IP, çalışan servisler. Eski yedeklerde kullanıcı yollardan bulunur, servisler elle seçilir.
- `tools/yedek_tasi.sh` yerini `deploy/remote/restore.sh` alır.

## Kurucuya bırakılanlar
Arayüz düzeni, metinler, günlük biçimi.

## Sınama
- Birim testleri: yol çevirme, manifest, komut oluşturma, girdi doğrulama (kabuk enjeksiyonu).
- Uçtan uca: mevcut `Ubuntu-24.04` WSL'inin **kopyası** (`nl-test`, export/import) üzerinde; asıl dağıtıma dokunulmaz, kopya sonunda silinir.
- WSL'de sınanamayan: sabit IP (NetworkManager yok; yalnızca sahte `nmcli` ile). Gerçek sunucuda ilk kullanımda risk bu adımdadır.
- Çalışan ev sunucusunda kurulum, IP değişikliği ya da geri yükleme çalıştırılmaz.
