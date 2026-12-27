// Collects the owner's other automated channels for the shared daily report.
// Each sister channel publishes a public docs/status.json; public channel statistics come from the YouTube
// Data API (channels.list forHandle), using this repo's OAuth token (public data only, read-only call).
// Writes out/sisters.json (read by daily_digest.mjs) and data/sisters_history.json (day-over-day deltas).
// Never fails the workflow: problems become warnings in the report.
import fs from "node:fs";

const SISTERS = [
  // Private repo without status.json: only the public channel statistics are read.
  { name: "Happy Birthday Around the World", icon: "🎂", channelId: "UCASxSgWqSBZ_Q8iPiuk2yaA", status: null, pausedUntil: "2027-01-01",
    repo: "https://github.com/EliasWasinger/birthday-video-factory", workflow: "daily-upload.yml" },
  { name: "The Guess Gallery", icon: "🖼️", handle: "@TheGuessGallery",
    status: "https://raw.githubusercontent.com/EliasWasinger/trivia-quiz-factory/main/docs/status.json",
    repo: "https://github.com/EliasWasinger/trivia-quiz-factory", workflow: "publish.yml", maxAgeHours: 26, ahead: true },
  // No handle: its status.json carries the channel statistics (read with its own token).
  // Its queue includes the blocky comedy Shorts made by blocky-shorts-factory.
  { name: "Gaming Unseen", formerName: "GTA 6 Unseen: Vice City", icon: "🎮", handle: null,
    status: "https://raw.githubusercontent.com/EliasWasinger/gta6-reels-factory/main/docs/status.json",
    repo: "https://github.com/EliasWasinger/gta6-reels-factory", workflow: "daily-shorts.yml", maxAgeHours: 26, ahead: true },
  { name: "Move, Breathe, Sleep", icon: "🌙", channelId: "UCgUQk4YJP_PbmY9XKVYhckw", maxAgeHours: 26, ahead: true,
    status: "https://raw.githubusercontent.com/EliasWasinger/calm-channels-factory/main/docs/status.json",
    repo: "https://github.com/EliasWasinger/calm-channels-factory", workflow: "produce.yml" },
  // No status.json: statistics come from YouTube; the schedule and the video shapes from the repo's own records.
  { name: "TilongaTV", icon: "🐶", channelId: "UCR3hw-emgbkY3I-YimL1GSA", status: null,
    log: "https://raw.githubusercontent.com/EliasWasinger/tilonga/main/data/",
    repo: "https://github.com/EliasWasinger/tilonga", workflow: "flow.yml" },
];
const HISTORY = "data/sisters_history.json";

async function accessToken() {
  const { YOUTUBE_CLIENT_ID: id, YOUTUBE_CLIENT_SECRET: secret, YOUTUBE_REFRESH_TOKEN: refresh } = process.env;
  if (!id || !secret || !refresh) return null;
  const r = await fetch("https://oauth2.googleapis.com/token", { method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ client_id: id, client_secret: secret, refresh_token: refresh, grant_type: "refresh_token" }) });
  return r.ok ? (await r.json()).access_token : null;
}

// GitHub's file server answers 5xx now and then: try again before giving up.
async function readJson(url, what) {
  for (let i = 1; ; i++) {
    const r = await fetch(`${url}?t=${Date.now()}`).catch(() => null);
    if (r?.ok) return r.json();
    if (i === 4 || (r && r.status < 500 && r.status !== 429)) throw new Error(`${what} (HTTP ${r?.status ?? "no answer"})`);
    await new Promise((ok) => setTimeout(ok, i * 4000));
  }
}

const num = (x) => (x == null ? null : Number(x));
const today = new Date().toISOString().slice(0, 10);
const history = fs.existsSync(HISTORY) ? JSON.parse(fs.readFileSync(HISTORY, "utf8")) : [];
const prev = [...history].reverse().find((h) => h.date < today) || null;
const token = await accessToken().catch(() => null);
const out = [];

