# Servis portunu degistirme

**Amac:** Kullanici, bir servisin tarayicidaki adres portunu (or. 18203) panelden degistirebilsin: akilda kalan adres, yeniden
kurulumda eski portu geri verebilme.

**Kapsam:** Caddy arkasindaki web adresleri: temel servisler (AdGuard sayfasi, Jellyfin, qBittorrent, Syncthing, Vaultwarden,
Uptime Kuma, Portainer, Open WebUI), katalog uygulamalari, kendi projeleri.
**Kapsam disi:** Samba (445), DNS (53), panelin kendisi (18000), Stremio (Caddy arkasinda degil), aktarim portlari, ic portlar.

## Yaklasimlar
1. **Yalniz dis port (secildi, kullanici onayi 2026-12-25):** Caddy blogunun basligi degisir; konteyner ve veri yerinde kalir.
2. Compose'daki ic portlar da degissin: her uygulamanin kendi ayarina dokunur, kirilma riski yuksek, kullaniciya faydasi yok.

## Kararlar
- Tek dogru kaynak Caddyfile: gecerli port, `reverse_proxy 127.0.0.1:<ic port>` blogunun basligindan okunur. Ayri ayar dosyasi yok;
  Caddyfile zaten yedekte. Katalog ve proje kayitlarindaki `pubport` da guncellenir.
- Gecerli aralik 1024-32767 (ustu, sistemin giden baglantilara verdigi aralik; Caddy acilamayabilir). Tarayicilarin engelledigi
  portlar, dinlenen portlar, durmus servislerin ve Stremio'nun portlari reddedilir.
- Is arka planda calisir (Caddy yeniden baslarken panel baglantisi kopar): duvar kurali -> gerekirse uygulamanin kendi adresi
  (compose icindeki `https://<ip>:<port>`: Paperless, Vikunja, linkding) -> Caddy -> yeni adresten yanit denetimi -> kayit -> eski kural silinir.
  Hata olursa hepsi eski haline doner.
- Is surerken Caddyfile'a yazan diger islemler (uygulama kur/kaldir, alan adi) 409 alir; onlar surerken port degistirilemez.
- Ayni adrese bakan izlemeler (Calisma Durumu) yeni porta cevrilir.
- Yardim metinlerindeki temel servis portlari gercek porttan gelir (`{port:jellyfin|18096}`).
- Eski yer imleri ve istemcilerdeki kayitli adresler kendiliginden degismez; pencerede soylenir.
