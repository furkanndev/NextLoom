"""Parola dogrulama: bos alan anlasilir bir hata verir ve deneme hakkindan dusmez. Linux + aiohttp ister."""
import asyncio
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

try:
    from aiohttp import web
except ImportError:
    web = None


@unittest.skipIf(os.name == "nt" or web is None, "Linux + aiohttp")
class Reauth(unittest.TestCase):
    def setUp(self):
        import app
        import features
        self.app, self.F = app, features
        app.FAILS.clear()
        p = mock.patch.object(app, "check_password", lambda pw: pw == "dogru")
        p.start()
        self.addCleanup(p.stop)
        c = mock.patch.object(app, "client_ip", lambda request: "1.2.3.4")
        c.start()
        self.addCleanup(c.stop)

    def run_reauth(self, pw):
        return asyncio.run(self.F.reauth(self.app, None, pw))

    def test_empty_password_says_so_and_is_not_counted_as_an_attempt(self):
        with self.assertRaises(web.HTTPBadRequest) as e:
            self.run_reauth("")
        self.assertEqual(json.loads(e.exception.text)["error"], "Panel parolasını girin.")
        self.assertEqual(self.app.FAILS, {})

    def test_wrong_password_is_401_with_a_message_that_is_not_the_session_marker(self):
        with self.assertRaises(web.HTTPUnauthorized) as e:
            self.run_reauth("yanlis")
        self.assertEqual(json.loads(e.exception.text)["error"], "Panel parolası hatalı.")


if __name__ == "__main__":
    unittest.main()
