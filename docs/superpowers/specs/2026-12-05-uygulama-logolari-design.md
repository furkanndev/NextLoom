# Uygulama logoları — kısa tasarım

**Amaç:** Servisler ve Uygulamalar sayfalarında elle çizilmiş çizgi simge yerine uygulamaların tanınan gerçek logoları görünsün.

**Hedef dışı:** menü simgeleri, VERSION artışı, sunucuya dağıtım. Logosu olmayan uygulamalar için yeni simge çizilmez.

**Yaklaşımlar**
1. Logoları `web/logos/` altında dosya olarak tutmak — çevrimdışı çalışır, dış istek yok, depo biraz büyür. **Seçilen.**
2. Çalışırken CDN'den çekmek — bağlantı yoksa logo yok, dış istek; ayrıca panelin CSP'si (`img-src 'self'`) engeller.
3. Çizgi simgeleri yeniden çizmek — marka sorunu yok ama tanınırlık düşük.

**Karar**
- Kaynak: homarr-labs/dashboard-icons (Apache-2.0), tek bir commit'e sabitlenir; atıf `web/logos/` içinde.
- Dosya adı panelin simge anahtarıdır (`svcKey`). SVG yoksa PNG. Yalnızca aynı ürünün logosu alınır.
- Logosu olmayanlar (chartfools, stashnode, vault-sync, genel veritabanı) çizgi simgede kalır.
- Yalnızca `svcTile` değişir; logo kutusu iki temada da açık nötr zeminlidir.
- İndirilen SVG'lerde betik, olay özniteliği, `foreignObject` ve dış bağlantı bulunamaz (testle denetlenir).
