#!/usr/bin/env python3
"""Version History: a year-end recap for designers, made on this computer.

  python3 scripts/run.py doctor                 check what's installed and which data sources exist
  python3 scripts/run.py build [options]        collect → count → build the deck → check names → render

Build options:
  --year 2026            the year to recap (default: this year; in January, the year that just ended)
  --out DIR              where the files go (default: ~/Version History/<year>)
  --name NAME            the name on the cards (default: first name of this Mac's account)
  --anonymous            put "You" instead of a name
  --hide id,id           leave cards out (ids are listed after a build)
  --extras FILE          counts the agent gathered from connectors (JSON, numbers only)
  --no-video             skip the MP4 (faster)
  --no-open              don't open the story in the browser when it's ready
  --no-ledger            don't save this year's monthly tally
  --from-metrics         rebuild from the last run's counts without reading anything again
  --sample               render the built-in sample deck (no personal data read)

Nothing is uploaded. Session logs are read here, and only counts leave this script.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import deck as deckmod          # noqa: E402
import discover                 # noqa: E402
import guard                    # noqa: E402
import metrics as metricsmod    # noqa: E402
import simple as simplemod      # noqa: E402   (reshapes the deck into the story cards)
from collect import claude, files as filescol, git_repos, notes, voice as voicecol   # noqa: E402

OPTIONAL = []
for _name in ("codex", "cursor", "copilot", "gemini", "antigravity"):
    try:
        OPTIONAL.append(__import__(f"collect.{_name}", fromlist=["collect"]))
    except Exception:          # a collector that is missing or broken is skipped
        pass

TEMPLATE_DIR = ROOT / "template"          # the story: its HTML, fonts, 3D objects and badge icons
TEMPLATE = TEMPLATE_DIR / "story.html"


def say(msg):
    print(f"· {msg}", flush=True)


def first_name() -> str:
    try:
        full = subprocess.run(["id", "-F"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        full = ""
    first = re.split(r"[\s._\-]+", full.strip())[0] if full.strip() else ""
    return first[:1].upper() + first[1:] if first else "You"


# ── build steps ───────────────────────────────────────────────────────────────
def collect_all(year: int):
    since = dt.datetime(year, 1, 1).astimezone()
    until = dt.datetime(year, 12, 31, 23, 59, 59).astimezone()
    sessions, problems = [], []
    t0 = time.time()
    say("opening your year. Project names stay out of it; only counts come back")
    names = {"gemini": "Gemini CLI"}
    for mod, label in [(claude, "Claude Code and Cowork")] + [(m, names.get(m.__name__.split(".")[-1], m.__name__.split(".")[-1].title())) for m in OPTIONAL]:
        try:
            ss, pr = mod.collect(since, until)
        except Exception as exc:
            ss, pr = [], [f"{label}: skipped ({exc.__class__.__name__})"]
        sessions += ss
        problems += pr
        if ss and not any(s.prompts for s in ss):      # Antigravity: its chats are encrypted, so timing only
            say(f"{label}: {len(ss)} conversations (days used only; its chats can't be read)")
        elif ss:
            say(f"{label}: {len(ss)} sessions, {sum(len(s.prompts) for s in ss):,} prompts")
    tallies = notes.collect(year, {s.id for s in sessions})
    if tallies:
        say(f"monthly tallies: {len(tallies)} older sessions the tools have since deleted")
    commit_times = [t for s in sessions for t in s.__dict__.get("commit_times", [])]
    git_stats, pr = git_repos.collect(year, [s.project for s in sessions if s.project], commit_times=commit_times)
    problems += pr
    if git_stats.commits:
        say(f"git: {len(git_stats.commits):,} of your commits in {len(git_stats.repos)} repos")
    say("asking your Screenshots folder how it’s doing…")
    file_stats, pr = filescol.collect(year)
    problems += pr
    say(f"files: {file_stats.screenshots:,} screenshots, {file_stats.finals} files named “final”, {file_stats.fonts_added} new fonts")
    voice_stats, pr = voicecol.collect(year)
    problems += pr
    if voice_stats.dictations:
        say(f"voice: {voice_stats.words:,} words dictated into AI tools ({voice_stats.source})")
    say(f"read everything in {time.time() - t0:.0f}s")
    return sessions, tallies, git_stats, file_stats, voice_stats, problems


def inline_fonts(html: str, fonts_dir: pathlib.Path = TEMPLATE_DIR / "fonts") -> str:
    def repl(m):
        path = fonts_dir / m.group(1)
        if not path.exists():                      # only the chosen face ships in the package
            return m.group(0)
        data = base64.b64encode(path.read_bytes()).decode()
        return f'url("data:font/woff2;base64,{data}")'
    return re.sub(r'url\("fonts/([^"]+\.woff2)"\)', repl, html)


def build_html(sdeck: dict) -> str:
    """The story: deck, 3D objects, badge icons and fonts all inlined, so the shared file still opens offline."""
    html = TEMPLATE.read_text(encoding="utf-8")
    payload = json.dumps(sdeck, ensure_ascii=False).replace("</", "<\\/")
    html, count = re.subn(r'(<script id="deck-data" type="application/json">)[\s\S]*?(</script>)',
                          lambda m: m.group(1) + "\n" + payload + "\n" + m.group(2), html, count=1)
    if count != 1:
        raise SystemExit("simple template is missing its deck-data block")
    ill = {}
    for slug in sdeck.get("icons", []):
        f = TEMPLATE_DIR / "illustrations" / f"{slug}.webp"
        if f.exists():
            ill[slug] = "data:image/webp;base64," + base64.b64encode(f.read_bytes()).decode()
    badge_icons = (TEMPLATE_DIR / "badge-icons.json").read_text(encoding="utf-8") if (TEMPLATE_DIR / "badge-icons.json").exists() else "{}"
    html = html.replace('<script id="badge-icons" type="application/json">{}</script>',
                        '<script id="badge-icons" type="application/json">' + badge_icons + '</script>', 1)
    html = html.replace('<script id="ill-data" type="application/json">{}</script>',
                        '<script id="ill-data" type="application/json">' + json.dumps(ill) + '</script>', 1)
    keep = simplemod.FONT_FAMILY.get(sdeck.get("font", simplemod.FONT), "Fredoka")
    keep = {keep} if isinstance(keep, str) else set(keep)
    if not os.environ.get("VH_KEEP_FONTS"):           # previews of other faces set this; normal builds keep only the chosen face
        html = re.sub(r'@font-face\{font-family:"([^"]+)";[^}]*\}\n?', lambda m: m.group(0) if m.group(1) in keep else "", html)
    return inline_fonts(html)


SITE = "https://versionhistory.design"
# The caption ends by asking for a tag: another persona, never the person's own, so the post pulls in someone by name.
TAG_POOL = ["Night Owl", "Spacing Police", "Motion Nerd", "Screenshotter", "Systems Thinker", "Prototyper"]


def tag_line(deck: dict) -> str:
    own = deck["summary"]["persona"]["word"]
    pool = [p for p in TAG_POOL if p != own]
    seed = f"{deck['meta'].get('name', '')}{deck['meta']['year']}"
    return f"Tag the {pool[sum(map(ord, seed)) % len(pool)]} on your team."


def caption(deck: dict) -> str:
    """The post, short and punchy: a hook in the persona's voice, the funniest number, three stats, a dare with the link."""
    s, sh = deck["summary"], deck.get("share") or {}
    year = deck["meta"]["year"]
    stats = " · ".join(f"{st['value']:,}{'×' if st.get('f') == 'x' else ''} {st['label']}" for st in s["stats"][:3])
    beat = sh.get("beat")
    dare = f"Your turn. Bet you can’t beat {beat:,}: {SITE}" if isinstance(beat, int) else f"Your turn: {SITE}"
    parts = [sh.get("opener") or f"My {year} in design."]
    if sh.get("brag"):
        parts.append(sh["brag"])
    parts.append(f"{stats}\nDesign persona: The {s['persona']['word']}")
    parts.append(f"{dare}\nIt runs on your own computer. Nothing gets uploaded.")
    parts.append(tag_line(deck))
    parts.append(f"#VersionHistory{year} #DesignWrapped #UXDesign")
    return "\n\n".join(parts) + "\n"


