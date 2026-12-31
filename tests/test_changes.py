"""Sunucudaki degisiklikler: ayristiricilar, iki taramada onay, karsilastirma, panel eslestirmesi, uyarilar ve API."""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import changes as C  # noqa: E402
import fixes  # noqa: E402

try:
    import aiohttp  # noqa: F401
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None

SS = """tcp   LISTEN 0 4096   0.0.0.0:22     0.0.0.0:*  users:(("sshd",pid=900,fd=3))
tcp   LISTEN 0 4096      [::]:22        [::]:*  users:(("sshd",pid=900,fd=4))
tcp   LISTEN 0 4096 127.0.0.1:8765   0.0.0.0:*  users:(("python3",pid=1200,fd=7))
tcp   LISTEN 0 4096 127.0.0.1:41235  0.0.0.0:*  users:(("node",pid=1300,fd=7))
udp   UNCONN 0 0    127.0.0.53%lo:53 0.0.0.0:*  users:(("systemd-resolve",pid=500,fd=13))
tcp   LISTEN 0 4096   0.0.0.0:8096   0.0.0.0:*  users:(("docker-proxy",pid=2000,fd=4))
udp   UNCONN 0 0        0.0.0.0:52240  0.0.0.0:*  users:(("jellyfin",pid=2100,fd=9))
"""
UFW = """Status: active

To                         Action      From
--                         ------      ----
22/tcp                     ALLOW       192.168.1.0/24
18000/tcp                  ALLOW       192.168.1.0/24             # NextLoom
"""
PASSWD = """root:x:0:0:root:/root:/bin/bash
daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin
kullanici:x:1000:1000:,,,:/home/kullanici:/bin/bash
nobody:x:65534:65534:nobody:/nonexistent:/usr/sbin/nologin
"""
GROUP = "sudo:x:27:kullanici\ndocker:x:999:kullanici\nusers:x:100:\n"


class Parse(unittest.TestCase):
    def test_ss(self):
        p = C.parse_ss(SS)
        self.assertEqual(p["tcp 22 ag"], "sshd")              # IPv4 ve IPv6 tek satir
        self.assertEqual(p["tcp 8765 yerel"], "python3")
        self.assertEqual(p["udp 53 yerel"], "systemd-resolve")
        self.assertIn("tcp 8096 ag", p)
        self.assertNotIn("tcp 41235 yerel", p)                # yerel gecici port gurultu
        self.assertEqual(len(p), 4)

    def test_ufw_units_dpkg_users_inspect(self):
        fw = C.parse_ufw(UFW)
        self.assertEqual(fw["(durum)"], "acik")
        self.assertEqual(len(fw), 3)
        self.assertEqual(C.parse_ufw("Status: inactive\n"), {"(durum)": "kapali"})
        self.assertEqual(C.parse_ufw("ERROR: you need to be root"), {})
        u = C.parse_units("ssh.service enabled enabled\ncron.service enabled enabled\nfoo.service disabled enabled\nx.socket enabled -\n")
        self.assertEqual(set(u), {"ssh.service", "cron.service"})
        d = C.parse_dpkg("ii \tcurl\t8.5.0-2\nrc \told\t1.0\nii \tlibc6:amd64\t2.39\n")
        self.assertEqual(d, {"curl": "8.5.0-2", "libc6:amd64": "2.39"})
        us = C.parse_users(PASSWD, GROUP)
        self.assertEqual(set(us), {"kullanici root", "kullanici kullanici", "sudo grubu kullanici", "docker grubu kullanici"})
        ci = C.parse_inspect("/jellyfin|jellyfin/jellyfin:latest|sha256:abcdef1234567890|10.10.3\n/caddy|caddy:2|sha256:99|<no value>\n")
        self.assertEqual(ci["jellyfin"], {"image": "jellyfin/jellyfin:latest", "id": "abcdef123456", "ver": "10.10.3"})
        self.assertEqual(ci["caddy"]["ver"], "")


