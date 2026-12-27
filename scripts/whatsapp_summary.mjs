// Short summary of every channel for WhatsApp, sent by the owner with one tap from the daily email
// (click-to-chat link: no API, no cost, works with any chat or group).
// Reads public data from the YouTube Data API with this repo's OAuth token (about 15 quota units a day).
// Writes out/whatsapp.md (read by daily_digest.mjs) and data/whatsapp_history.json (per-video views, for deltas).
// Never fails the workflow: a channel that can't be read is marked in the message.
import fs from "node:fs";

const CHANNELS = [
  { key: "christmas", icon: "🎄", name: "Christmas World Songs", id: null }, // the token's own channel
  { key: "birthday", icon: "🎂", name: "Happy Birthday Around the World", id: "UCASxSgWqSBZ_Q8iPiuk2yaA" },
  { key: "trivia", icon: "🖼️", name: "The Guess Gallery", handle: "@TheGuessGallery" },
  { key: "gaming", icon: "🎮", name: "Gaming Unseen", id: "UC9zsHza5WNtgZ1RkXn_oxSQ" },
  { key: "tilonga", icon: "🐶", name: "TilongaTV", id: "UCR3hw-emgbkY3I-YimL1GSA" },
];
const HISTORY = "data/whatsapp_history.json";
const KEEP_DAYS = 7; // only the previous snapshot is needed; a few more cover missed days
const API = "https://www.googleapis.com/youtube/v3/";

const today = new Date().toISOString().slice(0, 10);
const n = (x) => Number(x).toLocaleString("es-AR", { useGrouping: "always" });
const signed = (x) => (x > 0 ? `+${n(x)}` : x < 0 ? n(x) : "=");

async function accessToken() {
  const { YOUTUBE_CLIENT_ID: id, YOUTUBE_CLIENT_SECRET: secret, YOUTUBE_REFRESH_TOKEN: refresh } = process.env;
  const r = await fetch("https://oauth2.googleapis.com/token", { method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ client_id: id, client_secret: secret, refresh_token: refresh, grant_type: "refresh_token" }) });
  if (!r.ok) throw new Error(`token HTTP ${r.status}`);
  return (await r.json()).access_token;
}

async function get(token, path, params) {
  const r = await fetch(`${API}${path}?${new URLSearchParams(params)}`, { headers: { Authorization: `Bearer ${token}` } });
  if (r.status === 404) return null; // a channel without Shorts (or long videos) has no such playlist
  if (!r.ok) throw new Error(`${path} HTTP ${r.status}`);
  return r.json();
}

// YouTube keeps one automatic playlist per format: UUSH<id> = Shorts, UULF<id> = long videos.
async function playlistIds(token, playlistId) {
  const ids = [];
  let pageToken = "";
  do {
    const page = await get(token, "playlistItems", { part: "contentDetails", playlistId, maxResults: 50, ...(pageToken && { pageToken }) });
    ids.push(...(page?.items || []).map((i) => i.contentDetails.videoId));
    pageToken = page?.nextPageToken;
  } while (pageToken);
  return ids;
}

async function readChannel(token, c) {
  const who = c.id ? { id: c.id } : c.handle ? { forHandle: c.handle } : { mine: "true" };
  const ch = (await get(token, "channels", { part: "statistics", ...who }))?.items?.[0];
  if (!ch) throw new Error("channel not found");
  const videos = [];
  for (const [prefix, format] of [["UUSH", "short"], ["UULF", "long"]]) {
    const ids = await playlistIds(token, prefix + ch.id.slice(2));
    for (let i = 0; i < ids.length; i += 50) {
      const res = await get(token, "videos", { part: "snippet,statistics,status", id: ids.slice(i, i + 50).join(",") });
      for (const v of res?.items || []) if (v.status.privacyStatus === "public")
        videos.push({ id: v.id, format, title: v.snippet.title, published: v.snippet.publishedAt, views: Number(v.statistics.viewCount || 0) });
    }
  }
  const s = ch.statistics;
  if (!videos.length && Number(s.videoCount)) throw new Error("no videos listed");
  return { subs: Number(s.subscriberCount), views: Number(s.viewCount), videos };
}

