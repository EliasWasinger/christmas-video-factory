// One easy-to-read daily email for all channels: a summary table, what needs attention, then a short section
// per channel. Full Christmas statistics stay at the end, folded.
// Inputs: out/report.md + out/stats.md (this repo's steps), data/stats_history.json, data/upload_queue.json,
// out/sisters.json (sister_channels.mjs), out/whatsapp.md (whatsapp_summary.mjs). Env: RUN_URL, STATUS_URL, OUTCOME, OWNER.
// Writes out/issue.md and out/title.txt. Never throws: missing inputs become notes.
import fs from "node:fs";

const read = (f) => (fs.existsSync(f) ? fs.readFileSync(f, "utf8") : "");
const json = (f, d) => { try { return JSON.parse(read(f)); } catch { return d; } };
const n = (x) => (x == null ? "–" : Number(x).toLocaleString("en-US"));
const d = (x) => (x == null ? "" : x > 0 ? ` (+${n(x)})` : x < 0 ? ` (${n(x)})` : " (=)");
const env = process.env;

function sections(md) {
  const map = {};
  let cur = "_";
  for (const line of md.split(/\r?\n/)) {
    const m = /^##\s+(.*)/.exec(line);
    if (m) { cur = m[1].trim(); map[cur] = []; continue; }
    (map[cur] = map[cur] || []).push(line);
  }
  return map;
}
const items = (lines = []) => lines.filter((l) => /^\s*- /.test(l)).map((l) => l.replace(/^\s*- /, "").trim());
const find = (sec, start) => sec[Object.keys(sec).find((k) => k.startsWith(start))] || [];

/* ---------- Christmas World Songs (this repo) ---------- */
const rep = sections(read("out/report.md")), st = sections(read("out/stats.md"));
const hist = json("data/stats_history.json", []);
const [prev, last] = hist.length > 1 ? hist.slice(-2) : [null, hist[hist.length - 1]];
const xmas = { name: "Christmas World Songs", icon: "🎄", warnings: [], info: [] };
if (last) {
  xmas.stats = { subs: last.subs, views: last.views, videos: last.video_count };
  if (prev && prev.date !== last.date) xmas.delta = { subs: last.subs - prev.subs, views: last.views - prev.views };
}
xmas.published = items(rep["Published today"]).filter((x) => !/^Nothing published|Statistics-only/.test(x));
items(rep["Errors"]).filter((x) => x !== "None.").forEach((x) => xmas.warnings.push(x));
if (env.OUTCOME && !["success", "skipped"].includes(env.OUTCOME)) xmas.warnings.push(`The publish step ended with "${env.OUTCOME}".`);
const tracks = items(rep["New sung tracks (last 24 h)"]).filter((x) => x !== "None.");
if (tracks.length) xmas.info.push(`${tracks.length} new sung tracks generated.`);
const kept = items(rep["Replaced but kept public"]);
if (kept.length) xmas.info.push(`Replaced but kept public for their views: ${kept.join(" · ")}`);
xmas.queue = items(rep["Queue"]);
const gains = find(st, "Biggest gains").filter((l) => /^\|\s*\d/.test(l)).slice(0, 3).map((l) => {
  const c = l.split("|").map((x) => x.trim());
  return `${c[2]} ${c[3]} ${c[5]}`; // [label](url) Type +N
});
const alerts = items(find(st, "Alerts")).filter((x) => x !== "None.");
const priv = alerts.filter((x) => /is private/.test(x)).length;
if (priv) xmas.info.push(`${priv} older videos are private (privacy decision pending).`);
alerts.filter((x) => !/is private/.test(x)).forEach((x) => xmas.warnings.push(x));
const minutes = items(find(st, "GitHub Actions minutes"));
const minuteWarn = minutes.find((x) => x.includes("⚠️"));
const acct = json("out/minutes.json", null); // actions_minutes.mjs: every private repo together
if (acct) {
  const left = Math.max(0, acct.free - acct.account);
  const line = `GitHub Actions minutes: about ${n(acct.account)} of ${n(acct.free)} free minutes used this month by the private repos (${n(left)} left).` +
    (acct.isPublic ? (left ? " Public repos have no limit." : " Private repos wait until the 1st; the public ones have no limit.") : "");
  if (acct.warn) xmas.warnings.push(`${line} Avoid extra renders in the private repos until the 1st.`); else xmas.info.push(line);
} else if (minuteWarn) {
  const m = /about \*\*(\d+) min\*\*.*projected \*\*(\d+) min/.exec(minutes[0] || "");
  xmas.warnings.push(m ? `GitHub Actions minutes: ${n(m[1])} used this month, about ${n(m[2])} projected (free tier: 2,000 shared by the private repos).`
                       : "GitHub Actions minutes are close to the free limit.");
}
xmas.links = [env.STATUS_URL && `[Full status](${env.STATUS_URL})`, env.RUN_URL && `[Run](${env.RUN_URL})`].filter(Boolean).join(" · ");

