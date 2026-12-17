"""Codex sessions (the CLI, the IDE extension and the desktop app share one log format).

Reads, read-only (from ~/.codex, and from $CODEX_HOME when that is set):
  ~/.codex/sessions/<YYYY>/<MM>/<DD>/rollout-<time>-<id>.jsonl      one session per file
  ~/.codex/archived_sessions/rollout-<time>-<id>.jsonl              sessions archived in the app
Either may be zstd- or gzip-compressed (.jsonl.zst, .jsonl.gz).

Each line is {"timestamp", "type", "payload"}:
  session_meta    {"id", "cwd", "source", "originator", ...}; a "source" of {"subagent": ...} marks a helper
                  agent's own log, which is skipped (its "user" turns are the parent agent's words)
  turn_context    per turn: "model", "cwd", ...
  event_msg       {"type": "user_message", "message", "images", "local_images"} is what the person typed;
                  other event types are progress the app shows
                  Newer Codex (late 2026) starts threads with "history_mode": "paginated" in session_meta, and these
                  no longer write user_message events: what the person typed arrives as
                  {"type": "item_completed", "item": {"type": "UserMessage", "content": [parts]}}, where a part is
                  {"type": "text", "text"}, "image", "local_image", or {"type": "skill", "name", "path"} (a skill
                  picked with $name). Without reading these, a newer Codex user had no prompts, so no sessions.
  response_item   what went to and came from the model: "message" (role user, developer or assistant; the user
                  ones include the instructions and context Codex adds), "function_call" and "custom_tool_call"
                  ({"name", "arguments" or "input"}), "local_shell_call", "reasoning", and their outputs
Prompts come from user_message events (or, in paginated threads, UserMessage items) only, so added context is never
counted.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import os
import pathlib
import re

from .common import (HOME, PR_TOOL, SEEN_IDS, Prompt, Session, git_commit, is_system_text, json_lines, keep_in_window, local,
                     most_common, mtime, parse_time, pr_create, pr_urls, skill_from_path, typed_text, unique)

# Codex keeps its files in ~/.codex, or wherever CODEX_HOME points (a test home set with VH_HOME wins)
_HOMES = [HOME / ".codex"] + ([pathlib.Path(os.environ["CODEX_HOME"]).expanduser()]
                              if os.environ.get("CODEX_HOME") and not os.environ.get("VH_HOME") else [])
ROOTS = [h / sub for h in dict.fromkeys(_HOMES) for sub in ("sessions", "archived_sessions")]
PATTERNS = ("rollout-*.jsonl", "rollout-*.jsonl.zst", "rollout-*.jsonl.gz")
TOOL_CALLS = {"function_call", "custom_tool_call", "local_shell_call", "web_search_call", "tool_search_call"}
SHELL_TOOLS = {"exec_command", "shell", "local_shell", "container.exec", "unified_exec"}
HELPER_TOOLS = {"spawn_agent", "spawn_subagent", "create_agent"}
PATCHED = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$|^\*\*\* Move to: (.+?)\s*$", re.M)
SKILL_BLOCK = re.compile(r"<skill>\s*<name>([^<]+)</name>")


def _args(payload: dict) -> dict:
    raw = payload.get("arguments")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            got = json.loads(raw)
            return got if isinstance(got, dict) else {"input": raw}
        except ValueError:
            return {"input": raw}
    return {}


def _command(payload: dict, args: dict):
    action = payload.get("action") if isinstance(payload.get("action"), dict) else {}
    return args.get("cmd") or args.get("command") or action.get("command") or ""


def _user_item(item: dict) -> tuple[str, int, list[str]]:
    """What a UserMessage item (paginated threads) holds: its text, how many images, the skills picked with $name."""
    texts, images, skills = [], 0, []
    for part in item.get("content") or []:
        if not isinstance(part, dict):
            continue
        kind = part.get("type")
        if kind == "text" and isinstance(part.get("text"), str):
            texts.append(part["text"])
        elif kind in ("image", "local_image"):
            images += 1
        elif kind == "skill" and part.get("name"):
            skills.append(str(part["name"]).strip())
    return "\n".join(texts), images, skills


def _read(path) -> Session | None:
    s = Session(tool="Codex", id="")
    models, folders, written, injected = collections.Counter(), collections.Counter(), [], set()
    opening = set()                                        # call ids of calls that open a pull request
    paged = []                                             # prompts from UserMessage items (paginated threads)
    turns = 0                                              # turns the model ran: each began with something sent
    blocks, picked = collections.Counter(), collections.Counter()   # skills: injected <skill> blocks, $name picks
    for rec in json_lines(path):
        when = parse_time(rec.get("timestamp"))
        if when:
            s.times.append(when)
        kind = rec.get("type")
        payload = rec.get("payload") if isinstance(rec.get("payload"), dict) else {}
        what = payload.get("type")
        if kind == "session_meta":
            source = payload.get("source")
            if isinstance(source, dict) and "subagent" in source:
                return None                                # a helper agent's log, counted under its parent
            s.id = s.id or str(payload.get("id") or "")
            s.project = s.project or str(payload.get("cwd") or "")      # the folder the session was started in
        elif kind == "turn_context":
            turns += 1
            if payload.get("model"):
                models[str(payload["model"])] += 1
            if payload.get("cwd"):
                folders[str(payload["cwd"])] += 1
        elif kind == "event_msg" and what == "user_message":
            text = payload.get("message") if isinstance(payload.get("message"), str) else ""
            images = len(payload.get("images") or []) + len(payload.get("local_images") or [])
            if images or not is_system_text(text):
                s.prompts.append(Prompt(when, typed_text(text), images))
        elif kind == "event_msg" and what == "item_completed" and isinstance(payload.get("item"), dict) \
                and payload["item"].get("type") in ("UserMessage", "user_message"):
            text, images, skills = _user_item(payload["item"])
            for name in skills:
                picked[name] += 1
                injected.add(name)
            if not text.strip() and skills:                # only a skill picked: the prompt was "$name"
                text = " ".join(f"${name}" for name in skills)
            if images or not is_system_text(text):
                paged.append(Prompt(when, typed_text(text), images))
        elif kind == "response_item" and what == "message" and payload.get("role") == "user":
            for part in payload.get("content") or []:      # a skill the person called with $name arrives as a block
                text = part.get("text") if isinstance(part, dict) else None
                for name in SKILL_BLOCK.findall(text or ""):
                    blocks[name.strip()] += 1
                    injected.add(name.strip())
        elif kind == "response_item" and str(what).endswith("_output") and payload.get("call_id") in opening:
            s.prs |= pr_urls(payload.get("output"))
        elif kind == "response_item" and what in TOOL_CALLS:
            s.tool_calls += 1
            name = str(payload.get("name") or what)
            args = _args(payload)
            if name == "apply_patch" or what == "custom_tool_call" and "*** Begin Patch" in str(payload.get("input")):
                body = str(payload.get("input") or args.get("input") or args.get("patch") or "")
                written += [a or b for a, b in PATCHED.findall(body)]
            elif name in SHELL_TOOLS or what == "local_shell_call":
                command = _command(payload, args)
                if when and git_commit(command):
                    s.commit_times.append(when)
                if pr_create(command):
                    opening.add(payload.get("call_id"))
                skill = skill_from_path(command if isinstance(command, str) else " ".join(map(str, command)))
                if skill and skill not in injected:        # the agent opened a skill's instructions to follow them
                    s.skills_run[skill] += 1
                    injected.add(skill)
            elif name in HELPER_TOOLS:
                s.subagents += 1
            elif name.startswith("mcp__"):
                server, _, tool = name[5:].partition("__")
                s.connectors[f"{server}::{tool}"] += 1
                if PR_TOOL.search(tool):
                    opening.add(payload.get("call_id"))
    if not s.id:
        found = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", path.name)
        s.id = found.group(1) if found else path.name.split(".")[0]
    if not s.prompts:                                      # a paginated thread (a legacy one never writes both)
        s.prompts = paged
    for name in set(blocks) | set(picked):                 # one skill call can show up both ways: count it once
        s.skills_run[name] += max(blocks[name], picked[name])
    s.model = most_common(models)
    s.project = s.project or most_common(folders)
    s.turns = turns                                        # read by collect(): turns but no prompts means a format we can't read
    s.files_written = unique(written)
    return s


def collect(since: dt.datetime, until: dt.datetime) -> tuple[list[Session], list[str]]:
    """Codex sessions with at least one typed prompt in since..until, and short notes on what failed."""
    since, until = local(since), local(until)
    found, unread, silent = {}, 0, 0
    for root in ROOTS:
        for pattern in PATTERNS:
            for path in sorted(root.rglob(pattern)):
                try:
                    if mtime(path) < since:
                        continue
                    session = _read(path)
                except Exception:                          # one bad file must not stop the run
                    unread += 1
                    continue
                if session is None:
                    continue
                SEEN_IDS.add(session.id)
                if not keep_in_window(session, since, until):
                    # turns ran in the year but no prompt was found: Codex wrote them in a way this doesn't know yet
                    if session.turns and not session.prompts and any(since <= t <= until for t in session.times):
                        silent += 1
                    continue
                kept = found.get(session.id)               # the same session archived and live: keep the fuller one
                if kept is None or len(session.prompts) > len(kept.prompts):
                    found[session.id] = session
    problems = [f"{unread} Codex session file{'s' if unread != 1 else ''} could not be read"] if unread else []
    if silent:
        problems.append(f"{silent} Codex session{'s' if silent != 1 else ''} ran but showed no prompts this skill can read "
                        "(Codex may have changed how it saves them): they are left out")
    return sorted(found.values(), key=lambda x: x.start), problems


if __name__ == "__main__":
    import sys
    year = int(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today().year
    got, notes = collect(dt.datetime(year, 1, 1).astimezone(), dt.datetime(year, 12, 31, 23, 59, 59).astimezone())
    print("sessions:", len(got))
    print("prompts:", sum(len(x.prompts) for x in got))
    print("models:", dict(collections.Counter(x.model for x in got)))
    print("notes:", notes)