// New views of a video: against the previous snapshot; a video published since then counts in full.
// One that is missing for another reason (e.g. it was private) has no known baseline and is left out.
function gain(v, prev, prevDate) {
  if (v.id in prev.videos) return v.views - prev.videos[v.id];
  return v.published.slice(0, 10) >= prevDate ? v.views : 0;
}

const shortTitle = (t) => {
  const s = t.replace(/\s*#\w+/g, "").replace(/[*_~`]/g, "").trim();
  const chars = [...s]; // by code point, so an emoji is never cut in half
  return chars.length > 45 ? `${chars.slice(0, 44).join("").trim()}…` : s;
};
const kind = (v) => (v.format === "short" ? "Short" : "Video");

function block(c, now, prev, prevDate) {
  const L = [`${c.icon} *${c.name}*`];
  L.push(`Subs ${n(now.subs)}${prev ? ` (${signed(now.subs - prev.subs)})` : ""} · Vistas ${n(now.views)}${prev ? ` (${signed(now.views - prev.views)})` : ""}`);
  const of = (f) => now.videos.filter((v) => v.format === f);
  const formats = [["Shorts", of("short")], ["Videos", of("long")]].filter(([, l]) => l.length);
  const sum = (l, fn) => l.reduce((a, v) => a + fn(v), 0);
  if (formats.length) L.push(prev
    ? `Nuevas: ${formats.map(([t, l]) => `${t} ${signed(sum(l, (v) => gain(v, prev, prevDate)))}`).join(" · ")}`
    : `Por formato: ${formats.map(([t, l]) => `${t} ${n(sum(l, (v) => v.views))}`).join(" · ")}`);
  const best = [...now.videos].sort((a, b) => b.views - a.views)[0];
  if (best?.views) L.push(`🔝 Más visto: ${shortTitle(best.title)} (${kind(best)}) ${n(best.views)}`);
  if (prev) {
    const hot = now.videos.map((v) => ({ ...v, g: gain(v, prev, prevDate) })).sort((a, b) => b.g - a.g)[0];
    if (hot?.g > 0) L.push(`🔥 Hoy: ${shortTitle(hot.title)} (${kind(hot)}) +${n(hot.g)}`);
  }
  return L.join("\n");
}

const history = (() => { try { return JSON.parse(fs.readFileSync(HISTORY, "utf8")); } catch { return []; } })();
const snap = { date: today, channels: { ...history.find((h) => h.date === today)?.channels } }; // a second run that fails keeps the earlier figures
const blocks = [];
let token = null;
try { token = await accessToken(); } catch (e) { console.error(e.message); }
for (const c of CHANNELS) {
  try {
    if (!token) throw new Error("no YouTube token");
    const now = await readChannel(token, c);
    const before = [...history].reverse().find((h) => h.date < today && h.channels[c.key]);
    blocks.push(block(c, now, before?.channels[c.key], before?.date));
    snap.channels[c.key] = { subs: now.subs, views: now.views, videos: Object.fromEntries(now.videos.map((v) => [v.id, v.views])) };
  } catch (e) {
    console.error(`${c.name}: ${e.message}`);
    blocks.push(`${c.icon} *${c.name}*\nSin datos hoy`);
  }
}

fs.mkdirSync("out", { recursive: true });
if (blocks.some((b) => !b.endsWith("Sin datos hoy"))) {
  const text = [`📊 *Mis canales* · ${today.slice(8)}/${today.slice(5, 7)}`, ...blocks].join("\n\n");
  // Not wa.me: its redirect replaces emojis with "\uFFFD". encodeURIComponent leaves ()*'!~ as they are, and a bare ")" would end the Markdown link.
  const url = `https://api.whatsapp.com/send?text=${encodeURIComponent(text).replace(/[()*'!~]/g, (x) => `%${x.charCodeAt(0).toString(16).toUpperCase()}`)}`;
  fs.writeFileSync("out/whatsapp.md", `### [📲 Enviar resumen por WhatsApp](${url})\n\n<details><summary>Ver el mensaje</summary>\n\n\`\`\`\n${text}\n\`\`\`\n\n</details>\n`);
  fs.writeFileSync(HISTORY, JSON.stringify(history.filter((h) => h.date !== today).concat(snap).slice(-KEEP_DAYS)) + "\n");
  console.log(`${text}\n\nLink length: ${url.length}`);
}
