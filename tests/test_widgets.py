"""Servis kartlarinda canli bilgi (widget): cevaplarin yorumlanmasi, ayarlarin saklanmasi ve uclar."""
import asyncio
import hashlib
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

import widgets as W  # noqa: E402

try:
    import aiohttp
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:
    aiohttp = None


def vals(items):
    return {i["k"]: i["v"] for i in items}


class Parse(unittest.TestCase):
    def test_adguard(self):
        self.assertEqual(vals(W.parse_adguard({"num_dns_queries": 2000, "num_blocked_filtering": 500})),
                         {"Sorgu": 2000, "Engellenen": 500, "Engelleme oranı": 25.0})
        self.assertEqual(vals(W.parse_adguard({"num_dns_queries": 0, "num_blocked_filtering": 0}))["Engelleme oranı"], 0)
        with self.assertRaises(W.BadReply):
            W.parse_adguard({"num_dns_queries": "x", "num_blocked_filtering": 1})

    def test_jellyfin_counts_only_sessions_that_play(self):
        items = W.parse_jellyfin({"MovieCount": 12, "SeriesCount": 3}, [{"NowPlayingItem": {"Name": "a"}}, {"UserName": "b"}, "x"])
        self.assertEqual(vals(items), {"Film": 12, "Dizi": 3, "İzleniyor": 1})

    def test_qbittorrent_speeds_are_bytes_per_second(self):
        items = W.parse_qbittorrent({"dl_info_speed": 1048576, "up_info_speed": 0}, [{}, {}])
        self.assertEqual(items[0]["u"], "bps")
        self.assertEqual(vals(items)["İnen"], 2)

    def test_syncthing(self):
        items = W.parse_syncthing({"connections": {"A": {"connected": True}, "B": {"connected": False}}}, [{}, {}, {}])
        self.assertEqual(items[0]["v"], 1)
        self.assertEqual(items[0]["of"], 2)
        self.assertEqual(items[1]["v"], 3)
        with self.assertRaises(W.BadReply):
            W.parse_syncthing({}, [])

    def test_kuma_metrics(self):
        text = ('# HELP monitor_status x\nmonitor_status{monitor_name="a",monitor_type="http"} 1\n'
                'monitor_status{monitor_name="b"} 0\nmonitor_status{monitor_name="c"} 2\nmonitor_response_time{x="1"} 0\n')
        items = W.parse_kuma(text)
        self.assertEqual((items[0]["v"], items[0]["of"], items[1]["v"]), (1, 3, 1))
        self.assertEqual(W.parse_kuma("# HELP monitor_status\n")[0]["of"], 0)   # izleyici yok
        with self.assertRaises(W.BadReply):
            W.parse_kuma("<html>login</html>")

    def test_immich_paperless_linkding_changedetection(self):
        self.assertEqual(W.parse_immich({"photos": 10, "videos": 2, "usage": 5000})[2]["u"], "bytes")
        self.assertEqual(vals(W.parse_paperless({"documents_total": 40, "documents_inbox": None})), {"Belge": 40, "Gelen kutusu": 0})
        self.assertEqual(vals(W.parse_linkding({"count": 9}, {"count": 4})), {"Yer imi": 9, "Okunmamış": 4})
        self.assertEqual(vals(W.parse_changedetection({"a": {"viewed": False}, "b": {"viewed": True}, "c": {}})), {"İzlenen": 3, "Yeni değişiklik": 1})

    def test_navidrome_and_subsonic_errors(self):
        ok = lambda body: {"subsonic-response": {"status": "ok", **body}}   # noqa: E731
        items = W.parse_navidrome(ok({"scanStatus": {"count": 321}}), ok({"nowPlaying": {"entry": [{}, {}]}}))
        self.assertEqual(vals(items), {"Şarkı": 321, "Çalınıyor": 2})
        self.assertEqual(vals(W.parse_navidrome(ok({"scanStatus": {"count": 1}}), ok({"nowPlaying": {}})))["Çalınıyor"], 0)
        with self.assertRaises(W.AuthError):
            W.parse_navidrome({"subsonic-response": {"status": "failed", "error": {"code": 40}}}, {})
        with self.assertRaises(W.BadReply):
            W.parse_navidrome({"subsonic-response": {"status": "failed", "error": {"code": 0}}}, {})

    def test_gitea(self):
        self.assertEqual(vals(W.parse_gitea("7", {"new": 2})), {"Depo": 7, "Bildirim": 2})
        with self.assertRaises(W.BadReply):
            W.parse_gitea(None, {"new": 0})

    def test_subsonic_token_does_not_carry_the_password(self):
        p = W.subsonic_auth("ali", "gizli-parola", salt="abc")
        self.assertEqual(p["t"], hashlib.md5(b"gizli-parolaabc").hexdigest())
        self.assertNotIn("gizli-parola", json.dumps(p))

    def test_syncthing_key_from_config(self):
        self.assertEqual(W.syncthing_key("<gui>\n  <apikey>AbC123xyz_-</apikey>\n</gui>"), "AbC123xyz_-")
        self.assertEqual(W.syncthing_key("<gui></gui>"), "")
        self.assertEqual(W.syncthing_key("<apikey>a b</apikey>"), "")


