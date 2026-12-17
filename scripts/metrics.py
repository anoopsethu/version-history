"""Turn collected sessions, git history and file signals into the year's numbers.

Output is counts and well-known product names only: no prompt text, no paths, no project
or repo names. Words are counted only from a fixed list of design and feedback words.
"""
from __future__ import annotations

import collections
import datetime as dt
import re

# ── word lists ────────────────────────────────────────────────────────────────
PLEASE = re.compile(r"\b(please|pls|plz)\b")
THANKS = re.compile(r"\b(thank you|thanks|thank u|thx|ty|cheers|appreciate it)\b")
JUST = re.compile(r"\bjust\b")
SPACING = re.compile(r"\b(spacing|padding|margins?|align(ed|ment|ing)?|misaligned|whitespace|white space|breathing room|kerning|line[- ]height|letter[- ]spacing|\d+ ?px)\b")
PUSHBACK_START = re.compile(r"^\s*(no|nope|nah|wrong|not quite|that'?s not|thats not|revert|undo|stop|wait|hmm+,? no)\b")
PUSHBACK_ANY = re.compile(r"\b(revert( that| this| it)?|undo (that|this|it)|roll ?back|that'?s wrong|not what i (asked|meant|wanted)|start over|go back to (the )?(previous|old|last))\b")
STILL = re.compile(r"\bstill (not|broken|wrong|the same|doesn'?t|isn'?t|happening|there|failing)\b")
VIBES = re.compile(r"\b(pop|premium|polish(ed)?|sleek|cleaner|crisp|delight(ful)?|elegant|vibe|magic(al)?|chef'?s kiss|slick)\b")
AGREE = re.compile(r"^\s*(yes|yep|yeah|yup|y|ok|okay|k|sure|go ahead|go for it|do it|proceed|continue|go|lgtm|looks good|sounds good|perfect|great|ship it|approved|yes please|yes go ahead|ok go ahead|ok do it)[\s.!]*$")
CODE_FENCE = re.compile(r"```[\s\S]*?```")

