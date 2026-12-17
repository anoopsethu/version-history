"""Voice: how many words the person said out loud to their AI tools, from a dictation app's own history.

Reads, read-only, when it is there:
  ~/Library/Application Support/Wispr Flow/flow.sqlite   Wispr Flow keeps one row per dictation in its "History" table,
                                                          with the app it went into ("app"), a word count ("numWords")
                                                          and a time ("timestamp").
Only those three columns are read: never what was said. Dictations into AI coding tools, terminals and editors count;
the rest (chat, email, docs) are left out. A Mac's built-in dictation keeps no history, so it can't be counted here;
metrics.py makes a playful guess from the prompts' style instead.
"""
from __future__ import annotations

import dataclasses
import re
import sqlite3
import urllib.parse

from .common import HOME, local, parse_time

WISPR = HOME / "Library" / "Application Support" / "Wispr Flow" / "flow.sqlite"
AGENT_APPS = re.compile(r"cursor|claude|codex|vscode|visual studio code|\bcode\b|terminal|iterm|warp|ghostty|windsurf|\bzed\b|"
                        r"antigravity|kiro|wezterm|alacritty|kitty|copilot|gemini|todesktop", re.I)


@dataclasses.dataclass
class VoiceStats:
    words: int = 0             # words dictated into AI tools this year
    dictations: int = 0
    source: str = ""           # the app the counts came from, for the setup check


def collect(year: int) -> tuple[VoiceStats, list]:
    stats = VoiceStats()
    if not WISPR.exists():
        return stats, []
    try:
        con = sqlite3.connect(f"file:{urllib.parse.quote(str(WISPR))}?mode=ro", uri=True, timeout=2)
        rows = con.execute("select app, numWords, timestamp from History").fetchall()
        con.close()
    except sqlite3.Error:
        return stats, ["voice: Wispr Flow's history could not be read"]
    for app, words, when in rows:
        t = local(parse_time(when))
        if not t or t.year != year or not AGENT_APPS.search(str(app or "")):
            continue
        try:
            stats.words += max(0, int(words or 0))
        except (TypeError, ValueError):
            continue
        stats.dictations += 1
    stats.source = "Wispr Flow" if stats.dictations else ""
    return stats, []


if __name__ == "__main__":
    import datetime as dt
    s, notes = collect(dt.date.today().year)
    print("dictations into AI tools:", s.dictations, "| words:", s.words, "| notes:", notes)
