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
const fps = 30;
const totalFrames = Math.ceil(props.timings.total_duration * fps);
const templateUrl = pathToFileURL(path.resolve("renderer/template.html")).href;

function renderFormat(browser, mode, width, height, outVideoPath, outThumbPath = null) {
  return new Promise(async (resolve, reject) => {
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
    await page.goto(templateUrl, { waitUntil: "networkidle" });
    await page.evaluate((cfg) => window.initScene(cfg), { ...props, mode });

    if (outThumbPath) {
      await page.evaluate(() => window.renderAtTime(2.5));
      await page.screenshot({ path: outThumbPath, type: "png" });
    }

    const ffmpegArgs = [
      "-y",
      "-f", "image2pipe",
      "-vcodec", "png",
      "-r", String(fps),
      "-i", "-",
      "-i", props.timings.audio_file,
      "-c:v", "libx264",
      "-pix_fmt", "yuv420p",
      "-preset", "medium",
      "-crf", "20",
      "-c:a", "aac",
      "-shortest",
      "-movflags", "+faststart",
      outVideoPath,
    ];

    const ff = spawn("ffmpeg", ffmpegArgs, { stdio: ["pipe", "inherit", "inherit"] });
    ff.on("error", reject);
    ff.on("close", async (code) => {
      await page.close();
      if (code === 0) resolve();
      else reject(new Error(`FFmpeg exited with code ${code}`));
    });

    try {
      for (let f = 0; f < totalFrames; f++) {
        const t = f / fps;
        await page.evaluate((timeSec) => window.renderAtTime(timeSec), t);
        const buf = await page.screenshot({ type: "png" });
        if (!ff.stdin.write(buf)) {
          await new Promise((r) => ff.stdin.once("drain", r));
        }
      }
      ff.stdin.end();
    } catch (err) {
      ff.kill();
      reject(err);
    }
  });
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
