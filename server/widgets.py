"""NextLoom - servis kartlarinda canli bilgi (widget): uygulamanin kendi API'sinden birkac sayi okur.

Yalnizca okur. Adres kullanicidan alinmaz: her uygulamaya sunucunun kendi 127.0.0.1 portundan (compose'daki
"127.0.0.1:PORT") gidilir; boylece bu uc baska bir adrese istek attirmak icin kullanilamaz.
Kimlik bilgileri config/widgets.json'da (0600) durur ve tarayiciya hic gonderilmez; yalnizca "girildi" bilgisi gider.
Giris bilgisi reddedilince ayni bilgiyle bir daha denenmez (qBittorrent gibi uygulamalar tekrar eden hatali
giriste adresi engeller); bilgi degisince yeniden denenir.
"""
import asyncio
import hashlib
import json
import re
import secrets
import time

try:
    from aiohttp import BasicAuth, ClientError, ClientSession, ClientTimeout, CookieJar, web
except ImportError:  # saf islevler aiohttp olmadan da test edilir
    BasicAuth = ClientError = ClientSession = ClientTimeout = CookieJar = web = None  # type: ignore[assignment]

import features as F

FILE = "widgets.json"
TTL = 25            # saniye: kartlar 6 sn'de bir yenilenir, uygulamalar bu kadar sik sorulmaz
TIMEOUT = 6
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


class AuthError(Exception):
    """Uygulama giris bilgisini kabul etmedi."""


class BadReply(Exception):
    """Uygulamanin cevabi beklenen bicimde degil."""


def item(k: str, en: str, v, unit: str | None = None, of=None) -> dict:
    """Kartta tek satir: Turkce ve Ingilizce etiket, sayi, birim (bytes | bps | None), istege bagli 'of' (a / b)."""
    out = {"k": k, "en": en, "v": v}
    if unit:
        out["u"] = unit
    if of is not None:
        out["of"] = of
    return out


def _int(v) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise BadReply("sayi degil")
    return int(v)


# ---------------------------------------------------------------- cevaplari yorumlayan saf islevler
def parse_adguard(stats: dict) -> list:
    q, b = _int(stats.get("num_dns_queries")), _int(stats.get("num_blocked_filtering"))
    return [item("Sorgu", "Queries", q), item("Engellenen", "Blocked", b), item("Engelleme oranı", "Blocked share", round(b * 100 / q, 1) if q else 0, "%")]


def parse_jellyfin(counts: dict, sessions: list) -> list:
    playing = sum(1 for s in sessions if isinstance(s, dict) and s.get("NowPlayingItem"))
    return [item("Film", "Movies", _int(counts.get("MovieCount"))), item("Dizi", "Series", _int(counts.get("SeriesCount"))),
            item("İzleniyor", "Playing", playing)]


def parse_qbittorrent(transfer: dict, downloading: list) -> list:
    return [item("İndirme", "Download", _int(transfer.get("dl_info_speed")), "bps"),
            item("Yükleme", "Upload", _int(transfer.get("up_info_speed")), "bps"),
            item("İnen", "Downloading", len(downloading))]


def parse_syncthing(connections: dict, folders: list) -> list:
    devs = connections.get("connections")
    if not isinstance(devs, dict) or not isinstance(folders, list):
        raise BadReply("syncthing")
    up = sum(1 for d in devs.values() if isinstance(d, dict) and d.get("connected"))
    return [item("Bağlı cihaz", "Connected devices", up, of=len(devs)), item("Klasör", "Folders", len(folders))]


KUMA_RE = re.compile(r"^monitor_status\{[^}]*\}\s+([0-9.]+)\s*$", re.M)


def parse_kuma(metrics: str) -> list:
    """Uptime Kuma /metrics: monitor_status 1 ayakta, 0 cokmus, 2 bekliyor, 3 bakimda."""
    vals = [float(v) for v in KUMA_RE.findall(metrics)]
    if not vals and "monitor_status" not in metrics:
        raise BadReply("metrics")
    return [item("Ayakta", "Up", sum(1 for v in vals if v == 1), of=len(vals)), item("Çökmüş", "Down", sum(1 for v in vals if v == 0))]


