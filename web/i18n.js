"use strict";
/* Dil destegi: Turkce kaynak metin -> Ingilizce sozluk. Bulunamayan metin oldugu gibi (Turkce) kalir.
   Yardim rehberleri ve sunucudan gelen bazi uzun mesajlar Turkce kalir. */
const LANGS = { tr: "Türkçe", en: "English" };
let LANG = "tr";
try { LANG = localStorage.getItem("hl_lang") || ((navigator.language || "").startsWith("tr") ? "tr" : "en"); } catch { /* yok say */ }
if (!LANGS[LANG]) LANG = "tr";
document.documentElement.lang = LANG;

const EN = {
  // gezinme
  "İzleme": "Monitoring", "Yönetim": "Management", "Sistem": "System", "Genel Bakış": "Overview", "Çalışma Durumu": "Uptime", "Ağ": "Network", "Güvenlik": "Security",
  "Etkinlik": "Activity", "Servisler": "Services", "Uygulamalar": "Apps", "Terminal": "Terminal", "Uzak Ekran": "Remote Screen", "Dosyalar": "Files", "Yedekler": "Backups",
  "Ayarlar": "Settings", "Yardım": "Help", "Daha": "More", "Çıkış": "Log out", "Çıkış yap": "Log out", "Giriş yap": "Log in", "Parola": "Password", "Panel parolanızı girin.": "Enter your panel password.",
  "Bu bilgisayar": "This computer", "Uzak Masaüstü (RDP)": "Remote Desktop (RDP)", "Ağ sürücüsünü bağla": "Map network drive", "Sunucuyu uyandır": "Wake the server",
  // ortak
  "Vazgeç": "Cancel", "Onayla": "Confirm", "Kaydet": "Save", "Kapat": "Close", "Sil": "Delete", "Ekle": "Add", "Yenile": "Refresh", "Tamam": "OK", "Başlat": "Start", "Durdur": "Stop",
  "Yeniden başlat": "Restart", "Aç": "Open", "Loglar": "Logs", "Kaldır": "Remove", "Kur": "Install", "Oluştur": "Create", "Bağlan": "Connect", "Tekrar dene": "Try again", "Değiştir": "Change",
  "çalışıyor": "running", "durdu": "stopped", "durduruldu": "stopped", "işleniyor": "working", "yok": "missing", "çevrimiçi": "online", "yanıt yok": "no response", "bekleniyor": "waiting",
  "Yükleniyor...": "Loading...", "Veri alınamadı.": "Could not load data.", "Başarısız": "Failed", "Hata": "Error",
  "Canlı takip (yeni satırlar anında görünür)": " Live follow (new lines appear instantly)", " Canlı takip (yeni satırlar anında görünür)": " Live follow (new lines appear instantly)",
  "İşlem tamam": "Done", "Komut gönderildi": "Command sent", "Kaydedildi": "Saved",
  // genel bakis
  "CPU ve bellek": "CPU and memory", "son 1 saat": "last hour", "Ağ trafiği": "Network traffic", "indirme / yükleme": "download / upload", "Servis özeti": "Service summary",
  "Bellek": "Memory", "Sıcaklık": "Temperature", "Disk bekleme": "Disk wait", "Wi-Fi sinyal": "Wi-Fi signal", "Çalışma süresi": "Uptime", "kablolu/yok": "wired/none",
  "İndirme": "Download", "Yükleme": "Upload", "Her 5 sn güncellenir": "Updates every 5 s", "1 saat önce": "1 hour ago", "şimdi": "now",
  // servisler
  "Sunucu kabuğu": "server shell", "sunucu kabuğu": "server shell", "Yeniden bağlan": "Reconnect", "Tam ekran": "Fullscreen",
  // dosyalar
  "Yeni klasör": "New folder", "Yükle": "Upload", "Ad": "Name", "Boyut": "Size", "Değişme": "Modified", "Adını değiştir": "Rename", "Bu klasör boş.": "This folder is empty.",
  "Yükleme bitti": "Upload finished", "İşlem başarısız": "Operation failed", "Klasör oluşturuldu": "Folder created",
  // calisma durumu
  "her 30 sn kontrol edilir": "checked every 30 s", "İzleme ekle": "Add monitor", "Sil ": "Delete ", "İzleme geçmişi de silinir.": "Monitor history is deleted too.",
  "HTTP/HTTPS adresi": "HTTP/HTTPS address", "Ping (IP veya ad)": "Ping (IP or name)", "TCP port (adres:port)": "TCP port (host:port)", "DNS çözümleme": "DNS lookup", "Tür": "Type", "Hedef": "Target",
  "Eklendi": "Added", "Eklenemedi": "Could not add", "Duraklat": "Pause", "Sürdür": "Resume", "duraklatıldı": "paused",
  "Sunucu bu hedefi her 30 saniyede bir dener ve geçmişi tutar. Hedef yanıt vermezse Genel Bakış'ta uyarı çıkar.": "The server checks this target every 30 seconds and keeps the history. If it stops responding, an alert appears on Overview.",
  // sistem
  "Sistem servisleri": "System services", "En çok kaynak kullananlar": "Top resource users", "Diskler": "Disks", "Disk sağlığı (SMART)": "Disk health (SMART)", "Son açılış/kapanışlar": "Recent boots and shutdowns",
  "Süreç": "Process", "Kullanıcı": "User", "Bellek ": "Memory ", "Bağlantı noktası": "Mount point", "Kullanılan": "Used", "Doluluk": "Usage",
  "Başarısız systemd servisleri": "Failed systemd units", "Dinlenen portlar": "Listening ports", "Güç ve batarya": "Power and battery", "Günlük": "Journal", "Günlük (log)": "Journal (log)",
  "Açılışta başlat": "Start at boot", "Açılışta başlatma": "Do not start at boot", "Açılışta kapalı": "Off at boot", "Açılışta açık": "On at boot", "Dışa açık": "Exposed", "Yalnız bu makine": "Local only",
  "Süreç adı": "Process", "Port": "Port", "Adres": "Address", "Yeniden başlatma gerekli": "Restart required", "Güncellemeler için sunucunun yeniden başlatılması gerekiyor.": "The server must be restarted to finish updates.",
  "Şebeke (AC)": "Mains (AC)", "Bağlı": "Plugged in", "Bağlı değil": "Unplugged", "Pil": "Battery", "Şarj oluyor": "Charging", "Boşalıyor": "Discharging", "Dolu": "Full",
  // ayarlar
  "Görünüm": "Appearance", "Dil": "Language", "Tema": "Theme", "Açık tema": "Light", "Koyu tema": "Dark", "Otomatik (sistem)": "Auto (system)", "Arayüz rengi": "Interface color", "Kendi rengim": "My own color", "Kırmızı": "Red", "Sarı": "Yellow", "Turkuaz": "Teal", "Gri": "Gray",
  "Seçtiğiniz renk zemini, panelleri ve duvar kağıdını da boyar. İlk daire stilin kendi rengine döner; son daireden istediğiniz rengi seçebilirsiniz.": "The color also tints the background, panels and wallpaper. The first circle goes back to the style's own color; use the last one to pick any color.", "Mavi": "Blue", "Yeşil": "Green", "Mor": "Purple", "Turuncu": "Orange", "Pembe": "Pink",
  "Görünüm stili": "Visual style", "Klasik": "Classic", "Kokpit": "Cockpit", "Mozaik": "Mosaic", "Cam": "Glass", "Defter": "Notebook", "İstasyon": "Station", "Taslak": "Blueprint", "Gözlem": "Observe", "Vitrin": "Showcase", "Tablo": "Table", "Raf": "Rack", "Pastil": "Tiles", "Stile uygun": "Match the style",
  "Yoğunluk": "Density", "Rahat": "Comfortable", "Sıkışık": "Compact", "Animasyonlar": "Animations", "Animasyon açık": "Animations on", "Animasyon kapalı": "Animations off", "Açılış sayfası": "Start page",
  "Bu tarayıcıda saklanır.": "Saved in this browser.", "Dil değişince sayfa yenilenir.": "The page reloads when the language changes.",
  "Güç": "Power", "Sunucu gücü": "Server power", "Sunucuyu kapat": "Shut down server", "Zamanlı kapatma / yeniden başlatma": "Scheduled shutdown / restart", "Dakika sonra": "Minutes from now", "Zamanla": "Schedule", "Zamanlamayı iptal et": "Cancel schedule",
  "Şimdi yeniden başlat": "Restart now", "Şimdi kapat": "Shut down now", "Panel parolası": "Panel password", "Sunucu kullanıcı parolası": "Server user password", "Samba (ağ sürücüsü) parolası": "Samba (network drive) password",
  "Oturumlar": "Sessions", "Diğer oturumları kapat": "Close other sessions", "Panel parolasını değiştir": "Change panel password", "Sunucu parolasını değiştir": "Change server password", "Samba parolasını değiştir": "Change Samba password",
  "Mevcut panel parolası": "Current panel password", "Yeni panel parolası (en az 10 karakter)": "New panel password (at least 10 characters)", "Yeni parola (tekrar)": "New password (repeat)",
  "Parolalar eşleşmiyor.": "Passwords do not match.", "Panel parolası (doğrulama)": "Panel password (confirm)", "Açık oturum sayısı": "Open sessions",
  "Oturumlar 12 saat sonra kendiliğinden kapanır.": "Sessions close on their own after 12 hours.",
  "İşlem için panel parolasını girin. Sunucu kapanırsa Wake-on-LAN ile açabilirsiniz.": "Enter the panel password. If the server shuts down you can turn it on with Wake-on-LAN.",
  "Komut gönderildi ": "Command sent ", "Zamanlandı": "Scheduled", "İptal edildi": "Cancelled", "Zamanlanmış güç işlemi yok.": "No scheduled power action.", "Zamanlanmış işlem var": "A power action is scheduled",
  // yedek, guvenlik, ag, etkinlik
  "Şimdi yedekle": "Back up now", "Yeniden tara": "Rescan", "panelde yapılan işlemler": "actions taken in the panel", "Zaman": "Time", "İşlem": "Action", "Ayrıntı": "Details",
  "Henüz kayıt yok.": "No records yet.", "Rehberlerde ara...": "Search guides...", "İçindekiler": "Contents",
  "Giriş yapıldı": "Logged in", "Başarısız giriş": "Failed login", "Çıkış yapıldı": "Logged out", "Servis başlatıldı": "Service started", "Servis durduruldu": "Service stopped", "Servis yeniden başlatıldı": "Service restarted",
  "Sunucu yeniden başlatıldı": "Server restarted", "Sunucu kapatıldı": "Server shut down", "Dosya yüklendi": "File uploaded", "Silindi": "Deleted", "Yeniden adlandırıldı": "Renamed", "Yedek alındı": "Backup created",
  // uzak ekran
  "Uzak ekran parolası": "Remote screen password", "Parolamı bilmiyorum": "I don't know the password", "Bağlanıyor...": "Connecting...",
  // uygulamalar
  "Bağlan'a basın. Sunucunun fiziksel ekranı gösterilir.": "Press Connect. The server's physical screen is shown.",
  "Bağlantı kapandı.": "Connection closed.", "Sunucuya ulaşılamıyor.": "Cannot reach the server.", "Giriş başarısız.": "Login failed.",
  "Kuruldu": "Installed", "Kurulu": "Installed", "Kuruluyor": "Installing",
};

