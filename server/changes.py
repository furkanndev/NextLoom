"""NextLoom - sunucudaki degisiklikler: "dun ne degisti?" sorusunun cevabi.

Bes dakikada bir sunucunun durumu kaydedilir ve onceki kayitla karsilastirilir:
konteynerler (ekleme, silme, imaj degisimi), dinlenen portlar, guvenlik duvari kurallari,
acilista baslayan systemd servisleri, kurulu paketler, kullanicilar ve yonetici (sudo) grubu.

Bir degisiklik ancak ust uste iki taramada gorulurse sayilir (anlik dalgalanmalar, yeniden baslatmalar
gurultu yaratmasin). Okunamayan bir kaynak (Docker kapali gibi) o tur icin "hepsi silindi" anlamina gelmez:
o tur o tur atlanir. Olaylar config/changes.jsonl dosyasina (0600) yazilir; panel uzerinden yapilan
islemlerle eslesen olaylar "panelden" diye isaretlenir.
"""
import asyncio
import json
import os
import re
import time
from pathlib import Path

try:
    from aiohttp import web
except ImportError:  # Windows test ortami
    web = None  # type: ignore[assignment]

EVERY = 300
FIRST_DELAY = 60
KEEP_LINES = 3000
BULK = 8            # bir turda bundan fazla paket olayi tek "toplu" olaya indirilir
ALERT_FOR = 86400   # yeni acik port / yonetici icin uyari suresi
CATS = ("containers", "ports", "firewall", "units", "packages", "users")
PANEL_ACTIONS = ("katalog.", "servis.", "docker.", "guvenlik.", "ag.", "sistem.", "ayar.", "ekran.", "guncelleme",
                 "otomatik_guncelleme.", "guvenlik_guncellemesi.", "telegram.")
UPGRADE_ACTIONS = ("otomatik_guncelleme.", "guvenlik_guncellemesi.", "guncelleme", "sistem.kur")


# ------------------------------------------------------------------ ayristiricilar (saf)
def parse_inspect(out: str) -> dict:
    """docker inspect -f '{{.Name}}|{{.Config.Image}}|{{.Image}}|<surum etiketi>' ciktisi."""
    res = {}
    for ln in out.splitlines():
        p = ln.strip().split("|")
        if len(p) < 3 or not p[0]:
            continue
        name = p[0].lstrip("/")
        ver = p[3].strip() if len(p) > 3 else ""
        res[name] = {"image": p[1], "id": p[2].split(":")[-1][:12], "ver": "" if ver == "<no value>" else ver[:40]}
    return res


def parse_ss(out: str) -> dict:
    """ss -H -tulnp: anahtar 'tcp 8096 ev agi' bicimi; deger dinleyen islem(ler)."""
    res: dict = {}
    for ln in out.splitlines():
        c = ln.split()
        if len(c) < 5 or c[0] not in ("tcp", "udp"):
            continue
        host, _, port = c[4].rpartition(":")
        if not port.isdigit():
            continue
        host = host.strip("[]").split("%")[0]
        local = host in ("127.0.0.1", "::1", "127.0.0.53", "127.0.0.54") or host.startswith("127.")
        if int(port) >= 32768 and (local or c[0] == "udp"):
            continue   # gecici portlar (yerel dinleyiciler, kesif/P2P UDP soketleri) her yeniden baslatmada degisir
        procs = sorted(set(re.findall(r'\("([^"]+)"', " ".join(c[5:]))))
        key = f"{c[0]} {port} {'yerel' if local else 'ag'}"
        old = res.get(key, "")
        res[key] = ",".join(sorted(set(filter(None, old.split(",") + procs))))
    return res


def parse_ufw(out: str) -> dict:
    """ufw status: kurallar ve acik/kapali durumu."""
    res = {}
    m = re.search(r"Status:\s*(\w+)", out)
    if not m:
        return res
    res["(durum)"] = "acik" if m.group(1).lower() == "active" else "kapali"
    rules = False
    for ln in out.splitlines():
        if ln.startswith("--"):
            rules = True
            continue
        if rules and ln.strip():
            res[re.sub(r"\s{2,}", "  ", ln.strip())[:180]] = "kural"
    return res


def parse_units(out: str) -> dict:
    res = {}
    for ln in out.splitlines():
        c = ln.split()
        if len(c) >= 2 and c[0].endswith((".service", ".timer")) and c[1] in ("enabled", "enabled-runtime"):
            res[c[0]] = "enabled"
    return res


