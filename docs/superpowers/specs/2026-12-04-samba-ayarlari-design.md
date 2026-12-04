# Panelden Samba ayarları (kısa tasarım)

## Amaç
Samba'ya `homeuser` yerine istenen adla (`homeuser-server`) bağlanmak ve depo diskini (`/depo`) ağdan görmek.
Bu ayarlar sunucu yeniden kurulduğunda da elle dosya düzenlemeden yapılabilmeli.

## Yaklaşımlar
1. **Panele ayar eklemek (seçildi).** Kod gerekir; ayar kalıcı ve tekrar kullanılabilir.
2. Yalnızca sunucuda dosyaları düzenlemek. Hızlı, ama her seferinde elle yapılır.
3. Panelde serbest paylaşım yöneticisi (herhangi bir klasör). Yanlışlıkla sistem klasörü paylaşma riski ve gereğinden büyük iş; seçilmedi.

## Yapılacaklar
**Panel, Ayarlar sayfası, "Samba" bölümü** (parola alanının yanında):
- Kullanıcı adı alanı. Küçük harf, rakam, `-`, `_`; `root` olamaz. Samba parolası aynı kalır.
- "Depo diskini paylaş" kutusu. Açılınca `Depo` adlı, okuma-yazma bir paylaşım eklenir (yalnızca Samba kullanıcısı).
  Sunucuda `/depo` yoksa kutu görünmez.
- Kaydetmek panel parolasını ister. `docker-compose.yml` ve `smb.conf` güncellenir, Samba yeniden oluşturulur.
  Samba açılmazsa iki dosya eski haline döner ve hata gösterilir. İşlem etkinlik günlüğüne yazılır.

**Masaüstü uygulaması:** "Ağ sürücüsüne bağlan", Depo paylaşımı açıksa onu da ikinci bir harfle (`P:`, doluysa bağlamaz ve söyler) bağlar.

**Build numarası:** `VERSION` değişmez; her derleme `NextLoom-1.7.2-build<N>.exe` olarak numaralanır.

## Sunucuda bir kereye mahsus (kod değil)
- `/depo/tasima-oncesi-yedek-*.tar` dosyaları `~/nextloom/backups` altına taşınır (şifresiz yedek ağdan okunmasın).
- AdGuard kullanıcı adı `homeuser-adguard` yerine `homeuser-server` yapılır; parola aynı kalır.

## Yapılmayacaklar
- Gitea, qBittorrent ve diğer servislerin kullanıcı adları (Gitea'da depo adresleri değişir; qBittorrent kendi arayüzünden değişir).
- Birden fazla Samba kullanıcısı, serbest klasör paylaşımı, salt okunur seçeneği.

## Dikkat
- Depo paylaşımı fotoğraf klasörünü de (`/depo/photos`) yazılabilir yapar; ağ sürücüsünden silinen dosya geri gelmez.
- Ad değişince Windows'ta sürücünün yeniden bağlanması gerekir.

## Uygulayana bırakılan
Dosyaların nasıl düzenleneceği (sunucu tarafı yalnızca standart kütüphane), testler, arayüz metinleri (TR/EN) ve Yardım sayfası güncellemesi.
