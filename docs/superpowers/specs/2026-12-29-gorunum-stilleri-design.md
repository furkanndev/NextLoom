# Yerleşimi de farklı görünüm stilleri

**Neden:** Yedi stil (Klasik, Sakin, Konsol, Cesur, Apple, Taş, Akış) aynı iskeleti kullanıyordu; yalnızca renk,
köşe ve yazı tipi değiştiği için birbirine benziyordu.

**Karar:** Klasik varsayılan kalır. Diğer altısı kalkar, yerine on dört stil gelir (ilk turdaki Gazete aynı gün beğenilmeyip kaldırıldı, yerine Cam–Taslak eklendi; Mikser, Oyun, Sohbet, Orman ve Sinema uygulamaya yakışmadığı için kaldırıldı, yerine rakip panellerin düzeninden esinlenen Gözlem–Pastil geldi):

| Anahtar | Ad | Menü | Göstergeler | Kartlar |
|---|---|---|---|---|
| `masaustu` | Masaüstü | altta simge çubuğu, üstte şerit | solda tek sütun | pencere içinde |
| `terminal` | Terminal | altta numaralı durum satırı | metin çubukları | başlığı kenarlıkta |
| `kokpit` | Kokpit | solda iki sütunlu tuş takımı | yuvarlak kadran | iri köşeli |
| `mozaik` | Mozaik | sağda siyah şerit | bitişik renkli karo | bitişik |
| `cam` | Cam | üstte yüzen hap | sıvı gibi dolan kutu | yarı saydam, ışıklı zemin |
| `retro` | Retro | üstte simgeli araç çubuğu | bloklu ilerleme çubuğu | 90'lar penceresi |
| `defter` | Defter | solda renkli ayraçlar | yapışkan not | elle çizilmiş kenarlık (koyuda kara tahta) |
| `istasyon` | İstasyon | üstte metro hattı | kalkış panosu | yönlendirme levhası |
| `taslak` | Taslak | solda daralan numaralı ray | sağda cetvelli sütun | teknik çizim (koyuda grafit) |
| `gozlem` | Gözlem | solda dar simge rayı | eşiğe göre renklenen büyük değer | sık ölçüm panelleri |
| `vitrin` | Vitrin | solda yüzen panel | geniş araç kutuları | servisler büyük simgeli vitrin |
| `tablo` | Tablo | solda ağaç | tek şeritte özet | servisler satır satır liste |
| `raf` | Raf | üstte kızıl şerit ve sekmeler | disk yuvası, durum ışığı | üst çizgili kutu |
| `pastil` | Pastil | solda yuvarlak uçlu liste | halka simgeli karo | yumuşak köşeli |

**Kurallar**
- HTML ortaktır; stiller `web/styles.css` içindedir. Tek JS eki, kadran için göstergeye yazılan `--p` (yüzde).
- Yerleşim kuralları `min-width: 761px` içindedir; telefonda alt menü ve "Daha" sayfası değişmez.
- Açık/koyu tema, vurgu rengi, yoğunluk, animasyon tercihi, kart sıralama ve gizleme her stilde çalışır.
- Eski tercih taşınır: `console` → `terminal`, diğerleri → `classic`.
- Ayarlar'daki seçim küçük yerleşim önizlemeleriyle yapılır.
- Vurgu rengi varsayılan olarak "stile uygun"dur (`STYLE_ACCENTS`); eskiden varsayılan mavi her stili maviye boyuyordu.
  Klasik dışında hiçbir stil mavi değildir. Kullanıcı isterse sabit renk seçer.
- Seçilen renk yalnız vurguyu değil bütün arayüzü boyar (`web/tint.js`): stilin zemin, panel, çizgi, yazı ve duvar kağıdı
  renkleri OKLCH'de aynı açıklıkta kalır, tonları seçilen renge kayar. Durum renkleri (yeşil/turuncu/kırmızı) değişmez.
  Gri seçilirse stil renksizleşir; "Kendi rengim" iki temada da okunacak açıklığa çekilir.
- Bütün stiller buzlu camdır (ölçü Cam stilinden: %60 dolu yüzey, 22px bulanıklık); arkada stilin renginden yumuşak ışıklar durur.
  Açılır pencereler daha dolu kalır. Telefonda kartlar yalnız yarı saydamdır, bulanıklık alt menü ve pencerelerdedir.
  "Saydamlığı azalt" tercihi açıksa yüzeyler dolu çizilir.

**Değerlendirilen yollar:** (1) eskilerin yanına eklemek: 12 seçenek, çoğu yine benzer; (2) yalnızca eskileri
düzeltmek: isimler yeni yerleşimlere uymuyor; (3) değiştirmek: seçilen, kullanıcı 2026-12-29'da onayladı.
