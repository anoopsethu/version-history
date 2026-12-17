"""Build the deck: which cards a person gets, their copy, persona and badges.

Every line of copy is written here, with slots for numbers. The model never writes card text,
so the look and voice stay the same for everyone. A card is left out when its data is missing
or too small to be interesting. Variants are picked from a hash of the person and card, so the
same data always gives the same deck.
"""
from __future__ import annotations

import collections
import datetime as dt
import hashlib

import discover

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
MAX_STORY_CARDS = 12      # inside cards; with the cover, persona and summary a story is 15 cards, about a minute
MAX_FOUND = 1             # surprise discoveries among them

# Every inside card belongs to a group, and each group has a fixed number of slots: the strongest cards of a group
# win its slots. A new card makes stories more varied, never longer. Slots a thin group can't fill go to the
# strongest cards left over.
GROUP_SLOTS = {"numbers": 3, "design": 4, "habits": 3, "shipped": 1}
GROUPS = {
    "numbers": ["glowup", "diff", "changelog", "hours", "busiest", "stretch", "streak", "night", "bigone"],
    "design": ["obsessions", "spacing", "motion", "color", "font", "fonts", "figma", "figmacomments", "finals"],
    "habits": ["manners", "just", "words", "screens", "hoarder", "taste", "agree", "still", "conductor", "toolmaker", "meetings"],
    "shipped": ["shipped", "confessions", "deletekey", "tickets"],
}
GROUP_OF = {cid: g for g, ids in GROUPS.items() for cid in ids}
FAMILY = {"glowup": "growth", "diff": "growth", "changelog": "growth", "screens": "shots", "hoarder": "shots", "color": "colour", "font": "colour"}
# the order cards are shown in, whatever wins: numbers, the design brain, habits, what shipped, then → now
ORDER = ["glowup", "hours", "busiest", "stretch", "streak", "night", "bigone",
         "obsessions", "spacing", "motion", "color", "font", "fonts", "figma", "figmacomments", "finals",
         "manners", "just", "words", "screens", "hoarder", "taste", "agree", "still", "conductor", "toolmaker", "meetings",
         "shipped", "confessions", "deletekey", "tickets", "changelog", "diff"]

PERSONAS = {
    "conductor":    {"word": "Conductor", "line": "You give the work. AI does it. **Boss move.**", "accent": "#2F6BFF",
                     "post": "In {year} I stopped doing everything myself and started running a small team of AI agents."},
    "prototyper":   {"word": "Prototyper", "line": "You don’t just design it. You **build it.**", "accent": "#FFD84D",
                     "post": "In {year} I stopped handing off designs and started shipping them myself."},
    "spacing":      {"word": "Spacing Police", "line": "Not even 1px escapes you. **Pixel police.**", "accent": "#FF5634",
                     "post": "In {year} I hunted down every misaligned pixel I could find."},
    "director":     {"word": "Art Director", "line": "You know what you want. **No adjusting.**", "accent": "#C9BCFF",
                     "post": "In {year} I said “no, not like this” to AI more times than I can count. Luckily, something counted."},
    "night":        {"word": "Night Owl", "line": "Your best ideas come **after midnight.**", "accent": "#161616",
                     "post": "Most of my {year} happened after midnight. Here’s the receipt."},
    "screenshotter": {"word": "Screenshotter", "line": "Why explain when you can **just show?**", "accent": "#A6E9C0",
                     "post": "My {year}, explained mostly in screenshots."},
    "toolmaker":    {"word": "Toolmaker", "line": "You don’t just use tools. You **make them.**", "accent": "#FF9F47",
                     "post": "In {year} I didn’t just use AI tools. I built my own."},
    "explorer":     {"word": "Explorer", "line": "Every tool, every model. **You tried them all.**", "accent": "#FFB9D5",
                     "post": "In {year} I tried every AI tool and model I could get my hands on."},
    "craftsperson": {"word": "Craftsperson", "line": "Hands on the design. **AI can wait.**", "accent": "#F2EFE8",
                     "post": "My {year}: hands on the design, AI on standby."},
    "motion":       {"word": "Motion Nerd", "line": "If it doesn’t move, it’s **not done.**", "accent": "#7FD8FF",
                     "post": "In {year}, if it didn’t move, it wasn’t done."},
    "systems":      {"word": "Systems Thinker", "line": "Build it once. **Use it everywhere.**", "accent": "#B8F28C",
                     "post": "In {year} I built things once and used them everywhere."},
}
# Secret personas: a signal far past what even a strong, agent-heavy designer reaches unlocks one. The persona card
# gets a foil finish and a "Secret" stamp. Never called rare or ranked: we only know this one person's numbers.
SECRET = {
    "maestro":     {"word": "Agent Maestro", "line": "You don’t prompt. You **conduct.**", "accent": "#2F6BFF", "base": "conductor",
                    "post": "In {year} I stopped prompting and started conducting a whole orchestra of AI agents."},
    "whisperer":   {"word": "Pixel Whisperer", "line": "You and 1px have **an understanding.**", "accent": "#FF5634", "base": "spacing",
                    "post": "In {year} I had a quiet word with every single pixel."},
    "undo":        {"word": "Undo Artist", "line": "Every “no” made it **better.**", "accent": "#C9BCFF", "base": "director",
                    "post": "In {year} I said “no, not like this” so often it became a design method."},
    "philosopher": {"word": "3 am Philosopher", "line": "Big questions. **Small hours.**", "accent": "#161616", "base": "night",
                    "post": "In {year} I asked AI the big questions, mostly at 3 am."},
}
TRAIT_LABELS = {"conductor": "Delegation", "prototyper": "Shipping", "spacing": "Precision", "director": "Taste",
                "night": "Night owl", "screenshotter": "Show & tell", "toolmaker": "Toolmaking", "explorer": "Range", "craftsperson": "Craft",
                "motion": "Motion", "systems": "Systems"}
BOOKS = [(1_080_000, "all 7 Harry Potter books"), (257_000, "the longest Harry Potter book"), (77_000, "the first Harry Potter book")]


def pct_label(part, whole) -> str:
    v = 100 * part / max(1, whole)
    return "<1%" if 0 < v < 1 else f"{round(v)}%"


def n(x) -> str:
    return f"{int(round(x)):,}"


def pick(seed: str, options):
    h = int(hashlib.sha256(seed.encode()).hexdigest(), 16)
    return options[h % len(options)]


def hour_label(h: int) -> str:
    """A clock hour the way it's written here: 11am, 12pm (no space before am/pm)."""
    if h == 0:
        return "12am"
    if h == 12:
        return "12pm"
    return f"{h % 12}{'am' if h < 12 else 'pm'}"


def rgb(hexcode: str) -> str:
    h = hexcode.lstrip("#")
    return f"rgb({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)})"


