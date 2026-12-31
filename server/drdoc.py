"""NextLoom - felaket kurtarma belgesi: sunucunun kurulumunu ve sifirdan geri kurma adimlarini tek sayfada verir.

GET /api/dr -> yazdirilabilir HTML (script yok, butun degerler kacirilir). Parola, anahtar ya da token yazilmaz;
yalnizca nerede durduklari ve sifreli yedegin anahtarinin ayrica saklanmasi gerektigi soylenir.
"""
import html
import json
import re
import time

try:
    from aiohttp import web
except ImportError:  # Windows test ortami
    web = None  # type: ignore[assignment]

CSS = """
body{font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;color:#1d1d1b;max-width:900px;margin:24px auto;padding:0 18px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:26px 0 8px;padding-bottom:4px;border-bottom:2px solid #8a5a1f}
table{border-collapse:collapse;width:100%;margin:6px 0}th,td{border:1px solid #c9c2b6;padding:4px 7px;text-align:left;vertical-align:top}
th{background:#f1ece3}code,pre{font:12.5px ui-monospace,Consolas,monospace}pre{background:#f6f3ee;border:1px solid #ddd5c8;padding:8px;white-space:pre-wrap}
.muted{color:#6b665e}.warn{background:#fff4e0;border-left:4px solid #b8430a;padding:6px 10px}ol li{margin:4px 0}
@media print{body{margin:0;max-width:none}h2{break-after:avoid}table,pre{break-inside:avoid}.noprint{display:none}}
"""


def esc(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def table(head: list[str], rows: list[list]) -> str:
    if not rows:
        return '<p class="muted">Kayıt yok.</p>'
    th = "".join(f"<th>{esc(x)}</th>" for x in head)
    body = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def fmt_t(t) -> str:
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(t)) if t else "-"


def fmt_size(n) -> str:
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.1f} {u}" if u != "B" else f"{int(n)} B"
        n /= 1024
    return "-"


