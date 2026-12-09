import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const ROOT_DIR = path.dirname(fileURLToPath(import.meta.url));
const CHROME = process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".mjs": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".svg": "image/svg+xml",
  ".wasm": "application/wasm",
};

function startServer(rootDir) {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const cleanUrl = (req.url || "/").split("?")[0];
      const rel = decodeURIComponent(cleanUrl).replace(/^\/+/, "");
      const filePath = path.resolve(rootDir, rel);
      if (!filePath.startsWith(rootDir) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
        res.writeHead(404);
        res.end("Not found");
        return;
      }
      const ext = path.extname(filePath).toLowerCase();
      res.writeHead(200, { "Content-Type": MIME[ext] || "application/octet-stream" });
      fs.createReadStream(filePath).pipe(res);
    });
    server.listen(0, "127.0.0.1", () => {
      resolve({ server, port: server.address().port });
    });
  });
}

function parseArgs(argv) {
  const opts = {
    mode: "sheet", // "sheet" | "export"
    entry: "",
    out: "",
    width: 1080,
    height: 1350,
    dpr: 1,
    fps: 60,
    duration: 12.0,
    workers: 4,
    timestamps: null,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--mode") opts.mode = argv[++i];
    else if (a === "--entry") opts.entry = argv[++i];
    else if (a === "--out") opts.out = argv[++i];
    else if (a === "--width") opts.width = Number(argv[++i]);
    else if (a === "--height") opts.height = Number(argv[++i]);
    else if (a === "--dpr") opts.dpr = Number(argv[++i]);
    else if (a === "--fps") opts.fps = Number(argv[++i]);
    else if (a === "--duration") opts.duration = Number(argv[++i]);
    else if (a === "--workers") opts.workers = Number(argv[++i]);
    else if (a === "--timestamps") opts.timestamps = argv[++i].split(",").map(Number);
  }
  return opts;
}