def window_label(m) -> str:
    year = m["year"]
    if not m.get("first_day"):
        return str(year)
    a = dt.date.fromisoformat(m["first_day"])
    b = dt.date.fromisoformat(m["last_day"])
    if a.month <= 2:
        return str(year)
    return f"{MONTHS[a.month - 1]} – {MONTHS[b.month - 1]} {year}"


# ── content budget ────────────────────────────────────────────────────────────
# One idea per card: a short setup, one hero figure, one supporting fact, a two-line quip.
BUDGET = {"setup": 44, "unit": 34, "quip": 52, "chip": 22, "word": 12, "line": 44}
MAX_CHIPS, MAX_ROWS, MAX_DIFF_LINES = 2, 4, 6


def visible(text: str) -> str:
    return str(text or "").replace("**", "").replace("~", "")


def lint(deck) -> list:
    """Copy that breaks the budget. Empty means every card stays light."""
    out = []
    name_extra = max(0, len(str(deck.get("meta", {}).get("name", ""))) - 6)   # long names may run a little over
    for c in deck.get("cards", []):
        for key, limit in BUDGET.items():
            if c.get("id") == "cover":
                limit += name_extra
            if key == "word" and c.get("layout") != "word":
                continue                      # persona names are fitted to width instead
            if key in c and len(visible(c[key])) > limit:
                out.append(f'{c["id"]}.{key} is {len(visible(c[key]))} characters (budget {limit})')
        if len(c.get("chips") or []) > MAX_CHIPS:
            out.append(f'{c["id"]} has {len(c["chips"])} chips (budget {MAX_CHIPS})')
        if len(c.get("rows") or []) > MAX_ROWS:
            out.append(f'{c["id"]} has {len(c["rows"])} rows (budget {MAX_ROWS})')
        if len(c.get("lines") or []) > MAX_DIFF_LINES:
            out.append(f'{c["id"]} has {len(c["lines"])} diff lines (budget {MAX_DIFF_LINES})')
        if len(c.get("log") or []) > MAX_ROWS + 1:
            out.append(f'{c["id"]} has {len(c["log"])} release notes (budget {MAX_ROWS + 1})')
        for row in c.get("log") or []:
            if len(f'{row["verb"]} {row["what"]}') > BUDGET["line"]:
                out.append(f'{c["id"]} note "{row["verb"]} {row["what"]}" is over budget')
        if "·" in str(c.get("unit", "")):
            out.append(f'{c["id"]}.unit has two facts')
    return out


# ── persona ───────────────────────────────────────────────────────────────────
BENCH = {  # roughly what a strong, agent-heavy designer reaches in a year
    "conductor": 1.0, "prototyper": 400, "spacing": 6.0, "director": 5.0, "night": 10.0,
    "screenshotter": 0.6, "toolmaker": 8, "explorer": 1.0, "motion": 6.0, "systems": 3.0,
}


def persona_raw(m):
    """Each persona's signal as a multiple of the benchmark (1.0 = strong). Uncapped, used for picking."""
    p = max(1, m.get("prompts_text", 0))
    r = {}
    r["conductor"] = (min(1.5, m.get("peak_parallel", 0) / 6) + min(1.5, m.get("subagents", 0) / 300)) / 2
    r["prototyper"] = m.get("commits", 0) / BENCH["prototyper"]
    r["spacing"] = (m.get("spacing_prompts", 0) / p * 100) / BENCH["spacing"]
    r["director"] = (m.get("pushbacks", 0) / p * 100) / BENCH["director"]
    ph = m.get("peak_hour")
    r["night"] = (m.get("late_prompts", 0) / p * 100) / BENCH["night"] + (0.6 if ph is not None and (ph >= 21 or ph <= 3) else 0)
    r["screenshotter"] = (m.get("images", 0) / p) / BENCH["screenshotter"]
    r["toolmaker"] = (m.get("skills_built", 0) + 0.4 * m.get("agent_files", 0)) / BENCH["toolmaker"]
    r["explorer"] = (min(1.2, max(0, len(m.get("tools_seen") or m.get("tools", [])) - 1) / 3) + min(0.6, max(0, len(m.get("models", [])) - 1) / 10)) / 1.4
    r["motion"] = (m.get("motion_prompts", 0) / p * 100) / BENCH["motion"]
    r["systems"] = (m.get("system_prompts", 0) / p * 100) / BENCH["systems"]
    r["craftsperson"] = 3.0 if m.get("prompts", 0) < 60 else 0.2 + min(0.5, m.get("screenshots", 0) / 4000 + m.get("finals", 0) / 100)
    return r


def persona_scores(m):
    return {k: int(round(min(100, v * 72))) for k, v in persona_raw(m).items()}


def choose_persona(m):
    raw = persona_raw(m)
    order = list(PERSONAS)
    key = max(order, key=lambda k: (raw[k], -order.index(k)))
    scores = persona_scores(m)
    traits = [t for t in sorted(((TRAIT_LABELS[k], scores[k], raw[k]) for k in scores), key=lambda t: -t[2])[:3] if t[1] >= 8]
    return key, scores, [{"label": a, "v": int(b)} for a, b, _ in traits]


def secret_persona(m, raw):
    """A secret persona, when one signal goes far past the benchmark. None for almost everyone."""
    p = max(1, m.get("prompts_text", 0))
    px = m.get("px") or {}
    asked = next((f["facts"].get("pct", 0) for f in m.get("discoveries") or [] if f.get("id") == "questions"), 0)
    if m.get("peak_parallel", 0) >= 8 and m.get("subagents", 0) >= 500:
        return "maestro"
    if px.get("favourite") in (1, 2) and px.get("favourite_n", 0) >= 10 and raw.get("spacing", 0) >= 1:
        return "whisperer"
    if raw.get("director", 0) >= 2 and m.get("pushbacks", 0) >= 150:
        return "undo"
    if p >= 300 and m.get("late_prompts", 0) / p >= .15 and asked >= 25:
        return "philosopher"
    return None


def badges(m, persona_key):
    p = max(1, m.get("prompts_text", 0))
    cands = [
        ("Super polite", m.get("please", 0) / p * 100, 4, "polite"),
        ("Yes boss", m.get("agree", 0) / p * 100, 8, "agree"),
        ("Late-night shipper", m.get("late_prompts", 0), 25, "night"),
        ("Spacing police", m.get("spacing_prompts", 0) / p * 100, 3, "spacing"),
        ("Screenshotter", m.get("images", 0), 250, "screenshotter"),
        ("Commit machine", m.get("commits", 0), 300, "prototyper"),
        ("Toolmaker", m.get("skills_built", 0), 3, "toolmaker"),
        ("Streak keeper", m.get("streak", 0), 14, "streak"),
        ("Weekend warrior", m.get("weekend_prompts", 0) / p * 100, 15, "weekend"),
        ("Font hoarder", m.get("fonts_added", 0), 10, "fonts"),
        ("final_FINAL", m.get("finals", 0), 15, "finals"),
        ("Team boss", m.get("peak_parallel", 0), 4, "conductor"),
        ("Patience of a saint", m.get("still", 0), 25, "still"),
        ("Make it pop", m.get("pop", 0), 15, "pop"),
        ("Talks to AI", max(m.get("spoken_share", 0), m.get("voice_guess", 0)), 25, "voice"),
        ("PR raiser", m.get("prs", 0), 10, "prs"),
    ]
    got = [(name, v / thr) for name, v, thr, theme in cands if v >= thr and theme != persona_key]
    got.sort(key=lambda x: -x[1])
    return [name for name, _ in got[:3]]


