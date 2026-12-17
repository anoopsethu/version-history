"""Git history: the commits the person authored this year, across the repos on this computer.

Finds repos from the folders agent sessions ran in, plus common code folders. Runs `git log`
read-only. Repo names are kept only for the name guard; they are never shown.
"""
from __future__ import annotations

import collections
import colorsys
import dataclasses
import datetime as dt
import os
import pathlib
import re
import subprocess

from .common import HOME

CODE_ROOTS = ["Documents", "Developer", "Projects", "projects", "code", "Code", "src", "work", "Work", "repos", "GitHub",
              "github", "dev", "Sites", "workspace", "Workspace"]
SKIP_DIRS = {"node_modules", "Library", ".Trash", "Pods", "build", "dist", ".next", "vendor", "venv", ".venv", "__pycache__"}
COLOR_GLOBS = ["*.css", "*.scss", "*.sass", "*.less", "*.tsx", "*.jsx", "*.ts", "*.js", "*.mjs", "*.html", "*.vue", "*.svelte",
               "*.json", "*.swift", "*.kt", "*.dart", "*.svg", "*.xml", "*.yaml", "*.yml", "*.astro"]
GENERATED = re.compile(r"(lock|\.min\.|\.map$|(^|/)(dist|build|out|vendor|node_modules|coverage|\.next)/|\.snap$|\.csv$|\.lock$|\.pbxproj$|\.(png|jpe?g|gif|webp|pdf|woff2?|ttf|otf|mp4|zip)$)", re.I)
HEX = re.compile(r"#([0-9a-fA-F]{6})(?:[0-9a-fA-F]{2})?\b")

# Fonts: the first family named on a line this person added. Only well-known public typefaces are kept, so a
# company's own brand font (which could name a client) never reaches a card.
FONT_DECL = [
    re.compile(r"font-family\s*:\s*['\"]?([^'\";,}{)]+)", re.I),                       # CSS
    re.compile(r"--font[\w-]*\s*:\s*['\"]?([A-Za-z][^'\";,}{)]+)", re.I),               # CSS variables
    re.compile(r"fontFamily\s*[:=]\s*[\[(]?\s*['\"`]([^'\"`,]+)"),                       # JS, React Native, Flutter
    re.compile(r"\bfont-\[['\"]?([A-Za-z][^\]'\",_]*)"),                                  # Tailwind font-['Inter']
    re.compile(r"fonts\.googleapis\.com/css2?\?family=([A-Za-z0-9+]+)"),                   # Google Fonts link
    re.compile(r"@fontsource(?:-variable)?/([a-z0-9-]+)"),                                # Fontsource package
    re.compile(r"\bimport\s*\{\s*([A-Z][A-Za-z0-9_]+)[^}]*\}\s*from\s*['\"]next/font/google"),   # next/font
    re.compile(r"\.custom\(\s*\"([^\"-]+)"),                                                 # SwiftUI
]
PUBLIC_FONTS = """
Inter|Inter Tight|Roboto|Roboto Flex|Open Sans|Lato|Montserrat|Poppins|Nunito|Nunito Sans|Raleway|Work Sans|Rubik|Karla|Mulish
Manrope|DM Sans|DM Serif Display|Space Grotesk|Space Mono|IBM Plex Sans|IBM Plex Mono|IBM Plex Serif|Source Sans 3|Source Sans Pro
Source Serif 4|Noto Sans|Noto Serif|Plus Jakarta Sans|Outfit|Sora|Figtree|Urbanist|Lexend|Be Vietnam Pro|Red Hat Display|Red Hat Text
Albert Sans|Bricolage Grotesque|Syne|Unbounded|Epilogue|Public Sans|Archivo|Barlow|Onest|Geist|Geist Mono|Instrument Sans
Instrument Serif|Fraunces|Playfair Display|Lora|Merriweather|PT Sans|PT Serif|Ubuntu|Cabin|Quicksand|Comfortaa|Fredoka|Baloo 2
Varela Round|M PLUS Rounded 1c|Zen Maru Gothic|DynaPuff|Sniglet|Josefin Sans|Oswald|Bebas Neue|Anton|Archivo Black|Titillium Web
Exo 2|Kanit|Hind|Mukta|Heebo|Assistant|Overpass|Cormorant Garamond|EB Garamond|Libre Baskerville|Libre Franklin|Crimson Pro
Spectral|Bitter|Arvo|Zilla Slab|Roboto Slab|Roboto Mono|JetBrains Mono|Fira Code|Fira Sans|Fira Mono|Inconsolata|Source Code Pro
Satoshi|General Sans|Cabinet Grotesk|Clash Display|Clash Grotesk|Switzer|Supreme|Gambetta|Erode|Chillax|Gilroy|Circular|Graphik
Helvetica Neue|Helvetica|Arial|Avenir|Avenir Next|Futura|Gill Sans|Georgia|Times New Roman|Verdana|Segoe UI|SF Pro|SF Pro Display
SF Pro Text|SF Pro Rounded|SF Mono|New York|Menlo|Product Sans|Google Sans|Lufga|Neue Montreal|PP Neue Montreal|Aeonik|Mona Sans
Hubot Sans|Atkinson Hyperlegible|Lexend Deca|Chivo|Golos Text|Hanken Grotesk|Schibsted Grotesk|Familjen Grotesk|Gloock|Young Serif
""".replace("\n", "|").split("|")
PUBLIC_FONTS = {re.sub(r"[^a-z0-9]", "", f.lower()): f.strip() for f in PUBLIC_FONTS if f.strip()}
PUBLIC_FONTS.update({"sfprodisplay": "SF Pro", "sfprotext": "SF Pro", "sfpro": "SF Pro", "sourcesans": "Source Sans 3"})


