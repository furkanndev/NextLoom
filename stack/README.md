# Ornek yigin: ASUS K55VD ev sunucusu

Bu klasor, panelin ilk gelistirildigi sunucunun Docker yigininin kaydidir (ornek/referans). Panelin kendisi bu klasore bagli degildir; herhangi bir sunucuya `deploy/install.sh` ile kurulur.

- `docker-compose.yml`: sunucudaki servisler (AdGuard, Jellyfin, Vaultwarden, Samba, Caddy...)
- `sunucu_kur.sh`: temiz bir Linux Mint'e Docker, SSH, RDP ve Cockpit kuran betik

---

Bu rehber ve yapılandırma, Asus K55VD (Ubuntu Linux) üzerinde headless (ekranı ve kapağı kapalı) olarak 7/24 çalışan bağımsız ev sunucusu servislerinin kurulumunu, ağ entegrasyonunu ve ana bilgisayarla (192.168.1.20) olan yönetim altyapısını içerir.

---

## 1. Ağ Yapılandırması ve Servis Portları

| Cihaz | IP Adresi | Rol |
| :--- | :--- | :--- |
| **Asus K55VD** | `192.168.1.10` | NextLoom Sunucu (Docker & Host Network) |
| **Ana Bilgisayar (DESKTOP-PC)** | `192.168.1.20` | İstemci (Windows 11) |

### Tüm Aktif Servisler ve Port Bilgileri:
1. **AdGuard Home (Ağ Güvenliği & Reklam Engelleyici):** `https://192.168.1.10:18080` (DNS: `53`, Caddy HTTPS Proxy)
2. **Stremio Streaming Server (Merkezi Medya Motoru):** `http://192.168.1.10:11470` (HTTPS: `12470`, WebUI: `https://192.168.1.10:8088`)
3. **Open WebUI (Kişisel Yapay Zeka - Ollama):** `https://192.168.1.10:18089` (Ollama: `11434`, Caddy HTTPS Proxy)
4. **qBittorrent Web (7/24 İndirme Merkezi):** `https://192.168.1.10:18085` (Kullanıcı: `admin` | Peer: `6881`, Caddy HTTPS Proxy)
5. **Jellyfin Media Server (Kişisel Netflix):** `https://192.168.1.10:18096` (Caddy HTTPS Proxy)
6. **Syncthing (Otomatik Dosya & Fotoğraf Eşitleyici):** `https://192.168.1.10:18384` (Eşitleme: `22000`, Caddy HTTPS Proxy)
7. **Tailscale Mesh VPN (Sıfır Port ile Ev Dışından Güvenli Erişim):** `https://login.tailscale.com` (Host Tunnel)
8. **Portainer CE (Görsel Docker Yönetim Paneli):** `https://192.168.1.10:19000` (Caddy HTTPS Proxy)
9. **Uptime Kuma v2.0 (Ağ & İnternet Sağlık İzleme):** `https://192.168.1.10:13001` (Caddy HTTPS Proxy)
10. **Vaultwarden (Şifrelenmiş Parola & 2FA Kasası - Bitwarden):** `https://192.168.1.10:18086` (Caddy HTTPS Proxy)
11. **Vault-Sync Server (Sıfır Bilgi Şifreli Kasa Senkronizasyonu):** `https://192.168.1.10:8787/v1/health` (TLS 1.3)
12. **Caddy HTTPS Proxy (Dahili CA Ters Vekil Geçidi):** `18080`, `18085`, `18086`, `18089`, `18096`, `18384`, `19000`, `13001`
13. **Samba NAS (Windows Ağ Paylaşım Deposu):** `\\192.168.1.10\NextLoom-Downloads` (Kullanıcı: `homeuser`, Şifre: `[sunucu sifresi]`)
14. **XRDP (Windows Uzak Masaüstü - Linux Mint XFCE):** `192.168.1.10:3389` (Kullanıcı: `homeuser`, Şifre: `[sunucu sifresi]`)
15. **Cockpit Web Console (Linux Sunucu & Web Terminali):** `https://192.168.1.10:9090` (Kullanıcı: `homeuser`, Şifre: `[sunucu sifresi]`)

---