class Logic(unittest.TestCase):
    def test_confirm_needs_two_scans(self):
        st = {"a": 1}
        self.assertEqual(C.confirm(st, {"a": 1}, {"a": 1, "b": 2}), {"a": 1})          # b bir kez goruldu
        self.assertEqual(C.confirm(st, {"a": 1, "b": 2}, {"a": 1, "b": 2}), {"a": 1, "b": 2})
        self.assertEqual(C.confirm(st, {"a": 1}, {}), {"a": 1})                        # bir kez kayboldu
        self.assertEqual(C.confirm(st, {}, {}), {})
        self.assertEqual(C.confirm(st, {"a": 2}, {"a": 3}), {"a": 1})                  # deger dalgalaniyor

    def test_compare_and_bulk(self):
        old = {"containers": {"jf": {"image": "j", "id": "1", "ver": "1"}, "old": {"image": "o", "id": "9", "ver": ""}}, "ports": {}}
        new = {"containers": {"jf": {"image": "j", "id": "2", "ver": "2"}, "nc": {"image": "n", "id": "3", "ver": ""}}, "ports": {"tcp 9 ag": "x"}}
        ev = C.compare(old, new, 5)
        self.assertEqual({(e["cat"], e["op"], e["key"]) for e in ev},
                         {("containers", "change", "jf"), ("containers", "add", "nc"), ("containers", "remove", "old"), ("ports", "add", "tcp 9 ag")})
        pk = C.compare({"packages": {f"p{i}": "1" for i in range(20)}}, {"packages": {f"p{i}": "2" for i in range(20)}}, 5)
        self.assertEqual(len(pk), 1)
        self.assertEqual(pk[0]["op"], "bulk")
        self.assertEqual(pk[0]["n"], {"add": 0, "remove": 0, "change": 20})
        self.assertIn("p0 1 → 2", pk[0]["items"])
        self.assertEqual(C.compare({"ports": {}}, {}, 5), [])     # okunamayan tur atlanir

    def test_attribute_and_notable(self):
        ev = [{"cat": "containers", "op": "add", "key": "hlapp-navidrome"}, {"cat": "ports", "op": "add", "key": "tcp 4533 ag", "new": "docker-proxy"},
              {"cat": "users", "op": "add", "key": "sudo grubu misafir"}]
        rows = [{"action": "katalog.kuruldu", "detail": "navidrome"}, {"action": "giris.basarili", "detail": "misafir"}]
        out = C.attribute([dict(e) for e in ev], rows)
        self.assertEqual(out[0]["via"], "panel")
        self.assertEqual(out[1]["via"], "panel")        # panelden kurulan uygulamanin portu
        self.assertNotIn("via", out[2])                  # giris kaydi panel islemi sayilmaz
        self.assertEqual(C.notable(out[2]), "admin")
        self.assertIsNone(C.notable(out[1]))
        alone = C.attribute([{"cat": "ports", "op": "add", "key": "tcp 5555 ag"}], [])
        self.assertEqual(C.notable(alone[0]), "port")
        self.assertIsNone(C.notable({"cat": "ports", "op": "add", "key": "tcp 5555 yerel"}))
        self.assertEqual(C.notable({"cat": "firewall", "op": "change", "key": "(durum)", "old": "acik", "new": "kapali"}), "firewall")
        # panelden kurulan kendi projesi: kayit "blog", konteyner hlapp-custom-blog; HTTPS portunu Caddy acar
        sw = C.attribute([{"cat": "containers", "op": "add", "key": "hlapp-custom-blog"},
                          {"cat": "ports", "op": "add", "key": "tcp 18401 ag", "new": "caddy"},
                          {"cat": "ports", "op": "add", "key": "udp 18401 ag", "new": "caddy"},
                          {"cat": "firewall", "op": "add", "key": "18401/tcp  ALLOW  192.168.1.0/24  # NextLoom Custom"},
                          {"cat": "ports", "op": "add", "key": "tcp 7777 ag", "new": "nc"}],
                         [{"action": "katalog.proje_kur", "detail": "blog (192.168.1.20)"}])
        self.assertEqual([e.get("via") for e in sw], ["panel", "panel", "panel", "panel", None])
        self.assertEqual(C.notable(sw[4]), "port")
        # butun kelime: 80 ne 8080 ne de bir IP'nin son hanesiyle eslesir
        near = C.attribute([{"cat": "ports", "op": "add", "key": "tcp 80 ag"}], [{"action": "ag.cihaz_etiket", "detail": "192.168.1.80 -> 8080"}])
        self.assertEqual(C.notable(near[0]), "port")
        # panelden kurulan uygulama yalniz kendi docker portunu aklar, baska islemin portunu degil
        mix = C.attribute([{"cat": "containers", "op": "add", "key": "hlapp-x"}, {"cat": "ports", "op": "add", "key": "tcp 6000 ag", "new": "nc"}],
                          [{"action": "katalog.kuruldu", "detail": "x"}])
        self.assertEqual(C.notable(mix[1]), "port")
        self.assertIsNone(C.notable({"cat": "ports", "op": "add", "key": "udp 51234 ag"}))   # rastgele yuksek port
        for k in ("new_port", "new_admin", "new_user", "firewall_off"):
            self.assertTrue(fixes.steps(k), k)
        self.assertIn("->", C.describe({"cat": "containers", "op": "change", "key": "jf", "old": {"image": "j", "ver": "1"}, "new": {"image": "j", "ver": "2"}}))