def font_name(raw: str) -> str:
    """A declared family as a well-known typeface name, or '' when it isn't one (generic, a variable, a brand font)."""
    key = re.sub(r"[^a-z0-9]", "", re.sub(r"(variable|-?(regular|bold|medium|light|semibold|black|thin|italic|\d{3}))+$", "",
                                          raw.strip().strip("'\"").replace("+", " ").replace("_", " ").lower()))
    return PUBLIC_FONTS.get(key, "")


@dataclasses.dataclass
class GitStats:
    repos: set = dataclasses.field(default_factory=set)          # repo folder names: guard only
    commits: list = dataclasses.field(default_factory=list)      # (datetime, subject, added, deleted)
    colors: collections.Counter = dataclasses.field(default_factory=collections.Counter)
    fonts: collections.Counter = dataclasses.field(default_factory=collections.Counter)    # well-known typefaces only
    identity: tuple = ()


def _git(args, cwd=None, timeout=60):
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout, errors="ignore")
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def identity():
    emails = {e.strip().lower() for e in _git(["config", "--global", "--get-all", "user.email"]).splitlines() if e.strip()}
    names = {n.strip() for n in _git(["config", "--global", "--get-all", "user.name"]).splitlines() if n.strip()}
    return emails, names


def _toplevel(path: pathlib.Path):
    p = path
    for _ in range(12):
        if (p / ".git").exists():
            return p
        if p.parent == p:
            return None
        p = p.parent
    return None


def find_repos(session_folders, extra_roots=(), max_depth=4):
    repos = set()
    for folder in session_folders:
        try:
            top = _toplevel(pathlib.Path(folder))
        except OSError:
            top = None
        if top:
            repos.add(top.resolve())
    roots = [HOME / r for r in CODE_ROOTS] + [pathlib.Path(r) for r in extra_roots]
    for root in roots:
        if not root.is_dir():
            continue
        base = len(root.parts)
        for dirpath, dirnames, _ in os.walk(root):
            depth = len(pathlib.Path(dirpath).parts) - base
            if ".git" in dirnames or os.path.isfile(os.path.join(dirpath, ".git")):
                repos.add(pathlib.Path(dirpath).resolve())
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")] if depth < max_depth else []
    return sorted(repos)


def _author_args(emails, names):
    """--author filters matched as plain text (git's regex would misread + . - in emails)."""
    return ["--fixed-strings", "--regexp-ignore-case"] + [f"--author={p}" for p in [*emails, *names]]


