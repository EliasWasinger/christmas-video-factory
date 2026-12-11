import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from captions import build_srt, write_caption_files

LYRICS = [
    {"native": "祝你生日快乐，", "romanized": "Zhù nǐ shēngrì kuàilè,", "translation": "Happy birthday to you,", "start": 1.5, "end": 4.25},
    {"native": "祝你生日快乐！", "romanized": "", "translation": "Happy birthday to you!", "start": 4.25, "end": 3661.0},
]


class BuildSrtTests(unittest.TestCase):
    def test_timestamps_and_numbering(self):
        srt = build_srt(LYRICS, ["native"])
        self.assertIn("1\n00:00:01,500 --> 00:00:04,250\n祝你生日快乐，\n", srt)
        self.assertIn("2\n00:00:04,250 --> 01:01:01,000\n祝你生日快乐！\n", srt)

    def test_romanization_is_second_line_when_present(self):
        srt = build_srt(LYRICS, ["native", "romanized"])
        self.assertIn("祝你生日快乐，\nZhù nǐ shēngrì kuàilè,\n", srt)
        self.assertIn("祝你生日快乐！\n", srt)

    def test_empty_fields_skip_cue(self):
        self.assertEqual(build_srt([{"native": "", "start": 0, "end": 1}], ["native"]), "")


class WriteCaptionFilesTests(unittest.TestCase):
    def test_writes_original_and_english_tracks(self):
        with tempfile.TemporaryDirectory() as tmp:
            tracks = write_caption_files({"id": "zh-CN", "language": "中文 (普通话)"}, LYRICS, Path(tmp))
            self.assertEqual([t["language"] for t in tracks], ["zh-CN", "en"])
            self.assertTrue(all(Path(t["path"]).exists() for t in tracks))

    def test_no_english_track_without_translations(self):
        lyrics = [{"native": "Happy birthday to you", "start": 0, "end": 2}]
        with tempfile.TemporaryDirectory() as tmp:
            tracks = write_caption_files({"id": "en-US", "language": "English"}, lyrics, Path(tmp))
            self.assertEqual([t["language"] for t in tracks], ["en-US"])


if __name__ == "__main__":
    unittest.main()
