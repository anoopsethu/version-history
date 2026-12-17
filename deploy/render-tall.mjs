// Draws the landing page's pile cards at 3:2 (1920 × 1280) from a built sample story. Landing only: the cards people
// make and share stay 16:9. Each wide card is drawn as it is, on a taller canvas, with its content moved down by half
// the extra height so it sits in the middle; the background simply runs taller. Nothing is cropped.
// Called by deploy/make-cards.py:   node deploy/render-tall.mjs <story.html> <out dir> <i:id> [<i:id> ...]
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
const require = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = require("playwright");

const [html, out, ...cards] = process.argv.slice(2);
const W = 1920, H = 1280, SHIFT = (H - 1080) / 2;
const browser = await chromium.launch({ channel: "chrome" }).catch(() => chromium.launch());
const page = await browser.newPage({ viewport: { width: W, height: H } });
for (const card of cards) {
  const [i, id] = card.split(":");
  await page.goto(`${pathToFileURL(html).href}?mode=card&land=1&i=${i}`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(3800);                                   // let the entrance animations finish
  await page.evaluate(({ H, SHIFT }) => {
    document.documentElement.style.setProperty("--H", H + "px");
    document.querySelectorAll(".lcard > *:not(.bgfx):not(.addr)").forEach(e => {
      const cs = getComputedStyle(e);
      if (cs.position !== "absolute") return;
      if (cs.bottom !== "auto" && parseFloat(cs.top) === 0) return;  // stretched top to bottom: it centres itself
      e.style.marginTop = SHIFT + "px";                               // a margin, since the entrance animations own translate
    });
  }, { H, SHIFT });
  await page.waitForTimeout(250);
  await page.screenshot({ path: `${out}/${id}.png`, clip: { x: 0, y: 0, width: W, height: H } });
}
await browser.close();
