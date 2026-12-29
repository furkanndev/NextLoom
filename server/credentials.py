"""NextLoom - servis parolalari ve cihaz sertifikasi: panelden parola sifirlama (Gitea, Filebrowser, qBittorrent) ve digerleri icin yonlendirme.

Her uygulama parolasini kendi veritabaninda tutar; panel yalnizca guvenilir bir komut satiri/yapilandirma yolu olanlari degistirir.
Yeni parola hicbir yere (gunluk dahil) yazilmaz. Islem icin panel parolasi yeniden dogrulanir.
"""
import base64
import hashlib
import os
import re
import secrets

from aiohttp import web

import features as F

USER_RE = re.compile(r"^[A-Za-z0-9_.@-]{1,64}$")

# Desteklenmeyen uygulamalar icin: parola nerede degisir
MANUAL = {
    "vaultwarden": "Ana parola yalnızca Vaultwarden'ın kendi arayüzünde (Hesap ayarları > Güvenlik) değiştirilebilir; sunucu bunu bilmez. Yönetici paneli için ADMIN_TOKEN compose dosyasındadır.",
    "jellyfin": "Jellyfin'i açın: sağ üstte profil simgesi > Profil > Parola.",
    "portainer": "Portainer'ı açın: sol altta kullanıcı adınız > Account > Change password.",
    "open-webui": "Open WebUI'yi açın: sol altta adınız > Ayarlar > Hesap > Parolayı değiştir.",
    "syncthing": "Syncthing'i açın: Eylemler > Ayarlar > Arayüz > GUI Kimlik Doğrulama Kullanıcısı/Parolası.",
    "uptime-kuma": "Uptime Kuma'yı açın: sağ üstte profil > Ayarlar > Güvenlik > Parolayı değiştir.",
    "adguardhome": "AdGuard Home'i açın: Ayarlar > Genel ayarlar sayfasında yönetici kullanıcı/parola yoktur; giriş parolası AdGuardHome.yaml dosyasındaki users bölümünde (bcrypt) durur. Değiştirmek için bu bölümü yeni bir bcrypt karmasıyla güncelleyip servisi yeniden başlatın (Yardım > Hesap yönetimi).",
    "tailscale": "Tailscale'in parolası yoktur; hesabınıza tarayıcıdan giriş yapılır (tailscale.com).",
    "vault-sync": "Bu servisin ayrı bir parolası yoktur.",
    "caddy": "Caddy'nin parolası yoktur.",
}
GENERIC = "Bu uygulamanın parolası kendi arayüzünde (profil veya ayarlar sayfası) değiştirilir; panel bu uygulamanın veritabanına güvenli biçimde ulaşamıyor."


def qb_hash(pw: str) -> str:
    """qBittorrent WebUI parola karmasi (PBKDF2-HMAC-SHA512, 100000 tur, 16 bayt tuz)."""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha512", pw.encode(), salt, 100000, dklen=64)
    return '@ByteArray(%s:%s)' % (base64.b64encode(salt).decode(), base64.b64encode(dk).decode())


def qb_set_password(conf: str, pw: str) -> str:
    """qBittorrent.conf metninde WebUI parola satirini yerine koyar (yoksa [Preferences] altina ekler)."""
    line = 'WebUI\\Password_PBKDF2="%s"' % qb_hash(pw)
    if re.search(r"^WebUI\\Password_PBKDF2=", conf, re.M):
        return re.sub(r"^WebUI\\Password_PBKDF2=.*$", lambda m: line, conf, flags=re.M)
    if "[Preferences]" in conf:
        return conf.replace("[Preferences]", "[Preferences]\n" + line, 1)
    return conf.rstrip("\n") + "\n[Preferences]\n" + line + "\n"


