import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import sambacfg  # noqa: E402

COMPOSE = """services:
  other:
    image: x
    environment:
      - USER=keep
    volumes:
      - ./a:/a

  # yorum
  samba:
    image: dockurr/samba:latest
    environment:
      - TZ=Europe/Istanbul
      - USER=homeuser
      - PASS=${SMB_PASSWORD}
    ports:
      - "445:445"
    volumes:
      - ../files/downloads:/storage
      - ./samba/smb.conf:/etc/samba/smb.conf:ro

  # sonraki servis
  caddy:
    image: caddy:2
    volumes:
      - ./c:/c
"""

CONF = """[global]
    security = user

[NextLoom-Downloads]
    path = /storage
    comment = K55VD Shared Storage
    browseable = yes
    read only = no
    guest ok = no
    valid users = homeuser
    force user = homeuser
    force group = smb
    create mask = 0664
    directory mask = 0775
    oplocks = no
"""


class TestSambaCfg(unittest.TestCase):
    def test_apply_renames_only_samba(self):
        c, s = sambacfg.apply(COMPOSE, CONF, "homeuser-server", False)
        self.assertIn("- USER=homeuser-server\n", c)
        self.assertIn("- USER=keep\n", c)
        self.assertIn("valid users = homeuser-server\n", s)
        self.assertIn("force user = homeuser-server\n", s)
        self.assertEqual(sambacfg.state(c, s), {"user": "homeuser-server", "depo": False})

    def test_depo_on_twice_then_off(self):
        c, s = sambacfg.apply(*sambacfg.apply(COMPOSE, CONF, "homeuser", True), "homeuser", True)
        self.assertEqual(c.count("- /depo:/depo"), 1)
        self.assertEqual(s.count("[Depo]"), 1)
        self.assertIn("path = /depo\n", s)
        self.assertIn("veto files = /lost+found/\n", s)
        self.assertIn("- ./samba/smb.conf:/etc/samba/smb.conf:ro\n      - /depo:/depo\n\n  # sonraki", c)
        self.assertTrue(sambacfg.state(c, s)["depo"])
        self.assertEqual(sambacfg.apply(c, s, "homeuser", False), (COMPOSE, CONF))

    def test_depo_share_follows_the_new_name(self):
        c, s = sambacfg.apply(*sambacfg.apply(COMPOSE, CONF, "homeuser", True), "yeni", True)
        self.assertEqual(s.count("valid users = yeni\n"), 2)
        self.assertNotIn("valid users = homeuser\n", s)

    def test_bad_names(self):
        for n in ("", "root", "nobody", "daemon", "bin", "smb", "Ali", "a b", "a\nb", "ab\n", "x" * 33):
            self.assertFalse(sambacfg.valid_user(n), repr(n))
        self.assertTrue(sambacfg.valid_user("homeuser-server"))
        with self.assertRaises(ValueError):
            sambacfg.apply(COMPOSE, CONF, "root", False)

    def test_unknown_format(self):
        for compose in ("services:\n  caddy:\n    image: caddy\n", "services:\n  samba:\n    image: x\n"):
            with self.assertRaises(ValueError):
                sambacfg.apply(compose, CONF, "homeuser", True)
        with self.assertRaises(ValueError):
            sambacfg.apply(COMPOSE, "[global]\n", "homeuser", False)
