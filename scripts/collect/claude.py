"""Claude Code and Cowork sessions.

Reads, read-only:
  ~/.claude/projects/<folder>/<session id>.jsonl                                     Claude Code, one file per session
  ~/.claude/projects/<folder>/<session id>/subagents/agent-*.jsonl                   its helper agents
  ~/Library/Application Support/Claude/local-agent-mode-sessions/<account>/<org>/local_<id>/.claude/projects/
      <folder>/<session id>.jsonl (and <session id>/subagents/)                      Cowork: the same format, run in
                                                                                     the desktop app's own sandbox
Each line is one record with a "type". The ones read here:
  "user"       what reached the agent as the person's turn: typed text, pasted images, and also tool results
               ("toolUseResult" set), notes the app adds ("isMeta"), compaction summaries ("isCompactSummary"),
               messages from other sessions and background tasks ("turnOrigin"), and helper-agent turns
               ("isSidechain"). Only typed text and images count as prompts.
  "assistant"  the model's reply: its model name and content parts, among them "tool_use" ({"name", "input"}).
Every record carries "timestamp" (ISO, UTC), "cwd" (the shell's folder at that moment; the first one is where the
session was started, the folder Claude Code files it under) and a "uuid". A session forked from another starts with a copy of
the other's records, same uuids; each record is counted once, in the session that had it first.
"""
from __future__ import annotations

import collections
import dataclasses
import datetime as dt

from .common import (HOME, PR_TOOL, SEEN_IDS, Prompt, Session, git_commit, is_system_text, json_lines, keep_in_window, local,
                     most_common, mtime, parse_time, peak_overlap, pr_create, pr_urls, typed_text, unique)

CODE_ROOT = HOME / ".claude" / "projects"
COWORK_ROOT = HOME / "Library" / "Application Support" / "Claude" / "local-agent-mode-sessions"

WRITE_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
HELPER_TOOLS = {"Agent", "Task"}                     # each call starts a helper agent
NOT_THE_PERSON = {"task_notification", "peer", "host_synthetic"}     # turns another session or the app sent


@dataclasses.dataclass
class _Transcript:
    tool: str
    path: object
    first: dt.datetime = None
    records: list = dataclasses.field(default_factory=list)      # (uuid, when, kind, payload) in file order
    helpers: list = dataclasses.field(default_factory=list)      # (start, end) of each helper agent's transcript


def _prompt(rec: dict):
    """(text, images) when a user record is something the person typed or pasted, else None."""
    if rec.get("toolUseResult") or rec.get("isMeta") or rec.get("isCompactSummary") or rec.get("isSidechain"):
        return None
    if rec.get("turnOrigin") in NOT_THE_PERSON:
        return None
    origin = rec.get("origin")
    if isinstance(origin, dict) and origin.get("kind") not in (None, "human"):
        return None
    content = (rec.get("message") or {}).get("content")
    texts, images = [], 0
    if isinstance(content, str):
        texts.append(content)
    elif isinstance(content, list):
        for part in content:
            if not isinstance(part, dict):
                continue
            kind = part.get("type")
            if kind == "tool_result":
                return None
            if kind == "text" and isinstance(part.get("text"), str):
                texts.append(part["text"])
            elif kind == "image":
                images += 1
    else:
        return None
    text = "\n".join(texts)
    if is_system_text(text) and not images:
        return None
    return typed_text(text), images


def _pr_results(rec: dict) -> list:
    """(tool use id, pull request links) for tool results in a user record that printed a pull request link."""
    content = (rec.get("message") or {}).get("content")
    out = []
    for part in content if isinstance(content, list) else []:
        if isinstance(part, dict) and part.get("type") == "tool_result":
            urls = pr_urls(part.get("content"))
            if urls:
                out.append((part.get("tool_use_id"), urls))
    return out


def _span(path):
    """First and last time in a helper agent's transcript."""
    first = last = None
    for rec in json_lines(path):
        t = parse_time(rec.get("timestamp"))
        if t:
            first = t if first is None or t < first else first
            last = t if last is None or t > last else last
    return first, last


def _read(path, tool: str) -> _Transcript:
    """The parts of one transcript this reader uses, in file order."""
    tr = _Transcript(tool=tool, path=path)
    for rec in json_lines(path):
        kind = rec.get("type")
        when = parse_time(rec.get("timestamp"))
        if when and (tr.first is None or when < tr.first):
            tr.first = when
        uuid = rec.get("uuid")
        if kind == "user":
            got = _prompt(rec)
            tr.records.append((uuid, when, "prompt" if got else "time", got))
            if not got and rec.get("toolUseResult"):
                results = _pr_results(rec)
                if results:
                    tr.records.append((None, None, "result", results))
        elif kind == "assistant":
            message = rec.get("message") or {}
            calls = [p for p in message.get("content") or [] if isinstance(p, dict) and p.get("type") == "tool_use"]
            tr.records.append((uuid, when, "reply", (message.get("model"), calls)))
        elif when and uuid:
            tr.records.append((uuid, when, "time", None))
        cwd = rec.get("cwd")
        if cwd and kind in ("user", "assistant"):
            tr.records.append((None, None, "cwd", cwd))
    helpers = path.with_suffix("") / "subagents"
    if helpers.is_dir():
        for sub in sorted(helpers.glob("*.jsonl")):
            try:
                a, b = _span(sub)
            except OSError:
                continue
            if a:
                tr.helpers.append((a, b))
    return tr


