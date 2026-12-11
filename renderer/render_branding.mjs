// Renders channel art: out/branding/banner.png (2560x1440) and out/branding/avatar.png (800x800).
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.resolve(here, "..", "out", "branding");
fs.mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch();
for (const [kind, width, height] of [["banner", 2560, 1440], ["avatar", 800, 800]]) {
  const page = await browser.newPage({ viewport: { width, height } });
  await page.goto(pathToFileURL(path.join(here, "branding.html")).href, { waitUntil: "networkidle" });
  await page.evaluate(async (k) => { await document.fonts.ready; window.drawBranding(k); }, kind);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: path.join(outDir, `${kind}.png`) });
  await page.close();
  console.log(`[branding] ${kind}.png`);
}
await browser.close();
