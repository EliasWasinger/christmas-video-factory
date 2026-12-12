"""Render and set custom thumbnails for already-published 16:9 videos (e.g. after phone verification)."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from googleapiclient.http import MediaFileUpload  # noqa: E402
from lyrics import resolve_lines  # noqa: E402
from upload_youtube import get_youtube_client  # noqa: E402


def main() -> int:
    catalog = {e["id"]: e for e in json.loads((ROOT / "data" / "languages.json").read_text(encoding="utf-8"))}
    queue = json.loads((ROOT / "data" / "upload_queue.json").read_text(encoding="utf-8"))
    jobs = []
    for key, ids in queue.get("videos", {}).items():
        lang, _, variant = key.partition("|")
        if ids.get("16x9") and lang in catalog:
            jobs.append((lang, variant, ids["16x9"]))
    youtube = get_youtube_client()
    failures = 0
    for lang, variant, video_id in jobs:
        entry = catalog[lang]
        work = ROOT / "out" / "thumbs" / f"{lang}-{variant or 'generic'}"
        work.mkdir(parents=True, exist_ok=True)
        lines = resolve_lines(entry, variant)
        lyrics = [dict(line, start=9 + 4 * i, end=12.8 + 4 * i) for i, line in enumerate(lines)]
        props = {"name": variant, "entry": entry, "out_thumb": str(work / "thumb.png"),
                 "timings": {"song_start": 9, "total_duration": 12 + 4 * len(lines), "lyrics": lyrics,
                             "greeting_start": 0, "greeting_end": 0}}
        (work / "props.json").write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
        subprocess.run(["node", "renderer/render_thumb.mjs", str(work / "props.json")], cwd=ROOT, check=True)
        try:
            youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(props["out_thumb"])).execute()
            print(f"[thumbs] set {lang} {variant or 'generic'} -> {video_id}")
        except Exception as err:  # noqa: BLE001
            failures += 1
            print(f"[thumbs] FAILED {lang} {video_id}: {err}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