def _session(tr: _Transcript, claimed: set) -> Session:
    s = Session(tool=tr.tool, id=tr.path.stem)
    SEEN_IDS.add(s.id)
    models, written, helper_calls = collections.Counter(), [], 0
    opening = set()                                        # ids of calls that open a pull request
    for uuid, when, kind, payload in tr.records:
        if kind == "cwd":
            s.project = s.project or payload               # the folder it was started in (the agent may cd later)
            continue
        if kind == "result":
            for call_id, urls in payload:
                if call_id in opening:
                    s.prs |= urls
            continue
        if uuid:
            if uuid in claimed:                            # a copy from the session this one was forked from
                continue
            claimed.add(uuid)
        if when:
            s.times.append(when)
        if kind == "prompt":
            text, images = payload
            s.prompts.append(Prompt(when, text, images))
        elif kind == "reply":
            model, calls = payload
            if model and not str(model).startswith("<"):    # "<synthetic>" marks messages the app wrote
                models[str(model)] += 1
            for call in calls:
                s.tool_calls += 1
                name = str(call.get("name") or "")
                args = call.get("input") if isinstance(call.get("input"), dict) else {}
                if name in WRITE_TOOLS and args.get(WRITE_TOOLS[name]):
                    written.append(str(args[WRITE_TOOLS[name]]))
                elif name in HELPER_TOOLS:
                    helper_calls += 1
                elif name == "Skill" and (args.get("skill") or args.get("name")):
                    s.skills_run[str(args.get("skill") or args.get("name"))] += 1
                elif name == "Bash":
                    if when and git_commit(args.get("command")):
                        s.commit_times.append(when)
                    if pr_create(args.get("command")):
                        opening.add(call.get("id"))
                elif name.startswith("mcp__"):
                    server, _, tool = name[5:].partition("__")
                    s.connectors[f"{server}::{tool}"] += 1
                    if PR_TOOL.search(tool):
                        opening.add(call.get("id"))
    s.model = most_common(models)
    s.files_written = unique(written)
    s.subagents = max(helper_calls, len(tr.helpers))
    s.peak_parallel = peak_overlap(tr.helpers)
    return s


def _transcripts(since: dt.datetime):
    """(tool, path) for every session transcript changed since `since`."""
    found = [("Claude Code", p) for p in CODE_ROOT.glob("*/*.jsonl")]
    found += [("Cowork", p) for p in COWORK_ROOT.glob("*/*/local_*/.claude/projects/*/*.jsonl")]
    for tool, path in found:
        try:
            if mtime(path) >= since:
                yield tool, path
        except OSError:
            continue


def collect(since: dt.datetime, until: dt.datetime) -> tuple[list[Session], list[str]]:
    """Claude Code and Cowork sessions with at least one typed prompt in since..until, and short notes on what
    failed."""
    since, until = local(since), local(until)
    read, unread = [], collections.Counter()
    for tool, path in _transcripts(since):
        try:
            read.append(_read(path, tool))
        except Exception:                                  # one bad file must not stop the run
            unread[tool] += 1
    far_future = dt.datetime.max.replace(tzinfo=dt.timezone.utc)
    read.sort(key=lambda tr: (tr.first or far_future, str(tr.path)))     # the original before its forks
    claimed, sessions = set(), []
    for tr in read:
        s = _session(tr, claimed)
        if keep_in_window(s, since, until):
            sessions.append(s)
    problems = [f"{n} {tool} session file{'s' if n != 1 else ''} could not be read" for tool, n in unread.items()]
    return sorted(sessions, key=lambda x: x.start), problems


if __name__ == "__main__":
    import sys
    year = int(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today().year
    got, notes = collect(dt.datetime(year, 1, 1).astimezone(), dt.datetime(year, 12, 31, 23, 59, 59).astimezone())
    for tool in sorted({x.tool for x in got}):
        mine = [x for x in got if x.tool == tool]
        print(f"{tool}: {len(mine)} sessions, {sum(len(x.prompts) for x in mine)} prompts, "
              f"{sum(x.subagents for x in mine)} helper agents")
    print("notes:", notes)