# What a prompt was about. One prompt can touch several topics; each counts once per prompt.
TOPICS = [
    ("spacing", "Spacing", SPACING),
    ("layout", "Layout", re.compile(r"\b(layouts?|grids?|columns?|full[- ]width|sidebar|header|footer|hero section|above the fold|bento|"
                                    r"side by side|two[- ]column|stack(ed)? (vertically|horizontally))\b")),
    ("type", "Typography", re.compile(r"\b(fonts?|typography|typeface|font[- ]?(size|weight)|letter[- ]spacing|line[- ]height|kerning|"
                                      r"serif|sans|headings?|italic|uppercase|lowercase|text size)\b")),
    ("colour", "Colour", re.compile(r"\b(colou?rs?|palette|gradients?|hex|tints?|shades?|hues?|saturat\w+|contrast|"
                                    r"brighter|darker|lighter)\b|#[0-9a-f]{6}\b")),
    ("motion", "Motion", re.compile(r"\b(animat\w*|motion|transitions?|easing|ease[- ]?(in|out)|springy?|bounc\w*|fade[sd]?|"
                                    r"keyframes?|micro[- ]?interactions?|parallax|lottie|rive|gsap|framer motion|physics|wobbl\w*|"
                                    r"jiggl\w*|stagger(ed)?|\d+ ?ms)\b")),
    ("icons", "Icons", re.compile(r"\b(icons?|illustrations?|imagery|logos?|emojis?|stickers?|avatars?|3d (objects?|icons?|renders?))\b")),
    ("copy", "Copy", re.compile(r"\b((the|this|that|ux|button|cta|hero|landing|marketing|page) copy|wording|microcopy|rephrase|reword\w*|"
                                r"headlines?|tagline|tone of voice|ux writing|copywriting)\b")),
    ("system", "Components", re.compile(r"\b(design system|tokens?|components?|variants?|storybook|primitives|design library)\b")),
    ("corners", "Corners & shadows", re.compile(r"\b(radius|rounded|corners?|shadows?|elevation|blur|glass\w*|borders?)\b")),
    ("states", "States", re.compile(r"\b(empty states?|error states?|loading states?|skeletons?|disabled states?|hover states?|"
                                    r"focus states?|edge cases?|success states?)\b")),
    ("a11y", "Accessibility", re.compile(r"\b(accessib\w+|a11y|aria|screen ?readers?|wcag|alt text|keyboard nav\w*|"
                                         r"(tap|touch) targets?)\b")),
    ("responsive", "Responsive", re.compile(r"\b(responsive|breakpoints?|small screens?|viewport|(on|for) (mobile|tablet|desktop)|"
                                            r"(mobile|tablet|desktop) (view|version|layout|screen|width)s?)\b")),
    ("dark", "Dark mode", re.compile(r"\b(dark ?mode|light ?mode|dark theme)\b")),
]
TOPIC_NAME = {k: name for k, name, _ in TOPICS}
SYSTEM_STRICT = re.compile(r"\b(design system|design tokens?|tokens?|variants?|storybook|component library|design library|figma variables?)\b")
PX = re.compile(r"\b(\d{1,3}) ?px\b")
POP = re.compile(r"\bmake (it|this|that|them|these|things|everything) pop\b|\b(more pop|poppy|pop more)\b")
# Habit words: the small words people lean on when they ask for things. The word card shows a person's most-used one.
# Plain connectors everyone types ("also", "now", "instead") are left out: true for everyone, so they say nothing.
# So is "kind of", which is mostly "what kind of chart", not a hedge.
# "a little" and "a bit" are one habit (asking for a nudge), shown in the form the person used more.
HABITS = [(k, re.compile(rx)) for k, rx in [
    ("just", r"\bjust\b"), ("a little", r"\ba little\b"), ("a bit", r"\ba (tiny )?bit\b"), ("slightly", r"\bslightly\b"),
    ("very", r"\bvery\b"), ("actually", r"\bactually\b"), ("basically", r"\bbasically\b"), ("maybe", r"\bmaybe\b"),
    ("really", r"\breally\b"), ("exactly", r"\bexactly\b"), ("properly", r"\bproperly\b"), ("literally", r"\bliterally\b"),
    ("honestly", r"\bhonestly\b"), ("super", r"\bsuper\b"), ("again", r"\bagain\b"),
]]
HABIT_PAIR = ("a little", "a bit")


def top_habit(counts, prompts):
    """The habit word a person used most, the runner-up, and the share of prompts behind it."""
    merged = {k: counts.get(k, 0) for k, _ in HABITS if k not in HABIT_PAIR}
    little, bit = (counts.get(k, 0) for k in HABIT_PAIR)
    pair = "a little" if little >= bit else "a bit"
    merged[pair] = little + bit
    ranked = sorted(((v, k) for k, v in merged.items() if v), reverse=True)
    if not ranked:
        return None
    (n, word), nxt = ranked[0], (ranked[1] if len(ranked) > 1 else (0, None))
    other = "a bit" if word == "a little" else "a little" if word == "a bit" else None
    return {"word": word, "n": n, "next": nxt[1], "next_n": nxt[0], "prompts": prompts,
            "also": other if other and counts.get(other, 0) >= .1 * n else None}


# Telling a spoken prompt from a typed one, roughly: dictation leaves fillers and tidy sentences, typing leaves shortcuts.
FILLER = re.compile(r"\b(um+|uh+|erm+|you know|i mean)\b")
LOWER_I = re.compile(r"(?:^|\s)i(?:'m|'ve|'ll|'d)?(?=[\s,.!?]|$)")
SHORTCUTS = re.compile(r"\b(dont|cant|wont|im|thats|doesnt|isnt|ive|youre|whats|didnt|wasnt|theres|shouldnt|couldnt|u|ur|pls|plz|thx)\b")
SENTENCE_END = re.compile(r"[.!?](\s|$)")


def sounds_spoken(raw: str, low: str, n: int) -> bool:
    """A guess that a prompt was dictated, not typed."""
    if n < 6 or SHORTCUTS.search(low) or LOWER_I.search(raw):
        return False
    if FILLER.search(low):
        return True
    text = raw.strip()
    return n >= 30 and text[:1].isupper() and len(SENTENCE_END.findall(text)) >= 2

