"""What every session reader shares: where home is, the two records they fill, and small helpers.

A reader turns one tool's logs into Session records. A Session holds the prompts the person typed (their text stays
in memory, only counts leave this script), the times anything happened, and tallies of what the agent did. Nothing
here writes to disk.

Set VH_HOME to read another home folder (handy for tests); it defaults to the current user's.
"""
from __future__ import annotations

import collections
import dataclasses
import datetime as dt
import gzip
import io
import json
import os
import pathlib
import re
import subprocess
from typing import Iterator, Optional

HOME = pathlib.Path(os.environ.get("VH_HOME") or pathlib.Path.home()).expanduser()

# Ids of every session whose log a reader opened this run, kept or not. The monthly tally (notes.py) fills in only
# for sessions whose logs are gone, so a log that is still here but holds no typed prompt doesn't come back from it.
SEEN_IDS: set = set()


@dataclasses.dataclass
class Prompt:
    """One message the person typed. `when` is a local, zone-aware time, or None when the log has no time for it."""
    when: Optional[dt.datetime]
    text: str
    images: int = 0


@dataclasses.dataclass
class Session:
    """One conversation with one agent tool."""
    tool: str
    id: str
    project: str = ""                  # the folder it ran in: finds repos and feeds the name guard, never shown
    start: Optional[dt.datetime] = None
    end: Optional[dt.datetime] = None
    prompts: list = dataclasses.field(default_factory=list)          # Prompt
    times: list = dataclasses.field(default_factory=list)            # every record time seen, for time estimates
    model: str = ""                                                   # the model used most
    subagents: int = 0                                                # helper agents it started
    files_written: list = dataclasses.field(default_factory=list)    # paths the agent created or changed
    skills_run: collections.Counter = dataclasses.field(default_factory=collections.Counter)
    connectors: collections.Counter = dataclasses.field(default_factory=collections.Counter)   # "server::tool" -> calls
    tool_calls: int = 0
    estimated: set = dataclasses.field(default_factory=set)          # what was inferred rather than read
    commit_times: list = dataclasses.field(default_factory=list)     # when the agent ran `git commit`
    peak_parallel: int = 0                                            # most helper agents running at once
    prs: set = dataclasses.field(default_factory=set)                 # pull requests the agent opened: counted, never shown

    def finish(self) -> "Session":
        """Sort the times seen, together with the prompt times, and set start and end from them."""
        stamps = {t for t in self.times if t is not None}
        stamps.update(p.when for p in self.prompts if p.when is not None)
        self.times = sorted(stamps)
        self.start = self.times[0] if self.times else None
        self.end = self.times[-1] if self.times else None
        return self


# ── time ──────────────────────────────────────────────────────────────────────
def local(t: Optional[dt.datetime]) -> Optional[dt.datetime]:
    """The same moment as a zone-aware local time. A naive time is taken to be local already."""
    return t.astimezone() if isinstance(t, dt.datetime) else None


