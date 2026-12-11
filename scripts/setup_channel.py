"""Apply channel branding from data/channel.json via YouTube Data API v3 (channels.update + channelBanners.insert).
Dry-run by default: prints the changes. The channel itself, its handle and profile picture are set in YouTube Studio."""

import json
import os
from pathlib import Path

from googleapiclient.http import MediaFileUpload

ROOT = Path(__file__).resolve().parent.parent


def keywords_string(keywords: list[str]) -> str:
    return " ".join(f'"{k}"' if " " in k else k for k in keywords)


def main() -> None:
    cfg = json.loads((ROOT / "data" / "channel.json").read_text(encoding="utf-8"))
    dry_run = os.environ.get("DRY_RUN", "true").lower() == "true"
    banner = ROOT / "out" / "branding" / "banner.png"
    branding = {
        "channel": {
            "description": cfg["description"][:1000],
            "keywords": keywords_string(cfg["keywords"])[:500],
            "country": cfg["country"],
            "defaultLanguage": cfg["default_language"],
        }
    }
    if dry_run:
        print("[channel DRY_RUN] brandingSettings:", json.dumps(branding, ensure_ascii=False, indent=2))
        print(f"[channel DRY_RUN] banner: {banner} exists={banner.exists()}")
        return

    from upload_youtube import get_youtube_client

    youtube = get_youtube_client()
    channel = youtube.channels().list(part="id,snippet,brandingSettings", mine=True).execute()["items"][0]
    print(f"[channel] Updating {channel['snippet']['title']} ({channel['id']})")
    if banner.exists():
        url = youtube.channelBanners().insert(media_body=MediaFileUpload(str(banner), mimetype="image/png")).execute()["url"]
        branding["image"] = {"bannerExternalUrl": url}
    # channels.update replaces brandingSettings as a whole, so keep fields we don't manage.
    current = channel.get("brandingSettings", {})
    merged = {**current, "channel": {**current.get("channel", {}), **branding["channel"]}}
    if "image" in branding:
        merged["image"] = branding["image"]
    youtube.channels().update(part="brandingSettings", body={"id": channel["id"], "brandingSettings": merged}).execute()
    print("[channel] Branding updated.")


if __name__ == "__main__":
    main()