def caption_short(deck: dict) -> str:
    """The dare alone, for X, Threads and Bluesky (280 to 500 characters at most)."""
    s, sh, year = deck["summary"], deck.get("share") or {}, deck["meta"]["year"]
    head = sh.get("brag_short") or f"My {year} in design: The {s['persona']['word']}."
    text = f"{head} Bet you can’t beat that.\n\nMake yours: {SITE}\n{tag_line(deck)}\n\n#VersionHistory{year} #DesignWrapped"
    if len(text) > 280:   # the tag goes first, then the hashtags
        text = f"{head} Bet you can’t beat that.\n\nMake yours: {SITE}\n\n#VersionHistory{year} #DesignWrapped"
    return text if len(text) <= 280 else f"{head}\n\nMake yours: {SITE}"


def embed_media(html_path: pathlib.Path, out: pathlib.Path, with_video: bool, caption_text: str, short_text: str | None = None) -> None:
    """After rendering, put the post caption, the summary image and the video inside the simple HTML, so its Save and
    Share buttons work from that one file (a page opened from disk cannot read the files next to it). Nothing leaves the
    computer: the buttons save to Downloads or hand the file to the system share sheet."""
    html = html_path.read_text(encoding="utf-8")
    def fill(tag_id: str, data: str) -> None:
        nonlocal html
        html, n = re.subn(rf'(<script id="{tag_id}"[^>]*>)[^<]*(</script>)', lambda m: m.group(1) + data + m.group(2), html, count=1)   # re-runnable
        if n != 1:
            raise SystemExit(f"simple template is missing its {tag_id} slot")
    fill("vh-caption", caption_text.replace("</", "< /"))
    if short_text and 'id="vh-caption-short"' in html:
        fill("vh-caption-short", short_text.replace("</", "< /"))
    for slot, name in (("vh-image", "summary-story.png"), ("vh-image-wide", "summary-wide.png")):   # phone and laptop
        img = out / name
        if img.exists():
            fill(slot, base64.b64encode(img.read_bytes()).decode())
    stickers = out / ".data" / "stickers.json"        # the finished stickers, so the story opens at once (made by the renderer)
    if stickers.exists() and 'id="vh-stickers"' in html:
        fill("vh-stickers", stickers.read_text(encoding="utf-8").replace("</", "<\\/"))
    cards = out / ".data" / "cards"                   # every card, both shapes, for Save image (JPEG keeps the file small)
    if cards.is_dir() and 'id="vh-cards"' in html:
        shots = {shape: [base64.b64encode(f.read_bytes()).decode() for f in sorted(cards.glob(f"{shape}-*.jpg"))] for shape in ("story", "wide")}
        if shots["story"]:
            fill("vh-cards", json.dumps(shots))
    for slot, name in (("vh-video", "version-history.mp4"), ("vh-video-wide", "version-history-wide.mp4")):   # 9:16 and 16:9
        vid = out / name
        if with_video and vid.exists() and f'id="{slot}"' in html:
            fill(slot, base64.b64encode(vid.read_bytes()).decode())
    html_path.write_text(html, encoding="utf-8")


