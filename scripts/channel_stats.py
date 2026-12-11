"""Daily channel statistics for the report: subscribers, views, top videos, alerts.

Uses the YouTube Data API with the existing OAuth token (about 3 quota units a day).
Writes out/stats.md (appended to the daily issue), out/subs.txt (for the issue title)
and data/stats_history.json (daily snapshots, used for day-over-day deltas).
Watch hours need the YouTube Analytics API scope, which the token doesn't have yet.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from upload_youtube import get_youtube_client

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "data" / "upload_queue.json"
HISTORY = ROOT / "data" / "stats_history.json"
OUT = ROOT / "out"
YPP_SUBS = 1000
YPP_SHORTS_VIEWS_90D = 10_000_000
KEEP_DAYS = 120


def _n(x) -> int:
    return int(x or 0)


def _fmt_delta(d: int | None) -> str:
    if d is None:
        return ""
    return f" ({'+' if d >= 0 else ''}{d:,})"


def fetch(youtube):
    ch = youtube.channels().list(part="statistics,contentDetails,snippet", mine=True).execute()["items"][0]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while True:
        page = youtube.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, pageToken=token).execute()
        ids += [it["contentDetails"]["videoId"] for it in page.get("items", [])]
        token = page.get("nextPageToken")
        if not token:
            break
    videos = []
    for i in range(0, len(ids), 50):
        res = youtube.videos().list(part="snippet,statistics,status,contentDetails", id=",".join(ids[i:i + 50])).execute()
        videos += res.get("items", [])
    return ch, videos


def build_report(ch, videos, history, queue) -> tuple[str, dict]:
    labels = {}
    for lang, fmts in queue.get("videos", {}).items():
        for fmt, vid in (fmts or {}).items():
            if vid:
                labels[vid] = (lang, "Short" if fmt == "9x16" else "Video")
    prev = history[-1] if history else None
    prev_views = (prev or {}).get("videos", {})

    st = ch["statistics"]
    subs, views, count = _n(st.get("subscriberCount")), _n(st.get("viewCount")), _n(st.get("videoCount"))
    rows = []
    for v in videos:
        s = v.get("statistics", {})
        vid = v["id"]
        lang, kind = labels.get(vid, ("?", "Short" if "#shorts" in v["snippet"].get("title", "").lower() else "Video"))
        vv = _n(s.get("viewCount"))
        rows.append({
            "id": vid, "lang": lang, "kind": kind, "title": v["snippet"]["title"],
            "views": vv, "likes": _n(s.get("likeCount")), "comments": _n(s.get("commentCount")),
            "delta": vv - prev_views[vid] if vid in prev_views else None,
            "privacy": v["status"].get("privacyStatus"), "upload": v["status"].get("uploadStatus"),
            "rejection": v["status"].get("rejectionReason"), "region": v.get("contentDetails", {}).get("regionRestriction"),
            "published": v["snippet"].get("publishedAt", ""),
        })

    d_subs = subs - prev["subs"] if prev else None
    d_views = views - prev["views"] if prev else None
    shorts_views = sum(r["views"] for r in rows if r["kind"] == "Short")
    long_views = sum(r["views"] for r in rows if r["kind"] == "Video")

    title = ch.get("snippet", {}).get("title", "")
    L = ["## Channel" + (f": {title}" if title else ""), f"- Subscribers: **{subs:,}**{_fmt_delta(d_subs)}",
         f"- Total views: **{views:,}**{_fmt_delta(d_views)} · videos: {count}",
         f"- Views split: long videos {long_views:,} · Shorts {shorts_views:,}",
         f"- Monetization (YPP) progress: subscribers {subs:,}/{YPP_SUBS:,} ({min(100, subs * 100 // YPP_SUBS)}%) · "
         f"Shorts views (lifetime, the 90-day window needs Analytics) {shorts_views:,}/{YPP_SHORTS_VIEWS_90D:,}",
         "- Watch hours (4,000 needed): not available yet; the Analytics API permission is needed."]

    def table(title, items, key):
        out = ["", f"## {title}", "| # | Country | Type | Views | Today | Likes | Comments |", "|---|---|---|---|---|---|---|"]
        for i, r in enumerate(items, 1):
            today = "" if r["delta"] is None else f"{'+' if r['delta'] >= 0 else ''}{r['delta']:,}"
            out.append(f"| {i} | [{r['lang']}](https://youtu.be/{r['id']}) | {r['kind']} | {r['views']:,} | {today} | {r['likes']:,} | {r['comments']:,} |")
        return out if items else ["", f"## {title}", "- No data yet."]

    L += table("Most viewed (all time, top 5)", sorted(rows, key=lambda r: -r["views"])[:5], "views")
    gainers = [r for r in rows if r["delta"]]
    L += table("Biggest gains since yesterday (top 5)", sorted(gainers, key=lambda r: -r["delta"])[:5], "delta")

    by_lang = {}
    for r in rows:
        by_lang[r["lang"]] = by_lang.get(r["lang"], 0) + r["views"]
    ranking = sorted(by_lang.items(), key=lambda kv: -kv[1])
    L += ["", "## Countries by views", "- " + " · ".join(f"{k} {v:,}" for k, v in ranking[:12]) if ranking else "- No data yet."]

    alerts = []
    for r in rows:
        if r["upload"] not in (None, "processed", "uploaded"):
            alerts.append(f"{r['lang']} {r['kind']} [{r['id']}](https://youtu.be/{r['id']}): upload {r['upload']} {r['rejection'] or ''}".strip())
        if r["privacy"] != "public":
            alerts.append(f"{r['lang']} {r['kind']} [{r['id']}](https://youtu.be/{r['id']}) is {r['privacy']}")
        if r["region"]:
            alerts.append(f"{r['lang']} {r['kind']} [{r['id']}](https://youtu.be/{r['id']}) has region restrictions (possible claim)")
    if d_subs is not None and d_subs < 0:
        alerts.append(f"Subscribers dropped by {-d_subs}")
    L += ["", "## Alerts"] + ([f"- {a}" for a in alerts] or ["- None."])

    snapshot = {"date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "subs": subs, "views": views,
                "video_count": count, "videos": {r["id"]: r["views"] for r in rows}}
    return "\n".join(L) + "\n", snapshot


def main() -> None:
    OUT.mkdir(exist_ok=True)
    queue = json.loads(QUEUE.read_text(encoding="utf-8"))
    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    try:
        ch, videos = fetch(get_youtube_client())
    except Exception as exc:  # stats must never break the daily run
        (OUT / "stats.md").write_text(f"## Channel\n- Statistics unavailable today: {exc}\n", encoding="utf-8")
        return
    md, snap = build_report(ch, videos, history, queue)
    (OUT / "stats.md").write_text(md, encoding="utf-8")
    (OUT / "subs.txt").write_text(str(snap["subs"]), encoding="utf-8")
    history = [h for h in history if h["date"] != snap["date"]] + [snap]
    HISTORY.write_text(json.dumps(history[-KEEP_DAYS:], indent=1) + "\n", encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