def render(d: dict) -> str:
    """d: collect() ciktisi. Saf fonksiyon (testlerde dogrudan cagrilir)."""
    lay = d.get("layout") or {}
    bk = d.get("backup") or {}
    parts = [f"<!DOCTYPE html><html lang=\"tr\"><head><meta charset=\"utf-8\"><title>{esc(d.get('host'))} - felaket kurtarma belgesi</title>"
             f"<style>{CSS}</style></head><body>",
             f"<h1>{esc(d.get('host'))} – felaket kurtarma belgesi</h1>",
             f"<p class=\"muted\">NextLoom v{esc(d.get('version'))} · hazırlanma: {esc(fmt_t(d.get('now')))} · "
             f"Yazdırın ya da PDF olarak kaydedip sunucudan AYRI bir yerde saklayın (Ctrl+P).</p>",
             '<p class="warn">Bu belgede parola ya da anahtar yoktur. Panel parolanızı, parola kasanızın ana parolasını ve '
             '(açıksa) yedek şifreleme anahtarını parola yöneticinizde ya da kâğıtta ayrıca saklayın.</p>',
             "<h2>1. Sunucu</h2>",
             table(["Bilgi", "Değer"], [
                 ["Ad", d.get("host")], ["Ev ağındaki adres (sabit IP olmalı)", d.get("ip")], ["Linux kullanıcısı", d.get("user")],
                 ["İşletim sistemi", d.get("os")], ["Panel adresi", d.get("panel_url") or f"https://{d.get('ip')}"],
                 ["Klasör düzeni", "eski (ev-sunucusu)" if lay.get("legacy") else "yeni (~/nextloom)"],
                 ["Ayarlar", lay.get("config")], ["Servisler", lay.get("services")], ["İndirilenler", lay.get("downloads")],
                 ["Fotoğraflar", lay.get("photos")], ["Yedekler", lay.get("backups")]]),
             "<h2>2. Diskler</h2>",
             table(["Aygıt", "Boyut", "Dosya sistemi", "Bağlama noktası", "UUID"], d.get("disks") or []),
             '<p class="muted">Disk değişirse UUID de değişir: /etc/fstab ve Dosyalar\'a eklenen diskleri yeni UUID ile yeniden ekleyin.</p>',
             "<h2>3. Servisler ve uygulamalar</h2>",
             table(["Ad", "Durum", "İmaj", "Port"], d.get("containers") or []),
             "<h2>4. Yerel alan adları</h2>",
             table(["Alan adı", "Hedef"], d.get("domains") or []),
             "<h2>5. Yedekler</h2>",
             table(["Bilgi", "Değer"], [
                 ["Otomatik yedek", f"açık, her gün {bk.get('auto_hour', 4):02d}:00" if bk.get("auto") else "KAPALI"],
                 ["Saklanan yedek sayısı", bk.get("retention")],
                 ["Sunucudaki yedekler", f"{bk.get('count', 0)} adet, en yenisi {bk.get('latest') or '-'} ({fmt_t(bk.get('latest_t'))}, {fmt_size(bk.get('latest_size'))})"],
                 ["Harici / uzak kopya", bk.get("remote") or "KAPALI"],
                 ["Şifreleme", "AÇIK: anahtar olmadan yedek açılamaz" if bk.get("encrypted") else "kapalı"],
                 ["Fotoğraf / medya eşitleme", bk.get("media") or "kapalı"]]),
             '<p class="muted">Fotoğraflar ve indirilenler panel yedeğine girmez. Bunların ayrı bir kopyası yoksa disk bozulunca geri gelmez.</p>',
             "<h2>6. Çalışma durumu izlemeleri ve bildirimler</h2>",
             table(["Ad", "Tür", "Hedef"], d.get("monitors") or []),
             f"<p>Bildirim kanalı: <b>{esc(d.get('notify') or 'kapalı')}</b></p>",
             "<h2>7. Sunucu tamamen giderse: sıfırdan geri kurma</h2><ol>",
             "<li>Yeni diske Linux Mint, Ubuntu ya da Debian kurun. Mümkünse aynı kullanıcı adını "
             f"(<code>{esc(d.get('user'))}</code>) kullanın; farklı olursa yollar geri yüklemede çevrilir.</li>",
             "<li>Sunucunun ekranında SSH'yi açın: <code>sudo apt install -y openssh-server</code>.</li>",
             f"<li>Router'da sunucuya eski adresini verin: <code>{esc(d.get('ip'))}</code>. Böylece cihazlarınızdaki ayarlar değişmez.</li>",
             "<li>Windows'ta NextLoom uygulamasını açın, 'Yeni sunucu kur ya da yedekten geri yükle' sihirbazını başlatın: "
             "Bağlan, Güncelle, Docker, Sabit IP, Panel adımlarını sırayla geçin.</li>",
             f"<li>Geri yükle adımında en yeni yedeği seçin (<code>{esc(bk.get('latest') or 'nextloom-YYYYMMDD-HHMMSS.tar.gz')}</code>). "
             "Yedek sunucudaki diskle birlikte gittiyse harici/uzak kopyadan alın.</li>",
             "<li>Güvenlik adımında eski güvenlik duvarı kurallarını gözden geçirip açın.</li>",
             "<li>Paneli ESKİ panel parolanızla açın; Caddy sertifikası geri geldiği için cihazlarda yeniden kurmanız gerekmez.</li>",
             f"<li>Fotoğrafları <code>{esc(lay.get('photos'))}</code>, indirilenleri <code>{esc(lay.get('downloads'))}</code> klasörüne ayrı kopyasından geri koyun.</li>",
             "<li>Bu belgedeki disk tablosuna bakıp ek diskleri takın ve Dosyalar'a yeniden ekleyin.</li></ol>",
             "<p>Panel zaten kuruluysa aynı işi Yedekler sayfasından yapabilirsiniz: <b>Yedek yükle</b> → <b>Tamamını geri yükle</b>. "
             "Elle yapmak için:</p>",
             f"<pre>bash {esc(lay.get('root') or '~/nextloom')}/app/deploy/remote/restore.sh {esc(lay.get('backups') or '~/nextloom/backups')}/"
             f"{esc(bk.get('latest') or 'nextloom-YYYYMMDD-HHMMSS.tar.gz')} --plan</pre>",
             "</body></html>"]
    return "".join(parts)