def render(html_path: pathlib.Path, out: pathlib.Path, video: bool):
    only = "cards,summary,sheet" + (",video" if video else "")
    node = shutil.which("node")
    if not node:
        say("Node.js is not installed, so images and video were skipped. The story HTML is ready.")
        return False
    if not all((ROOT / "node_modules" / m).exists() for m in ("playwright", "ffmpeg-static")):
        say("installing the renderer (one time)…")         # ffmpeg-static brings the ffmpeg the video needs
        npm = shutil.which("npm") or "npm"                   # npm.cmd on Windows
        subprocess.run([npm, "install", "--no-audit", "--no-fund", "--omit=dev"], cwd=ROOT, check=False,
                       stdout=subprocess.DEVNULL)
    say("sticking stickers, tuning the jingle, filming both videos. A few minutes…" if video else "sticking stickers…")
    env = {**os.environ, "VH_PYTHON": sys.executable}         # the soundtrack runs on this same Python (Windows has no python3)
    r = subprocess.run([node, str(ROOT / "scripts" / "render.mjs"), "--html", str(html_path), "--out", str(out), "--only", only], cwd=ROOT, env=env)
    return r.returncode == 0


def build(args):
    year = args.year
    out = pathlib.Path(os.path.expanduser(args.out or f"~/Version History/{year}")).resolve()
    data_dir = out / ".data"
    data_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(data_dir, 0o700)
    name = "You" if args.anonymous else (args.name or first_name())
    hide = set(filter(None, (args.hide or "").split(",")))

    hashed_check = None
    if args.sample:
        m = json.loads((ROOT / "references" / "sample-metrics.json").read_text())
        deck = deckmod.build(m, name=args.name or "Alex", hide=hide)
        tokens, allow = set(), set()
    elif args.from_metrics:
        m = json.loads((data_dir / "metrics.json").read_text())
        g = json.loads((data_dir / "guard.json").read_text()) if (data_dir / "guard.json").exists() else {}
        tokens = set(g) if isinstance(g, list) else set()          # older runs kept the names themselves
        deck = deckmod.build(m, name=name, hide=hide)
        allow = set()
        hashed_check = (g.get("salt", ""), g.get("hashes", [])) if isinstance(g, dict) else None
    else:
        sessions, tallies, git_stats, file_stats, voice_stats, problems = collect_all(year)
        extras = json.loads(pathlib.Path(args.extras).read_text()) if args.extras else None
        say("counting every “just”, “please” and “still not working”…")
        m = metricsmod.compute(year, sessions, tallies, git_stats, file_stats, extras, voice_stats)
        say("looking for the things nobody thought to count…")
        m["discoveries"] = discover.find(sessions, git_stats, file_stats, m, metricsmod.friendly_model)
        shown = [f["id"] for f in m["discoveries"] if f["score"] >= discover.SHOW_AT]
        say(f"discoveries: {len(m['discoveries'])} unusual patterns found" + (f", strongest: {', '.join(shown[:4])}" if shown else ""))
        (data_dir / "metrics.json").write_text(json.dumps(m, indent=1, default=str))
        tokens = guard.blocklist(sessions, git_stats)
        salt = base64.b16encode(os.urandom(8)).decode()
        (data_dir / "guard.json").write_text(json.dumps({"salt": salt, "hashes": guard.hashed(tokens, salt)}))   # fingerprints, not names
        for f in (data_dir / "metrics.json", data_dir / "guard.json"):
            os.chmod(f, 0o600)
        if not args.no_ledger:
            saved = notes.save_ledger(metricsmod.ledger_records(sessions))
            if saved:
                say(f"saved a monthly tally of {saved} sessions to ~/.version-history (counts only), so next year reaches back further")
        for p in problems:
            say(f"note: {p}")
        deck = deckmod.build(m, name=name, hide=hide)
        allow = set()

    say("picking your design persona (no pressure)…")
    # the name guard
    allow |= guard.static_vocabulary(HERE / "deck.py", TEMPLATE) | guard.static_vocabulary(HERE / "metrics.py", TEMPLATE)
    allow |= guard.static_vocabulary(HERE / "discover.py", TEMPLATE)
    allow |= {w for f in git_repos.PUBLIC_FONTS.values() for w in re.findall(r"[a-z][a-z']{3,}", f.lower())}   # public typefaces only
    allow |= {name.lower()}
    for lst in deck["summary"].get("lists", []):
        allow |= {w.lower() for w in lst["items"]}
    hits = guard.check(deck, tokens, allow)
    if hashed_check:
        hits += guard.check_hashed(deck, hashed_check[1], hashed_check[0], allow)
    if hits:
        print("✗ The name guard found project or folder names in the deck, so nothing was rendered.")
        print(f"  {len(hits)} name(s) matched. Hide the cards that show them with --hide, then build again.")
        bad = [c["id"] for c in deck["cards"] if guard.check({"c": c}, set(hits))] + (["summary"] if guard.check(deck.get("summary", {}), set(hits)) else [])
        print("  cards:", ", ".join(bad) or "(summary)")
        sys.exit(2)
    say("name guard: no project, repo or folder names in any card")
    for warning in deckmod.lint(deck):
        say(f"copy over budget: {warning}")

    (data_dir / "deck.json").write_text(json.dumps(deck, indent=1, ensure_ascii=False))
    os.chmod(data_dir / "deck.json", 0o600)
    html_path = out / f"Version-History-{year}.html"
    story = simplemod.build(deck)                       # the deck reshaped into the story cards; checked again
    story_vocab = allow | guard.static_vocabulary(HERE / "simple.py", TEMPLATE)
    hits = guard.check(story, tokens, story_vocab)
    if hashed_check:
        hits += guard.check_hashed(story, hashed_check[1], hashed_check[0], story_vocab)
    if hits:
        print("✗ The name guard found project or folder names in the story cards, so nothing was rendered.")
        sys.exit(2)
    (data_dir / "story.json").write_text(json.dumps(story, indent=1, ensure_ascii=False))
    os.chmod(data_dir / "story.json", 0o600)
    html_path.write_text(build_html(story), encoding="utf-8")
    deck = {**deck, "cards": story["cards"]}            # for the card count below
    (out / "caption.txt").write_text(caption(deck) + "\n---\nShorter, for X, Threads and Bluesky:\n\n" + caption_short(deck) + "\n", encoding="utf-8")
    say(f"{len(deck['cards'])} cards: " + ", ".join(c["id"] for c in deck["cards"]))
    say(f"persona: The {deck['summary']['persona']['word']}")
    ok = render(html_path, out, video=not args.no_video)
    embed_media(html_path, out, with_video=ok and not args.no_video, caption_text=caption(deck), short_text=caption_short(deck))   # for Save / Share
    print()
    print(f"✓ Version History {year} is ready in {out}")
    print(f"  story (opens offline):  {html_path.name}")
    if ok:
        print("  story cards:            stories/*.png  (960×1920), stories-wide/*.png  (1920×1080)")
        print("  summary:                summary-wide.png, summary-story.png, summary-portrait.png, summary-square.png")
        if not args.no_video:
            print("  video:                  version-history.mp4 (9:16), version-history-wide.mp4 (16:9)")
        print("  review sheet:           overview.png")
    print("  post text:              caption.txt")
    if not args.no_open and open_file(html_path):
        print("  opened the story in your browser")
    return out