def parse_dpkg(out: str) -> dict:
    """dpkg-query -W -f='${db:Status-Abbrev}\\t${binary:Package}\\t${Version}\\n'; yalniz kurulu (ii)."""
    res = {}
    for ln in out.splitlines():
        p = ln.split("\t")
        if len(p) >= 3 and p[0].strip() == "ii" and p[1]:
            res[p[1]] = p[2][:80]
    return res


def parse_users(passwd: str, group: str) -> dict:
    res = {}
    for ln in passwd.splitlines():
        p = ln.split(":")
        if len(p) < 7 or not p[2].isdigit():
            continue
        uid, shell = int(p[2]), p[6].strip()
        login = not shell.endswith(("nologin", "/false", "/sync")) and shell != ""
        if uid == 0 or (1000 <= uid < 65534) or (login and uid >= 1000):
            res["kullanici " + p[0]] = f"uid {uid}, {shell}"
    for ln in group.splitlines():
        p = ln.split(":")
        if len(p) >= 4 and p[0] in ("sudo", "wheel", "docker", "admin"):
            for u in filter(None, (x.strip() for x in p[3].split(","))):
                res[f"{p[0]} grubu {u}"] = "uye"
    return res


# ------------------------------------------------------------------ karsilastirma (saf)
def confirm(stable: dict, prev: dict, now: dict) -> dict:
    """Ust uste iki taramada ayni gorunen durum kabul edilir; arada kalan eski halinde durur."""
    out = {}
    for k in set(stable) | set(prev) | set(now):
        if k in prev and k in now:
            if prev[k] == now[k]:
                out[k] = now[k]
            elif k in stable:
                out[k] = stable[k]
        elif k not in prev and k not in now:
            continue
        elif k in stable:
            out[k] = stable[k]
    return out


def _same(cat: str, a, b) -> bool:
    if cat == "containers":
        return a.get("id") == b.get("id") and a.get("image") == b.get("image")
    return a == b


def compare(old: dict, new: dict, t: int) -> list:
    """Iki kabul edilmis durum arasindaki olaylar. old/new: tur -> {anahtar: deger}; tur yoksa atlanir."""
    ev = []
    for cat in CATS:
        if cat not in old or cat not in new:
            continue
        a, b = old[cat], new[cat]
        for k in sorted(set(a) | set(b)):
            if k not in a:
                ev.append({"t": t, "cat": cat, "op": "add", "key": k, "new": b[k]})
            elif k not in b:
                ev.append({"t": t, "cat": cat, "op": "remove", "key": k, "old": a[k]})
            elif not _same(cat, a[k], b[k]):
                ev.append({"t": t, "cat": cat, "op": "change", "key": k, "old": a[k], "new": b[k]})
    pk = [e for e in ev if e["cat"] == "packages"]
    if len(pk) > BULK:
        ev = [e for e in ev if e["cat"] != "packages"]
        ev.append({"t": t, "cat": "packages", "op": "bulk", "key": f"{len(pk)} paket",
                   "n": {op: sum(1 for e in pk if e["op"] == op) for op in ("add", "remove", "change")},
                   "items": [f"{e['key']}" + (f" {e.get('old', '')} → {e.get('new', '')}" if e["op"] == "change" else
                                               (" +" if e["op"] == "add" else " −")) for e in pk[:60]]})
    return ev


def token(e: dict) -> str:
    k = e["key"]
    if e["cat"] == "ports":
        return k.split()[1]
    if e["cat"] == "firewall":
        m = re.match(r"(\d+)", k)
        return m.group(1) if m else ""
    if e["cat"] == "containers":
        return k.removeprefix("hlapp-").removeprefix("custom-")   # panel kaydi "blog" der, konteyner hlapp-custom-blog
    return k.split()[-1]


def mentions(text: str, tok: str) -> bool:
    """Butun kelime eslesmesi: '80' ne '8080' ne de '192.168.1.80' ile eslesir."""
    return bool(re.search(r"(?<![\w.:/-])" + re.escape(tok) + r"(?![\w.:-])", text))


