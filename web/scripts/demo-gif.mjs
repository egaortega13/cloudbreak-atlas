// Records the README demo GIF and the link-preview image from a running site.
//   node scripts/demo-gif.mjs <site-url> <out.gif> <og.png>
// Story: History > Banjir Jabodetabek 1 Jan 2020, scrubbing the timeline from the first
// flagged kelurahan to the flood peak. Needs ffmpeg on PATH.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readdirSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "@playwright/test";

const [url, gifOut, ogOut] = process.argv.slice(2);
if (!url || !gifOut || !ogOut) throw new Error("usage: demo-gif.mjs <site-url> <out.gif> <og.png>");
const GIF_MAX = 4 * 1024 * 1024;
const PEAK = 72; // first hour of the 2020-01 event with 110+ kelurahan flagged
const FROM = 24; // the GIF starts here: the hours before are quiet
const work = mkdtempSync(join(tmpdir(), "demo-gif-"));
const browser = await chromium.launch();
let trim = 0;

async function openEvent(page) {
  await page.goto(url);
  await page.getByRole("tab", { name: "Riwayat" }).click();
  await page.getByRole("button", { name: /Banjir Jabodetabek 1 Jan 2020/ }).click();
  const slider = page.getByRole("slider", { name: "Jam yang ditampilkan" });
  // Picking an event remounts the dashboard: wait for the 2020 event before taking focus.
  for (let i = 0; !((await slider.getAttribute("aria-valuetext")) ?? "").includes("Jan"); i++) {
    if (i > 60) throw new Error("event 2020-01 did not load");
    await page.waitForTimeout(250);
  }
  await page.waitForTimeout(2000); // basemap tiles
  await slider.focus();
  if (!(await slider.evaluate((el) => el === document.activeElement)))
    throw new Error("timeline slider did not take focus");
  await page.keyboard.press("Home");
  return slider;
}

try {
  // Link preview: 1440x756 renders the wide layout; ffmpeg scales it to 1200x630 below.
  const og = await browser.newPage({ viewport: { width: 1440, height: 756 } });
  await openEvent(og);
  for (let i = 0; i < PEAK; i++) await og.keyboard.press("ArrowRight");
  await og.waitForTimeout(2500);
  await og.screenshot({ path: join(work, "og.png") });
  await og.close();

  const ctx = await browser.newContext({
    viewport: { width: 1280, height: 720 },
    recordVideo: { dir: work, size: { width: 1280, height: 720 } },
  });
  const t0 = Date.now(); // the video starts with the page
  const page = await ctx.newPage();
  await openEvent(page);
  for (let i = 0; i < FROM; i++) await page.keyboard.press("ArrowRight");
  await page.waitForTimeout(1500);
  trim = (Date.now() - t0) / 1000 - 1; // keep one still second before the scrub
  for (let i = FROM; i < PEAK; i++) {
    await page.keyboard.press("ArrowRight");
    await page.waitForTimeout(180);
  }
  await page.waitForTimeout(2500);
  await ctx.close(); // flushes the video
} finally {
  await browser.close();
}

const video = join(
  work,
  readdirSync(work).find((f) => f.endsWith(".webm")),
);
const palette = join(work, "palette.png");
const filters = `trim=start=${trim.toFixed(2)},setpts=PTS-STARTPTS,fps=5,scale=720:-1:flags=lanczos`;
execFileSync("ffmpeg", [
  "-y",
  "-loglevel",
  "error",
  "-i",
  video,
  "-vf",
  `${filters},palettegen=max_colors=64:stats_mode=diff`,
  palette,
]);
execFileSync("ffmpeg", [
  "-y",
  "-loglevel",
  "error",
  "-i",
  video,
  "-i",
  palette,
  "-lavfi",
  `${filters}[x];[x][1:v]paletteuse=dither=none:diff_mode=rectangle`,
  gifOut,
]);
execFileSync("ffmpeg", [
  "-y",
  "-loglevel",
  "error",
  "-i",
  join(work, "og.png"),
  "-vf",
  "scale=1200:630:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=none",
  ogOut,
]);
rmSync(work, { recursive: true, force: true });

const size = statSync(gifOut).size;
console.log(
  `${gifOut} ${(size / 1e6).toFixed(2)} MB, ${ogOut} ${(statSync(ogOut).size / 1e3).toFixed(0)} KB`,
);
if (size > GIF_MAX) throw new Error(`GIF is over 4 MB (${size} bytes)`);
if (statSync(ogOut).size > 300_000) throw new Error("link-preview image is over 300 KB");
