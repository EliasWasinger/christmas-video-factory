"""Change the privacy status of already-uploaded videos (e.g. publish reviewed private uploads)."""

import os

from upload_youtube import get_youtube_client


def main() -> None:
    privacy = os.environ.get("YOUTUBE_PRIVACY_STATUS", "public")
    ids = [v.strip() for v in os.environ["VIDEO_IDS"].split(",") if v.strip()]
    youtube = get_youtube_client()
    for item in youtube.videos().list(part="status", id=",".join(ids)).execute().get("items", []):
        status = item["status"]
        status["privacyStatus"] = privacy
        # Keep the declarations made at upload time; the API needs them resent on update.
        status["selfDeclaredMadeForKids"] = False
        status["containsSyntheticMedia"] = True
        status.pop("madeForKids", None)
        youtube.videos().update(part="status", body={"id": item["id"], "status": status}).execute()
        print(f"[youtube] {item['id']} -> {privacy}")


if __name__ == "__main__":
    main()
