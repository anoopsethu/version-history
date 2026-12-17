"""Gemini CLI sessions.

Reads, read-only:
  ~/.gemini/tmp/<project hash>/chats/session-<start>-<id>.json     one chat per file; Gemini CLI saves every chat

A chat is {"sessionId", "projectHash", "startTime", "lastUpdated", "messages": [...]}. Each message has an id, a
timestamp, a type ("user" is what the person typed, "gemini" an answer; "info", "error" and "warning" are the CLI's
own notes) and its content, a string or a list of parts ({"text"}, {"inlineData"} for an image). Answers also carry
the model, token counts and toolCalls ({"name", "args", "timestamp", ...}).

The project folder is stored only as a hash, so these sessions carry no folder: nothing to find repos from and
nothing for the name guard to check.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import re

from .common import HOME, Prompt, Session, in_window, is_system_text, local, mtime, parse_time

ROOT = HOME / ".gemini" / "tmp"
WRITE_TOOLS = {"write_file", "replace", "edit", "smart_edit"}
PATH_ARGS = ("file_path", "absolute_path", "path")
BARE_COMMAND = re.compile(r"^\s*/[a-z][\w:-]*\s*$")       # a lone /command is the CLI's, not a prompt


def _content(content) -> tuple[str, int]:
    """(text, images) from a message's content, whichever shape it has."""
    if isinstance(content, str):
        return content, 0
    if isinstance(content, dict):
        content = [content]
    if not isinstance(content, list):
        return "", 0
    texts, images = [], 0
    for part in content:
        if isinstance(part, str):
            texts.append(part)
        elif isinstance(part, dict):
            if isinstance(part.get("text"), str):
                texts.append(part["text"])
            blob = part.get("inlineData") or part.get("fileData") or {}
            if isinstance(blob, dict) and str(blob.get("mimeType", "")).startswith("image/"):
                images += 1
    return "\n".join(texts), images


def _read(path) -> Session | None:
    data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    messages = data.get("messages") if isinstance(data, dict) else None
    if not isinstance(messages, list):
        return None
    s = Session(tool="Gemini CLI", id=str(data.get("sessionId") or path.stem))
    s.times += [parse_time(data.get("startTime")), parse_time(data.get("lastUpdated"))]
    models, written = collections.Counter(), []
    for m in messages:
        if not isinstance(m, dict):
            continue
        when = parse_time(m.get("timestamp"))
        s.times.append(when)
        kind = m.get("type")
        if kind == "user":
            text, images = _content(m.get("content"))
            if (text.strip() or images) and not is_system_text(text) and not BARE_COMMAND.match(text):
                s.prompts.append(Prompt(when, text, images))
        elif kind == "gemini":
            if m.get("model"):
                models[str(m["model"])] += 1
            for call in m.get("toolCalls") or []:
                if not isinstance(call, dict):
                    continue
                s.tool_calls += 1
                s.times.append(parse_time(call.get("timestamp")))
                name, args = str(call.get("name") or ""), call.get("args") or {}
                if not isinstance(args, dict):
                    continue
                if name in WRITE_TOOLS:
                    target = next((args[k] for k in PATH_ARGS if args.get(k)), "")
                    if target:
                        written.append(str(target))
                elif name == "activate_skill" and args.get("name"):
                    s.skills_run[str(args["name"])] += 1
    s.times = [t for t in s.times if t is not None]
    s.model = models.most_common(1)[0][0] if models else ""
    s.files_written = written
    return s


def collect(since: dt.datetime, until: dt.datetime) -> tuple[list[Session], list[str]]:
    """Gemini CLI chats with at least one typed prompt that overlap since..until, and short notes on what failed."""
    since, until = local(since), local(until)
    found, unread = {}, 0
    for path in sorted(ROOT.glob("*/chats/session-*.json")):
        try:
            if mtime(path) < since:                      # the file is rewritten as the chat goes on
                continue
            session = _read(path)
        except Exception:                                # one bad file must not stop the run
            unread += 1
            continue
        if session is None or not session.prompts:
            continue
        session.finish()
        if not in_window(session, since, until):
            continue
        kept = found.get(session.id)                     # a resumed chat can be saved twice: keep the fuller one
        if kept is None or len(session.prompts) > len(kept.prompts):
            found[session.id] = session
    problems = [f"{unread} Gemini CLI chat file{'s' if unread != 1 else ''} could not be read"] if unread else []
    return sorted(found.values(), key=lambda x: x.start), problems


if __name__ == "__main__":
    import sys
    year = int(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today().year
    got, notes = collect(dt.datetime(year, 1, 1).astimezone(), dt.datetime(year, 12, 31, 23, 59, 59).astimezone())
    print("sessions:", len(got))
    print("prompts:", sum(len(x.prompts) for x in got))
    print("models:", dict(collections.Counter(x.model for x in got)))
    print("notes:", notes)
