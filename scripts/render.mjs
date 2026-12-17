#!/usr/bin/env node
// Version History renderer: turns the built story HTML into PNG cards, summary images and an MP4.
// Runs a headless browser on this computer. Nothing is uploaded anywhere.
//
//   node scripts/render.mjs --html <built.html> --out <folder> [--only cards,summary,video,sheet] [--fps 30]
//
import { chromium } from "playwright";
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const args = Object.fromEntries(process.argv.slice(2).reduce((acc, a, i, all) => {
  if (a.startsWith("--")) acc.push([a.slice(2), all[i + 1] && !all[i + 1].startsWith("--") ? all[i + 1] : true]);
  return acc;
}, []));
const HTML = path.resolve(args.html || "template/story.html");
const OUT = path.resolve(args.out || "out");
const ONLY = new Set(String(args.only || "cards,summary,video,sheet").split(","));
const FPS = +(args.fps || 30);
const log = (...m) => console.log("·", ...m);

// a program on the PATH, found without a shell (Windows has no `sh`)
function which(cmd) {
  const exts = process.platform === "win32" ? (process.env.PATHEXT || ".EXE;.CMD;.BAT").split(";") : [""];
  for (const dir of (process.env.PATH || "").split(path.delimiter)) {
    for (const ext of exts) { const p = path.join(dir, cmd + ext); try { if (dir && fs.statSync(p).isFile()) return p; } catch {} }
  }
  return null;
}

async function launch() {
  const tries = [
    () => chromium.launch({ channel: "chrome" }),
    () => chromium.launch({ channel: "msedge" }),     // every Windows PC has Edge
    () => chromium.launch(),
    () => {
      const cache = path.join(os.homedir(), "Library/Caches/ms-playwright");
      const dirs = fs.existsSync(cache) ? fs.readdirSync(cache).filter(d => /^chromium-\d+$/.test(d)).sort().reverse() : [];
      for (const d of dirs) {
        const exe = path.join(cache, d, "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing");
        const exe2 = path.join(cache, d, "chrome-mac/Chromium.app/Contents/MacOS/Chromium");
        for (const e of [exe, exe2]) if (fs.existsSync(e)) return chromium.launch({ executablePath: e });
      }
      throw new Error("no cached Chromium");
    },
  ];
  let last;
  for (const t of tries) { try { return await t(); } catch (e) { last = e; } }
  throw new Error("Could not start a browser. Install Google Chrome, or run `npx playwright install chromium`.\n" + (last && last.message));
}

async function open(browser, query, [w, h]) {
  const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto(pathToFileURL(HTML).href + query);
  await page.waitForFunction(() => window.VH_READY === true, null, { timeout: 30000 });
  if (errors.length) throw new Error("Template error: " + errors.join(" | "));
  return page;
}

function ffmpegPath() {
  if (process.env.FFMPEG) return process.env.FFMPEG;
  const onPath = which("ffmpeg");
  if (onPath) return onPath;
  try {                                               // the ffmpeg the installer fetched with the renderer (ffmpeg-static)
    const bundled = createRequire(import.meta.url)("ffmpeg-static");
    if (bundled && fs.existsSync(bundled)) return bundled;
  } catch {}
  const cache = path.join(os.homedir(), "Library/Caches/ms-playwright");
  if (fs.existsSync(cache)) {
    for (const d of fs.readdirSync(cache).filter(x => x.startsWith("ffmpeg")).sort().reverse()) {
      const p = path.join(cache, d, "ffmpeg-mac");
      if (fs.existsSync(p)) return p;
    }
  }
  return null;
}