def attribute(events: list, audit_rows: list) -> list:
    """Panelde ayni zaman araliginda yapilmis ve ayni adi/portu anan islemle eslesen olay 'panel' isaretlenir."""
    panel = [r for r in audit_rows if str(r.get("action", "")).startswith(PANEL_ACTIONS)]
    for e in events:
        tok = token(e)
        if tok and any(mentions(str(r.get("detail", "")), tok) for r in panel):
            e["via"] = "panel"
    # panelden kurulan bir uygulamanin actirdigi portlar da paneldendir: Docker'in yayinladigi ic port ve Caddy'nin
    # HTTPS on portu. Baska bir islemin ayni anda actigi port panele yazilmaz.
    if any(e.get("via") == "panel" and e["cat"] == "containers" and e["op"] == "add" for e in events):
        for e in events:
            if e["cat"] == "ports" and e["op"] == "add" and set(str(e.get("new") or "").split(",")) <= {"docker-proxy", "caddy"}:
                e["via"] = "panel"
    # panelin yazdigi guvenlik duvari kurallari "NextLoom" aciklamasi tasir; o sirada panelde islem yapildiysa paneldendir
    if panel:
        for e in events:
            if e["cat"] == "firewall" and e["op"] in ("add", "remove") and "# NextLoom" in e["key"]:
                e["via"] = "panel"
    if panel:
        for e in events:
            if e["cat"] == "packages" and e["op"] == "bulk" and any(str(r.get("action", "")).startswith(UPGRADE_ACTIONS) for r in panel):
                e["via"] = "panel"
    return events


def notable(e: dict) -> str | None:
    """Uyari gerektiren olay turu: yeni ev agina acik port, yeni yonetici, guvenlik duvari kapandi."""
    if e.get("via") == "panel":
        return None
    if e["cat"] == "ports" and e["op"] == "add" and e["key"].endswith(" ag") and not e.get("seen_before") \
            and int(e["key"].split()[1]) < 32768:   # rastgele yuksek port (kesif, P2P) her yeniden baslatmada degisir
        return "port"
    if e["cat"] == "users" and e["op"] == "add" and e["key"].startswith(("sudo grubu", "wheel grubu", "admin grubu")):
        return "admin"
    if e["cat"] == "users" and e["op"] == "add" and e["key"].startswith("kullanici "):
        return "user"
    if e["cat"] == "firewall" and e["key"] == "(durum)" and e.get("new") == "kapali":
        return "firewall"
    return None


def week_line(events: list) -> str:
    """Haftalik ozet icin tek satir: 'Bu hafta: 2 konteyner güncellendi, 23 paket değişti, 1 yeni açık port'."""
    c = {"up": 0, "add": 0, "rm": 0, "pkg": 0, "port": 0, "fw": 0, "user": 0, "unit": 0}
    for e in events:
        cat, op = e.get("cat"), e.get("op")
        if cat == "containers":
            c[{"change": "up", "add": "add", "remove": "rm"}.get(op, "up")] += 1
        elif cat == "packages":
            c["pkg"] += sum((e.get("n") or {}).values()) if op == "bulk" else 1
        elif cat == "ports" and op == "add" and str(e.get("key", "")).endswith(" ag"):
            c["port"] += 1
        elif cat == "firewall":
            c["fw"] += 1
        elif cat == "users" and op == "add":
            c["user"] += 1
        elif cat == "units":
            c["unit"] += 1
    parts = [f"{c['up']} konteyner güncellendi" if c["up"] else "", f"{c['add']} konteyner eklendi" if c["add"] else "",
             f"{c['rm']} konteyner silindi" if c["rm"] else "", f"{c['pkg']} paket değişti" if c["pkg"] else "",
             f"{c['port']} yeni açık port" if c["port"] else "", f"{c['fw']} güvenlik duvarı değişikliği" if c["fw"] else "",
             f"{c['user']} yeni kullanıcı/grup üyesi" if c["user"] else "", f"{c['unit']} açılış servisi değişti" if c["unit"] else ""]
    parts = [p for p in parts if p]
    return "Bu hafta: " + ", ".join(parts) if parts else "Bu hafta sunucuda değişiklik yok"


def describe(e: dict) -> str:
    """MCP ve bildirimler icin kisa Ingilizce metin."""
    cat, op, k = e["cat"], e["op"], e["key"]
    if op == "bulk":
        n = e.get("n", {})
        return f"{n.get('change', 0)} packages upgraded, {n.get('add', 0)} installed, {n.get('remove', 0)} removed"
    verb = {"add": "added", "remove": "removed", "change": "changed"}[op]
    if cat == "containers" and op == "change":
        o, n = e.get("old", {}), e.get("new", {})
        return f"container {k}: image {o.get('image')} {o.get('ver') or o.get('id')} -> {n.get('image')} {n.get('ver') or n.get('id')}"
    if cat == "packages" and op == "change":
        return f"package {k}: {e.get('old')} -> {e.get('new')}"
    label = {"containers": "container", "ports": "listening port", "firewall": "firewall rule", "units": "boot service",
             "packages": "package", "users": "user/group"}[cat]
    return f"{label} {verb}: {k}"


