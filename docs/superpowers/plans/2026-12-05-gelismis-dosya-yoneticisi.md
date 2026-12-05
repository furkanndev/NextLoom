# Gelişmiş Dosya Yöneticisi Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax. Görevleri **sırayla** yap; hepsi `web/files_ui.js`'e dokunur.

**Goal:** Dosyalar sayfasına şunları eklemek:
- fare ile sürükle-bırak (iç taşıma/kopyalama, klasör yükleme)
- görünüm modları
- sıralama ve süzme
- aralık seçimi, klavye kısayolları, sağ tık menüsü
- yükleme kuyruğu ve çakışma penceresi

**Architecture:**
- Durum `web/files_ui.js` IIFE'sinde kalır: `curPath`, `selected`, `curItems`. Yeni dosya açılmaz, aynı IIFE genişletilir.
- Sıralama, süzme ve görünüm istemcidedir.
- Sunucuda `api_upload` ile `api_batch`'e yalnız `rel` ve `on_conflict` desteği eklenir. Saf yardımcılar `server/files_ext.py`'ye gider.

**Tech Stack:** düz JS (çerçeve yok, `h()` yardımcısı), aiohttp, unittest.

**Spec:** `docs/superpowers/specs/2026-12-05-gelismis-dosya-yoneticisi-design.md`. **Önce bunu oku.**

## Global Constraints
- `VERSION` değişmez. Sunucuya dağıtım yok. **Commit yok**, düzenleyici (orkestratör) karar verir.
- Dış istek ve CDN yok. Yeni bağımlılık yok.
- `innerHTML` yok. Sunucudan ya da kullanıcıdan gelen her ad `h()` ya da `document.createTextNode` ile yazılır.
- Yeni her Türkçe arayüz metni için `web/i18n5.js` sonuna yeni bir `Object.assign(EN, {...})` bloğu eklenir.
  - `${n} seçili` gibi değişkenli metinlerden kaçın. Gerekirse `EN_PATTERNS`'e desen ekle (bkz. `web/i18n.js`).
- `localStorage` yalnız `store.get/store.set` ile kullanılır (`web/app.js:17`). Anahtarlar: `hl_files_view`, `hl_files_sort`, `hl_files_hidden`.
- Mevcut davranış bozulmaz:
  - Taşı/Kopyala ve pano çubuğu dokunmatik için kalır.
  - Arama çalışır.
  - Disk kutuları ve "Disk ekle" kalır.
  - `window.loadFiles` ve `PAGES.files` bağları kalır.
- Belge düzeyindeki mevcut sürükleme dinleyicileri (`web/app.js:428-440` `#svcGrid`, `web/card_order.js`) etkilenmemeli. Yeni dinleyiciler yalnız `#v-files` içinde çalışır.
- Testler: `python -m unittest discover -s tests` Windows'ta yeşil kalır. aiohttp testleri Windows'ta atlanır (`os.name == "nt"`). Bunları WSL'de çalıştır (Görev 7).

## Review Focus
- `rel` ile yol aşma: `../`, `/etc`, `a\..\b`, `a//b`, NUL ve 32'den fazla düzey reddedilir. Klasörler `safe()` ile oluşturulur.
- `api_batch` `on_conflict=fail` iken **hiçbir dosyaya dokunmadan** 409 döner.
- Klasörün üzerine asla yazılmaz.
- Klasör kendi içine ya da alt klasörüne bırakılamaz. Kök disk sürüklenemez.
- İç sürükleme ile işletim sisteminden gelen bırakma karışmaz:
  - İç sürüklemede yükleme başlamaz.
  - Dışarıdan bırakmada taşıma başlamaz.
- Sıralama ve süzme seçimi bozmaz: gizlenen öğe seçimden düşer.
- Yükleme İptal'i süren XHR'ı keser ve kuyruğu boşaltır. Yarım `.part` dosyası sunucuda kalabilir; bu mevcut davranıştır, not et.
- EN sözlükte eksik metin yok.

---

### Task 1: Sunucu yardımcıları (saf, Windows'ta test edilir)

**Files:** Modify `server/files_ext.py`; Create `tests/test_files_dnd.py`