def choose(cards, slots):
    """The strongest cards within each group's slots, one per family, then the strongest left to fill any gaps."""
    ranked = sorted(cards, key=lambda sc: -sc[0])
    used, families, chosen, rest = collections.Counter(), set(), [], []
    for _, c in ranked:
        fam = FAMILY.get(c["id"])
        if fam and fam in families:
            continue
        group = GROUP_OF.get(c["id"], "habits")
        if used[group] < GROUP_SLOTS[group] and len(chosen) < slots:
            chosen.append(c)
            used[group] += 1
            if fam:
                families.add(fam)
        else:
            rest.append(c)
    for c in rest:
        fam = FAMILY.get(c["id"])
        if len(chosen) >= slots:
            break
        if fam and fam in families:
            continue
        chosen.append(c)
        if fam:
            families.add(fam)
    return chosen


# ── easter eggs: numbers with a joke of their own ────────────────────────────
SPECIAL = {
    7: "One for every day of the week.", 8: "Eight. The 8px grid approves.", 12: "One for every month of the year.",
    16: "Sixteen. A very good base font size.", 24: "One for every hour of the day.", 42: "The answer to everything. Obviously.",
    100: "Exactly 100. Suspiciously round.", 101: "Design 101, passed with honours.", 200: "200 OK. Everything is fine.",
    360: "Full circle. Literally.", 365: "One for every day of the year.", 404: "Ironically, not found.",
    418: "Error 418: I’m a teapot. Chai break?", 500: "Internal server error. Classic.", 1080: "1080p. Very HD.",
    1234: "1, 2, 3, 4. Very orderly.", 1337: "Elite. The developers will get it.",
    1440: "The minutes in a day. Coincidence?", 1920: "A perfect desktop width.",
}
POWERS_OF_TWO = {64, 128, 256, 512, 1024, 2048, 4096, 8192}


def special_quip(v, year=None):
    """A joke for a number designers and developers know (404, 1080, 42…). None for everything else."""
    if not isinstance(v, int) or isinstance(v, bool) or v < 7:
        return None
    if v == year:
        return "Same as the year. We checked twice."
    if v in SPECIAL:
        return SPECIAL[v]
    if v in POWERS_OF_TWO:
        return "A power of two. The developers approve."
    d = str(v)
    if len(d) >= 3 and len(set(d)) == 1:
        return "Jackpot. Lucky you." if d == "777" else "The same digit, all the way. Satisfying."
    if len(d) >= 3 and all(int(b) - int(a) == 1 for a, b in zip(d, d[1:])):
        return "Like counting. One, two, three."
    if len(d) >= 3 and d == d[::-1]:
        return "A palindrome. Reads the same both ways."
    if v >= 1000 and v % 1000 == 0:
        return "A perfectly round number. Neat."
    return None


def card_number(c):
    """The whole number a card is about, if it has one."""
    lay = c.get("layout")
    if lay == "hero" and c.get("f", "int") == "int" and isinstance(c.get("value"), int):
        return c["value"]
    if lay == "compare":
        return c["a"]["value"]
    if lay == "word":
        return c.get("count")
    return None


# Comparisons with designers in general, only where published research supports them. Each one names its source on the
# card. UX Tools, State of Prototyping Spring 2026: 1,478 designers and builders, self-selected, open data under CC BY 4.0
# (https://www.uxtools.co/survey/2026/state-of-prototyping). Counted from its raw responses on 2026-12-14:
# "I write production code" 193/1,478 = 13.1% (12.3% of designers); "Yes, I build personal tools regularly" 374/1,478 = 25.3%.
# Never a rank or percentile: no published data says how many commits or skills a designer usually makes.
UXTOOLS = "Source: UX Tools, State of Prototyping 2026 (n = 1,478, CC BY 4.0)"
COMPARE = {
    "shipped": {"quip": "Only 1 in 8 designers write production code.", "source": UXTOOLS,
                "post": "Only 1 in 8 designers write production code (UX Tools, State of Prototyping 2026)."},
    "toolmaker": {"quip": "1 in 4 designers regularly builds their own tools.", "source": UXTOOLS,
                  "post": "Only 1 in 4 designers build their own tools regularly (UX Tools, State of Prototyping 2026)."},
}


# the word card: two jokes for each habit word (metrics.HABITS), and the line it adds to a post
HABIT_QUIPS = {
    "just": ["“Just one small change.” It never was.", "Every “just” meant one more hour."],
    "a little": ["A little bigger. A little lighter. A little more.", "Design happens a little at a time."],
    "a bit": ["A bit left. A bit up. A bit more. There.", "Every pixel, a bit at a time."],
    "slightly": ["Not more. Not less. Slightly.", "“Slightly” is a whole design decision."],
    "very": ["Very specific. Very you.", "Very much a designer thing to say."],
    "actually": ["“Actually, one more thing…”", "Actually, let’s try the first one again."],
    "basically": ["Basically, you knew what you wanted.", "Basically? Make it better."],
    "maybe": ["Maybe this. Maybe that. Probably both.", "“Maybe” meant “show me and I’ll decide.”"],
    "really": ["You really, really meant it.", "Really cared. Really."],
    "exactly": ["You knew exactly what you wanted.", "Exactly right, or not at all."],
    "properly": ["Not just done. Done properly.", "Close enough was never enough."],
    "literally": ["Literally your favourite word. Literally.", "You literally meant every word."],
    "honestly": ["Honestly? The AI could tell.", "Honest feedback, all year."],
    "super": ["Super clean. Super simple. Super you.", "Everything had to be super."],
    "again": ["Again. And again. Once more.", "Again? Again. The AI knows the drill."],
}
HABIT_BRAG = {
    "just": "It was never just one small change.", "a little": "A little bigger. A little lighter. A little more.",
    "a bit": "A bit left, a bit up, a bit more.", "slightly": "Never more. Never less. Slightly.",
    "very": "Very specific. Very me.", "actually": "Actually, one more thing.", "basically": "Basically, I knew what I wanted.",
    "maybe": "Maybe this, maybe that.", "really": "I really meant it.", "exactly": "I knew exactly what I wanted.",
    "properly": "Close enough was never enough.", "literally": "Literally.", "honestly": "Honestly.",
    "super": "Everything had to be super.", "again": "And again. And again.",
}