class Store:
    def __init__(self, data: Path):
        self.data = data
        self.state_f = data / "changes_state.json"
        self.events_f = data / "changes.jsonl"

    def load(self) -> dict:
        try:
            d = json.loads(self.state_f.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self, f: Path, text: str) -> None:
        self.data.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(f)

    def save(self, st: dict) -> None:
        self._write(self.state_f, json.dumps(st, ensure_ascii=False))

    def append(self, events: list) -> None:
        if not events:
            return
        self.data.mkdir(parents=True, exist_ok=True)
        with open(self.events_f, "a", encoding="utf-8") as fh:
            for e in events:
                fh.write(json.dumps(e, ensure_ascii=False) + "\n")
        os.chmod(self.events_f, 0o600)
        lines = self.events_f.read_text(encoding="utf-8").splitlines()
        if len(lines) > KEEP_LINES + 500:
            self._write(self.events_f, "\n".join(lines[-KEEP_LINES:]) + "\n")

    def events(self, since: float = 0) -> list:
        try:
            lines = self.events_f.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        out = []
        for ln in lines:
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if isinstance(e, dict) and e.get("t", 0) >= since:
                out.append(e)
        return out

    def last_containers(self, days: int = 30) -> dict:
        """Konteyner adi -> son eklenme/imaj degisikligi olayi (servis karti icin). Dosya degismedikce onbellekten."""
        try:
            mt = self.events_f.stat().st_mtime
        except OSError:
            return {}
        cache = getattr(self, "_lc", None)
        if cache and cache[0] == mt and time.time() - cache[1] < 3600:
            return cache[2]
        out = {}
        for e in self.events(time.time() - days * 86400):
            if e.get("cat") == "containers" and e.get("op") in ("add", "change"):
                new, old = e.get("new") or {}, e.get("old") or {}
                out[e["key"]] = {"t": e["t"], "op": e["op"], "via": e.get("via"),
                                 "from": (old.get("ver") or old.get("id") or "") if e["op"] == "change" else "",
                                 "to": new.get("ver") or new.get("id") or "",
                                 "image": new.get("image") if old.get("image") and old.get("image") != new.get("image") else ""}
        self._lc = (mt, time.time(), out)
        return out

    def step(self, now: dict, t: int, audit_rows: list | None = None) -> list:
        """Bir tarama sonucunu isler; yeni olaylari yazar ve dondurur. now: tur -> dict ya da None (okunamadi)."""
        st = self.load()
        stable, prev = st.get("stable") or {}, st.get("prev") or {}
        got = {c: v for c, v in now.items() if v is not None}
        fw = got.get("firewall")
        if fw and fw.get("(durum)") == "kapali" and "firewall" in stable:
            # kapali ufw kurallari listelemez; kurallar silinmis gibi gorunmesin
            got["firewall"] = {**{k: v for k, v in stable["firewall"].items() if k != "(durum)"}, **fw}
        if not st.get("base"):
            st.update(base=t, last=t, stable=got, prev=got)
            self.save(st)
            ev = [{"t": t, "cat": "baseline", "op": "baseline", "key": ""}]
            self.append(ev)
            return ev
        new_stable = dict(stable)
        for c, v in got.items():
            if c not in stable:          # bu tur ilk kez okunabildi: once temel al, olay uretme
                new_stable[c] = v
            else:
                new_stable[c] = confirm(stable[c], prev.get(c, stable[c]), v)
        ev = compare({c: stable[c] for c in got if c in stable}, new_stable, t)
        ev = attribute(ev, audit_rows or [])
        seen = set(st.get("seen_ports") or stable.get("ports", {}).keys())
        for e in ev:
            if e["cat"] == "ports" and e["op"] == "add" and e["key"] in seen:
                e["seen_before"] = True   # once de acikti (servis durdurulup baslatildi): uyari gerekmez
        seen |= set(new_stable.get("ports", {}))
        st.update(last=t, stable=new_stable, prev={**prev, **got}, seen_ports=sorted(seen)[-2000:])
        self.save(st)
        self.append(ev)
        return ev