def parse_immich(stats: dict) -> list:
    return [item("Fotoğraf", "Photos", _int(stats.get("photos"))), item("Video", "Videos", _int(stats.get("videos"))),
            item("Boyut", "Size", _int(stats.get("usage")), "bytes")]


def parse_paperless(stats: dict) -> list:
    return [item("Belge", "Documents", _int(stats.get("documents_total"))), item("Gelen kutusu", "Inbox", _int(stats.get("documents_inbox") or 0))]


def parse_mealie(stats: dict) -> list:
    return [item("Tarif", "Recipes", _int(stats.get("totalRecipes"))), item("Kategori", "Categories", _int(stats.get("totalCategories") or 0))]


def parse_audiobookshelf(libs: list) -> list:
    """libs: [(mediaType, stats)]; kitaplar ve podcastler ayri sayilir, sure saat olarak."""
    books = pods = 0
    secs = 0.0
    for media, st in libs:
        if not isinstance(st, dict):
            raise BadReply("abs")
        n = _int(st.get("totalItems") or 0)
        if media == "podcast":
            pods += n
        else:
            books += n
        secs += float(st.get("totalDuration") or 0)
    out = [item("Kitap", "Books", books)]
    if pods:
        out.append(item("Podcast", "Podcasts", pods))
    out.append(item("Süre (saat)", "Hours", round(secs / 3600)))
    return out


def parse_grocy(stock: list, volatile: dict) -> list:
    if not isinstance(stock, list) or not isinstance(volatile, dict):
        raise BadReply("grocy")
    n = lambda k: len(volatile.get(k) or [])  # noqa: E731
    return [item("Stokta", "In stock", len(stock)), item("Tarihi yaklaşan", "Due soon", n("due_products")),
            item("Süresi geçmiş", "Expired", n("overdue_products") + n("expired_products")), item("Eksik", "Missing", n("missing_products"))]


def _subsonic(reply: dict) -> dict:
    r = reply.get("subsonic-response") if isinstance(reply, dict) else None
    if not isinstance(r, dict):
        raise BadReply("subsonic")
    if r.get("status") != "ok":
        if (r.get("error") or {}).get("code") in (40, 41, 44):   # yanlis kullanici/parola, belirtec
            raise AuthError()
        raise BadReply("subsonic")
    return r


def parse_navidrome(scan: dict, playing: dict) -> list:
    count = _int((_subsonic(scan).get("scanStatus") or {}).get("count"))
    entries = (_subsonic(playing).get("nowPlaying") or {}).get("entry") or []
    return [item("Şarkı", "Songs", count), item("Çalınıyor", "Playing", len(entries) if isinstance(entries, list) else 1)]


def parse_gitea(total: str | None, notes: dict) -> list:
    if total is None or not total.isdigit():
        raise BadReply("gitea")
    return [item("Depo", "Repositories", int(total)), item("Bildirim", "Notifications", _int(notes.get("new")))]


def parse_linkding(all_: dict, unread: dict) -> list:
    return [item("Yer imi", "Bookmarks", _int(all_.get("count"))), item("Okunmamış", "Unread", _int(unread.get("count")))]


def parse_changedetection(watches: dict) -> list:
    if not isinstance(watches, dict):
        raise BadReply("watch")
    fresh = sum(1 for w in watches.values() if isinstance(w, dict) and w.get("viewed") is False)
    return [item("İzlenen", "Watched", len(watches)), item("Yeni değişiklik", "New changes", fresh)]


def syncthing_key(config_xml: str) -> str:
    m = re.search(r"<apikey>([A-Za-z0-9_-]{8,128})</apikey>", config_xml)
    return m.group(1) if m else ""


def subsonic_auth(user: str, password: str, salt: str | None = None) -> dict:
    """Subsonic belirteci: parola acik gitmez, md5(parola + tuz)."""
    salt = salt or secrets.token_hex(6)
    return {"u": user, "t": hashlib.md5((password + salt).encode()).hexdigest(), "s": salt, "v": "1.16.1", "c": "nextloom", "f": "json"}