def register(app, core):
    r = app.router
    audit = core.audit

    async def exists(name: str) -> bool:
        return await core.known_container(name)

    async def info(request):
        """Her konteyner icin parola degistirme yontemi: 'panel' (panelden) ya da 'manual' (yonlendirme metni)."""
        out = {"samba": {"mode": "samba"}, "qbittorrent": {"mode": "panel", "user": False}}
        out["hlapp-gitea"] = {"mode": "panel", "user": True}
        out["hlapp-filebrowser"] = {"mode": "panel", "user": True, "min": 12}
        for k, v in MANUAL.items():
            out[k] = {"mode": "manual", "hint": v}
        return web.json_response({"services": out, "generic": GENERIC})

    async def change(request):
        name = request.match_info["name"]
        b = await request.json()
        await F.reauth(core, request, str(b.get("panel_password", "")))
        if name not in ("qbittorrent", "hlapp-gitea", "hlapp-filebrowser") or not await exists(name):
            return F.bad("Bu servisin parolası panelden değiştirilemez.", 400)
        new = b.get("new", "")
        err = F.valid_new_password(new, 12 if name == "hlapp-filebrowser" else 8)
        if err:
            return F.bad(err)
        user = str(b.get("user", "") or "")
        if name != "qbittorrent" and not USER_RE.match(user):
            return F.bad("Kullanıcı adı geçersiz.")

        if name == "hlapp-gitea":
            rc, out = await F.sh("docker", "exec", "-u", "git", name, "gitea", "admin", "user", "change-password", "--username", user,
                                 "--password", new, "--must-change-password=false", timeout=60, mut=True)
        elif name == "hlapp-filebrowser":
            # Veritabani calisirken kilitli: konteyneri durdur, ayni imajla parolayi yaz, yeniden baslat.
            rc, img = await F.sh("docker", "inspect", "-f", "{{.Config.Image}}", name, timeout=10)
            img = img.strip()
            if rc != 0 or not img:
                return F.bad("Konteyner bilgisi okunamadı.", 500)
            await F.sh("docker", "stop", name, timeout=60, mut=True)
            rc, out = await F.sh("docker", "run", "--rm", "--volumes-from", name, "--entrypoint", "/bin/filebrowser", img,
                                 "users", "update", user, "--password", new, "-d", "/database/filebrowser.db", timeout=60, mut=True)
            await F.sh("docker", "start", name, timeout=60, mut=True)
        else:   # qbittorrent
            conf = F.EV / "qbittorrent-config" / "qBittorrent" / "qBittorrent.conf"
            if not conf.exists() and not F.DRYRUN:
                return F.bad("qBittorrent yapılandırması bulunamadı.", 500)
            await F.sh("docker", "stop", name, timeout=60, mut=True)   # kapanirken ayar dosyasini yeniden yazar
            try:
                if not F.DRYRUN:
                    tmp = conf.with_name(conf.name + ".tmp")
                    tmp.write_text(qb_set_password(conf.read_text(), new))
                    os.chmod(tmp, conf.stat().st_mode & 0o777)
                    tmp.replace(conf)
                rc, out = 0, ""
            except OSError as e:
                rc, out = 1, str(e)
            await F.sh("docker", "start", name, timeout=60, mut=True)
        ok = rc == 0
        audit(request, "ayar.servis_parolasi", f"{name}{(' kullanıcı ' + user) if user else ''}: {'tamam' if ok else 'hata'}")
        if not ok:
            return F.bad("Parola değiştirilemedi: " + out.replace(new, "***").strip()[-200:], 500)
        return web.json_response({"ok": True})

    # ---- Caddy kok sertifikasi (cihaza kurulum icin). Yalnizca GENEL sertifika; ozel anahtar sunucuda kalir.
    ca_path = F.EV / "caddy" / "data" / "caddy" / "pki" / "authorities" / "local" / "root.crt"

    def ca_text():
        try:
            return ca_path.read_text()
        except OSError:
            return None

    async def ca_download(request):
        txt = ca_text()
        if not txt or "BEGIN CERTIFICATE" not in txt:
            raise web.HTTPNotFound(text="Sertifika bulunamadı.")
        return web.Response(text=txt, content_type="application/x-x509-ca-cert",
                            headers={"Content-Disposition": 'attachment; filename="NextLoom-Caddy-CA.crt"'})

    async def ca_info(request):
        txt = ca_text()
        if not txt:
            return web.json_response({"ok": False})
        m = re.search(r"-----BEGIN CERTIFICATE-----(.+?)-----END CERTIFICATE-----", txt, re.S)
        try:
            der = base64.b64decode("".join(m.group(1).split()))
        except Exception:  # noqa: BLE001
            return web.json_response({"ok": False})
        fp = hashlib.sha256(der).hexdigest().upper()
        return web.json_response({"ok": True, "sha256": ":".join(fp[i:i + 2] for i in range(0, len(fp), 2))})

    # ---- servis kartlari sirasi (surukle-birak; tum cihazlarda ayni)
    async def order_get(request):
        return web.json_response({"order": F.settings(core).get("svc_order", [])})

    async def order_set(request):
        b = await request.json()
        order = b.get("order")
        if not isinstance(order, list) or len(order) > 200 or not all(isinstance(x, str) and core.CONTAINER_RE.match(x) for x in order):
            return F.bad("Geçersiz sıralama.")
        s = F.settings(core)
        s["svc_order"] = order
        F.save_settings(core, s)
        return web.json_response({"ok": True})

    # ---- diger sayfalardaki kartlarin sirasi (sayfa basina anahtar listesi)
    pages = ("stats", "overview", "monitors", "network", "system", "servers", "svcextra", "apps", "customapps", "incoming",
             "updates", "backups", "security", "settings", "tasks", "services")   # services: yalniz gizlenenler, sirasi svc_order'da

    async def cards_get(request):
        s = F.settings(core)
        return web.json_response({"orders": s.get("card_order", {}), "hidden": s.get("card_hidden", {})})

    async def cards_set(request):
        b = await request.json()
        page = b.get("page") if isinstance(b, dict) else None
        given = {setting: b[k] for k, setting in (("order", "card_order"), ("hidden", "card_hidden")) if k in b} if page in pages else {}
        if not given or not all(isinstance(v, list) and len(v) <= 200 and all(isinstance(x, str) and 0 < len(x) <= 120 for x in v) for v in given.values()):
            return F.bad("Geçersiz sıralama.")
        s = F.settings(core)
        for setting, keys in given.items():
            s[setting] = {**s.get(setting, {}), page: keys}
        F.save_settings(core, s)
        return web.json_response({"ok": True})

    r.add_get("/api/cardorder", cards_get)
    r.add_post("/api/cardorder", cards_set)
    r.add_get("/api/svcorder", order_get)
    r.add_post("/api/svcorder", order_set)
    r.add_get("/ca.crt", ca_download)
    r.add_get("/api/ca-info", ca_info)
    r.add_get("/api/svcpass", info)
    r.add_post("/api/svcpass/{name}", change)