**Interfaces:**
```python
def clean_relpath(rel: str) -> str | None
    # "" -> ""
    # "a/b" -> "a/b"; "a/b/" -> "a/b"; "/" sonekleri kırpılır
    # None döner: "..", ".", boş parça ("a//b"), "\\", NUL, baştaki "/", >32 parça, parça >255 bayt

def unique_name(directory: Path, name: str) -> str
    # yoksa name
    # varsa "ad (1).uzantı", "ad (2).uzantı", ...
    # ".tar.gz" tek uzantı; ".bashrc" gibi nokta ile başlayan ad uzantısız sayılır -> ".bashrc (1)"
```

- [x] `tests/test_files_dnd.py` (Windows'ta da çalışır, aiohttp istemez): `clean_relpath` için geçerli ve geçersiz örnekler; `unique_name` için geçici klasörde `a.txt`, `a (1).txt`, `x.tar.gz`, `.env`, klasör adı. Çalıştır: `python -m unittest tests.test_files_dnd` → FAIL.
- [x] İki fonksiyonu `files_ext.py` modül düzeyine ekle. Testi çalıştır → PASS.

### Task 2: Sunucu uçları — yükleme `rel`/`on_conflict`, toplu işlemde önden denetim

**Files:** Modify `server/app.py` (`api_upload`), `server/files_ext.py` (`api_batch` move/copy); Modify `tests/test_files_dnd.py` (aiohttp sınıfı, `@unittest.skipIf(os.name == "nt" or aiohttp is None, ...)`; kalıp için `tests/test_files_depot.py` ve `tests/test_card_order.py`'ye bak)

**Interfaces:**
- `POST /api/files/upload?path=<hedef>&rel=<alt/klasor>&on_conflict=overwrite|skip|rename`
  - `rel` `clean_relpath` ile temizlenir. `None` ise 400 döner.
  - Hedef `d / rel` klasörleri `safe(ROOTS.rel(...), parent_only=True)` denetimiyle `mkdir(parents=True, exist_ok=True)` yapılır. Yol üzerinde aynı adlı **dosya** varsa 409 döner.
  - `on_conflict` yoksa `overwrite` (eski davranış).
  - `skip`: atlanan dosyanın gövdesi okunup atılır.
  - `rename`: `unique_name` kullanılır.
  - Hedefte aynı adlı **klasör** varsa dosya her durumda atlanır.
  - Yanıt: `{"ok": true, "saved": [ad], "skipped": [ad]}`.
- `POST /api/files/batch {"op":"move"|"copy","paths":[...],"dest_dir":"...","on_conflict":"fail"|"skip"|"rename"|"overwrite"}`
  - `len(paths) > 200`: 400 ve `"En fazla 200 öğe."`
  - **1. geçiş, denetim:** her yol için `safe`, var mı, kök mü, kendi içine mi. Çakışan adlar toplanır.
  - `fail` (varsayılan) ve çakışma varsa: 409 ve `{"error": "Hedefte aynı adlı öğeler var.", "conflicts": [adlar]}`. **Hiçbir değişiklik yapılmaz.**
  - Kendi içine taşıma: 400, hiçbir değişiklik yapılmaz.
  - **2. geçiş, işlem:**
    - `skip`: çakışanları atla.
    - `rename`: `unique_name`.
    - `overwrite`: yalnız ikisi de dosyaysa önce hedef silinir, sonra işlem yapılır. Biri klasörse atla ve `skipped`'a ekle.
    - Kaynakla hedef aynı yolsa sessizce atlanır (bugünkü gibi).
  - Yanıt: `{"ok": true, "count": n, "skipped": [adlar]}`.
  - `delete` ve `extract` dalları değişmez.

- [x] aiohttp testlerini yaz. Kapsanacaklar:
  - `rel` ile iç içe yükleme
  - `rel="../x"` → 400
  - `skip` ve `rename` davranışı
  - `fail` → 409 iken kaynak dosyalar yerinde
  - `rename` ile kopya
  - klasörün üzerine yazılmaz
  - 201 öğe → 400
  - kendi içine taşıma → 400

  Windows'ta atlanır.
- [x] Uygula. `python -m unittest discover -s tests` Windows'ta yeşil kalmalı. WSL çalıştırması Görev 7'de.

### Task 3: Görünüm modları, sıralama, süzme

**Files:** Modify `web/files_ui.js`, `web/index.html` (yalnız gerekirse `#fDrop` tablosunun başlığı), `web/style.css`

**Interfaces** (`files_ui.js` IIFE içinde):
```js
const VIEW = {
  mode: "list" | "compact" | "grid",
  key: "name" | "size" | "mtime" | "type",
  dir: "asc" | "desc",
  type: "all" | "dir" | "img" | "vid" | "aud" | "doc" | "arch",
  hidden: false,
};
// store'dan yüklenir; saveView() yazar
function typeOf(it)        // "dir"|"img"|"vid"|"aud"|"doc"|"arch"|"other"
                           // doc = TEXT_EXT ∪ pdf ∪ doc/docx/xls/xlsx/ppt/pptx/odt/ods
function visibleItems(items, isSearch)
                           // hidden ve type süzgeci, ardından sıralama
                           // klasörler her zaman önde; ad sıralaması doğal (numeric, sensitivity base)
                           // tür sıralaması uzantıya göre, eşitlikte ada göre
function render(isSearch)  // tek giriş noktası
                           // renderRows yerine geçer; seçimden görünmeyenleri düşer
                           // VIEW.mode'a göre renderTable(items, compact) ya da renderGrid(items)
```
- Araç çubuğu `#fExtraBar` içinde, arama kutusunun yanında:
  - görünüm düğme grubu (Liste / Sıkı / Izgara; `aria-pressed`)
  - sıralama `<select>` (Ad, Boyut, Değişme, Tür) ile yön düğmesi (↑/↓)
  - tür süzgeci `<select>`
  - "Gizli dosyalar" onay kutusu
- Tablo başlıkları (Ad, Boyut, Değişme) tıklanabilir. Aynı başlığa tekrar tıklamak yönü çevirir. `aria-sort` güncellenir, oklar başlıkta görünür.
- **Izgara:** `div#fGrid.f-grid` `#fDrop` içinde, tablo yerine gösterilir (tablo `hidden`). Kutucukta onay kutusu, simge ya da resim (`IMG_EXT` ve `size <= 8 MB` ise `img[loading=lazy][src=/api/files/view?path=...]`, `alt=""`), ad (`ell`, `title`=ad) ve boyut bulunur.
- **Sıkı liste:** tablo `.compact` sınıfıyla dar satırlar. İşlem düğmeleri yerine "⋯" düğmesi (Görev 4'te bağlanır; bu görevde yer tutucu olarak `itemActions` ilk 3 işlem olabilir).
- Arama sonuçları da `visibleItems` ile sıralanır ve süzülür.
- Mobil (`max-width: 640px`): ızgara `minmax(120px,1fr)`, araç çubuğu sarar.

- [x] Uygula. Tarayıcı denemesi Görev 7'de.

### Task 4: Aralık seçimi, klavye, sağ tık ve "⋯" menüsü

**Files:** Modify `web/files_ui.js`, `web/style.css`

**Interfaces:**
```js
function itemActions(it) -> [{ label, run: () => void, danger?: bool }]
    // Aç, İndir, Önizle, Düzenle, Arşivi aç, Paylaş, Adını değiştir, Taşı, Kopyala, Sil (koşullu)
    // liste düğmeleri de bundan üretilir (tek kaynak)
function openMenu(x, y, it)   // div.f-menu[role=menu], position:fixed
    // dışarı tık / Esc / kaydırma kapatır; ok tuşlarıyla gezilir
    // menü öğeleri button[role=menuitem]; ekran kenarına taşmaz
let lastClicked = null        // _full; Shift aralığı için
```
- Satır ya da kutucuk tıklaması (ad, onay kutusu ve düğmeler dışı):
  - Ctrl/Cmd: seçimi çevirir.
  - Shift: `lastClicked` ile bu öğe arasındaki görünür öğeleri seçer.
  - Düz tıklama: yalnız bunu seçer.
  - Seçili satır ya da kutucuk `.sel` sınıfı alır.
- `contextmenu` (satır ya da kutucuk): `preventDefault`, öğe seçili değilse yalnız onu seç, `openMenu`. Seçim birden fazlaysa menüde toplu işlemler: Zip indir, Taşı, Kopyala, Sil.
- `document` `keydown` dinleyicisi. Yalnız şu koşullarda çalışır: `#v-files` görünür, `#dlg` açık değil, odak `input/textarea/select/[contenteditable]` değil. Kısayollar spec D bölümündeki gibi. Delete toplu silmeyi çağırır (mevcut `batchDelete`, onaylı).
- Mevcut "Tümünü seç" başlık onay kutusu görünür öğelerle çalışır.

- [x] Uygula.

### Task 5: Sürükle-bırak, yükleme kuyruğu, çakışma penceresi

**Files:** Modify `web/files_ui.js`, `web/app.js` (yalnız 854-867 arasındaki `upload` ve `#fDrop` dinleyicilerini **kaldır**, `#fUpload` bağını kaldır), `web/index.html` (Yükle'nin yanına "Klasör yükle": `<label class="btn ghost small">Klasör yükle<input id="fUploadDir" type="file" webkitdirectory multiple hidden></label>`), `web/style.css`

**Interfaces:**
```js
const DND_TYPE = "application/x-nextloom-paths";
async function askConflict(names, { files }) -> "overwrite" | "skip" | "rename" | null
    // modal: ilk 6 ad listelenir (+N daha)
    // "Üzerine yaz" (danger), "Atla", "İkisini de tut", "Vazgeç"
async function transfer(op, paths, destDir)
    // POST /api/files/batch on_conflict=fail
    // 409 + conflicts -> askConflict -> aynı isteği seçilen on_conflict ile yinele
    // sonuç toast'u (skipped varsa sayısı); loadFilesUpgraded(curPath)
function uploadEntries(entries, destDir)
    // entries: [{ file: File, rel: "alt/klasor" | "" }]
    // tek tek XHR: /api/files/upload?path=destDir&rel=...&on_conflict=...
async function entriesFromDataTransfer(dt) -> [{file, rel}]
    // dt.items[i].webkitGetAsEntry(); klasörde readEntries boş dönene kadar döngü
    // webkitGetAsEntry yoksa dt.files'a düşer
```
- **İç sürükleme:**
  - Kök olmayan satır ya da kutucuğa `draggable=true`.
  - `dragstart`: yollar (seçiliyse tüm seçim) `JSON.stringify` ile `DND_TYPE`'a yazılır, `text/plain` olarak adlar. `effectAllowed="copyMove"`. Birden fazlaysa küçük bir "N öğe" sürükleme görüntüsü (`setDragImage`, ekran dışı bir öğe).
- **Hedefler:**
  - klasör satırı ya da kutucuğu (`data-path`)
  - `#crumbs a` (her bağlantıya `data-path`; kök bağlantı `""`)
  - `.f-disk` düğmeleri (`data-path` = disk adı, ana bölüm `""`)
- `dragover`:
  - `types` içinde `DND_TYPE` ya da `"Files"` yoksa hiçbir şey yapılmaz.
  - İç sürüklemede geçersiz hedefte (kendisi, kendi altı, öğelerin zaten bulunduğu klasör) `preventDefault` **çağrılmaz**, böylece bırakılamaz.
  - Geçerli hedefte `dropEffect` Ctrl'e göre `copy` ya da `move` olur; hedef `.drop-ok` sınıfını alır.
  - Kaynak yolları `dragover`'da okunamaz. Bu yüzden `dragstart`'ta modül değişkeni `dragPaths`'e de yazılır, `dragend`'de temizlenir.
- `drop`:
  - İç sürüklemede `transfer(e.ctrlKey ? "copy" : "move", dragPaths, hedef)`.
  - `"Files"` ise `entriesFromDataTransfer`, sonra `uploadEntries(..., hedef ya da curPath)`.
- `#fDrop` alanına (boş yer) dışarıdan bırakma bulunulan klasöre yükler. İç sürüklemede `#fDrop` hedef değildir.
- **Kuyruk paneli** `#fQueue` (`#fProg` yerine; `#fProg` boş kalabilir):
  - satır başına ad ve `<progress>`
  - toplam "x / y dosya"
  - İptal düğmesi: `xhr.abort()`, bekleyenler düşer
  - bitince 4 sn sonra gizlenir; hata satırları kalır
- **Yükleme öncesi çakışma:**
  - Hedef `curPath` ise `curItems` adlarına, değilse `GET /api/files?path=hedef` adlarına bakılır. Yalnız en üst düzey adlar karşılaştırılır.
  - Çakışma varsa bir kez `askConflict` sorulur. Seçim tüm kuyruk için `on_conflict` olur; çakışma yoksa `rename`. `Vazgeç` ise yüklenmez.
- `#fUpload` ve `#fUploadDir` `change` olayı `uploadEntries` çağırır. Klasör girişinde `rel` = `webkitRelativePath`'in son parça hariç kısmı.

- [x] `web/app.js`'teki eski `upload`, `#fUpload` ve `#fDrop` bağlarını kaldır. `fOp`, `fRename`, `fDelete` ve `#fMkdir` kalır.
- [x] Uygula.

### Task 6: Metinler, yardım, son biçim

**Files:** Modify `web/i18n5.js`, `web/help8.js` (208. satırdaki Dosya Yöneticisi maddesi), `web/help_en.js` (karşılığı varsa), `web/style.css`

- [x] Görev 3-5'te eklenen her Türkçe metin için EN karşılığı ekle. `grep` ile `files_ui.js`'teki `"..."` metinlerini `EN` anahtarlarıyla karşılaştıran küçük bir denetimi `tests/test_files_dnd.py`'ye ekle. Windows'ta çalışır: `h(` çağrılarındaki düz metin argümanlarını ve `toast("...")` metinlerini regex ile topla, `i18n*.js`'teki anahtarlarda olmayanları listele, boş olmalı. Değişkenli metinleri hariç tut.
- [x] Yardım metnine sürükle-bırak, Ctrl ile kopyalama, görünüm/sıralama, kısayollar ve klasör yükleme maddelerini ekle.
- [x] Koyu ve açık temada `.drop-ok`, `.sel`, `.f-menu`, `.f-grid` ve `#fQueue` okunur olmalı. `prefers-reduced-motion` saygı görür.

### Task 7: Doğrulama (orkestratör yapar; uygulayıcı yalnız 1. adımı)

- [x] `python -m unittest discover -s tests` (Windows) yeşil.
- [x] WSL (Ubuntu-24.04) için karalama klasöründe venv kurulur: `python3 -m venv <scratch>/venv && <scratch>/venv/bin/pip install aiohttp`. Sonra `python -m unittest tests.test_files_dnd tests.test_files_depot` yeşil olmalı.
- [x] WSL'de sunucu `HLP_FILES=<scratch>/files HLP_DATA=<scratch>/data HLP_DRYRUN=1 HLP_PORT=8765` ile başlatılır. Yerleşik tarayıcıda şunlar denenir:
  - görünüm, sıralama ve süzme
  - Shift/Ctrl seçimi
  - kısayollar
  - sağ tık menüsü
  - satırı klasöre sürükleme (taşı / Ctrl ile kopyala)
  - crumbs'a sürükleme
  - kendi içine bırakmanın reddi
  - yükleme kuyruğu ve çakışma penceresi

  Dışarıdan dosya bırakma otomasyonla denenemezse kullanıcıya bırakılır.

Not (2026-12-05): aiohttp venv yerine apt ile kuruldu (python3-aiohttp 3.9.1); tüm testler WSL'de çalıştırıldı. test_backup_api'deki 3 hata değişiklik öncesi HEAD'de de var. Tarayıcıda gerçek klasör bırakma, 'Klasör yükle', dokunmatik, Ctrl ile sürükleme, crumbs/disk kutusuna bırakma denenmedi; klavye ve sağ tık yalnız sahte sunucuda denendi.
