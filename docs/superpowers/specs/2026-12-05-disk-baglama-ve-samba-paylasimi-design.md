# Panelden disk bağlama ve Samba paylaşımı — tasarım

Tarih: 2026-12-05 · Durum: onaylandı

## Amaç

Kullanıcı sunucuya bir disk taktığında, terminal kullanmadan panelden bağlayabilsin ve isterse
Windows/telefondan Samba ile ulaşabilsin. Sunucu masaüstü oturumu olmadan çalıştığı için takılan
disk kendiliğinden bağlanmıyor.

## Yaklaşımlar

1. Yalnız zaten bağlı disklere "Samba'da paylaş" kutusu: küçük iş, ama bağlamak yine terminalden.
2. **Panelden bağlama + isteğe bağlı paylaşım (seçildi):** terminal gerekmez; `/etc/fstab` yazmayı gerektirir.
3. Takılan her diski otomatik paylaşma: geçici bir USB bellek de sormadan ağa açılır; elendi.

## Kullanıcının göreceği

Yer: **Dosyalar → "Disk ekle"** penceresi (bugünkü pencere genişler).

```
Eklenenler
  Depo            otomatik
  Filmler         bağlı     [x] Samba'da paylaş    [Ayır]
  Yedek           takılı değil                     [Ayır]

Takılı ama bağlı olmayan diskler
  WD Elements 1 TB · NTFS      Ad: [______]  [ ] Samba'da paylaş   [Bağla]
  Biçimlendirilmemiş 500 GB    bağlanamaz (panel biçimlendirmez)

Bağlı diskler (başka yoldan bağlanmış)      → bugünkü "Ekle"
```

- Her işlem panel parolası ister.
- Paylaşım değişince Samba yeniden oluşturulur; açık bağlantıların kopacağı önceden yazılır.
- Paylaşılan disk `\\sunucu\Ad` adresiyle açılır; Samba kullanıcı adı ve parolası aynıdır.
- "Windows'a bağla" ve "Samba ayarları" pencereleri yeni paylaşımların adres ve komutlarını da gösterir.

## Nasıl çalışır

**Hangi diskler listelenir:** `lsblk` çıktısındaki, dosya sistemi olan, bağlı olmayan bölümler.
Sistem diskinin bölümleri, takas alanı ve şifreli bölümler (BitLocker, LUKS) listelenmez/bağlanmaz.
Desteklenen: ext4, NTFS, exFAT, FAT32.

**Bağlama:**
1. Bağlama klasörü `/mnt/nextloom/<Ad>`; sahibi root, 755 (aşağıdaki korumaya bakın).
2. `/etc/fstab` yedeklenir (`/etc/fstab.nextloom-<zaman>`), `UUID=...` ile bir satır eklenir:
   `nofail,x-systemd.device-timeout=10` — disk takılı değilken sunucu yine açılır.
3. NTFS/exFAT/FAT için `uid=1000,gid=1000` (panel ve Samba bu kullanıcıyla yazar).
4. Yeni fstab önce geçici dosyada `findmnt --verify` ile denetlenir; `mount` başarısızsa eskisi geri yüklenir.
   Yabancı disklere `nosuid,nodev` verilir.
5. ext4 disk için "Yazılabilir yap" kutusu vardır; işaretlenirse **yalnız en üst
   klasörün** sahipliği değiştirilir (içindekilere dokunulmaz). İşaretlenmezse izinler olduğu gibi kalır.
6. Disk, bugünkü `config/folders.json` listesine eklenir; Dosyalar sayfasında görünür.

**Paylaşım:** compose'daki samba servisine bir kez `/mnt/nextloom:/disks:rslave` satırı, her disk için
`smb.conf`'a `[<Ad>]` bölümü eklenir (onaydan sonra değişti: sunucuda sanal diskle denendi; çalışan
konteyner sonradan bağlanan/ayrılan diski görüyor) (Depo paylaşımıyla aynı yöntem; Samba açılmazsa iki dosya da geri alınır).
Panelin bağladığı diskin adı hem klasör hem paylaşım adıdır: yalnız `A-Z a-z 0-9 - _`, 1–30 karakter
(boşluk ve Türkçe harf yok; fstab, compose ve ağ adresinde sorun çıkarmaması için).
`global`, `NextLoom-Downloads`, `Depo` ve mevcut adlar alınmıştır.

**Ayır:** önce paylaşım kaldırılır, sonra disk çözülür (`umount`), fstab satırı ve listedeki kayıt
silinir. Disk kullanımdaysa çözülmez, sebebi söylenir. Diskteki dosyalara dokunulmaz.

## Takılı olmayan disk koruması

Disk çıkarılınca geriye sistem diskindeki boş bağlama klasörü kalır. Klasör root'a ait ve yazmaya
kapalı olduğu için Samba ve panel oraya dosya yazamaz; dosyalar yanlışlıkla sistem diskine dolmaz.
Disk sonradan takılırsa **"Yeniden bağla"** düğmesi diski bağlar; Samba'yı yeniden başlatmak
gerekmez. (Otomatik bağlama bu sürümde yok.)

## Yapılmayacaklar

- Biçimlendirme, bölümleme, disk onarma.
- Takılan diski sormadan bağlama ya da paylaşma.
- Paylaşım başına ayrı kullanıcı/parola ya da salt okunur seçeneği.
- Panelin eklemediği fstab satırlarını değiştirme (`/depo` dahil).

## Kod yerleşimi (benim kararım)

- `server/disks.py` (yeni): `lsblk` çözümleme, fstab metin dönüşümü, ad denetimi — yalnız stdlib, test edilebilir.
- `server/sambacfg.py`: ek paylaşım ekleme/çıkarma/okuma.
- `server/app.py` (disk uçları), `web/` (pencere, Samba pencereleri, yardım maddesi, TR/EN).

## Doğrulama

- Metin dönüşümleri için birim testleri (Windows ve Linux).
- Bağlama/ayırma akışı atılabilir WSL kopyasında sanal disk (loop) ile denenir.
- Sunucuda boşta disk yok; gerçek USB diskle son denemeyi kullanıcı yapar.
- Yedekten başka makineye geri yüklemede fstab taşınmaz; paylaşım boş ve yazmaya kapalı görünür,
  disk panelden yeniden bağlanır.

## Uygulama notları (2026-12-05)

- `findmnt --verify` yalnız yeni satıra uygulanır: bütün dosya denetlenince takılı olmayan başka bir
  diskin satırı yeni bağlamayı engelliyordu (sanal diskle denemede görüldü).
- Sistem diskindeki diğer bölümler aday olarak hiç gösterilmez.
- Bilinen sınır: exFAT ve FAT32 genişletilmiş dosya özelliği tutmuyor; `smb.conf`'taki
  `vfs objects = fruit streams_xattr` nedeniyle bu disklere Mac/iPhone (ve akış bilgisi taşıyan
  Windows) kopyalamaları sorun çıkarabilir. SMB üzerinden denenmedi; ayar değiştirilmedi.

