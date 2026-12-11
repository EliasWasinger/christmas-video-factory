# YouTube channel setup: Happy Birthday Around the World

Values live in `data/channel.json`. The steps marked **API** run from the `YouTube channel setup` workflow, after you finish step 3.

## 1. Create the channel (YouTube, about 5 minutes, signed in as you)
1. Go to youtube.com, open your avatar, then Settings, then **Add or manage your channel(s)**, then **Create a channel**. This makes a Brand Account channel, separate from your personal name.
2. **Name:** `Happy Birthday Around the World`
3. **Handle:** `@HappyBirthdayAroundTheWorld`. If it is taken, use `@BirthdaySongsWorld` or `@HBDAroundTheWorld`.
4. **Profile picture:** `avatar.png` from the `channel-branding` workflow artifact. The API can't set it.
5. Verify the channel with your phone (studio.youtube.com, Settings, Channel, Feature eligibility). Without verification you can't use custom thumbnails, videos over 15 minutes or live streaming.

## 2. YouTube Studio settings (manual)
- **Settings, Channel, Basic info:** country is your country of residence (it drives monetization and taxes). Keywords and description are set by the API.
- **Settings, Channel, Advanced settings:** audience is **No, not made for kids**. The videos are elegant celebration content for all ages and not aimed at children. If YouTube reclassifies a video, accept its decision.
- **Settings, Upload defaults:**
  - Category: Music
  - Language and caption language: English
  - Video language: set per video by the pipeline
  - License: Standard YouTube License
  - Allow embedding: on
  - Altered content: Yes. The pipeline also sets `containsSyntheticMedia` per video.
- **Customization, Layout:** add the per-language playlists as sections once they exist. Set a channel trailer when there is a good montage.
- **Customization, Branding:** add a video watermark (optional; use `avatar.png`).

## 3. Google Cloud OAuth client (once, signed in as you)
1. Go to console.cloud.google.com, create a project named `birthday-video-factory`, and enable **YouTube Data API v3**.
2. Open Google Auth Platform and set it up:
   - App name: `Birthday Video Factory`
   - Audience: External
   - Your email as both support and developer contact
   - Data access: add the scopes `youtube.upload` and `youtube.force-ssl`
3. Under Audience, click **Publish app** to move it to production. Leaving it in *Testing* makes the refresh token expire after 7 days. An unverified personal app shows a warning screen, which you can accept.
4. Go to Clients, create a client of type **Desktop app**, and download the JSON.
5. In your terminal, from the repo folder, run `node scripts/get_youtube_token.mjs C:\path\to\client_secret.json`. Sign in, pick the **new channel**, and accept. The script stores the three `YOUTUBE_*` GitHub secrets without printing them. Then delete the JSON file.

## 4. Apply branding (API)
Run Actions, then **YouTube channel setup**, first with `dry_run = true` and then with `false`. It sets the description, keywords, country, default language and banner.

## 5. Upload videos
Run the **Birthday Video Cloud Pipeline** with these inputs:
- `generic = true`
- `audio_mode = sung`
- `dry_run = false`

Videos upload as **private**. Review them, then publish or schedule from Studio.

## Monetization (YouTube Partner Program)
- **Eligibility:** 1,000 subscribers, plus either 4,000 public long-form watch hours in the last 12 months or 10M Shorts views in 90 days. See support.google.com/youtube/answer/72851.
- **Inauthentic content policy:** mass-produced, repetitive videos are not monetizable. Keep every video distinct: a different country, its own song and melody, real translations and pronunciation. Avoid near-duplicates, such as dozens of name variants published at once.
- **Pacing:** publish steadily, about 1 long video plus 1 Short a day, rather than in bulk.
