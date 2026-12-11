import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.modules.setdefault("upload_youtube", types.SimpleNamespace(get_youtube_client=lambda: None))

from channel_stats import build_report  # noqa: E402


def video(vid, title, views, privacy="public"):
    return {"id": vid, "snippet": {"title": title, "publishedAt": "2026-12-01T00:00:00Z"},
            "statistics": {"viewCount": str(views), "likeCount": "1", "commentCount": "0"},
            "status": {"privacyStatus": privacy, "uploadStatus": "processed"}, "contentDetails": {}}


class StatsTest(unittest.TestCase):
    def test_report_deltas_and_alerts(self):
        ch = {"statistics": {"subscriberCount": "12", "viewCount": "300", "videoCount": "3"}}
        vids = [video("a", "A", 200), video("b", "B #shorts", 90), video("c", "C", 10, privacy="private")]
        queue = {"videos": {"es-AR": {"16x9": "a", "9x16": "b"}}}
        hist = [{"date": "2026-12-09", "subs": 10, "views": 250, "videos": {"a": 170, "b": 80}}]
        md, snap = build_report(ch, vids, hist, queue)
        self.assertIn("Subscribers: **12** (+2)", md)
        self.assertIn("| 1 | [es-AR](https://youtu.be/a) | Video | 200 | +30 |", md)
        self.assertIn("is private", md)
        self.assertEqual(snap["videos"]["a"], 200)

    def test_first_day_without_history(self):
        ch = {"statistics": {"subscriberCount": "0", "viewCount": "0", "videoCount": "0"}}
        md, snap = build_report(ch, [], [], {"videos": {}})
        self.assertIn("No data yet", md)
        self.assertEqual(snap["subs"], 0)


if __name__ == "__main__":
    unittest.main()
