"""Discoveries: data points nobody built a card for, found and ranked by how unusual they are.

Each detector looks for one kind of pattern in the person's year and, when it finds one, returns a
finding: a few safe facts (numbers, weekdays, months, times, and words from fixed lists) plus a
surprise score. Scores run from 0 (ordinary) to about 1.5 (remarkable); anything under 0.5 is never
shown. The deck takes the top one or two that don't repeat a card it already picked, and shows them
as extra cards in the same design.

Code computes every number. No detector returns free text from the data: replies, emoji, file
types and models only reach a card when they're on a fixed list. The name guard and the copy
budget check the result like every other card.
"""
from __future__ import annotations

import collections
import datetime as dt
import hashlib
import re

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
SHOW_AT, MAX_FOUND = 0.5, 1

CODE_FENCE = re.compile(r"```[\s\S]*?```")
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF]")
SKIP_EMOJI = set("✓✔✗✘☐☑★☆▶◀▲▼●○■□◆◇♦")
REPLIES = {  # short replies that may appear on a card, and the line each one gets
    "continue": "And it continued. Every time.", "go on": "And on. And on.", "keep going": "And it kept going.",
    "next": "Always the next thing.", "proceed": "Proceed. Always proceed.", "try again": "Never give up. Good.",
    "retry": "Never give up. Good.", "again": "Again and again and again.", "more": "Never enough.",
    "perfect": "When it’s right, it’s right.", "nice": "Short and sweet.", "love it": "The AI is blushing.",
    "wow": "Easily impressed? Or great AI.", "hmm": "Thinking… thinking…", "why": "The big question.",
    "fix it": "Two words. Big task.", "fix this": "Two words. Big task.", "undo": "Ctrl+Z, but polite.",
    "same": "Same again, please.", "done": "Done and done.", "ship it": "Shipped.", "commit": "Committed. Literally.",
    "push": "Pushed. Literally.", "go": "One word. Full trust.", "do it": "No questions asked.", "yes": "Easy to please.", "ok": "Ok. Ok. Ok.",
    "okay": "Okay. Okay. Okay.", "sure": "Very chill.", "lgtm": "Looks good to me. Always.", "looks good": "Approved.",
}
AGREE_WORDS = {"yes", "ok", "okay", "sure", "go", "do it", "go on", "looks good", "lgtm", "proceed", "continue"}
LOVE = re.compile(r"\b(i love (it|this|that)|love (it|this|that)|loving (it|this))\b")
SORRY = re.compile(r"\b(sorry|my bad|apologi[sz]e)\b")
PRAISE = re.compile(r"\b(perfect|amazing|awesome|great (job|work)|nice( one| work)?|beautiful|brilliant|excellent|chef'?s kiss|well done)\b")
EXTENSIONS = {".tsx": "TSX", ".ts": "TypeScript", ".jsx": "JSX", ".js": "JavaScript", ".css": "CSS", ".scss": "SCSS", ".html": "HTML",
              ".md": "Markdown", ".py": "Python", ".swift": "Swift", ".kt": "Kotlin", ".dart": "Dart", ".vue": "Vue", ".svelte": "Svelte",
              ".json": "JSON", ".svg": "SVG", ".astro": "Astro", ".mdx": "MDX", ".yml": "YAML", ".yaml": "YAML", ".go": "Go", ".rs": "Rust"}
SAFE_MODELS = re.compile(r"^(Opus|Sonnet|Haiku|Fable)( \d+\.\d+)?$|^(GPT-5|GPT-4|o3|o4|Gemini|Grok|Codex)$")


