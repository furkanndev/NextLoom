# Panelden disk bağlama + Samba paylaşımı — uygulama planı

> Yürütme: aynı oturumda, görev görev, TDD. Commit yalnız kullanıcı isterse.

**Spec:** `docs/superpowers/specs/2026-12-05-disk-baglama-ve-samba-paylasimi-design.md`
**Dal:** `feat/disk-baglama`

## Sabitler
- Bağlama kökü `/mnt/nextloom/<Ad>` (root, 755). Ad: `[A-Za-z0-9_-]{1,30}`.
- Samba: compose'a `- /mnt/nextloom:/disks:rslave`; `smb.conf` bölümü `path = /disks/<Ad>`.
- fstab: `UUID=… /mnt/nextloom/<Ad> <tür> nofail,x-systemd.device-timeout=10,nosuid,nodev[,uid,gid,umask] 0 0`
- Türler: ext4, ntfs (ntfs-3g), exfat, vfat. UID/GID panelin gerçek kimliği.

## Görevler
1. `server/disks.py` + `tests/test_disks.py`: `candidates(lsblk_json, fstab_text)`, `name_error(name, taken)`,
   `fstab_line(uuid, name, fstype, uid, gid)`, `fstab_add(text, line)`, `fstab_remove(text, name)`.
2. `server/sambacfg.py` + testler: `disk_shares(conf) -> list[str]`, `set_disk_share(compose, conf, name, on)`;
   `apply()` ek paylaşımları korur.
3. `server/diskapi.py` + `tests/test_disk_api.py`: `GET/POST /api/disks` (`attach|detach|share|remount`), parola,
   tek kilit (Samba kilidiyle ortak), hata halinde fstab ve Samba geri alınır; `/api/files/folders` "remove"
   panelin bağladığı diski reddeder; `/api/settings/samba` yanıtına `disks`.
4. `web/`: Disk ekle penceresi, Samba pencerelerinde yeni paylaşımlar, yardım maddesi, TR/EN.
5. Atılabilir WSL kopyasında loop diskle uçtan uca; sunucuda yalnız salt okunur uçlar.

## Review Focus
- Aynı UUID zaten fstab'da / sistem diski / `/depo` aday görünmemeli.
- Ayırırken disk kullanımda: fstab ve liste korunmalı, kullanıcı sebebi görmeli.
- fstab denetimi ya da bağlama başarısız: `/etc/fstab` eski halinde kalmalı.
- Samba kaldırılmışken bağlama çalışmalı, paylaşım 409 vermeli.
- Yedekten gelen ama bu makinede fstab'ı olmayan kayıt "Ayır" ile temizlenebilmeli.
