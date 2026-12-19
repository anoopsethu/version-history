// Draws the link-preview image (landing/og.png, 1200×630) from the live page itself, cut down to the
// essentials: the logo, "Version History" with its 2026 sticker, and the pile of sample cards.
// Run from version-history/: node deploy/make-og.mjs   (needs the landing preview server on :8792)
import { chromium } from "../node_modules/playwright-core/index.mjs";

const URL = process.env.OG_URL || "http://localhost:8792/";
const OUT = new globalThis.URL("../landing/og.png", import.meta.url).pathname;
const CSS = `
  .what,.get,.clock,.me,footer,main>.sample{display:none!important}
  /* two halves, each centred on the image's middle line; the title block set in from the left, the card pile on the right */
  main{min-height:630px;max-width:none;padding:0 40px 0 100px;grid-template-columns:minmax(0,1fr) 560px;grid-template-rows:1fr auto auto 1fr;column-gap:16px}
  .mark{grid-row:2;position:static;width:80px;margin:0 0 30px}
  h1{grid-row:3;font-size:88px;line-height:.94;white-space:nowrap}
  .pile-wrap{grid-row:1 / 5;justify-self:end;width:560px}
  .pile{width:470px;margin:0 45px}
`;

const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, reducedMotion: "reduce" });
await page.goto(URL + "?og=" + Date.now());
await page.addStyleTag({ content: CSS });
await page.evaluate(() => document.fonts.ready);
await page.waitForTimeout(500);
if (process.env.OG_MEASURE) console.log(JSON.stringify(await page.evaluate(() => {
  const b = s => { const r = document.querySelector(s).getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)]; };
  return { mark: b(".mark"), title: b("h1"), pile: b(".pile") };
})));
await page.screenshot({ path: OUT });
await browser.close();
console.log("wrote", OUT);
