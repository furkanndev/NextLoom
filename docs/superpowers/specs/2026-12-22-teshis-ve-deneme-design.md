# Kablo teşhisi, hız testi, yedek denemesi, haftalık özet (kısa tasarım)

Tarih: 2026-12-22 · Durum: kullanıcı onayladı ("Onaylıyorum")

## Amaç
Bir şey yavaşladığında ya da bozulduğunda panel nedenini ve sıradaki adımı söylesin.

## Yaklaşımlar
- **Seçilen:** mevcut Ağ, Yedekler ve bildirim koduna küçük modüllerle eklemek; veri ethtool, çekirdek günlüğü
  ve Python standart kütüphanesinden gelir.
- iperf3 ile hız testi: bilgisayara program kurdurur. Yedeği geçici konteynerlerde başlatmak: ağır, port çakışır.

## 1. Kablo teşhisi (Ağ sayfası, salt okunur)
- Her fiziksel kablolu kart: kurulan hız, kartın ve karşı ucun en yüksek hızı, son 7 günün hız geçmişi.
- Geçmiş `journalctl _TRANSPORT=kernel` ile okunur: `-k` yalnızca son açılışı gösterir ve yanlış "hiç gigabit
  olmadı" sonucu verir. Günlük okunamıyorsa "bilinmiyor" denir, "hiç" denmez.
- 1000 Mbps kurulup tutunamadıysa süresiyle yazılır; 60 sn'den kısa süren bağlantılar "kopma" sayılır.
- 10 Mbps arıza sayılmaz (karşı bilgisayar kapalı ya da uykuda). Kart açıkken 5 sn'de bir yenilenir.
- Karşı ucun düşük hız önermesi onun arızası demek değildir: gigabit kurulamayınca kart kendini düşürebilir.

## 2. Yerel hız testi (Ağ sayfası)
- Tarayıcı ile sunucu arası 8'er sn indirme/yükleme; rastgele veri, diske yazılmaz; aynı anda tek test.
- Yol, istemci adresine giden rotadan bulunur (kablo/Wi-Fi/Tailscale). Kablo ölçülmediyse açıkça yazılır.
- Bir çekirdek %90 üstündeyse "sonucu işlemci sınırlıyor olabilir" denir.
- Hedef dışı: paneli doğrudan kablo adresine açmak (Caddy + UFW değişikliği; kullanıcıya ayrıca sorulacak).

## 3. Yedek denemesi (Yedekler sayfası)
- 30 günde bir, yeni gece yedeğinden sonraki 3 saat içinde; başarısızsa 7 gün sonra yeniden. "Şimdi dene" düğmesi.
- Python `tarfile` ile yetkisiz, `BACKUP_DIR` altında `mkdtemp` klasörüne açılır; yalnızca o klasör silinir.
- Denetim: her dosyanın boyutu, SQLite `integrity_check` (yalnızca SQLite başlığı olanlar), panel JSON'ları.
- Yedek, geri yükleme, eşitleme sürerken ya da yer yokken çalışmaz. Şifreli yedek kayıtlı anahtarla açılır.
- Uygulamaları başlatmaz; arayüz bunu söyler. Hata ve yer yokluğu acil bildirim gönderir.

## 4. Haftalık özet
- Mevcut mesaja son yedek, son yedek denemesi, 7 günün kesintileri ve bekleyen güncellemeler eklenir.
- Kesintiler `outages.json`'a yazılır (üst üste 2 başarısız ölçüm = kesinti, 30 gün saklanır).
- "Özeti şimdi gönder" düğmesi aynı metin üreticisini kullanır; hata sessizce yutulmaz.

## Kısıtlar
Yeni bağımlılık yok, VERSION yükseltilmez, arayüz metinleri Türkçe + İngilizce. Kullanıcının `basestack.py` ve
`docker-compose.yml` değişiklikleri commit'lere girmez. Sunucuya kurulum ve push ayrıca sorulur.
