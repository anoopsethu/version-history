"""Copies the sample recap onto the landing page: its wide cards, drawn at 3:2 for the landing page only, become the
pile in the hero (landing/assets/cards/<id>-1200.webp and -600.webp, plus a tiny inline preview of each) and its story
becomes landing/sample/index.html ("Watch a sample"). Needs cwebp (brew install webp).
Run from version-history/ after changing the template:   python3 deploy/make-cards.py
Builds the sample with the current template (no video, no ledger), so the cards always match the product.
The sample page is the product's own story player with these changes for the site: no Share / Save buttons (it isn't
your year to share), a "Make yours" button back to the landing page (laptops: top right, level with the logo; phones: in
the controls row), the top logo links home, and on laptops the keyboard hints sit centred under the card.
  python3 deploy/make-cards.py --page   re-applies just those changes to landing/sample/index.html, no rebuild.
Draws the cards with Chrome (Playwright) and encodes them with cwebp."""
import base64
import hashlib
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
LANDING = ROOT / "landing"
CARDS = LANDING / "assets" / "cards"
SAMPLE = LANDING / "sample" / "index.html"
PREVIEWS = {}   # card id -> its tiny preview, base64 WebP

SPARK = '<svg viewBox="0 0 256 256" aria-hidden="true"><path d="M128 16Q141 115 240 128Q141 141 128 240Q115 141 16 128Q115 115 128 16Z"/></svg>'
MAKE = f'<!--vh-site--><a class="mk" href="../"><span class="ic">{SPARK}</span><b>Make yours</b></a><!--/vh-site-->'
CSS = """<!--vh-site--><style>
#rail [data-act="share"],#rail [data-act="video"],#rail [data-act="image"],.rail-land #rail .sep,#shm,#vdm,#idm{display:none!important}
/* laptops: a compact yellow pill (the site's 2026 yellow) with a soft four-point sparkle that turns on hover */
.mk{display:flex;align-items:center;gap:10px;padding:12px 20px 12px 16px;border-radius:999px;background:#FFD84D;color:#211C16;
  font:700 16px/1 var(--round);letter-spacing:-.005em;text-decoration:none;white-space:nowrap;box-shadow:none;transition:transform .15s,background .15s}
.mk .ic{display:grid;place-items:center;width:auto;height:auto;background:none;box-shadow:none;color:inherit}
.mk .ic svg{fill:currentColor;width:18px;height:18px;transition:transform .35s}
.mk b{font-weight:inherit}
.mk:hover{background:#FFE170}.mk:hover .ic svg{transform:rotate(90deg) scale(1.1)}.mk:active{transform:scale(.97)}
.mk:focus-visible{outline:3px solid #FFD84D;outline-offset:3px}
body.at-end .mk{animation:mk-nudge 1.6s ease-in-out infinite}
@keyframes mk-nudge{0%,100%{transform:none}50%{transform:scale(1.06)}}
.rail-row #rail .mk{flex-direction:column;gap:6px;min-width:58px;padding:0 4px;background:none;box-shadow:none;color:#fff;font-size:11.5px;font-weight:700}.rail-row #rail .mk .ic{width:44px;height:44px;border-radius:50%;background:#FFD84D;color:#211C16}.rail-row #rail .mk .ic svg{width:19px;height:19px}
body.mode-player:not(.rail-row):not(.rail-land) #rail .mk{flex-direction:column;gap:8px;padding:0;background:none;box-shadow:none;color:#fff;font-size:13px;font-weight:600}
body.mode-player:not(.rail-row):not(.rail-land) #rail .mk .ic{width:52px;height:52px;border-radius:50%;background:#FFD84D;color:#211C16}
#mkbar{display:none;position:fixed;z-index:7;transition:opacity .45s ease .2s}body.mode-player.rail-land #mkbar{display:block}html:not(.vh-ready) #mkbar{opacity:0}
body.mode-player.rail-land #keys{left:50%!important;right:auto!important;translate:-50% 0}
#nav a{display:flex;align-items:center;gap:inherit;color:inherit;text-decoration:none}
.mk,.mk *,#nav a,#nav a *{cursor:pointer!important}
@media (prefers-reduced-motion:reduce){body.at-end .mk{animation:none}}
</style><!--/vh-site-->"""
# the story fills and places the nav (laptops) after it starts: wrap the logo in a link home, and on laptops move "Make
# yours" from the rail to the top right, level with the logo and lined up with the card's right edge
JS = """<!--vh-site--><script>(() => { const nav = document.getElementById("nav"), rail = document.getElementById("rail"), mk = rail && rail.querySelector(".mk");
  if (!nav || !mk) return;
  const bar = document.createElement("div"); bar.id = "mkbar"; document.body.append(bar);
  const wrap = () => { if (!nav.firstElementChild || nav.querySelector("a")) return; nav.innerHTML = `<a href="../" aria-label="Version History, home">${nav.innerHTML}</a>`; };
  const pos = () => {
    if (!document.body.classList.contains("rail-land")) { if (mk.parentElement === bar) rail.prepend(mk); return; }
    if (mk.parentElement !== bar) bar.append(mk);
    const st = document.getElementById("stage").getBoundingClientRect(), nv = nav.getBoundingClientRect();
    bar.style.right = Math.round(innerWidth - st.right) + "px"; bar.style.top = Math.round(nv.top + nv.height / 2 - bar.offsetHeight / 2) + "px";
  };
  wrap(); pos();
  new MutationObserver(wrap).observe(nav, {childList: true});
  new MutationObserver(pos).observe(nav, {attributes: true, attributeFilter: ["style"]});      // the story re-places the nav on every resize
  new MutationObserver(pos).observe(document.body, {attributes: true, attributeFilter: ["class"]});
  addEventListener("resize", () => requestAnimationFrame(pos)); })();</script><!--/vh-site-->"""