// one video: the story played frame by frame in a headless browser, piped to ffmpeg, then the soundtrack laid under it
async function video(browser, ff, query, size, name, needLand = false) {
  const page = await open(browser, query, size);
  if (needLand && !(await page.evaluate(() => document.body.classList.contains("land")))) { await page.close(); return null; }   // an older template
  const total = await page.evaluate(() => window.VH.total());
  const frames = Math.ceil(total * FPS);
  const file = path.join(OUT, name);
  const silent = path.join(OUT, "." + name.replace(/\.mp4$/, ".silent.mp4"));
  const enc = spawn(ff, ["-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", String(FPS), "-c:v", "mjpeg", "-i", "-",
    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", silent],
    { stdio: ["pipe", "inherit", "inherit"] });
  const done = new Promise((res, rej) => enc.on("close", c => c === 0 ? res() : rej(new Error("ffmpeg exited " + c))));
  const label = needLand ? "landscape video" : "video";
  for (let f = 0; f < frames; f++) {
    await page.evaluate(t => window.VH.seek(t), f / FPS);
    const buf = await page.screenshot({ type: "jpeg", quality: 92 });
    if (!enc.stdin.write(buf)) await new Promise(r => enc.stdin.once("drain", r));
    if (f % (FPS * 5) === 0) process.stdout.write(`\r· ${label} ${Math.round(f / frames * 100)}%   `);
  }
  enc.stdin.end();
  await done;
  // soundtrack: templates that list their sound cues (VH.events) get a jingle and sticker sounds, made locally
  const events = await page.evaluate(() => (window.VH.events ? window.VH.events() : null));
  await page.close();
  process.stdout.write("\r");
  let withSound = false;
  if (events && events.length) {
    const dataDir = path.join(OUT, ".data");
    fs.mkdirSync(dataDir, { recursive: true });
    const evFile = path.join(dataDir, "sound-cues.json"), wav = path.join(dataDir, "soundtrack.wav");
    fs.writeFileSync(evFile, JSON.stringify(events));
    const py = spawnSync(process.env.VH_PYTHON || (process.platform === "win32" ? "python" : "python3"), [path.join(path.dirname(fileURLToPath(import.meta.url)), "audio.py"), "--events", evFile, "--duration", String(total), "--out", wav], { encoding: "utf8" });
    if (py.status === 0) {
      const mux = spawnSync(ff, ["-y", "-loglevel", "error", "-i", silent, "-i", wav, "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", file]);
      withSound = mux.status === 0;
    }
    fs.rmSync(wav, { force: true });
  }
  if (withSound) fs.rmSync(silent, { force: true }); else fs.renameSync(silent, file);
  log(`${label} ${total.toFixed(1)}s${withSound ? " with sound" : ""}`);
  return file;
}

async function main() {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await launch();
  const results = { cards: [], summary: [], video: null, sheet: null };
  try {
    // ── the finished stickers (sharp, die-cut), so the story can open without making them in the viewer's browser ──
    {
      const ex = await open(browser, "?mode=card&land=1&i=0&export=stickers", [1920, 1080]);
      const json = await ex.evaluate(() => (window.VH.exportStickers ? window.VH.exportStickers() : null));
      await ex.close();
      if (json) { fs.mkdirSync(path.join(OUT, ".data"), { recursive: true }); fs.writeFileSync(path.join(OUT, ".data", "stickers.json"), json); log("stickers ready to embed"); }
    }
    // ── story cards ──
    // the template says its card size (the simple deck is 960x1920); older templates are 1080x1920
    const probe = await open(browser, "?mode=card&i=0", [1080, 1920]);
    const count = await probe.evaluate(() => window.VH.count());
    const CARD = await probe.evaluate(() => (window.VH.size ? window.VH.size() : [1080, 1920]));
    await probe.close();
    if (ONLY.has("cards") || ONLY.has("sheet")) {
      const dir = path.join(OUT, "stories");
      fs.mkdirSync(dir, { recursive: true });
      for (const f of fs.readdirSync(dir)) if (/^\d+-[\w-]+\.png$/.test(f)) fs.unlinkSync(path.join(dir, f));   // cards from an earlier build
      const page = await open(browser, "?mode=card&i=0", CARD);
      const ids = await page.evaluate(() => JSON.parse(document.getElementById("deck-data").textContent).cards.map(c => c.id));
      await page.close();
      // each card as a PNG for the folder, and a JPEG copy the story file carries for its Save image button
      const jpg = path.join(OUT, ".data", "cards");
      fs.rmSync(jpg, { recursive: true, force: true }); fs.mkdirSync(jpg, { recursive: true });
      for (let i = 0; i < count; i++) {
        const p = await open(browser, `?mode=card&i=${i}`, CARD);
        const file = path.join(dir, `${String(i + 1).padStart(2, "0")}-${ids[i]}.png`);
        await p.screenshot({ path: file });
        await p.screenshot({ path: path.join(jpg, `story-${String(i).padStart(2, "0")}.jpg`), type: "jpeg", quality: 92 });
        await p.close();
        results.cards.push(file);
      }
      log(`${count} story cards`);
      // the same cards in 16:9, as the story shows them on a laptop (LinkedIn carousels, slides)
      const wdir = path.join(OUT, "stories-wide");
      fs.mkdirSync(wdir, { recursive: true });
      for (const f of fs.readdirSync(wdir)) if (/^\d+-[\w-]+\.png$/.test(f)) fs.unlinkSync(path.join(wdir, f));
      let wide = 0;
      for (let i = 0; i < count; i++) {
        const p = await open(browser, `?mode=card&land=1&i=${i}`, [1920, 1080]);
        if (!(await p.evaluate(() => document.body.classList.contains("land")))) { await p.close(); break; }   // an older template
        await p.screenshot({ path: path.join(wdir, `${String(i + 1).padStart(2, "0")}-${ids[i]}.png`) });
        await p.screenshot({ path: path.join(jpg, `wide-${String(i).padStart(2, "0")}.jpg`), type: "jpeg", quality: 92 });
        await p.close(); wide++;
      }
      if (wide) log(`${wide} wide cards`);
    }

    // ── summary images ──
    if (ONLY.has("summary")) {
      for (const [fmt, size] of [["story", CARD], ["portrait", [1080, 1350]], ["square", [1080, 1080]]]) {
        const p = await open(browser, `?mode=summary&format=${fmt}`, size);
        const file = path.join(OUT, `summary-${fmt}.png`);
        await p.screenshot({ path: file });
        await p.close();
        results.summary.push(file);
      }
      // the 16:9 summary (what people share from a laptop): the desktop summary card, with the logo on it
      const last = count - 1, wide = await open(browser, `?mode=card&land=1&i=${last}`, [1920, 1080]);
      if (await wide.evaluate(() => document.body.classList.contains("land"))) {
        const file = path.join(OUT, "summary-wide.png");
        await wide.screenshot({ path: file });
        results.summary.push(file);
      }
      await wide.close();
      log(`${results.summary.length} summary images`);
    }

    // ── contact sheet (for review) ──
    if (ONLY.has("sheet") && results.cards.length) {
      const ff = ffmpegPath();
      if (ff) {
        const cols = Math.min(6, results.cards.length), rows = Math.ceil(results.cards.length / cols);
        const file = path.join(OUT, "overview.png");
        const inputs = results.cards.flatMap(f => ["-i", f]);
        const tw = Math.round(480 * CARD[0] / CARD[1]);
        const filt = results.cards.map((_, i) => `[${i}:v]scale=${tw}:480[s${i}]`).join(";") + ";" +
          results.cards.map((_, i) => `[s${i}]`).join("") +
          `xstack=inputs=${results.cards.length}:layout=${results.cards.map((_, i) => `${(i % cols) * (tw + 12)}_${Math.floor(i / cols) * 492}`).join("|")}:fill=0x040405[out]`;
        const r = spawnSync(ff, ["-y", "-loglevel", "error", ...inputs, "-filter_complex", filt, "-map", "[out]", "-frames:v", "1", file]);
        if (r.status === 0) { results.sheet = file; log("overview sheet"); }
      }
    }

    // ── video: step through time frame by frame, so every run is identical. Two shapes: the 9:16 story (Reels,
    // Stories, Shorts) and 16:9 (LinkedIn, YouTube, X), the same cards in their desktop layouts. ──
    if (ONLY.has("video")) {
      const ff = ffmpegPath();
      if (!ff) { log("no ffmpeg found, so the video was skipped: run npm install in the skill folder to fetch the one that comes with it"); }
      else {
        results.video = await video(browser, ff, "?mode=video", CARD, "version-history.mp4");
        const wide = await video(browser, ff, "?mode=video&land=1", [1920, 1080], "version-history-wide.mp4", true);
        if (wide) results.videoWide = wide;
      }
    }
  } finally {
    await browser.close();
  }
  fs.writeFileSync(path.join(OUT, ".render.json"), JSON.stringify(results, null, 2));
}

main().catch(e => { console.error("✗", e.message); process.exit(1); });
