# Christmas Songs Around the World

An automated YouTube channel. Each country gets its traditional public-domain Christmas song, sung by AI (Gemini TTS) in the original language. Every song has a key-matched synthesized backing, karaoke lyrics with English translation, and two versions: a warm solo and a festive party version.

Built on the birthday-video-factory base, with the same pipeline:
generate-songs.yml (Gemini, cached Opus) → render.yml (Playwright + FFmpeg, 16:9 + Shorts) → daily-upload.yml (YouTube Data API, ≤10 uploads/day, daily report issue).

Secrets: GEMINI_API_KEY, YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN. Set them with `gh secret set` or the token script; never commit them.
