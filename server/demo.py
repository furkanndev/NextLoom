"""NextLoom - demo modu: sahte servislerle, salt okunur panel (tanitim, ekran goruntusu, deneme).

Calistirma (gercek ayarlara dokunmamak icin ayri bir ayar klasoru sart):
    HLP_DEMO=1 HLP_DATA=/tmp/nextloom-demo python3 server/app.py
Giris parolasi HLP_DEMO_PASSWORD (yoksa "demo"). Bu parolayla acilan her oturum salt okunurdur: panel
parolasi yoktur, hicbir islem yapilamaz. Konteyner listesi ve canli bilgiler sahtedir; CPU/RAM gibi
olcumler calistigi makineden gelir.
"""
import hmac
import os
import time

try:
    from aiohttp import web
except ImportError:  # Windows test ortami
    web = None  # type: ignore[assignment]


def enabled(env=None) -> bool:
    return (os.environ if env is None else env).get("HLP_DEMO") == "1"


def password(env=None) -> str:
    return (os.environ if env is None else env).get("HLP_DEMO_PASSWORD") or "demo"


def _c(name, image, state="running", status="Up 6 days"):
    return {"Names": name, "State": state, "Status": status if state == "running" else "Exited (0) 2 hours ago", "Image": image,
            "Labels": "com.docker.compose.project=nextloom", "Ports": "", "ID": format(abs(hash(name)) % 16 ** 12, "012x")}


PS = [
    _c("caddy", "caddy:2"), _c("adguardhome", "adguard/adguardhome:latest"), _c("vaultwarden", "vaultwarden/server:latest"),
    _c("jellyfin", "jellyfin/jellyfin:10.10"), _c("qbittorrent", "lscr.io/linuxserver/qbittorrent:latest"),
    _c("syncthing", "syncthing/syncthing:latest"), _c("uptime-kuma", "louislam/uptime-kuma:1"),
    _c("portainer", "portainer/portainer-ce:latest", "exited"),
    _c("hlapp-immich", "ghcr.io/immich-app/immich-server:v3"), _c("hlapp-paperless-ngx", "ghcr.io/paperless-ngx/paperless-ngx:latest"),
    _c("hlapp-navidrome", "deluan/navidrome:latest"), _c("hlapp-linkding", "ghcr.io/sissbruecker/linkding:latest"),
]
STATS = {p["Names"]: {"Name": p["Names"], "CPUPerc": f"{(i * 7 % 13) / 10:.1f}%", "MemUsage": f"{60 + i * 37}MiB / 15.5GiB",
                      "MemPerc": f"{(60 + i * 37) / 158:.1f}%", "NetIO": "12.4MB / 3.1MB", "BlockIO": "40MB / 12MB"}
         for i, p in enumerate(PS) if p["State"] == "running"}


def widgets(now: float | None = None) -> dict:
    import widgets as W
    t = int(now or time.time())
    it = W.item
    data = {
        "adguardhome": [it("Sorgu", "Queries", 48210), it("Engellenen", "Blocked", 9312), it("Engelleme oranı", "Block rate", 19.3, "%")],
        "jellyfin": [it("Film", "Movies", 214), it("Dizi", "Series", 37), it("İzleniyor", "Playing", 1)],
        "qbittorrent": [it("İndirme", "Download", 2_400_000, "bps"), it("Yükleme", "Upload", 310_000, "bps"), it("İnen", "Downloading", 2)],
        "syncthing": [it("Bağlı cihaz", "Devices", 2, None, 3), it("Klasör", "Folders", 4)],
        "uptime-kuma": [it("Ayakta", "Up", 11), it("Çökmüş", "Down", 0)],
        "hlapp-immich": [it("Fotoğraf", "Photos", 18342), it("Video", "Videos", 611), it("Boyut", "Size", 96_000_000_000, "bytes")],
        "hlapp-paperless-ngx": [it("Belge", "Documents", 1284), it("Gelen kutusu", "Inbox", 3)],
        "hlapp-navidrome": [it("Şarkı", "Songs", 5210)],
        "hlapp-linkding": [it("Yer imi", "Bookmarks", 742), it("Okunmamış", "Unread", 18)],
    }
    out = {}
    for i, (name, items) in enumerate(data.items()):
        base = items[0]["v"]
        hist = [round(base * (1 + 0.06 * ((j * (i + 3)) % 7 - 3) / 3), 1) for j in range(24)]   # sabit, inandirici dalga
        out[name] = {"kind": W.kind_of(name), "items": items, "at": t, "hist": hist}
    return out


def apply(core) -> None:
    """app modulunu demo icin yamar. Gercek ayar klasorunu korumak icin HLP_DATA verilmemisse calismaz."""
    if not os.environ.get("HLP_DATA"):
        raise SystemExit("Demo modu için ayrı bir ayar klasörü verin: HLP_DATA=/tmp/nextloom-demo")
    pw = password()
    core.DEMO = True
    core.DATA.mkdir(parents=True, exist_ok=True)
    core.auth_configured = lambda: True
    core.check_password = lambda _pw: False        # panel parolasi yok: kimse sahip olarak giremez
    core.viewer_configured = lambda: True
    core.check_viewer = lambda p: hmac.compare_digest(str(p).encode(), pw.encode())

    async def docker_ps():
        return PS

    async def docker_state():
        return PS, STATS

    async def known_container(name):
        return any(p["Names"] == name for p in PS)

    core.docker_ps = docker_ps
    core.docker_state = docker_state
    core.known_container = known_container


def register(app, core) -> None:
    """widgets.register'dan ONCE cagrilir: ayni yoldaki ilk rota kazanir."""
    async def api_widgets(request):
        return web.json_response(widgets())

    app.router.add_get("/api/widgets", api_widgets)
