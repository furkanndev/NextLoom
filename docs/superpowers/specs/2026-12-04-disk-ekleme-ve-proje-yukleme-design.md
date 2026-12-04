# Dosyalar'a disk ekleme ve zip ile kendi projeni kurma

Onay: 2026-12-04, kullanici ("Evet, ikisini yap").

## Neden
- `/depo` kendiliginden gorunuyor; baska yere bagli bir diski komut bilmeyen kullanici ekleyemiyor.
- Kendi projesini kurmak bugun compose dosyasi yazmayi gerektiriyor.

## 1. Disk ekleme (Dosyalar sayfasi)
- "+ Disk/klasor ekle": yalnizca sunucuda bagli diskler listelenir; yol yazilmaz. Sistem baglama noktalari listelenmez.
- Eklenen disk Dosyalar'in en ustunde verilen adla gorunur. "Kaldir" yalnizca gorunumden cikarir.
- Disk takili degilse klasor gorunmez. Kayit: `config/folders.json` (yedege girer).
- Bicimlendirme/baglama kapsam disi.

## 2. Zip ile proje (Uygulamalar sayfasi)
- "+ Projemi ekle": zip + ad (+ gerekirse port). Panel `services/sources/custom-<id>` altina acar, derler,
  `127.0.0.1` portuna baglar, Caddy HTTPS ve ev agi kurali ekler.
- Projede `Dockerfile` zorunlu; port `EXPOSE` satirindan okunur. Kalici veri `/data`.
- "Yeni surum yukle": derleme ya da calisma basarisizsa eski surum calismaya devam eder.
- Kaynak ve veri yedege girer; kaldirma mevcut ozel uygulama kaldirmasidir ("verileri sil" kaynagi da siler).
- Ekleme, guncelleme, kaldirma panel parolasi ister.

## Secilmeyen yollar
- `deploy.ps1` betigi: her projeye betik ve terminal gerekir.
- Git adresi (Gitea): git ogrenmeyi gerektirir.