_ISO = re.compile(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(:\d{2})?(?:[.,](\d+))?\s*(Z|[+-]\d{2}(?::?\d{2})?)?$", re.I)
_EARLIEST, _LATEST = 946684800, 4102444800          # 2000-01-01 .. 2100-01-01: anything outside is not a timestamp


def _from_epoch(n: float) -> Optional[dt.datetime]:
    for scale in (1, 1e3, 1e6, 1e9):                 # seconds, milliseconds, microseconds, nanoseconds
        if _EARLIEST <= n / scale < _LATEST:
            return dt.datetime.fromtimestamp(n / scale).astimezone()
    return None


def parse_time(value) -> Optional[dt.datetime]:
    """A local, zone-aware datetime from whatever a log uses for time: ISO text (with or without a zone; none means
    local), epoch seconds or milliseconds as a number or digits, or a datetime. Anything else gives None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, dt.datetime):
        return local(value)
    if isinstance(value, (int, float)):
        return _from_epoch(float(value))
    if not isinstance(value, str):
        return None
    text = value.strip()
    if re.fullmatch(r"\d{9,19}(\.\d+)?", text):
        return _from_epoch(float(text))
    m = _ISO.match(text)
    if not m:
        return None
    day, hm, sec, frac, zone = m.groups()
    stamp = f"{day}T{hm}{sec or ':00'}.{(frac or '0')[:6].ljust(6, '0')}"
    if zone:
        zone = "+00:00" if zone.upper() == "Z" else zone
        if len(zone) == 3:
            zone += ":00"
        elif ":" not in zone:
            zone = zone[:3] + ":" + zone[3:]
        stamp += zone
    try:
        return local(dt.datetime.fromisoformat(stamp))
    except ValueError:
        return None


def mtime(path) -> dt.datetime:
    """When a file was last changed, as a local, zone-aware time. Raises OSError if it can't be read."""
    return dt.datetime.fromtimestamp(os.stat(path).st_mtime).astimezone()


def in_window(session: Session, since: dt.datetime, until: dt.datetime) -> bool:
    """True when at least one of the session's prompts falls in since..until. A session with no timed prompts
    (a tool whose chats can't be read) counts when its first-to-last span overlaps the window. Call finish() first."""
    stamps = [p.when for p in session.prompts if p.when is not None]
    if stamps:
        return any(since <= t <= until for t in stamps)
    if session.start is None:
        return False
    return session.start <= until and (session.end or session.start) >= since


def keep_in_window(session: Session, since: dt.datetime, until: dt.datetime) -> bool:
    """Finish the session, drop prompts timed outside since..until, and say whether a typed prompt is left in it."""
    session.prompts = [p for p in session.prompts if p.when is None or since <= p.when <= until]
    session.finish()
    return bool(session.prompts) and in_window(session, since, until)


# ── files ─────────────────────────────────────────────────────────────────────
def _decompressed(path: pathlib.Path) -> bytes:
    raw = path.read_bytes()
    if path.suffix == ".gz":
        return gzip.decompress(raw)
    if path.suffix == ".zst":
        try:
            from compression import zstd             # Python 3.14+
            return zstd.decompress(raw)
        except ImportError:
            done = subprocess.run(["zstd", "-dcq"], input=raw, capture_output=True, timeout=120)
            if done.returncode != 0:
                raise OSError("zstd could not unpack the file")
            return done.stdout
    return raw


def json_lines(path) -> Iterator[dict]:
    """The JSON objects in a JSON-lines file, one per line, also when it is gzip- or zstd-compressed (.gz, .zst).
    Blank lines, broken lines and lines that aren't objects are skipped."""
    path = pathlib.Path(path)
    if path.suffix in (".gz", ".zst"):
        stream = io.StringIO(_decompressed(path).decode("utf-8", errors="replace"))
    else:
        stream = open(path, encoding="utf-8", errors="replace")
    with stream:
        for line in stream:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict):
                yield record


def walk_files(root, suffixes=(".jsonl",), newer_than: Optional[dt.datetime] = None, skip_dirs=()) -> Iterator[pathlib.Path]:
    """Files under root whose names end in one of the suffixes, optionally only those changed at or after
    newer_than. Folders that can't be read are passed over; links are not followed."""
    root = pathlib.Path(root)
    if not root.is_dir():
        return
    cutoff = newer_than.timestamp() if newer_than else None
    for folder, dirs, names in os.walk(root, onerror=lambda _err: None):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for name in names:
            if not name.endswith(tuple(suffixes)):
                continue
            path = os.path.join(folder, name)
            if cutoff is not None:
                try:
                    if os.stat(path).st_mtime < cutoff:
                        continue
                except OSError:
                    continue
            yield pathlib.Path(path)


# ── what the person typed, and what the tool added ────────────────────────────
# Blocks the tools wrap around or put in place of a typed message: context they attach, notices they send on their
# own, and the echo of slash commands and shell escapes. Learned from the logs of Claude Code, Cowork, Codex, Cursor
# and Copilot. A message that is nothing but these was not typed by the person.
TOOL_BLOCKS = """
system-reminder system_reminder system_notification task-notification side-sessions-event local-command-caveat
local-command-stdout local-command-stderr bash-input bash-stdout bash-stderr command-name command-message command-args
artifact-view-context launch-selected-element environment_context user_instructions turn_aborted skill
recommended_plugins git_status available_subagent_types dynamic_tools mcp_meta_tools attached_files external_links
plugin_info agent_transcripts manually_attached_skills open_subagent_context timestamp image_files agent_skills
available_skills available_subagent_models
ide_selection ide_opened_file ide_diagnostics user-prompt-submit-hook post-tool-use-hook
""".split()
PASTED_BLOCKS = ["pasted_content"]                # the person's own paste: it makes a prompt, but its words weren't typed
WRAPPERS = ["user_query", "user_message"]         # the typed words, wrapped: keep what's inside
TOOL_OPENINGS = (
    "[Request interrupted", "[request interrupted", "This session is being continued from a previous conversation",
    "Caveat: The messages below were generated", "[Image source", "[Image original",
)