FRAMES = {  # the frame's name on the canvas (seen only while the video pans between cards)
    "emoji": "Emoji", "reply": "Catchphrase", "exclaim": "Exclamations", "caps": "All caps", "questions": "Questions",
    "love": "Love it", "sorry": "Apologies", "praise": "Compliments", "latest": "Latest prompt", "earliest": "Earliest start",
    "weekend": "Weekends", "quietday": "Quiet day", "quietmonth": "Quiet month", "modelswitch": "Model switch",
    "models": "Models", "longchat": "Longest chat", "concurrent": "Many tabs", "latecommits": "Late commits",
    "commitday": "Commit day", "filetype": "File type", "shotday": "Screenshot day", "imageday": "Show and tell",
    "finaldepth": "final_final", "pop": "Make it pop", "lorem": "Lorem ipsum", "friday": "Friday evenings",
    "newyear": "New Year’s Day",
}
LOREM = re.compile(r"\blorem( ipsum)?\b")


def _pick(seed, options):
    return options[int(hashlib.sha256(seed.encode()).hexdigest(), 16) % len(options)]


def _clamp(v, hi=1.5):
    return max(0.0, min(hi, v))


def _time(t: dt.datetime) -> str:
    h = t.hour % 12 or 12
    return f"{h}:{t.minute:02d}{'am' if t.hour < 12 else 'pm'}"   # 2:51am: no space before am/pm


def _date(d: dt.date) -> str:
    return f"{WEEKDAYS[d.weekday()]}, {d.day} {MONTHS[d.month - 1]}"


def _typed(sessions):
    """(session, prompt, normalised text) for prompts that were typed, not pasted."""
    for s in sessions:
        for p in s.prompts:
            body = CODE_FENCE.sub(" ", p.text or "")
            if len(body.split()) <= 400:
                yield s, p, body


# ── detectors: each returns a finding dict or None ────────────────────────────
def d_emoji(ctx):
    c = collections.Counter()
    for _, _, body in ctx["typed"]:
        for e in EMOJI.findall(body):
            if e not in SKIP_EMOJI:
                c[e] += 1
    if not c:
        return None
    e, n = c.most_common(1)[0]
    if n < 10:
        return None
    return {"score": _clamp(n / 80 + .2), "facts": {"emoji": e, "n": n}}


def d_reply(ctx):
    c = collections.Counter()
    for _, _, body in ctx["typed"]:
        key = re.sub(r"[^\w\s']", "", body.lower()).strip()
        if key in REPLIES:
            c[key] += 1
    if not c:
        return None
    word, n = c.most_common(1)[0]
    if n < 25:
        return None
    return {"score": _clamp(n / 150 + .1), "facts": {"word": word, "n": n}, "overlaps": ["agree"] if word in AGREE_WORDS else []}


def _count(ctx, fn):
    return sum(1 for _, _, body in ctx["typed"] if fn(body))


def d_exclaim(ctx):
    n = _count(ctx, lambda b: "!!" in b)
    return {"score": _clamp(n / 120), "facts": {"n": n}} if n >= 15 else None


def d_caps(ctx):
    def shouty(b):
        letters = [ch for ch in b if ch.isalpha()]
        words = [w for w in b.split() if any(ch.isalpha() for ch in w)]
        return len(words) >= 3 and len(letters) >= 10 and sum(ch.isupper() for ch in letters) / len(letters) >= .8
    n = _count(ctx, shouty)
    return {"score": _clamp(n / 40), "facts": {"n": n}} if n >= 8 else None


def d_questions(ctx):
    total = len(ctx["typed"])
    n = _count(ctx, lambda b: b.rstrip().endswith("?"))
    if total < 100 or n < 50:
        return None
    share = n / total
    return {"score": _clamp((share - .12) * 4), "facts": {"n": n, "pct": round(100 * share)}} if share >= .18 else None


def d_love(ctx):
    n = _count(ctx, lambda b: LOVE.search(b.lower()))
    return {"score": _clamp(n / 30 + .1), "facts": {"n": n}} if n >= 5 else None


def d_sorry(ctx):
    n = _count(ctx, lambda b: SORRY.search(b.lower()))
    return {"score": _clamp(n / 15 + .15), "facts": {"n": n}} if n >= 3 else None


def d_praise(ctx):
    n = _count(ctx, lambda b: PRAISE.search(b.lower()))
    return {"score": _clamp(n / 150), "facts": {"n": n}} if n >= 20 else None


