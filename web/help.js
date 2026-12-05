"use strict";
/* Yardim sayfasi: resimli rehberler. Cizimler tema renklerini kullanan yerel SVG'lerdir. Hicbir parola icermez. */

/* ---------- belirecler: {ip} {user} {host} {subnet} sunucudan doldurulur ---------- */
function fillTok(s) {
  if (typeof s !== "string" || s.indexOf("{") < 0) return s;
  const ip = SERVER.ip && SERVER.ip !== "-" ? SERVER.ip : location.hostname;
  const v = { ip, user: SERVER.user || "kullanici", host: SERVER.hostname || "sunucu", subnet: ip.replace(/\.\d+$/, ".0/24") };
  return s.replace(/\{(ip|user|host|subnet)\}/g, (_, k) => v[k]);
}

/* ---------- cizim yardimcilari ---------- */
const sv = (tag, attrs = {}, ...kids) => {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  for (const k of kids.flat()) if (k != null) e.append(typeof k === "string" ? document.createTextNode(fillTok(tr(k))) : k);
  return e;
};
const box = (x, y, w, hh, label, cls = "", sub) => sv("g", {}, sv("rect", { x, y, width: w, height: hh, rx: 10, class: "dg-box " + cls }),
  sv("text", { x: x + w / 2, y: y + hh / 2 + (sub ? -2 : 4), "text-anchor": "middle", class: "dg-t" }, label),
  sub ? sv("text", { x: x + w / 2, y: y + hh / 2 + 13, "text-anchor": "middle", class: "dg-s" }, sub) : null);
const arrow = (x1, y1, x2, y2, label, dashed) => {
  const a = Math.atan2(y2 - y1, x2 - x1), hx = (d) => [x2 - 9 * Math.cos(a + d), y2 - 9 * Math.sin(a + d)];
  const [p1x, p1y] = hx(0.4), [p2x, p2y] = hx(-0.4);
  return sv("g", {}, sv("line", { x1, y1, x2, y2, class: "dg-l", "stroke-dasharray": dashed ? "5 4" : "0" }),
    sv("path", { d: `M${x2} ${y2} L${p1x} ${p1y} M${x2} ${y2} L${p2x} ${p2y}`, class: "dg-l" }),
    label ? sv("text", { x: (x1 + x2) / 2, y: (y1 + y2) / 2 - 6, "text-anchor": "middle", class: "dg-s" }, label) : null);
};
const svgBox = (w, hh, ...kids) => sv("svg", { viewBox: `0 0 ${w} ${hh}`, class: "dg", role: "img" }, ...kids);
const num = (x, y, n) => sv("g", {}, sv("circle", { cx: x, cy: y, r: 11, class: "dg-n" }), sv("text", { x, y: y + 4, "text-anchor": "middle", class: "dg-nt" }, String(n)));

const DIAGRAMS = {
  mimari: () => svgBox(720, 300,
    box(20, 20, 150, 52, "Windows PC", "", "NextLoom.exe"), box(20, 100, 150, 52, "Telefon / Tablet", "", "tarayıcı"), box(20, 180, 150, 52, "Evin dışı", "dim", "Tailscale ile"),
    arrow(170, 46, 260, 126, "HTTPS 18000"), arrow(170, 126, 260, 136), arrow(170, 206, 260, 146, "VPN", true),
    box(260, 100, 150, 70, "Caddy", "accent", "HTTPS ters vekil"), arrow(410, 135, 480, 135, "127.0.0.1:8765"),
    box(480, 100, 220, 70, "NextLoom", "accent", "API + arayüz (systemd)"),
    arrow(590, 170, 520, 232), arrow(590, 170, 590, 232), arrow(590, 170, 660, 232),
    box(450, 232, 130, 48, "Docker", "", "servisler"), box(600, 232, 100, 48, "Terminal/VNC", "", "dosyalar"),
    sv("text", { x: 20, y: 280, class: "dg-s" }, "Panel yalnızca sunucuda 127.0.0.1'i dinler; dışarıya yalnızca Caddy açar.")),
  dns: () => svgBox(720, 200,
    box(20, 70, 140, 56, "Cihazlarınız", "", "telefon, PC, TV"), arrow(160, 98, 270, 98, "DNS sorgusu :53"),
    box(270, 60, 170, 76, "AdGuard Home", "accent", "{ip}"), arrow(440, 98, 540, 54, "temiz alan adı"), arrow(440, 98, 540, 146, "reklam / izleyici", true),
    box(540, 24, 160, 56, "Quad9 / Cloudflare", "", "şifreli DNS (DoH)"), box(540, 120, 160, 56, "Engellendi", "dim", "yanıt verilmez")),
  tailscale: () => svgBox(720, 230,
    box(20, 20, 160, 56, "Telefonunuz", "", "Tailscale uygulaması"), box(20, 150, 160, 56, "Dizüstü bilgisayar", "", "Tailscale uygulaması"),
    sv("ellipse", { cx: 360, cy: 115, rx: 120, ry: 70, class: "dg-box dim" }), sv("text", { x: 360, y: 110, "text-anchor": "middle", class: "dg-t" }, "Tailscale ağı"), sv("text", { x: 360, y: 128, "text-anchor": "middle", class: "dg-s" }, "şifreli (WireGuard)"),
    arrow(180, 48, 250, 90), arrow(180, 178, 250, 140), arrow(480, 115, 540, 115),
    box(540, 78, 160, 74, "Sunucu", "accent", "tailscale konteyneri"), sv("text", { x: 540, y: 190, class: "dg-s" }, "Router'da port açmanız gerekmez.")),
  yedek: () => svgBox(720, 150,
    box(20, 50, 140, 56, "Sunucu", "", "vaultwarden, caddy..."), arrow(160, 78, 250, 78, "tar.gz"),
    box(250, 50, 150, 56, "~/nextloom/backups", "accent", "son N yedek"), arrow(400, 78, 490, 78, "İndir (parola)"),
    box(490, 50, 210, 56, "Harici disk / bulut", "", "3-2-1 kuralı: 3 kopya")),
  wifi: () => svgBox(720, 150,
    sv("rect", { x: 20, y: 50, width: 160, height: 34, rx: 6, class: "dg-ok" }), sv("text", { x: 100, y: 72, "text-anchor": "middle", class: "dg-nt" }, "36 - 48 (önerilen)"),
    sv("rect", { x: 190, y: 50, width: 400, height: 34, rx: 6, class: "dg-warn" }), sv("text", { x: 390, y: 72, "text-anchor": "middle", class: "dg-nt" }, "52 - 144: DFS (radar algılanırsa kanal değişir)"),
    sv("rect", { x: 600, y: 50, width: 100, height: 34, rx: 6, class: "dg-ok" }), sv("text", { x: 650, y: 72, "text-anchor": "middle", class: "dg-nt" }, "149 - 165"),
    sv("text", { x: 20, y: 120, class: "dg-s" }, "5 GHz kanal numaraları. Kopmalar sıksa router'da kanalı DFS dışına sabitleyin.")),
  login: () => svgBox(360, 190,
    sv("rect", { x: 10, y: 10, width: 340, height: 170, rx: 12, class: "dg-box" }), sv("rect", { x: 80, y: 30, width: 200, height: 130, rx: 10, class: "dg-box accent" }),
    sv("rect", { x: 100, y: 52, width: 20, height: 20, rx: 5, class: "dg-n" }), sv("text", { x: 128, y: 67, class: "dg-t" }, "NextLoom"),
    sv("rect", { x: 100, y: 88, width: 160, height: 24, rx: 6, class: "dg-in" }), sv("text", { x: 110, y: 104, class: "dg-s" }, "Parola  ••••••••••"),
    sv("rect", { x: 100, y: 122, width: 160, height: 26, rx: 6, class: "dg-n" }), sv("text", { x: 180, y: 139, "text-anchor": "middle", class: "dg-nt" }, "Giriş yap")),
  sertifika: () => svgBox(520, 190,
    sv("rect", { x: 10, y: 10, width: 500, height: 170, rx: 10, class: "dg-box" }), sv("rect", { x: 10, y: 10, width: 500, height: 28, rx: 10, class: "dg-n" }),
    sv("text", { x: 24, y: 29, class: "dg-nt", "text-anchor": "start" }, "Güvenlik Uyarısı"),
    sv("text", { x: 30, y: 72, class: "dg-t" }, "Bu sertifika yetkilisinden (Caddy Local Authority) gelen"), sv("text", { x: 30, y: 92, class: "dg-t" }, "bir sertifikayı yüklemek üzeresiniz."),
    sv("rect", { x: 320, y: 128, width: 80, height: 30, rx: 6, class: "dg-n" }), sv("text", { x: 360, y: 148, "text-anchor": "middle", class: "dg-nt" }, "Evet"),
    sv("rect", { x: 412, y: 128, width: 80, height: 30, rx: 6, class: "dg-box" }), sv("text", { x: 452, y: 148, "text-anchor": "middle", class: "dg-t" }, "Hayır"),
    num(490, 118, 1)),
  surucu: () => svgBox(520, 170,
    sv("rect", { x: 10, y: 10, width: 500, height: 150, rx: 10, class: "dg-box" }), sv("text", { x: 24, y: 34, class: "dg-s" }, "Bu bilgisayar"),
    box(30, 50, 140, 46, "Yerel Disk (C:)", "dim"), box(190, 50, 140, 46, "Yerel Disk (D:)", "dim"), box(350, 50, 140, 46, "NextLoom-Downloads (T:)", "accent"),
    sv("text", { x: 350, y: 122, class: "dg-s" }, "Sürücü {ip} üzerinden bağlanır"),
    sv("text", { x: 30, y: 122, class: "dg-s" }, "Kablo adresi (169.254...) yerine LAN adresini kullanın.")),
  vnc: () => svgBox(720, 170,
    box(20, 50, 140, 56, "Tarayıcı", "", "Uzak Ekran sekmesi"), arrow(160, 78, 250, 78, "wss /ws/vnc"),
    box(250, 50, 150, 56, "Panel", "accent", "köprü"), arrow(400, 78, 490, 78, "127.0.0.1:5900"),
    box(490, 50, 210, 56, "x11vnc", "", "monitördeki masaüstü (:0)")),
};