# the dare at the top of a post: the funniest card the person got, as one line they'd say out loud
BRAG_ORDER = ["just", "manners", "spacing", "taste", "still", "finals", "screens", "conductor", "hours", "busiest", "words",
              "streak", "agree", "shipped", "toolmaker", "glowup", "motion", "hoarder"]


def brag(c, m):
    """(what to say, the number to beat) for one card, or None."""
    cid, v = c["id"], card_number(c)
    if cid == "just":
        return f"I said “{c['word']}” to AI {n(v)} times this year. {HABIT_BRAG.get(c['word'], 'Small word. Big habit.')}", v
    if cid == "manners":
        return f"I said “please” to AI {n(v)} times this year. “Thank you”? Only {n(c['b']['value'])}.", v
    if cid == "spacing":
        return f"I asked AI to fix spacing {n(v)} times this year. Not one pixel got away.", v
    if cid == "taste":
        return f"I told AI “no” {n(v)} times this year. Taste is a full-time job.", v
    if cid == "still":
        return f"I typed “still” to AI {n(v)} times this year. As in “still not working”.", v
    if cid == "finals":
        return f"I have {n(v)} files with “final” in the name. None of them were.", v
    if cid == "screens":
        return f"I sent AI {n(v)} screenshots this year. Why explain when you can show?", v
    if cid == "conductor":
        return f"I handed work to {n(v)} helper agents this year. Designer by title, manager by habit.", v
    if cid == "hours":
        return f"I spent {n(v)} hours designing with AI this year. That’s {n(v / 8)} working days.", v
    if cid == "busiest":
        return f"My busiest day: {n(v)} prompts to AI. In one day.", v
    if cid == "words":
        return f"I typed {n(v)} words to AI this year. That’s a whole book, mostly feedback.", v
    if cid == "streak":
        return f"I worked with AI {n(v)} days in a row this year.", v
    if cid == "agree":
        return f"I said “yes, do it” to AI {n(v)} times this year. Easiest boss ever.", v
    if cid == "shipped":
        what = "pull requests" if "Pull" in c.get("setup", "") else "commits"
        return f"I shipped {n(v)} {what} this year. As a designer.", v
    if cid == "toolmaker":
        return f"I built {n(v)} tools and rules for AI this year.", v
    if cid == "glowup":
        return f"My AI use grew {c['value']}× this year.", None
    if cid == "motion":
        return f"I asked AI about motion {n(v)} times this year. If it didn’t move, it wasn’t done.", v
    if cid == "hoarder":
        return f"I took {n(v)} screenshots this year. Inspiration or evidence? Both.", v
    return None


# deleted scenes: cards that qualified but lost their slot, shown after the end credits (in the player only)
CUT_LABEL = {"busiest": "Prompts on your busiest day", "streak": "Days in a row with AI",
             "finals": "Files with “final” in the name", "manners": "Times you said “please”", "deletekey": "Lines of code you added"}


def deleted_scene(c):
    v = card_number(c)
    if v is None or c.get("layout") not in ("hero", "compare", "word"):
        return None
    if c["id"] in CUT_LABEL:
        label = CUT_LABEL[c["id"]]
    elif c.get("layout") == "word":
        label = f"Times you said “{c['word']}”"
    elif c.get("layout") == "compare":
        label = visible(c["a"]["label"])
    else:
        label = visible(c.get("setup", ""))
    label = label[:1].upper() + label[1:]
    return {"value": v, "label": label} if len(label) <= BUDGET["line"] else None


