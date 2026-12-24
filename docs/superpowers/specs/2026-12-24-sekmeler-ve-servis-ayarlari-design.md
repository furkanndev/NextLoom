# Sistem ve Yedekler sekmeleri, servis kartında ayarlar simgesi (kısa tasarım)

## Amaç
Kullanıcı, Ayarlar'daki sekmeli düzeni beğendi; Sistem ve Yedekler'in de böyle olmasını, servis kartlarındaki
ikincil düğmelerin tek bir ayarlar simgesinde toplanmasını istedi.

## Kurallar
- Üç sayfa aynı bileşeni kullanır (`web/tabs_ui.js`, `pageTabs`). Son sekme sayfa başına bu tarayıcıda hatırlanır.
- Sistem: Sistem servisleri (servisler, zamanlanmış görevler), Diskler (diskler, SMART, yer kaplayanlar),
  Güç (güç ve batarya, tüketim), Günlükler (canlı günlük, açılış/kapanış), Portlar ve işlemler.
- Yedekler: Yedekler (zamanlama, dosyalar, şifreleme), Harici kopyalar (uzak, USB artımlı, medya),
  Geri yükleme (yükleme, yedek denemesi), Neler yedekleniyor?
- Uyarılar (başarısız servis, düşük pil, yedek hatası) sekmelerin üstünde, her sekmede görünür.
- Genel Bakış'taki disk ve yedek uyarıları ilgili sekmeyi açar.
- Kart sıralaması (sürükleme) korunur: kartlar DOM'da kalır, sekme yalnızca gizler.
- Yedekler'de 4 saniyelik yenileme formlara dokunmaz ve seçili sekmeyi değiştirmez. Yükleme bitince Yedekler,
  geri yükleme başlayınca Geri yükleme sekmesi açılır.
- Servis kartında yalnızca Aç, Başlat / Yeniden başlat, Durdur ve dişli kalır. Diğer her işlem dişlideki penceredir;
  her birinin kısa açıklaması vardır, tehlikeliler en altta ve kırmızıdır.
- Yeni sürüm ya da herkese açık üyelik varsa dişlide turuncu nokta çıkar.
- Bir işlemi silmek ya da işlem uçlarını değiştirmek hedef dışıdır.
