# Kataloğa 8 uygulama ve katalog düzeltmeleri (kısa tasarım)

## Amaç
Kullanıcı kataloğa yararlı ve güvenilir uygulamalar eklenmesini istedi. İncelemede iki eski kaynak ve kurulumda eksik denetim bulundu.

## Kapsam
- Yeni: BentoPDF, Trilium, Vikunja, linkding, LubeLogger, ConvertX, PrivateBin, Radicale.
- Ölçüt: açık kaynak, arşivlenmemiş, son iki ayda güncel, amd64 + arm64 imajı, gerçek Docker ile kurulup açılmış.
- Filebrowser (1 Eylül 2026'da arşivlendi): yeni kuruluma kapalı, kurulu olan uyarıyla çalışır.
- Homebox: imaj `ghcr.io/sysadminsmedia/homebox`; var olan kurulumların compose dosyasına dokunulmaz.
- Kurulum "Hazır" demeden önce uygulamanın HTTP yanıtını bekler; yanıt yoksa ya da güvenlik duvarı kuralı eklenemezse söyler.
- Boş disk Uygulamalar sayfasında yazar, azsa kurulum penceresi uyarır.

## Hedef dışı
Home Assistant (ağ ve ters vekil ayarı ister), Nextcloud, GitHub Actions, commit/push, canlı sunucuya kurulum.

## Yaklaşımlar
1. Her uygulama için Paperless gibi özel compose şablonu: en esnek, ama sekiz kat tekrar.
2. **Katalog kaydına bildirimsel alanlar (seçilen):** `secrets`, `user`, `dirs`, `files`, `login`; tek üretici kod, kayıt başına birkaç satır.

## Kurallar
- Gizli değerler sunucuda üretilir, `apps/<id>/.env` içinde 0600 durur, yeniden kurulumda değişmez, compose dosyasına yazılmaz.
- Hesabı panelin ürettiği uygulamalarda (linkding, Radicale) karttaki "İlk giriş bilgisi" düğmesi panel parolasıyla gösterir; denetim kaydına parola yazılmaz.
- Yanıt vermeyen uygulama yine de kurulu sayılır ki loglarına bakılabilsin ve kaldırılabilsin.
