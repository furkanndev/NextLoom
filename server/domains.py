"""NextLoom - yerel alan adlari: https://jellyfin.ev gibi adlarla servis ve uygulama acma.

Bir ad iki parcadan olusur: Caddy'de ada ait blok (443) ve AdGuard'da adi bu sunucuya yonlendiren DNS kaydi (.local adlarinda yerine mDNS).
Kayitlar domains.json'dadir; servis adi tutulur, port tutulmaz: Caddy bloklari her degisiklikte servisin o anki ayarindan yeniden uretilir.
"""
import asyncio
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
from pathlib import Path

import svcports

_DOMAIN = re.compile(r"^(?=.{3,120}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$")
MARK = "nextloom-domain"
_OURS = re.compile(rf"\n?# BEGIN {MARK} (\S+)\n(.*?)# END {MARK} \1\n", re.S)
_NAME_SITE = re.compile(r"^(?:https://)?[a-z0-9*][a-z0-9.*-]*\.[a-z][a-z0-9-]*(?:, [^\n{]*)? \{$", re.M)   # basligi IP olmayan site
_TLS = "\ttls internal {\n\t\tprotocols tls1.2 tls1.3\n\t}\n"
SYSCTL = "/etc/sysctl.d/90-nextloom-caddy.conf"
PORT_START = Path("/proc/sys/net/ipv4/ip_unprivileged_port_start")

JOB = {"state": "idle", "step": "", "warning": ""}


# ---------------------------------------------------------------- saf islevler
def validate_domain(value) -> tuple[str, str]:
    """(alan adi, hata)"""
    dom = str(value or "").strip().lower().rstrip(".")
    return (dom, "") if _DOMAIN.match(dom) else ("", "Geçersiz alan adı. Örnek: jellyfin.ev (Türkçe harf ve boşluk kullanmayın).")


def validate_port(value) -> tuple[int, str]:
    s = str(value).strip()
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{1,5}", s) or not 1 <= int(s) <= 65535:
        return 0, "Port 1–65535 arasında olmalı."
    return int(s), ""


def suggested(name: str) -> str:
    """Konteyner adindan kisa ad: hlapp-custom-notlar -> notlar"""
    return {"adguardhome": "adguard"}.get(name) or re.sub(r"[^a-z0-9-]+", "-", re.sub(r"^hlapp-(custom-)?", "", name.lower())).strip("-")


def block(dom_id: str, domain: str, body: str) -> str:
    return f"# BEGIN {MARK} {dom_id}\n{domain} {{\n{body}}}\n# END {MARK} {dom_id}\n"


def port_body(port: int) -> str:
    return f"{_TLS}\treverse_proxy 127.0.0.1:{port}\n\theader {{\n\t\tStrict-Transport-Security \"max-age=31536000\"\n\t\t-Server\n\t}}\n"


def service_body(text: str, upstream: int) -> str:
    """Servisin <ip>:<port> blogunun govdesi aynen: qBittorrent'in baslik satirlari gibi ozel ayarlar adla acilinca da gecerli olsun."""
    for b in svcports._BLOCK.finditer(text):
        if svcports._addresses(b["head"]) and svcports._proxies(b["body"], upstream):
            return b["body"]
    return port_body(upstream)


def own_address(compose: str, port: int) -> bool:
    """Uygulama kendi adresini ayarinda tutuyor mu (Paperless, Vikunja, linkding)? Baska adla acilirsa girisi reddeder."""
    return bool(re.search(rf"https://\d+\.\d+\.\d+\.\d+:{port}(?!\d)", compose))


def without_domains(text: str) -> str:
    return _OURS.sub("\n", text)


def with_domains(text: str, blocks: list) -> str:
    """Bizim bloklari 'blocks' ile degistirir. Zaten aynilarsa metin hic degismez (Caddy bosuna yeniden baslamasin)."""
    if sorted(m[0].lstrip("\n") for m in _OURS.finditer(text)) == sorted(blocks):
        return text
    return "\n\n".join([without_domains(text).rstrip("\n"), *(b.rstrip("\n") for b in blocks)]) + "\n"


