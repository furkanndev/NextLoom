"""NextLoom - haftalik ozet: kesinti gunlugu ve mesaj metni. Zamanlanmis gonderim telegram_bot.py icindedir."""
from __future__ import annotations

import json
import os
import time

KEEP = 30 * 86400
WEEK = 7 * 86400


class OutageLog:
    """Izleme sonuclarindan kesintileri cikarir ve saklar. Ust uste iki basarisiz olcum = kesinti."""

    def __init__(self, file):
        self.file = file            # yol veren fonksiyon: DATA testlerde sonradan degisir
        self._items: list[dict] | None = None
        self.first_fail: dict[str, int] = {}

    @property
    def items(self) -> list[dict]:
        if self._items is None:
            try:
                raw = json.loads(self.file().read_text(encoding="utf-8"))
                self._items = [x for x in raw if isinstance(x, dict) and {"id", "name", "start", "end"} <= x.keys()]
            except (OSError, ValueError, TypeError):
                self._items = []
        return self._items

    def _save(self, now: float) -> None:
        self._items = [x for x in self.items if x["end"] is None or now - x["end"] < KEEP]
        f = self.file()
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f.name + ".tmp")
            tmp.write_text(json.dumps(self._items, ensure_ascii=False), encoding="utf-8")
            os.chmod(tmp, 0o600)
            tmp.replace(f)
        except OSError:   # disk dolu olabilir; bellekteki kayit surer
            pass

    def _open(self, mid: str) -> dict | None:
        return next((x for x in self.items if x["id"] == mid and x["end"] is None), None)

    def note(self, mid: str, name: str, ok: bool, t: int) -> None:
        if ok:
            self.close(mid, t)
        elif not self._open(mid):
            if mid in self.first_fail:
                self.items.append({"id": mid, "name": name, "start": self.first_fail.pop(mid), "end": None})
                self._save(t)
            else:
                self.first_fail[mid] = t

    def close(self, mid: str, t: int) -> None:
        self.first_fail.pop(mid, None)
        if x := self._open(mid):
            x["end"] = t
            self._save(t)

    def summary(self, since: float, now: float) -> list[dict]:
        out: dict[str, dict] = {}
        for x in self.items:
            end = now if x["end"] is None else x["end"]
            if end <= since:
                continue
            r = out.setdefault(x["id"], {"name": x["name"], "count": 0, "secs": 0, "open": False})
            r["count"] += 1
            r["secs"] += int(end - max(since, x["start"]))
            r["open"] = r["open"] or x["end"] is None
        return sorted(out.values(), key=lambda r: -r["secs"])


def _dur(secs: int) -> str:
    m = max(1, round(secs / 60))
    if m < 60:
        return f"{m} dk"
    return f"{m // 60} sa {m % 60} dk" if m < 1440 else f"{m // 1440} gün {m % 1440 // 60} sa"


def _ago(now: float, t: float) -> str:
    d = int((now - t) // 86400)
    return "bugün" if d < 1 else f"{d} gün önce"


def build_weekly(d: dict) -> str:
    now = d["now"]
    lines = [f"Haftalık Özet ({d['week']})", f"Çalışma süresi: {d['up_days']} gün",
             f"Disk kullanımı: %{d['disk_pct']} ({'bu hızla ~%d gün sonra dolar' % d['days_left'] if d['days_left'] is not None else 'dolma riski yok'})"]
    b = d["backup"]
    if b:
        lines.append(f"Son yedek: {_ago(now, b['mtime'])}" + ("" if d["backup_status"].get("ok", True) else ", son yedekleme BAŞARISIZ"))
    else:
        lines.append("Son yedek: YOK" + ("" if d["auto_backup"] else " (otomatik yedek kapalı)"))
    t = d["test"]
    if not t.get("at"):
        lines.append("Yedek denemesi: henüz yapılmadı")
    else:
        res = "sağlam" if t.get("ok") else "yapılamadı (boş yer yok)" if t.get("reason") == "space" else "SORUN BULUNDU, Yedekler sayfasına bakın"
        lines.append(f"Yedek denemesi: {res} ({_ago(now, t['at'])})")
    if d["outages"]:
        lines.append("Kesintiler:")
        lines += [f"  {o['name']}: {o['count']} kez, toplam {_dur(o['secs'])}" + (" (sürüyor)" if o["open"] else "") for o in d["outages"][:6]]
    else:
        lines.append("Kesinti: yok")
    upd = []
    if d["apt"] is None:
        upd.append("paket durumu okunamadı")
    elif d["apt"]:
        upd.append(f"{d['apt']} paket" + (f" ({d['security']} güvenlik)" if d["security"] else ""))
    if d["services"]:
        upd.append("servisler: " + ", ".join(d["services"][:8]))
    lines.append("Güncelleme: " + ("; ".join(upd) or "yok"))
    if d.get("changes"):
        lines.append(d["changes"])
    lines.append("Etkin uyarı: " + (", ".join(a["title"] for a in d["alerts"][:6]) or "yok"))
    return "\n".join(lines)


def register(app, core) -> None:
    from aiohttp import web

    import features as F

    async def weekly_text() -> str:
        now, m = time.time(), core.METRICS.latest or {}
        fc = core.disk_forecast() if hasattr(core, "disk_forecast") else None
        pk = await core.pending_apt()
        items = core.list_backups()
        return build_weekly({
            "now": now, "week": time.strftime("%G-W%V"), "up_days": int((m.get("uptime") or 0) // 86400),
            "disk_pct": round(100 * m["disk_used"] / m["disk_total"], 1) if m.get("disk_total") else 0,
            "days_left": (fc or {}).get("days_left"), "alerts": await core.compute_alerts(),
            "backup": items[0] if items else None, "backup_status": core.backup_last(), "auto_backup": F.settings(core)["auto_backup"],
            "test": core.backup_test_last(), "outages": core.MONITORS.outages.summary(now - WEEK, now),
            "apt": None if pk is None else len(pk), "security": sum(p["security"] for p in pk or []),
            "services": sorted(n for n, v in core.SVC_UPDATES.items() if v.get("state") == "available"),
            "changes": changes_line(now),
        })

    def changes_line(now: float) -> str | None:
        st = getattr(core, "CHANGES", None)
        if st is None:
            return None
        import changes
        ev = [e for e in st.events(now - WEEK) if e.get("cat") != "baseline"]
        base = st.load().get("base")
        if not base:
            return None
        return changes.week_line(ev) + ("" if base <= now - WEEK else " (izleme bu hafta başladı)")

    core.weekly_text = weekly_text

    async def api_send(request):
        b = await request.json()
        await F.reauth(core, request, str(b.get("password", "")))
        if not (F.settings(core).get("notify") or {}).get("kind"):
            return F.bad("Bildirim kanalı seçilmedi.")
        ok = await core.notify_send("Haftalık Sunucu Özeti", await weekly_text(), urgent=True)
        return web.json_response({"ok": True}) if ok else F.bad("Gönderilemedi; kanal ayarlarını 'Test gönder' ile sınayın.", 502)

    app.router.add_post("/api/settings/notify/weekly", api_send)
