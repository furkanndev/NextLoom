# Görev Yöneticisi ve Kara Kutu: Tasarım

Tarih: 2026-11-30 · Durum: onay bekliyor

## Amaç ve neden

Sunucu ara ara kasıyor ve **neyin yaptığı bulunamıyor**. Kullanıcı panele periyodik kontrol için giriyor; kasma çoğu zaman o an değil, önceden yaşanmış oluyor. Bugün panel CPU, RAM ve iowait değerlerini son 1 saat için bellekte tutuyor (`server/app.py:57`), ama **hangi işlemin/servisin** sebep olduğunu hiçbir yere kaydetmiyor. Sistem sayfasındaki işlem listesi (`server/system.py:215`) yalnızca o anın ilk ~13 işlemini gösteriyor.

Bu özellik iki soruya cevap verir:

1. **"Son kontrolümden beri ne oldu?"** Geçmişteki yavaşlamalar, ne zaman, ne kadar sürdüğü, türü ve suçlusu.
2. **"Şu an ne çalışıyor?"** Windows Görev Yöneticisi gibi canlı, aranabilir işlem listesi.

## Hedefler

- Kasma olaylarını kendiliğinden yakalayıp 30 gün saklamak; her olayda tür (CPU / disk / bellek / sıcaklık), süre ve ilk 5 suçlu.
- Suçluyu insanın anlayacağı adla göstermek: çıplak `python3` yerine "Home Assistant (Docker)" ya da "nextloom.service".
- Disk darboğazını servis/konteyner bazında açıklamak (ev sunucularında en sık gözden kaçan neden).
- Panele girince "son ziyaretinden beri N olay" özeti.
- Saatlik özet: her saatte en çok CPU, RAM ve disk kullanan 5 grup; "dün gece neler oldu" sorusuna bakılabilsin.
- Genel Bakış grafiğinde (son 1 saat) herhangi bir ana tıklayınca o anın ilk 5 işlemi.
- Canlı Görev Yöneticisi: tüm işlemler, sıralama, arama, servise göre gruplama, ağaç görünümü, korumalı sonlandırma.

## Hedef olmayanlar (bu sürümde yok)

- Bildirime suçluyu eklemek, OOM olaylarını yakalamak, disk dolma tahmini (sonraki sürüm).
- Uzun süreli tam zaman serisi saklamak.
- İşlem başına (konteyner içindeki işlem düzeyinde) disk kullanımı. Disk yalnızca servis/konteyner düzeyinde.
- nice/öncelik değiştirme, CPU sınırlama.

## Kaçınılacaklar (çalışsa bile başarısızlık sayılır)