// Sablonlu metinler: [regex, uretici]
const EN_PATTERNS = [
  [/^(\d+) \/ (\d+) çalışıyor$/, (m) => `${m[1]} / ${m[2]} running`],
  [/^(.+) durdurulsun mu\?$/, (m) => `Stop ${m[1]}?`],
  [/^(.+) yeniden başlatılsın mı\?$/, (m) => `Restart ${m[1]}?`],
  [/^(.+) silinsin mi\?$/, (m) => `Delete ${m[1]}?`],
  [/^(.+) kurulsun mu\?$/, (m) => `Install ${m[1]}?`],
  [/^(.+) kaldırılsın mı\?$/, (m) => `Remove ${m[1]}?`],
  [/^(.+) logları$/, (m) => `${m[1]} logs`],
  [/^(.+): işlem tamam$/, (m) => `${m[1]}: done`],
  [/^Hata: (.+)$/, (m) => `Error: ${m[1]}`],
  [/^(\d+) oturum kapatıldı$/, (m) => `${m[1]} session(s) closed`],
  [/^%(\d+) erişilebilir$/, (m) => `${m[1]}% reachable`],
  [/^ort\. (\d+) ms$/, (m) => `avg ${m[1]} ms`],
  [/^(.+) boş \/ (.+)$/, (m) => `${m[1]} free / ${m[2]}`],
  [/^yük (.+)$/, (m) => `load ${m[1]}`],
  [/^(\d+) saat$/, (m) => `${m[1]} h`],
];

