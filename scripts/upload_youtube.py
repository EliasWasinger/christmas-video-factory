"""Upload rendered birthday videos, custom thumbnails, and language playlists via YouTube Data API v3."""

import os
import time

from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

_PLAYLIST_CACHE: dict[str, str] = {}


def _retry(call, what: str, attempts: int = 5):
    """Retry transient YouTube errors (409 SERVICE_UNAVAILABLE right after playlist creation, 5xx)."""
    for attempt in range(1, attempts + 1):
        try:
            return call()
        except HttpError as err:
            if err.resp.status not in (409, 500, 502, 503, 504) or attempt == attempts:
                raise
            wait = 5 * attempt
            print(f"[youtube] {what}: HTTP {err.resp.status}, retrying in {wait}s ({attempt}/{attempts})")
            time.sleep(wait)


def _best_effort(call, what: str) -> None:
    """Secondary steps (playlist, captions) must not abort the run after the video is already uploaded."""
    try:
        _retry(call, what)
    except HttpError as err:
        print(f"[youtube] WARNING {what} failed: {err}")


def get_youtube_client():
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
    )
    return build("youtube", "v3", credentials=creds)


def ensure_language_playlist(youtube, playlist_title: str, privacy_status: str = "private") -> str:
    if playlist_title in _PLAYLIST_CACHE:
        return _PLAYLIST_CACHE[playlist_title]

    req = youtube.playlists().list(part="snippet,status", mine=True, maxResults=50)
    resp = req.execute()
    for item in resp.get("items", []):
        if item["snippet"]["title"] == playlist_title:
            if item["status"]["privacyStatus"] != privacy_status and privacy_status == "public":
                youtube.playlists().update(
                    part="snippet,status",
                    body={"id": item["id"], "snippet": {"title": item["snippet"]["title"], "description": item["snippet"].get("description", "")}, "status": {"privacyStatus": "public"}},
                ).execute()
            _PLAYLIST_CACHE[playlist_title] = item["id"]
            return item["id"]

    created = youtube.playlists().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": playlist_title[:150],
                "description": f"Christmas songs from around the world: {playlist_title}",
            },
            "status": {"privacyStatus": privacy_status},
        },
    ).execute()
    _PLAYLIST_CACHE[playlist_title] = created["id"]
    return created["id"]


def upload_birthday_video(
    video_path: str,
    title: str,
    description: str,
    tags: list[str],
    thumb_path: str | None = None,
    playlist_title: str | None = None,
    privacy_status: str = "private",
    dry_run: bool = True,
    caption_tracks: list[dict] | None = None,
    default_language: str | None = None,
    localizations: dict | None = None,
    existing_video_id: str | None = None,
) -> str | None:
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags,
            "categoryId": "10",  # Music
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": True,  # AI vocals: YouTube's altered/synthetic content disclosure
            "license": "youtube",
            "embeddable": True,
            "publicStatsViewable": True,
        },
    }
    parts = "snippet,status"
    if default_language:
        body["snippet"]["defaultLanguage"] = default_language
        body["snippet"]["defaultAudioLanguage"] = default_language
        if localizations:
            body["localizations"] = localizations
            parts += ",localizations"

    if dry_run:
        print(
            f"[youtube DRY_RUN] Would upload {video_path} | title={body['snippet']['title']} "
            f"| playlist={playlist_title} | privacy={privacy_status} "
            f"| captions={[t['language'] for t in caption_tracks or []]} "
            f"| lang={default_language} | localizations={list((localizations or {}).keys())} | tags={len(tags)}"
        )
        print(f"[youtube DRY_RUN] description:\n{body['snippet']['description']}\n[youtube DRY_RUN] tags: {tags}")
        return None

    youtube = get_youtube_client()
    if existing_video_id:
        # Finish a video uploaded by an earlier, interrupted run instead of uploading a duplicate.
        video_id = existing_video_id
        print(f"[youtube] Completing existing video {video_id}")
    else:
        media = MediaFileUpload(video_path, chunksize=8 * 1024 * 1024, resumable=True)
        request = youtube.videos().insert(part=parts, body=body, media_body=media)
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                print(f"[youtube] Upload progress: {int(status.progress() * 100)}%")
        video_id = response["id"]
        print(f"[youtube] Uploaded video ID: {video_id}")

        if thumb_path and os.path.exists(thumb_path):
            _best_effort(
                lambda: youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(thumb_path)).execute(),
                "thumbnail",
            )
            print(f"[youtube] Thumbnail step done for {video_id}")

    if playlist_title:
        def add_to_playlist():
            playlist_id = ensure_language_playlist(youtube, playlist_title, privacy_status=privacy_status)
            youtube.playlistItems().insert(
                part="snippet",
                body={"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}},
            ).execute()
            print(f"[youtube] Added {video_id} to playlist '{playlist_title}' ({playlist_id})")

        _best_effort(add_to_playlist, f"playlist '{playlist_title}'")

    for track in caption_tracks or []:
        # captions.insert needs the youtube.force-ssl scope (requested by get_youtube_token.mjs).
        _best_effort(
            lambda track=track: youtube.captions().insert(
                part="snippet",
                body={"snippet": {"videoId": video_id, "language": track["language"], "name": track["name"], "isDraft": False}},
                media_body=MediaFileUpload(track["path"], mimetype="application/octet-stream"),
            ).execute(),
            f"captions {track['language']}",
        )
        print(f"[youtube] Captions step '{track['language']}' done for {video_id}")

    return video_id