/* ---------- icerik ---------- */
const P = (text) => ({ t: "p", text }), HH = (text) => ({ t: "h", text }), L = (items) => ({ t: "ul", items }), S = (items) => ({ t: "steps", items });
const WIN = (block) => ({ ...block, win: true });   // Samba kartindaki "Windows'a bagla" penceresinde de gosterilir
const C = (text) => ({ t: "code", text }), N = (text) => ({ t: "note", text }), W = (text) => ({ t: "warn", text }), IMG = (fn, cap) => ({ t: "img", fn, cap });

const GUIDES = [
  { id: "baslarken", title: "Başlarken ve genel mimari", tags: "mimari nedir ne işe yarar caddy",
    blocks: [
      P("NextLoom, evdeki sunucuyu tek yerden yönetmek ve görsel olarak izlemek için yazılmış bir web panelidir. Windows'ta masaüstü uygulaması, telefonda ise tarayıcı olarak aynı arayüzü açarsınız."),
      IMG("mimari", "Panel sunucuda çalışır; Caddy HTTPS ile dışarı açar. Windows uygulaması aynı sayfayı bir pencerede gösterir."),
      HH("Menüdeki sayfalar"),
      L(["Genel Bakış: CPU, bellek, disk, sıcaklık, ağ grafikleri ve uyarılar.", "Ağ: router gecikmesi, Wi-Fi kalitesi, kopma olayları, DNS, Tailscale.", "Sistem: sistem servislerini başlat/durdur, disk sağlığı, açık portlar, pil.", "Güvenlik: güvenlik duvarı, SSH ayarları, güncellemeler, açık portlar.", "Etkinlik: panelde kimin ne yaptığının kaydı.",
        "Servisler: her Docker servisini başlat/durdur/güncelle, loglar, Docker disk temizliği.", "Sunucular: birden fazla sunucunun panelini listeler ve ayakta olup olmadığını gösterir.", "Güncellemeler: bekleyen sistem güncellemelerini görür ve kurar.", "Terminal: tarayıcıda sunucu kabuğu.", "Uzak Ekran: sunucunun monitöründeki masaüstü.", "Dosyalar: indirme klasörünü yönetin.", "Yedekler: yapılandırma ve veri yedekleri.", "Ayarlar: görünüm, dil, güç, bildirimler, parolalar ve oturumlar."]),
      N("Panele yalnızca ev ağınızdan (192.168.1.x) erişilir. Evin dışından erişim için 'Tailscale' rehberine bakın."),
    ] },
  { id: "kurulum", title: "Panelin sıfırdan kurulumu", tags: "kurulum install systemd aiohttp parola caddy ufw",
    blocks: [
      P("Panel tek bağımlılık kullanır: Python'un aiohttp kütüphanesi. Aşağıdaki adımlar yeni bir sunucuda panelin kurulumunu anlatır. Dosyalar proje klasöründeki nextloom dizinindedir."),
      IMG("login", "Kurulum bitince bu giriş ekranını görürsünüz."),
      S(["Dosyaları sunucuya kopyalayın: server, web ve deploy klasörlerini sunucuda ~/nextloom altına koyun (scp ile).",
        "Kurulum betiğini çalıştırın (aiohttp'yi apt ile kurar ve systemd servisini ekler). Parolasız sudo ayarı için --sudo, Docker'da HTTPS (Caddy) için --caddy ekleyin.",
        "Panel parolasını belirleyin. Varsayılan parola yoktur; en az 10 karakter girin.",
        "Servisi başlatın ve açılışta çalışacak şekilde etkinleştirin (betik bunu yapar).",
        "Caddy ayar dosyasına panelin bloğunu ekleyin ve Caddy'yi yeniden başlatın (betik bloğu üretir; var olan Caddy için --caddyfile YOL).",
        "Güvenlik duvarında 18000 numaralı porta yalnızca ev ağından izin verin (UFW açıksa betik bunu yapar)."]),
      C("bash ~/nextloom/app/deploy/install.sh --sudo --caddy\n# parola sorulmadıysa:\npython3 ~/nextloom/app/server/app.py set-password"),
      P("Caddy bloğu (deploy/Caddyfile.snippet) install.sh tarafından üretilir; mevcut bir Caddy'niz varsa Caddyfile sonuna elle eklenir. Caddy'nin yönetim arayüzü kapalıysa yeniden yükleme yerine konteyneri yeniden başlatırız."),
      C("docker restart caddy"),
      C("sudo ufw allow from {subnet} to any port 18000 proto tcp"),
      HH("Sunucudaki tüm uygulamaları güncelleme"),
      P("Sistem paketlerini (apt) ve Docker Compose uygulamalarını tek komutla güncellemek için:"),
      C("sudo apt update && sudo apt upgrade -y && for d in ~/nextloom/services/apps/*/; do [ -f \"$d/docker-compose.yml\" ] && docker compose -f \"$d/docker-compose.yml\" pull && docker compose -f \"$d/docker-compose.yml\" up -d; done"),
      HH("7/24 Güç Yönetimi (Power Management) ayarları"),
      P("Dizüstü kapağı kapatılınca uykuya geçmeyi ve boşta uyku/askıya alma modlarını devre dışı bırakmak için:"),
      C("sudo mkdir -p /etc/systemd/logind.conf.d && printf '[Login]\\nHandleLidSwitch=ignore\\nHandleLidSwitchExternalPower=ignore\\nHandleLidSwitchDocked=ignore\\n' | sudo tee /etc/systemd/logind.conf.d/99-nextloom.conf >/dev/null && sudo systemctl restart systemd-logind && sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target"),
      HH("SSH / ssh-keygen hatası çözümü"),
      P("Sunucu yeniden kurulduğunda 'REMOTE HOST IDENTIFICATION HAS CHANGED' hatası verirse istemcide eski anahtarı temizleyin; Windows'ta .ssh klasörü yoksa önce oluşturun:"),
      C("ssh-keygen -R {ip}\n# Windows CMD'de .ssh klasörü eksikse:\nif not exist \"%USERPROFILE%\\.ssh\" mkdir \"%USERPROFILE%\\.ssh\" && ssh-keygen -t ed25519 -N \"\" -f \"%USERPROFILE%\\.ssh\\id_ed25519\""),
      W("Caddy'yi yeniden başlatırken tüm web arayüzleri birkaç saniye erişilemez olur. Panel servisi ise etkilenmez."),
    ] },
  { id: "sertifika", title: "Sertifika güveni (Windows, Android, iPhone)", tags: "sertifika https gizli değil uyarı ca root",
    blocks: [
      P("Caddy, ev ağı için kendi sertifika yetkilisini (CA) üretir. Cihazınız bu yetkiliye güvenmezse tarayıcı 'Bağlantınız gizli değil' uyarısı verir. Uyarıyı geçmek yerine kök sertifikayı bir kez cihaza eklemek daha güvenlidir."),
      IMG("sertifika", "Windows, sertifikayı eklerken bu tür bir onay penceresi gösterir."),
      HH("Windows"),
      S(["Masaüstü uygulaması 'Sertifika güvenilir değil' derse 'Sertifikayı kur' düğmesine basın; sertifika SSH ile alınır.", "Windows'un onay penceresinde Evet deyin.", "Uygulama otomatik olarak yeniden dener."]),
      P("Elle kurmak isterseniz, sunucudaki root.crt dosyasını bilgisayara kopyalayıp mevcut kullanıcı deposuna ekleyin:"),
      C("scp {user}@{ip}:~/nextloom/services/caddy/data/caddy/pki/authorities/local/root.crt .\ncertutil -user -addstore Root root.crt"),
      HH("Android"),
      S(["Telefonda panelin giriş sayfasındaki 'Sertifikayı indirin' bağlantısına (ya da https://{ip}:18000/ca.crt adresine) dokunun; NextLoom-Caddy-CA.crt dosyası iner. Ayarlar > Sertifika bölümünde adımlar ve parmak izi de yazar.", "Ayarlar > Güvenlik ve gizlilik > Diğer güvenlik ayarları > Şifreleme ve kimlik bilgileri > Sertifika yükle > CA sertifikası yolunu izleyin (menü adı marka ve sürüme göre değişir; Ayarlar'da 'sertifika' diye aratın).", "'Yine de yükle' uyarısını onaylayıp indirilen dosyayı seçin; ardından tarayıcıyı kapatıp açın."]),
      HH("iPhone / iPad"),
      S(["Giriş sayfasındaki 'Sertifikayı indirin' bağlantısını (ya da /ca.crt adresini) Safari ile açın ve izin verin; olmazsa root.crt'yi AirDrop ile gönderin.", "Ayarlar > Genel > VPN ve Aygıt Yönetimi bölümünden profili yükleyin.", "Ayarlar > Genel > Hakkında > Sertifika Güven Ayarları'nda sertifikayı etkinleştirin."]),
      W("Kök sertifikanın özel anahtarı sunucuda kalır. Sertifikayı yalnızca kendi cihazlarınıza kurun; başkasından gelen bir CA'yı asla güvenilir yapmayın."),
    ] },
  { id: "masaustu", title: "Windows masaüstü uygulaması", tags: "exe pencere wol uyandır offline çevrimdışı config",
    blocks: [
      P("NextLoom.exe, panel sayfasını kendi penceresinde açar ve bu bilgisayara özgü üç işi yapar: Uzak Masaüstü'nü (mstsc) başlatma, ağ sürücüsü bağlama ve Wake-on-LAN ile sunucuyu uyandırma. Bu düğmeler yalnızca uygulamada, yan menünün altındaki 'Bu bilgisayar' bölümünde görünür."),
      L(["Sunucu kapalıysa uygulama bir çevrimdışı sayfa gösterir; 'Uyandır' düğmesine basıp bekleyin, panel kendiliğinden açılır.", "Ağ sürücüsü bağlanırken parola yalnızca açılan komut penceresine yazılır; hiçbir yere kaydedilmez.", "Sunucu listesi (IP, MAC, sürücü harfi) %APPDATA%\\NextLoom\\config.json dosyasındadır; uygulamanın açılış ekranından yeni sunucu ekleyip aralarında geçiş yapabilirsiniz."]),
      N("Wake-on-LAN yalnızca sunucunun Ethernet kartı bilgisayara/router'a bağlıyken çalışır. USB Wi-Fi adaptörü kapalı sunucuyu uyandıramaz."),
      HH("Yeniden derlemek"),
      C("cd nextloom\\desktop\npython -m PyInstaller --noconfirm --onefile --noconsole --name NextLoom --icon icon.ico --add-data \"offline.html;.\" --add-data \"../VERSION;.\" --distpath ../dist shell.py"),
    ] },
  { id: "uzak-ekran", title: "Uzak ekran (x11vnc) kurulumu", tags: "vnc x11vnc monitör ekran otomatik giriş lightdm",
    blocks: [
      P("Uzak Ekran sekmesi sunucunun fiziksel monitöründe gördüğünüz masaüstünü gösterir. Bunun için sunucuda x11vnc çalışır; panel ona yerel olarak (127.0.0.1:5900) bağlanır, dışarıya yeni port açılmaz."),
      IMG("vnc", "Tarayıcı panele, panel de sunucunun içinde x11vnc'ye bağlanır."),
      S(["x11vnc'yi kurun.", "VNC parolasını belirleyin (panel parolasından ayrıdır; en fazla 8 karakteri etkilidir).", "systemd servisini oluşturun ve başlatın.", "Monitörde bir masaüstü oturumunun açık olması için otomatik girişi etkinleştirin."]),
      C("sudo apt install -y x11vnc\nsudo x11vnc -storepasswd /etc/x11vnc.pass"),
      P("Servis dosyası /etc/systemd/system/x11vnc.service:"),
      C("[Unit]\nDescription=x11vnc ekran paylasimi (yalnizca localhost)\nAfter=lightdm.service network.target\nConditionPathExists=/etc/x11vnc.pass\n\n[Service]\nExecStart=/usr/bin/x11vnc -display :0 -auth guess -localhost -rfbauth /etc/x11vnc.pass -forever -shared -repeat -nowf -nocursorshape -wait 10 -defer 10 -rfbport 5900 -loop -o /var/log/x11vnc.log\nRestart=on-failure\n\n[Install]\nWantedBy=multi-user.target"),
      C("sudo systemctl daemon-reload\nsudo systemctl enable --now x11vnc"),
      P("Otomatik giriş (/etc/lightdm/lightdm.conf.d/50-autologin.conf), kendi kullanıcı adınızla:"),
      C("[Seat:*]\nautologin-user=KULLANICI_ADINIZ\nautologin-user-timeout=0\nautologin-session=xfce"),
      N("Kasma yaşıyorsanız monitördeki oturumda ağır uygulamalar (web tabanlı arayüzler) açık olmasın. RAM doluysa swap kullanımı da akıcılığı düşürür; Genel Bakış sayfasından izleyin."),
      W("Otomatik girişte sunucuya fiziksel erişimi olan biri masaüstünü parolasız görür."),
      HH("Grafik arayüzü açıp kapatmak"),
      P("Masaüstüne her zaman ihtiyacınız yoksa Uzak Ekran sayfasındaki 'Grafik arayüzü kapat' düğmesiyle XFCE ve oturum yöneticisini (lightdm) durdurabilirsiniz; bellek ve işlemci boşalır, sunucu yalnızca terminalle çalışır. Ayar kalıcıdır: sunucu yeniden başlasa da seçtiğiniz gibi açılır. SSH, Terminal, Docker servisleri ve RDP etkilenmez. Tekrar gerektiğinde 'Grafik arayüzü aç' düğmesine basın."),
      C("# kapat (elle)\nsudo systemctl stop display-manager\nsudo systemctl set-default multi-user.target\n# aç (elle)\nsudo systemctl set-default graphical.target\nsudo systemctl start display-manager"),
    ] },
  { id: "rdp", title: "Uzak Masaüstü (RDP) ve klavye", tags: "rdp xrdp mstsc klavye türkçe q",
    blocks: [
      P("RDP (xrdp), her bağlantıda sunucuda ayrı bir sanal masaüstü açar. Monitördeki oturumdan farklıdır; monitördekini görmek için Uzak Ekran sekmesini kullanın."),
      S(["Windows'ta 'Uzak Masaüstü Bağlantısı'nı (mstsc) açın ya da uygulamadaki 'Uzak Masaüstü (RDP)' düğmesine basın.", "Bilgisayar alanına {ip} yazın.", "Sunucu kullanıcı adınız ve parolanızla giriş yapın."]),
      HH("Klavye yanlış yazıyorsa"),
      C("setxkbmap tr\nsudo localectl set-x11-keymap tr pc105"),
      N("Parola kutusunda özel karakterler yanlış çıkıyorsa terminalde 'sudo' ile işlem yapmak (parolasız yapılandırılmışsa) pencere parolasına ihtiyaç bırakmaz."),
    ] },
  { id: "samba", title: "Ağ sürücüsü (Samba) bağlama", tags: "samba nas sürücü net use t: ağ sürücüsü smb",
    blocks: [
      P("Samba, sunucudaki indirme klasörünü Windows'ta açmanızı sağlar. İki yol vardır: sürücü harfi alan disk sürücüsü (örn. T:) ya da harf almayan ağ konumu. Paylaşım adı NextLoom-Downloads, adres \\\\{ip}\\NextLoom-Downloads biçimindedir."),
      IMG("surucu", "Disk sürücüsü olarak bağlanınca 'Bu bilgisayar' içinde görünür."),
      WIN(HH("Windows: disk sürücüsü olarak bağlama")),
      WIN(S(["Dosya Gezgini'ni açın (Windows tuşu + E) ve soldan 'Bu bilgisayar'a tıklayın.", "Üstteki ⋯ menüsünden 'Ağ sürücüsüne bağlan'ı seçin (Windows 10'da: 'Bilgisayar' sekmesi > 'Ağ sürücüsüne bağlan').", "Bir sürücü harfi seçin (örn. T:) ve Klasör kutusuna \\\\{ip}\\NextLoom-Downloads yazın.", "'Oturum açıldığında yeniden bağlan' ve 'Farklı kimlik bilgileri kullanarak bağlan' kutularını işaretleyip 'Son'a basın.", "Samba kullanıcı adını ve parolasını yazın; 'Kimlik bilgilerimi anımsa'yı işaretleyin."])),
      P("Ev ağından (Wi-Fi) tek komutla bağlamak için komutu Komut İstemi'ne yapıştırın. KULLANICI yerine Samba kullanıcı adınızı yazın; parola sorulunca yazın (görünmez). Her seferinde tek komut yapıştırın."),
      C("net use T: \\\\{ip}\\NextLoom-Downloads * /user:KULLANICI /persistent:yes"),
      C("net use U: \\\\{ip}\\Depo * /user:KULLANICI /persistent:yes"),
      P("Doğrudan LAN kablosuyla bağlıyken (daha hızlı) adres 10.10.10.1 olur; sürücü yalnızca kablo takılıyken açılır. Depo komutları, depo diski paylaşıma açıksa çalışır."),
      C("net use V: \\\\10.10.10.1\\NextLoom-Downloads * /user:KULLANICI /persistent:yes"),
      C("net use W: \\\\10.10.10.1\\Depo * /user:KULLANICI /persistent:yes"),
      WIN(HH("Windows: ağ konumu olarak ekleme")),
      WIN(S(["Dosya Gezgini'nde 'Bu bilgisayar'ı açın.", "Boş bir yere sağ tıklayıp 'Ağ konumu ekle'yi seçin (görünmezse önce 'Daha fazla seçenek göster').", "'İleri'ye basın, 'Özel bir ağ konumu seç'i işaretleyip yine 'İleri' deyin.", "Adres kutusuna \\\\{ip}\\NextLoom-Downloads yazıp 'İleri'ye basın; sorulursa Samba kullanıcı adını ve parolasını girin.", "Konuma bir ad verin (örn. Ev sunucusu), 'İleri' ve 'Son' deyin."])),
      P("Ağ konumu için adres kutusuna yazılacak adresler (ilk ikisi ev ağı, son ikisi LAN kablosu):"),
      C("\\\\{ip}\\NextLoom-Downloads"),
      C("\\\\{ip}\\Depo"),
      C("\\\\10.10.10.1\\NextLoom-Downloads"),
      C("\\\\10.10.10.1\\Depo"),
      WIN(HH("Hangisi, nasıl kaldırılır?")),
      WIN(L(["Disk sürücüsü bir harf alır ve bütün programlardan görünür; yedekleme programları için bunu seçin.", "Ağ konumu harf harcamaz, 'Bu bilgisayar' içinde klasör kısayolu gibi durur; dosya kopyalamak için yeterlidir.", "Kaldırmak için sürücüde sağ tık > 'Bağlantıyı kes', ağ konumunda sağ tık > 'Sil'. Sunucudaki dosyalar silinmez.", "Depo diski paylaşıma açıksa aynı adımları \\\\{ip}\\Depo adresiyle yineleyin.", "Windows eski parolayı denerse ya da bağlanmayı reddederse komut satırında net use * /delete /y yazıp yeniden bağlanın.", "Kolay yol: NextLoom Windows uygulamasının yan menüsündeki 'Ağ sürücüsünü bağla' düğmesi disk sürücüsünü sizin için bağlar."])),
      HH("Yeni takılan diski Samba'da paylaşma"),
      S(["Diski sunucuya takın.", "Dosyalar sayfasında 'Disk ekle'ye basın; disk 'Takılı ama bağlı olmayan diskler' altında görünür.", "Bir ad yazın (İngilizce harf, rakam, - ve _), 'Samba'da paylaş' kutusunu işaretleyip 'Bağla'ya basın ve panel parolanızı girin.", "Windows'ta adres \\\\{ip}\\Ad olur; 'Windows'a bağla' penceresi hazır komutunu da gösterir.", "Diski çıkarmadan önce aynı pencerede 'Ayır' deyin."]),
      N("Panel diski biçimlendirmez. Disk takılı değilken o paylaşıma dosya yazılamaz; geri taktığınızda 'Yeniden bağla' deyin. Şifreli (BitLocker) diskler desteklenmez."),
      HH("Mac'te (macOS) bağlama"),
      S(["Finder'da menüden Git > Sunucuya Bağlan'ı açın (Cmd+K).", "Adres kutusuna smb://{ip}/NextLoom-Downloads yazıp Bağlan'a basın. Port yazmanız gerekmez; SMB 445 portunu kendisi kullanır.", "Samba kullanıcı adı ve parolasını girin; kalıcı olması için 'Parolayı anahtar zincirime ekle'yi işaretleyin.", "Her açılışta kendiliğinden bağlansın isterseniz Sistem Ayarları > Genel > Oturum Açma Öğeleri'ne bağlı sürücüyü sürükleyin."]),
      C("smb://{ip}/NextLoom-Downloads"),
      HH("iPhone, iPad ve Linux"),
      L(["iPhone/iPad: Dosyalar uygulaması > ... menüsü > Sunucuya Bağlan, adres olarak smb://{ip}/NextLoom-Downloads yazın.", "Linux (dosya yöneticisi): Diğer konumlar > Sunucuya bağlan kutusuna smb://{ip}/NextLoom-Downloads yazın.", "Bağlanmazsa Mac/Linux terminalinde nc -vz {ip} 445 ile portun açık olduğunu denetleyin."]),
      HH("Bağlanamıyorsanız"),
      L(["Sürücüyü LAN adresiyle ({ip}) bağlayın. Hızlı aktarım için doğrudan kablo adresini kullanırsanız sürücü yalnızca kablo takılıyken açılır; 169.254 ile başlayan geçici adresleri kullanmayın.", "net use * /delete /y komutuyla eski oturumları temizleyip yeniden bağlanın.", "Servisler sayfasında Samba'nın çalıştığından emin olun.", "Parolayı 'Samba ayarları' penceresinden değiştirdiyseniz sürücüyü yeni parolayla yeniden bağlayın.", "Güvenlik ayarları sıkıdır (SMB3, şifreleme zorunlu). Çok eski cihazlar (eski TV/telefon uygulamaları) bağlanamayabilir."]),
    ] },
  { id: "adguard", title: "AdGuard Home kurulumu ve ağa dağıtım", tags: "adguard dns reklam engelleme router quad9 cloudflare",
    blocks: [
      P("AdGuard Home, ağdaki tüm cihazların DNS sorgularını süzerek reklam ve izleyicileri engeller. Yönetim arayüzü https://{ip}:18080 adresindedir."),
      IMG("dns", "Cihazlar DNS sorgusunu AdGuard'a sorar; temiz olanlar şifreli DNS ile çözülür."),
      HH("İlk kurulum"),
      S(["İlk açılışta kurulum sihirbazı yalnızca sunucuda (127.0.0.1:3000) açılır. Bilgisayarınızdan bir SSH tüneliyle erişin.", "Tarayıcıda http://localhost:3000 adresine gidin, yönetici kullanıcı adı ve parolası belirleyin.", "Sihirbazda web arayüzü portunu 80, DNS portunu 53 bırakın."]),
      C("ssh -L 3000:127.0.0.1:3000 {user}@{ip}"),
      HH("Önerilen ayarlar"),
      L(["DNS ayarları > Üst sunucular: https://dns.quad9.net/dns-query ve https://dns.cloudflare.com/dns-query; mod 'Paralel istekler'.", "Yedek (fallback) DNS: 9.9.9.9 ve 1.1.1.1.", "Hız sınırı (rate limit): 0 (kapalı). Router tek IP olarak görünürse sınırlama internetinizi yavaşlatır.", "İstemci erişimi: yalnızca 192.168.1.0/24 ve Tailscale (100.64.0.0/10).", "Önbellek: 64 MB ve 'iyimser önbellek' açık.", "Filtreler: AdGuard DNS filter + bir tane daha (HaGeZi Pro veya OISD). Fazla liste yavaşlatır.", "Sorgu günlüğü 7-30 gün (disk yazımını azaltır)."]),
      HH("Tüm ağa dağıtmak"),
      S(["Router yönetim sayfasında DHCP/DNS ayarlarında birincil DNS olarak {ip} girin (bazı operatör router'ları buna izin vermez).", "İzin vermiyorsa her cihazın Wi-Fi ayarında DNS'i elle {ip} yapın.", "Test: nslookup doubleclick.net {ip} komutu engellendiğini gösterir."]),
      W("Sunucu kapanırsa DNS'e bağlı tüm cihazlarda internet çözümleme durur. Router'a ikinci DNS olarak 1.1.1.1 eklemek bunu önler, ama o durumda reklam engelleme zaman zaman atlanır. Önce sunucunun Wi-Fi/kablo kararlılığını sağlayın."),
    ] },
  { id: "tailscale", title: "Tailscale ile evin dışından erişim", tags: "tailscale vpn uzaktan dışarıdan erişim wireguard",
    blocks: [
      P("Tailscale, cihazlarınızı şifreli bir özel ağda birleştirir. Router'da port açmadan paneline telefonunuzdan ya da başka bir şehirden ulaşabilirsiniz."),
      IMG("tailscale", "Cihazlar Tailscale ağı üzerinden sunucuya bağlanır."),
      S(["Servisler sayfasında Tailscale'i başlatın.", "Giriş bağlantısını alın: sunucuda 'docker logs tailscale' çıktısındaki https://login.tailscale.com/a/... adresini açıp hesabınızla onaylayın.", "Telefonunuza/bilgisayarınıza Tailscale uygulamasını kurup aynı hesapla giriş yapın.", "Ağ sayfasında Tailscale durumunu ve sunucunun 100.x.y.z adresini görün.", "Panele erişmek için Caddy'nin o adreste de yanıt vermesini sağlayın (aşağıya bakın)."]),
      C("docker logs --tail 20 tailscale\ndocker exec tailscale tailscale status"),
      P("Caddy şu an yalnızca {ip} adresinde yanıt verir. Tailscale adresini panel bloğuna ekleyin (Caddyfile'da ilk satırı virgülle genişletin) ve Caddy'yi yeniden başlatın:"),
      C("{ip}:18000, 100.x.y.z:18000 {\n\ttls internal\n\treverse_proxy 127.0.0.1:8765\n}"),
      N("Güvenlik duvarında 100.64.0.0/10 kaynağı için 18000 portuna izin zaten tanımlıdır."),
      W("Bu adımı yapana kadar evin dışından erişim yoktur."),
    ] },
  { id: "yedekleme", title: "Yedekleme ve geri yükleme", tags: "yedek backup geri yükleme restore tar vaultwarden taşıma yeni sunucu felaket chartfools immich",
    blocks: [
      P("Yedekler sayfası, sunucuyu baştan kurmanız gerekse bile her şeyi geri getirebilmeniz için gereken dosyaları tek bir sıkıştırılmış arşivde toplar: servis ayarları (Vaultwarden parola kasası, AdGuard, Caddy sertifikaları, Samba, .env, compose dosyası), panel ayarları, güvenlik duvarı kuralları ve Uygulamalar sayfasından kurduğunuz uygulamaların verileri (ör. ChartFools portföy veritabanı, Immich veritabanı ve ayarları, Memos notları). İsterseniz her gece otomatik alınır; son N yedek saklanır."),
      IMG("yedek", "Yedek sunucuda tutulur; önemli yedekleri düzenli olarak başka bir yere indirin."),
      W("Yedek, sunucunun KENDİ diskinde (~/nextloom/backups) durur. Disk bozulursa, sunucu çalınırsa ya da yanarsa yedekler de onunla birlikte gider. Bir yedek ancak başka bir yere (bilgisayarınıza, harici diske, şifreli buluta) indirildiğinde gerçekten yedektir."),
      HH("Yedekte neler yok?"),
      L(["Immich fotoğraf ve videoları (/depo/photos): çok büyük oldukları için girmez.", "İndirilenler ve medya (~/nextloom/files/downloads): filmler, müzik, kitaplar, Samba'ya koyduğunuz dosyalar.", "Docker imajları ve Linux'un kendisi: yeni sunucuda yeniden indirilir ve kurulur."]),
      N("Fotoğrafları ve indirilenleri ayrıca kopyalayın: Windows'ta Samba ağ sürücüsünden harici diske sürükleyip bırakmak yeterli. Yedekler sayfasındaki 'Bu yedekte neler YOK?' kartı kesin listeyi gösterir."),
      HH("Yedek almak"),
      S(["Yedekler sayfasında 'Şimdi yedekle'ye basın (arka planda düşük öncelikle çalışır). Verisi olan uygulamalar, veritabanları tutarlı kopyalansın diye birkaç saniye durdurulup hemen yeniden başlatılır.", "Bitince listede görünür. İndirmek için panel parolanızı girmeniz istenir.", "İndirdiğiniz dosyayı harici diske ya da şifreli buluta kopyalayın; en az bir kopyası evin dışında olsun."]),
      N("3-2-1 kuralı: verinizin 3 kopyası, 2 farklı ortam, 1 tanesi evin dışında olsun."),
      HH("Tek bir şeyi geri yüklemek (sunucu çalışıyor)"),
      P("Yedekler sayfasında 'Harici / uzak kopya' bölümünden bağlı bir USB diske veya SSH/SFTP sunucusuna otomatik kopyalama açabilirsiniz. Tek bir uygulamayı veya ayarı geri getirmek için arşivin yanındaki 'İçerik / Geri yükle' düğmesini kullanabilir ya da terminalde elle açabilirsiniz. Örnek: yalnızca ChartFools verisini terminalden geri getirmek:"),
      S(["Uygulamayı durdurun.", "Arşivin içeriğine bakın.", "Yalnızca o klasörü yerine açın.", "Uygulamayı başlatıp kontrol edin."]),
      C("docker compose -p hlapp-chartfools -f ~/nextloom/services/apps/chartfools/docker-compose.yml stop\ntar -tf ~/nextloom/backups/nextloom-YYYYMMDD-HHMMSS.tar.gz | grep chartfools\nsudo tar -xpf ~/nextloom/backups/nextloom-YYYYMMDD-HHMMSS.tar.gz --numeric-owner -C / home/{user}/nextloom/services/apps/chartfools/data\ndocker compose -p hlapp-chartfools -f ~/nextloom/services/apps/chartfools/docker-compose.yml start"),
      HH("Sunucu tamamen gitti: yeni sunucuya taşıma"),
      P("Disk bozuldu, sunucu sıfırlandı ya da yeni bir bilgisayara geçiyorsunuz. Bilgisayarınıza indirdiğiniz yedek (nextloom-....tar.gz) yeterli: Windows'taki NextLoom uygulamasının kurulum sihirbazı komut yazmadan her şeyi yerine koyar. Kullanıcı adı farklı olabilir; yollar otomatik çevrilir."),
      S(["Yeni sunucuya Linux Mint, Ubuntu ya da Debian kurun ve sunucunun ekranında SSH'yi açın (sudo apt install -y openssh-server).",
        "Windows'ta NextLoom'u açın, 'Yeni sunucu kur ya da yedekten geri yükle' bölümünden sihirbazı başlatın.",
        "Sırayla ilerleyin: Bağlan, Güncelle, Docker, Sabit IP (eskisiyle aynı adres: {ip}), Panel.",
        "Geri yükle adımında yedek dosyasını seçin, çalışmasını istediğiniz servisleri işaretleyin ve başlatın.",
        "Güvenlik adımında eski güvenlik duvarı kurallarını görüp duvarı açın.",
        "Kontrol adımında servisleri denetleyin, sertifikayı kurup paneli ESKİ panel parolanızla açın.",
        "Fotoğraflar ve indirilenler yedekte yoktur; ayrıca kopyaladığınız yerden /depo/photos ve ~/nextloom/files/downloads klasörlerine geri koyun."]),
      C("# panel zaten kuruluysa: Yedekler sayfasi > Yedek yukle > Tamamini geri yukle\n# ayni isi sunucuda elle yapmak icin:\nbash ~/nextloom/app/deploy/remote/restore.sh ~/nextloom/backups/nextloom-YYYYMMDD-HHMMSS.tar.gz --plan"),
      N("Farklı bir IP adresi verirseniz geri yükleme Caddy ayarındaki eski adresi yenisiyle değiştirir. Ev ağınızın adres aralığı değiştiyse güvenlik duvarı kuralları eski ağa göredir; Güvenlik sayfasından gözden geçirin."),
      W("Arşiv parola kasanızı, Caddy'nin sertifika anahtarlarını, Samba ve Immich veritabanı parolalarını (.env) içerir. İndirilen dosyayı herkese açık bir yere koymayın; şifreli diskte ya da şifreli bulutta saklayın."),
    ] },
  { id: "guvenlik", title: "Güvenlik önerileri", tags: "güvenlik ssh anahtar fail2ban güncelleme ufw sudo",
    blocks: [
      P("Güvenlik sayfası sunucunun durumunu kontrol listesi olarak gösterir. Öncelik sırasıyla öneriler:"),
      L(["Panel, Samba ve sunucu parolalarını birbirinden farklı ve uzun seçin; Ayarlar sayfasından değiştirin.", "Güvenlik güncellemelerini düzenli uygulayın (Güncellemeler sayfasından tek tıkla yapılır).", "SSH'de parola girişini kapatıp yalnızca anahtar kullanın (anahtarınızın çalıştığından emin olduktan sonra).", "Güvenlik duvarında yalnızca ev ağına açık kurallar bırakın.", "Kullanılmayan servisleri kapalı tutun (Servisler sayfası).", "Bilmediğiniz oturumlar için Ayarlar > Diğer oturumları kapat."]),
      HH("SSH parola girişini kapatmak"),
      C("echo 'PasswordAuthentication no' | sudo tee /etc/ssh/sshd_config.d/99-hardening.conf\nsudo sshd -t && sudo systemctl reload ssh"),
      W("Önce başka bir pencerede anahtarla girişin çalıştığını doğrulayın; aksi halde kendinizi dışarıda bırakabilirsiniz."),
      HH("Parolasız sudo"),
      P("Sunucu kullanıcısının sudo'su parola sormuyorsa panelin terminaline erişen herkes root'tur. Bu kolaylıktır ama risktir; panel parolanızı güçlü tutun. Kaldırmak için sudoers dosyasındaki NOPASSWD satırını silin (visudo ile)."),
    ] },
  { id: "hesap", title: "Hesap yönetimi: parola ve kullanıcı adı", tags: "kullanıcı adı parola değiştir usermod hesap",
    blocks: [
      P("Üç parola değiştirilebilir: panel parolası ve sunucu kullanıcısının parolası (SSH/RDP/Cockpit) Ayarlar sayfasından, Samba parolası Servisler sayfasındaki Samba kartından. Her biri panel parolanızla yeniden doğrulama ister."),
      L(["Panel parolası değişince diğer tüm oturumlar kapatılır.", "Sunucu parolası 'chpasswd' ile değiştirilir; parola komut satırında görünmez.", "Samba parolası .env dosyasına yazılır; Samba kullanıcı adı, parolası ve depo diski paylaşımı Servisler sayfasında Samba kartındaki 'Samba ayarları' penceresinden değişir. Kaydedince Samba yeniden oluşturulur; Windows'ta sürücüyü yeniden bağlayın."]),
      HH("Kullanıcı adı neden panelden değişmiyor?"),
      P("Sunucu kullanıcı adı birçok yerde sabittir: panelin systemd servisi, otomatik giriş, Docker dosya yolları, Samba kullanıcısı ve masaüstü uygulamasının SSH ayarı. Çalışan bir kullanıcının adını çalışırken değiştirmek (usermod) başarısız olur çünkü panel o kullanıcı olarak çalışır."),
      HH("Güvenli yol: yeni yönetici hesabı açmak"),
      S(["Sunucuda yeni kullanıcı oluşturun ve gerekli gruplara ekleyin.", "SSH anahtarınızı yeni kullanıcıya kopyalayın ve girişi doğrulayın.", "Yeni kullanıcıyla servislerin yollarını (compose klasörü) ve panel servisini ona taşıyın.", "Eski kullanıcının sudo yetkisini kaldırın."]),
      C("sudo adduser yenikullanici\nsudo usermod -aG sudo,docker yenikullanici\nssh-copy-id yenikullanici@{ip}"),
      W("Bu işlem sunucuyu etkiler; fiziksel erişimle (klavye-monitör) ya da ikinci bir kök oturumla yapın ve önce yedek alın."),
    ] },
  { id: "sorun", title: "Sorun giderme", tags: "sorun hata 502 samba wi-fi kopma kasma parola kabul etmiyor açılmıyor",
    blocks: [
      HH("Panel açılmıyor"),
      L(["Tarayıcıda 502 görüyorsanız panel servisi kapalıdır: sudo systemctl status nextloom", "Sayfa hiç açılmıyorsa Caddy'yi kontrol edin: docker ps ve docker logs caddy.", "Sertifika uyarısı için Sertifika rehberine bakın."]),
      C("sudo systemctl restart nextloom\njournalctl -u nextloom -n 50 --no-pager"),
      HH("Ağ sürücüsüne (Samba) ulaşılamıyor"),
      L(["Servisler sayfasında Samba çalışıyor mu? Kapalıysa başlatın.", "Sürücü kablo adresine (169.254...) bağlıysa kaldırıp LAN adresiyle yeniden bağlayın.", "Sunucu yeniden başlayınca Samba'nın kendiliğinden açıldığını Servisler'den doğrulayın."]),
      HH("Wi-Fi sık kopuyor"),
      IMG("wifi", "DFS kanalları radar algılayınca değişir ve bağlantı kısa süre kopar."),
      L(["Ağ sayfasında beacon loss ve kopma sayılarına bakın.", "Router'da 5 GHz kanalını 36-48 arasına sabitleyin.", "Mümkünse sunucuyu Ethernet ile router'a bağlayın.", "USB Wi-Fi adaptörleri hassastır; sinyal -70 dBm'den zayıfsa adaptörü router'a yaklaştırın."]),
      HH("Uzak ekran kasıyor"),
      L(["Monitördeki oturumda ağır uygulamaları kapatın.", "RAM ve swap durumuna Genel Bakış'tan bakın; kullanılmayan servisleri durdurun.", "İşinizi RDP oturumunda yapmak genellikle daha akıcıdır."]),
      HH("Parolam kabul edilmiyor"),
      L(["Panel girişinde 5 hatalı denemeden sonra 5 dakika beklemek gerekir.", "Sunucu parolasını bilmiyorsanız fiziksel erişimle ya da başka bir yönetici hesabıyla sıfırlayın.", "Pencere parolası kabul etmeyip terminalde sudo çalışıyorsa klavye düzenini kontrol edin (RDP rehberi)."]),
      HH("Disk doluyor"),
      L(["Servisler sayfasında Docker disk kullanımına bakıp önbelleği/imajları temizleyin.", "Stremio önbelleği ve indirmeler klasörü en büyük tüketicilerdir.", "Dosyalar sayfasından eski dosyaları silin."]),
      HH("Sunucu açılmıyor"),
      L(["Masaüstü uygulamasından 'Uyandır'a basın (sunucu Ethernet'e bağlı olmalı).", "Elektrik ve fiş kontrolü yapın; dizüstü sunucuyu pilde bırakmayın."]),
    ] },
  { id: "servisler", title: "Servis rehberi: hangi uygulama ne işe yarar", tags: "servis adguard jellyfin qbittorrent syncthing vaultwarden portainer uptime stremio",
    blocks: [
      P("Servisler sayfasındaki her kartta 'Aç' düğmesi uygulamanın kendi arayüzüne götürür. Kullanılmayan servisleri kapalı tutmak RAM tasarrufu sağlar. Bu listede olmayan konteynerler de görüntü adlarıyla gösterilir."),
      ...[
        ["adguardhome", "AdGuard Home", "Ağ genelinde reklam ve izleyici engelleme (DNS)."], ["caddy", "Caddy", "Tüm web arayüzleri için HTTPS ters vekil. Durdurursanız panel dahil hepsi kapanır."],
        ["samba", "Samba", "Windows ağ paylaşımı (NAS): indirme klasörünü sürücü olarak gösterir."], ["stremio-server", "Stremio", "Medya akış motoru."],
        ["jellyfin", "Jellyfin", "Kişisel medya sunucusu: film, dizi ve müzik arşivinizi akıtır."], ["qbittorrent", "qBittorrent", "7/24 indirme merkezi."],
        ["open-webui", "Open WebUI", "Yerel yapay zeka sohbet arayüzü (Ollama ile). RAM tüketimi yüksektir."], ["vaultwarden", "Vaultwarden", "Bitwarden uyumlu parola kasası. Kayıt olma kapalıdır."],
        ["vault-sync", "Vault Sync", "Kasa senkronizasyon API'si."], ["syncthing", "Syncthing", "Cihazlar arası otomatik dosya eşitleme. Arayüzüne parola koymayı unutmayın."],
        ["portainer", "Portainer", "Görsel Docker yönetimi."], ["uptime-kuma", "Uptime Kuma", "Servis ve internet kesinti izleme."], ["tailscale", "Tailscale", "Evin dışından güvenli erişim (VPN)."],
      ].map(([id, n, d]) => ({ t: "svc", id, name: n, text: d })),
    ] },
  { id: "yavaslama", group: "easy", title: "Sunucu neden yavaşladı?", tags: "yavaslama kasma kara kutu gorevler cpu disk bellek sicaklik iowait",
    blocks: [
      P("Sunucu ara ara kasıp siz bakana kadar düzeldiyse, cevabı [[#tasks|Görevler]] sayfasındaki Geçmiş sekmesinde bulabilirsiniz."),
      HH("Dört yavaşlama türü"),
      L([
        "İşlemci yükü (CPU): Bir uygulama ya da derleme uzun süre çekirdekleri doldurduğunda.",
        "Disk darboğazı (iowait): Yedekleme, dosya indirme veya veritabanı yoğun okuma/yazma yaptığında.",
        "Bellek sıkışması: Boş RAM azaldığında ya da sistem swap alanını yoğun kullandığında; çekirdek bir işlemi bellek yetmediği için öldürürse (OOM) bu da anında kaydedilir.",
        "Aşırı ısınma: Sıcaklık tehlike eşiğini aştığında işlemci hızı düşebilir.",
      ]),
      HH("Kara kutu neleri kaydeder?"),
      L([
        "Belirlenen süreden (varsayılan 2 dk) uzun süren yavaşlamalar ile çekirdek OOM olayları otomatik kaydedilir ve varsayılan olarak 30 gün saklanır (Ayarlar'dan değiştirilebilir).",
        "Bir bildirim kanalı seçiliyse yavaşlama açıldığında suçlusuyla birlikte telefonunuza bildirim gelir.",
        "Her saat başı en çok CPU, RAM ve disk kullanan ilk 5 servis ile disk dolma eğilimi özetlenir.",
        "Genel Bakış grafiğinde son 1 saatin herhangi bir anına tıklayarak o an çalışan ilk 5 işlemi görebilirsiniz.",
        "Disk kullanımı servis/konteyner düzeyinde (cgroup v2) ölçülür; hangi klasörün yer kapladığını görmek için [[#system|Sistem]] sayfasındaki Yer kaplayanlar aracını kullanabilirsiniz.",
      ]),
      HH("İşlem sonlandırma ve öncelik korumaları"),
      P("Panelden sistemin çalışması için kritik olan işlemler (systemd, sshd, dockerd, panelin kendisi ve çekirdek iş parçacıkları) sonlandırılamaz ve önceliği değiştirilemez. Diğer işlemlerde parola doğrulamasıyla işlemci önceliğini (nice) düşürebilirsiniz; işlem Etkinlik günlüğüne yazılır."),
    ] },
];