def _saturated(hexcode: str) -> bool:
    r, g, b = (int(hexcode[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return s >= 0.25 and 0.12 <= l <= 0.88


def os_full_name() -> str:
    try:
        return subprocess.run(["id", "-F"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def infer_identity(repos, since, until, commit_times, full_name):
    """Which commit authors are this person, when git has no user.email set.

    A commit made within ten minutes after one of their agent sessions ran `git commit` is theirs;
    so is one whose author name is their macOS account name.
    """
    stamps = sorted(int(t.timestamp()) for t in commit_times)
    votes = collections.Counter()
    import bisect
    for repo in repos:
        out = _git(["log", "--all", "--no-merges", f"--since={since}", f"--until={until}", "--pretty=format:%ae\x1f%an\x1f%ct"], cwd=repo)
        for line in out.splitlines():
            parts = line.split("\x1f")
            if len(parts) != 3 or not parts[2].isdigit():
                continue
            email, name, ct = parts[0].lower(), parts[1], int(parts[2])
            i = bisect.bisect_right(stamps, ct)
            if i and ct - stamps[i - 1] <= 600:
                votes[email] += 3
            if full_name and name.strip().lower() == full_name.lower():
                votes[email] += 1
    if not votes:
        return set()
    top = votes.most_common(1)[0][1]
    return {e for e, v in votes.items() if v >= max(3, top * 0.2)}


def collect(year: int, session_folders, extra_roots=(), commit_times=()):
    stats = GitStats()
    since, until = f"{year}-01-01", f"{year}-12-31T23:59:59"
    repos = find_repos(session_folders, extra_roots)
    emails, names = identity()
    for repo in repos:
        local_email = _git(["config", "user.email"], cwd=repo).strip().lower()
        if local_email:
            emails.add(local_email)
    problems = []
    # configured identities can be partial (one repo with a local email), so always add the inferred ones
    emails |= infer_identity(repos, since, until, list(commit_times), os_full_name())
    if not emails and not names:
        return stats, ["git: no user.email set and no commits could be matched to you"]
    stats.identity = (tuple(sorted(emails)), tuple(sorted(names)))
    authors = _author_args(emails, names)
    seen = set()
    for repo in repos:
        out = _git(["log", "--all", "--no-merges", f"--since={since}", f"--until={until}", *authors,
                    "--pretty=format:\x1e%H\x1f%at\x1f%s", "--numstat"], cwd=repo, timeout=90)
        if not out:
            continue
        mine = 0
        for chunk in out.split("\x1e"):
            if not chunk.strip():
                continue
            head, *rest = chunk.split("\n")
            parts = head.split("\x1f")
            if len(parts) < 3 or parts[0] in seen:
                continue
            seen.add(parts[0])
            added = deleted = 0
            for line in rest:
                cols = line.split("\t")
                if len(cols) >= 3 and cols[0].isdigit() and cols[1].isdigit():
                    a, d = int(cols[0]), int(cols[1])
                    if GENERATED.search(cols[2]) or a > 3000:     # lockfiles, bundles, data dumps
                        continue
                    added += a; deleted += d
            when = dt.datetime.fromtimestamp(int(parts[1])).astimezone()
            stats.commits.append((when, parts[2], added, deleted))
            mine += 1
        if not mine:
            continue
        stats.repos.add(repo.name)
        # colors: hex codes on lines this person added, in style and UI files
        try:
            proc = subprocess.Popen(["git", "log", "--all", "--no-merges", f"--since={since}", f"--until={until}", *authors,
                                     "-p", "--unified=0", "--no-color", "--pretty=format:", "--", *COLOR_GLOBS,
                                     ":(exclude)*.min.*", ":(exclude)*lock*"],
                                    cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="ignore")
            read = 0
            for line in proc.stdout:
                read += len(line)
                if read > 40_000_000:
                    break
                if line.startswith("+") and not line.startswith("+++"):
                    for code in HEX.findall(line):
                        code = code.lower()
                        if _saturated(code):
                            stats.colors[code] += 1
                    if "font" in line.lower() or "family" in line:
                        for rx in FONT_DECL:
                            for raw in rx.findall(line):
                                name = font_name(raw)
                                if name:
                                    stats.fonts[name] += 1
            proc.kill()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            problems.append("git: could not read colours and fonts from one repo")
    return stats, problems


if __name__ == "__main__":
    year = dt.date.today().year
    st, pr = collect(year, [])
    print("repos with your commits:", len(st.repos), "| commits:", len(st.commits),
          "| +", sum(c[2] for c in st.commits), "-", sum(c[3] for c in st.commits))
    print("top colours:", st.colors.most_common(3))
    print("top fonts:", st.fonts.most_common(3))
    print("problems:", pr)
