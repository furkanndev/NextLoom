# Servis kaldırma / sıfırlama, Samba kartı ve sessiz parola hatası

## Amaç
Kod bilmeyen kullanıcı bir servisi panelden kaldırabilsin, geri kurabilsin, ilk haline döndürebilsin; Samba ayarını Samba kartında bulsun;
yanlış ya da boş panel parolasında ne olduğunu görsün.

## Yaklaşımlar
1. Yalnızca "durdur ve gizle": basit, ama sıfırlama sağlamaz. Elendi.
2. Konteyneri kaldır + veri klasörünü taşı (seçildi): geri alınabilir, hiçbir şey kalıcı silinmez.
3. Veriyi tar'layıp sil: yer açar, ama geri dönüşü kod bilmeyen için zor ve hata riski yüksek. Elendi.

## Kurallar
- Neyin taşınacağı compose'dan **türetilmez**; sabit tablo (`services/` altındaki doğrudan klasörler). Tabloda olmayan servise (caddy, `hlapp-*`,
  tanınmayan konteyner) düğme çıkmaz. `downloads`, `/depo`, `apps`, `sources`, `caddy` hiçbir komuta girmez.
- Veri **silinmez**: `~/nextloom/old/<servis>-<tarih>/` altına `sudo mv`; yerine aynı sahip/izinle boş klasör.
- Kaldır: konteyner `rm` edilir, compose bilgisi `config/removed.json`'a yazılır; "Geri kur" aynı bilgiyle ayağa kaldırır.
  Caddyfile ve güvenlik duvarına dokunulmaz. "Verileri de kaldır" seçilirse veri de `old/`a taşınır.
- Sıfırla: durdur, veriyi taşı, yeniden oluştur (uygulamanın kendi ilk açılışı).
  - Vaultwarden: yok (yeni kayıt kapalı olduğundan sıfırlanan kasaya kimse giremez).
  - Samba: yok (kendi verisi yok; ayarı Samba penceresinden).
  - AdGuard: ilk kurulum ekranı panelden erişilemeyen 3000 portunda; panel yeni kullanıcı adı/parola ister ve kurulumu kendisi tamamlar.
- Her işlem panel parolası ister.
- Kaldırılmış servis geri gelmemeli: compose "tümünü uygula", Samba ayarı/parolası kaydı ve yedekten geri yükleme onu atlar.

## Samba kartı
Ayarlar'daki kart kalkar. Samba servis kartında "Samba ayarları" penceresi: kullanıcı adı, Depo paylaşımı, isteğe bağlı yeni parola, panel parolası.

## Sessiz parola hatası
Neden: sunucu yanlış parolaya da 401 döner, `api()` her 401'i "oturum düştü" sayar. Yalnızca `{"error":"auth"}` oturum düşmesidir.
Parola pencereleri boş alanı kabul etmez ve nedenini yazar. Uzak Ekran sihirbazı parolayı ayrı onay penceresinde sorar.

## Yapılmayacaklar
`old/` klasöründen panel içi geri yükleme ve temizleme; katalog uygulamaları (Uygulamalar sayfasında zaten "Kaldır" var).