async function launchWebGLBrowser() {
  return chromium.launch({
    headless: true,
    executablePath: CHROME,
    args: [
      "--enable-webgl",
      "--ignore-gpu-blocklist",
      "--use-gl=angle",
      "--use-angle=metal",
      "--enable-unsafe-swiftshader",
    ],
  });
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.entry || !opts.out) {
    throw new Error("Usage: node capture_web.mjs --mode sheet|export --entry <rel/index.html> --out <out.png|framesDir>");
  }

  const { server, port } = await startServer(ROOT_DIR);
  const url = `http://127.0.0.1:${port}/${opts.entry.replace(/^\/+/, "")}?export=1`;
  const browser = await launchWebGLBrowser();
  const errors = [];

  try {
    if (opts.mode === "sheet") {
      const ts = opts.timestamps || [0.0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0];
      const page = await browser.newPage({
        viewport: { width: opts.width, height: opts.height },
        deviceScaleFactor: opts.dpr,
      });
      page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
      page.on("console", (m) => {
        if (m.type() === "error") errors.push(`console.error: ${m.text()}`);
      });

      await page.goto(url, { waitUntil: "networkidle" });
      await page.evaluate(async () => {
        if (document.fonts && document.fonts.ready) await document.fonts.ready;
      });
      await page.waitForFunction(() => typeof window.renderAt === "function" && window.__SCENE_READY__ === true, { timeout: 45000 });

      const frames = [];
      for (const t of ts) {
        await page.evaluate(
          (val) =>
            new Promise((res) => {
              window.renderAt(val);
              requestAnimationFrame(() => requestAnimationFrame(res));
            }),
          t
        );
        const buf = await page.screenshot({ type: "png" });
        frames.push({ t, dataUrl: `data:image/png;base64,${buf.toString("base64")}` });
      }

      const sp = await browser.newPage();
      const cellW = 360;
      const cellH = Math.round((opts.height / opts.width) * cellW);
      const pad = 14, headerH = 26, cols = 3, rows = 3;
      const totalW = cols * cellW + (cols + 1) * pad;
      const totalH = rows * (cellH + headerH) + (rows + 1) * pad;
      await sp.setViewportSize({ width: totalW, height: totalH });
      await sp.setContent(`<html><body style="margin:0;background:#111317;"><canvas id="c" width="${totalW}" height="${totalH}"></canvas></body></html>`);
      await sp.evaluate(
        async ({ frames, cellW, cellH, pad, headerH, cols }) => {
          const c = document.getElementById("c");
          const ctx = c.getContext("2d");
          ctx.fillStyle = "#111317";
          ctx.fillRect(0, 0, c.width, c.height);
          for (let i = 0; i < frames.length; i++) {
            const col = i % cols, row = Math.floor(i / cols);
            const x = pad + col * (cellW + pad);
            const y = pad + row * (cellH + headerH + pad);
            ctx.fillStyle = "#1F242D";
            ctx.fillRect(x, y, cellW, headerH);
            ctx.fillStyle = "#F1F5F9";
            ctx.font = "bold 13px ui-monospace, monospace";
            ctx.fillText(`#${i + 1}  t = ${frames[i].t.toFixed(3)}`, x + 10, y + 17);
            const img = new Image();
            img.src = frames[i].dataUrl;
            await new Promise((r) => (img.onload = r));
            ctx.drawImage(img, x, y + headerH, cellW, cellH);
            ctx.strokeStyle = "#334155";
            ctx.strokeRect(x, y, cellW, cellH + headerH);
          }
        },
        { frames, cellW, cellH, pad, headerH, cols }
      );
      const outPath = path.resolve(ROOT_DIR, opts.out);
      fs.mkdirSync(path.dirname(outPath), { recursive: true });
      await sp.screenshot({ path: outPath, type: "png" });
      console.log(`Saved 3x3 sheet: ${outPath} (${totalW}x${totalH})`);
    } else if (opts.mode === "export") {
      const totalFrames = Math.round(opts.fps * opts.duration);
      const outDir = path.resolve(ROOT_DIR, opts.out);
      fs.rmSync(outDir, { recursive: true, force: true });
      fs.mkdirSync(outDir, { recursive: true });

      const t0 = Date.now();
      let completed = 0;
      const chunk = Math.ceil(totalFrames / opts.workers);

      await Promise.all(
        Array.from({ length: opts.workers }, (_, w) =>
          (async () => {
            const start = w * chunk;
            const end = Math.min(totalFrames, start + chunk);
            if (start >= end) return;
            const page = await browser.newPage({
              viewport: { width: opts.width, height: opts.height },
              deviceScaleFactor: opts.dpr,
            });
            page.on("pageerror", (e) => errors.push(`W${w} pageerror: ${e.message}`));
            page.on("console", (m) => {
              if (m.type() === "error") errors.push(`W${w} console.error: ${m.text()}`);
            });
            await page.goto(url, { waitUntil: "networkidle" });
            await page.evaluate(async () => {
              if (document.fonts && document.fonts.ready) await document.fonts.ready;
            });
            await page.waitForFunction(() => typeof window.renderAt === "function" && window.__SCENE_READY__ === true, { timeout: 60000 });

            for (let i = start; i < end; i++) {
              const t = i / totalFrames;
              await page.evaluate(
                (val) =>
                  new Promise((res) => {
                    window.renderAt(val);
                    requestAnimationFrame(() => requestAnimationFrame(res));
                  }),
                t
              );
              const fname = `frame_${String(i).padStart(4, "0")}.jpg`;
              await page.screenshot({ path: path.join(outDir, fname), type: "jpeg", quality: 97 });
              completed++;
              if (completed % 90 === 0 || completed === totalFrames) {
                console.log(`Rendered ${completed}/${totalFrames} frames (${((Date.now() - t0) / 1000).toFixed(1)}s)`);
              }
            }
            await page.close();
          })()
        )
      );
      console.log(`Exported ${totalFrames} frames (${opts.width * opts.dpr}x${opts.height * opts.dpr}) to ${outDir} in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
    }

    if (errors.length) {
      console.error("Browser errors:\n" + errors.join("\n"));
      process.exitCode = 1;
    }
  } finally {
    await browser.close();
    server.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