// Sunucudan gelen Ingilizce teknik metinler (docker/systemd) Turkce modda Turkceye cevrilir
const TR_FROM_EN = {
  running: "çalışıyor", exited: "kapandı", restarting: "yeniden başlıyor", paused: "duraklatıldı", created: "oluşturuldu", dead: "ölü", healthy: "sağlıklı", unhealthy: "sağlıksız",
  active: "etkin", inactive: "etkin değil", failed: "başarısız", activating: "başlıyor", PASSED: "GEÇTİ", FAILED: "KALDI", unknown: "bilinmiyor", online: "çevrimiçi", offline: "çevrimdışı",
};
const UNIT_TR = { second: "saniye", seconds: "saniye", minute: "dakika", minutes: "dakika", hour: "saat", hours: "saat", day: "gün", days: "gün", week: "hafta", weeks: "hafta", month: "ay", months: "ay", About: "Yaklaşık", "About an hour": "Yaklaşık 1 saat" };
const TR_PATTERNS = [
  [/^Up (?:About an? |Less than a |(\d+) )?(second|minute|hour|day|week|month)s?(?: ago)?(?: \((healthy|unhealthy|health: starting)\))?$/, (m) => `${m[1] || "1"} ${UNIT_TR[m[2]]} çalışıyor${m[3] ? " (" + (TR_FROM_EN[m[3]] || "başlıyor") + ")" : ""}`],
  [/^Exited \((\d+)\) (?:About an? |Less than a |(\d+) )?(second|minute|hour|day|week|month)s? ago$/, (m) => `Kapandı (${m[1]}), ${m[2] || "1"} ${UNIT_TR[m[3]]} önce`],
  [/^Restarting \((\d+)\) .*$/, (m) => `Yeniden başlıyor (${m[1]})`],
  [/^Created$/, () => "Oluşturuldu"], [/^Paused$/, () => "Duraklatıldı"],
];