# ---------------------------------------------------------------- uygulamalar
class Client:
    """Tek uygulamaya 127.0.0.1:PORT uzerinden istek: 401/403 AuthError, baglanti hatasi ClientError."""

    def __init__(self, session, port: int):
        self.s, self.base = session, f"http://127.0.0.1:{port}"

    async def _req(self, method, path, kind="json", **kw):
        async with self.s.request(method, self.base + path, allow_redirects=False, **kw) as r:
            if r.status in (401, 403):
                raise AuthError()
            if r.status >= 300:
                raise BadReply(f"HTTP {r.status}")
            body = await r.text()
            if kind == "text":
                return body
            try:
                data = json.loads(body)
            except ValueError:
                raise BadReply("json") from None
            return (r.headers, data) if kind == "headers" else data

    async def json(self, path, **kw):
        return await self._req("GET", path, **kw)

    async def text(self, path, **kw):
        return await self._req("GET", path, kind="text", **kw)

    async def with_headers(self, path, **kw):
        return await self._req("GET", path, kind="headers", **kw)

    async def post_text(self, path, **kw):
        return await self._req("POST", path, kind="text", **kw)


async def f_adguard(c, cfg):
    return parse_adguard(await c.json("/control/stats", auth=BasicAuth(cfg["user"], cfg["password"])))


async def f_jellyfin(c, cfg):
    h = {"X-Emby-Token": cfg["key"]}
    return parse_jellyfin(await c.json("/Items/Counts", headers=h), await c.json("/Sessions", headers=h))


async def f_qbittorrent(c, cfg):
    if cfg.get("user"):   # bos birakilirsa yerel agdan girissiz erisim acik sayilir
        reply = await c.post_text("/api/v2/auth/login", data={"username": cfg["user"], "password": cfg.get("password", "")})
        if reply.strip() != "Ok.":
            raise AuthError()
    return parse_qbittorrent(await c.json("/api/v2/transfer/info"), await c.json("/api/v2/torrents/info?filter=downloading"))


async def f_syncthing(c, cfg):
    h = {"X-API-Key": cfg["key"]}
    return parse_syncthing(await c.json("/rest/system/connections", headers=h), await c.json("/rest/config/folders", headers=h))


async def f_kuma(c, cfg):
    return parse_kuma(await c.text("/metrics", auth=BasicAuth("", cfg["key"])))


async def f_immich(c, cfg):
    return parse_immich(await c.json("/api/server/statistics", headers={"x-api-key": cfg["key"]}))


async def f_paperless(c, cfg):
    return parse_paperless(await c.json("/api/statistics/", headers={"Authorization": "Token " + cfg["key"]}))


async def f_navidrome(c, cfg):
    p = subsonic_auth(cfg["user"], cfg["password"])
    return parse_navidrome(await c.json("/rest/getScanStatus", params=p), await c.json("/rest/getNowPlaying", params=p))


async def f_gitea(c, cfg):
    h = {"Authorization": "token " + cfg["key"]}
    headers, _ = await c.with_headers("/api/v1/repos/search?limit=1", headers=h)
    return parse_gitea(headers.get("X-Total-Count"), await c.json("/api/v1/notifications/new", headers=h))


async def f_linkding(c, cfg):
    h = {"Authorization": "Token " + cfg["key"]}
    return parse_linkding(await c.json("/api/bookmarks/?limit=1", headers=h), await c.json("/api/bookmarks/?limit=1&unread=yes", headers=h))


async def f_changedetection(c, cfg):
    return parse_changedetection(await c.json("/api/v1/watch", headers={"x-api-key": cfg["key"]}))


async def f_mealie(c, cfg):
    return parse_mealie(await c.json("/api/admin/about/statistics", headers={"Authorization": "Bearer " + cfg["key"]}))


async def f_audiobookshelf(c, cfg):
    h = {"Authorization": "Bearer " + cfg["key"]}
    libs = (await c.json("/api/libraries", headers=h)).get("libraries")
    if not isinstance(libs, list):
        raise BadReply("abs")
    out = []
    for lib in libs[:10]:
        if not isinstance(lib, dict) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(lib.get("id", ""))):
            raise BadReply("abs")
        out.append((lib.get("mediaType"), await c.json(f"/api/libraries/{lib['id']}/stats", headers=h)))
    return parse_audiobookshelf(out)


async def f_grocy(c, cfg):
    h = {"GROCY-API-KEY": cfg["key"]}
    return parse_grocy(await c.json("/api/stock", headers=h), await c.json("/api/stock/volatile", headers=h))