for (const s of SISTERS) {
  const c = { name: s.name, icon: s.icon, repo: s.repo, runs: s.repo && `${s.repo}/actions/workflows/${s.workflow}`, stats: null,
              published: [], next: [], queue: null, warnings: [], info: [] };
  try {
    if (token && (s.handle || s.channelId)) {
      const who = s.channelId ? `id=${s.channelId}` : `forHandle=${encodeURIComponent(s.handle)}`;
      const r = await fetch(`https://www.googleapis.com/youtube/v3/channels?part=statistics&${who}`,
        { headers: { Authorization: `Bearer ${token}` } });
      const st = r.ok ? (await r.json()).items?.[0]?.statistics : null;
      if (st) c.stats = { subs: num(st.subscriberCount), views: num(st.viewCount), videos: num(st.videoCount) };
    }
    if (!s.status) {
      if (s.notConnected) c.info.push("The channel exists; automatic uploads are not on yet.");
      let shape = (v) => (/#shorts/i.test(v.snippet.title) ? "short" : "long");
      if (s.log) try {
        const [log, plan] = await Promise.all(["published.json", "queue.json"].map((f) => readJson(s.log + f, f)));
        const wide = new Set(plan.items.filter((i) => { const [w, h] = i.size.split("x").map(Number); return w > h; }).map((i) => i.id));
        const videos = Object.entries(log).filter(([k]) => !k.startsWith("old-")).map(([k, v]) => ({ ...v, format: wide.has(k.replace(/-(es|en)$/, "")) ? "long" : "short" }));
        const byId = Object.fromEntries(videos.map((v) => [v.video_id, v.format]));
        shape = (v) => byId[v.id] || "long";
        const ahead = videos.filter((v) => Date.parse(v.publish_at) > Date.now()).sort((a, b) => Date.parse(a.publish_at) - Date.parse(b.publish_at));
        c.next = ahead.slice(0, 2).map((v) => ({ title: v.title, url: `https://youtu.be/${v.video_id}`, at: v.publish_at }));
        c.queue = { long: ahead.filter((v) => v.format === "long").length, short: ahead.filter((v) => v.format === "short").length, uploaded: videos.length, bySeries: null };
        if (!ahead.length) c.info.push("Nothing is scheduled: new videos are needed.");
      } catch (e) { c.warnings.push(`The schedule could not be read: ${e.message}`); }
      // Public videos of the last 24 hours, from the channel's uploads playlist (it does not exist until the first video).
      if (token && c.stats?.videos) {
        const yt = async (q) => { const r = await fetch(`https://www.googleapis.com/youtube/v3/${q}`, { headers: { Authorization: `Bearer ${token}` } }); if (!r.ok) throw new Error(`uploads: HTTP ${r.status}`); return r.json(); };
        const ids = (await yt(`playlistItems?part=contentDetails&maxResults=50&playlistId=UU${s.channelId.slice(2)}`)).items.map((v) => v.contentDetails)
          .filter((v) => Date.now() - Date.parse(v.videoPublishedAt) < 24 * 3.6e6).map((v) => v.videoId);
        if (ids.length) c.published = (await yt(`videos?part=snippet,contentDetails&id=${ids.join(",")}`)).items.map((v) => ({ title: v.snippet.title, url: `https://youtu.be/${v.id}`, privacy: "public",
          format: shape(v) }));
      }
      if (!c.stats) c.warnings.push("Channel statistics could not be read.");
      if (s.pausedUntil > today) c.info.push(`Publishing is paused until ${s.pausedUntil}.`);
    } else {
      const j = await readJson(s.status, "no status file");
      if (!c.stats && j.stats) c.stats = { subs: num(j.stats.subscriberCount), views: num(j.stats.viewCount), videos: num(j.stats.videoCount) };
      const age = (Date.now() - Date.parse(j.updated)) / 3.6e6;
      c.lastRun = j.updated;
      if (age > (s.maxAgeHours || 26)) c.warnings.push(`Last publish run was ${Math.round(age)} h ago.`);
      c.published = (j.published_today || []).map((v) => ({ title: v.title, url: v.url, format: v.format, privacy: v.privacy }));
      c.next = (j.scheduled_next || []).slice(0, 2).map((v) => ({ title: v.title, url: v.url, at: v.publish_at }));
      c.queue = { long: j.pending?.long ?? 0, short: j.pending?.short ?? 0, uploaded: j.uploaded_total ?? 0, bySeries: j.pending_by_series || null };
      // These channels upload ahead and YouTube releases on time: an empty day ahead means something is wrong.
      if (s.ahead && !(j.scheduled_next || []).some((v) => Date.parse(v.publish_at) - Date.now() < 24 * 3.6e6))
        c.warnings.push(c.queue.long + c.queue.short ? "Nothing is scheduled for the next 24 hours." : "The queue is empty: new videos are needed.");
      // Failed runs start again by themselves (retry.yml); only one that stayed failed is reported.
      const last = await fetch(`${s.repo.replace("github.com", "api.github.com/repos")}/actions/workflows/${s.workflow}/runs?per_page=5&status=completed`);
      const run = last.ok ? (await last.json()).workflow_runs?.[0] : null;
      if (run && ["failure", "timed_out", "startup_failure"].includes(run.conclusion)) c.warnings.push(`The last run failed after ${run.run_attempt} attempt(s): ${run.html_url}`);
      if (j.missing) c.warnings.push(`${j.missing} queued reel(s) missing from the Kaggle output.`);
      if (j.thumbnails_pending) c.info.push(`${j.thumbnails_pending} custom thumbnail(s) wait for phone verification.`);
      const review = Object.entries(j.catalog || {}).filter(([, v]) => v.pending).map(([t, v]) => `${t} ${v.pending}`);
      if (review.length) c.info.push(`Images waiting for your review: ${review.join(" · ")}.`);
      (j.notes || []).filter((x) => /error|not enough|failed|missing|blocked|rejected|claim|copyright|limit/i.test(x)).forEach((x) => c.warnings.push(x.replace(/^- /, "")));
      (j.video_problems || []).forEach((p) => c.warnings.push(typeof p === "string" ? p : JSON.stringify(p)));
    }
  } catch (e) {
    c.warnings.push(`Could not read status: ${e.message}`);
  }
  const p = prev && (prev[s.name] || prev[s.formerName]);
  if (c.stats && p) c.delta = { subs: c.stats.subs - p.subs, views: c.stats.views - p.views };
  out.push(c);
}

fs.mkdirSync("out", { recursive: true });
fs.writeFileSync("out/sisters.json", JSON.stringify(out, null, 1) + "\n");
// A second run on the same day that could not read a channel keeps its earlier figures.
const snap = { ...history.find((h) => h.date === today), date: today, ...Object.fromEntries(out.filter((c) => c.stats).map((c) => [c.name, c.stats])) };
fs.mkdirSync("data", { recursive: true });
fs.writeFileSync(HISTORY, JSON.stringify(history.filter((h) => h.date !== today).concat(snap).slice(-120), null, 1) + "\n");
console.log(JSON.stringify(out, null, 1));
