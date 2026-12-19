// Adds the owner's other automated channels to this repo's daily report (out/sisters.md).
// Each sister channel publishes a public docs/status.json; public channel statistics come from the YouTube
// Data API (channels.list forHandle), using this repo's OAuth token (public data only, read-only call).
// Never fails the workflow: problems become a line in the report.
import fs from "node:fs";

const SISTERS = [
  { name: "The Guess Gallery", handle: "@TheGuessGallery",
    status: "https://raw.githubusercontent.com/EliasWasinger/trivia-quiz-factory/main/docs/status.json",
    repo: "https://github.com/EliasWasinger/trivia-quiz-factory", workflow: "publish.yml" },
  // No handle: its status.json carries the channel statistics (read with its own token).
  { name: "GTA 6 Unseen: Vice City", handle: null,
    status: "https://raw.githubusercontent.com/EliasWasinger/gta6-reels-factory/main/docs/status.json",
    repo: "https://github.com/EliasWasinger/gta6-reels-factory", workflow: "daily-shorts.yml" },
];

async function accessToken() {
  const { YOUTUBE_CLIENT_ID: id, YOUTUBE_CLIENT_SECRET: secret, YOUTUBE_REFRESH_TOKEN: refresh } = process.env;
  if (!id || !secret || !refresh) return null;
  const r = await fetch("https://oauth2.googleapis.com/token", { method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ client_id: id, client_secret: secret, refresh_token: refresh, grant_type: "refresh_token" }) });
  return r.ok ? (await r.json()).access_token : null;
}

const n = (x) => Number(x || 0).toLocaleString("en-US");
const out = ["## Other channels"];
const token = await accessToken().catch(() => null);
for (const s of SISTERS) {
  out.push(`### ${s.name}`);
  try {
    if (token && s.handle) {
      const r = await fetch(`https://www.googleapis.com/youtube/v3/channels?part=statistics&forHandle=${encodeURIComponent(s.handle)}`,
        { headers: { Authorization: `Bearer ${token}` } });
      const st = r.ok ? (await r.json()).items?.[0]?.statistics : null;
      out.push(st ? `- Channel: ${n(st.subscriberCount)} subs · ${n(st.viewCount)} views · ${n(st.videoCount)} public videos`
                  : `- Channel statistics unavailable (HTTP ${r.status}).`);
    }
    const r = await fetch(`${s.status}?t=${Date.now()}`);
    if (!r.ok) { out.push(`- No status file yet (HTTP ${r.status}).`); continue; }
    const j = await r.json();
    if (!s.handle && j.stats) out.push(`- Channel: ${n(j.stats.subscriberCount)} subs · ${n(j.stats.viewCount)} views · ${n(j.stats.videoCount)} public videos`);
    const age = (Date.now() - Date.parse(j.updated)) / 3.6e6;
    out.push(`- Last publish run: ${j.updated.slice(0, 16).replace("T", " ")} UTC${age > 26 ? " ⚠️ more than a day ago" : ""}`);
    if (j.published_today?.length) j.published_today.forEach((v) => out.push(`- **${v.title}** → ${v.url} (${v.privacy}, ${v.format})`));
    else out.push("- Nothing published in the last run.");
    (j.scheduled_next || []).slice(0, 2).forEach((v) => out.push(`- Next: ${v.title} → ${v.url} (public ${v.publish_at.slice(0, 16).replace("T", " ")} UTC)`));
    if (j.pending_by_series) out.push(`- Pending by series: ${Object.entries(j.pending_by_series).map(([k, v]) => `${k} ${v}`).join(" · ")}`);
    if (j.missing) out.push(`- ⚠️ ${j.missing} queued reel(s) missing from the Kaggle output`);
    out.push(`- Queue: ${j.pending.long} long + ${j.pending.short} Shorts pending · ${j.uploaded_total} uploaded in total` +
             (j.thumbnails_pending ? ` · ${j.thumbnails_pending} thumbnail(s) pending (channel not verified)` : ""));
    const cat = Object.entries(j.catalog || {}).map(([t, c]) => `${t} ${c.approved || 0}✓${c.pending ? `/${c.pending}?` : ""}`).join(" · ");
    if (cat) out.push(`- Catalog (approved ✓ / to review ?): ${cat}`);
    (j.notes || []).filter((x) => /error|not enough|failed|missing|blocked|rejected|claim|copyright/i.test(x)).forEach((x) => out.push(`- ⚠️ ${x}`));
    out.push(`- [Repo](${s.repo}) · [Runs](${s.repo}/actions/workflows/${s.workflow})`);
  } catch (e) {
    out.push(`- Could not read status: ${e.message}`);
  }
}
fs.mkdirSync("out", { recursive: true });
fs.writeFileSync("out/sisters.md", out.join("\n") + "\n");
console.log(out.join("\n"));
