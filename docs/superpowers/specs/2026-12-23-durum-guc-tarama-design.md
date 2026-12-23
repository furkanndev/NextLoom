# Durum sayfası, güç/maliyet ve imaj taraması (kısa tasarım)

Onay: 2026-12-23, kullanıcı "Başla". Passkey (yalnızca IP ile erişim, alan adı yok), dış katalog (yabancı compose riski) ve roller (tek kullanıcı) bilerek atlandı.

## Durum sayfası
- `/status` (statik `web/status.html` + `status.js`), veri `GET /api/status-page` (oturumsuz, `PUBLIC`). Varsayılan kapalı; kapalıyken 404.
- Ayar: `GET/POST /api/status-page/settings` (oturum + parola). Seçim: izleme kontrolleri ve servisler, en fazla 30; başlık en fazla 60 karakter.
- Çıktıda yalnızca ad, durum (up/down/maintenance/unknown) ve 24 sa / 7 gün çalışma oranı. Hedef, IP, imaj ve sürüm yok. Yanıt 15 sn önbellekli.
- Çalışma oranı kesinti kayıtlarından hesaplanır. Kontroller için `outages.json` kullanılır, servisler için dakikalık örnekle `status_outages.json` (`svc:<ad>`). Oran, öğe sayfaya eklendiği andan itibaren sayılır. Ölçülmeyen bir servisin açık kesintisi kaydederken kapatılır.

## Güç ve maliyet
- Intel RAPL `energy_uj` dakikada bir okunur. Dosya yalnızca root'a açık olduğu için `sudo -n cat` kullanılır.
- Sayaç sarması düzeltilir; 1 saatten uzun boşluk ve 400 W üstü okuma atılır. Toplam = işlemci + sabit taban (varsayılan 10 W, 0–300 W). Bu bir tahmindir ve arayüzde öyle yazar.
- Günlük Wh değerleri `energy.json`'da 400 gün tutulur. Ay sonu tahmini, ayın ilk ölçüm gününden bugüne olan ortalamadan hesaplanır; ilk 6 saat tahmin verilmez.
- `GET /api/energy`, `POST /api/energy/settings`. Ayar: taban, kWh fiyatı, para birimi; parola istenmez, denetim kaydına yazılır.
- Dışa aktarmaya `power_w` / `energy_today_kwh` ile `nextloom_power_watts` / `nextloom_energy_today_kwh` eklendi.

## İmaj taraması
- `aquasec/trivy:0.77.0` (sürüm sabit) `docker run --rm` ile çalıştırılır. Docker soketi bağlanır, veritabanı `nextloom-trivy-cache` biriminde tutulur.
- Yalnızca `CRITICAL,HIGH` aranır. Tarama yalnızca elle başlar, aynı anda tek tarama çalışır, zaman aşımı 30 dk; zaman aşımında konteyner silinir.
- `nextloom-trivy` konteyneri panelin konteyner listesinde gösterilmez (`HIDDEN_CONTAINERS`).
- `POST/GET /api/svcscan/{ad}`. Sonuç `imgscan.json`'a yazılır: sayılar, düzeltmesi olanların sayısı, en fazla 150 açık.
