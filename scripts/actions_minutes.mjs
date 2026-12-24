// Estimates this repo's GitHub Actions minutes for the current month and appends a
// section to out/stats.md. Both channel repos are private and share the account's
// free 2,000 min/month, so each repo alerts when it passes its share (ALERT_MINUTES).
import { execFileSync } from "node:child_process";
import fs from "node:fs";

const repo = process.env.GITHUB_REPOSITORY;
const alertAt = Number(process.env.ALERT_MINUTES || 800);
const now = new Date();
const since = `${now.getUTCFullYear()}-${String(now.getUTCMonth() + 1).padStart(2, "0")}-01`;

let minutes = 0;
let runs = 0;
try {
  const out = execFileSync("gh", ["api", "--paginate", `repos/${repo}/actions/runs?created=>=${since}&per_page=100`,
    "-q", ".workflow_runs[] | [.run_started_at, .updated_at] | @tsv"], { encoding: "utf8" });
  for (const line of out.trim().split("\n").filter(Boolean)) {
    const [start, end] = line.split("\t");
    const ms = Date.parse(end) - Date.parse(start);
    if (ms > 0) { minutes += Math.ceil(ms / 60000); runs += 1; }
  }
} catch (err) {
  console.log(`[minutes] could not read runs: ${err.message}`);
  process.exit(0);
}

// Minutes of the other private repos: this job's token can't read them, so they come from data/other_minutes.json
// ({ month, repos: { name: minutes } }), valid only for its month.
let others = {};
try { const o = JSON.parse(fs.readFileSync("data/other_minutes.json", "utf8")); if (o.month === since.slice(0, 7)) others = o.repos; } catch {}
const rest = Object.values(others).reduce((a, b) => a + b, 0), account = minutes + rest, FREE = 2000, WARN = 1700;
fs.mkdirSync("out", { recursive: true });
fs.writeFileSync("out/minutes.json", JSON.stringify({ month: since.slice(0, 7), account, own: minutes, others, free: FREE, warn: account >= WARN }));

const days = now.getUTCDate();
const daysInMonth = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + 1, 0)).getUTCDate();
const projected = Math.round((minutes / days) * daysInMonth);
const lines = ["", "## GitHub Actions minutes (this repo, estimate)",
  `- ${since.slice(0, 7)}: about **${minutes} min** in ${runs} runs; projected **${projected} min** by month end.`,
  `- Account free tier: 2,000 min/month shared by the private channel repos (alert above ${alertAt} here).`,
  `- All private repos: about **${account} of ${FREE} min** (${["this repo " + minutes, ...Object.entries(others).map(([k, v]) => `${k} ${v}`)].join(", ")}).`];
if (minutes >= alertAt || projected >= alertAt * 1.25) {
  lines.push(`- ⚠️ **Close to the free limit.** Consider making the repo public (unlimited minutes) or lowering per-run uploads.`);
}
fs.mkdirSync("out", { recursive: true });
fs.appendFileSync("out/stats.md", lines.join("\n") + "\n");
console.log(lines.join("\n"));