def _block(names) -> re.Pattern:
    alternatives = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return re.compile(rf"<({alternatives})(?:\s[^>]*)?>[\s\S]*?</\1\s*>", re.I)


_TOOL = _block(TOOL_BLOCKS)
_PASTED = _block(PASTED_BLOCKS)
_WRAP = re.compile(rf"</?(?:{'|'.join(WRAPPERS)})(?:\s[^>]*)?>", re.I)
_LONE_TAG = re.compile(rf"^\s*<({'|'.join(re.escape(n) for n in TOOL_BLOCKS)})(?:\s[^>]*)?/?>\s*$", re.I)


def typed_text(text: str) -> str:
    """The words the person typed: the tool's own blocks and pasted blocks taken out, wrappers opened."""
    if not text or "<" not in text:
        return (text or "").strip()
    text = _TOOL.sub(" ", text)
    text = _PASTED.sub(" ", text)
    return _WRAP.sub(" ", text).strip()


def is_system_text(text: str) -> bool:
    """True when a 'user' message was written by the tool rather than typed: empty once the tool's own blocks are
    taken out, or one of the notices tools put in the person's place."""
    if not text or not text.strip():
        return True
    stripped = text.lstrip()
    if stripped.startswith(TOOL_OPENINGS):
        return True
    if "<" not in stripped:
        return False
    rest = _TOOL.sub(" ", stripped)
    return not rest.strip() or bool(_LONE_TAG.match(rest))


GIT_COMMIT = re.compile(r"\bgit\s+(?:(?:-[cC]|--git-dir|--work-tree)\s+\S+\s+|--?[\w-]+(?:=\S+)?\s+)*commit(?![\w-])")


def git_commit(command) -> bool:
    """True when a shell command the agent ran makes a git commit."""
    if isinstance(command, (list, tuple)):
        command = " ".join(str(c) for c in command)
    return bool(GIT_COMMIT.search(str(command or "")))


PR_CREATE = re.compile(r"(?:^|[\s;&|(])gh\s+pr\s+create\b")
PR_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
PR_TOOL = re.compile(r"create_pull_request|pull_request_create|create_pr\b", re.I)


def pr_create(command) -> bool:
    """True when a shell command the agent ran opens a pull request."""
    if isinstance(command, (list, tuple)):
        command = " ".join(str(c) for c in command)
    return bool(PR_CREATE.search(str(command or "")))


def pr_urls(output) -> set:
    """Pull request links in a tool's output: what `gh pr create` or a GitHub connector printed when it worked."""
    return set(PR_URL.findall(output if isinstance(output, str) else str(output or "")))


SKILL_FILE = re.compile(r"(?:^|/)skills/([^/]+)/SKILL\.md\b")


def skill_from_path(path) -> str:
    """The skill name when a path is a skill's SKILL.md (reading it is how many agents run a skill), else ''."""
    m = SKILL_FILE.search(str(path or ""))
    return m.group(1) if m else ""


def most_common(counter: collections.Counter) -> str:
    return counter.most_common(1)[0][0] if counter else ""


def unique(items) -> list:
    """Items in first-seen order, each once, empty ones dropped."""
    return list(dict.fromkeys(i for i in items if i))


def peak_overlap(spans) -> int:
    """The most (start, end) spans open at the same moment."""
    events = []
    for a, b in spans:
        if a is not None:
            events += [(a, 1), (b if b is not None and b >= a else a, -1)]
    events.sort(key=lambda e: (e[0], -e[1]))           # a span that starts as another ends overlaps it
    peak = now = 0
    for _, step in events:
        now += step
        peak = max(peak, now)
    return peak
