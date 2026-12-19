"""Yedegin tutarliligi: temel servisler durdurulur, arsiv denetlenir, hata kalici bildirilir. Linux + aiohttp ister.

tar/gzip/openssl gercekten calisir; yalnizca docker taklittir: 'konteyner' calisirken veri dosyasinda "yarim",
durdurulunca "butun" yazar (calisan veritabaninin yarim sayfasi gibi).
"""
import asyncio
import json
import os
import shutil
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

try:
    import aiohttp
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None


@unittest.skipIf(os.name == "nt" or aiohttp is None, "Linux + aiohttp")
class BackupConsistency(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.ev, self.data, self.out = self.t / "services", self.t / "data", self.t / "backups"
        for d in (self.ev, self.data, self.out):
            d.mkdir()
        env = mock.patch.dict(os.environ, HLP_DATA=str(self.data), HLP_BACKUP_DIR=str(self.out), HLP_NO_SUDO="1",
                              HLP_FILES=str(self.t / "files"), HLP_NO_AUTORELOAD="1")
        env.start()
        self.addCleanup(env.stop)
        import app
        import catalog
        import features
        self.app, self.F = app, features
        self.running, self.calls, self.broken = set(), [], set()
        real_sh = features.sh

        async def sh(*cmd, **kw):
            if "docker" in cmd:
                return self.docker(cmd[cmd.index("docker"):])
            if cmd[0] == "ip":
                return 1, ""
            for bad in self.broken:
                if bad in cmd:
                    return 2, f"{bad}: taklit hata"
            kw.pop("sudo", None)
            return await real_sh(*cmd, **kw)

        for p in (mock.patch.object(features, "BACKUP_DIR", self.out), mock.patch.object(features, "DRYRUN", False),
                  mock.patch.object(features, "BK_SUDO", []), mock.patch.object(features, "EV", self.ev),
                  mock.patch.object(features, "DEFAULT_ITEMS", [self.ev / p.relative_to(features.EV) for p in features.DEFAULT_ITEMS]),
                  mock.patch.object(features, "DOWNLOADS", self.t / "indirilen"), mock.patch.object(features, "PHOTOS", self.t / "foto"),
                  mock.patch.object(features, "SYSTEM_ITEMS", []), mock.patch.object(catalog, "APPS_DIR", self.ev / "apps"),
                  mock.patch.object(features, "sh", sh), mock.patch.object(app, "DATA", self.data),
                  mock.patch.object(app, "check_password", lambda pw: pw == "dogru")):
            p.start()
            self.addCleanup(p.stop)
        app.FAILS.clear()

    # ---- taklit docker
    def service(self, name, folder, running=True):
        d = self.ev / folder
        d.mkdir(parents=True)
        (d / "db.sqlite3").write_text("yarim" if running else "butun")
        if running:
            self.running.add(name)
        return d

    def docker(self, cmd):
        self.calls.append(cmd)
        folders = {"vaultwarden": "vaultwarden-data", "jellyfin": "jellyfin-config", "uptime-kuma": "uptime-kuma-data",
                   "portainer": "portainer-data", "open-webui": "open-webui-data", "syncthing": "syncthing-data/config"}
        if cmd[1] == "ps":
            names = sorted(self.running)
            flt = [c for c in cmd if c.startswith("name=")]
            if flt:
                names = [n for n in names if flt[0] == f"name=^/{n}$"]
            return 0, "\n".join(names)
        if cmd[1] in ("stop", "start"):
            name = cmd[-1]
            if f"{cmd[1]}:{name}" in self.broken:
                return 1, "taklit hata"
            (self.running.discard if cmd[1] == "stop" else self.running.add)(name)
            (self.ev / folders[name] / "db.sqlite3").write_text("butun" if cmd[1] == "stop" else "yarim")
            return 0, name
        return 0, ""

    # ---- yardimcilar
    def call(self, fn):
        async def go():
            self.app.SESSIONS["t"] = time.time() + 600
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                c.session.headers.update({"Origin": f"http://{c.host}:{c.port}"})
                return await fn(c)
        return asyncio.run(go())

    async def backup(self, c):
        r = await c.post("/api/backups/run", json={})
        self.assertEqual(r.status, 200, await r.text())
        for _ in range(200):
            d = await (await c.get("/api/backups")).json()
            if d["job"]["state"] != "running":
                return d
            await asyncio.sleep(0.05)
        raise AssertionError("yedek bitmedi")

    def read(self, member):
        [gz] = self.out.glob("nextloom-*.tar.gz")
        with tarfile.open(gz) as tf:
            return tf.extractfile(str(self.ev / member).lstrip("/")).read().decode()

    def names(self):
        [gz] = self.out.glob("nextloom-*.tar.gz")
        with tarfile.open(gz) as tf:
            return [m.name for m in tf.getmembers()]

    async def titles(self, c):
        return [a["title"] for a in await (await c.get("/api/alerts")).json()]

    # ---- 1. temel servisler tutarli kopyalanir
    def test_running_database_services_are_copied_while_stopped(self):
        for name, folder in (("vaultwarden", "vaultwarden-data"), ("uptime-kuma", "uptime-kuma-data"), ("syncthing", "syncthing-data/config")):
            self.service(name, folder)

        async def go(c):
            d = await self.backup(c)
            self.assertEqual((d["job"]["state"], d["job"]["warnings"]), ("done", []), d["job"])
        self.call(go)
        for folder in ("vaultwarden-data", "uptime-kuma-data", "syncthing-data/config"):
            self.assertEqual(self.read(folder + "/db.sqlite3"), "butun")
            self.assertEqual(self.names().count(str(self.ev / folder / "db.sqlite3").lstrip("/")), 1)   # iki kez girmesin
        self.assertEqual(self.running, {"vaultwarden", "uptime-kuma", "syncthing"})   # hepsi geri acildi

    def test_service_that_was_off_stays_off(self):
        self.service("vaultwarden", "vaultwarden-data", running=False)
        self.call(self.backup)
        self.assertEqual(self.read("vaultwarden-data/db.sqlite3"), "butun")
        self.assertEqual(self.running, set())

    def test_network_services_are_never_stopped(self):
        for d in ("adguard-conf", "caddy", "samba", "tailscale-data"):
            (self.ev / d).mkdir()
            (self.ev / d / "ayar").write_text("x")
        self.running |= {"adguardhome", "caddy", "samba", "tailscale"}
        self.call(self.backup)
        self.assertEqual([c for c in self.calls if c[1] in ("stop", "start")], [])
        self.assertIn(str(self.ev / "caddy" / "ayar").lstrip("/"), self.names())

    def test_services_restart_even_when_archiving_fails(self):
        self.service("vaultwarden", "vaultwarden-data")
        self.broken.add("-rf")   # tar ekleme adimi

        async def go(c):
            self.assertEqual((await self.backup(c))["job"]["state"], "error")
        self.call(go)
        self.assertEqual(self.running, {"vaultwarden"})

    def test_panel_restart_mid_backup_brings_services_back(self):
        self.service("vaultwarden", "vaultwarden-data", running=False)
        (self.data / "backup-stopped.json").write_text(json.dumps(["vaultwarden"]))

        async def go(c):
            for _ in range(100):
                if "vaultwarden" in self.running:
                    break
                await asyncio.sleep(0.02)
        self.call(go)
        self.assertEqual(self.running, {"vaultwarden"})
        self.assertFalse((self.data / "backup-stopped.json").exists())

    def test_marker_exists_only_while_service_is_stopped(self):
        self.service("vaultwarden", "vaultwarden-data")
        seen = []
        real = self.docker

        def spy(cmd):
            if cmd[1] in ("stop", "start"):
                f = self.data / "backup-stopped.json"
                seen.append((cmd[1], json.loads(f.read_text()) if f.exists() else None))
            return real(cmd)
        self.docker = spy
        self.call(self.backup)
        self.assertEqual(seen, [("stop", ["vaultwarden"]), ("start", ["vaultwarden"])])
        self.assertFalse((self.data / "backup-stopped.json").exists())

    # ---- 2. arsiv denetimi ve kalici hata bildirimi
    def test_failed_backup_raises_alert_that_survives_restart(self):
        self.broken.add("gzip")

        async def go(c):
            d = await self.backup(c)
            self.assertEqual(d["job"]["state"], "error")
            self.assertIn("Son yedek başarısız", await self.titles(c))
        self.call(go)

        async def again(c):
            self.assertIn("Son yedek başarısız", await self.titles(c))
        self.call(again)   # yeni panel sureci

        self.broken.clear()

        async def ok(c):
            self.assertEqual((await self.backup(c))["job"]["state"], "done")
            self.assertNotIn("Son yedek başarısız", await self.titles(c))
        self.call(ok)

    def test_failure_is_reported_even_if_result_cannot_be_saved(self):
        (self.data / "backup-status.json").mkdir()   # dolu disk gibi: sonuc dosyasi yazilamaz
        self.broken.add("gzip")

        async def go(c):
            self.assertEqual((await self.backup(c))["job"]["state"], "error")
            self.assertIn("Son yedek başarısız", await self.titles(c))
        self.call(go)

    def test_corrupt_archive_is_not_accepted(self):
        self.broken.add("-t")   # gzip -t denetimi bozuk der

        async def go(c):
            d = await self.backup(c)
            self.assertEqual(d["job"]["state"], "error", d["job"])
            self.assertEqual(d["items"], [])
        self.call(go)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_unreadable_data_is_reported_not_swallowed(self):
        self.service("vaultwarden", "vaultwarden-data")
        real = self.F.sh

        async def sh(*cmd, **kw):   # tar --ignore-failed-read: klasor okunamaz ama cikis kodu 0
            if "-rf" in cmd:
                return 0, "tar: Cannot open: Permission denied"
            return await real(*cmd, **kw)

        async def go(c):
            with mock.patch.object(self.F, "sh", sh):
                d = await self.backup(c)
            self.assertTrue(any("vaultwarden-data" in w for w in d["job"]["warnings"]), d["job"])
            self.assertIn("Son yedek uyarıları", await self.titles(c))
        self.call(go)

    def test_encrypted_backup_is_checked_and_readable(self):
        self.service("vaultwarden", "vaultwarden-data")
        (self.data / "settings.json").write_text(json.dumps({"backup_encrypt": {"enabled": True}}))
        (self.data / "backup.key").write_text("deneme-anahtari")

        async def go(c):
            d = await self.backup(c)
            self.assertEqual(d["job"]["state"], "done", d["job"])
            [it] = d["items"]
            self.assertTrue(it["name"].endswith(".enc"))
            units = await (await c.get(f"/api/backups/{it['name']}/contents")).json()
            self.assertIn("vaultwarden-data", [u["id"] for u in units["units"]])
        self.call(go)

    def test_missing_members(self):
        listing = ["home/u/a/", "home/u/a/x", "home/u/b.env"]
        self.assertEqual(self.F.missing_members(["home/u/a", "home/u/b.env"], listing), [])
        self.assertEqual(self.F.missing_members(["home/u/a", "home/u/ab"], listing), ["home/u/ab"])

    def test_auto_backup_does_not_retry_every_minute_after_failure(self):
        due = self.F.auto_backup_due
        now = 1_800_000_000
        self.assertTrue(due(4, 4, now, None, None))
        self.assertFalse(due(4, 5, now, None, None))
        self.assertFalse(due(4, 4, now, now - 3600, None))
        self.assertFalse(due(4, 4, now, now - 24 * 3600, now - 60))
        self.assertTrue(due(4, 4, now, now - 24 * 3600, now - 31 * 60))

    def test_auto_reboot_waits_for_running_backup(self):
        self.service("vaultwarden", "vaultwarden-data")
        real, seen = self.F.sh, []

        async def sh(*cmd, **kw):
            if "-rf" in cmd:   # servis durmus, verisi kopyalaniyor
                seen.extend(await self.app.busy_reasons())
            return await real(*cmd, **kw)

        async def go(c):
            with mock.patch.object(self.F, "sh", sh):
                await self.backup(c)
            self.assertIn("Yedekleme sürüyor", seen)
            self.assertNotIn("Yedekleme sürüyor", await self.app.busy_reasons())
        self.call(go)

    def test_leftovers_of_an_interrupted_backup_are_removed(self):
        left = self.out / "nextloom-20261219-040000.tar.gz.part.tar"
        left.write_bytes(b"x")
        other = self.out / "benim-dosyam.part"
        other.write_bytes(b"x")

        async def go(c):
            await asyncio.sleep(0.05)
        self.call(go)
        self.assertEqual((left.exists(), other.exists()), (False, True))

    # ---- 3. eksik veriler
    def test_every_service_folder_is_backed_up_or_listed_as_missing(self):
        import svcmanage
        for dirs in svcmanage.DATA_DIRS.values():
            for d in dirs:
                (self.ev / d).mkdir(parents=True, exist_ok=True)
        (self.ev / "syncthing-data" / "Sync").mkdir()

        async def go(c):
            d = await (await c.get("/api/backups")).json()
            inside = d["includes"] + [p for a in d["services"] + d["apps"] for p in a["paths"]]
            outside = [x["path"] for x in d["excludes"]]
            for dirs in svcmanage.DATA_DIRS.values():
                for x in dirs:
                    self.assertTrue(str(self.ev / x) in inside or str(self.ev / x) in outside, x)
            for x in ("jellyfin-config", "portainer-data", "open-webui-data", "vaultwarden-data"):
                self.assertIn(str(self.ev / x), inside)
            self.assertIn(str(self.ev / "syncthing-data"), outside)
        self.call(go)

    def test_caches_are_left_out(self):
        self.service("jellyfin", "jellyfin-config")
        self.service("open-webui", "open-webui-data")
        for f in ("jellyfin-config/cache/a", "jellyfin-config/log/a", "open-webui-data/cache/embedding/a", "open-webui-data/cache/image/a"):
            (self.ev / f).parent.mkdir(parents=True, exist_ok=True)
            (self.ev / f).write_text("x")
        self.call(self.backup)
        got = {n.split("/services/", 1)[1] for n in self.names() if "/services/" in n}
        self.assertIn("jellyfin-config/db.sqlite3", got)
        self.assertIn("open-webui-data/cache/image/a", got)   # uretilen resimler kullanicinin verisi
        for f in ("jellyfin-config/cache/a", "jellyfin-config/log/a", "open-webui-data/cache/embedding/a"):
            self.assertNotIn(f, got)

    def test_new_folders_can_be_restored_one_by_one(self):
        for n, d in (("jellyfin", "jellyfin-config"), ("portainer", "portainer-data"), ("open-webui", "open-webui-data")):
            self.service(n, d)

        async def go(c):
            d = await self.backup(c)
            units = await (await c.get(f"/api/backups/{d['items'][0]['name']}/contents")).json()
            self.assertLessEqual({"jellyfin-config", "portainer-data", "open-webui-data"}, {u["id"] for u in units["units"]})
        self.call(go)

    def test_single_service_is_really_restored_from_archive(self):
        d = self.service("vaultwarden", "vaultwarden-data")
        (d / "ekler" / "ic").mkdir(parents=True)
        (d / "ekler" / "ic" / "dosya").write_text("eski")

        async def go(c):
            name = (await self.backup(c))["items"][0]["name"]
            (d / "ekler" / "ic" / "dosya").write_text("bozuldu")
            (d / "sonradan").write_text("x")
            r = await c.post(f"/api/backups/{name}/restore", json={"unit": "vaultwarden-data", "password": "dogru"})
            self.assertEqual(r.status, 200, await r.text())
        self.call(go)
        self.assertEqual((d / "ekler" / "ic" / "dosya").read_text(), "eski")
        self.assertFalse((d / "sonradan").exists())
        self.assertEqual(self.running, {"vaultwarden"})
        self.assertEqual([p.name for p in self.ev.iterdir()], ["vaultwarden-data"])   # gecici kopya kalmadi


if __name__ == "__main__":
    unittest.main()