def open_file(path: pathlib.Path) -> bool:
    """Show the finished story in the person's browser, the moment it's ready."""
    try:
        if sys.platform == "darwin":
            cmd = ["open", str(path)]
        elif sys.platform.startswith("win"):
            os.startfile(str(path))                  # noqa: S606 (Windows only)
            return True
        else:
            cmd = ["xdg-open", str(path)]
        return subprocess.run(cmd, capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.TimeoutExpired, AttributeError):
        return False


def find_browser() -> str:
    """A Chromium browser the renderer can drive: Chrome, Edge (on every Windows PC) or Playwright's own."""
    home = pathlib.Path.home()
    pf = [os.environ.get(k) for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if os.environ.get(k)]
    spots = [("Google Chrome", pathlib.Path("/Applications/Google Chrome.app")), ("Google Chrome", home / "Applications/Google Chrome.app"),
             ("Microsoft Edge", pathlib.Path("/Applications/Microsoft Edge.app"))]
    spots += [("Google Chrome", pathlib.Path(d) / "Google/Chrome/Application/chrome.exe") for d in pf]
    spots += [("Microsoft Edge", pathlib.Path(d) / "Microsoft/Edge/Application/msedge.exe") for d in pf]
    for name, p in spots:
        if p.exists():
            return name
    for cmd, name in (("google-chrome", "Google Chrome"), ("chromium", "Chromium"), ("microsoft-edge", "Microsoft Edge")):
        if shutil.which(cmd):
            return name
    cache = [home / "Library/Caches/ms-playwright", home / ".cache/ms-playwright"] + ([pathlib.Path(os.environ["LOCALAPPDATA"]) / "ms-playwright"] if os.environ.get("LOCALAPPDATA") else [])
    return "Playwright's Chromium" if any(c.exists() for c in cache) else ""