USER = {"id": "user", "label": "Kullanıcı adı", "en": "Username", "secret": False}
PASS = {"id": "password", "label": "Parola", "en": "Password", "secret": True}


def KEY(label="API anahtarı", en="API key"):
    return {"id": "key", "label": label, "en": en, "secret": True}


# uygulama kimligi -> okuyucu, gereken alanlar, anahtarin nereden alinacagi (Turkce, Ingilizce)
KINDS = {
    "adguardhome": {"fetch": f_adguard, "fields": [USER, PASS],
                    "help": ("AdGuard Home'a girerken kullandığınız kullanıcı adı ve parola.", "The username and password you sign in to AdGuard Home with.")},
    "jellyfin": {"fetch": f_jellyfin, "fields": [KEY()],
                 "help": ("Jellyfin'de Pano > API Anahtarları > + ile yeni bir anahtar oluşturun.", "In Jellyfin: Dashboard > API Keys > + creates a new key.")},
    "qbittorrent": {"fetch": f_qbittorrent, "fields": [dict(USER, optional=True), dict(PASS, optional=True)],
                    "help": ("qBittorrent web arayüzünün kullanıcı adı ve parolası. Yerel ağ için girişsiz erişimi açtıysanız boş bırakın.",
                             "The qBittorrent web UI username and password. Leave them empty if you allowed access without login from the local network.")},
    "syncthing": {"fetch": f_syncthing, "fields": [KEY()], "auto": "syncthing",
                  "help": ("Syncthing'de Eylemler > Ayarlar > Genel > API Anahtarı. Boş bırakırsanız panel anahtarı Syncthing'in ayar dosyasından okur.",
                           "In Syncthing: Actions > Settings > General > API Key. Leave it empty and the panel reads it from Syncthing's settings file.")},
    "uptime-kuma": {"fetch": f_kuma, "fields": [KEY()],
                    "help": ("Uptime Kuma'da Ayarlar > API Anahtarları > Anahtar ekle.", "In Uptime Kuma: Settings > API Keys > Add API Key.")},
    "immich": {"fetch": f_immich, "fields": [KEY()],
               "help": ("Immich'te yönetici hesabıyla: Hesap ayarları > API Anahtarları > Yeni API anahtarı (sunucu istatistiği izni).",
                        "In Immich, as the admin: Account Settings > API Keys > New API Key (server statistics permission).")},
    "paperless-ngx": {"fetch": f_paperless, "fields": [KEY("Belirteç (token)", "Token")],
                      "help": ("Paperless'ta sağ üstte adınız > Profilim > Kimlik doğrulama belirteci.", "In Paperless: your name at the top right > My Profile > Auth token.")},
    "navidrome": {"fetch": f_navidrome, "fields": [USER, PASS],
                  "help": ("Navidrome'a girerken kullandığınız kullanıcı adı ve parola. Parola gönderilmez, ondan üretilen tek kullanımlık bir belirteç gider.",
                           "The username and password you sign in to Navidrome with. The password is not sent, only a one-time token made from it.")},
    "gitea": {"fetch": f_gitea, "fields": [KEY("Erişim belirteci", "Access token")],
              "help": ("Gitea'da Ayarlar > Uygulamalar > Yeni belirteç oluştur (depo ve bildirim için okuma izni yeter).",
                       "In Gitea: Settings > Applications > Generate New Token (read access to repositories and notifications is enough).")},
    "linkding": {"fetch": f_linkding, "fields": [KEY("Belirteç (token)", "Token")],
                 "help": ("linkding'de Ayarlar > Entegrasyonlar > REST API belirteci.", "In linkding: Settings > Integrations > REST API token.")},
    "changedetection": {"fetch": f_changedetection, "fields": [KEY()],
                        "help": ("Changedetection'da Ayarlar > API > API anahtarı.", "In Changedetection: Settings > API > API key.")},
    "mealie": {"fetch": f_mealie, "fields": [KEY("API belirteci", "API token")],
               "help": ("Mealie'de yönetici hesabıyla: Profil > API Belirteçleri > Oluştur.", "In Mealie, as an admin: Profile > API Tokens > Generate.")},
    "audiobookshelf": {"fetch": f_audiobookshelf, "fields": [KEY("API belirteci", "API token")],
                       "help": ("Audiobookshelf'te Ayarlar > Kullanıcılar > kendi kullanıcınız > API belirteci.",
                                "In Audiobookshelf: Settings > Users > your user > API token.")},
    "grocy": {"fetch": f_grocy, "fields": [KEY()],
              "help": ("Grocy'de sağ üstteki dişli > API anahtarlarını yönet > Ekle.", "In Grocy: gear at the top right > Manage API keys > Add.")},
}
LABELS = {"adguardhome": "AdGuard Home", "jellyfin": "Jellyfin", "qbittorrent": "qBittorrent", "syncthing": "Syncthing", "uptime-kuma": "Uptime Kuma",
          "immich": "Immich", "paperless-ngx": "Paperless-ngx", "navidrome": "Navidrome", "gitea": "Gitea", "linkding": "linkding", "changedetection": "Changedetection",
          "mealie": "Mealie", "audiobookshelf": "Audiobookshelf", "grocy": "Grocy"}


