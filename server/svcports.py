"""NextLoom - bir servisin tarayicidaki adres portunu degistirme (yalniz Caddy'nin dinledigi dis port).

Gecerli port Caddyfile'dan okunur: 'reverse_proxy 127.0.0.1:<ic port>' blogunun basligi. Konteynerin ic portu ve verisi degismez.
"""
import asyncio
import json
import os
import re
import ssl

FIRST, LAST = 1024, 32767   # ustu, isletim sisteminin giden baglantilara verdigi aralik: Caddy acilirken dolu olabilir
# tarayicilarin acmayi reddettigi portlar (ERR_UNSAFE_PORT)
BROWSER_BLOCKED = {1719, 1720, 1723, 2049, 3659, 4045, 4190, 5060, 5061, 6000, 6566, *range(6665, 6670), 6679, 6697, 10080}

_BLOCK = re.compile(r"^(?P<head>[^\s#{}][^\n]*) \{\n(?P<body>.*?)^\}", re.M | re.S)
_ADDR = re.compile(r"(?P<pre>(?:https://)?(?P<ip>\d+\.\d+\.\d+\.\d+):)(?P<port>\d+)")


# ---------------------------------------------------------------- Caddyfile (saf islevler)
def _addresses(head: str) -> list:
    return [m for m in (_ADDR.fullmatch(a.strip()) for a in head.split(",")) if m]


def _proxies(body: str, upstream: int) -> bool:
    return bool(re.search(rf"^\s*reverse_proxy 127\.0\.0\.1:{upstream}(?!\d)", body, re.M))


def site_port(text: str, upstream: int) -> int | None:
    """Ic porta giden ilk <ip>:<port> blogunun dis portu."""
    for b in _BLOCK.finditer(text):
        addrs = _addresses(b["head"])
        if addrs and _proxies(b["body"], upstream):
            return int(addrs[0]["port"])
    return None


def site_ports(text: str) -> set:
    return {int(p) for b in _BLOCK.finditer(text) for p in re.findall(r":(\d+)(?=\s*(?:,|$))", b["head"])}


def site_hosts(text: str, upstream: int) -> set:
    return {a["ip"] for b in _BLOCK.finditer(text) if _proxies(b["body"], upstream) for a in _addresses(b["head"])}


def move_site(text: str, upstream: int, old: int, new: int) -> str:
    """Yalnizca bu ic porta giden bloklarin basliginda old -> new."""
    def repl(b):
        if not _proxies(b["body"], upstream):
            return b[0]
        head = ", ".join(f"{m['pre']}{new}" if m and int(m["port"]) == old else a
                         for a in (x.strip() for x in b["head"].split(",")) for m in [_ADDR.fullmatch(a)])
        return head + b[0][len(b["head"]):]
    return _BLOCK.sub(repl, text)


# ---------------------------------------------------------------- adres tasiyan diger metinler
def move_url(text: str, old: int, new: int) -> str:
    """Compose'daki 'https://<ip>:<old>' (uygulamanin kendi adresi) yeni porta gecer."""
    return re.sub(rf"(https://\d+\.\d+\.\d+\.\d+):{old}(?!\d)", rf"\g<1>:{new}", text)


def move_target(target: str, hosts: set, old: int, new: int) -> str:
    """Izleme hedefi bu servise bakiyorsa yeni porta gecer; baska adreslere dokunulmaz."""
    m = re.match(r"((?:https?://)?([^/:\s]+)):(\d+)(?!\d)", target)
    return f"{m[1]}:{new}{target[m.end():]}" if m and m[2] in hosts and int(m[3]) == old else target


def compose_ports(text: str) -> set:
    """Compose'da sunucuda acilan portlar; durmus servislerinki 'ss' ciktisinda gorunmez."""
    return {int(p) for p in re.findall(r"^\s*-\s*[\"']?(?:\d+\.\d+\.\d+\.\d+:)?(\d+):\d+(?:/(?:tcp|udp))?[\"']?\s*$", text, re.M)}


def parse_port(value) -> tuple[int, str]:
    """(port, hata)"""
    s = str(value).strip()
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{1,5}", s) or not FIRST <= int(s) <= LAST:
        return 0, f"Port {FIRST} ile {LAST} arasında bir sayı olmalı."
    if int(s) in BROWSER_BLOCKED:
        return 0, "Tarayıcılar bu portu güvenlik nedeniyle açmaz; başka bir port seçin."
    return int(s), ""


# ---------------------------------------------------------------- panel
JOB = {"state": "idle", "step": "", "name": "", "port": None}


