"""Version History's own monthly tally, so a recap can reach back past what the tools still keep.

Agent tools delete old logs (Claude Code after 30 days by default). Each build saves counts per session here:
  ~/.version-history/ledger/<YYYY-MM>.json     {"about": "...", "month": "YYYY-MM", "sessions": {"<tool>:<id>": record}}
A record is what metrics.ledger_records() makes: tool, id, date, prompts, minutes, model, prompt_days, counts and
subagents. No prompt text, no file or folder names. A later build reads back the sessions whose logs are gone.

The folder is owner-only and safe to delete. Nothing else is read or written.
"""
from __future__ import annotations

import collections
import dataclasses
import datetime as dt
import json
import os
import tempfile

from .common import HOME, SEEN_IDS

LEDGER = HOME / ".version-history" / "ledger"
ABOUT = ("Version History monthly tally: counts per agent session, so next year's recap can reach back after the "
         "tools delete their logs. No prompt text, no file or folder names. Safe to delete.")
FIELDS = ("tool", "id", "date", "prompts", "minutes", "model", "prompt_days", "counts", "subagents")


@dataclasses.dataclass
class Tally:
    """A session kept only as counts."""
    tool: str
    id: str
    date: dt.date
    prompts: int = 0
    minutes: float = 0.0
    model: str = ""
    prompt_days: dict = dataclasses.field(default_factory=dict)      # "YYYY-MM-DD" -> prompts
    counts: dict = dataclasses.field(default_factory=dict)           # words, please, thanks, images ...
    subagents: int = 0


def _read_month(path) -> dict:
    """{(tool, id): record} from one month file; an unreadable file gives nothing."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    sessions = data.get("sessions") if isinstance(data, dict) else None
    rows = sessions.values() if isinstance(sessions, dict) else (sessions if isinstance(sessions, list) else [])
    out = {}
    for row in rows:
        if isinstance(row, dict) and row.get("tool") and row.get("id"):
            out[(str(row["tool"]), str(row["id"]))] = row
    return out


def _tally(row: dict):
    try:
        day = dt.date.fromisoformat(str(row.get("date"))[:10])
        return Tally(tool=str(row["tool"]), id=str(row["id"]), date=day,
                     prompts=max(0, int(row.get("prompts") or 0)),
                     minutes=max(0.0, float(row.get("minutes") or 0)),
                     model=str(row.get("model") or ""),
                     prompt_days={str(k): int(v) for k, v in (row.get("prompt_days") or {}).items() if isinstance(v, (int, float))},
                     counts={str(k): v for k, v in (row.get("counts") or {}).items() if isinstance(v, (int, float))},
                     subagents=max(0, int(row.get("subagents") or 0)))
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def collect(year: int, live_ids) -> list:
    """Tallied sessions of `year` whose logs are gone: not among the sessions read live this run, nor any log a
    reader opened and found no typed prompt in."""
    live = set(live_ids) | SEEN_IDS
    found = {}
    for path in sorted(LEDGER.glob(f"{year}-[01][0-9].json")):
        for key, row in _read_month(path).items():
            if key[1] in live:
                continue
            tally = _tally(row)
            if tally and tally.date.year == year:
                found[key] = tally                     # a session saved under two months keeps the later file's copy
    return sorted(found.values(), key=lambda t: (t.date, t.tool, t.id))


def _write(path, month: str, rows: dict) -> None:
    payload = {"about": ABOUT, "month": month,
               "sessions": {f"{tool}:{sid}": rows[(tool, sid)] for tool, sid in sorted(rows)}}
    fd, tmp = tempfile.mkstemp(prefix=".tally-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=1, ensure_ascii=False)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def save_ledger(records) -> int:
    """Add or update these per-session records in the monthly files. Returns how many were saved."""
    by_month = collections.defaultdict(dict)
    for rec in records or []:
        if not isinstance(rec, dict) or not rec.get("tool") or not rec.get("id"):
            continue
        try:
            month = dt.date.fromisoformat(str(rec.get("date"))[:10]).strftime("%Y-%m")
        except ValueError:
            continue
        by_month[month][(str(rec["tool"]), str(rec["id"]))] = {k: rec.get(k) for k in FIELDS}
    if not by_month:
        return 0
    try:
        LEDGER.mkdir(parents=True, exist_ok=True)
        os.chmod(LEDGER, 0o700)
    except OSError:
        return 0
    moved = {key for rows in by_month.values() for key in rows}
    years = {m[:4] for m in by_month}
    months = {p.stem for y in years for p in LEDGER.glob(f"{y}-[01][0-9].json")} | set(by_month)
    saved = len(moved)
    for month in sorted(months):
        path = LEDGER / f"{month}.json"
        rows = _read_month(path) if path.exists() else {}
        before = dict(rows)
        for key in moved:                              # a session lives in one month: the one its start falls in
            rows.pop(key, None)
        rows.update(by_month.get(month, {}))
        if rows == before:                             # already saved as it is
            continue
        try:
            if rows:
                _write(path, month, rows)
            elif path.exists():
                path.unlink()
        except OSError:
            saved -= len(by_month.get(month, {}))
    return saved


if __name__ == "__main__":
    import sys
    year = int(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today().year
    kept = collect(year, set())
    print("tallied sessions:", len(kept), dict(collections.Counter(t.tool for t in kept)))
