import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import upload_queue as uq  # noqa: E402


def queue(min_views=500):
    return {"settings": {"keep_public_min_views": min_views}, "family_uploaded": ["it-IT"], "retired": [],
            "videos": {"it-IT": {"16x9": "long", "9x16": "hit"}, "it-IT:festive": {"9x16": "edge"}}}


class RetireReplacedTest(unittest.TestCase):
    def retire(self, q, views, code=0):
        self.hidden = None

        def run(cmd, cwd, env):
            self.hidden = env["VIDEO_IDS"].split(",")
            return types.SimpleNamespace(returncode=code)

        side = views if isinstance(views, Exception) else None
        with mock.patch.object(uq, "view_counts", side_effect=side, return_value=views), \
                mock.patch.object(uq.subprocess, "run", side_effect=run):
            return uq.retire_replaced(q)

    def test_popular_videos_stay_public(self):
        q = queue()
        done, kept = self.retire(q, {"long": 499, "hit": 978, "edge": 500})
        self.assertEqual(self.hidden, ["long"])
        self.assertEqual((done, q["retired"]), (["it-IT"], ["it-IT"]))
        self.assertEqual(len(kept), 2)
        self.assertIn("it-IT Short", kept[0])

    def test_all_popular_hides_nothing_and_does_not_repeat(self):
        q = queue()
        done, kept = self.retire(q, {"long": 900, "hit": 978, "edge": 501})
        self.assertIsNone(self.hidden)
        self.assertEqual((done, len(kept), q["retired"]), ([], 3, ["it-IT"]))

    def test_unknown_views_hide_nothing_and_retry(self):
        q = queue()
        self.assertEqual(self.retire(q, RuntimeError("quota")), ([], []))
        self.assertIsNone(self.hidden)
        self.assertEqual(q["retired"], [])

    def test_failed_privacy_change_retries(self):
        q = queue()
        self.assertEqual(self.retire(q, {"hit": 978}, code=1), ([], []))
        self.assertEqual(q["retired"], [])

    def test_zero_turns_the_rule_off(self):
        self.retire(queue(0), {})
        self.assertEqual(self.hidden, ["long", "hit", "edge"])


if __name__ == "__main__":
    unittest.main()