def d_latest(ctx):
    """The latest-at-night prompt: between 1 and 5 am."""
    late = [p.when for _, p, _ in ctx["typed"] if p.when and 1 <= p.when.hour < 5]
    if not late:
        return None
    t = max(late, key=lambda x: (x.hour, x.minute))
    return {"score": _clamp(.6 + (t.hour - 1) * .15), "facts": {"time": _time(t), "weekday": WEEKDAYS[t.weekday()]}, "overlaps": ["night"]}


def d_earliest(ctx):
    early = [p.when for _, p, _ in ctx["typed"] if p.when and 4 <= p.when.hour < 7]
    if len(early) < 2:
        return None
    t = min(early, key=lambda x: (x.hour, x.minute))
    return {"score": _clamp(.5 + (7 - t.hour) * .1), "facts": {"time": _time(t), "weekday": WEEKDAYS[t.weekday()]}}


def d_weekend(ctx):
    times = [p.when for _, p, _ in ctx["typed"] if p.when]
    days = {t.date() for t in times}
    if len(times) < 300 or len(days) < 60:
        return None
    share = sum(1 for t in times if t.weekday() >= 5) / len(times)
    if share >= .18:
        return {"score": _clamp((share - .1) * 4), "facts": {"pct": round(100 * share), "mode": "high"}}
    if share <= .02:
        return {"score": .55, "facts": {"pct": max(0, round(100 * share)), "mode": "low"}}
    return None


def d_quiet_weekday(ctx):
    times = [p.when for _, p, _ in ctx["typed"] if p.when]
    if len(times) < 500:
        return None
    by = collections.Counter(t.weekday() for t in times if t.weekday() < 5)
    total = sum(by.values()) or 1
    shares = {d: by.get(d, 0) / total for d in range(5)}
    low = min(shares, key=shares.get)
    others = [v for d, v in shares.items() if d != low]
    if shares[low] < .08 and min(others) >= .14:
        return {"score": _clamp(.55 + (.08 - shares[low]) * 4), "facts": {"weekday": WEEKDAYS[low], "pct": round(100 * shares[low])}}
    return None


def d_quiet_month(ctx):
    bm = {int(k): v for k, v in (ctx["m"].get("by_month") or {}).items()}
    best = None
    for k in range(2, 12):
        a, b, c = bm.get(k - 1, 0), bm.get(k, 0), bm.get(k + 1, 0)
        if a >= 100 and c >= 100:
            drop = 1 - b / ((a + c) / 2)
            if drop >= .55 and (best is None or drop > best[1]):
                best = (k, drop)
    if not best:
        return None
    return {"score": _clamp(.5 + (best[1] - .55)), "facts": {"month": MONTHS_LONG[best[0] - 1], "drop": round(100 * best[1])}}


def d_model_switch(ctx):
    per = collections.defaultdict(collections.Counter)
    for s in ctx["sessions"]:
        if s.start and s.model:
            name = ctx["friendly_model"](s.model)
            if name and SAFE_MODELS.match(name):
                per[s.start.month][name] += max(1, len(s.prompts))
    months = sorted(k for k in per if sum(per[k].values()) >= 20)
    mains = [(k, per[k].most_common(1)[0][0]) for k in months]
    runs = []
    for k, name in mains:
        if runs and runs[-1][1] == name:
            runs[-1][2] += 1
        else:
            runs.append([k, name, 1])
    for i in range(len(runs) - 1, 0, -1):
        old, new = runs[i - 1], runs[i]
        if old[2] >= 2 and new[2] >= 2:
            return {"score": .62, "facts": {"month": MONTHS_LONG[new[0] - 1], "old": old[1], "new": new[1], "months": old[2]}}
    return None


def d_models(ctx):
    names = {ctx["friendly_model"](s.model) for s in ctx["sessions"] if s.model}
    names = {n for n in names if n and SAFE_MODELS.match(n)}
    return {"score": _clamp(len(names) / 12), "facts": {"n": len(names)}} if len(names) >= 6 else None


