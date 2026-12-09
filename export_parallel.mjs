import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { chromium } from "playwright";

const ROOT_DIR = path.dirname(fileURLToPath(import.meta.url));
const SCENE = path.join(ROOT_DIR, "scene.html");
const OUT_DIR = path.join(ROOT_DIR, "frames");
const CHROME = process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const FPS = 60;
const DURATION = 13.50;
const TOTAL_FRAMES = Math.round(FPS * DURATION); // 810
const WIDTH = 1080;
const HEIGHT = 1350;
const DPR = 2; // Outputs crisp 2160x2700 (4:5 2K/4K tier for max X H.264 bitrate!)
const WORKERS = 6;

async function main() {
  fs.rmSync(OUT_DIR, { recursive: true, force: true });
  fs.mkdirSync(OUT_DIR, { recursive: true });

  const u = pathToFileURL(SCENE);
  u.searchParams.set("export", "1");
  const wm = process.env.WM || "";
  if (wm) u.searchParams.set("wm", wm);
  const url = u.toString();

  const browser = await chromium.launch({ headless: true, executablePath: CHROME });
  const t0 = Date.now();
  let completed = 0;
  const errors = [];

  try {
    const chunk = Math.ceil(TOTAL_FRAMES / WORKERS);
    await Promise.all(
      Array.from({ length: WORKERS }, (_, w) =>
        (async () => {
          const start = w * chunk;
          const end = Math.min(TOTAL_FRAMES, start + chunk);
          const page = await browser.newPage({
            viewport: { width: WIDTH, height: HEIGHT },
            deviceScaleFactor: DPR,
          });
          page.on("pageerror", (e) => errors.push(`W${w} pageerror: ${e.message}`));
          page.on("console", (m) => {
            if (m.type() === "error") errors.push(`W${w} console.error: ${m.text()}`);
          });
          await page.goto(url, { waitUntil: "networkidle" });
          await page.evaluate(async () => {
            if (document.fonts && document.fonts.ready) await document.fonts.ready;
          });
          await page.waitForFunction(() => window.__SCENE_READY__ === true, { timeout: 45000 });

          for (let i = start; i < end; i++) {
            const t = i / TOTAL_FRAMES; // exact seamless loop step!
            await page.evaluate(
              (val) =>
                new Promise((res) => {
                  window.renderAt(val);
                  requestAnimationFrame(() => requestAnimationFrame(res));
                }),
              t
            );
            const fname = `frame_${String(i).padStart(4, "0")}.jpg`;
            await page.screenshot({ path: path.join(OUT_DIR, fname), type: "jpeg", quality: 98 });
            completed++;
            if (completed % 120 === 0 || completed === TOTAL_FRAMES) {
              const dt = ((Date.now() - t0) / 1000).toFixed(1);
              console.log(`Rendered ${completed}/${TOTAL_FRAMES} frames (${dt}s)`);
            }
          }
          await page.close();
        })()
      )
    );
  } finally {
    await browser.close();
  }

  if (errors.length) {
    console.error("Browser errors:\n" + errors.join("\n"));
    process.exit(1);
  }
  console.log(`Done exporting ${TOTAL_FRAMES} frames (${WIDTH * DPR}x${HEIGHT * DPR}) in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