// Sunucu/Docker/systemd durum kelimesini (yalnizca durum alanlarinda) cevirir
const trw = (s) => (LANG === "tr" && typeof s === "string" && TR_FROM_EN[s] !== undefined ? TR_FROM_EN[s] : s);

function tr(s) {
  if (typeof s !== "string" || !s) return s;
  const t = s.trim(); if (!t) return s;
  const lead = s.slice(0, s.length - s.trimStart().length), trail = s.slice(s.trimEnd().length);
  if (LANG === "tr") {   // yalnizca Docker'in Ingilizce durum cumleleri ("Up 2 hours") cevrilir; tek kelimeler trw() ile acikca cevrilir
    for (const [re, f] of TR_PATTERNS) { const m = re.exec(t); if (m) return lead + f(m) + trail; }
    return s;
  }
  const hit = EN[s]; if (hit !== undefined) return hit;
  if (EN[t] !== undefined) return lead + EN[t] + trail;
  for (const [re, f] of EN_PATTERNS) { const m = re.exec(t); if (m) return lead + f(m) + trail; }
  return s;
}

// Statik HTML metinlerini ve placeholder/title degerlerini cevir
function translateStatic(root) {
  if (LANG === "tr") return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = []; while (w.nextNode()) nodes.push(w.currentNode);
  for (const n of nodes) { const v = n.nodeValue; if (!v.trim()) continue; const o = tr(v); if (o !== v) n.nodeValue = o; else { const lead = v.match(/^\s*/)[0], trail = v.match(/\s*$/)[0], c = tr(v.trim()); if (c !== v.trim()) n.nodeValue = lead + c + trail; } }
  root.querySelectorAll("[placeholder],[title],[aria-label]").forEach((e) => { for (const a of ["placeholder", "title", "aria-label"]) if (e.hasAttribute(a)) e.setAttribute(a, tr(e.getAttribute(a))); });
}
function setLang(l) { try { localStorage.setItem("hl_lang", l); } catch { /* yok say */ } location.reload(); }

// textContent atamalari da (h() disindaki dinamik metinler) cevrilsin
{
  const d = Object.getOwnPropertyDescriptor(Node.prototype, "textContent");
  Object.defineProperty(Node.prototype, "textContent", { get: d.get, configurable: true, set(v) { d.set.call(this, typeof v === "string" && v.length < 600 ? tr(v) : v); } });
}