class Config(unittest.TestCase):
    def test_kind_of(self):
        self.assertEqual(W.kind_of("jellyfin"), "jellyfin")
        self.assertEqual(W.kind_of("hlapp-immich"), "immich")
        self.assertIsNone(W.kind_of("hlapp-memos"))
        self.assertIsNone(W.kind_of("samba"))

    def test_merge_keeps_secret_when_left_empty(self):
        old = {"user": "ali", "password": "eski"}
        self.assertEqual(W.merge("adguardhome", old, {"user": " veli ", "password": ""}), {"user": "veli", "password": "eski"})
        self.assertEqual(W.merge("adguardhome", old, {"user": "ali", "password": "yeni"}), {"user": "ali", "password": "yeni"})
        self.assertIsInstance(W.merge("adguardhome", old, {"user": "a\nb"}), str)
        self.assertIsInstance(W.merge("adguardhome", old, {"user": "x" * 600}), str)
        self.assertIsInstance(W.merge("adguardhome", old, {"user": 5}), str)

    def test_missing(self):
        self.assertTrue(W.missing("jellyfin", {}))
        self.assertFalse(W.missing("jellyfin", {"key": "k"}))
        self.assertFalse(W.missing("qbittorrent", {}))       # girissiz yerel erisim icin bos birakilabilir

    def test_every_kind_has_fields_help_and_label(self):
        for kind, k in W.KINDS.items():
            self.assertIn(kind, W.LABELS)
            self.assertEqual(len(k["help"]), 2)
            self.assertTrue(k["fields"])