DESIGN_WORDS = """
just spacing padding margin align alignment cleaner clean pop polish polished premium tighten tight bigger smaller bold
subtle minimal consistent hierarchy contrast color colour font fonts typography icon icons button buttons layout grid
responsive mobile dark gradient shadow shadows rounded radius animation animations motion smooth hover whitespace density
compact accessible accessibility copy microcopy flow onboarding prototype wireframe mockup component components tokens
variant variants screen screens delightful elegant sleek crisp sharp simplify simpler declutter centered wider narrower
larger lighter darker softer brand logo illustration visual readable legible balance rhythm feel vibe beautiful ugly weird
modal card cards spacing nav navigation header footer sidebar dropdown toggle chart charts dashboard empty state states
tooltip transition transitions border borders opacity blur glass contrast emoji illustration hero landing pixel pixels
""".split()
DESIGN_SET = set(DESIGN_WORDS)
WORD = re.compile(r"[a-z][a-z']+")

COMMIT_WORDS = ["fix", "add", "update", "refactor", "remove", "polish", "tweak", "improve", "wip", "final", "revert", "cleanup",
                "style", "design", "copy", "feat", "chore", "docs", "test", "spacing", "ui", "ux"]

PRODUCTS = [  # connector server or tool name pattern → product name shown on cards
    (r"figma|get_design_context|get_variable_defs|use_figma|get_metadata|get_screenshot|code_connect", "Figma"),
    (r"slack", "Slack"), (r"linear", "Linear"), (r"notion", "Notion"), (r"jira|atlassian|confluence", "Jira"),
    (r"asana", "Asana"), (r"github", "GitHub"), (r"gmail", "Gmail"), (r"calendar", "Calendar"), (r"drive|google_docs|gdrive", "Google Drive"),
    (r"mobbin", "Mobbin"), (r"intercom", "Intercom"), (r"miro", "Miro"), (r"framer", "Framer"), (r"webflow", "Webflow"),
    (r"chrome", "Chrome"), (r"playwright|browser", "Browser"), (r"supabase", "Supabase"), (r"vercel", "Vercel"),
]
APP_TOOLS = re.compile(r"^(ccd_|computer-use|terminal|visualize|claude-artifacts|Claude_Browser|scheduled-tasks|mcp-registry)", re.I)

AGENT_FILES = re.compile(r"(^|/)(CLAUDE\.md|AGENTS\.md|\.cursorrules|copilot-instructions\.md|GEMINI\.md)$")
SKILL_FILE = re.compile(r"(^|/)skills/([^/]+)/SKILL\.md$")


def friendly_model(model: str) -> str:
    m = (model or "").lower()
    for pat, name in [("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku"), ("fable", "Fable"), ("gpt-5", "GPT-5"),
                      ("gpt-4", "GPT-4"), ("o3", "o3"), ("o4", "o4"), ("gemini", "Gemini"), ("grok", "Grok"), ("codex", "Codex")]:
        if pat in m:
            ver = re.search(r"(\d+)[.-](\d+)", m)
            return f"{name} {ver.group(1)}.{ver.group(2)}" if ver and name in ("Opus", "Sonnet", "Haiku", "Fable") else name
    return ""


def friendly_connector(key: str) -> str:
    server, _, tool = key.partition("::")
    if APP_TOOLS.search(server):
        return ""
    probe = f"{server} {tool}".lower()
    for pat, name in PRODUCTS:
        if re.search(pat, probe):
            return name
    return "Other"


# ── time helpers ──────────────────────────────────────────────────────────────
def engaged_intervals(session, follow=1800, gap=600):
    """Time spans the person was engaged: records within 30 min after one of their prompts, gaps up to 10 min."""
    prompts = sorted(p.when for p in session.prompts if p.when)
    if not prompts:
        return []
    out, j = [], 0
    times = session.times
    for a, b in zip(times, times[1:]):
        while j + 1 < len(prompts) and prompts[j + 1] <= a:
            j += 1
        if prompts[j] <= a and (a - prompts[j]).total_seconds() <= follow and 0 < (b - a).total_seconds() <= gap:
            out.append((a, b))
    for p in prompts:                       # every prompt is at least a minute of attention
        out.append((p - dt.timedelta(seconds=60), p))
    return out


