# Gelişmiş Dosya Yöneticisi — Tasarım

**Tarih:** 2026-12-05
**İstek:** Dosyalar sayfasına fare ile sürükle-bırak, görünüm ve sıralama seçenekleri ve diğer gelişmiş dosya sistemi özellikleri.

## Bugünkü durum (incelendi)

- `web/files_ui.js` (IIFE): çoklu seçim (onay kutusu), toplu Zip/Taşı/Kopyala/Sil, "pano" çubuğu ile yapıştırma, önizleme, metin düzenleyici, arama, paylaşım bağlantıları, disk kutuları.
- `web/app.js:854-867`: `upload()` dosyaları sırayla tek tek XHR ile yükler. `#fDrop` işletim sisteminden bırakılan **dosyaları** alır. Klasör bırakılırsa çalışmaz. Ayrıca `dragenter/dragover/dragleave/drop` olaylarının hepsinde `preventDefault` çağrılır.
- `server/app.py:897 api_upload`: `os.path.basename(part.filename)` kullanır. Alt klasör desteği yok. Aynı adlı dosyanın **üzerine sessizce yazar**.
- `server/files_ext.py api_batch` (move/copy):
  - Döngünün ortasında 409 döner. Önceki öğeler taşınmış olur, yani işlem yarım kalır.
  - `raw_paths[:200]` fazlasını sessizce keser.
- Sıralama sunucuda sabittir: önce klasörler, sonra ada göre. Görünüm, sıralama ya da gizli dosya seçeneği yok.

## Kapsam

### A. Sürükle-bırak (asıl istek)
1. **İç sürükleme (taşı/kopyala):**
   - Satır ya da kutucuk sürüklenebilir. Kök diskler sürüklenmez.
   - Sürüklenen öğe seçiliyse tüm seçim taşınır, değilse yalnız o öğe.
   - Bırakma hedefleri: klasör satırı/kutucuğu, yol çubuğundaki (crumbs) bağlantılar ve disk kutuları.
   - Varsayılan işlem **taşı**dır. **Ctrl** basılıysa **kopyala**.
   - İmleç ve hedef vurgusu işlemi gösterir.
   - Şu bırakmalar reddedilir: bir klasörü kendi içine ya da alt klasörüne bırakmak, öğeyi zaten bulunduğu klasöre bırakmak.
2. **İşletim sisteminden bırakma:**
   - Dosyalar ve **klasörler** (`webkitGetAsEntry` ile ağaç dolaşılır) yüklenir.
   - Klasör satırına bırakılırsa o klasöre, boş alana bırakılırsa bulunulan klasöre yüklenir.
   - Bırakmanın içeriden mi dışarıdan mı geldiği `dataTransfer.types` ile ayırt edilir: `"Files"` ya da özel tür `application/x-nextloom-paths`.
3. **Dokunmatik ekran:** HTML5 sürükleme dokunmatikte çalışmaz. Taşı/Kopyala ve pano çubuğu aynen kalır.

### B. Görünüm
- Üç görünüm:
  - **Liste:** bugünkü tablo.
  - **Sıkı liste:** dar satırlar, işlemler "⋯" menüsünde.
  - **Izgara:** kutucuklar.
- Izgarada resimler küçük önizleme olarak gösterilir: `/api/files/view`, `loading="lazy"`, yalnızca ≤ 8 MB resimler. Diğerleri simgeyle gösterilir.
- Seçim `localStorage` içinde `hl_files_view` anahtarında saklanır.

### C. Sıralama ve süzme
- **Sıralama:** ad, boyut, değişme tarihi, tür; artan ya da azalan.
  - Klasörler her zaman önce gelir.
  - Ad sıralaması doğal sıralamadır: `localeCompare(..., {numeric:true, sensitivity:"base"})`. Böylece "dosya2" "dosya10"dan önce gelir.
  - Liste görünümlerinde tablo başlığına tıklanır (`aria-sort`). Izgarada araç çubuğundaki seçim kutusu kullanılır.
  - Seçim `hl_files_sort` anahtarında saklanır, örneğin `"name:asc"`.