def site_page(path):
    """the sample story, made for the site (see the top of this file); safe to run again"""
    html = re.sub(r"<!--vh-site-->.*?<!--/vh-site-->", "", path.read_text(encoding="utf-8"), flags=re.S)
    rail = '<div id="rail" role="toolbar" aria-label="Save and share">'
    assert html.count(rail) == 1 and "</head>" in html, "the story's rail or head changed: update deploy/make-cards.py"
    html = html.replace(rail, rail + MAKE, 1).replace("</head>", CSS + "</head>", 1)
    i = html.rindex("</body>")
    path.write_text(html[:i] + JS + html[i:], encoding="utf-8")


if "--page" in sys.argv:
    site_page(SAMPLE)
    print("sample page updated:", SAMPLE.relative_to(ROOT))
    sys.exit()

with tempfile.TemporaryDirectory() as tmp:
    out = pathlib.Path(tmp) / "sample"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "run.py"), "build", "--sample", "--out", str(out),
                    "--no-open", "--no-ledger", "--no-video"], check=True, stdout=subprocess.DEVNULL)
    if CARDS.exists():
        shutil.rmtree(CARDS)
    CARDS.mkdir(parents=True)
    # the pile shows the wide cards drawn taller, at 3:2, for the landing page only (deploy/render-tall.mjs)
    cards = []
    for png in sorted((out / "stories-wide").glob("*.png")):
        n, card_id = re.match(r"^(\d+)-(.+)$", png.stem).groups()   # 14-persona.png -> persona.jpg: names that don't move with the deck order
        cards.append(f"{int(n) - 1}:{card_id}")
    tall = pathlib.Path(tmp) / "tall"
    tall.mkdir()
    story = out / "Version-History-2026.html"
    subprocess.run(["node", str(ROOT / "deploy" / "render-tall.mjs"), str(story), str(tall), *cards], check=True)
    # each card as WebP twice: 1200 wide for sharp screens, 600 for ordinary ones (a fifth of the bytes), plus a
    # 36px preview that goes inline in the page, so the pile shows its colours before any card arrives
    for png in sorted(tall.glob("*.png")):
        for w, q in ((1200, 78), (600, 76)):
            subprocess.run(["cwebp", "-quiet", "-q", str(q), "-resize", str(w), "0", "-metadata", "none",
                            str(png), "-o", str(CARDS / f"{png.stem}-{w}.webp")], check=True)
        prev = pathlib.Path(tmp) / f"{png.stem}-preview.webp"
        subprocess.run(["cwebp", "-quiet", "-q", "40", "-resize", "36", "0", "-metadata", "none", str(png), "-o", str(prev)], check=True)
        PREVIEWS[png.stem] = base64.b64encode(prev.read_bytes()).decode()
    (LANDING / "sample").mkdir(exist_ok=True)
    shutil.copy(story, SAMPLE)
    site_page(SAMPLE)

# the pile's markup in landing/index.html, rewritten in place (the order of the cards is kept as it is there):
# - the cards are served as immutable for a year (landing/_headers), so each address carries a tag made from the
#   files' contents: new cards get new addresses and every browser fetches them; unchanged cards keep theirs
# - each card offers both sizes (the browser picks by screen) and carries its preview as its background
# - the top card is preloaded from the <head>, on laptops only (phones show the pill tower and fetch no cards)
tag = hashlib.sha256(b"".join(p.read_bytes() for p in sorted(CARDS.glob("*.webp")))).hexdigest()[:8]
SIZES = "(min-width:900px) 40vw, 1px"   # the pile is about 40% of the window wide on laptops; hidden below that
url = lambda cid, w: f"assets/cards/{cid}-{w}.webp?v={tag}"
srcset = lambda cid: f"{url(cid, 600)} 600w, {url(cid, 1200)} 1200w"
page = LANDING / "index.html"
html = page.read_text(encoding="utf-8")
order = []
def card_tag(m):
    cid = m.group(1)
    order.append(cid)
    return (f'<img data-src="{url(cid, 1200)}" data-srcset="{srcset(cid)}" sizes="{SIZES}" '
            f'style="background-image:url(data:image/webp;base64,{PREVIEWS[cid]})" alt="" draggable="false" decoding="async">')
html, n = re.subn(r'<img data-src="assets/cards/([a-z-]+?)(?:-1200)?\.(?:jpg|webp)[^"]*"[^>]*>', card_tag, html)
assert n == len(PREVIEWS) == 15, f"expected 15 cards in the pile, found {n} tags and {len(PREVIEWS)} cards"
preload = (f'<link rel="preload" as="image" href="{url(order[0], 1200)}" imagesrcset="{srcset(order[0])}" imagesizes="{SIZES}" '
           f'media="(min-width:900px)" fetchpriority="high" data-pile>')
html = re.sub(r'<link rel="preload" as="image"[^>]*data-pile>\n?', "", html).replace("</head>", preload + "\n</head>", 1)
page.write_text(html, encoding="utf-8")
print(f"pile in landing/index.html: {n} cards tagged ?v={tag}, top card ({order[0]}) preloaded")

big = sum(p.stat().st_size for p in CARDS.glob("*-1200.webp")) // 1024
small = sum(p.stat().st_size for p in CARDS.glob("*-600.webp")) // 1024
print(f"{n} cards in {CARDS.relative_to(ROOT)}: {big} KB at 1200 wide, {small} KB at 600; sample story in landing/sample/")
