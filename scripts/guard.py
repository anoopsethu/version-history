"""The name guard: the last check before anything is rendered.

Cards are built so a project name has nowhere to go: no field holds one, copy comes from fixed
text, and top words come from a fixed list. This guard is the safety net. It collects the
names that must never appear (repo names, project folder names, skill names, connector server
names, the computer's name) and fails the build if any of them shows up in the deck.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import socket

GENERIC = set("""
users user home documents desktop downloads library application support claude projects project scratch workspaces workspace
worktrees worktree tmp private var code src app apps web site sites repo repos github dev developer work design designs
untitled new test tests demo playground main master local agent agents session sessions skills skill plugin plugins mode
version history wrapped notes data files file folder misc archive old copy final assets docs doc the and for with
""".split())
# the product's own name is on every card by design, so a folder, repo or skill called "version-history"
# (in any spelling) is never a leak. Compared with spaces, dashes, dots and underscores taken out.
OWN_NAME = "versionhistory"


def _own(token: str) -> bool:
    return re.sub(r"[\s\-_./]+", "", token) == OWN_NAME


def _tokens(name: str):
    name = name.strip()
    if not name:
        return []
    out = {name.lower()}
    for part in re.split(r"[\s\-_./:@]+", name):
        part = part.strip().lower()
        if len(part) >= 4 and not part.isdigit():
            out.add(part)
    return [t for t in out if t not in GENERIC and len(t) >= 4 and not _own(t) and not re.fullmatch(r"[0-9a-f]{8,}", t)]


def blocklist(sessions, git_stats=None, home: pathlib.Path | None = None, extra=()):
    home = home or pathlib.Path.home()
    names = set()
    for s in sessions:
        if s.project:
            try:
                rel = pathlib.Path(s.project).resolve().relative_to(home)
                names.update(rel.parts)
            except (ValueError, OSError):
                names.update(pathlib.Path(s.project).parts[-3:])
        for skill in s.skills_run:
            names.add(skill.split(":")[-1].lstrip("/"))
        for key in s.connectors:
            names.add(key.split("::")[0])
        for f in s.files_written[:2000]:
            parts = pathlib.Path(f).parts
            if "skills" in parts:
                i = parts.index("skills")
                if i + 1 < len(parts):
                    names.add(parts[i + 1])
    if git_stats:
        names.update(git_stats.repos)
    try:
        names.add(socket.gethostname().split(".")[0])
    except OSError:
        pass
    names.update(extra)
    tokens = set()
    for nm in names:
        tokens.update(_tokens(str(nm)))
    return tokens


def deck_strings(deck) -> str:
    """Every piece of text the deck will show, joined."""
    out = []
    def walk(v):
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, dict):
            for k, x in v.items():
                if k not in ("palette", "scores", "layout", "id", "f", "decor", "persona"):
                    walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(deck)
    return "\n".join(out).lower()


def check(deck, tokens, allow=()):
    """Return the blocked names found in the deck (empty means safe)."""
    text = deck_strings(deck)
    allowed = {a.lower() for a in allow}
    hits = set()
    for t in tokens:
        if t in allowed:
            continue
        if re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", text):
            hits.add(t)
    return sorted(hits)


def hashed(tokens, salt: str):
    """One-way fingerprints of the blocked names, so re-renders can check without keeping the names."""
    return sorted({hashlib.sha256((salt + t).encode()).hexdigest()[:20] for t in tokens})


def check_hashed(deck, hashes, salt: str, allow=()):
    words = set(re.findall(r"[a-z0-9]{4,}", deck_strings(deck)))
    allowed = {a.lower() for a in allow}
    want = set(hashes)
    return sorted(w for w in words if w not in allowed and hashlib.sha256((salt + w).encode()).hexdigest()[:20] in want)


def static_vocabulary(deck_module_path: pathlib.Path, template_path: pathlib.Path):
    """Words that are part of the fixed copy and template: they're safe by construction."""
    words = set()
    for p in (deck_module_path, template_path):
        try:
            words.update(re.findall(r"[a-z][a-z']{3,}", p.read_text(encoding="utf-8").lower()))
        except OSError:
            pass
    return words


if __name__ == "__main__":
    demo = {"cards": [{"setup": "Your year with acme-portal"}]}
    print(check(demo, {"acme-portal", "acme", "portal"}))
    print(json.dumps(sorted(_tokens("acme-portal_redesign"))))