def d_longest_chat(ctx):
    if not ctx["sessions"]:
        return None
    s = max(ctx["sessions"], key=lambda x: len(x.prompts))
    n = len(s.prompts)
    return {"score": _clamp(n / 500 + .1), "facts": {"n": n}} if n >= 150 else None


def d_concurrent(ctx):
    events = []
    for s in ctx["sessions"]:
        if s.start and s.end and len(s.prompts) >= 3 and (s.end - s.start) <= dt.timedelta(hours=10):
            events += [(s.start, 1), (s.end, -1)]
    events.sort(key=lambda e: (e[0], e[1]))
    peak = cur = 0
    for _, d in events:
        cur += d
        peak = max(peak, cur)
    return {"score": _clamp(.45 + peak * .08), "facts": {"n": peak}} if peak >= 3 else None


def d_late_commits(ctx):
    git = ctx["git"]
    if not git or not git.commits:
        return None
    n = sum(1 for c in git.commits if 0 <= c[0].hour < 5)
    return {"score": _clamp(n / 60 + .1), "facts": {"n": n}} if n >= 5 else None


def d_commit_day(ctx):
    git = ctx["git"]
    if not git or not git.commits:
        return None
    by = collections.Counter(c[0].date() for c in git.commits)
    day, n = by.most_common(1)[0]
    return {"score": _clamp(n / 80), "facts": {"n": n, "date": _date(day)}} if n >= 25 else None


def d_file_type(ctx):
    files = {f for s in ctx["sessions"] for f in s.files_written}
    c = collections.Counter()
    for f in files:
        m = re.search(r"(\.[A-Za-z0-9]+)$", f)
        if m and m.group(1).lower() in EXTENSIONS:
            c[m.group(1).lower()] += 1
    if not c:
        return None
    ext, n = c.most_common(1)[0]
    share = n / sum(c.values())
    return {"score": _clamp(n / 1000 + .2 + (share - .3)), "facts": {"ext": ext, "n": n}} if n >= 50 and share >= .3 else None


def d_screenshot_day(ctx):
    files = ctx["files"]
    days = getattr(files, "screenshot_days", None) or {}
    if not days:
        return None
    day, n = max(days.items(), key=lambda kv: kv[1])
    return {"score": _clamp(n / 80), "facts": {"n": n, "date": _date(dt.date.fromisoformat(day))}, "overlaps": ["hoarder"]} if n >= 25 else None


def d_image_day(ctx):
    by = collections.Counter()
    for _, p, _ in ctx["typed"]:
        if p.when and p.images:
            by[p.when.date()] += p.images
    if not by:
        return None
    day, n = by.most_common(1)[0]
    return {"score": _clamp(n / 100), "facts": {"n": n, "date": _date(day)}, "overlaps": ["screens"]} if n >= 30 else None


def d_final_depth(ctx):
    depth = getattr(ctx["files"], "worst_final_depth", 0) or 0
    return {"score": _clamp(.55 + (depth - 2) * .25), "facts": {"n": depth}, "overlaps": ["finals"]} if depth >= 2 else None


def d_pop(ctx):
    n = ctx["m"].get("pop", 0)          # "make it pop", "more pop": counted by metrics, ledger included
    return {"score": _clamp(n / 40 + .25), "facts": {"n": n}} if n >= 8 else None


def d_lorem(ctx):
    n = _count(ctx, lambda b: LOREM.search(b.lower()))
    return {"score": _clamp(n / 40 + .2), "facts": {"n": n}} if n >= 5 else None


def d_friday(ctx):
    times = [p.when for _, p, _ in ctx["typed"] if p.when]
    n = sum(1 for t in times if t.weekday() == 4 and t.hour >= 17)
    if len(times) < 300 or n < 40 or n / len(times) < .03:
        return None
    return {"score": _clamp(.45 + n / 400), "facts": {"n": n}}


