# Dışa aktarma: Prometheus ve Home Assistant (kısa tasarım)

## Amaç
Sunucunun durumunu kullanıcının kendi Grafana'sında ya da Home Assistant panosunda görmek ve bozulunca
oradan otomasyon tetiklemek. Panelin zaten topladığı veriler dışarıya okunabilir biçimde verilir.

## Hedefler / hedef dışı
- Hedef: `/api/export/prometheus` (metin biçimi) ve `/api/export/json` (HA REST sensörü için düz JSON),
  salt okunur anahtarla; Ayarlar'da açma/kapama, anahtar yenileme ve hazır ayar örnekleri.
- Hedef dışı: MQTT ve HA otomatik keşfi, geçmiş veri (yalnızca anlık değer), işlem yapma yetkisi.
- Karşı hedef: varsayılan açık olmak ya da oturum anahtarı/çoklu sunucu anahtarıyla aynı anahtarı kullanmak.

## Yaklaşımlar
1. **Çekme uçları + ayrı anahtar (seçilen):** ek bağımlılık yok; Prometheus ve HA ikisi de Bearer başlığı gönderebilir.
2. MQTT ile itme ve HA keşfi: sensörler kendiliğinden belirir ama aracı (broker) ve yeni kütüphane ister.
3. Çoklu sunucu durum anahtarını yeniden kullanmak: tek anahtarı yenilemek iki özelliği birden bozar.

## Kurallar
- Kapalıyken uçlar 404 döner; açmak, kapatmak ve anahtarı yenilemek panel parolası ister ve denetim kaydına yazılır.
- Anahtar `DATA/export_token.txt` (0600), 32 baytlık rastgele; karşılaştırma sabit sürede. Kapatınca dosya silinir.
- Bekleyen apt güncellemeleri arka planda 10 dakikada bir sayılır; okuma beklemez (henüz sayılmadıysa değer verilmez).
- Bilinmeyen değer (sıcaklık yok, kontrol henüz çalışmadı) Prometheus'ta satır olarak hiç yazılmaz, JSON'da `null`.
- Prometheus adları `nextloom_` önekli, birimler adda (`_bytes`, `_seconds`, `_percent`); etiket değerleri kaçışlanır.
- Veriler: CPU, iowait, RAM, takas, sistem diski, sıcaklık, ağ hızı, yük, çalışma süresi, konteyner durumu ve
  güncellemesi, kesinti kontrolü durumu ve yanıt süresi, bekleyen güncellemeler, son yedeğin sonucu ve zamanı,
  uyarı sayısı, sürüm bilgisi.
