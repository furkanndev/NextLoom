# Sihirbaz: "Projelerim" adımı (kısa tasarım)

## Amaç
ChartFools ve StashNode kaynaktan derlenir; kaynakları kurulum paketinde yoktur, bu yüzden boş bir sunucuda "Kur" hata verir.
Kullanıcı, projesinin ana klasörünü göstererek kendi uygulamalarını yeni sunucuya göndermek istiyor (ileride başka projeler de).

## Hedefler / hedef dışı
- Hedef: klasör seç, son commit'i SSH ile gönder, panelde "Kur" de.
- Hedef dışı: kurulu uygulamayı güncellemek (`deploy.ps1` ya da paneldeki "Yeni sürüm yükle"), Dockerfile üretmek, kurulumu sihirbazdan yapmak.
- Karşı hedef: özel kodun pakete, GitHub'a ya da başka bir servise gitmesi; kurulu uygulamanın verisine dokunmak.

## Yaklaşımlar
1. Kaynağı kurulum paketine gömmek: paket paylaşılınca kod da gider. Kullanıcı reddetti.
2. Sihirbaz gönderip kurulumu da yapsın: port, HTTPS ve geri alma panelde hazır; ikinci kez yazılırdı.
3. **Sihirbaz gönderir, panel kurar (seçilen).** Son tıklama panelde kalır.

## Kurallar
- Adım, Servisler ile Güvenlik arasındadır ve atlanabilir. Klasör listesi bilgisayarda (`wizard.json`) kalır; "Baştan başla" onu silmez.
- Klasör bir git deposunda olmalı, en az bir commit'i ve commit edilmiş bir `Dockerfile`'ı bulunmalı. Aynı adlı ikinci klasör eklenmez.
- Yalnızca son commit gider (`git archive HEAD`). Commit edilmemiş değişiklik varsa sayısı yazılır.
- Port son aşamadaki EXPOSE'dan okunur; yoksa sorulur. En fazla 500 MB.
- Sunucuda `incoming.py receive`: ad ChartFools ya da StashNode ise kaynak `services/sources/<id>` altına açılır ve katalogdaki "Kur" çalışır
  (önceki kaynak `.onceki` olur). Başka adlar `~/nextloom/inbox/<id>.zip` + `.json` olarak bekler.
- Kurulu uygulama ya da katalogdaki başka bir uygulamanın adı reddedilir.
- Uygulamalar > Özel uygulamalar'da "Gönderilen projeler" görünür: Kur (panel parolası, mevcut proje kurma işi) ve Sil. Kurulum başarısızsa gönderilen dosya kalır.
- Kalıcı veri `/data` altında olmalı; adım bunu yazar.