@unittest.skipIf(aiohttp is None or os.name == "nt", "Linux + aiohttp")
class Api(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(t / "data"))
        env.start()
        self.addCleanup(env.stop)
        import app
        self.app = app
        (app.DATA / W.FILE).unlink(missing_ok=True)
        app.FAILS.clear()
        self.calls = {"jf": 0, "qb_login": 0}

    def fake_apps(self):
        """Sahte Jellyfin ve qBittorrent: anahtar/parola dogruysa sayilar doner."""
        async def counts(request):
            self.calls["jf"] += 1
            if request.headers.get("X-Emby-Token") != "dogru-anahtar":
                return web.Response(status=401)
            return web.json_response({"MovieCount": 5, "SeriesCount": 2})

        async def sessions(_request):
            return web.json_response([{"NowPlayingItem": {"Name": "film"}}])

        async def login(request):
            self.calls["qb_login"] += 1
            f = await request.post()
            if f.get("password") != "qbparola":
                return web.Response(text="Fails.")
            resp = web.Response(text="Ok.")
            resp.set_cookie("SID", "s1")
            return resp

        def need_sid(handler):
            async def inner(request):
                return await handler(request) if request.cookies.get("SID") == "s1" else web.Response(status=403)
            return inner

        async def transfer(_request):
            return web.json_response({"dl_info_speed": 2048, "up_info_speed": 10})

        async def torrents(_request):
            return web.json_response([{}])
        a = web.Application()
        a.router.add_get("/Items/Counts", counts)
        a.router.add_get("/Sessions", sessions)
        a.router.add_post("/api/v2/auth/login", login)
        a.router.add_get("/api/v2/transfer/info", need_sid(transfer))
        a.router.add_get("/api/v2/torrents/info", need_sid(torrents))
        return a

    def test_setup_save_read_and_refused_login(self):
        async def state():
            return [{"Names": "jellyfin", "State": "running"}, {"Names": "qbittorrent", "State": "running"},
                    {"Names": "hlapp-immich", "State": "exited"}, {"Names": "samba", "State": "running"}], {}

        async def go():
            fake = TestServer(self.fake_apps(), host="127.0.0.1")
            await fake.start_server()
            where = {"jellyfin": fake.port, "qbittorrent": fake.port, "hlapp-immich": fake.port}
            self.app.SESSIONS["t"] = time.time() + 600
            out = {}
            with mock.patch.object(self.app, "docker_state", state), mock.patch.object(W, "ports", lambda core: where), \
                    mock.patch.object(self.app, "check_password", lambda pw: pw == "panel"):
                async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                    origin = {"Origin": f"http://{c.host}:{c.port}"}
                    out["first"] = await (await c.get("/api/widgets")).json()
                    out["nokind"] = (await c.get("/api/widgets/samba")).status
                    out["badpw"] = (await c.post("/api/widgets/jellyfin", json={"password": "x", "values": {"key": "k"}}, headers=origin)).status
                    out["wrongkey"] = await (await c.post("/api/widgets/jellyfin", json={"password": "panel", "values": {"key": "yanlis"}}, headers=origin)).json()
                    before = self.calls["jf"]
                    out["again"] = await (await c.get("/api/widgets")).json()
                    out["no_retry"] = self.calls["jf"] == before          # reddedilen anahtar bir daha denenmez
                    out["ok"] = await (await c.post("/api/widgets/jellyfin", json={"password": "panel", "values": {"key": "dogru-anahtar"}}, headers=origin)).json()
                    out["cfg"] = await (await c.get("/api/widgets/jellyfin")).json()
                    out["qb"] = await (await c.post("/api/widgets/qbittorrent", json={"password": "panel", "values": {"user": "admin", "password": "qbparola"}}, headers=origin)).json()
                    out["qbbad"] = await (await c.post("/api/widgets/qbittorrent", json={"password": "panel", "values": {"user": "admin", "password": "yanlis"}}, headers=origin)).json()
                    logins = self.calls["qb_login"]
                    await c.get("/api/widgets")
                    await c.get("/api/widgets")
                    out["qb_no_retry"] = self.calls["qb_login"] == logins
                    out["off"] = await (await c.post("/api/widgets/jellyfin", json={"password": "panel", "values": {}, "off": True}, headers=origin)).json()
                    out["clear"] = await (await c.post("/api/widgets/jellyfin", json={"password": "panel", "clear": True}, headers=origin)).json()
                    async with aiohttp.ClientSession() as s:
                        async with s.get(str(c.make_url("/api/widgets"))) as r:
                            out["anon"] = r.status
            await fake.close()
            return out
        o = asyncio.run(go())
        self.assertEqual(set(o["first"]), {"jellyfin", "qbittorrent", "hlapp-immich"})        # samba'nin widget'i yok
        self.assertTrue(o["first"]["jellyfin"]["setup"])
        self.assertTrue(o["first"]["hlapp-immich"]["setup"])
        self.assertEqual(o["first"]["qbittorrent"]["error"], "auth")     # girissiz denendi, sahte uygulama 403 verdi
        self.assertEqual(o["nokind"], 404)
        self.assertEqual(o["badpw"], 401)
        self.assertEqual(o["wrongkey"]["result"]["error"], "auth")
        self.assertEqual(o["again"]["jellyfin"]["error"], "auth")
        self.assertTrue(o["no_retry"])
        self.assertEqual(vals(o["ok"]["result"]["items"]), {"Film": 5, "Dizi": 2, "İzleniyor": 1})
        key = next(f for f in o["cfg"]["fields"] if f["id"] == "key")
        self.assertTrue(key["set"])
        self.assertNotIn("value", key)                                    # gizli deger tarayiciya gitmez
        self.assertNotIn("dogru-anahtar", json.dumps(o["cfg"]))
        self.assertEqual(vals(o["qb"]["result"]["items"])["İndirme"], 2048)
        self.assertEqual(o["qbbad"]["result"]["error"], "auth")
        self.assertTrue(o["qb_no_retry"])
        self.assertTrue(o["off"]["result"]["off"])
        self.assertTrue(o["clear"]["result"]["setup"])
        self.assertEqual(o["anon"], 401)
        saved = json.loads((self.app.DATA / W.FILE).read_text())
        self.assertNotIn("jellyfin", saved)
        self.assertEqual(oct((self.app.DATA / W.FILE).stat().st_mode & 0o777), "0o600")


if __name__ == "__main__":
    unittest.main()
