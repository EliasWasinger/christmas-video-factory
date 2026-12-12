// Renders only the 16:9 thumbnail (intro frame) for a props.json; used to backfill thumbnails.
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

const props = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
await page.goto(pathToFileURL(path.resolve("renderer/template.html")).href, { waitUntil: "networkidle" });
await page.evaluate((cfg) => window.initScene(cfg), { ...props, mode: "16x9" });
await page.evaluate(() => window.renderAtTime(2.5));
await page.screenshot({ path: props.out_thumb, type: "png" });
await browser.close();
