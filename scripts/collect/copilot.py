"""GitHub Copilot Chat sessions in VS Code (and VS Code Insiders and VSCodium).

Reads, read-only:
  ~/Library/Application Support/Code/User/workspaceStorage/<workspace>/chatSessions/<id>.json    one chat per file
  ~/Library/Application Support/Code/User/workspaceStorage/<workspace>/workspace.json            {"folder": file URI}
  ~/Library/Application Support/Code/User/globalStorage/emptyWindowChatSessions/<id>.json        chats with no folder
A chat is {"sessionId", "creationDate", "lastMessageDate", "requests": [...]}, times in epoch milliseconds. Each
request is one turn: "message" {"text"} is what the person typed, "timestamp", "modelId", "variableData"
{"variables": [{"kind": "image" | "file" ...}]} what they attached, "response" a list of parts (among them
{"kind": "toolInvocationSerialized", "toolId", "source" {"type": "mcp", "label"}} and {"kind": "textEditGroup",
"uri"}), and "result" {"timings" {"totalElapsed"}}.

Newer VS Code saves a chat as <id>.jsonl instead: a log of changes to the same object. The first line is
{"kind": 0, "v": <the whole chat>}; later lines set ({"kind": 1, "k": path, "v"}), append to ({"kind": 2, "k": path,
"v": [items], "i": optional start}) or delete ({"kind": 3, "k": path}) a value at a path of keys and indexes.
Replaying them gives the chat.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import os
import urllib.parse

from .common import (HOME, SEEN_IDS, Prompt, Session, is_system_text, json_lines, keep_in_window, local, most_common, mtime,
                     parse_time, typed_text, unique)

APPS = ["Code", "Code - Insiders", "VSCodium"]
USER_DIRS = [HOME / "Library" / "Application Support" / app / "User" for app in APPS]
HELPER_TOOLS = {"runSubagent", "copilot_runSubagent", "search_subagent"}


def _path_of(uri) -> str:
    if isinstance(uri, dict):
        return str(uri.get("fsPath") or uri.get("path") or "")
    if isinstance(uri, str) and uri.startswith("file://"):
        return urllib.parse.unquote(urllib.parse.urlparse(uri).path)
    return ""


def _folder(workspace_dir) -> str:
    try:
        data = json.loads((workspace_dir / "workspace.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(data, dict):
        return ""
    return _path_of(data.get("folder")) or os.path.dirname(_path_of(data.get("workspace")))


def _step(node, key):
    if isinstance(node, list) and isinstance(key, int) and -len(node) <= key < len(node):
        return node[key]
    if isinstance(node, dict):
        return node.get(key if not isinstance(key, int) else str(key), node.get(key))
    return None


def _apply(state, change: dict):
    """One line of a chat change log applied to the chat so far."""
    kind, path, value = change.get("kind"), change.get("k") or [], change.get("v")
    if kind == 0 or not path and kind == 1:
        return value
    parent = state
    for key in path[:-1]:
        parent = _step(parent, key)
        if parent is None:
            return state
    last = path[-1]
    if kind == 1:
        if isinstance(parent, list) and isinstance(last, int):
            parent.extend([None] * (last + 1 - len(parent)))
            parent[last] = value
        elif isinstance(parent, dict):
            parent[last] = value
    elif kind == 2:
        target = _step(parent, last)
        if target is None and isinstance(parent, dict):
            target = parent[last] = []
        if isinstance(target, list):
            if isinstance(change.get("i"), int):
                del target[change["i"]:]
            target.extend(value if isinstance(value, list) else [value])
    elif kind == 3:
        if isinstance(parent, dict):
            parent.pop(last, None)
        elif isinstance(parent, list) and isinstance(last, int) and -len(parent) <= last < len(parent):
            parent.pop(last)
    return state


def _load(path) -> dict | None:
    if path.suffix == ".jsonl":
        state = None
        for change in json_lines(path):
            state = _apply(state, change)
        return state if isinstance(state, dict) else None
    data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    return data if isinstance(data, dict) else None


def _read(path, folder: str) -> Session | None:
    chat = _load(path)
    if not chat or not isinstance(chat.get("requests"), list):
        return None
    s = Session(tool="Copilot", id=str(chat.get("sessionId") or path.stem), project=folder)
    s.times += [parse_time(chat.get("creationDate")), parse_time(chat.get("lastMessageDate"))]
    models, written = collections.Counter(), []
    for req in chat["requests"]:
        if not isinstance(req, dict):
            continue
        when = parse_time(req.get("timestamp"))
        message = req.get("message") if isinstance(req.get("message"), dict) else {}
        text = message.get("text") if isinstance(message.get("text"), str) else ""
        variables = (req.get("variableData") or {}).get("variables") if isinstance(req.get("variableData"), dict) else []
        images = sum(1 for v in variables or [] if isinstance(v, dict) and
                     (v.get("kind") == "image" or str(v.get("mimeType", "")).startswith("image/")))
        if images or not is_system_text(text):
            s.prompts.append(Prompt(when, typed_text(text), images))
        if req.get("modelId"):
            models[str(req["modelId"])] += 1
        timings = (req.get("result") or {}).get("timings") if isinstance(req.get("result"), dict) else None
        if when and isinstance(timings, dict) and isinstance(timings.get("totalElapsed"), (int, float)):
            s.times.append(when + dt.timedelta(milliseconds=timings["totalElapsed"]))
        for part in req.get("response") or []:
            if not isinstance(part, dict):
                continue
            if part.get("kind") == "toolInvocationSerialized":
                s.tool_calls += 1
                tool = str(part.get("toolId") or "")
                source = part.get("source") if isinstance(part.get("source"), dict) else {}
                if source.get("type") == "mcp":
                    s.connectors[f"{source.get('serverLabel') or source.get('label') or 'mcp'}::{tool}"] += 1
                elif tool in HELPER_TOOLS:
                    s.subagents += 1
            elif part.get("kind") == "textEditGroup":
                written.append(_path_of(part.get("uri")))
    s.times = [t for t in s.times if t is not None]
    s.model = most_common(models)
    s.files_written = unique(written)
    return s


def _chat_files():
    """(path, folder) for every chat file VS Code keeps."""
    for user in USER_DIRS:
        for chats in (user / "workspaceStorage").glob("*/chatSessions"):
            folder = _folder(chats.parent)
            for path in chats.iterdir():
                if path.suffix in (".json", ".jsonl"):
                    yield path, folder
        empty = user / "globalStorage" / "emptyWindowChatSessions"
        if empty.is_dir():
            for path in empty.iterdir():
                if path.suffix in (".json", ".jsonl"):
                    yield path, ""


def collect(since: dt.datetime, until: dt.datetime) -> tuple[list[Session], list[str]]:
    """Copilot Chat sessions with at least one typed prompt in since..until, and short notes on what failed."""
    since, until = local(since), local(until)
    found, unread = {}, 0
    for path, folder in _chat_files():
        try:
            if mtime(path) < since:
                continue
            session = _read(path, folder)
        except Exception:                                          # one bad file must not stop the run
            unread += 1
            continue
        if session is None:
            continue
        SEEN_IDS.add(session.id)
        if not keep_in_window(session, since, until):
            continue
        kept = found.get(session.id)                               # .json and .jsonl of the same chat: the fuller
        if kept is None or len(session.prompts) > len(kept.prompts):
            found[session.id] = session
    problems = [f"{unread} Copilot chat file{'s' if unread != 1 else ''} could not be read"] if unread else []
    return sorted(found.values(), key=lambda x: x.start), problems


if __name__ == "__main__":
    import sys
    year = int(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today().year
    got, notes = collect(dt.datetime(year, 1, 1).astimezone(), dt.datetime(year, 12, 31, 23, 59, 59).astimezone())
    print("sessions:", len(got))
    print("prompts:", sum(len(x.prompts) for x in got))
    print("notes:", notes)
