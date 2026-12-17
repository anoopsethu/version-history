"""Antigravity (Google's agent IDE) conversations, counted only by when they happened.

Antigravity keeps each conversation encrypted (~/.gemini/antigravity/conversations/<id>.pb), so its prompts and
words can't be read or counted. What it leaves readable, per conversation id, is the folder of documents the agent
wrote for it:
  ~/.gemini/antigravity/brain/<id>/task.md, implementation_plan.md, walkthrough.md   with numbered older versions
  ~/.gemini/antigravity/brain/<id>/<name>.metadata.json                              {"artifactType", "summary",
                                                                                     "updatedAt" (UTC, no zone)}
Each conversation becomes a session with no prompts, timed by those updatedAt stamps and the creation times of the
conversation's files. So it adds to sessions, active days and the tools someone tried, never to prompt counts or
hours. The summary text is never read. The same ids can also sit in antigravity-ide/ and antigravity-backup/
copies; they are merged. A set of files that were nearly all created on one day (a plain copy, or a migration)
gives no times.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import os
import re

from .common import HOME, Session, in_window, local

ROOTS = [HOME / ".gemini" / name for name in ("antigravity", "antigravity-ide", "antigravity-backup")]
CONVERSATION = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _created(path) -> dt.datetime | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    stamp = getattr(st, "st_birthtime", None)       # macOS keeps creation times; elsewhere there's nothing reliable
    return dt.datetime.fromtimestamp(stamp).astimezone() if stamp else None


def _updated(path) -> dt.datetime | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get("updatedAt")
        return dt.datetime.fromisoformat(str(value)[:26]).replace(tzinfo=dt.timezone.utc).astimezone()
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def _plain_copy(stamps) -> bool:
    """True when nearly every file was created on the same day: a copy, whose creation times say nothing."""
    days = collections.Counter(t.date() for t in stamps if t)
    return len(stamps) >= 20 and bool(days) and days.most_common(1)[0][1] >= 0.8 * len(stamps)


def collect(since: dt.datetime, until: dt.datetime) -> tuple[list[Session], list[str]]:
    """Antigravity conversations that overlap since..until (timing only), and short notes on what failed."""
    since, until = local(since), local(until)
    times = collections.defaultdict(set)
    for root in ROOTS:
        ids = {p.stem for p in (root / "conversations").glob("*.pb") if CONVERSATION.match(p.stem)}
        created = collections.defaultdict(list)
        for folder in (root / "brain").glob("*"):
            if not CONVERSATION.match(folder.name) or not folder.is_dir():
                continue
            ids.add(folder.name)
            for f in folder.iterdir():
                if f.name.endswith(".metadata.json"):
                    times[folder.name].add(_updated(f))
                created[folder.name].append(_created(f))
        # the documents and the encrypted conversation files are judged apart: either set can be a plain copy
        if not _plain_copy([t for ts in created.values() for t in ts]):
            for cid, ts in created.items():
                times[cid].update(ts)
        convo = {cid: _created(root / "conversations" / f"{cid}.pb") for cid in ids}
        if not _plain_copy([t for t in convo.values() if t]):
            for cid, t in convo.items():
                times[cid].add(t)
    sessions = []
    for cid, ts in times.items():
        s = Session(tool="Antigravity", id=cid, times=[t for t in ts if t is not None])
        s.estimated = {"timing only"}
        s.finish()
        if in_window(s, since, until):
            sessions.append(s)
    return sorted(sessions, key=lambda x: x.start), []


if __name__ == "__main__":
    import sys
    year = int(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today().year
    got, _ = collect(dt.datetime(year, 1, 1).astimezone(), dt.datetime(year, 12, 31, 23, 59, 59).astimezone())
    days = {t.date() for s in got for t in s.times if t.year == year}
    print("conversations:", len(got))
    print("active days:", len(days), (min(days), max(days)) if days else "")
