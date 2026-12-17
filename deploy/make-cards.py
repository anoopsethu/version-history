"""Copies the sample recap onto the landing page: its wide cards, drawn at 3:2 for the landing page only, become the
pile in the hero (landing/assets/cards/<id>.jpg) and its story becomes landing/sample/index.html ("Watch a sample").
Run from version-history/ after changing the template:   python3 deploy/make-cards.py
Builds the sample with the current template (no video, no ledger), so the cards always match the product.
The sample page is the product's own story player with these changes for the site: no Share / Save buttons (it isn't
your year to share), a "Make yours" button back to the landing page (laptops: top right, level with the logo; phones: in
the controls row), the top logo links home, and on laptops the keyboard hints sit centred under the card.
  python3 deploy/make-cards.py --page   re-applies just those changes to landing/sample/index.html, no rebuild.
macOS only: it converts the PNGs with sips."""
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
    for png in sorted(tall.glob("*.png")):
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "78", "-Z", "1200",
                        str(png), "--out", str(CARDS / f"{png.stem}.jpg")], check=True, stdout=subprocess.DEVNULL)
    (LANDING / "sample").mkdir(exist_ok=True)
    shutil.copy(story, SAMPLE)
    site_page(SAMPLE)

# the cards are served as immutable for a year (landing/_headers), so the page asks for them by a tag made from their
# contents: new cards get a new address and every browser fetches them; unchanged cards keep theirs
import hashlib
tag = hashlib.sha256(b"".join(p.read_bytes() for p in sorted(CARDS.glob("*.jpg")))).hexdigest()[:8]
page = LANDING / "index.html"
html, n = re.subn(r'(data-src="assets/cards/[a-z-]+\.jpg)(\?v=[^"]*)?"', rf'\1?v={tag}"', page.read_text(encoding="utf-8"))
page.write_text(html, encoding="utf-8")
print(f"card addresses in landing/index.html tagged ?v={tag} ({n} cards)")

size = sum(p.stat().st_size for p in CARDS.glob("*.jpg"))
print(f"{len(list(CARDS.glob('*.jpg')))} cards ({size // 1024} KB) in {CARDS.relative_to(ROOT)}, sample story in landing/sample/")