def lsblk_rows(text: str) -> list[list]:
    try:
        devs = json.loads(text).get("blockdevices") or []
    except ValueError:
        return []
    out = []

    def walk(xs, depth=0):
        for x in xs:
            if x.get("type") in ("disk", "part", "crypt", "lvm") and not str(x.get("name", "")).startswith(("loop", "zram")):
                mps = [m for m in (x.get("mountpoints") or [x.get("mountpoint")]) if m]
                out.append(["  " * depth + str(x.get("name")), x.get("size") or "", x.get("fstype") or "", ", ".join(mps), x.get("uuid") or ""])
            walk(x.get("children") or [], depth + 1)
    walk(devs)
    return out


def register(app, core):
    import catalog
    import domains
    import features as F

    async def collect(panel_url: str = "") -> dict:
        s = F.settings(core)
        lay = core.LAYOUT
        _, out = await F.sh("lsblk", "-J", "-o", "NAME,SIZE,FSTYPE,MOUNTPOINTS,UUID,TYPE", timeout=10)
        os_name = ""
        try:
            with open("/etc/os-release", encoding="utf-8") as fh:
                for ln in fh:
                    if ln.startswith("PRETTY_NAME="):
                        os_name = ln.split("=", 1)[1].strip().strip('"')
        except OSError:
            pass
        ps = await core.docker_ps()
        bl = core.list_backups() if hasattr(core, "list_backups") else []
        rem = s.get("backup_remote") or {}
        remote = ""
        if rem.get("mode") == "sftp":
            remote = f"SFTP: {rem.get('user', '')}@{rem.get('host', '')}:{rem.get('remote_dir', '')}"
        elif rem.get("mode") == "usb":
            remote = f"USB disk (UUID {rem.get('uuid', '')}), klasör {rem.get('subdir', '')}"
        ms = s.get("media_sync") or {}
        mons = core.MONITORS.items if hasattr(core, "MONITORS") else []
        ip = await catalog.lan_ip()
        return {
            "host": core.socket.gethostname(), "version": core.VERSION, "now": time.time(), "ip": ip, "panel_url": panel_url,
            "user": getattr(F, "USER", ""), "os": os_name,
            "layout": {"legacy": lay.legacy, "root": str(lay.root), "config": str(lay.config), "services": str(lay.services),
                       "downloads": str(lay.downloads), "photos": str(lay.photos), "backups": str(lay.backups)},
            "disks": lsblk_rows(out),
            "containers": sorted([[c.get("Names"), c.get("State"), c.get("Image"), c.get("Ports") or ""] for c in ps], key=lambda r: str(r[0])),
            "domains": [[x.get("domain"), x.get("service") or x.get("target") or x.get("port") or ""] for x in domains.load(core)],
            "backup": {"auto": s.get("auto_backup"), "auto_hour": int(s.get("auto_hour", 4)), "retention": s.get("retention"),
                       "count": len(bl), "latest": bl[0]["name"] if bl else "", "latest_t": bl[0]["mtime"] if bl else 0,
                       "latest_size": bl[0]["size"] if bl else 0, "remote": remote,
                       "encrypted": bool((s.get("backup_encrypt") or {}).get("enabled")),
                       "media": f"{ms.get('subdir', '')} ({', '.join(ms.get('sources') or [])})" if ms.get("uuid") else ""},
            "monitors": [[m.get("name"), m.get("type"), m.get("target")] for m in mons],
            "notify": (s.get("notify") or {}).get("kind", ""),
        }

    async def api_dr(request):
        host = request.host if re.fullmatch(r"[A-Za-z0-9.:\[\]-]{1,100}", request.host or "") else ""
        d = await collect(f"https://{host}" if host else "")   # paneli actiginiz adres (Caddy arkasinda dis port)
        core.audit(request, "sistem.dr_belgesi")
        return web.Response(text=render(d), content_type="text/html", charset="utf-8",
                            headers={"Content-Disposition": f'inline; filename="{d["host"]}-kurtarma.html"'})

    app.router.add_get("/api/dr", api_dr)
