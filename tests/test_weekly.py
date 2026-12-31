"""Haftalik ozet: kesinti gunlugu, mesaj metni ve 'simdi gonder' ucu."""
import asyncio
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import weekly as W

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

DAY = 86400


class Outages(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.log = W.OutageLog(lambda: self.t / "outages.json")

    def feed(self, *oks, start=1000, log=None):
        for i, ok in enumerate(oks):
            (log or self.log).note("net", "İnternet", ok, start + 30 * i)

    def test_one_failed_check_is_not_an_outage(self):
        self.feed(True, False, True, False, True)
        self.assertEqual(self.log.summary(0, 2000), [])

    def test_outage_starts_at_first_failure(self):
        self.feed(True, False, False, False, True)
        self.assertEqual(self.log.summary(0, 2000), [{"name": "İnternet", "count": 1, "secs": 90, "open": False}])

    def test_restart_does_not_split_or_lose_an_open_outage(self):
        self.feed(False, False)
        again = W.OutageLog(lambda: self.t / "outages.json")
        self.feed(False, False, True, start=1100, log=again)
        self.assertEqual(again.summary(0, 2000), [{"name": "İnternet", "count": 1, "secs": 160, "open": False}])

    def test_open_outage_counts_until_now_and_only_inside_the_window(self):
        self.feed(False, False)
        self.assertEqual(self.log.summary(1500, 2000), [{"name": "İnternet", "count": 1, "secs": 500, "open": True}])

    def test_paused_or_deleted_monitor_is_closed(self):
        self.feed(False, False)
        self.log.close("net", 1060)
        self.assertEqual(self.log.summary(0, 9000)[0]["secs"], 60)

    def test_old_records_are_dropped_and_broken_file_is_ignored(self):
        self.feed(False, False, True)
        self.feed(False, False, True, start=1000 + 40 * DAY)
        self.assertEqual(len(self.log.items), 1)
        (self.t / "outages.json").write_text("{bozuk")
        self.assertEqual(W.OutageLog(lambda: self.t / "outages.json").summary(0, 1), [])


class Message(unittest.TestCase):
    now = 1_800_000_000
    base = {"now": now, "week": "2026-W52", "up_days": 3, "disk_pct": 21.4, "days_left": None, "alerts": [], "backup": None,
            "backup_status": {}, "auto_backup": True, "test": {}, "outages": [], "apt": 0, "security": 0, "services": []}

    def text(self, **k):
        return W.build_weekly({**self.base, **k})

    def test_changes_line(self):
        self.assertNotIn("Bu hafta", self.text())                       # degisiklik izleme yoksa satir yok
        t = self.text(changes="Bu hafta: 2 konteyner güncellendi, 23 paket değişti")
        lines = t.splitlines()
        self.assertIn("Bu hafta: 2 konteyner güncellendi, 23 paket değişti", lines)
        self.assertLess(lines.index("Bu hafta: 2 konteyner güncellendi, 23 paket değişti"), next(i for i, x in enumerate(lines) if x.startswith("Etkin uyarı")))

    def test_quiet_week(self):
        t = self.text(backup={"mtime": self.now - 3600, "size": 200_000_000}, backup_status={"ok": True}, test={"ok": True, "at": self.now - 2 * DAY})
        for part in ("2026-W52", "Çalışma süresi: 3 gün", "%21.4", "Son yedek: bugün", "Yedek denemesi: sağlam (2 gün önce)", "Kesinti: yok", "Güncelleme: yok", "Etkin uyarı: yok"):
            self.assertIn(part, t)

    def test_problems_are_named(self):
        t = self.text(days_left=9, backup={"mtime": self.now - 5 * DAY, "size": 1}, backup_status={"ok": False}, test={"ok": False, "reason": "content", "at": self.now},
                      outages=[{"name": "İnternet", "count": 2, "secs": 3900, "open": True}], apt=12, security=3, services=["jellyfin"],
                      alerts=[{"title": "Sıcaklık yüksek"}])
        for part in ("~9 gün", "5 gün önce, son yedekleme BAŞARISIZ", "SORUN BULUNDU", "İnternet: 2 kez, toplam 1 sa 5 dk (sürüyor)", "12 paket (3 güvenlik)", "jellyfin", "Sıcaklık yüksek"):
            self.assertIn(part, t)

    def test_no_backup_and_unknown_updates(self):
        t = self.text(auto_backup=False, apt=None)
        self.assertIn("Son yedek: YOK (otomatik yedek kapalı)", t)
        self.assertIn("Yedek denemesi: henüz yapılmadı", t)
        self.assertIn("paket durumu okunamadı", t)

    def test_no_space_is_not_reported_as_damage(self):
        self.assertIn("yapılamadı (boş yer yok)", self.text(test={"ok": False, "reason": "space", "at": self.now}))


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class WeeklyApi(unittest.TestCase):
    def test_send_now(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        import app
        import features
        sent = []

        async def fake_sh(*cmd, **kw):
            if cmd[:2] == ("apt", "list"):
                return 0, "Listing...\nopenssl/noble-security 3.1 amd64 [upgradable from: 3.0]\n"
            return 0, ""

        async def go():
            app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(app.make_app()), cookies={"hl_session": "t"}) as c:
                c.session.headers.update({"Origin": f"http://{c.host}:{c.port}"})

                async def notify(title, text, urgent=False):
                    sent.append(text)
                    return True
                url = "/api/settings/notify/weekly"
                no_channel = await c.post(url, json={"password": "dogru"})
                app.notify_send = notify
                (t / "settings.json").write_text('{"notify": {"kind": "ntfy", "url": "https://x.test/a"}}')
                wrong = await c.post(url, json={"password": "yanlis"})
                ok = await c.post(url, json={"password": "dogru"})
                return no_channel.status, wrong.status, await ok.json()
        with mock.patch.object(features, "sh", fake_sh), mock.patch.object(app, "DATA", t), mock.patch.object(features, "BACKUP_DIR", t / "bk"), \
                mock.patch.object(app, "check_password", lambda pw: pw == "dogru"):
            app.FAILS.clear()
            self.assertEqual(asyncio.run(go()), (400, 401, {"ok": True}))
        app.FAILS.clear()
        self.assertEqual(len(sent), 1)
        self.assertIn("1 paket (1 güvenlik)", sent[0])