def d_new_year(ctx):
    year = ctx["m"].get("year")
    day = [p.when for _, p, _ in ctx["typed"] if p.when and p.when.month == 1 and p.when.day == 1 and p.when.year == year]
    if len(day) < 3:
        return None
    return {"score": _clamp(.6 + len(day) / 100), "facts": {"n": len(day), "time": _time(min(day))}}


DETECTORS = {
    "emoji": d_emoji, "reply": d_reply, "exclaim": d_exclaim, "caps": d_caps, "questions": d_questions, "love": d_love,
    "sorry": d_sorry, "praise": d_praise, "latest": d_latest, "earliest": d_earliest, "weekend": d_weekend,
    "quietday": d_quiet_weekday, "quietmonth": d_quiet_month, "modelswitch": d_model_switch, "models": d_models,
    "longchat": d_longest_chat, "concurrent": d_concurrent, "latecommits": d_late_commits, "commitday": d_commit_day,
    "filetype": d_file_type, "shotday": d_screenshot_day, "imageday": d_image_day, "finaldepth": d_final_depth,
    "pop": d_pop, "lorem": d_lorem, "friday": d_friday, "newyear": d_new_year,
}
FAMILY = {  # two discoveries from the same family would feel repetitive
    "latest": "time", "earliest": "time", "weekend": "time", "quietday": "time", "quietmonth": "time",
    "latecommits": "git", "commitday": "git", "filetype": "git", "shotday": "screens", "imageday": "screens",
    "emoji": "voice", "reply": "voice", "exclaim": "voice", "caps": "voice", "love": "mood", "sorry": "mood", "praise": "mood",
    "questions": "voice", "pop": "voice", "lorem": "voice", "friday": "time", "newyear": "time", "modelswitch": "models", "models": "models", "longchat": "scale", "concurrent": "scale", "finaldepth": "files",
}


def find(sessions, git, files, m, friendly_model):
    """Run every detector. Returns findings (safe facts and scores only), strongest first."""
    ctx = {"sessions": sessions, "git": git, "files": files, "m": m, "friendly_model": friendly_model,
           "typed": list(_typed(sessions))}
    out = []
    for key, fn in DETECTORS.items():
        try:
            f = fn(ctx)
        except Exception:          # a detector that trips on odd data is skipped
            f = None
        if f and f["score"] > 0:
            out.append({"id": key, "score": round(f["score"], 3), "facts": f["facts"], "overlaps": f.get("overlaps", [])})
    return sorted(out, key=lambda f: -f["score"])


def pick(findings, chosen_ids, k=MAX_FOUND, hide=()):
    """The top k findings worth showing, skipping ones that repeat a chosen card or each other's family."""
    out, families = [], set()
    for f in sorted(findings, key=lambda f: -f["score"]):
        score = f["score"] * (.5 if set(f.get("overlaps", [])) & set(chosen_ids) else 1)
        fam = FAMILY.get(f["id"], f["id"])
        if score < SHOW_AT or fam in families or f"found-{f['id']}" in hide:
            continue
        out.append(f)
        families.add(fam)
        if len(out) >= k:
            break
    return out


