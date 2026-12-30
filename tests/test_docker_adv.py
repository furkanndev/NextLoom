import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

import docker_adv


class TestDockerAdv(unittest.TestCase):
    def test_validate_custom_app(self):
        err, parsed = docker_adv.validate_custom_app(
            "my-wiki",
            "My Wiki",
            "services:\n  wiki:\n    image: alpine:latest\n",
            True,
            None,
            {"immich", "memos"},
        )
        self.assertIsNone(err)
        self.assertEqual(parsed["id"], "my-wiki")

        err_dup, _ = docker_adv.validate_custom_app("immich", "Immich", "services:\n  a:\n", False, None, {"immich"})
        self.assertIsNotNone(err_dup)

        err_bad_id, _ = docker_adv.validate_custom_app("Bad_ID!", "X", "services:\n  a:\n", False, None, set())
        self.assertIsNotNone(err_bad_id)

        err_no_svc, _ = docker_adv.validate_custom_app("app1", "X", "version: '3'\n", False, None, set())
        self.assertIsNotNone(err_no_svc)

    def test_parse_docker_volumes(self):
        vol_ls = '{"Name":"vol_used","Driver":"local","Mountpoint":"/var/lib/docker/volumes/vol_used/_data"}\n{"Name":"vol_orphan","Driver":"local","Mountpoint":"/var/lib/docker/volumes/vol_orphan/_data"}\n'
        df_v = '{"Volumes":[{"Name":"vol_used","Size":"120MB","Links":1},{"Name":"vol_orphan","Size":"450MB","Links":0}]}\n'
        ps_insp = '{"Name":"/immich","Mounts":[{"Type":"volume","Name":"vol_used"}]}\n'
        vols = docker_adv.parse_docker_volumes(vol_ls, df_v, ps_insp)
        self.assertEqual(len(vols), 2)
        self.assertEqual(vols[0]["name"], "vol_orphan")
        self.assertEqual(vols[0]["used_by"], [])
        self.assertEqual(vols[0]["size"], "450MB")
        self.assertEqual(vols[1]["name"], "vol_used")
        self.assertEqual(vols[1]["used_by"], ["immich"])


if __name__ == "__main__":
    unittest.main()