_REWRITES = re.compile(r"^  rewrites:(?: \[\])?\n(?P<items>(?:    .*\n)*)", re.M)


def edit_rewrites(text: str, add: dict, remove: dict) -> tuple[str, set, set] | None:
    """AdGuardHome.yaml'daki DNS yeniden yazma listesi. add/remove: {ad: ip}. (yeni metin, panelin yonettikleri, baska adrese yazili oldugu icin
    dokunulmayanlar); dosya taninmiyorsa None. Yalniz ad ve adresi birebir uyan kayit silinir: kullanicinin kendi kayitlari kalir."""
    found = list(_REWRITES.finditer(text))
    if len(found) != 1:
        return None
    m = found[0]
    items = re.findall(r"    - .*\n(?:      .*\n)*", m["items"])
    if "".join(items) != m["items"]:
        return None

    def field(item, key):
        v = re.search(rf"^    (?:- |  ){key}: (.*)$", item, re.M)
        return v[1].strip().strip("'\"") if v else ""
    kept = [i for i in items if not (field(i, "domain") in remove and field(i, "answer") == remove[field(i, "domain")])]
    have: dict[str, set] = {}
    for i in kept:
        have.setdefault(field(i, "domain").lower(), set()).add(field(i, "answer"))
    added = {d for d in add if d not in have}
    clash = {d for d, ip in add.items() if d in have and have[d] != {ip}}
    ours = added | {d for d, ip in add.items() if have.get(d) == {ip}}   # ayni kayit elle eklenmis: ad panelde silinince o da gitsin
    kept += [f"    - domain: {d}\n      answer: {add[d]}\n      enabled: true\n" for d in sorted(added)]
    body = "  rewrites:\n" + "".join(kept) if kept else "  rewrites: []\n"
    return text[:m.start()] + body + text[m.end():], ours, clash