def merge(intervals, join=600):
    out = []
    for a, b in sorted(intervals):
        if out and (a - out[-1][1]).total_seconds() <= join:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def longest_streak(days):
    best = cur = 0
    prev = None
    for d in sorted(days):
        cur = cur + 1 if prev and (d - prev).days == 1 else 1
        best = max(best, cur)
        prev = d
    return best


# ── main ──────────────────────────────────────────────────────────────────────
def compute(year, sessions, tallies, git=None, files=None, extras=None, voice=None):
    m = {"year": year}
    prompts = [(s, p) for s in sessions for p in s.prompts]
    texts = [(p.text or "").lower() for _, p in prompts]

    # volume
    by_month = collections.Counter()
    by_day = collections.Counter()
    by_hour = collections.Counter()
    by_weekday = collections.Counter()
    tool_prompts = collections.Counter()
    model_sessions = collections.Counter()
    for s, p in prompts:
        tool_prompts[s.tool] += 1
        if p.when:
            by_month[p.when.month] += 1
            by_day[p.when.date()] += 1
            by_hour[p.when.hour] += 1
            by_weekday[p.when.strftime("%A")] += 1
    for s in sessions:
        if s.model:
            model_sessions[friendly_model(s.model) or "Other"] += 1
    tally_minutes = 0.0
    for t in tallies:
        tool_prompts[t.tool] += t.prompts
        tally_minutes += t.minutes
        if t.model:
            model_sessions[friendly_model(t.model) or "Other"] += 1
        days = t.prompt_days or {t.date.isoformat(): t.prompts}
        for day, n in days.items():
            try:
                d = dt.date.fromisoformat(day)
            except ValueError:
                continue
            if d.year == year:
                by_day[d] += n
                by_month[d.month] += n
    total_prompts = sum(tool_prompts.values())
    m["prompts"] = total_prompts
    m["prompts_text"] = len(prompts)          # prompts whose words were counted
    m["sessions"] = len(sessions) + len(tallies)
    m["by_month"] = {k: by_month.get(k, 0) for k in range(1, 13)}
    # a tool whose words can't be read (Antigravity) still adds the days it was used, never prompts
    quiet_days = {t.date() for s in sessions if not s.prompts for t in s.times if t and t.year == year}
    active_days = sorted({d for d, n in by_day.items() if n} | quiet_days)
    m["active_days"] = len(active_days)
    m["first_day"] = min(active_days).isoformat() if active_days else None
    m["last_day"] = max(active_days).isoformat() if active_days else None
    m["streak"] = longest_streak(active_days)
    if by_day:
        d, n = max(by_day.items(), key=lambda kv: kv[1])
        m["busiest_day"] = {"date": d.isoformat(), "prompts": n, "weekday": d.strftime("%A")}
    m["by_hour"] = [by_hour.get(h, 0) for h in range(24)]
    m["peak_hour"] = max(range(24), key=lambda h: by_hour.get(h, 0)) if by_hour else None
    m["peak_weekday"] = by_weekday.most_common(1)[0][0] if by_weekday else None
    m["late_prompts"] = sum(by_hour.get(h, 0) for h in range(0, 5))
    m["weekend_prompts"] = by_weekday.get("Saturday", 0) + by_weekday.get("Sunday", 0)
    m["tools"] = [{"name": k, "prompts": v} for k, v in tool_prompts.most_common() if v]
    m["tools_seen"] = sorted({s.tool for s in sessions} | {t.tool for t in tallies})   # includes timing-only tools
    m["models"] = [{"name": k, "sessions": v} for k, v in model_sessions.most_common() if k != "Other"]

    # time
    blocks = merge([iv for s in sessions for iv in engaged_intervals(s)])
    live_minutes = sum((b - a).total_seconds() for a, b in blocks) / 60
    m["hours"] = round((live_minutes + tally_minutes) / 60)
    if blocks:
        a, b = max(blocks, key=lambda x: x[1] - x[0])
        m["longest_stretch_min"] = round((b - a).total_seconds() / 60)
        m["longest_stretch_weekday"] = a.strftime("%A")

    # words (counted from the fixed lists only)
    words_typed = 0
    design = collections.Counter()
    topics = collections.Counter()
    px = collections.Counter()
    habits = collections.Counter()
    c = collections.Counter()
    for raw, (s, p) in zip(texts, prompts):
        body = CODE_FENCE.sub(" ", raw)
        n = len(body.split())
        c["images"] += p.images
        c["prompts_with_images"] += 1 if p.images else 0
        if n > 400:              # a paste, not something typed: its words aren't counted
            c["pasted"] += 1
            continue
        words_typed += n
        c["please"] += len(PLEASE.findall(body))
        c["thanks"] += len(THANKS.findall(body))
        c["just"] += len(JUST.findall(body))
        c["habit_prompts"] += 1
        for k, rx in HABITS:
            habits[k] += len(rx.findall(body))
        c["spacing_prompts"] += 1 if SPACING.search(body) else 0
        c["pushbacks"] += 1 if (PUSHBACK_START.search(body) or PUSHBACK_ANY.search(body)) else 0
        c["still"] += 1 if STILL.search(body) else 0
        c["vibes"] += 1 if VIBES.search(body) else 0
        c["agree"] += 1 if AGREE.match(body) else 0
        c["pop"] += 1 if POP.search(body) else 0
        c["system_strict"] += 1 if SYSTEM_STRICT.search(body) else 0
        if n >= 3:
            c["judged"] += 1
            c["spoken_like"] += 1 if sounds_spoken(CODE_FENCE.sub(" ", p.text or ""), body, n) else 0
        for key, _, rx in TOPICS:
            if rx.search(body):
                topics[key] += 1
        for v in PX.findall(body):
            px[int(v)] += 1
        for w in WORD.findall(body):
            if w in DESIGN_SET:
                design[w] += 1
    for t in tallies:                      # our own ledger carries these counts forward
        for k in ("please", "thanks", "just", "spacing_prompts", "pushbacks", "still", "vibes", "agree", "images", "pop"):
            c[k] += int(t.counts.get(k, 0) or 0)
        for key in TOPIC_NAME:
            topics[key] += int(t.counts.get("t_" + key, 0) or 0)
        words_typed += int(t.counts.get("words", 0) or 0)
        if t.counts.get("habits"):         # older tallies counted only "just": leave them out of the habit race
            c["habit_prompts"] += int(t.counts.get("habit_prompts", 0) or 0)
            for k, _ in HABITS:
                habits[k] += int(t.counts.get("h_" + k, 0) or 0)
    m.update({k: c[k] for k in ("please", "thanks", "just", "spacing_prompts", "pushbacks", "still", "vibes", "agree", "images", "prompts_with_images", "pop")})
    m["habit"] = top_habit(habits, c["habit_prompts"])
    m["words_typed"] = words_typed
    m["top_words"] = [{"word": w, "n": n} for w, n in design.most_common(8)]

    # design topics, in the person's own words
    judged = max(1, m["prompts_text"] + sum(t.prompts for t in tallies if t.counts))
    m["topics"] = [{"key": k, "name": TOPIC_NAME[k], "prompts": v, "share": round(100 * v / judged, 1)}
                   for k, v in topics.most_common() if v]
    m["motion_prompts"] = topics.get("motion", 0)
    m["system_prompts"] = c["system_strict"]          # design-system talk: tokens, variants, libraries
    if sum(px.values()) >= 10:
        small = {k: v for k, v in px.items() if 1 <= k <= 128}
        fav = max(small, key=lambda k: (small[k], -k)) if small else None
        m["px"] = {"mentions": sum(px.values()), "total": sum(k * v for k, v in px.items()),
                   "favourite": fav, "favourite_n": small.get(fav, 0)}
    # typed or spoken: an app's dictation history when there is one, else a guess from how prompts read
    if c["judged"] >= 50:
        m["voice_guess"] = round(100 * c["spoken_like"] / c["judged"])
    if voice and voice.words >= 500:
        m["spoken_words"] = voice.words
        m["spoken_share"] = min(100, round(100 * voice.words / max(1, words_typed)))
        m["voice_source"] = voice.source

    # building
    skills_built = {SKILL_FILE.search(f).group(2) for s in sessions for f in s.files_written if SKILL_FILE.search(f)}
    agent_files = {f for s in sessions for f in s.files_written if AGENT_FILES.search(f)}
    m["skills_built"] = len(skills_built)
    m["agent_files"] = len(agent_files)
    m["skill_runs"] = sum(n for s in sessions for n in s.skills_run.values())
    m["subagents"] = sum(s.subagents for s in sessions)
    m["peak_parallel"] = max([s.__dict__.get("peak_parallel", 0) for s in sessions] or [0])
    m["tool_calls"] = sum(s.tool_calls for s in sessions)
    m["files_touched"] = len({f for s in sessions for f in s.files_written})
    m["prs"] = len(set().union(*[s.__dict__.get("prs") or set() for s in sessions]))
    conn = collections.Counter()
    for s in sessions:
        for key, n in s.connectors.items():
            name = friendly_connector(key)
            if name and name != "Other":
                conn[name] += n
    m["connectors"] = [{"name": k, "calls": v} for k, v in conn.most_common()]

    # the biggest project, by share of prompts (never named)
    proj = collections.Counter()
    proj_days = collections.defaultdict(set)
    for s, p in prompts:
        key = (s.project or "").rstrip("/").split("/.claude/worktrees/")[0]
        if key:
            proj[key] += 1
            if p.when:
                proj_days[key].add(p.when.date())
    if proj and len(prompts) >= 50:
        key, n = proj.most_common(1)[0]
        days = sorted(proj_days[key])
        m["big_project"] = {"share": round(100 * n / len(prompts)), "prompts": n,
                            "span_days": (days[-1] - days[0]).days + 1 if days else 0, "projects": len(proj)}

    # then → now: first and last month with real use
    months = [k for k in range(1, 13) if m["by_month"][k] >= 15]
    today = dt.date.today()
    if months and months[-1] == today.month and today.year == year and today.day < 20 and len(months) >= 3:
        months = months[:-1]                     # this month isn't finished yet
    if len(months) >= 2:
        a, b = months[0], months[-1]
        def month_stats(mon):
            ss = [s for s in sessions if s.start and s.start.month == mon]
            ts = [t for t in tallies if t.date.month == mon]
            tools = {s.tool for s in ss} | {t.tool for t in ts}
            per_tool = collections.Counter(s.tool for s, p in prompts if p.when and p.when.month == mon)
            for t in ts:
                per_tool[t.tool] += t.prompts
            return {"month": mon, "prompts": m["by_month"][mon], "tools": len(tools),
                    "main": per_tool.most_common(1)[0][0] if per_tool else "",
                    "images": sum(p.images for s in ss for p in s.prompts),
                    "subagents": sum(s.subagents for s in ss)}
        m["then_now"] = {"then": month_stats(a), "now": month_stats(b), "complete": bool(sessions)}

    # changelog: the month each AI tool, main model, helper agents and the first skill arrived (months and product names only)
    first_tool = {}
    for tool, when in [(s.tool, s.start) for s in sessions if s.start] + [(t.tool, t.date) for t in tallies]:
        if when.year == year and tool and (tool not in first_tool or when.month < first_tool[tool]):
            first_tool[tool] = when.month
    per_model = collections.defaultdict(collections.Counter)
    for s in sessions:
        name = friendly_model(s.model) if s.start and s.model and s.start.year == year else ""
        if name:
            per_model[s.start.month][name] += max(1, len(s.prompts))
    mains = [(k, per_model[k].most_common(1)[0][0]) for k in sorted(per_model) if sum(per_model[k].values()) >= 20]
    switches = [[b, x, y] for (_, x), (b, y) in zip(mains, mains[1:]) if x != y]
    sub_months = [s.start.month for s in sessions if s.start and s.start.year == year and s.subagents]
    skill_months = [s.start.month for s in sessions if s.start and s.start.year == year and any(SKILL_FILE.search(f) for f in s.files_written)]
    m["changelog"] = {"tools": sorted([[mon, tool] for tool, mon in first_tool.items()]), "models": switches,
                      "subagents_from": min(sub_months) if sub_months else None, "skills_from": min(skill_months) if skill_months else None}

    # git
    if git and git.commits:
        commits = git.commits
        m["commits"] = len(commits)
        m["repos"] = len(git.repos)
        m["lines_added"] = sum(x[2] for x in commits)
        m["lines_deleted"] = sum(x[3] for x in commits)
        cm = collections.Counter(x[0].month for x in commits)
        m["commits_by_month"] = [cm.get(k, 0) for k in range(1, 13)]
        ch = collections.Counter(x[0].hour for x in commits)
        m["commit_peak_hour"] = ch.most_common(1)[0][0]
        words = collections.Counter()
        for _, subject, _, _ in commits:
            low = subject.lower()
            for w in COMMIT_WORDS:
                if re.search(rf"\b{w}\b", low):
                    words[w] += 1
        m["commit_words"] = dict(words)
        m["first_commit"] = min(x[0] for x in commits).date().isoformat()
        if git.colors:
            hexcode, n = git.colors.most_common(1)[0]
            m["color"] = {"hex": "#" + hexcode, "uses": n, "palette": ["#" + h for h, _ in git.colors.most_common(6)]}
        fonts = getattr(git, "fonts", None)
        if fonts:
            name, n = fonts.most_common(1)[0]
            if n >= 3:
                m["font"] = {"name": name, "uses": n}

    # files
    if files:
        m["screenshots"] = files.screenshots
        m["fonts_added"] = files.fonts_added
        m["finals"] = files.finals
        m["finals_extra"] = files.finals_extra

    # connector-only extras the agent gathered (counts only)
    if extras:
        m["extras"] = clean_extras(extras)
        m["prs"] = max(m.get("prs", 0), m["extras"].get("pull_requests", 0))
    return m