# ── cards ─────────────────────────────────────────────────────────────────────
def build(m, name="You", agent_label=None, hide=()):
    seed = f"{name}:{m['year']}"
    p_text = max(1, m.get("prompts_text", 0))
    cards = []          # (strength, card)

    def add(strength, card):
        if card["id"] not in hide:
            cards.append((strength, card))

    bm = {int(k): v for k, v in (m.get("by_month") or {}).items()}   # JSON turns the keys into strings
    months = [k for k in range(1, 13) if bm.get(k, 0) > 0]

    # Glow-up
    real = [k for k in months if bm[k] >= 5]
    if len(real) >= 3:
        first = real[0]
        peak = max(real, key=lambda k: bm[k])
        ratio = bm[peak] / max(1, bm[first])
        if ratio >= 2 and peak > first:
            span = peak - first
            span_txt = "one quarter" if span <= 3 else f"{span} months"
            add(min(1, ratio / 8) + .3, {
                "id": "glowup", "layout": "growth", "frame": "Glow-up",
                "setup": "How much your **AI use grew**",
                "value": round(ratio), "f": "x", "unit": "more prompts a month",
                "pair": [{"l": MONTHS[first - 1], "v": bm[first]}, {"l": MONTHS[peak - 1], "v": bm[peak]}],
                "quip": pick(seed + "glow", ["Even Sharma ji’s son can’t match this.", "From trainee to team lead. In months.", "Full power mode: ON."])})

    # Hours
    hours = m.get("hours", 0)
    if hours >= 10:
        days = hours / 8
        if hours >= 300:
            quip = pick(seed + "hrs", ["Your AI saw you more than your family did.", "Not one chai break for the poor AI."])
        elif hours >= 100:
            quip = "Not one chai break for the poor AI."
        else:
            quip = "Good start. The AI is just warming up."
        add(min(1, hours / 300) + .2, {"id": "hours", "layout": "hero", "frame": "Hours",
            "setup": "Hours you spent designing **with AI**", "value": hours, "f": "int",
            "unit": f"that’s {n(days)} working days", "quip": quip})

    # Top tools stay in the summary's list rather than taking a card
    tools = m.get("tools", [])

    # Manners
    please, thanks = m.get("please", 0), m.get("thanks", 0)
    if please >= 10:
        ratio = please / max(1, thanks)
        if thanks * 3 < please:
            quip = pick(seed + "man", ["Mom taught you please. Thank you, not so much.", "Lots of please. Very few thank yous."])
        elif thanks > please:
            quip = "More thank yous than pleases. Mom is proud."
        else:
            quip = "So polite. The AI will remember this."
        add(.75 + min(.3, please / 500), {"id": "manners", "layout": "compare", "frame": "Manners", "setup": "How polite you were **with AI**",
            "a": {"value": please, "label": "times you said “please”"}, "b": {"value": thanks, "label": "times you said “thank you”"},
            "ratio": f"{ratio:.1f}×" if thanks else "∞", "quip": quip})

    # The word: the habit word the person really used most (metrics.HABITS), only when it turns up in about
    # 1 prompt in 20, and "by far" only when it leads the next one by half again
    hb = m.get("habit") or {}
    hn, hp = hb.get("n", 0), max(1, hb.get("prompts", 0))
    if hn >= 30 and hn / hp >= .05:
        word, far = hb["word"], hn >= 1.5 * hb.get("next_n", 0)
        kind = "phrase" if " " in word else "word"
        add(.55 + min(.3, 3 * hn / hp) + (.1 if far else 0), {"id": "just", "layout": "word", "frame": "The word",
            "setup": f"Your favourite {kind}, **by far**" if far else f"Your favourite **{kind}**",
            "word": word, "count": hn, "unit": f"times, with “{hb['also']}”" if hb.get("also") else "times",
            "quip": pick(seed + "just", HABIT_QUIPS.get(word, ["Small word. Big habit."]))})

    # Screenshots shown to agents
    images = m.get("images", 0)
    shots = m.get("screenshots", 0)
    if images >= 30:
        every = max(1, round(p_text / max(1, m.get("prompts_with_images", 1))))
        add(.6 + min(.4, images / 800) + min(.15, shots / 10000), {"id": "screens", "layout": "hero", "frame": "Show, don’t tell",
            "setup": "Screenshots you **sent to AI**", "value": images, "f": "int", "decor": "stack",
            "unit": f"plus {n(shots)} you took this year" if shots >= 100 else f"1 in every {every} prompts",
            "quip": pick(seed + "img", ["Why type when you can screenshot?", "Less talking. More showing.", "Your AI has seen your whole screen. Twice."])})

    # Spacing police
    sp = m.get("spacing_prompts", 0)
    px = m.get("px") or {}
    if sp >= 15:
        pct = 100 * sp / p_text
        fav = px.get("favourite") if px.get("favourite_n", 0) >= 5 else None
        add(.6 + min(.4, pct / 8), {"id": "spacing", "layout": "hero", "frame": "Spacing police",
            "setup": "Prompts about **spacing and alignment**", "value": sp, "f": "int", "decor": "measure",
            "decorData": {"label": f"{fav or 4}px"},
            "unit": f"{fav}px was your favourite number" if fav else f"{pct:.0f}% of everything you asked",
            "quip": pick(seed + "sp", ["Even 1px off? Not on your watch.", f"The AI now dreams in {fav or 8}px.", "Pixel police, reporting for duty."])})

    # Design obsessions: what you talked about most
    topics = [t for t in m.get("topics", []) if t["prompts"] >= 10]
    if len(topics) >= 3 and p_text >= 100 and topics[0]["share"] >= 3:
        top, rest = topics[0], [t["name"].lower() for t in topics[1:3]]
        quips = {"spacing": "Every pixel, accounted for.", "layout": "Boxes inside boxes inside boxes.",
                 "type": "Bad kerning can’t hide from you.", "colour": "You see the world in hex now.",
                 "motion": "If it doesn’t move, it isn’t done.", "icons": "A picture is worth a thousand prompts.",
                 "copy": "Words are design too. You knew.", "system": "Build once. Use everywhere.",
                 "corners": "Life’s too short for sharp corners.", "states": "You plan for when things go wrong.",
                 "a11y": "Design for everyone. Respect.", "responsive": "Every screen size. You checked them all.",
                 "dark": "Lights off. Design on."}
        add(1.3, {"id": "obsessions", "layout": "hero", "frame": "Obsession", "setup": "Your design **obsession** this year",
                  "value": top["name"], "unit": f"then {rest[0]} and {rest[1]}",
                  "quip": quips.get(top["key"], "You know what you care about.")})

    # Motion
    mo = m.get("motion_prompts", 0)
    if mo >= 15 and 100 * mo / p_text >= 2:
        pct = 100 * mo / p_text
        add(.6 + min(.4, pct / 8), {"id": "motion", "layout": "hero", "frame": "Motion",
            "setup": "Prompts about **motion and animation**", "value": mo, "f": "int",
            "unit": f"{pct:.0f}% of everything you asked",
            "quip": pick(seed + "motion", ["If it doesn’t move, it isn’t done.", "Ease in. Ease out. Repeat."])})

    # Night shift
    ph = m.get("peak_hour")
    if ph is not None and p_text >= 100:
        late = m.get("late_prompts", 0)
        if late >= 20:
            quip = f"Plus {n(late)} prompts after midnight. Go to sleep!"
        elif ph >= 21 or ph <= 4:
            quip = "Who needs sleep when there’s a deadline?"
        else:
            quip = "Normal office hours. Very rare. Very good."
        add(.55 + min(.35, late / 150), {"id": "night", "layout": "hours", "frame": "Night shift", "setup": "Your **busiest hour** of the day",
            "value": hour_label(ph), "unit": "your peak hour",
            "series": m.get("by_hour", [0] * 24), "hi": ph, "night": late if late >= 5 else 0, "quip": quip})

    # Taste
    pb = m.get("pushbacks", 0)
    if pb >= 10:
        every = max(1, round(p_text / pb))
        add(.6 + min(.35, pb / 300), {"id": "taste", "layout": "hero", "frame": "Taste",
            "setup": "Times you told the AI **no**", "value": pb, "f": "int",
            "unit": f"1 in every {every} prompts",
            "quip": pick(seed + "taste", ["Picky? No. You just have good taste.", "“No, not like this.” You, very often."])})

    # Yes machine
    ag = m.get("agree", 0)
    if ag >= 50:
        add(.55 + min(.35, ag / 600), {"id": "agree", "layout": "hero", "frame": "Yes machine",
            "setup": "Times you just said **“yes, do it”**", "value": ag, "f": "int",
            "unit": "", "chip": "auto-approve: you",
            "quip": pick(seed + "agree", ["The easiest boss the AI ever had.", "Trust level: full."])})

    # Conductor
    subs = m.get("subagents", 0)
    if subs >= 10:
        peak = m.get("peak_parallel", 0)
        add(.6 + min(.4, subs / 300), {"id": "conductor", "layout": "hero", "frame": "Conductor",
            "setup": "Helper agents you **gave work to**", "value": subs, "f": "int", "decor": "swarm",
            "decorData": {"n": max(2, min(3, peak))}, "unit": f"up to {peak} at once" if peak > 1 else "",
            "quip": pick(seed + "cond", ["You manage a team now. Appraisals next?", "Designer by title. Manager by habit."])})

    # Toolmaker
    built = m.get("skills_built", 0) + m.get("agent_files", 0)
    if m.get("skills_built", 0) >= 2 or built >= 4:
        add(.6 + min(.35, built / 20), {"id": "toolmaker", "layout": "hero", "frame": "Toolmaker",
            "setup": "Tools and rules you **built for AI**", "value": built, "f": "int",
            "unit": f"{m.get('skills_built', 0)} skills, {m.get('agent_files', 0)} rule files",
            "quip": pick(seed + "tool", ["Jugaad level: expert.", "You don’t just use tools. You **make** them."])})

    # Busiest day
    bd = m.get("busiest_day")
    if bd and bd["prompts"] >= 60:
        d = dt.date.fromisoformat(bd["date"])
        add(.6 + min(.3, bd["prompts"] / 800), {"id": "busiest", "layout": "hero", "frame": "Busiest day",
            "setup": f"Your busiest day: **{bd['weekday']}, {d.day} {MONTHS[d.month - 1]}**", "value": bd["prompts"], "f": "int",
            "unit": "prompts in one day", "page": {"day": d.day, "month": MONTHS_LONG[d.month - 1]},
            "quip": pick(seed + "busy", ["Deadline day, right? We knew it.", "What happened that day? We have questions."])})

    # Longest stretch
    stretch = m.get("longest_stretch_min", 0)
    if stretch >= 90:
        h, mi = divmod(stretch, 60)
        add(.45 + min(.3, stretch / 600), {"id": "stretch", "layout": "hero", "frame": "Marathon",
            "setup": "Your longest non-stop session", "value": f"{h}h {mi:02d}m",
            "unit": f"on a {m.get('longest_stretch_weekday', '')}", "chip": "no breaks detected",
            "quip": pick(seed + "stretch", ["Drink water. Stretch. Blink.", "Your chair needs a break. So do you."])})

    # Streak
    streak = m.get("streak", 0)
    if streak >= 7:
        add(.4 + min(.3, streak / 60), {"id": "streak", "layout": "hero", "frame": "Streak",
            "setup": "Days in a row you **used AI**", "value": streak, "f": "int", "unit": "your longest streak",
            "quip": pick(seed + "streak", ["Not even Sunday could stop you.", "More regular than your morning alarm."])})

    # Words typed
    words = m.get("words_typed", 0)
    if words >= 5000:
        book = next((t for w, t in BOOKS if words >= w), None)
        add(.55 + min(.35, words / 150_000), {"id": "words", "layout": "hero", "frame": "Word count",
            "setup": "Words you typed **to AI**" if not m.get("spoken_share") else "Words you gave **to AI**", "value": words, "f": "int",
            "unit": (f"{m['spoken_share']}% of them said out loud" if m.get("spoken_share", 0) >= 5
                     else f"more than {book}" if book else f"about {n(words / 250)} book pages"),
            "quip": pick(seed + "words", ["You wrote a whole book. Mostly feedback.", "Your AI knows you better than your friends."])})

    # Shipped
    commits, repos = m.get("commits", 0), m.get("repos", 0)
    prs = m.get("prs", 0)
    if prs >= 3:
        add(.75 + min(.35, prs / 60), {"id": "shipped", "layout": "hero", "frame": "Shipped",
            "setup": "Pull requests you **raised**", "value": prs, "f": "int",
            "unit": f"plus {n(commits)} commits" if commits >= 20 else "", "chip": "gh pr create",
            "quip": pick(seed + "prs", ["Designers don’t ship code, they said.", "Developers, your review is pending."])})
    elif commits >= 20:
        series = m.get("commits_by_month", [])
        first = next((i for i, v in enumerate(series) if v), 0)
        cum, run = [], 0
        for v in series[first:]:
            run += v; cum.append(run)
        add(.7 + min(.3, commits / 1000), {"id": "shipped", "layout": "hero", "frame": "Shipped",
            "setup": "Commits you shipped **as a designer**", "value": commits, "f": "int", "decor": "graph",
            "decorData": {"series": cum if len(cum) >= 2 else [0, run]},
            "unit": (f"across {repos} projects" if repos > 1 else "in one project" if repos == 1 else ""), "chip": "git log --author=you",
            "quip": pick(seed + "ship", ["And they said designers can’t code.", "Developers, please adjust a little."])})

    # Commit confessions
    cw = m.get("commit_words", {})
    if commits >= 30 and cw:
        word, count = max(cw.items(), key=lambda kv: kv[1])
        lines = {"fix": "You broke it. You fixed it. Repeat.", "final": "It was never final.", "wip": "Work in progress. Always.",
                 "update": "Update. Update. Update.", "add": "Always adding. Never removing.", "polish": "Polish, polish, polish.",
                 "feat": "A new feature every day.", "refactor": "Cleaning up, like before Diwali."}
        add(.45 + min(.3, count / 400), {"id": "confessions", "layout": "word", "frame": "Commit confessions",
            "setup": "Your most common **commit word**", "word": word, "count": count, "unit": "commits",
            "quip": lines.get(word, "Your commits have a favourite word.")})

    # Colour of the year
    color, font = m.get("color"), (m.get("font") or {}).get("name")
    if color and color.get("uses", 0) >= 5:
        add(1.15, {"id": "color", "layout": "color", "frame": "Colour of the year", "hex": color["hex"], "font": font,
                  "line": f"Set in **{font}**" if font else f"Used **{n(color['uses'])} times** in code you shipped.",
                  "quip": pick(seed + "color", ["This was your colour. All year long.", "Your colour of the year. Pantone, take notes."])})
    elif font:
        add(1.0, {"id": "font", "layout": "hero", "frame": "Font of the year", "setup": "Your **font** of the year",
                  "value": font, "unit": f"used {n(m['font']['uses'])} times in your code",
                  "quip": pick(seed + "font", ["Your type. Literally.", "Loyal to one font. Respect."])})

    # Delete key
    added, deleted = m.get("lines_added", 0), m.get("lines_deleted", 0)
    if deleted >= 2000 and commits >= 20:
        quip = "You deleted more than you added. Brave." if deleted > added else "Deleting is designing too."
        add(.35, {"id": "deletekey", "layout": "compare", "frame": "Delete key", "setup": "Lines you added **vs** lines you deleted",
                  "a": {"value": added, "label": "lines added"}, "b": {"value": deleted, "label": "lines deleted"},
                  "ratio": f"{added / max(1, deleted):.1f}×", "quip": quip})

    # Screenshot hoarder
    if shots >= 100 and images < 30:
        add(.55 + min(.35, shots / 3000), {"id": "hoarder", "layout": "hero", "frame": "Screenshot hoarder",
            "setup": "Screenshots you **took** this year", "value": shots, "f": "int", "decor": "desktop",
            "unit": f"about {max(1, round(shots / 300))} every working day", "chip": "⌘ ⇧ 4",
            "quip": pick(seed + "shots", ["Inspiration or evidence? Both.", "Your desktop needs a holiday."])})

    # final_FINAL
    finals = m.get("finals", 0)
    if finals >= 5:
        extra = m.get("finals_extra", 0)
        add(.5 + min(.3, finals / 80), {"id": "finals", "layout": "word", "frame": "final_FINAL",
            "setup": "Files with **“final”** in the name", "word": "final", "count": finals, "unit": "files",
            "chips": ["final_v2", "final_FINAL"] if extra else [],
            "quip": "Final. Final 2. Final final. Never final." if extra else "Calling them final? Brave."})

    # Fonts
    fonts = m.get("fonts_added", 0)
    if fonts >= 5:
        add(.45, {"id": "fonts", "layout": "hero", "frame": "Font hoarder", "setup": "Fonts you installed this year", "value": fonts,
                  "f": "int", "unit": "new fonts", "chip": "Aa", "quip": pick(seed + "fonts", ["And you’ll still use the same one.", "Font shopping is self-care."])})

    # Figma, through agents
    figma = next((c["calls"] for c in m.get("connectors", []) if c["name"] == "Figma"), 0)
    if figma >= 10:
        add(.5 + min(.3, figma / 500), {"id": "figma", "layout": "hero", "frame": "Design to code",
            "setup": "Times AI pulled designs from **Figma**", "value": figma, "f": "int",
            "unit": "Figma requests from AI", "chip": "frame → code", "quip": "Design to code. No long meeting needed."})

    # Connector counts the agent gathered (numbers only)
    ex = m.get("extras") or {}
    if ex.get("meeting_hours", 0) >= 20 and hours >= 10:
        mh = ex["meeting_hours"]
        quip = "More making than meetings. Rare!" if hours >= mh else "This meeting could have been an email."
        add(.7, {"id": "meetings", "layout": "compare", "frame": "Meetings vs making", "setup": "Meetings **vs** making with AI",
                 "a": {"value": max(mh, hours), "label": "hours making" if hours >= mh else "hours in meetings"},
                 "b": {"value": min(mh, hours), "label": "hours in meetings" if hours >= mh else "hours making"},
                 "ratio": f"{max(mh, hours) / max(1, min(mh, hours)):.1f}×", "quip": quip})
    if ex.get("figma_comments", 0) >= 20:
        fc = ex["figma_comments"]
        add(.6 + min(.3, fc / 1000), {"id": "figmacomments", "layout": "hero", "frame": "Feedback", "setup": "Comments you left in **Figma**",
            "value": fc, "f": "int", "unit": f"on {n(ex['figma_files'])} files" if ex.get("figma_files") else "",
            "chip": "resolved: some", "quip": pick(seed + "fc", ["Feedback is your love language.", "Every comment, a small design review."])})
    if ex.get("tickets_closed", 0) >= 20:
        add(.5, {"id": "tickets", "layout": "hero", "frame": "Done", "setup": "Tickets you moved to **done**", "value": ex["tickets_closed"],
                 "f": "int", "unit": "tickets closed", "chip": "status: done", "quip": "Your board looks so clean now."})

    # Patience
    still = m.get("still", 0)
    if still >= 15:
        add(.45 + min(.3, still / 150), {"id": "still", "layout": "hero", "frame": "Patience",
            "setup": "Times you typed **“still”**", "value": still, "f": "int", "unit": "as in “still not working”",
            "quip": "Patience of a saint. Almost."})

    # The big one
    bp = m.get("big_project")
    if bp and bp["share"] >= 20 and bp["projects"] >= 3:
        add(.6, {"id": "bigone", "layout": "hero", "frame": "The big one", "setup": "One project took this much of your year",
                 "value": bp["share"], "f": "pct", "decor": "meter", "decorData": {"pct": bp["share"]},
                 "unit": "of your prompts", "chip": "name: [secret]", "quip": "We won’t say which one. NDA, you know."})

    # Changelog: the year written as release notes, from when each tool, model, helper agents and skills arrived
    cl = m.get("changelog") or {}
    dated = []     # (month, priority, row): lower priority wins a place when there are too many
    for i, (mon, tool) in enumerate(cl.get("tools") or []):
        dated.append((mon, 0 if i == 0 else 2, {"tag": MONTHS[mon - 1], "kind": "start" if i == 0 else "add",
                                                "verb": "Started with" if i == 0 else "Added", "what": tool}))
    for mon, _old, new in (cl.get("models") or [])[-2:]:
        dated.append((mon, 1, {"tag": MONTHS[mon - 1], "kind": "switch", "verb": "Switched to", "what": new}))
    if cl.get("subagents_from"):
        dated.append((cl["subagents_from"], 3, {"tag": MONTHS[cl["subagents_from"] - 1], "kind": "hire", "verb": "Hired", "what": "helper agents"}))
    if cl.get("skills_from"):
        dated.append((cl["skills_from"], 3, {"tag": MONTHS[cl["skills_from"] - 1], "kind": "build", "verb": "Built", "what": "your first skill"}))
    if months and len(dated) >= 2:
        peak_m = max(months, key=lambda k: bm[k])
        dated.append((peak_m, 4, {"tag": MONTHS[peak_m - 1], "kind": "peak", "verb": "Peak:", "what": f"{n(bm[peak_m])} prompts"}))
    keep = sorted(sorted(dated, key=lambda d: (d[1], d[0]))[:4], key=lambda d: (d[0], d[1]))
    if len(keep) >= 3:
        rows = [d[2] for d in keep]
        sp_n, still_n = m.get("spacing_prompts", 0), m.get("still", 0)
        if sp_n >= 15:
            rows.append({"tag": "Patch", "kind": "fix", "verb": "Fixed", "what": f"{n(sp_n)} spacing issues"})
        elif still_n >= 15:
            rows.append({"tag": "Bug", "kind": "known", "verb": "Known issue:", "what": "“still not working”"})
        add(1.2 if len(keep) >= 4 else .9, {"id": "changelog", "layout": "log", "frame": "Changelog",
            "setup": f"Your {m['year']}, as **release notes**", "log": rows,
            "quip": pick(seed + "log", ["No breaking changes. Mostly.", "Version " + str(m["year"] + 1) + ": coming soon.",
                                        "Release notes longer than the release."])})

    # Then → now: two versions of you, side by side
    tn = m.get("then_now")
    if tn and (tn["now"]["prompts"] >= 2 * max(1, tn["then"]["prompts"]) or (tn["then"].get("main") and tn["then"].get("main") != tn["now"].get("main"))):
        a, b = tn["then"], tn["now"]

        def times(x, y):
            return f"{y / x:.1f}×" if x and y > x and y / x < 100 else ""

        rows = []
        shifted = a.get("main") and b.get("main") and a["main"] != b["main"]
        if shifted:
            rows.append({"label": "Main AI tool", "then": a["main"], "now": b["main"]})
        rows.append({"label": "Prompts a month", "then": n(a["prompts"]), "now": n(b["prompts"]), "x": times(a["prompts"], b["prompts"])})
        if b["subagents"] > a["subagents"]:
            rows.append({"label": "Helper agents a month", "then": n(a["subagents"]), "now": n(b["subagents"]), "x": times(a["subagents"], b["subagents"])})
        if b["images"] > a["images"]:
            rows.append({"label": "Screenshots a month", "then": n(a["images"]), "now": n(b["images"]), "x": times(a["images"], b["images"])})
        if b["tools"] != a["tools"]:
            rows.append({"label": "AI tools in use", "then": str(a["tools"]), "now": str(b["tools"])})
        add(1.1 if shifted or b["prompts"] >= 3 * max(1, a["prompts"]) else .65, {
            "id": "diff", "layout": "versions", "frame": "Then → now", "setup": "How you worked, **then vs now**",
            "range": {"then": MONTHS[a["month"] - 1], "now": MONTHS[b["month"] - 1]}, "rows": rows[:3],
            "quip": pick(seed + "diff", ["Same designer. Big upgrade.", "Version 1 vs version 2. Big jump."])})

    # ── choose: the strongest cards of each group, shown in a fixed story order ──
    regular = choose(cards, MAX_STORY_CARDS)
    # one discovery takes a slot, as long as it doesn't repeat a card already picked
    found = discover.pick(m.get("discoveries") or [], [c["id"] for c in regular], hide=hide)[:MAX_FOUND]
    found_cards = [c for c in (discover.card(f, seed) for f in found) if c]
    if found_cards:
        regular = choose(cards, MAX_STORY_CARDS - len(found_cards))
    chosen = sorted(regular, key=lambda c: ORDER.index(c["id"]) if c["id"] in ORDER else len(ORDER)) + found_cards

    # easter egg: a number designers and developers know gets its own joke
    for c in chosen:
        q = special_quip(card_number(c), m["year"])
        if q:
            c["quip"], c["special"] = q, True
    # a sourced comparison wins over the joke: it's the more interesting fact (skills only, not rule files, count as tools)
    for c in chosen:
        if c["id"] in COMPARE and (c["id"] != "toolmaker" or m.get("skills_built", 0) >= 2):
            c["quip"], c["source"] = COMPARE[c["id"]]["quip"], COMPARE[c["id"]]["source"]
            c.pop("special", None)

    persona_key, scores, traits = choose_persona(m)
    secret = secret_persona(m, persona_raw(m))
    persona = SECRET[secret] if secret else PERSONAS[persona_key]
    badge_list = badges(m, SECRET[secret]["base"] if secret else persona_key)
    if secret:
        persona_key = secret
    win = window_label(m)
    first = dt.date.fromisoformat(m["first_day"]) if m.get("first_day") else None
    prompts = m.get("prompts", 0)
    if prompts >= 20:
        cover_line = f"{name}, you sent **{n(prompts)} prompts** this year."
        kicker_n = f"Reading {n(prompts)} prompts…"
    elif m.get("commits"):
        cover_line = f"{name}, you made **{n(m['commits'])} commits** this year."
        kicker_n = f"Reading {n(m['commits'])} commits…"
    else:
        cover_line = f"{name}’s year in design."
        kicker_n = "Reading your year…"

    deck_cards = [{"id": "cover", "layout": "cover", "frame": "Cover", "kicker": f"A year in design · {win}", "edition": f"v{m['year']}",
                   "line": cover_line}]
    deck_cards += chosen
    deck_cards += [{"id": "tease", "layout": "tease", "frame": "Persona", "kicker": kicker_n, "line": f"Your {m['year']} design persona is…"},
                   {"id": "persona", "layout": "persona", "frame": "Persona", "word": persona["word"], "line": persona["line"],
                    "badges": badge_list, "secret": bool(secret), "key": persona_key},
                   {"id": "summary", "layout": "summary", "frame": "Summary"}]

    # summary: two fixed stats, two strongest extras
    stat_pool = []
    if prompts:
        stat_pool.append((9, {"value": prompts, "f": "int", "label": "prompts to AI"}))
    if hours:
        stat_pool.append((8, {"value": hours, "f": "int", "label": "hours with AI"}))
    for key, label, weight in [("commits", "commits shipped", 1 / 150), ("images", "screenshots shown", 1 / 150),
                               ("subagents", "helper agents", 1 / 40), ("screenshots", "screenshots taken", 1 / 400),
                               ("words_typed", "words typed", 1 / 10000), ("streak", "day streak", 1 / 5), ("finals", "files named final", 1 / 8),
                               ("fonts_added", "new fonts", 1 / 4), ("active_days", "active days", 1 / 40)]:
        if m.get(key):
            stat_pool.append((min(7, m[key] * weight), {"value": m[key], "f": "int", "label": label}))
    glow = next((c for c in chosen if c["id"] == "glowup"), None)
    if glow:
        stat_pool.append((6.5, {"value": glow["value"], "f": "x", "label": f"growth since {glow['pair'][0]['l']}"}))
    stats = [s for _, s in sorted(stat_pool, key=lambda x: -x[0])[:4]]
    stats_more = [s for _, s in sorted(stat_pool, key=lambda x: -x[0])[:6]]   # the simple summary board can show six
    words_list = [t["name"] for t in m.get("topics", [])][:5] or [w["word"] for w in m.get("top_words", [])][:5]
    agents_list = [t["name"] for t in tools][:5] if len(tools) >= 2 else [x["name"] for x in m.get("models", [])][:5]
    lists = []
    if words_list:
        lists.append({"title": "Top design topics" if m.get("topics") else "Top words", "items": words_list})
    if agents_list:
        lists.append({"title": "Top agents" if len(tools) >= 2 else "Top models", "items": agents_list})

    # the post: a line in the persona's voice, then the funniest card as a dare
    by_id = {c["id"]: c for c in chosen}
    said = next((b for b in (brag(by_id[k], m) for k in BRAG_ORDER if k in by_id) if b), None)
    if not said and prompts:
        said = (f"I sent AI {n(prompts)} prompts this year.", prompts)
    elif not said and m.get("commits"):
        said = (f"I made {n(m['commits'])} commits this year. As a designer.", m["commits"])
    said_id = next((k for k in BRAG_ORDER if k in by_id and brag(by_id[k], m)), None)
    if said and said_id in COMPARE and by_id[said_id].get("source"):
        said = (said[0] + " " + COMPARE[said_id]["post"], said[1])
    share = {"opener": persona["post"].format(year=m["year"]), "brag": said[0] if said else "",
             "brag_short": said[0].split(". ")[0].rstrip(".") + "." if said else "", "beat": said[1] if said else None}

    # end credits and deleted scenes (the player shows them after the summary; never in the video or the images)
    chosen_ids = {c["id"] for c in chosen}
    cut = []
    for _, c in sorted(cards, key=lambda sc: -sc[0]):
        scene = deleted_scene(c) if c["id"] not in chosen_ids else None
        if scene:
            cut.append(scene)
        if len(cut) == 3:
            break
    starring = [t["name"] for t in tools][:3] or [x["name"] for x in m.get("models", [])][:3]
    starring += [c["name"] for c in m.get("connectors", []) if c.get("calls", 0) >= 10 and c["name"] not in starring][:1]
    credits = {"name": name, "year": m["year"], "starring": starring, "deleted": cut}

    return {
        "version": 1,
        "share": share,
        "credits": credits,
        "meta": {"name": name, "year": m["year"], "edition": f"v{m['year']}", "window": win, "persona": persona_key, "secret": bool(secret),
                 "palette": {"accent": persona["accent"], "ink": "#0A0A0B"}, "agent": agent_label or (tools[0]["name"] if tools else ""),
                 "credit": "Made locally with /version-history", "scores": scores},
        "cards": deck_cards,
        "summary": {"name": name, "window": win, "persona": {"word": persona["word"], "line": visible(persona["line"])}, "stats": stats, "stats_more": stats_more,
                    "lists": [dict(l, items=l["items"][:3]) for l in lists], "badges": badge_list},
    }
