"""smb.conf + compose uzerinde disk paylasimi donusumleri."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import sambacfg  # noqa: E402
from test_sambacfg import COMPOSE, CONF  # noqa: E402


class DiskShares(unittest.TestCase):
    def test_add_two_then_remove_gives_back_the_original(self):
        c, s = sambacfg.set_disk_share(COMPOSE, CONF, "Film", True)
        c, s = sambacfg.set_disk_share(c, s, "Yedek", True)
        self.assertEqual(c.count("- /mnt/nextloom:/disks:rslave"), 1)
        self.assertEqual(sambacfg.disk_shares(s), ["Film", "Yedek"])
        self.assertIn("[Film]\n    path = /disks/Film\n", s)
        self.assertIn("valid users = homeuser\n", s.split("[Film]")[1])
        c, s = sambacfg.set_disk_share(c, s, "Film", False)
        self.assertEqual(sambacfg.disk_shares(s), ["Yedek"])
        self.assertIn("/mnt/nextloom:/disks", c)
        self.assertEqual(sambacfg.set_disk_share(c, s, "Yedek", False), (COMPOSE, CONF))

    def test_adding_twice_and_removing_a_missing_one_change_nothing(self):
        once = sambacfg.set_disk_share(COMPOSE, CONF, "Film", True)
        self.assertEqual(sambacfg.set_disk_share(*once, "Film", True), once)
        self.assertEqual(sambacfg.set_disk_share(COMPOSE, CONF, "Yok", False), (COMPOSE, CONF))

    def test_name_of_another_share_is_never_touched(self):
        both = sambacfg.apply(COMPOSE, CONF, "homeuser", True)
        for name in ("NextLoom-Downloads", "Depo", "global"):
            for on in (True, False):
                with self.assertRaises(ValueError):
                    sambacfg.set_disk_share(*both, name, on)

    def test_account_and_depot_changes_keep_disk_shares(self):
        c, s = sambacfg.set_disk_share(COMPOSE, CONF, "Film", True)
        c, s = sambacfg.apply(c, s, "yeni", True)
        c, s = sambacfg.apply(c, s, "yeni", False)
        self.assertEqual(sambacfg.disk_shares(s), ["Film"])
        self.assertIn("valid users = yeni\n", s.split("[Film]")[1])
        self.assertIn("/mnt/nextloom:/disks:rslave", c)
        self.assertNotIn("[Depo]", s)


if __name__ == "__main__":
    unittest.main()