# ── cards: facts → copy, within the content budget ────────────────────────────
def card(f, seed):
    x, key = f["facts"], f["id"]
    s = f"{seed}:{key}"
    base = {"id": f"found-{key}", "frame": FRAMES.get(key, "Found"), "discovery": True}

    def hero(setup, value, quip, unit="", chip="", fmt="int"):
        return dict(base, layout="hero", setup=setup, value=value, f=fmt, unit=unit, chip=chip, quip=quip)

    def word(setup, w, count, unit, quip, glyph=False):
        return dict(base, layout="word", setup=setup, word=w, count=count, unit=unit, quip=quip, glyph=glyph)

    if key == "emoji":
        return word("Your most-used **emoji**", x["emoji"], x["n"], "times", _pick(s, ["Who needs words anyway?", "Very professional. Very you."]), glyph=True)
    if key == "reply":
        return word("The reply you sent **the most**", x["word"], x["n"], "times", REPLIES.get(x["word"], "Short and sweet."))
    if key == "exclaim":
        return hero("Prompts with **!!** or more", x["n"], "Excited or angry? Maybe both.")
    if key == "caps":
        return hero("Times you typed in **ALL CAPS**", x["n"], _pick(s, ["WHY ARE WE SHOUTING?", "The AI got the message. Loudly."]))
    if key == "questions":
        return hero("Questions you **asked** AI", x["n"], "Curious mind. Or confused. Or both.", unit=f"{x['pct']}% of your prompts")
    if key == "love":
        return hero("Times you told AI you **loved it**", x["n"], "Love is in the air. And in the chat.")
    if key == "sorry":
        return hero("Times you said **sorry** to AI", x["n"], "It’s okay. The AI is not angry.")
    if key == "praise":
        return hero("Compliments you gave **AI**", x["n"], "Good boss. Very supportive.", chip="mood: delighted")
    if key == "latest":
        return hero("Your **latest** prompt of the year", x["time"], "Go to sleep. Please.", unit=f"on a {x['weekday']}", chip="do not disturb: off")
    if key == "earliest":
        return hero("Your **earliest** start of the year", x["time"], "Before chai. Before sunrise. Wow.", unit=f"on a {x['weekday']}")
    if key == "weekend":
        if x["mode"] == "high":
            return hero("Prompts you sent **on weekends**", x["pct"], "Weekend? What weekend?", fmt="pct")
        return hero("Prompts you sent **on weekends**", x["pct"], "Weekends are for family. Respect.", fmt="pct")
    if key == "quietday":
        return hero("The weekday you **almost never** work", x["weekday"] + "s", "Meeting day, probably.", unit=f"{x['pct']}% of your weekday prompts")
    if key == "quietmonth":
        return hero("The month you **went quiet**", x["month"], "Holiday? Wedding season? We hope so.", unit=f"{x['drop']}% fewer prompts")
    if key == "modelswitch":
        return hero(f"In **{x['month']}**, your main model became", x["new"], "Upgrade done. Like a new phone.", unit=f"after {x['months']} months of {x['old']}")
    if key == "models":
        return hero("Different AI models you **tried**", x["n"], "Window shopping, but for AI.")
    if key == "longchat":
        return hero("Prompts in your **longest** chat", x["n"], "Longer than your family WhatsApp group.", chip="context: full")
    if key == "concurrent":
        return hero("AI sessions you ran **at the same time**", x["n"], "Multitasking like a pro.")
    if key == "latecommits":
        return hero("Commits you made **after midnight**", x["n"], "Ship now. Sleep later.")
    if key == "commitday":
        return hero("Commits in **one day**", x["n"], "Busy day. Very, very busy day.", unit=x["date"])
    if key == "filetype":
        return word("The file type AI **edited most**", x["ext"], x["n"], "files", "Design lives in code now.")
    if key == "shotday":
        return hero("Screenshots you took **in one day**", x["n"], "Something big happened that day.", unit=x["date"])
    if key == "imageday":
        return hero("Screenshots you sent AI **in one day**", x["n"], "A full photo album.", unit=x["date"])
    if key == "pop":
        return hero("Times you asked AI to **make it pop**", x["n"], _pick(s, ["It popped. Eventually.", "Pop: achieved. Probably."]), chip="vibe: premium")
    if key == "lorem":
        return hero("Times **lorem ipsum** came up", x["n"], "Lorem ipsum dolor sit… enough.", chip="copy: TBD")
    if key == "friday":
        return hero("Prompts you sent on **Friday evenings**", x["n"], "Friday, after 5 pm? Brave.", unit="after 5 pm, all year")
    if key == "newyear":
        return hero("Prompts on **New Year’s Day**", x["n"], "Respect. Or concern. Both.", unit=f"the first one at {x['time']}")
    if key == "finaldepth":
        return hero("Most times one file name says **final**", x["n"], "We counted. Still not final.", chip="final_final.fig")
    return None
