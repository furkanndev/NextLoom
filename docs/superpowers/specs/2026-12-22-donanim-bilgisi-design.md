# Genel Bakış: donanım bilgisi ve tıklanabilir göstergeler (kısa tasarım)

Tarih: 2026-12-22 · Durum: kullanıcı onayladı ("Evet, başla")

## Amaç
Genel Bakış'ta sunucunun işlemci/RAM/disk modeli gibi donanım bilgileri görünsün; CPU kutusuna
tıklayınca işlemciyi kullanan işlemler açılsın. Ek bilgiler (kullanıcı bana bıraktı): makine/BIOS,
ekran kartı, RAM yuvaları, ağ kartı ve bağlantı hızı, çekirdek başına yük, sensörler.

## Hedefler
- Genel Bakış'ta "Donanım" kartı (`data-ord="hw"`): makine + BIOS, işlemci (model, çekirdek/iş
  parçacığı, GHz aralığı, önbellek, VT-x), RAM (toplam, yuva yuva modül, dolu/toplam yuva, en çok
  kapasite), diskler (model, boyut, SSD/HDD/NVMe/USB), ekran kartları, fiziksel ağ kartları
  (sürücü, hız, durum), işletim sistemi ve çekirdek.
- Tıklanabilir göstergeler (pencere, açıkken 3 sn'de bir yenilenir, kapanınca durur):
  - CPU: çekirdek başına yük ve anlık GHz, CPU'yu en çok kullanan 15 işlem, "Görevler'de aç".
  - Bellek: döküm (kullanılan/önbellek/tampon/paylaşılan/boş/swap) + RAM'i en çok kullanan 15 işlem.
  - Sıcaklık: tüm hwmon sıcaklık ve fan sensörleri.
  - Disk: fiziksel diskler + bağlı bölümlerin doluluğu.

## Hedef dışı
- Pil ve SMART (Sistem sayfasında var), seri numaraları (gösterilmez), VERSION yükseltme.

## Kısıtlar
- `sudo dmidecode` 5 sn'lik yolda çalışmaz: statik bilgi 10 dk, diskler 30 sn önbellekte.
- sudo/dmidecode/DMI/lspci yoksa (VM, WSL, ARM) kart yalnızca bulduğunu gösterir, hata vermez.
- Disk adları boşluk içerir: `lsblk -J`; loop/zram/ram aygıtları elenir.
- İşlem CPU'su Görevler sayfasıyla aynı birimde (tek çekirdeğin yüzdesi), etiketle belirtilir.
- Mevcut gösterge anahtarları (`data-ord`) değişmez; kayıtlı sıra bozulmaz.

## Yaklaşımlar
1. **Seçilen:** saf ayrıştırıcı modül (`server/hwparse.py`, Windows'ta test edilir) + ince uç
   modülü (`server/hwinfo.py`, `/api/system/hardware|cpu-live|mem-live|sensors`); işlem listesi
   için mevcut `/api/procs` kullanılır. Arayüz ayrı dosyada (`web/hw_ui.js`).
2. `/api/info` içine eklemek: her girişte sudo komutu çalıştırır, elendi.
3. `/api/metrics` örnekleyicisine eklemek: 5 sn yolunu ağırlaştırır, elendi.
