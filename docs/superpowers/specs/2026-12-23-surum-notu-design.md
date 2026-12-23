# Güncelleme öncesi sürüm notu (kısa tasarım)

## Amaç
Servisler sayfası bir konteyner için yalnızca "Yeni sürüm var" diyebiliyor; çoğu imaj `latest` kullandığı için
ne değiştiği görünmüyor. Kullanıcı güncellemeden önce hangi sürüme geçtiğini, büyük sürüm atlaması olup
olmadığını ve sürüm notlarını görmeli.

## Hedefler / hedef dışı
- Hedef: `eski → yeni` sürüm satırı, büyük sürüm uyarısı, "Sürüm notları" penceresi, büyük sürümde ek onay metni.
- Hedef dışı: notları Markdown olarak biçimlendirmek (düz metin gösterilir), GitHub dışı not kaynakları,
  otomatik güncellemeyi büyük sürümde durdurmak.
- Karşı hedef: tahmin yürütmek. Etiket yoksa "Bu imaj sürüm bilgisi yayınlamıyor" yazılır.

## Yaklaşımlar
1. **İmaj etiketleri + GitHub Releases (seçilen):** Yeni imajın yapılandırması kayıt defterinden okunur
   (indirme yok, birkaç KB), `org.opencontainers.image.version` ve `...source` etiketleri alınır; notlar
   kaynak GitHub ise o sürümün release sayfasından gelir.
2. Kayıt defterindeki etiket listesinden en yüksek sürümü bulmak: `latest` kullanan imajlarda hangi
   etiketin `latest` olduğu bilinmez, yanlış sonuç verir.
3. Sabit "uygulama → GitHub deposu" tablosu: özel uygulamalarda çalışmaz, bakım ister.

## Kurallar
- Sürüm bilgisi güncelleme denetimi sırasında yalnızca "yeni sürüm var" olan servisler için okunur.
- Notlar yalnızca kullanıcı "Sürüm notları"na basınca istenir (GitHub girişsiz sınırı saatte 60);
  bulunan not 12 saat, bulunamayan 1 saat saklanır; sorgu sınırına takılan sonuç saklanmaz. Not bulunamazsa
  deponun sürümler sayfasına bağlantı verilir.
- Yeni imajın etiketleri uzak özet başına bir kez okunur: Docker Hub manifest GET isteğini girişsiz çekme
  kotasından sayar (eski denetim yalnızca HEAD gönderiyordu).
- Büyük sürüm: sürümlerdeki ilk sayısal parça artmışsa (`0.x` için ikinci parça). İlk parça 2000 veya
  üstüyse takvim sürümü sayılır, uyarı verilmez. linuxserver `-ls123` ekleri yok sayılır.
- Kayıt defteri yönlendirmesinde (CDN) yetki başlığı başka alan adına taşınmaz.
- Not metni en çok 1500 karakter gösterilir, düz metin; tamamı bağlantıda.
