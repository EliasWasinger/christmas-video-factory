import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

const propsPath = process.argv[2];
if (!propsPath) {
  console.error("Usage: node renderer/render_video.mjs <props.json>");
  process.exit(1);
}

const props = JSON.parse(fs.readFileSync(propsPath, "utf8"));
// Speed: JPEG frames (PNG encoding was ~70% of the time), several pages rendering
// frames in parallel (reordered before FFmpeg), 25 fps and a faster x264 preset.
const fps = Number(process.env.RENDER_FPS || 25);
const WORKERS = Math.max(1, Number(process.env.RENDER_WORKERS || 3));
const totalFrames = Math.ceil(props.timings.total_duration * fps);
const templateUrl = pathToFileURL(path.resolve("renderer/template.html")).href;

async function openPage(browser, mode, width, height) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  await page.goto(templateUrl, { waitUntil: "networkidle" });
  await page.evaluate((cfg) => window.initScene(cfg), { ...props, mode });
  return page;
}

async function renderFormat(browser, mode, width, height, outVideoPath, outThumbPath = null) {
  const t0 = Date.now();
  const pages = await Promise.all(Array.from({ length: WORKERS }, () => openPage(browser, mode, width, height)));
  if (outThumbPath) {
    await pages[0].evaluate(() => window.renderAtTime(2.5));
    await pages[0].screenshot({ path: outThumbPath, type: "png" });
  }
  const ff = spawn("ffmpeg", [
    "-y", "-loglevel", "error", "-f", "image2pipe", "-vcodec", "mjpeg", "-r", String(fps), "-i", "-",
    "-i", props.timings.audio_file,
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "faster", "-crf", "20", "-tune", "animation",
    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", outVideoPath,
  ], { stdio: ["pipe", "inherit", "inherit"] });
  const done = new Promise((resolve, reject) => {
    ff.on("error", reject);
    ff.on("close", (code) => (code === 0 ? resolve() : reject(new Error(`FFmpeg exited with code ${code}`))));
  });

  const ready = new Map();
  let next = 0, wake = null, failure = null;
  async function worker(page, k) {
    for (let fr = k; fr < totalFrames; fr += WORKERS) {
      while (fr - next > WORKERS * 8) await new Promise((r) => setTimeout(r, 5)); // bound memory
      await page.evaluate((timeSec) => window.renderAtTime(timeSec), fr / fps);
      ready.set(fr, await page.screenshot({ type: "jpeg", quality: 92 }));
      if (wake) wake();
    }
  }
  const workers = pages.map((p, k) => worker(p, k).catch((e) => { failure = e; if (wake) wake(); }));
  try {
    while (next < totalFrames) {
      if (failure) throw failure;
      if (!ready.has(next)) { await new Promise((r) => (wake = r)); wake = null; continue; }
      const buf = ready.get(next); ready.delete(next); next++;
      if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once("drain", r));
    }
    await Promise.all(workers);
    if (failure) throw failure;
    ff.stdin.end();
    await done;
  } catch (err) {
    ff.kill();
    throw err;
  } finally {
    await Promise.all(pages.map((p) => p.close()));
  }
  console.log(`[render] ${mode}: ${totalFrames} frames in ${((Date.now() - t0) / 1000).toFixed(0)} s (${WORKERS} workers, ${fps} fps)`);
}

const browser = await chromium.launch({ headless: true });
try {
  fs.mkdirSync(path.dirname(props.out_16x9), { recursive: true });
  console.log(`[render] 16:9 (${totalFrames} frames @ ${fps}fps) -> ${props.out_16x9}`);
  await renderFormat(browser, "16x9", 1920, 1080, props.out_16x9, props.out_thumb);

  console.log(`[render] 9:16 Shorts (${totalFrames} frames @ ${fps}fps) -> ${props.out_9x16}`);
  await renderFormat(browser, "9x16", 1080, 1920, props.out_9x16);
} finally {
  await browser.close();
}