# ── doctor ────────────────────────────────────────────────────────────────────
def doctor(_args):
    def row(label, ok, detail=""):
        print(f"  {'✓' if ok else '·'} {label}{(' — ' + detail) if detail else ''}")
    print("Version History — what this computer has")
    row("Python", sys.version_info >= (3, 9), sys.version.split()[0])
    node = shutil.which("node")
    row("Node.js (for images and video)", bool(node), subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip() if node else "install from nodejs.org")
    row("renderer installed", (ROOT / "node_modules" / "playwright").exists(), "" if (ROOT / "node_modules" / "playwright").exists() else "run: npm install (in the skill folder)")
    browser = find_browser()
    row("browser for rendering", bool(browser), browser or "install Google Chrome (or run: npx playwright install chromium)")
    bundled = (ROOT / "node_modules" / "ffmpeg-static").exists()
    row("ffmpeg (for the video)", bool(shutil.which("ffmpeg")) or bundled,
        "your own ffmpeg" if shutil.which("ffmpeg") else ("comes with the renderer" if bundled else "comes with the renderer: run npm install in the skill folder"))
    home = pathlib.Path.home()
    sources = [
        ("Claude Code sessions", home / ".claude/projects"),
        ("Cowork sessions", home / "Library/Application Support/Claude/local-agent-mode-sessions"),
        ("Codex sessions", pathlib.Path(os.environ.get("CODEX_HOME") or home / ".codex") / "sessions"),
        ("Cursor", home / "Library/Application Support/Cursor/User/globalStorage/state.vscdb"),
        ("Copilot Chat (VS Code)", home / "Library/Application Support/Code/User/workspaceStorage"),
        ("Gemini CLI sessions", home / ".gemini/tmp"),
        ("Antigravity (days used only)", home / ".gemini/antigravity"),
        ("Wispr Flow (words spoken, counts only)", home / "Library/Application Support/Wispr Flow/flow.sqlite"),
        ("Version History tally", home / ".version-history/ledger"),
    ]
    print("Data sources")
    for label, path in sources:
        row(label, path.exists())
    try:
        cfg = json.loads((home / ".claude/settings.json").read_text())
        days = cfg.get("cleanupPeriodDays", 30)
    except (OSError, ValueError):
        days = 30
    row("Claude Code keeps sessions for", True, f"{days} days" + ("  (raise cleanupPeriodDays so next year's recap covers more)" if days < 120 else ""))


def default_year(today: dt.date) -> int:
    """This year, except in January: the new year has nothing to look back on yet, so it's the year that just ended."""
    return today.year - 1 if today.month == 1 else today.year


def main(argv=None):
    ap = argparse.ArgumentParser(prog="version-history", description="A year-end recap for designers, made locally.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--year", type=int, default=default_year(dt.date.today()))
    b.add_argument("--out")
    b.add_argument("--name")
    b.add_argument("--anonymous", action="store_true")
    b.add_argument("--hide")
    b.add_argument("--extras")
    b.add_argument("--no-video", action="store_true")
    b.add_argument("--no-open", action="store_true", help="don't open the story in the browser when it's ready")
    b.add_argument("--no-ledger", action="store_true")
    b.add_argument("--from-metrics", action="store_true")
    b.add_argument("--sample", action="store_true")
    sub.add_parser("doctor")
    args = ap.parse_args(argv)
    if args.cmd == "doctor":
        doctor(args)
    else:
        build(args)


if __name__ == "__main__":
    main()