/* ---------- All channels ---------- */
const sisters = json("out/sisters.json", null);
// Keep warnings to one readable line (API errors arrive as JSON dumps).
function tidy(w) {
  if (/uploadLimitExceeded|exceeded the number of videos/i.test(w)) return `YouTube's daily upload limit was reached${(/on (\S+)/.exec(w) || [])[1] ? ` at ${/on (\S+)/.exec(w)[1]}` : ""}; the rest goes out on the next run.`;
  if (/quotaExceeded/i.test(w)) return "The YouTube API daily quota ran out; the next run continues.";
  const first = w.split(/\r?\n/)[0].replace(/\s*\{\s*$/, "").trim();
  return first.length > 180 ? first.slice(0, 177) + "…" : first;
}
for (const c of [xmas, ...(sisters || [])]) c.warnings = [...new Set((c.warnings || []).map(tidy))];
const channels = [xmas, ...(sisters || [])];
if (!sisters) xmas.info.push("The other channels could not be read today.");

const pubCount = (c) => (c.published || []).length;
const queueText = (c) => !c.queue ? "–" : !Array.isArray(c.queue) ? `${c.queue.long + c.queue.short} pending`
  : `${c.queue.map((q) => +((/pending: (\d+)/.exec(q) || [])[1] || 0)).reduce((x, y) => x + y, 0)} pending`;
const ok = (c) => !(c.warnings || []).length;
const total = channels.reduce((s, c) => s + pubCount(c), 0);
const bad = channels.filter((c) => !ok(c));

const L = [];
L.push(`${env.OWNER ? "@" + env.OWNER + " " : ""}here is today's summary of your channels.`, "");
const whatsapp = read("out/whatsapp.md").trim(); // whatsapp_summary.mjs
if (whatsapp) L.push(whatsapp, "");
L.push("| Channel | Subscribers | Views | Published today | Queue | Status |", "|---|---|---|---|---|---|");
for (const c of channels)
  L.push(`| ${c.icon} **${c.name}** | ${n(c.stats?.subs)}${d(c.delta?.subs)} | ${n(c.stats?.views)}${d(c.delta?.views)} | ${pubCount(c)} | ${queueText(c)} | ${ok(c) ? "✅" : "⚠️ " + c.warnings.length} |`);
L.push("", "## ⚠️ Needs your attention");
if (bad.length) bad.forEach((c) => c.warnings.forEach((w) => L.push(`- ${c.icon} **${c.name}:** ${w}`)));
else L.push("- Nothing today. All channels ran normally. ✅");

for (const c of channels) {
  L.push("", `## ${c.icon} ${c.name}`);
  if (c === xmas) {
    L.push(c.published.length ? `- **Published today:** ${c.published.join(" · ")}` : "- **Published today:** nothing.");
    if (gains.length) L.push(`- **Biggest gains:** ${gains.join(" · ")}`);
    if (c.queue.length) L.push(`- **Queue:** ${c.queue.map((q) => q.replace(/\s*\(\)$/, "").replace(/ \(enabled: \w+\)/, "")).join(" · ")}`);
  } else {
    L.push(c.published.length ? `- **Published today (${c.published.length}):**` : "- **Published today:** nothing.");
    c.published.forEach((v) => L.push(`  - [${v.title}](${v.url}) · ${String(v.format).toLowerCase() === "short" ? "Short" : "video"}${v.privacy && v.privacy !== "public" ? ` · ${v.privacy}` : ""}`));
    if (c.next?.length) L.push(`- **Next:** ${c.next.map((v) => `[${v.title}](${v.url}) at ${v.at.slice(5, 16).replace("T", " ")} UTC`).join(" · ")}`);
    if (c.queue) L.push(`- **Queue:** ${c.queue.long} long + ${c.queue.short} Shorts pending · ${c.queue.uploaded} uploaded in total` +
      (c.queue.bySeries ? ` (${Object.entries(c.queue.bySeries).map(([k, v]) => `${k} ${v}`).join(", ")})` : ""));
    if (c.repo) c.links = `[Repo](${c.repo}) · [Runs](${c.runs})`;
  }
  (c.info || []).forEach((x) => L.push(`- ℹ️ ${x}`));
  if (c.links) L.push("", c.links);
}
const stats = read("out/stats.md").trim();
if (stats) L.push("", "<details><summary>Full statistics: Christmas World Songs</summary>", "", stats, "", "</details>");

const day = new Date().toISOString().slice(0, 10);
const title = `Daily report ${day} · ${total} published · ${bad.length ? `⚠️ ${bad.length} channel${bad.length > 1 ? "s" : ""} need${bad.length > 1 ? "" : "s"} attention` : "✅ all OK"}`;
fs.mkdirSync("out", { recursive: true });
fs.writeFileSync("out/issue.md", L.join("\n") + "\n");
fs.writeFileSync("out/title.txt", title);
console.log(title + "\n\n" + L.join("\n"));