def _json(path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def targets(core) -> dict:
    """Portu degistirilebilen servisler: konteyner adi -> {port, upstream, kind, id}. Caddyfile'da blogu olmayan listelenmez."""
    import basestack
    import catalog as C
    try:
        text = C.CADDYFILE.read_text()
    except OSError:
        return {}
    found = {sid: (s["upstream"], "base", sid) for sid, s in basestack.SERVICES.items() if s["upstream"]}
    found |= {C.svc_name(aid): (st.get("hostport"), "app", aid) for aid, st in C.load_state(core).items()}
    found |= {f"hlapp-custom-{aid}": (rec.get("hostport"), "custom", aid) for aid, rec in _json(core.DATA / "custom_apps.json").items()}
    out = {}
    for name, (upstream, kind, sid) in found.items():
        port = site_port(text, upstream) if upstream else None
        if port:
            out[name] = {"port": port, "upstream": upstream, "kind": kind, "id": sid}
    return out


async def in_use(core) -> set:
    """Yeni port olarak verilemeyecek portlar."""
    import basestack
    import catalog as C
    import features as F
    used = await C.listening_ports() | site_ports(C.CADDYFILE.read_text())
    used |= {t["upstream"] for t in targets(core).values()}
    used |= {int(os.environ.get("HLP_PUBPORT", "18000")), int(os.environ.get("HLP_PORT", "8765"))}
    for s in basestack.SERVICES.values():
        used |= {s["upstream"]} if s["upstream"] else set(s["ufw"])   # Caddy arkasinda olmayanlar (Stremio) sunucu agini kullanir
    for f in [F.EV / "docker-compose.yml", *C.APPS_DIR.glob("*/docker-compose.yml")]:
        try:
            used |= compose_ports(f.read_text(encoding="utf-8"))
        except OSError:
            pass
    return used


async def serves(ip: str, port: int, timeout: float = 30) -> bool:
    """Caddy yeni adreste HTTPS yaniti veriyor mu? (uygulama kapaliysa 502 de yanittir: port calisiyor)"""
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE   # sertifika Caddy'nin yerel otoritesinden; burada yalniz erisim denenir
    end = asyncio.get_running_loop().time() + timeout
    while True:
        w = None
        try:
            rd, w = await asyncio.wait_for(asyncio.open_connection(ip, port, ssl=ctx), 5)
            w.write(f"GET / HTTP/1.1\r\nHost: {ip}:{port}\r\nConnection: close\r\n\r\n".encode())
            await w.drain()
            if (await asyncio.wait_for(rd.read(5), 15)).startswith(b"HTTP/"):
                return True
        except (OSError, asyncio.TimeoutError):   # ssl.SSLError da OSError'dur
            pass
        finally:
            if w:
                w.close()
        if asyncio.get_running_loop().time() >= end:
            return False
        await asyncio.sleep(1)


def register(app, core):
    from aiohttp import web

    import catalog as C
    import domains
    import features as F
    editing = [0]   # su an Caddyfile'a yazabilecek istek sayisi
    task: list[asyncio.Task] = []   # gorev cop toplayiciya gitmesin

    @web.middleware
    async def one_caddy_editor(request, handler):
        """Uygulama ve alan adi islemleri de Caddyfile'i yazar; port isiyle ust uste binerse biri digerinin yazdigini siler."""
        if request.method != "POST" or not request.path.startswith(("/api/catalog/", "/api/apps/", "/api/domains/")):
            return await handler(request)
        if JOB["state"] == "running":
            return F.bad("Bir servisin portu değiştiriliyor; bitmesini bekleyin.", 409)
        if domains.JOB["state"] == "running":
            return F.bad("Alan adları ayarlanıyor; bitmesini bekleyin.", 409)
        if request.path.startswith("/api/domains/"):   # kendi arka plan isini baslatir (domains.JOB)
            return await handler(request)
        editing[0] += 1
        try:
            return await handler(request)
        finally:
            editing[0] -= 1

    app.middlewares.append(one_caddy_editor)

    def others_busy() -> bool:
        return bool(editing[0]) or domains.JOB["state"] == "running" or getattr(core, "PROJECT_JOB", {}).get("state") == "running" or any(j.get("state") == "running" for j in C.JOBS.values())

    core.caddy_busy = lambda: JOB["state"] == "running" or others_busy()   # domains.py

    async def ufw(action: list, port: int, comment: str = "") -> list:
        """Her LAN kaynagi icin kural; gercekten eklenen/silinen kaynaklari dondurur."""
        done = []
        for src in await C.lan_sources():
            rc, out = await F.sh("ufw", *action, "from", src, "to", "any", "port", str(port), "proto", "tcp",
                                 *(["comment", comment] if comment else []), sudo=True, mut=True)
            if rc == 0 and "Skipping" not in out:
                done.append(src)
        return done

    async def rewrite_app(name: str, t: dict, old: int, new: int) -> str:
        """Uygulama kendi adresini ayarinda tutuyorsa gunceller. Durmus uygulama baslatilmaz. '' = degisiklik yok, 'running' / 'stopped'."""
        if t["kind"] == "base":
            return ""
        cf = C.APPS_DIR / (t["id"] if t["kind"] == "app" else f"custom-{t['id']}") / "docker-compose.yml"
        if not cf.exists():
            return ""
        before = cf.read_text(encoding="utf-8")
        after = move_url(before, old, new)
        if after == before:
            return ""
        rc, out = await F.sh("docker", "inspect", "-f", "{{.State.Running}}", name, timeout=15)
        running = out.strip() == "true"
        up = ["docker", "compose", "-p", name, "-f", str(cf), "up", "-d" if running else "--no-start"]
        cf.write_text(after, encoding="utf-8")
        rc, out = await F.sh(*up, timeout=300, mut=True)
        if rc != 0:
            cf.write_text(before, encoding="utf-8")
            await F.sh(*up, timeout=300, mut=True)
            raise RuntimeError("Uygulama yeni adresle başlatılamadı: " + out.strip()[-200:])
        return "running" if running else "stopped"

    def save(name: str, t: dict, new: int):
        if t["kind"] == "app":
            st = C.load_state(core)
            st[t["id"]]["pubport"] = new
            C.save_state(core, st)
        elif t["kind"] == "custom":
            path = core.DATA / "custom_apps.json"
            data = _json(path)
            data[t["id"]]["pubport"] = new
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.chmod(tmp, 0o600)
            tmp.replace(path)
        if name in core.SERVICES:
            core.SERVICES[name]["port"] = new

    def move_monitors(hosts: set, old: int, new: int):
        mon = getattr(core, "MONITORS", None)
        changed = False
        for m in mon.items if mon else []:
            target = move_target(m["target"], hosts, old, new) if m.get("type") in ("http", "tcp") else m["target"]
            changed |= target != m["target"]
            m["target"] = target
        if changed:
            mon.save()

    async def change(name: str, t: dict, new: int, request):
        old, up = t["port"], t["upstream"]
        opened, app_moved, site_moved = [], "", False
        try:
            hosts = site_hosts(C.CADDYFILE.read_text(), up)
            opened = await ufw(["allow"], new, f"NextLoom {name}")
            app_moved = await rewrite_app(name, t, old, new)
            JOB["step"] = "HTTPS adresi değiştiriliyor (bağlantı birkaç saniye kopabilir)..."
            await C.caddy_apply(move_site(C.CADDYFILE.read_text(), up, old, new))
            site_moved = True
            JOB["step"] = "Yeni adres deneniyor..."
            if not F.DRYRUN and not await serves(await C.lan_ip(), new):
                raise RuntimeError("Yeni adres yanıt vermedi.")
            if not F.DRYRUN and app_moved == "running":   # konteyner yeniden olustu; acilmasi biraz surer
                JOB["step"] = "Uygulamanın açılması bekleniyor..."
                problem = await C.wait_ready(name, up, 420)
                if problem:
                    raise RuntimeError("Uygulama yeni adresle açılmadı.")
            save(name, t, new)
        except Exception as e:  # noqa: BLE001
            undone = True
            try:
                if site_moved:
                    await C.caddy_apply(move_site(C.CADDYFILE.read_text(), up, new, old))
                if app_moved:
                    await rewrite_app(name, t, new, old)
                for src in opened:
                    await F.sh("ufw", "delete", "allow", "from", src, "to", "any", "port", str(new), "proto", "tcp", sudo=True, mut=True)
            except Exception as e2:  # noqa: BLE001
                undone = False
                core.audit(request, "servis.port_hata", f"{name}: geri alma: {str(e2)[:120]}")
            JOB.update(state="error", step=("Port değiştirilemedi, eski port geçerli. " if undone else "Port değiştirilemedi ve eski ayar tam geri yüklenemedi. ") + str(e)[:300])
            core.audit(request, "servis.port_hata", f"{name}: {str(e)[:120]}")
            return
        # yeni adres calisiyor: buradan sonraki aksaklik isi bozmaz
        try:
            await ufw(["delete", "allow"], old)
            move_monitors(hosts, old, new)
            await core.domains_sync()   # kendi adresine yonlenen alan adlari yeni porta baksin
        except Exception as e:  # noqa: BLE001
            core.audit(request, "servis.port_uyari", f"{name}: {str(e)[:120]}")
        JOB.update(state="done", step="Hazır")
        core.audit(request, "servis.port", f"{name} :{old} -> :{new}")

    async def api_change(request):
        name = request.match_info["name"]
        try:
            b = await request.json()
        except ValueError:
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        if JOB["state"] == "running" or others_busy():
            return F.bad("Başka bir işlem sürüyor; bitmesini bekleyin.", 409)
        new, error = parse_port(b.get("port"))
        if error:
            return F.bad(error)
        JOB.update(state="running", step="Port denetleniyor...", name=name, port=new)   # asagidaki beklemelerde ikinci istek girmesin
        started = False
        try:
            t = targets(core).get(name)
            if not t:
                return F.bad("Bu servisin portu panelden değiştirilemez.", 404)
            if t["port"] == new:
                return F.bad("Servis zaten bu portu kullanıyor.")
            if new in await in_use(core):
                return F.bad("Bu port kullanılıyor; başka bir port seçin.", 409)
            task[:] = [asyncio.create_task(change(name, t, new, request))]
            started = True
        finally:
            if not started:
                JOB.update(state="idle", step="")
        return web.json_response({"ok": True})

    async def api_status(_request):
        return web.json_response(JOB)

    app.router.add_get("/api/svcport", api_status)
    app.router.add_post("/api/svcport/{name}", api_change)