- **Panelin kendisinin yük olması.** Zayıf makinede (Raspberry Pi) toplayıcı, ortalamada tek çekirdeğin %2'sini geçmemeli.
- **SD kartı yıpratmak.** Her 5 saniyede diske yazmak yok; diske yazım yalnızca saatte bir ve olay kapanınca.
- **Panelden sunucuya erişimi koparmak.** `sshd`, `dockerd`, `systemd`, panelin kendisi vb. sonlandırılamaz.
- **Yanlış alarm seli.** Kısa sıçramalar (ör. 20 sn'lik derleme) olay sayılmaz.

## Kısıtlar

- Yeni bağımlılık yok: Python 3.10+ ve aiohttp. Veriler `/proc` ve `/sys`'ten okunur (mevcut `Metrics` gibi).
- Panel root değil. Root'a ait işlemlerin `/proc/<pid>/io` dosyası okunamaz; CPU/RAM (`stat`, `status`) okunabilir. Disk bilgisi bu yüzden cgroup v2 sayaçlarından (`/sys/fs/cgroup/.../io.stat`, root gerektirmez) alınır.
- cgroup v1 olan eski sistemlerde disk-bazlı suçlu "bilinmiyor" olarak gösterilir; özelliğin geri kalanı çalışır.
- Mevcut yapı korunur: sunucu modülü `register(app, core)` deseninde, arayüz derleme adımı olmadan `PAGES` kaydıyla; Türkçe ve İngilizce.

## Yaklaşımlar

| Yaklaşım | Ne | Artı | Eksi | Karar |
| :--- | :--- | :--- | :--- | :--- |
| A | Var olan 1 saatlik bellek geçmişine ilk-N işlemleri eklemek | En basit | Yeniden başlatmada silinir; 1 saat periyodik kontrole yetmez | Yalnızca "son 1 saat, tıkla-gör" için kullanılır |
| **B** | **Olay bazlı kara kutu + saatlik özet, diskte 30 gün** | Az yazım, az yer, günler geriye gider, teşhis içerir | Olay dışındaki küçük dalgalanmaların suçlusu yalnızca saatlik özetle görünür | **Seçildi** |
| C | Her örneği tüm işlemlerle SQLite'a yazmak | En ayrıntılı | Günde milyonlarca satır; SD kart yıpranır, zayıf makinede yük | Elendi |

B seçildi çünkü kullanıcının ihtiyacı "geçmişte ne oldu"yu günler sonra görmek ve hedef donanım zayıf olabilir. A, B'nin içinde 1 saatlik bellek katmanı olarak yaşar.

## Tasarım

### 1. Toplayıcı (`server/procs.py`, yeni modül)

Her 5 saniyede (mevcut `SAMPLE_EVERY` ile aynı) bir tur:

- **İşlemler:** `/proc/<pid>/stat` (utime+stime farkı → CPU %, starttime), `/proc/<pid>/status` (VmRSS, Uid, PPid), `comm`. Çekirdek iş parçacıkları (PPid 2 / boş cmdline) ayrı işaretlenir ve varsayılan olarak gizlenir. `cmdline` yalnızca canlı listede ve detayda okunur, her turda okunmaz.
- **Gruplama:** `/proc/<pid>/cgroup` yolundan grup çıkarılır:
  - `docker-<id>.scope` ya da `/docker/<id>` → konteyner adı (`docker ps` çıktısı 60 sn'de bir önbelleğe alınır; Servisler sayfasının etiketleri kullanılır).
  - `<ad>.service` → systemd servisi.
  - `user-<uid>.slice/session-*` → "Kullanıcı oturumu (terminal/SSH)".
  - Diğer → "Sistem".
- **Disk:** her grubun cgroup `io.stat` (`rbytes`, `wbytes`) farkı → grup başına okuma/yazma hızı.
- **Baskı göstergeleri:** `/proc/pressure/{cpu,io,memory}` (PSI, varsa) `some avg10`; `/proc/vmstat` `pswpin/pswpout` farkı (swap trafiği). Sıcaklık `METRICS.latest`'ten.
- Tur süresi ölçülür; 5 sn'lik bütçenin %5'ini (250 ms) aşarsa aralık 10 sn'ye çıkar ve günlüğe bir kez yazılır.

Bellekte tutulanlar:

- **1 saatlik halka:** her örnek için ilk 5 işlem (CPU'ya göre) + ilk 3 grup (disk'e göre). 720 × küçük kayıt. Genel Bakış grafiğinde tıklama bunu kullanır.
- **Saatlik birikim:** grup başına toplam CPU-saniye, en yüksek RSS, toplam okunan/yazılan bayt.

### 2. Olay algılama

Dört olay türü, varsayılan koşullar:

| Tür | Başlama koşulu (2 dk boyunca sürekli) | Kapanma |
| :--- | :--- | :--- |
| CPU | CPU ≥ %85 (ya da PSI cpu some ≥ 40) | 1 dk boyunca %70 altı |
| Disk | iowait ≥ %25 (ya da PSI io some ≥ 30) | 1 dk boyunca %15 altı |
| Bellek | Kullanılabilir RAM < %8 **veya** swap-in > 1 MB/sn | 1 dk boyunca koşul yok |
| Sıcaklık | Sıcaklık ≥ mevcut `temp_bad` eşiği | 1 dk boyunca `temp_warn` altı |

- Eşikler bu sürümde sabit (kodda sabit olarak, tek yerde); Ayarlar'a taşımak sonraki sürüm.
- Olay sürerken suçlular birikir: CPU için grup ve işlem başına CPU-saniye, disk için grup başına bayt, bellek için en yüksek RSS. Olay kapanınca ilk 5 suçlu ve payları (%) kaydedilir.
- **Teşhis cümlesi** kurallı üretilir, ör.: "Disk darboğazı, 14 dk. Yazmanın %78'i: immich_server (Docker)." Tek suçlu baskın değilse (ilk < %40) "Birden fazla servis: …".
- Aynı türden olaylar 5 dk içinde tekrar başlarsa birleştirilir.
- Panel bir olay sürerken yeniden başlarsa açık olay kaybolabilir; kabul edilen bir eksik (diske her 5 sn yazmamak için).

### 3. Saklama

`core.DATA / "blackbox"` altında (0700), JSON satırları:

- `events.jsonl`: kapanan her olay bir satır: `{start, end, kind, peak, diagnosis, culprits: [{group, label, share, pid?, name?}]}`.
- `hourly.jsonl`: her saat başı bir satır: `{t, cpu: [...5], mem: [...5], io: [...5]}`.
- 30 günden eski satırlar günde bir kez temizlenir (dosya yeniden yazılır, atomik `tmp → replace`).
- Tahmini boyut: saatlik ~1 KB × 720 = < 1 MB; olaylar ihmal edilebilir. Diske yazım: saatte 1 + olay başına 1.
- Bu klasör yedeğe **eklenmez** (teşhis verisi, kurtarılması gerekmez).

### 4. API

| Yol | Ne döner |
| :--- | :--- |
| `GET /api/procs` | Canlı tüm işlemler: pid, starttime, ad, kullanıcı, CPU %, RSS, grup etiketi, ppid, durum, korumalı mı. Yalnızca istek gelince tam tarama yapılır (cmdline dahil). |
| `GET /api/procs/{pid}` | Detay: cmdline, çalışma süresi, iş parçacığı sayısı, dinlediği portlar (yetki varsa), grup. |
| `GET /api/procs/groups` | Grup başına anlık CPU, RAM, disk okuma/yazma. |
| `GET /api/blackbox/at?t=…` | 1 saatlik halkadan o ana en yakın örneğin ilk işlemleri ve grupları. |
| `GET /api/blackbox/events?since=…` | Olaylar (varsayılan son 30 gün) + şu an açık olay varsa o. |
| `GET /api/blackbox/hourly?day=YYYY-MM-DD` | O günün saatlik özetleri. |
| `POST /api/procs/{pid}/signal` | `{starttime, sig: "term" \| "kill", password}`. |

### 5. Sonlandırma güvenliği

- Panel parolası yeniden istenir (`F.reauth`), her işlem denetim günlüğüne yazılır (`core.audit`, `islem.sonlandir`).
- `starttime` eşleşmeli: PID yeniden kullanılmışsa reddedilir.
- **Korumalı:** PID 1, çekirdek iş parçacıkları, panelin kendi PID'i ve ebeveyni, ve adı/grubu şunlardan olanlar: `systemd*`, `sshd`, `dockerd`, `containerd*`, `dbus*`, `journald`, `nextloom.service`, `caddy` konteyneri. Liste tek bir sabitte.
- Başka kullanıcıya ait işlem için `sudo -n kill` kullanılır (mevcut `F.sh(..., sudo=True)` deseni); sudo yoksa yalnızca panel kullanıcısının işlemleri sonlandırılabilir ve diğerlerinde düğme pasif, açıklamalı.
- İşlem bir Docker konteynerine aitse, sonlandırma iletişim kutusu "Konteyner yeniden başlar ya da durur; bunun yerine Servisler'den yeniden başlatmayı düşünün" uyarısı ve bağlantısı gösterir.

### 6. Arayüz

Yeni sayfa **"Görevler"** (`tasks`), menüde İzleme grubunda Sistem'in yanında. İki sekme:

```
┌ Görevler ───────────────────────────────────────────────┐
│ [Canlı] [Geçmiş]                          🔍 ara...      │
│ Gruplama: (•) Servise göre  ( ) Düz liste  ( ) Ağaç      │
│ ▾ immich_server (Docker)       CPU 142%  RAM 1.2 GB  ✎ 38 MB/s │
│     ffmpeg        4121  root   CPU 120%  RAM 410 MB   [⋯] │
│     node          3001  root   CPU  22%  RAM 600 MB   [⋯] │
│ ▸ jellyfin (Docker)            CPU   3%  RAM 380 MB      │
│ ▸ Sistem                       CPU   2%  RAM 210 MB      │
└─────────────────────────────────────────────────────────┘
```

- **Canlı:** 3 sn'de bir yenilenir, yalnızca sekme görünürken (mevcut `every` deseni). Sütun başlığına tıklayınca sıralanır. `[⋯]` → detay ve "Sonlandır / Zorla sonlandır".
- **Geçmiş:** olay listesi (yeniden eskiye): tür simgesi, zaman, süre, teşhis cümlesi, açılınca ilk 5 suçlu. Altında gün seçici + saatlik özet tablosu ("Bu saatte en çok: …").
- **Genel Bakış:**
  - Üstte bant: "Son ziyaretinden beri 2 olay — dün 03:10 disk darboğazı (14 dk, yedekleme)" → Geçmiş'e gider. "Son ziyaret" zamanı tarayıcıda (`localStorage`) tutulur; yoksa son 24 saat. Olay yoksa bant görünmez.
  - Grafiklerde son 1 saat içindeki olaylar arka planda renkli şerit olarak çizilir; grafiğe tıklayınca o anın ilk 5 işlemi açılır kutuda gösterilir (`/api/blackbox/at`).
- **Sistem sayfası:** mevcut işlem tablosu kaldırılır, yerine "Tüm işlemler için Görevler →" bağlantısı. (`/api/system` içindeki `procs` alanını yalnızca bu tablo kullanıyor, `web/pages2.js:181`; alanla birlikte kaldırılır.)
- Türkçe/İngilizce metinler mevcut i18n dosyalarına; Yardım'a kısa bir "Sunucu neden yavaşladı?" rehberi.

## Kullanıcının kararları

- Odak: teşhis ("sunucu kasınca neyin yaptığını bulamıyorum"), kullanım biçimi periyodik kontrol.
- Yaklaşım B (kullanıcı onayladı).

## Benim kararlarım (düzeltilebilir)

- Saklama süresi 30 gün; olay eşikleri yukarıdaki tablo, bu sürümde Ayarlar'da değiştirilemez.
- Disk suçlusu servis/konteyner düzeyinde (cgroup), işlem düzeyinde değil.
- Sonlandırma ilk sürümde var, koruma listesi + parola + PID/starttime denetimiyle.
- "Son ziyaret" tarayıcı başına (sunucuda değil).
- Sistem sayfasındaki işlem listesi Görevler'e taşınır.
- Kara kutu verisi yedeğe alınmaz.

## Uygulayıcıya kalanlar

- `/proc` ayrıştırıcıları ve olay algılayıcının saf fonksiyonlar olarak yazılması; örnek `/proc` metinleriyle birim testleri (projede henüz test klasörü yok; `tests/` açılabilir). `HLP_DRYRUN` ortamında sahte veriyle çalışabilmeli.
- Grafik üstüne olay şeridi ve tıklama için `drawLines` (`web/app.js`) genişletmesinin biçimi.
- Konteyner kimliği → ad eşlemesinin mevcut Docker kodundan (`/api/services`) yeniden kullanılması.
- Gruplama ağacında çok sayıda işlem (> 500) için sanal kaydırma gerekip gerekmediği; gerekmiyorsa basit tablo.