def dns_query(name: str) -> bytes:
    return struct.pack(">HHHHHH", 0x4E4C, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0\0\1\0\1"


def resolve(name: str, server: str = "127.0.0.1", timeout: float = 2) -> bytes:
    """Adi dogrudan bu DNS sunucusuna sorar; ham yanit (hata b'')."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        try:
            s.sendto(dns_query(name), (server, 53))
            return s.recv(1500)
        except OSError:
            return b""


# ---------------------------------------------------------------- kayitlar
def load(core) -> list:
    try:
        data = json.loads((core.DATA / "domains.json").read_text(encoding="utf-8"))
        return [d for d in data if isinstance(d, dict) and d.get("domain")] if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save(core, records: list) -> None:
    core.DATA.mkdir(parents=True, exist_ok=True)
    path = core.DATA / "domains.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def by_service(core) -> dict:
    return {d["service"]: d["domain"] for d in load(core) if d.get("service")}


def redirects(t: dict) -> bool:
    """Ad, uygulamanin kendi adresine mi yonlendirilecek?"""
    import catalog as C
    if t["kind"] == "base":
        return False
    try:
        return own_address((C.APPS_DIR / (t["id"] if t["kind"] == "app" else f"custom-{t['id']}") / "docker-compose.yml").read_text(encoding="utf-8"), t["port"])
    except OSError:
        return False


def render(text: str, records: list, targets: dict, ip: str) -> list:
    out = []
    for d in records:
        t = targets.get(d.get("service"))
        if t and redirects(t):
            body = f"{_TLS}\tredir https://{ip}:{t['port']}{{uri}}\n"
        elif t:
            body = service_body(text, t["upstream"])
        elif d.get("port"):   # elle girilen port
            body = port_body(d["port"])
        else:
            continue
        out.append(block(d["id"], d["domain"], body))
    return out


# ---------------------------------------------------------------- sunucu
def web_ports(text: str) -> set:
    """Adla acilan site eklenince Caddy'nin dinleyecegi portlar."""
    return {443} if re.search(r"^\s*auto_https (?:off|disable_redirects)\s*$", text, re.M) else {80, 443}


async def allow_low_ports(text: str) -> None:
    """Yetkileri alinmis (cap_drop: ALL) Caddy, root olsa bile 443'u acamaz: surekli yeniden baslar ve panel dahil butun adresler kapanir."""
    import features as F
    rc, out = await F.sh("docker", "inspect", "-f", "{{json .HostConfig.CapDrop}}|{{json .HostConfig.CapAdd}}", "caddy", timeout=15)
    dropped, _, added = out.strip().partition("|")
    if rc != 0 or not re.search(r'"(ALL|(CAP_)?NET_BIND_SERVICE)"', dropped) or re.search(r'"(ALL|(CAP_)?NET_BIND_SERVICE)"', added):
        return
    want = min(web_ports(text))
    try:
        if int(PORT_START.read_text()) <= want:
            return
    except (OSError, ValueError):
        pass
    line = f"net.ipv4.ip_unprivileged_port_start={want}"
    await F.sh("tee", SYSCTL, stdin=f"# NextLoom: Caddy alan adlari icin {want} ve ustu portlari root olmadan acabilsin\n{line}\n", sudo=True, mut=True)
    rc, out = await F.sh("sysctl", "-w", line, sudo=True, mut=True)
    if rc != 0:
        raise RuntimeError(f"Caddy'ye {want} numaralı port için izin verilemedi: " + out.strip()[-160:])


async def open_firewall(text: str) -> None:
    import catalog as C
    import features as F
    for src in await C.lan_sources():
        for port in sorted(web_ports(text)):
            await F.sh("ufw", "allow", "from", src, "to", "any", "port", str(port), "proto", "tcp", "comment", "NextLoom HTTPS Domain", sudo=True, mut=True)


async def answers(ip: str, domain: str, timeout: float = 30) -> bool:
    """Caddy bu adla HTTPS yaniti veriyor mu? (uygulama kapaliysa 502 de yanittir)"""
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE   # sertifika Caddy'nin yerel otoritesinden; burada yalniz erisim denenir
    end = asyncio.get_running_loop().time() + timeout
    while True:
        w = None
        try:
            rd, w = await asyncio.wait_for(asyncio.open_connection(ip, 443, ssl=ctx, server_hostname=domain), 5)
            w.write(f"GET / HTTP/1.1\r\nHost: {domain}\r\nConnection: close\r\n\r\n".encode())
            await w.drain()
            if (await asyncio.wait_for(rd.read(5), 15)).startswith(b"HTTP/"):
                return True
        except (OSError, asyncio.TimeoutError):
            pass
        finally:
            if w:
                w.close()
        if asyncio.get_running_loop().time() >= end:
            return False
        await asyncio.sleep(1)


async def apply_caddy(records: list, targets: dict, ip: str) -> None:
    """Caddy bloklarini kayitlara uydurur; yeni adlar yanit vermezse eski dosyaya doner."""
    import catalog as C
    import features as F
    old = C.CADDYFILE.read_text()
    blocks = render(old, records, targets, ip)
    new = with_domains(old, blocks)
    if new == old:
        return
    if blocks:
        if not _NAME_SITE.search(old):   # Caddy bu portlari henuz dinlemiyor: doluysa baska programindir
            taken = web_ports(old) & await C.listening_ports()
            if taken:
                raise RuntimeError(f"{', '.join(map(str, sorted(taken)))} numaralı portu başka bir program kullanıyor; alan adları bu porttan açılır.")
        await allow_low_ports(old)
        await open_firewall(old)
    await C.caddy_apply(new)
    if blocks and not F.DRYRUN and not await answers(ip, records[-1]["domain"]):
        await C.caddy_apply(old)
        raise RuntimeError("Caddy alan adıyla yanıt vermedi; eski ayara dönüldü.")


ADGUARD = "adguardhome"


async def apply_dns(add: dict, remove: dict) -> tuple[set, str]:
    """AdGuard'a kayit ekler/siler. (bizim ekledigimiz adlar, uyari). AdGuard ayari yalnizca kapaliyken yazilir: acikken yazilani ezer."""
    import features as F
    if not add and not remove:
        return set(), ""
    manual = "Alan adlarını DNS sunucunuzda bu sunucunun IP adresine kendiniz yönlendirin."
    rc, out = await F.sh("docker", "inspect", "-f", "{{.State.Running}}", ADGUARD, timeout=15)
    if rc != 0:
        return set(), ("AdGuard Home kurulu değil. " + manual) if add else ""
    running = out.strip() == "true"
    path = F.EV / "adguard-conf" / "AdGuardHome.yaml"

    async def read():
        rc_, text = await F.sh("cat", str(path), sudo=True, timeout=10)
        return (text, edit_rewrites(text, add, remove)) if rc_ == 0 else ("", None)

    async def write(text: str):
        tmp = str(path) + ".nextloom"
        for cmd, body in ((("install", "-m", "600", "/dev/null", tmp), None), (("tee", tmp), text), (("mv", "-f", tmp, str(path)), None)):
            rc_, out_ = await F.sh(*cmd, stdin=body, sudo=True, mut=True)
            if rc_ != 0:
                raise RuntimeError("AdGuard ayarı yazılamadı: " + ("" if body else out_.strip()[-160:]))

    async def works() -> bool:
        if F.DRYRUN or not running:
            return True
        name, ip = next(iter(add.items()), ("localhost", "127.0.0.1"))
        for _ in range(20):
            reply = await asyncio.get_running_loop().run_in_executor(None, resolve, name)
            if reply and (not add or name in clash or socket.inet_aton(ip) in reply):
                return True
            await asyncio.sleep(1)
        return False

    text, edited = await read()
    if edited is None:
        return set(), "AdGuard ayar dosyası tanınmadı. " + manual
    new, added, clash = edited
    warning = f"AdGuard'da başka adrese yönlendirilmiş, dokunulmadı: {', '.join(sorted(clash))}" if clash else ""
    if new == text:
        return added, warning
    written = False
    try:
        if running:
            rc, out = await F.sh("docker", "stop", ADGUARD, timeout=60, mut=True)
            if rc != 0:
                raise RuntimeError("AdGuard durdurulamadı.")
            text, edited = await read()
            if edited is None:
                raise RuntimeError("AdGuard ayar dosyası okunamadı.")
            new, added, clash = edited
        written = True
        await write(new)
    except Exception as e:  # noqa: BLE001
        error = str(e)
    else:
        error = ""
    finally:
        if running:   # ne olursa olsun evin DNS'i geri gelsin
            await F.sh("docker", "start", ADGUARD, timeout=60, mut=True)
    if not error and await works():
        return added, warning
    if written and text:
        await F.sh("docker", "stop", ADGUARD, timeout=60, mut=True)
        try:
            await write(text)
        finally:
            if running:
                await F.sh("docker", "start", ADGUARD, timeout=60, mut=True)
    return set(), (error or "AdGuard yeni kayıtla yanıt vermedi, eski ayarına dönüldü.") + " " + manual


def register(app, core):
    from aiohttp import web

    import catalog as C
    import features as F
    lock = asyncio.Lock()
    task: list[asyncio.Task] = []
    avahi: dict[str, asyncio.subprocess.Process] = {}

    async def publish_mdns(records: list) -> None:
        wanted = {d["domain"] for d in records if d["domain"].endswith(".local")}
        for k in [k for k in avahi if k not in wanted]:
            stop_mdns(avahi.pop(k))
        if not wanted or not shutil.which("avahi-publish") or F.DRYRUN:
            return
        ip = await C.lan_ip()
        for dom in wanted:
            if dom not in avahi or avahi[dom].returncode is not None:
                try:
                    avahi[dom] = await asyncio.create_subprocess_exec("avahi-publish", "-a", "-R", dom, ip, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                except OSError:
                    pass

    def stop_mdns(p) -> None:
        try:
            p.terminate()
        except ProcessLookupError:
            pass

    async def store(records: list) -> str:
        """Caddy, DNS ve kayit dosyasini istenen listeye getirir. Uyari metni dondurur; Caddy hatasinda hicbir sey degismez."""
        async with lock:
            before, ip = load(core), await C.lan_ip()
            await apply_caddy(records, svcports.targets(core), ip)
            save(core, records)   # DNS adimi yarida kalirsa Caddy'deki adlar kayitsiz kalmasin
            now = {d["domain"] for d in records}
            remove = {d["domain"]: d["ip"] for d in before if d.get("dns") and (d["domain"] not in now or d["ip"] != ip)}
            add = {d["domain"]: ip for d in records if "ip" in d and not d["domain"].endswith(".local") and (not d.get("dns") or d["ip"] != ip)}
            JOB["step"] = "AdGuard'a kayıt yazılıyor (DNS birkaç saniye kesilir)..."
            try:
                added, warning = await apply_dns(add, remove)
            except Exception as e:  # noqa: BLE001
                added, warning = set(), str(e)[:240]
            for d in records:
                if d["domain"] in add:
                    d["dns"] = d["domain"] in added
                if "ip" in d:
                    d["ip"] = ip
            save(core, records)
            await publish_mdns(records)
            return warning

    async def sync(start: bool = False) -> None:
        """Kaldirilan uygulamanin adini siler; port ve ev agi adresi degisince adlari uydurur. Degisiklik yoksa bir sey yapmaz."""
        records = load(core)
        if not records or not C.CADDYFILE.exists():
            return
        targets, ip = svcports.targets(core), await C.lan_ip()
        if not targets or ip.startswith("127."):   # ag ya da Caddyfile henuz hazir degil
            return
        if start:   # yedekten donen yeni sunucuda port izni ve guvenlik duvari kurallari yoktur
            await allow_low_ports(C.CADDYFILE.read_text())
            await open_firewall(C.CADDYFILE.read_text())
            await publish_mdns(records)
        keep = [d for d in records if not str(d.get("service", "")).startswith("hlapp-") or d["service"] in targets]
        text = C.CADDYFILE.read_text()
        if len(keep) == len(records) and with_domains(text, render(text, keep, targets, ip)) == text and all(d.get("ip", ip) == ip for d in keep):
            return
        warning = await store(keep)
        core.audit_sys("ag.alan_adi_esitle", warning[:160] or "alan adlari guncellendi")

    async def safe_sync(start: bool = False) -> None:
        try:
            await sync(start)
        except Exception as e:  # noqa: BLE001
            core.audit_sys("ag.alan_adi_hata", str(e)[:160])

    core.domains_sync = safe_sync   # catalog, docker_adv, svcports: uygulama kaldirilinca ve port degisince

    async def loop_ctx(_app):
        async def loop():
            await asyncio.sleep(20)
            first = True
            while True:
                if JOB["state"] != "running" and not core.caddy_busy():
                    await safe_sync(first)
                    first = False
                await asyncio.sleep(600)
        t = asyncio.create_task(loop())
        yield
        t.cancel()
        for p in avahi.values():
            stop_mdns(p)

    app.cleanup_ctx.append(loop_ctx)

    async def run(request, records: list, action: str, detail: str) -> None:
        try:
            warning = await store(records)
        except Exception as e:  # noqa: BLE001
            JOB.update(state="error", step=str(e)[:300], warning="")
            core.audit(request, "ag.alan_adi_hata", str(e)[:120])
            return
        JOB.update(state="done", step="Hazır", warning=warning)
        core.audit(request, action, detail[:300])

    def begin(request, records, action, detail):
        JOB.update(state="running", step="HTTPS adresleri hazırlanıyor (bağlantı birkaç saniye kopabilir)...", warning="")
        task[:] = [asyncio.create_task(run(request, records, action, detail))]
        return web.json_response({"ok": True})

    def refused():
        if JOB["state"] == "running" or core.caddy_busy():
            return F.bad("Başka bir işlem sürüyor; bitmesini bekleyin.", 409)
        return None if C.CADDYFILE.exists() else F.bad("Caddyfile bulunamadı; önce Caddy ile kurulum yapın.")

    async def api_get(_request):
        ps, _ = await core.docker_state()
        there, records = {c.get("Names") for c in ps}, load(core)
        used = by_service(core)
        services = [{"name": n, "label": core.SERVICES.get(n, {}).get("label", n), "suggest": suggested(n), "domain": used.get(n, ""), "redirect": redirects(t)}
                    for n, t in svcports.targets(core).items() if n in there]
        return web.json_response({"domains": records, "services": sorted(services, key=lambda s: s["label"].lower()), "job": JOB, "lan_ip": await C.lan_ip(),
                                  "caddy_ok": C.CADDYFILE.exists(), "avahi_ok": bool(shutil.which("avahi-publish")), "adguard": ADGUARD in there})

    async def api_add(request):
        """{items: [{service, domain} | {port, domain, label, replace}]}. Servisin eski adi ya da replace ile verilen kayit yerine yenisi gecer."""
        try:
            b = await request.json()
            items = b.get("items") or [b]
            assert isinstance(items, list) and 0 < len(items) <= 100 and all(isinstance(i, dict) for i in items)
        except (ValueError, AttributeError, AssertionError):
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        ip, targets = await C.lan_ip(), svcports.targets(core)
        fresh = []
        for i in items:
            dom, error = validate_domain(i.get("domain"))
            if error:
                return F.bad(error)
            if dom.endswith(".local") and not shutil.which("avahi-publish") and not F.DRYRUN:
                return F.bad(".local adları için sunucuda avahi-utils paketi gerekir. Bunun yerine .ev ile biten bir ad kullanın.")
            rec = {"id": secrets.token_hex(4), "domain": dom, "label": str(i.get("label") or "")[:40], "ip": ip}
            if i.get("service"):
                if i["service"] not in targets:
                    return F.bad("Bu servise alan adı verilemez.", 404)
                rec["service"] = i["service"]
            else:
                rec["port"], error = validate_port(i.get("port"))
                if error:
                    return F.bad(error)
            fresh.append(rec)
        no = refused()   # buradan begin'e kadar bekleme yok: ikinci istek araya giremez
        if no is not None:
            return no
        renamed = {r["service"] for r in fresh if "service" in r}
        current, replaced = load(core), {str(i["replace"]) for i in items if i.get("replace")}
        if not replaced <= {d.get("id") for d in current}:
            return F.bad("Kayıt bulunamadı.", 404)
        for rec in fresh:   # ad ayni kaliyorsa AdGuard'daki kayit yine bizimdir: silinince o da gitsin
            same = next((d for d in current if d["domain"] == rec["domain"] and d.get("dns")), None)
            if same:
                rec.update(dns=True, ip=same["ip"])
        records = [d for d in current if d.get("service") not in renamed and d.get("id") not in replaced] + fresh
        names = [d["domain"] for d in records]
        twice = next((n for n in names if names.count(n) > 1), None)
        if twice:
            return F.bad(f"Bu alan adı zaten kullanılıyor: {twice}", 409)
        return begin(request, records, "ag.alan_adi_ekle", ", ".join(f"{r['domain']} -> {r.get('service') or r['port']}" for r in fresh))

    async def api_delete(request):
        try:
            b = await request.json()
            dom_id = str(b.get("id", ""))
        except (ValueError, AttributeError):
            return F.bad("Geçersiz istek.")
        await F.reauth(core, request, str(b.get("password", "")))
        no = refused()
        if no is not None:
            return no
        records = load(core)
        gone = next((d for d in records if d.get("id") == dom_id), None)
        if not gone:
            return F.bad("Kayıt bulunamadı.", 404)
        return begin(request, [d for d in records if d is not gone], "ag.alan_adi_sil", gone["domain"])

    app.router.add_get("/api/domains", api_get)
    app.router.add_post("/api/domains/add", api_add)
    app.router.add_post("/api/domains/delete", api_delete)