EXTRA_KEYS = {"figma_comments", "figma_files", "meeting_hours", "tickets_closed", "slack_messages", "pull_requests"}


def clean_extras(extras: dict) -> dict:
    """Connector counts: only the known keys, only non-negative numbers. Anything else is dropped."""
    out = {}
    for k, v in (extras or {}).items():
        if k in EXTRA_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 10_000_000:
            out[k] = int(round(v))
    return out


def ledger_records(sessions):
    """Per-session counts to keep for next year (no text, no paths)."""
    out = []
    for s in sessions:
        if not s.start or not s.prompts:        # timing-only sessions (Antigravity) keep their own history
            continue
        days = collections.Counter(p.when.date().isoformat() for p in s.prompts if p.when)
        counts = collections.Counter()
        for p in s.prompts:
            body = CODE_FENCE.sub(" ", (p.text or "").lower())
            n = len(body.split())
            counts["images"] += p.images
            if n > 400:
                continue
            counts["words"] += n
            counts["please"] += len(PLEASE.findall(body)); counts["thanks"] += len(THANKS.findall(body))
            counts["just"] += len(JUST.findall(body))
            counts["habits"] = 1; counts["habit_prompts"] += 1
            for k, rx in HABITS:
                if f := len(rx.findall(body)):
                    counts["h_" + k] += f
            counts["spacing_prompts"] += 1 if SPACING.search(body) else 0
            counts["pushbacks"] += 1 if (PUSHBACK_START.search(body) or PUSHBACK_ANY.search(body)) else 0
            counts["agree"] += 1 if AGREE.match(body) else 0
            counts["pop"] += 1 if POP.search(body) else 0
            for key, _, rx in TOPICS:
                if rx.search(body):
                    counts["t_" + key] += 1
        blocks = merge(engaged_intervals(s))
        out.append({"tool": s.tool, "id": s.id, "date": s.start.date().isoformat(), "prompts": len(s.prompts),
                    "minutes": round(sum((b - a).total_seconds() for a, b in blocks) / 60, 1),
                    "model": s.model, "prompt_days": dict(days), "counts": dict(counts), "subagents": s.subagents})
    return out