- **Tür süzgeci:** Tümü / Klasör / Resim / Video / Ses / Belge / Arşiv.
- **Gizli dosyalar** (`.` ile başlayanlar) aç/kapa düğmesiyle gösterilir. Varsayılan: gizli. Seçim `hl_files_hidden` anahtarında saklanır.
- Sıralama ve süzme istemcide, `curItems` üzerinde yapılır. Sunucu değişmez.

### D. Seçim, klavye, menü
- **Satıra tıklama:**
  - Ctrl+tık: seçime ekler ya da çıkarır.
  - Shift+tık: son tıklanandan bu yana aralığı seçer.
  - Ada tıklamak bugünkü gibi açar.
- **Klavye** (yalnızca Dosyalar görünürken; odak bir giriş kutusunda değilken ve pencere açık değilken):
  - Ctrl+A: tümünü seç
  - Esc: seçimi temizle
  - Delete: seçileni sil (onaylı)
  - F2: tek seçiliyi yeniden adlandır
  - Enter: tek seçiliyi aç
  - Backspace ya da Alt+↑: üst klasör
- **Sağ tık / "⋯" menüsü:** öğeye özgü işlemler (Aç, İndir, Önizle, Düzenle, Arşivi aç, Paylaş, Adını değiştir, Taşı, Kopyala, Sil). Liste görünümü bugünkü düğmeleri korur. Sıkı liste ve ızgarada yalnız menü vardır.

### E. Yükleme ve çakışma
- **Yükleme kuyruğu paneli:** dosya başına ilerleme, toplam ilerleme, **İptal** (bekleyenleri bırakır, süren XHR'ı keser) ve hata listesi.
- **"Klasör yükle"** düğmesi: `<input webkitdirectory>` kullanır, `webkitRelativePath` korunur.
- **Çakışma penceresi** (yükleme, taşıma ve kopyalama için ortak): "Üzerine yaz / Atla / İkisini de tut (yeniden adlandır)".
  - Klasörün üzerine yazılmaz. Klasörde "Üzerine yaz" seçilirse o öğe atlanır ve kullanıcıya söylenir.

### Sunucu değişiklikleri
- `api_upload`:
  - İsteğe bağlı `rel` sorgu parametresi alır: göreli alt klasör, örneğin `Fotolar/2024`. Klasörler `safe()` denetiminden geçerek oluşturulur.
  - İsteğe bağlı `on_conflict` parametresi alır: `overwrite` (varsayılan, eski davranış), `skip` ya da `rename`.
  - Yanıt: `{"ok", "saved", "skipped"}`.
- `api_batch` move/copy:
  - **Önce tüm öğeler denetlenir, sonra işlem yapılır.**
  - `on_conflict` alır: `fail` (varsayılan), `skip`, `rename` ya da `overwrite` (yalnız dosya).
  - `fail` durumunda hiçbir şeye dokunmadan 409 ve `{"error", "conflicts": [adlar]}` döner.
  - 200'den fazla öğe gelirse kesmek yerine 400 döner.
  - Yanıt: `{"ok", "count", "skipped": [...]}`.
- Saf, Windows'ta da test edilebilen yardımcılar `server/files_ext.py` içine konur:
  - `clean_relpath(rel) -> str | None`: `..`, mutlak yol, `\`, boş parça, NUL ve 32'den fazla düzey reddedilir.
  - `unique_name(dir: Path, name: str) -> str`: `ad (1).uzantı`, `ad (2).uzantı`… `.tar.gz` tek uzantı sayılır.

## Bilerek dışarıda bırakılanlar (kullanıcıya sorulacak)
- **Çöp kutusu** (silineni geri alma): silme davranışını değiştirir, kullanıcının kararıdır.
- Sunucu tarafında küçük resim üretimi (Pillow yok).
- Klasör boyutu hesaplama, akışlı (streaming) Zip.
- Sürüklerken klasörün üzerinde bekleyince içine girme.
- Sekmeler, çift panel ve sık kullanılanlar.

## Güvenlik
- Yeni her yol `safe()` ya da `ROOTS.safe()` denetiminden geçer. `rel` önce `clean_relpath` ile temizlenir.
- Dosya adları yalnızca `createTextNode` ya da `h()` ile yazılır, asla `innerHTML` ile.
- Sürükleme verisi (`application/x-nextloom-paths`) yalnızca yol listesidir. Sunucu yine her yolu denetler.
