"""Daily publisher driven by data/upload_queue.json.

1. Countries first: up to settings.generic_per_run languages from "pending" (generic sung video + Short).
2. Only when no country is pending: the ACE-Step "family" sung version (settings.family_enabled), an instrumental karaoke version of each published carol that has
   a score (settings.karaoke_enabled, default true; no sung track needed), then up to
   settings.named_per_run popular-name versions, round-robin across published languages.
A failure stops the batch (upload limit, quota, transient error); the item stays queued for the next run.
Video IDs are recorded and docs/STATUS.md is regenerated after every run."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lyrics import song_slug  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "data" / "upload_queue.json"
CATALOG = ROOT / "data" / "languages.json"
STATUS = ROOT / "docs" / "STATUS.md"
REPORT = ROOT / "out" / "report.md"


def has_track(lang: str, name: str = "") -> bool:
    base = ROOT / "assets" / "songs" / lang / song_slug(name)
    return any(base.with_suffix(ext).exists() for ext in (".opus", ".wav"))


def job_dir(lang: str, name: str) -> Path:
    if not name:
        return ROOT / "out" / f"generic-{lang}"
    return ROOT / "out" / f"manual-{lang}-{''.join(c for c in name if c.isalnum())}"


def publish(lang: str, name: str) -> dict | None:
    env = {**os.environ, "INPUT_LANGUAGE_ID": lang, "INPUT_NAME": name, "INPUT_GENERIC": "false" if name else "true"}
    print(f"[queue] Publishing {lang} {name or '(generic)'}")
    if subprocess.run([sys.executable, "scripts/run_pipeline.py"], cwd=ROOT, env=env).returncode != 0:
        return None
    ids_file = job_dir(lang, name) / "youtube_ids.json"
    return json.loads(ids_file.read_text(encoding="utf-8")) if ids_file.exists() else {}


def view_counts(ids: list[str]) -> dict[str, int]:
    """Live views per video ID (1 quota unit)."""
    from upload_youtube import get_youtube_client  # lazy: only this step needs the Google libraries here

    items = get_youtube_client().videos().list(part="statistics", id=",".join(ids)).execute().get("items", [])
    return {i["id"]: int(i["statistics"].get("viewCount", 0)) for i in items}


def retire_replaced(queue: dict) -> tuple[list[str], list[str]]:
    """Once a language's Family Sing-Along (ACE-Step) is live, set its old AI-voice videos
    (generic, festive, kids; 16:9 + Short) to private. Approved by the owner on 2026-12-16.
    Videos with settings.keep_public_min_views or more stay public (owner, 2026-12-22); 0 turns that off.
    Returns the languages with hidden videos and one report line per video kept public."""
    retired = queue.setdefault("retired", [])
    min_views = int(queue.get("settings", {}).get("keep_public_min_views", 0))
    done, kept = [], []
    for lang in queue.get("family_uploaded", []):
        if lang in retired:
            continue
        labels = {vid: f"{key} {'Video' if fmt == '16x9' else 'Short'}" for key in (lang, f"{lang}:festive", f"{lang}:kids")
                  for fmt, vid in (queue["videos"].get(key) or {}).items() if vid}
        views = {}
        if labels and min_views > 0:
            try:
                views = view_counts(list(labels))
            except Exception as err:  # unknown views: hide nothing, the next run retries
                print(f"[queue] {lang}: could not read views ({err}); retrying tomorrow")
                break
        popular = [vid for vid in labels if min_views > 0 and views.get(vid, 0) >= min_views]
        ids = [vid for vid in labels if vid not in popular]
        if ids:
            env = {**os.environ, "VIDEO_IDS": ",".join(ids), "YOUTUBE_PRIVACY_STATUS": "private"}
            if subprocess.run([sys.executable, "set_privacy.py"], cwd=ROOT / "scripts", env=env).returncode != 0:
                print(f"[queue] {lang}: could not set old videos private (quota?); retrying tomorrow")
                break
            done.append(lang)
        kept += [f"[{labels[vid]}](https://youtu.be/{vid}) ({views[vid]:,} views)" for vid in popular]
        retired.append(lang)
    return done, kept


def next_named(queue: dict, catalog: dict[str, dict]) -> list[tuple[str, str]]:
    """Round-robin: every published language gets its 1st name before any gets its 2nd."""
    done = set(queue["named_uploaded"])
    langs = [lang for lang in queue["uploaded"] if catalog.get(lang, {}).get("popular_names")]
    depth = max((len(catalog[lang]["popular_names"]) for lang in langs), default=0)
    picks = []
    for i in range(depth):
        for lang in langs:
            names = catalog[lang]["popular_names"]
            if i < len(names):
                key = f"{lang}:{names[i]['native']}"
                if key not in done and has_track(lang, names[i]["native"]):
                    picks.append((lang, names[i]["native"]))
    return picks


def write_status(queue: dict, catalog: dict[str, dict]) -> None:
    def links(key: str) -> str:
        ids = queue["videos"].get(key) or {}
        return " · ".join(f"[{fmt}](https://youtu.be/{vid})" for fmt, vid in ids.items() if vid) or "-"

    total_names = sum(len(catalog[lang].get("popular_names", [])) for lang in queue["uploaded"] + queue["pending"])
    lines = [
        "# Channel status",
        "",
        f"_Updated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC by the Daily upload workflow._",
        "",
        f"- Countries published: **{len(queue['uploaded'])}**, pending: **{len(queue['pending'])}**",
        f"- Name versions published: **{len(queue['named_uploaded'])}** of {total_names}",
        f"- Pace: {queue['settings']['generic_per_run']} countries/day, then {queue['settings']['named_per_run']} name versions/day",
        "",
        "## Countries",
        "",
        "| Language | Song | Videos |",
        "|---|---|---|",
    ]
    for lang in queue["uploaded"]:
        lines.append(f"| {lang} | {catalog[lang]['song_title'].split('(')[0].strip()} | {links(lang)} |")
    for lang in queue["pending"]:
        lines.append(f"| {lang} | {catalog[lang]['song_title'].split('(')[0].strip()} | pending{'' if has_track(lang) else ' (song not generated yet)'} |")
    if queue["named_uploaded"]:
        lines += ["", "## Name versions", "", "| Version | Videos |", "|---|---|"]
        lines += [f"| {key} | {links(key)} |" for key in queue["named_uploaded"]]
    STATUS.parent.mkdir(exist_ok=True)
    STATUS.write_text("\n".join(lines) + "\n", encoding="utf-8")


def recent_tracks() -> list[str]:
    """Sung tracks committed in the last 24 h (by the 09:15 UTC generation run)."""
    out = subprocess.run(
        ["git", "log", "--since=24 hours ago", "--diff-filter=A", "--name-only", "--pretty=format:", "--", "assets/songs"],
        cwd=ROOT, capture_output=True, text=True,
    ).stdout
    return sorted({line.split("assets/songs/", 1)[-1] for line in out.splitlines() if line.strip()})


def write_report(queue: dict, published: list[str], failures: list[str], kept: list[str] | None = None) -> None:
    def links(key: str) -> str:
        ids = queue["videos"].get(key) or {}
        return " · ".join(f"[{'Video' if fmt == '16x9' else 'Short'}](https://youtu.be/{vid})" for fmt, vid in ids.items() if vid)

    lines = ["## Published today"]
    lines += [f"- **{key}**: {links(key)}" for key in published] or ["- Nothing published today."]
    lines += ["", "## Errors"]
    lines += [f"- {msg}" for msg in failures] or ["- None."]
    if kept:
        lines += ["", "## Replaced but kept public"]
        lines += [f"- {msg}" for msg in kept]
    tracks = recent_tracks()
    lines += ["", "## New sung tracks (last 24 h)"]
    lines += [f"- {t}" for t in tracks] or ["- None."]
    lines += [
        "",
        "## Queue",
        f"- Countries published: {len(queue['uploaded'])}, pending: {len(queue['pending'])} ({', '.join(queue['pending'][:8])}{'…' if len(queue['pending']) > 8 else ''})",
        f"- Name versions published: {len(queue['named_uploaded'])} (enabled: {queue['settings'].get('names_enabled', False)})",
        f"- Karaoke versions published: {len(queue.get('karaoke_uploaded', []))}",
        f"- Family Sing-Along (ACE-Step) published: {len(queue.get('family_uploaded', []))} (enabled: {queue['settings'].get('family_enabled', False)})",
    ]
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    queue = json.loads(QUEUE.read_text(encoding="utf-8"))
    queue.setdefault("named_uploaded", [])
    queue.setdefault("karaoke_uploaded", [])
    queue.setdefault("videos", {})
    queue.setdefault("settings", {"generic_per_run": 3, "named_per_run": 2, "names_enabled": False})
    published: list[str] = []
    failures: list[str] = []
    catalog = {e["id"]: e for e in json.loads(CATALOG.read_text(encoding="utf-8"))}
    settings = queue["settings"]

    def save() -> None:
        QUEUE.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # One daily budget for every upload (each item = 16:9 video + 9:16 Short): countries first,
    # then name versions fill whatever is left. Stays under the channel's ~10 uploads/day limit.
    budget = int(settings.get("max_uploads_per_day", 10))
    per_item = 2
    stop = False

    for lang in list(queue["pending"])[: int(settings["generic_per_run"])]:
        if budget < per_item:
            break
        if not has_track(lang):
            print(f"[queue] {lang}: sung track not generated yet, trying the next one")
            failures.append(f"{lang}: sung track not generated yet (will retry tomorrow)")
            continue
        ids = publish(lang, "")
        if ids is None:
            print(f"[queue] {lang} failed; stopping this batch")
            failures.append(f"{lang}: upload failed, see the workflow log (stays queued for tomorrow)")
            stop = True
            break
        budget -= per_item
        queue["pending"].remove(lang)
        queue["uploaded"].append(lang)
        queue["videos"][lang] = ids
        published.append(lang)
        save()

    if stop:
        pass
    elif queue["pending"]:
        print(f"[queue] {len(queue['pending'])} countries still pending; variants start after them.")
    else:
        from accompaniment import line_beat_spans
        from midi_builder import MELODIES

        def karaoke_ready(lang: str) -> bool:
            entry = catalog.get(lang, {})
            spec = MELODIES.get(entry.get("melody_id"))
            if not spec:
                return False
            total = sum(float(d) for _, d in spec["notes"])
            return line_beat_spans(entry, len(entry["lyrics_lines"]), total) is not None

        # Score-based variants, independent of name versions:
        # "family" = ACE-Step sung cover (needs assets/songs/<id>/family.opus), "karaoke" = instrumental.
        passes = [("family", "family_uploaded", settings.get("family_enabled", False), has_track),
                  ("karaoke", "karaoke_uploaded", settings.get("karaoke_enabled", True), lambda l, n: True)]
        for variant, done_key, enabled, track_ok in passes:
            if not enabled or stop:
                continue
            queue.setdefault(done_key, [])
            for lang in queue["uploaded"]:
                if budget < per_item:
                    break
                if lang in queue[done_key] or not karaoke_ready(lang) or not track_ok(lang, variant):
                    continue  # needs a score, per-line beats that add up to it, and (family) the ACE track
                ids = publish(lang, variant)
                if ids is None:
                    print(f"[queue] {lang}:{variant} failed; stopping this batch")
                    failures.append(f"{lang}:{variant}: upload failed, see the workflow log")
                    stop = True  # quota/limit errors also land here; retry tomorrow
                    break
                budget -= per_item
                queue[done_key].append(lang)
                queue["videos"][f"{lang}:{variant}"] = ids
                published.append(f"{lang}:{variant}")
                save()
        if not settings.get("names_enabled"):
            print("[queue] Name versions are disabled (settings.names_enabled=false).")
        for lang, name in ([] if stop or not settings.get("names_enabled") else next_named(queue, catalog)):
            if budget < per_item:
                break
            if not has_track(lang, name):
                continue  # not generated yet; the song cron fills it in
            ids = publish(lang, name)
            if ids is None:
                print(f"[queue] {lang}:{name} failed; stopping this batch")
                failures.append(f"{lang}:{name}: upload failed, see the workflow log")
                break
            budget -= per_item
            key = f"{lang}:{name}"
            queue["named_uploaded"].append(key)
            queue["videos"][key] = ids
            published.append(key)
            save()

    kept: list[str] = []
    if settings.get("retire_replaced", False) and not stop:
        hidden, kept = retire_replaced(queue)
        for lang in hidden:
            published.append(f"{lang}: old AI-voice videos set private")
    save()
    write_status(queue, catalog)
    write_report(queue, published, failures, kept)
    if failures and not published:
        sys.exit(1)  # make the run red so GitHub also flags it
    print(f"[queue] countries pending: {len(queue['pending'])}, name versions published: {len(queue['named_uploaded'])}")


if __name__ == "__main__":
    main()