def kind_of(container: str) -> str | None:
    """Konteyner adindan uygulama kimligi: temel servisler kendi adini, katalog uygulamalari hlapp-<id> adini tasir."""
    aid = container[len("hlapp-"):] if container.startswith("hlapp-") else container
    return aid if aid in KINDS else None


def ports(core) -> dict:
    """Konteyner adi -> sunucudaki 127.0.0.1 portu."""
    import basestack
    import catalog as C
    out = {sid: s["upstream"] for sid, s in basestack.SERVICES.items() if s.get("upstream")}
    for aid, st in C.load_state(core).items():
        if isinstance(st, dict) and isinstance(st.get("hostport"), int):
            out[C.svc_name(aid)] = st["hostport"]
    return out


def missing(kind: str, cfg: dict) -> bool:
    return any(not f.get("optional") and not cfg.get(f["id"]) for f in KINDS[kind]["fields"])


def signature(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()


HIST_LEN = 48       # kart basina son 48 olcum (en az 30 sn arayla: yaklasik son yarim saat-bir saat)
HIST_GAP = 30


def remember(hist: dict, name: str, items: list, now: float) -> None:
    """Ilk satirin sayisini kisa gecmise ekler (kart uzerindeki kucuk cizgi grafik icin)."""
    if not items or not isinstance(items[0].get("v"), (int, float)):
        return
    h = hist.setdefault(name, [])
    if h and now - h[-1][0] < HIST_GAP:
        return
    h.append((now, items[0]["v"]))
    del h[:-HIST_LEN]


def merge(kind: str, old: dict, values: dict) -> dict | str:
    """Formdan gelen degerler: bos gizli alan eskisini korur; hatali deger icin hata metni doner."""
    new = {}
    for f in KINDS[kind]["fields"]:
        v = values.get(f["id"], "")
        if not isinstance(v, str) or len(v) > 512 or any(ord(ch) < 32 for ch in v):
            return "Geçersiz değer."
        v = v.strip() if not f["secret"] else v
        if f["secret"] and not v:
            v = old.get(f["id"], "")
        if v:
            new[f["id"]] = v
    return new


def register(app, core):
    r = app.router
    path = core.DATA / FILE
    cache: dict = {}            # konteyner -> (zaman, imza, sonuc)
    refused: dict = {}          # konteyner -> reddedilen bilginin imzasi
    hist: dict = {}             # konteyner -> [(zaman, ilk satirin sayisi)]
    lock = asyncio.Lock()

    def load() -> dict:
        return F.read_json(path, {})

    def auto_cfg(kind: str, cfg: dict) -> dict:
        if KINDS[kind].get("auto") == "syncthing" and not cfg.get("key"):
            try:
                key = syncthing_key((F.EV / "syncthing-data" / "config" / "config.xml").read_text(encoding="utf-8", errors="replace"))
            except OSError:
                key = ""
            if key:
                return {**cfg, "key": key}
        return cfg

    async def fetch(name: str, kind: str, port: int, cfg: dict) -> dict:
        sig = signature(cfg)
        if refused.get(name) == sig:
            return {"error": "auth"}
        try:
            async with ClientSession(timeout=ClientTimeout(total=TIMEOUT), cookie_jar=CookieJar(unsafe=True)) as s:
                items = await KINDS[kind]["fetch"](Client(s, port), cfg)
            refused.pop(name, None)
            remember(hist, name, items, time.time())
            return {"items": items, "at": int(time.time())}
        except AuthError:
            refused[name] = sig
            return {"error": "auth"}
        except (BadReply, KeyError, TypeError, AttributeError):
            return {"error": "bad"}
        except (ClientError, asyncio.TimeoutError, OSError):
            return {"error": "down"}

    async def one(name: str, kind: str, state: str, port: int | None, cfg: dict, fresh: bool = False) -> dict:
        base = {"kind": kind}
        if cfg.get("off"):
            return {**base, "off": True}
        cfg = auto_cfg(kind, {k: v for k, v in cfg.items() if k != "off"})
        if missing(kind, cfg):
            return {**base, "setup": True}
        if state != "running":
            return {**base, "stopped": True}
        if not port:
            return {**base, "error": "down"}
        sig = signature(cfg)
        hit = cache.get(name)
        if not fresh and hit and hit[1] == sig and time.time() - hit[0] < TTL:
            return {**base, **hit[2]}
        res = await fetch(name, kind, port, cfg)
        cache[name] = (time.time(), sig, res)
        return {**base, **res}

    async def api_list(_request):
        ps, _ = await core.docker_state()
        state = {c.get("Names"): c.get("State", "") for c in ps}
        saved, where = load(), ports(core)
        names = [n for n in state if kind_of(n)]
        async with lock:   # ayni anda acik iki sekme uygulamayi iki kez sormasin
            res = await asyncio.gather(*(one(n, kind_of(n), state[n], where.get(n), saved.get(n) or {}) for n in names))
        out = dict(zip(names, res))
        for n, x in out.items():
            if x.get("items") and len(hist.get(n, [])) >= 3:
                x = out[n] = {**x, "hist": [v for _, v in hist[n]]}
        return web.json_response(out)

    async def api_get(request):
        name = request.match_info["name"]
        kind = kind_of(name) if NAME_RE.match(name) else None
        if not kind:
            return F.bad("Bu servis için canlı bilgi yok.", 404)
        cfg = load().get(name) or {}
        fields = [{**{k: f[k] for k in ("id", "label", "en", "secret")}, "optional": bool(f.get("optional")),
                   "set": bool(cfg.get(f["id"])), **({} if f["secret"] else {"value": cfg.get(f["id"], "")})} for f in KINDS[kind]["fields"]]
        return web.json_response({"kind": kind, "label": LABELS[kind], "fields": fields, "help": KINDS[kind]["help"],
                                  "auto": bool(KINDS[kind].get("auto")), "off": bool(cfg.get("off"))})

    async def api_set(request):
        name = request.match_info["name"]
        kind = kind_of(name) if NAME_RE.match(name) else None
        if not kind:
            return F.bad("Bu servis için canlı bilgi yok.", 404)
        try:
            b = await request.json()
        except ValueError:
            return F.bad("Geçersiz istek.")
        if not isinstance(b, dict) or not isinstance(b.get("values", {}), dict):
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, b.get("password") or "")
        saved = load()
        if b.get("clear"):
            saved.pop(name, None)
        else:
            cfg = merge(kind, saved.get(name) or {}, b.get("values") or {})
            if isinstance(cfg, str):
                return F.bad(cfg)
            if b.get("off"):
                cfg["off"] = True
            saved[name] = cfg
        F.write_json(path, saved)
        cache.pop(name, None)
        refused.pop(name, None)
        core.audit(request, "widget.ayar", f"{name}: {'silindi' if b.get('clear') else 'kaydedildi'}")
        ps, _ = await core.docker_state()
        st = next((c.get("State", "") for c in ps if c.get("Names") == name), "")
        res = await one(name, kind, st, ports(core).get(name), saved.get(name) or {}, fresh=True)
        return web.json_response({"ok": True, "result": res})

    r.add_get("/api/widgets", api_list)
    r.add_get("/api/widgets/{name}", api_get)
    r.add_post("/api/widgets/{name}", api_set)