class Summaries(unittest.TestCase):
    def test_week_line(self):
        ev = [{"cat": "containers", "op": "change", "key": "jf"}, {"cat": "containers", "op": "change", "key": "ag"},
              {"cat": "containers", "op": "add", "key": "nd"}, {"cat": "packages", "op": "bulk", "key": "22 paket", "n": {"add": 1, "remove": 0, "change": 21}},
              {"cat": "packages", "op": "add", "key": "htop"}, {"cat": "ports", "op": "add", "key": "tcp 4444 ag"},
              {"cat": "ports", "op": "add", "key": "tcp 8765 yerel"}, {"cat": "users", "op": "add", "key": "sudo grubu x"}]
        self.assertEqual(C.week_line(ev), "Bu hafta: 2 konteyner güncellendi, 1 konteyner eklendi, 23 paket değişti, 1 yeni açık port, 1 yeni kullanıcı/grup üyesi")
        self.assertEqual(C.week_line([]), "Bu hafta sunucuda değişiklik yok")

    def test_last_containers(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        s = C.Store(d)
        self.assertEqual(s.last_containers(), {})
        now = int(time.time())
        s.append([{"t": now - 5 * 86400, "cat": "containers", "op": "add", "key": "jf", "new": {"image": "j", "id": "1", "ver": "10.10.2"}},
                  {"t": now - 3 * 86400, "cat": "containers", "op": "change", "key": "jf", "old": {"image": "j", "id": "1", "ver": "10.10.2"}, "new": {"image": "j", "id": "2", "ver": "10.10.3"}},
                  {"t": now - 2 * 86400, "cat": "containers", "op": "remove", "key": "eski", "old": {"image": "e"}},
                  {"t": now - 40 * 86400, "cat": "containers", "op": "add", "key": "cok-eski", "new": {"image": "c"}}])
        lc = s.last_containers()
        self.assertEqual(set(lc), {"jf"})
        self.assertEqual((lc["jf"]["op"], lc["jf"]["from"], lc["jf"]["to"], lc["jf"]["image"]), ("change", "10.10.2", "10.10.3", ""))


class StoreFlow(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.s = C.Store(self.d)

    def test_flow(self):
        base = {"containers": {"jf": {"image": "j", "id": "1", "ver": ""}}, "ports": {"tcp 22 ag": "sshd"},
                "firewall": C.parse_ufw(UFW), "packages": {"curl": "1"}, "users": None}
        ev = self.s.step(base, 100)
        self.assertEqual(ev[0]["op"], "baseline")
        self.assertEqual(self.s.step(base, 200), [])
        # docker okunamadi: konteynerler silinmis sayilmaz
        self.assertEqual(self.s.step({**base, "containers": None}, 300), [])
        new = {**base, "ports": {"tcp 22 ag": "sshd", "tcp 4444 ag": "nc"}}
        self.assertEqual(self.s.step(new, 400), [])                  # ilk gorulus: bekle
        ev = self.s.step(new, 500)
        self.assertEqual([(e["cat"], e["op"], e["key"]) for e in ev], [("ports", "add", "tcp 4444 ag")])
        # kullanicilar ilk kez okunabildi: temel alinir, olay yok
        self.assertEqual(self.s.step({**new, "users": {"kullanici root": "x"}}, 600), [])
        # guvenlik duvari kapandi: kurallar silinmis gibi gorunmez
        off = {**new, "users": {"kullanici root": "x"}, "firewall": {"(durum)": "kapali"}}
        self.s.step(off, 700)
        ev = self.s.step(off, 800)
        self.assertEqual([(e["cat"], e["key"], e.get("new")) for e in ev], [("firewall", "(durum)", "kapali")])
        self.assertEqual(len(self.s.events(0)), 3)
        self.assertEqual(len(self.s.events(450)), 2)
        if sys.platform != "win32":
            self.assertEqual(oct((self.d / "changes.jsonl").stat().st_mode & 0o777), "0o600")
            self.assertEqual(oct((self.d / "changes_state.json").stat().st_mode & 0o777), "0o600")

    def test_port_back_after_restart_is_not_alerted(self):
        base = {"ports": {"tcp 22 ag": "sshd", "tcp 8096 ag": "docker-proxy"}}
        self.s.step(base, 100)
        down = {"ports": {"tcp 22 ag": "sshd"}}
        self.s.step(down, 200)
        ev = self.s.step(down, 300)
        self.assertEqual([(e["op"], e["key"]) for e in ev], [("remove", "tcp 8096 ag")])
        self.s.step(base, 400)
        ev = self.s.step(base, 500)
        self.assertEqual(len(ev), 1)
        self.assertTrue(ev[0]["seen_before"])
        self.assertIsNone(C.notable(ev[0]))

    def test_trim(self):
        with mock.patch.object(C, "KEEP_LINES", 10):
            self.s.append([{"t": i, "cat": "ports", "op": "add", "key": str(i)} for i in range(520)])
            self.assertEqual(len(self.s.events(0)), 10)
            self.assertEqual(self.s.events(0)[-1]["key"], "519")


@unittest.skipIf(aiohttp is None or sys.platform == "win32", "aiohttp/Linux gerekli")
class Api(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(t / "data"))
        env.start()
        self.addCleanup(env.stop)
        import app
        self.app = app
        app.DATA.mkdir(parents=True, exist_ok=True)
        for f in ("changes.jsonl", "changes_state.json", "audit.log"):
            (app.DATA / f).unlink(missing_ok=True)
        app.SESSIONS.clear()
        app.SESSION_META.clear()

    def test_scan_list_alert_ack_mcp(self):
        import features as F
        ports = {"v": SS}

        async def fake_sh(*cmd, **kw):
            c = " ".join(cmd)
            if c.startswith("docker ps"):
                return 0, "abc\n"
            if c.startswith("docker inspect"):
                return 0, "/jellyfin|jf:1|sha256:111|1\n"
            if c.startswith("ss "):
                return 0, ports["v"]
            if c.startswith("ufw"):
                return 0, UFW
            if c.startswith("systemctl"):
                return 0, "ssh.service enabled enabled\n"
            if c.startswith("dpkg-query"):
                return 0, "ii \tcurl\t1\n"
            return 1, ""

        async def state():
            return [], {}

        async def body(c, origin):
            o = {}
            self.app.SESSIONS["sahip"] = time.time() + 600
            self.app.SESSION_META["sahip"] = {"ip": "x", "ua": "", "t": 0, "seen": 0, "role": "owner"}
            c.session.cookie_jar.update_cookies({"hl_session": "sahip"})
            o["s1"] = await (await c.post("/api/changes/scan", json={}, headers=origin)).json()
            o["fast"] = (await c.post("/api/changes/scan", json={}, headers=origin)).status   # 5 sn sinir
            ports["v"] = SS + 'tcp LISTEN 0 4096 0.0.0.0:4444 0.0.0.0:* users:(("nc",pid=7,fd=3))\n'
            await self.app.changes_scan()
            await self.app.changes_scan()
            o["list"] = await (await c.get("/api/changes?days=2")).json()
            o["alerts"] = await (await c.get("/api/alerts")).json()
            o["ack"] = await (await c.post("/api/changes/ack", json={}, headers=origin)).json()
            o["alerts2"] = await (await c.get("/api/alerts")).json()
            st = await (await c.post("/api/mcp/settings", json={"password": "panel-parolasi", "action": "enable"}, headers=origin)).json()
            c.session.cookie_jar.clear()
            o["anon"] = (await c.get("/api/changes")).status
            o["mcp"] = await (await c.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "recent_changes", "arguments": {"days": 1}}},
                                           headers={"Authorization": "Bearer " + st["token"]})).json()
            return o

        async def go():
            with mock.patch.object(F, "sh", fake_sh), mock.patch.object(self.app, "docker_state", state), \
                    mock.patch.object(self.app, "check_password", lambda pw: pw == "panel-parolasi"), \
                    mock.patch.object(self.app, "auth_configured", lambda: True):
                async with TestClient(TestServer(self.app.make_app())) as c:
                    return await body(c, {"Origin": f"http://{c.host}:{c.port}"})
        o = asyncio.run(go())
        self.assertTrue(o["s1"]["ok"])
        self.assertEqual(o["s1"]["new"], 0)
        self.assertEqual(o["fast"], 429)
        keys = [(e["cat"], e["key"]) for e in o["list"]["events"]]
        self.assertEqual(keys[0], ("ports", "tcp 4444 ag"))                 # en yeni basta
        self.assertEqual(o["list"]["events"][0]["notable"], "port")
        self.assertEqual(keys[-1], ("baseline", ""))
        self.assertIn("Ev ağına yeni port açıldı", [a["title"] for a in o["alerts"]])
        self.assertTrue(o["ack"]["ok"])
        self.assertNotIn("Ev ağına yeni port açıldı", [a["title"] for a in o["alerts2"]])
        self.assertEqual(o["anon"], 401)
        got = json.loads(o["mcp"]["result"]["content"][0]["text"])
        self.assertEqual(got[0]["change"], "listening port added: tcp 4444 ag")


if __name__ == "__main__":
    unittest.main()