/* ---------- baglantilar: metinde [[kimlik|yazi]] ya da otomatik eslesen ifadeler tiklanir ---------- */
/* Hedef: rehber kimligi, ya da "#sayfa" (bir panel sayfasi). Otomatik eslesmeler her metin parcasinda hedef basina bir kez uygulanir. */
const PAGE_NAMES = [["overview", "Genel Bakış", "Overview"], ["monitors", "Çalışma Durumu", "Uptime"], ["network", "Ağ", "Network"], ["system", "Sistem", "System"], ["tasks", "Görevler", "Tasks"], ["security", "Güvenlik", "Security"],
  ["audit", "Etkinlik", "Activity"], ["servers", "Sunucular", "Servers"], ["services", "Servisler", "Services"], ["apps", "Uygulamalar", "Apps"], ["updates", "Güncellemeler", "Updates"],
  ["terminal", "Terminal", "Terminal"], ["screen", "Uzak Ekran", "Remote Screen"], ["files", "Dosyalar", "Files"], ["backups", "Yedekler", "Backups"], ["settings", "Ayarlar", "Settings"]];
const WORD = "[\wçğıöşüÇĞİÖŞÜ]*";
const AUTO_LINKS = [
  ...PAGE_NAMES.map(([id, trn, en]) => [new RegExp(`${trn} sayfa${WORD}|${en} page`), "#" + id]),
  [/Sertifika güveni|Sertifika rehberi\w*|Certificate trust/, "sertifika"], [/Yedekleme ve geri yükleme|Backup and restore/, "yedekleme"], [/Tailscale rehberi|Tailscale guide/, "tailscale"],
  [/RDP rehberi|RDP guide/, "rdp"], [/Hesap yönetimi|Account management/, "hesap"], [/Sözlük|Glossary/, "sozluk"], [/Sorun giderme|Troubleshooting/, "sorun"],
];
function helpGo(id, noPush) {
  if (!GUIDES.some((g) => g.id === id)) return;
  if (!noPush && helpCur && helpCur !== id) helpHist.push(helpCur);
  helpCur = id; const g = GUIDES.find((x) => x.id === id); if (g) helpTab = g.group === "easy" ? "easy" : "tech";
  if (location.hash !== "#help") { location.hash = "#help"; return; }   // route() PAGES.help'i cagirir
  renderHelp(id, $("#helpSearch").value); scrollTo(0, 0);
}
function linkNode(target, label) {
  if (target[0] === "#") return h("a", { class: "xref", href: target }, label);
  return h("a", { class: "xref", href: "#help", onclick: (e) => { e.preventDefault(); helpGo(target); } }, label);
}
function autoLink(t, used) {
  let best = null;
  for (const [re, target] of AUTO_LINKS) {
    if (used.has(target) || (target[0] !== "#" && !GUIDES.some((g) => g.id === target))) continue;
    const m = re.exec(t); if (m && (!best || m.index < best.m.index)) best = { m, target };
  }
  if (!best) return [t];
  used.add(best.target);
  const { m, target } = best;
  return [t.slice(0, m.index), linkNode(target, m[0]), ...autoLink(t.slice(m.index + m[0].length), used)].filter((x) => x !== "");
}
function richText(str) {
  const s = fillTok(str), out = [], used = new Set(), re = /\[\[([a-z0-9#-]+)\|([^\]]+)\]\]/g;
  let last = 0, m;
  while ((m = re.exec(s))) { if (m.index > last) out.push(...autoLink(s.slice(last, m.index), used)); out.push(linkNode(m[1], m[2])); used.add(m[1]); last = re.lastIndex; }
  if (last < s.length) out.push(...autoLink(s.slice(last), used));
  return out;
}

/* ---------- render ---------- */
let helpCur = null, helpTab = "easy";
const helpHist = [];   // geri tusu icin: gezilen rehberlerin kimlikleri
function copyButton(code) {
  const btn = h("button", { class: "btn ghost small copy", type: "button", title: "Kopyala", "aria-label": "Kopyala", onclick: async () => {
    try { await navigator.clipboard.writeText(code); toast("Kopyalandı"); btn.replaceChildren(iconSvg("check", 16)); setTimeout(() => btn.replaceChildren(iconSvg("copy", 16)), 1400); } catch { toast("Kopyalanamadı"); } } }, iconSvg("copy", 16));
  return btn;
}
/* Cevap " • " ile bolunmusse her parca ayri paragraf olur; "Etiket:" ile baslayanlarin etiketi kalin yazilir. */
function qaParas(a) {
  const parts = a.split(" • ");
  return parts.map((t) => { const m = parts.length > 1 && /^([^:]{1,40}):\s+([\s\S]*)$/.exec(t); return h("p", {}, ...(m ? [h("b", {}, m[1] + ": "), ...richText(m[2])] : richText(t))); });
}
function renderBlock(b) {
  switch (b.t) {
    case "p": return h("p", {}, ...richText(b.text));
    case "h": return h("h3", { class: "doc-h" }, fillTok(b.text));
    case "ul": return h("ul", { class: "list" }, ...b.items.map((x) => h("li", {}, ...richText(x))));
    case "steps": return h("ol", { class: "steps" }, ...b.items.map((x) => h("li", {}, h("span", {}, ...richText(x)))));
    case "dl": return h("div", { class: "dl" }, ...b.items.map(([k, v]) => h("div", { class: "dl-r" }, h("b", {}, fillTok(k)), h("span", {}, ...richText(v)))));
    case "qa": return h("div", { class: "qa" }, ...b.items.map(([q, a]) => h("details", {}, h("summary", {}, fillTok(q)), ...qaParas(a))));
    case "code": { const code = fillTok(b.text); return h("div", { class: "codewrap" }, copyButton(code), h("pre", { class: "code" }, document.createTextNode(code))); }
    case "note": return h("div", { class: "callout note" }, h("b", {}, "Not"), h("span", {}, ...richText(b.text)));
    case "warn": return h("div", { class: "callout warn" }, h("b", {}, "Dikkat"), h("span", {}, ...richText(b.text)));
    case "img": return h("figure", { class: "fig" }, DIAGRAMS[b.fn](), h("figcaption", {}, fillTok(b.cap)));
    case "svc": return h("div", { class: "svc-help" }, svcTile(b.id, b.name), h("div", {}, h("b", {}, b.name), h("div", { class: "muted" }, ...richText(b.text))));
    default: return null;
  }
}
function guideText(g) { return (g.title + " " + g.tags + " " + g.blocks.map((b) => (b.text || "") + (b.items ? b.items.map((x) => (Array.isArray(x) ? x.join(" ") : x)).join(" ") : "")).join(" ")).toLocaleLowerCase(LANG); }
function renderHelp(id, q) {
  const all = q ? GUIDES.filter((g) => guideText(g).includes(q.toLocaleLowerCase(LANG))) : GUIDES.filter((g) => (g.group || "tech") === helpTab);
  const list = all;
  const GROUP_TITLE = { easy: LANG === "en" ? "Simple guides" : "Basit anlatım", tech: LANG === "en" ? "Professional guides" : "Profesyonel anlatım" };
  const tab = (k, label, sub) => h("button", { type: "button", class: "tab" + (!q && helpTab === k ? " on" : ""), "aria-pressed": !q && helpTab === k ? "true" : "false",
    onclick: () => { helpTab = k; helpHist.length = 0; const first = GUIDES.find((g) => (g.group || "tech") === k); $("#helpSearch").value = ""; helpCur = first ? first.id : helpCur; renderHelp(helpCur, ""); scrollTo(0, 0); } }, h("b", {}, label), h("span", {}, sub));
  let lastGroup = null;
  $("#helpToc").replaceChildren(
    h("div", { class: "tabs", role: "group" }, tab("easy", LANG === "en" ? "Simple" : "Basit", LANG === "en" ? "for everyone" : "herkes için"), tab("tech", LANG === "en" ? "Professional" : "Profesyonel", LANG === "en" ? "technical detail" : "teknik ayrıntı")),
    ...list.flatMap((g) => {
      const grp = g.group || "tech";
      const head = q && grp !== lastGroup ? [h("div", { class: "toc-h" }, GROUP_TITLE[grp] || "")] : []; lastGroup = grp;
      return [...head, h("a", { href: "#help", class: g.id === id ? "active" : "", onclick: (e) => { e.preventDefault(); helpGo(g.id); } }, g.title)];
    }),
    list.length ? null : h("p", { class: "muted small" }, "Sonuç yok."));
  const g = list.find((x) => x.id === id) || list[0];
  const back = helpHist.length ? h("button", { class: "btn ghost small help-back", type: "button", onclick: () => { helpGo(helpHist.pop(), true); } }, iconSvg("back", 16), h("span", {}, LANG === "en" ? "Back" : "Geri")) : null;
  $("#helpBody").replaceChildren(...(g ? [back, h("h2", {}, g.title), ...g.blocks.map(renderBlock)] : [h("p", { class: "muted" }, "Aramanızla eşleşen rehber bulunamadı.")]));
}
PAGES.help = () => { if (!helpCur) helpCur = GUIDES.find((g) => (g.group || "tech") === helpTab).id; renderHelp(helpCur, $("#helpSearch").value); };
$("#helpSearch").addEventListener("input", (e) => { const q = e.target.value; renderHelp(helpCur, q); });
