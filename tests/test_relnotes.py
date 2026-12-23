"""Surum notu: imaj etiketlerinden surum/kaynak okuma, buyuk surum karari, sahte kayit defteri ve GitHub ile istemci."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))

import relnotes as R  # noqa: E402

try:
    from aiohttp import ClientSession, web
    from aiohttp.test_utils import TestServer
except ImportError:  # Windows'ta aiohttp yoksa istemci testleri atlanir
    web = None


class Pure(unittest.TestCase):
    def test_is_major(self):
        self.assertTrue(R.is_major("1.9.3", "2.0.0"))
        self.assertTrue(R.is_major("0.3.1", "0.4.0"))
        self.assertFalse(R.is_major("0.3.1", "0.3.9"))
        self.assertFalse(R.is_major("2024.12.1", "2025.1.0"))
        self.assertFalse(R.is_major("10.9.11-ls120", "10.10.0-ls121"))
        self.assertTrue(R.is_major("v1.2", "version-2.0"))
        self.assertFalse(R.is_major(None, "2.0"))
        self.assertFalse(R.is_major("latest", "2.0"))
        self.assertFalse(R.is_major("2.0.0", "1.9.0"))

    def test_source_repo(self):
        self.assertEqual(R.source_repo({"org.opencontainers.image.source": "https://github.com/jellyfin/jellyfin.git"}), "jellyfin/jellyfin")
        self.assertEqual(R.source_repo({"org.label-schema.vcs-url": "https://github.com/a/b/tree/main/docker"}), "a/b")
        self.assertIsNone(R.source_repo({"org.opencontainers.image.source": "https://gitlab.com/a/b"}))
        self.assertIsNone(R.source_repo({"org.opencontainers.image.source": "https://github.com/onlyowner"}))
        self.assertIsNone(R.source_repo({}))

    def test_version_of(self):
        self.assertEqual(R.version_of({"org.opencontainers.image.version": "1.2.3"}), "1.2.3")
        self.assertEqual(R.version_of({"build_version": "Linuxserver.io version:- 10.10.3-ls5 Build-date:- 2026"}), "10.10.3-ls5")
        self.assertIsNone(R.version_of({"org.opencontainers.image.version": "unknown"}))
        self.assertIsNone(R.version_of({}))
        self.assertIsNone(R.version_of(None))

    def test_tag_candidates(self):
        self.assertEqual(R.tag_candidates("1.2.0"), ["1.2.0", "v1.2.0"])
        self.assertEqual(R.tag_candidates("v1.2.0"), ["v1.2.0", "1.2.0"])
        self.assertEqual(R.tag_candidates("10.10.3-ls5"), ["10.10.3-ls5", "v10.10.3-ls5", "10.10.3", "v10.10.3"])


LABELS = {"org.opencontainers.image.version": "2.1.0", "org.opencontainers.image.source": "https://github.com/o/r"}
INDEX = {"mediaType": "application/vnd.oci.image.index.v1+json", "manifests": [
    {"digest": "sha256:arm", "platform": {"architecture": "arm64", "os": "linux"}},
    {"digest": "sha256:amd", "platform": {"architecture": "amd64", "os": "linux"}}]}
MANIFEST = {"mediaType": "application/vnd.oci.image.manifest.v1+json", "config": {"digest": "sha256:cfg"}}


@unittest.skipIf(web is None, "aiohttp gerekli")
class Client(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.seen = []
        self.index = INDEX

        def authed(req):
            return req.headers.get("Authorization") == "Bearer tok"

        async def token(req):
            return web.json_response({"token": "tok"})

        async def manifest(req):
            self.seen.append(("manifest", req.match_info["ref"], req.headers.get("Authorization")))
            if not authed(req):
                realm = str(req.url.origin()) + "/token"
                return web.Response(status=401, headers={"WWW-Authenticate": f'Bearer realm="{realm}",service="t",scope="repository:o/r:pull"'})
            ref = req.match_info["ref"]
            body = self.index if ref == "latest" else MANIFEST if ref == "sha256:amd" else None
            return web.json_response(body) if body else web.Response(status=404)

        async def blob(req):
            self.seen.append(("blob", req.headers.get("Authorization")))
            if not authed(req):
                return web.Response(status=401)
            raise web.HTTPTemporaryRedirect(str(self.cdn.make_url("/cdn/cfg")))

        async def cdn(req):
            self.seen.append(("cdn", req.headers.get("Authorization")))
            return web.json_response({"config": {"Labels": LABELS}})

        reg = web.Application()
        reg.router.add_get("/token", token)
        reg.router.add_get("/v2/o/r/manifests/{ref}", manifest)
        reg.router.add_get("/v2/o/r/blobs/{d}", blob)
        self.reg = TestServer(reg)
        cdn_app = web.Application()
        cdn_app.router.add_get("/cdn/cfg", cdn)
        self.cdn = TestServer(cdn_app, host="localhost")   # farkli alan adi: 127.0.0.1 yerine localhost
        await self.reg.start_server()
        await self.cdn.start_server()
        self.s = ClientSession()

    async def asyncTearDown(self):
        await self.s.close()
        await self.reg.close()
        await self.cdn.close()

    def base(self):
        return str(self.reg.make_url("")).rstrip("/")

    async def test_labels_through_index_and_cdn_redirect(self):
        lab = await R.remote_labels(self.s, "x", "o/r", "latest", base=self.base())
        self.assertEqual(lab, LABELS)
        self.assertIn(("cdn", None), self.seen)          # yetki basligi baska alan adina gitmedi
        self.assertIn(("manifest", "sha256:amd", "Bearer tok"), self.seen)

    async def test_missing_arch_is_none(self):
        self.index = {**INDEX, "manifests": INDEX["manifests"][:1]}
        self.assertIsNone(await R.remote_labels(self.s, "x", "o/r", "latest", base=self.base()))

    async def test_single_manifest_tag(self):
        self.index = MANIFEST
        self.assertEqual(await R.remote_labels(self.s, "x", "o/r", "latest", base=self.base()), LABELS)


@unittest.skipIf(web is None, "aiohttp gerekli")
class Notes(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls, self.mode = [], "ok"

        async def rel(req):
            tag = req.match_info["tag"]
            self.calls.append(tag)
            if self.mode == "limit":
                return web.Response(status=403)
            if tag != "1.2.0":
                return web.Response(status=404)
            return web.json_response({"name": "Sürüm 1.2", "tag_name": "1.2.0", "body": "x" * 2000, "html_url": "https://github.com/o/r/releases/tag/1.2.0"})

        app = web.Application()
        app.router.add_get("/repos/o/r/releases/tags/{tag}", rel)
        self.srv = TestServer(app)
        await self.srv.start_server()
        self.s = ClientSession()
        self.api = str(self.srv.make_url("")).rstrip("/")

    async def asyncTearDown(self):
        await self.s.close()
        await self.srv.close()

    async def test_found_after_v_prefix_miss(self):
        n = await R.fetch_notes(self.s, "o/r", "v1.2.0", api=self.api)
        self.assertTrue(n["found"])
        self.assertEqual(n["title"], "Sürüm 1.2")
        self.assertEqual(n["url"], "https://github.com/o/r/releases/tag/1.2.0")
        self.assertLessEqual(len(n["body"]), R.BODY_MAX + 1)
        self.assertEqual(self.calls, ["v1.2.0", "1.2.0"])

    async def test_rate_limit_gives_releases_link(self):
        self.mode = "limit"
        n = await R.fetch_notes(self.s, "o/r", "1.2.0", api=self.api)
        self.assertFalse(n["found"])
        self.assertEqual(n["url"], "https://github.com/o/r/releases")
        self.assertTrue(n["limited"])
        self.assertEqual(self.calls, ["1.2.0"])          # sinira takilinca baska etiket denenmez

    async def test_not_found(self):
        n = await R.fetch_notes(self.s, "o/r", "9.9.9", api=self.api)
        self.assertFalse(n["found"])
        self.assertFalse(n["limited"])
        self.assertEqual(n["url"], "https://github.com/o/r/releases")


@unittest.skipIf(web is None, "aiohttp gerekli")
class Api(unittest.TestCase):
    def setUp(self):
        import asyncio, os, shutil, tempfile, time
        from unittest import mock
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        env = mock.patch.dict(os.environ, HLP_DATA=str(t / "data"))
        env.start()
        self.addCleanup(env.stop)
        import app
        self.app, self.asyncio, self.time, self.calls = app, asyncio, time, []

        async def known(name):
            return name == "jellyfin"

        self.notes = {"found": True, "title": "T", "body": "B", "url": "https://github.com/o/r/releases/tag/2.0.0"}

        async def fake_notes(s, repo, ver, api="x"):
            self.calls.append((repo, ver))
            return self.notes

        for p in (mock.patch.object(app, "known_container", known), mock.patch.object(R, "fetch_notes", fake_notes)):
            p.start()
            self.addCleanup(p.stop)
        app.SVC_UPDATES.clear()
        self.addCleanup(app.SVC_UPDATES.clear)

    def get(self, *paths):
        async def go():
            self.app.SESSIONS["t"] = self.time.time() + 600
            from aiohttp.test_utils import TestClient
            async with TestClient(TestServer(self.app.make_app()), cookies={"hl_session": "t"}) as c:
                out = []
                for p in paths:
                    r = await c.get(p)
                    out.append((r.status, await r.json()))
                return out
        return self.asyncio.run(go())

    def test_notes_cached_and_unknown_rejected(self):
        self.app.SVC_UPDATES["jellyfin"] = {"state": "available", "to": "2.0.0", "repo": "o/r"}
        res = self.get("/api/svcupdate/jellyfin/notes", "/api/svcupdate/jellyfin/notes", "/api/svcupdate/yok/notes")
        self.assertEqual(res[0], (200, {"found": True, "title": "T", "body": "B", "url": "https://github.com/o/r/releases/tag/2.0.0"}))
        self.assertEqual(res[1][1], res[0][1])
        self.assertEqual(self.calls, [("o/r", "2.0.0")])       # ikinci istek onbellekten
        self.assertEqual(res[2][0], 400)

    def test_rate_limited_lookup_is_not_cached(self):
        self.app.SVC_UPDATES["jellyfin"] = {"state": "available", "to": "3.0.0", "repo": "o/r"}   # diger testlerin onbelleginden ayri
        self.notes = {"found": False, "title": "", "body": "", "url": "https://github.com/o/r/releases", "limited": True}
        self.get("/api/svcupdate/jellyfin/notes", "/api/svcupdate/jellyfin/notes")
        self.assertEqual(len(self.calls), 2)                     # sinir kalkinca yeniden sorulur

    def test_check_containers_fills_version_fields(self):
        from unittest import mock
        import features, updates
        ps = [{"Names": "jellyfin", "State": "running", "Labels": ""}, {"Names": "vaultwarden", "State": "running", "Labels": ""}]
        lab_calls = []

        async def fake_state():
            return ps, {}

        async def fake_sh(*cmd, timeout=20, stdin=None, sudo=False, mut=False):
            if cmd[:2] == ("docker", "inspect"):
                return 0, "/jellyfin|sha256:j|jellyfin/jellyfin:latest\n/vaultwarden|sha256:v|vaultwarden/server:latest\n"
            if cmd[:3] == ("docker", "image", "inspect"):
                return 0, ('sha256:j|jellyfin/jellyfin@sha256:jold|{"org.opencontainers.image.version":"1.4.0"}\n'
                           'sha256:v|vaultwarden/server@sha256:vnow|{"a|b":"pipe icinde"}\n')
            return 0, ""

        class Resp:
            def __init__(self, url):
                self.status, self.url = 200, url
                self.headers = {"Docker-Content-Digest": "sha256:jnew" if "jellyfin" in url else "sha256:vnow"}

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

        class Sess:
            def __init__(self, *a, **k):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            def head(self, url, **k):
                return Resp(url)

        async def fake_labels(s, reg, repo, tag, arch="amd64", base=None):
            lab_calls.append(repo)
            return {"org.opencontainers.image.version": "2.0.0", "org.opencontainers.image.source": "https://github.com/jellyfin/jellyfin"}

        async def no_notify(*a, **k):
            return None

        patches = [mock.patch.object(self.app, "docker_state", fake_state), mock.patch.object(features, "sh", fake_sh),
                   mock.patch.object(updates, "ClientSession", Sess), mock.patch.object(R, "remote_labels", fake_labels),
                   mock.patch.object(self.app.shutil, "which", lambda n: "/usr/bin/" + n),
                   mock.patch.object(self.app, "notify_send", no_notify, create=True)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.app.make_app()
        self.asyncio.run(self.app.check_containers())
        j, v = self.app.SVC_UPDATES["jellyfin"], self.app.SVC_UPDATES["vaultwarden"]
        self.assertEqual((j["state"], j["from"], j["to"], j["major"], j["repo"]), ("available", "1.4.0", "2.0.0", True, "jellyfin/jellyfin"))
        self.assertEqual(v["state"], "current")
        self.assertNotIn("to", v)
        self.asyncio.run(self.app.check_containers())            # ayni uzak ozet: etiketler yeniden okunmaz
        self.assertEqual(lab_calls, ["jellyfin/jellyfin"])
        self.assertEqual(self.app.SVC_UPDATES["jellyfin"]["to"], "2.0.0")

    def test_no_version_means_no_network(self):
        self.app.SVC_UPDATES["jellyfin"] = {"state": "available", "to": None, "repo": "o/r"}
        (st, js), = self.get("/api/svcupdate/jellyfin/notes")
        self.assertEqual((st, js["found"], js["url"]), (200, False, "https://github.com/o/r/releases"))
        self.assertEqual(self.calls, [])

    def test_info_fields(self):
        self.app.make_app()
        f = self.app.update_info_fields
        old = {"org.opencontainers.image.version": "1.4.0"}
        new = {"org.opencontainers.image.version": "2.0.0", "org.opencontainers.image.source": "https://github.com/o/r"}
        self.assertEqual(f(old, new), {"from": "1.4.0", "to": "2.0.0", "major": True, "repo": "o/r"})
        self.assertEqual(f(old, {}), {"from": "1.4.0", "to": None, "major": False, "repo": None})
        self.assertEqual(f(old, old)["to"], None)                # ayni etiket: yeni surum bilinmiyor


if __name__ == "__main__":
    unittest.main()
