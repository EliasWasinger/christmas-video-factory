"""Main cloud pipeline orchestrator: builds audio, renders 16:9 & 9:16 videos, and uploads to YouTube."""

import json
import os
import subprocess
from pathlib import Path

from build_audio import build_audio_and_timings, build_sung_audio_and_timings
from captions import write_caption_files
from lyrics import resolve_lines
from metadata import build_metadata
from upload_youtube import upload_birthday_video

ROOT = Path(__file__).resolve().parent.parent
LANGUAGES_PATH = ROOT / "data" / "languages.json"
QUEUE_PATH = ROOT / "queue" / "pending.json"
MAX_JOBS_PER_RUN = int(os.environ.get("MAX_JOBS_PER_RUN", "3"))


def _load_catalog() -> dict[str, dict]:
    items = json.loads(LANGUAGES_PATH.read_text(encoding="utf-8"))
    return {item["id"]: item for item in items}


def _process_one(name: str, entry: dict, job_id: str, dry_run: bool, privacy: str) -> tuple[str | None, str | None]:
    if entry.get("copyright_status") == "copyright_restricted":
        print(f"[copyright-notice] {entry['id']} ({entry['song_title']}) is marked copyright_restricted; avoid monetizing.")

    work_dir = ROOT / "out" / job_id
    if os.environ.get("AUDIO_MODE", "spoken").lower() == "sung":
        timings = build_sung_audio_and_timings(name=name, entry=entry, work_dir=work_dir)
    else:
        timings = build_audio_and_timings(name=name, entry=entry, work_dir=work_dir)
    caption_tracks = write_caption_files(entry, timings["lyrics"], work_dir)

    out_16x9 = str((work_dir / "video_16x9.mp4").resolve())
    out_9x16 = str((work_dir / "video_9x16.mp4").resolve())
    out_thumb = str((work_dir / "thumb.png").resolve())

    props = {
        "name": name,
        "entry": entry,
        "timings": timings,
        "out_16x9": out_16x9,
        "out_9x16": out_9x16,
        "out_thumb": out_thumb,
    }
    props_path = work_dir / "props.json"
    props_path.write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8")

    subprocess.run(["node", "renderer/render_video.mjs", str(props_path)], cwd=ROOT, check=True)

    lines = resolve_lines(entry, name)
    ids = []
    for video_path, short in ((out_16x9, False), (out_9x16, True)):
        meta = build_metadata(entry, name, lines, short=short)
        ids.append(upload_birthday_video(
            video_path=video_path,
            title=meta["title"],
            description=meta["description"],
            tags=meta["tags"],
            thumb_path=None if short else out_thumb,
            playlist_title=meta["playlist_title"],
            privacy_status=privacy,
            dry_run=dry_run,
            caption_tracks=caption_tracks,
            default_language=meta["default_language"],
            localizations=meta["localizations"],
            existing_video_id=None if short else (os.environ.get("EXISTING_16X9_ID", "").strip() or None),
        ))
    id_16x9, id_9x16 = ids
    (work_dir / "youtube_ids.json").write_text(json.dumps({"16x9": id_16x9, "9x16": id_9x16}), encoding="utf-8")
    return id_16x9, id_9x16


def main() -> None:
    catalog = _load_catalog()
    dry_run = os.environ.get("DRY_RUN", "true").lower() == "true"
    safe_copyright_only = os.environ.get("SAFE_COPYRIGHT_ONLY", "false").lower() == "true"
    if os.environ.get("TTS_PROVIDER", "auto").lower() == "silent" and not dry_run:
        raise ValueError("TTS_PROVIDER=silent is for smoke tests only and requires DRY_RUN=true")
    privacy = os.environ.get("YOUTUBE_PRIVACY_STATUS", "private")

    input_name = os.environ.get("INPUT_NAME", "").strip()
    input_lang = os.environ.get("INPUT_LANGUAGE_ID", "").strip()

    generic = os.environ.get("INPUT_GENERIC", "false").lower() == "true"
    if generic and input_lang:
        if input_lang not in catalog:
            raise KeyError(f"Unknown language_id: {input_lang}")
        entry = catalog[input_lang]
        if safe_copyright_only and entry.get("copyright_status") != "public_domain":
            raise ValueError(f"Skipped {input_lang}: copyright_status is {entry.get('copyright_status')}")
        _process_one("", entry, f"generic-{input_lang}", dry_run, privacy)
        return

    if input_name and input_lang:
        if input_lang not in catalog:
            raise KeyError(f"Unknown language_id: {input_lang}")
        entry = catalog[input_lang]
        if safe_copyright_only and entry.get("copyright_status") != "public_domain":
            raise ValueError(f"Skipped {input_lang}: copyright_status is {entry.get('copyright_status')}")
        safe_slug = f"manual-{input_lang}-{''.join(c for c in input_name if c.isalnum())}"
        _process_one(input_name, entry, safe_slug, dry_run, privacy)
        return

    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    processed = 0
    for job in queue:
        if job.get("status") != "pending":
            continue
        if processed >= MAX_JOBS_PER_RUN:
            break
        lang_id = job["language_id"]
        if lang_id not in catalog:
            raise KeyError(f"Unknown language_id in queue: {lang_id}")
        entry = catalog[lang_id]
        if safe_copyright_only and entry.get("copyright_status") != "public_domain":
            print(f"[skip] {job['id']} ({lang_id}): copyright_restricted while SAFE_COPYRIGHT_ONLY=true")
            continue
        id_16, id_9 = _process_one(job["name"], entry, job["id"], dry_run, privacy)
        if not dry_run:
            job["status"] = "uploaded"
            job["youtube_16x9_id"] = id_16
            job["youtube_9x16_id"] = id_9
        processed += 1

    if not dry_run and processed > 0:
        QUEUE_PATH.write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[pipeline] Done. Processed {processed} job(s) (dry_run={dry_run}).")


if __name__ == "__main__":
    main()
