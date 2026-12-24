# Sekmeli Ayarlar sayfası ve genel sadeleştirme (kısa tasarım)

## Amaç
Ayarlar'da 13 kart eklenme sırasıyla alt alta, kapalı duruyordu; aranan ayar zor bulunuyordu. Kullanıcı kartların
kalmasını, ama üstten sekmelerle düzenli gösterilmesini istiyor.

## Hedefler / hedef dışı
- Hedef: konuya göre sekmeler, sekmenin altında açık kartlar; tüm sayfalarda daha sessiz bilgi düğmesi.
- Hedef dışı: diğer sayfaların düzeni, menü, sunucu uçları, yeni ayar.
- Karşı hedef: bir ayarı silmek ya da bulunamaz hale getirmek.

## Yaklaşımlar
1. Solda beş grup ve açılır satırlar: build 44'te denendi, kullanıcı beğenmedi (kartlar kaybolmuştu).
2. Simgeli 13 kutucuk, ayar pencerede: build 45'te denendi, kullanıcı sekmeleri tercih etti.
3. **Üstte beş sekme, altta o sekmenin kartları (seçilen, kullanıcının önerisi).**

## Kurallar
- Sekmeler:
  - Genel: Görünüm ve dil, Cihaza sertifika kur
  - Hesap ve güvenlik: Panel parolası, Sunucu parolası, İki faktörlü doğrulama, Oturumlar
  - Bildirimler: tek kart, üç bölüm ve kapalı duran "Gelişmiş: kara kutu", tek "Kaydet"
  - Güç ve bakım: Güç, UPS ve pil koruması, Otomatik güncelleme, Otomatik yeniden başlatma
  - Bağlantılar: Durum sayfası, Dışa aktarma
- Kartlar açık durur, geniş ekranda iki sütundur. Kartı gelmeyen ayar ve boş kalan sekme görünmez.
- Durum kart başlığının yanında yazar; kartta zaten "Durum" satırı varsa tekrarlanmaz.
- Son sekme bu tarayıcıda hatırlanır; kaydetme sonrası sekme değişmez. Ok tuşları, Home ve End sekme değiştirir.
- Dar ekranda sekmeler yana kayar, kartlar tek sütundur.
- UPS ayarları yalnızca Ayarlar'dadır. Sistem sayfası şebeke/pil durumunu, Ayarlar'daki kartı açan bağlantıyı ve
  acil kapatma geri sayımını göstermeye devam eder.
- "Bilgi" düğmesi her yerde "?" simgesidir. Ağ ve Ayarlar ilk açılışta "Yükleniyor..." yazar.
- Yedi stil, açık/koyu tema, sıkışık yoğunluk ve İngilizce çalışır.