# ------------------------------------------------------------------ panel
def register(app, core):
    import features as F

    r = app.router
    store = Store(core.DATA)
    core.CHANGES = store
    lock = asyncio.Lock()

    async def collect() -> dict:
        now: dict = {}
        rc, out = await F.sh("docker", "ps", "-aq", timeout=15)
        if rc == 0:
            ids = out.split()
            if not ids:
                now["containers"] = {}
            else:
                fmt = '{{.Name}}|{{.Config.Image}}|{{.Image}}|{{index .Config.Labels "org.opencontainers.image.version"}}'
                rc2, out2 = await F.sh("docker", "inspect", "-f", fmt, *ids[:300], timeout=30)
                now["containers"] = parse_inspect(out2) if rc2 == 0 else None
        else:
            now["containers"] = None
        rc, out = await F.sh("ss", "-H", "-tulnp", sudo=True, timeout=10)
        now["ports"] = parse_ss(out) if rc == 0 else None
        rc, out = await F.sh("ufw", "status", sudo=True, timeout=10)
        fw = parse_ufw(out) if rc == 0 else {}
        now["firewall"] = fw or None
        rc, out = await F.sh("systemctl", "list-unit-files", "--type=service,timer", "--no-legend", "--no-pager", timeout=15)
        now["units"] = parse_units(out) if rc == 0 else None
        rc, out = await F.sh("dpkg-query", "-W", "-f=${db:Status-Abbrev}\t${binary:Package}\t${Version}\n", timeout=30)
        now["packages"] = parse_dpkg(out) if rc == 0 and out.strip() else None
        try:
            now["users"] = parse_users(Path("/etc/passwd").read_text(errors="replace"), Path("/etc/group").read_text(errors="replace"))
        except OSError:
            now["users"] = None
        return now

    def audit_since(t0: float) -> list:
        rows = []
        try:
            for ln in (core.DATA / "audit.log").read_text(errors="replace").splitlines()[-400:]:
                try:
                    x = json.loads(ln)
                except ValueError:
                    continue
                if x.get("t", 0) >= t0:
                    rows.append(x)
        except OSError:
            pass
        return rows

    async def scan() -> list:
        async with lock:
            st = store.load()
            now = await collect()
            t = int(time.time())
            last = st.get("last") or t
            # onayli durum iki taramada olusur: eslesme penceresi bir onceki taramanin da oncesine uzanir
            rows = audit_since(min(last, t - EVERY) - EVERY - 60)
            return await asyncio.get_running_loop().run_in_executor(None, store.step, now, t, rows)

    core.changes_scan = scan

    async def loop_ctx(app_):
        async def loop():
            await asyncio.sleep(FIRST_DELAY)
            while True:
                try:
                    await scan()
                except Exception as e:  # noqa: BLE001
                    core.audit_sys("degisiklik.hata", type(e).__name__)
                await asyncio.sleep(EVERY)
        task = asyncio.create_task(loop())
        yield
        task.cancel()

    import demo
    if not demo.enabled():   # demo: calistigi makinenin gercek kullanici/port bilgisi gosterilmesin
        app.cleanup_ctx.append(loop_ctx)

    def recent_notable(now: float | None = None) -> list:
        now = now or time.time()
        ack = store.load().get("ack", 0)
        return [e for e in store.events(max(now - ALERT_FOR, ack + 1)) if notable(e)]

    if not demo.enabled():
        core.changes_notable = recent_notable

    async def api_list(request):
        try:
            days = max(1, min(90, int(request.query.get("days", "7"))))
        except ValueError:
            days = 7
        st = store.load()
        ev = store.events(time.time() - days * 86400)
        ev.reverse()
        for e in ev:
            if notable(e):
                e["notable"] = notable(e)
        return web.json_response({"events": ev[:600], "more": len(ev) > 600, "last": st.get("last"), "base": st.get("base"),
                                  "every": EVERY, "ack": st.get("ack", 0)})

    last_manual = {"t": 0.0}

    async def api_scan(request):
        if demo.enabled():
            return F.bad("Demo modunda sunucu taranmaz.", 403)
        if time.time() - last_manual["t"] < 5:
            return F.bad("Az önce tarandı; birkaç saniye sonra yeniden deneyin.", 429)
        last_manual["t"] = time.time()
        ev = await scan()
        return web.json_response({"ok": True, "new": len([e for e in ev if e["cat"] != "baseline"])})

    async def api_ack(request):
        async with lock:
            st = store.load()
            st["ack"] = int(time.time())
            await asyncio.get_running_loop().run_in_executor(None, store.save, st)
        core.audit(request, "degisiklik.goruldu")
        return web.json_response({"ok": True})

    r.add_get("/api/changes", api_list)
    r.add_post("/api/changes/scan", api_scan)
    r.add_post("/api/changes/ack", api_ack)
