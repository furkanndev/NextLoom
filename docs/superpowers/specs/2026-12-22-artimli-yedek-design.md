# Artımlı yedek: restic → USB disk (kısa tasarım)

Tarih: 2026-12-22 · Durum: kullanıcı onayladı (hedef olarak "USB disk" seçildi)

## Amaç
Sunucunun diski bozulsa da aylar öncesine kadar geri dönülebilsin; büyük klasörler de istenirse geçmişiyle saklansın.

## Yaklaşımlar
- **Seçilen (B):** gece yedeği (tar.gz) aynen kalır, restic onun içeriğini USB'deki şifreli depoya ikinci kopya olarak yazar.
- A, tar yerine yalnız restic: geri yükleme, taşıma ve yedek denemesi baştan yazılırdı.
- C, tar'ın artımlı modu: zincirde bir halka bozulursa sonrakiler açılmaz.

## Davranış
- Gece yedeği bitip denetlendikten sonra arşiv açılıp (sıkıştırılmamış tar) restic'e akıtılır. gzip'li hali verilseydi her gece
  baştan sona farklı görünür, tekrar eden parçalar bulunamazdı. Servisler ayrıca durdurulmaz.
- Şifreli yerel yedek, kayıtlı anahtarla akış halinde açılır; düz hali diske yazılmaz.
- Akış yarıda kesilirse restic bunu bilemez ve eksik kopyayı "tamam" sayar: boru hattı hata verirse o kopya depodan silinir.
- İsteğe bağlı kaynaklar: fotoğraflar, indirilenler (kapalı gelir). Her biri kendi kopya dizisidir.
- Saklama: 7 günlük, 4 haftalık, 6 aylık.
- Disk UUID ile bulunur; takılı değilse hiçbir şey yazılmaz (boş bağlama klasörüne yazıp sistem diskini doldurmasın).
- Gece çalışması asla yeni depo oluşturmaz; depo yalnızca kurulumda oluşur.
- Ayda bir bütünlük denetimi: 20 GB altında verinin tamamı, üstünde her ay on ikide biri.
- Hata bildirimi aynı hata için haftada bir yinelenir (disk günlerce takılı olmayabilir). Denetim hatası her zaman acildir.

## Kurtarma anahtarı
- `config/restic.key` (0600). Yerel yedeğe girmez. Anahtar indirilmeden ilk kopya alınmaz.
- Yeni kurulan sunucuda aynı disk ve anahtar girilerek var olan depoya bağlanılır.

## Geri yükleme
- Yedek kopyası: `backups/` altına özgün adıyla tar.gz olarak çıkarılır, ardından bilinen İçerik / Geri yükle ekranı kullanılır.
  Dosya tarihi özgün yedeğin tarihi yapılır; yoksa "son yedek yeni" sanılıp o geceki yedek atlanırdı.
- Klasör kopyası: `downloads/_geri-alinan/<ad>-<zaman>/` altına açılır, var olan dosyanın üstüne yazılmaz.

## Hedef dışı
Bulut ve SFTP hedefi (sonra eklenebilir), tek dosya geri yükleme, yerel yedeğin kaldırılması.

## Kısıtlar
Python bağımlılığı yok; `restic` apt ile kurulumda yüklenir. VERSION yükseltilmez. Metinler Türkçe + İngilizce.
