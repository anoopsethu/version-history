"""Cursor agent conversations ("composers").

Reads, read-only:
  ~/Library/Application Support/Cursor/User/globalStorage/state.vscdb     Cursor's SQLite store, opened read-only
      table cursorDiskKV:
        composerData:<conversation id>         the conversation: "createdAt", "lastUpdatedAt", "modelConfig",
                                               "workspaceIdentifier", "fullConversationHeadersOnly" (its messages in
                                               order: {"bubbleId", "type"}; type 1 is the person, 2 the agent), and
                                               "subagentInfo" {"parentComposerId"} when a helper agent ran it.
                                               Older conversations keep their messages inline under "conversation".
        bubbleId:<conversation id>:<bubble>    one message (all of a conversation's stay stored, also when the
                                               header list above has been cut short after a summary; a tool call is
                                               stored again as it runs, under one "toolCallId"): "type", "text",
                                               "createdAt", "images",
                                               "context" {"selectedImages"}, "modelInfo" {"modelName"},
                                               "isSimulatedMsg" (Cursor wrote it, not the person), "turnDurationMs"
                                               on the agent's last message of a turn (newer agent messages carry no
                                               time of their own), and for the agent's tool calls "toolFormerData"
                                               {"name", "params" (JSON text), "toolCallId", "status"}
      table composerHeaders: one row per conversation with "workspaceId", "createdAt", "lastUpdatedAt", "isSubagent"
  ~/Library/Application Support/Cursor/User/workspaceStorage/<workspaceId>/workspace.json   {"folder": file URI}
  ~/.cursor/projects/<folder as a-b-c>/agent-transcripts/<conversation id>/<conversation id>.jsonl
      the agent's own log of the same conversation: {"role": "user" | "assistant", "message": {"content": [...]}},
      text parts and "tool_use" parts ({"name", "input"}). No record times; a user turn carries the time it was sent
      as "<timestamp>Weekday, Month D, YYYY, H:MM AM (UTC+5:30)</timestamp>" before the typed "<user_query>", and
      attached images as one file per line in "<image_files>". Some user turns are only lists Cursor adds (skills,
      subagent models); those aren't prompts.

The database is the record: exact times, the typed text alone, images, tool calls. The transcript repeats a turn
back to back when it is retried and inlines attached context into the text, so it only fills in: typed turns
(those with a "<user_query>") that the database no longer has, as after restoring a checkpoint, and whole
conversations the database doesn't have.
"""
from __future__ import annotations

import collections
import dataclasses
import datetime as dt
import json
import os
import re
import sqlite3
import urllib.parse

from .common import (HOME, PR_TOOL, SEEN_IDS, Prompt, Session, git_commit, is_system_text, pr_create, pr_urls, json_lines, keep_in_window, local,
                     most_common, mtime, parse_time, peak_overlap, skill_from_path, typed_text, unique)

CURSOR = HOME / "Library" / "Application Support" / "Cursor" / "User"
DB = CURSOR / "globalStorage" / "state.vscdb"
WORKSPACES = CURSOR / "workspaceStorage"
PROJECTS = HOME / ".cursor" / "projects"

# tool names, as the database has them and as the transcript has them
WRITES = {"edit_file", "edit_file_v2", "search_replace", "write", "create_file", "delete_file", "apply_patch",
          "Write", "StrReplace", "Delete", "EditNotebook", "ApplyPatch", "MultiEdit", "Edit"}
READS = {"read_file", "read_file_v2", "Read", "ReadFile"}
SHELLS = {"run_terminal_command", "run_terminal_command_v2", "run_terminal_cmd", "Shell"}
HELPERS = {"task", "task_v2", "Task", "Subagent"}
BUILT_IN = ("cursor-",)                                            # tool servers that ship inside Cursor
PATH_KEYS = ("relativeWorkspacePath", "targetFile", "target_file", "path", "file_path", "filePath")
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
SENT_AT = re.compile(r"<timestamp>\s*(?:\w+,\s*)?([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4}),?\s+(\d{1,2}):(\d{2})\s*([AaPp][Mm])?"
                     r"\s*(?:\(([^)]*)\))?\s*</timestamp>")
IMAGE_FILES = re.compile(r"<image_files>([\s\S]*?)</image_files>")
IMAGE_LINE = re.compile(r"\.(?:png|jpe?g|gif|webp|heic|bmp|tiff?)\b", re.I)
OFFSET = re.compile(r"^(?:UTC|GMT)?\s*([+-])(\d{1,2})(?::?(\d{2}))?$", re.I)


@dataclasses.dataclass
class _Conversation:
    id: str
    folder: str = ""
    created: dt.datetime = None
    prompts: list = dataclasses.field(default_factory=list)         # Prompt
    times: list = dataclasses.field(default_factory=list)
    models: collections.Counter = dataclasses.field(default_factory=collections.Counter)
    folders: collections.Counter = dataclasses.field(default_factory=collections.Counter)   # shells' working folders
    tool_calls: int = 0
    written: list = dataclasses.field(default_factory=list)
    skills: collections.Counter = dataclasses.field(default_factory=collections.Counter)
    connectors: collections.Counter = dataclasses.field(default_factory=collections.Counter)
    helper_calls: int = 0
    commit_times: list = dataclasses.field(default_factory=list)
    prs: set = dataclasses.field(default_factory=set)                # pull requests the agent opened
    untimed: int = 0                                                 # prompts whose time was taken from a neighbour
    wrapped: list = dataclasses.field(default_factory=list)          # transcript only: the turn had a <user_query>


# ── small readers ─────────────────────────────────────────────────────────────
def _json(value):
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8", errors="replace")
    if not isinstance(value, str) or not value:
        return None
    try:
        return json.loads(value)
    except ValueError:
        return None


def _path_of(uri) -> str:
    """A local path from a file URI or a VS Code URI object."""
    if isinstance(uri, dict):
        return str(uri.get("fsPath") or uri.get("path") or "")
    if isinstance(uri, str) and uri.startswith("file://"):
        return urllib.parse.unquote(urllib.parse.urlparse(uri).path)
    return ""


def _workspace_folders() -> dict:
    """workspace id -> the folder that window had open."""
    out = {}
    for f in WORKSPACES.glob("*/workspace.json"):
        data = _json(f.read_text(encoding="utf-8", errors="replace")) if f.is_file() else None
        if not isinstance(data, dict):
            continue
        folder = _path_of(data.get("folder"))
        if not folder and data.get("workspace"):                  # a saved multi-folder workspace: where its file is
            folder = os.path.dirname(_path_of(data.get("workspace")))
        if folder:
            out[f.parent.name] = folder
    return out


def _decode_folder(name: str, budget=400) -> str:
    """~/.cursor/projects/ names each folder by its path with / and . turned into -. Find the folder that is."""
    parts = [p for p in name.split("-") if p]
    calls = [0]

    def walk(base, i):
        if i == len(parts):
            return base
        calls[0] += 1
        if calls[0] > budget:
            return None
        try:
            entries = os.listdir(base)
        except OSError:
            return None
        flat = collections.defaultdict(list)
        for e in entries:
            flat[re.sub(r"[^A-Za-z0-9]+", "-", e).strip("-")].append(e)
        for j in range(len(parts), i, -1):                         # the longest matching name first
            for e in flat.get("-".join(parts[i:j]), []):
                got = walk(os.path.join(base, e), j)
                if got:
                    return got
        return None

    return walk(os.sep, 0) or ""


def _sent_at(text: str):
    """The time Cursor stamped on a typed message in its transcript, or None."""
    m = SENT_AT.search(text or "")
    if not m:
        return None
    month, day, year, hour, minute, half, zone = m.groups()
    if month.lower() not in MONTHS:
        return None
    hour = int(hour) % 12 + (12 if half and half.lower() == "pm" else 0) if half else int(hour)
    try:
        stamp = dt.datetime(int(year), MONTHS[month.lower()], int(day), hour, int(minute))
    except ValueError:
        return None
    zone = (zone or "").strip()
    off = OFFSET.match(zone)
    if off:
        sign, hh, mm = off.groups()
        delta = dt.timedelta(hours=int(hh), minutes=int(mm or 0))
        stamp = stamp.replace(tzinfo=dt.timezone(-delta if sign == "-" else delta))
    elif zone.upper() in ("UTC", "GMT", "Z"):
        stamp = stamp.replace(tzinfo=dt.timezone.utc)
    return local(stamp)                                            # any other zone name: taken as this computer's


def _tool(conv: _Conversation, name: str, args: dict, when, failed: bool = False, result=None) -> None:
    """Count one tool call, from either source."""
    conv.tool_calls += 1
    if result and (name in SHELLS and pr_create(args.get("command")) or PR_TOOL.search(name + " " + str(args.get("toolName") or ""))):
        conv.prs |= pr_urls(result)
    if name.lower().startswith("mcp") or name == "CallMcpTool":
        listed = args.get("tools") if isinstance(args.get("tools"), list) else []
        first = listed[0] if listed and isinstance(listed[0], dict) else {}
        server = first.get("serverName") or args.get("server") or args.get("serverIdentifier") or re.sub(r"^mcp[-_]", "", name)
        tool = first.get("name") or args.get("toolName") or ""
        if not str(server).startswith(BUILT_IN):                  # Cursor's own browser and app controls aren't connectors
            conv.connectors[f"{server}::{tool}"] += 1
    elif name in WRITES:
        target = next((args[k] for k in PATH_KEYS if isinstance(args.get(k), str) and args[k]), "")
        if target:
            conv.written.append(target)
    elif name in READS:
        skill = skill_from_path(next((args[k] for k in PATH_KEYS if isinstance(args.get(k), str)), ""))
        if skill:
            conv.skills[skill] += 1
    elif name in SHELLS:
        if when and git_commit(args.get("command")):
            conv.commit_times.append(when)
        cwd = args.get("cwd") or args.get("working_directory")
        if isinstance(cwd, str) and cwd.startswith(os.sep):
            conv.folders[cwd] += 1
    elif name in HELPERS and not failed:
        conv.helper_calls += 1


def _fill_times(conv: _Conversation) -> None:
    """A prompt with no time takes the nearest timed prompt's, the next one first (a reply follows a question)."""
    known = [p.when for p in conv.prompts]
    for i, p in enumerate(conv.prompts):
        if p.when is not None:
            continue
        after = next((t for t in known[i + 1:] if t is not None), None)
        before = next((t for t in reversed(known[:i]) if t is not None), None)
        p.when = after or before or conv.created
        if p.when is not None:
            conv.untimed += 1


# ── the database ──────────────────────────────────────────────────────────────
def _connect(path) -> sqlite3.Connection:
    try:
        con = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=10)
        con.execute("select 1 from cursorDiskKV limit 1")
        return con
    except sqlite3.Error:                                         # locked mid-write: read the file as it stands
        return sqlite3.connect(f"{path.as_uri()}?immutable=1", uri=True, timeout=10)


def _from_database(since: dt.datetime, folders: dict):
    """({id: conversation}, {parent id: [(start, end) of each helper agent]}) from state.vscdb."""
    convs, helpers = {}, collections.defaultdict(list)
    if not DB.is_file():
        return convs, helpers
    con = _connect(DB)
    try:
        headers = {}
        try:
            for cid, wid, created, updated, sub in con.execute(
                    "select composerId, workspaceId, createdAt, lastUpdatedAt, isSubagent from composerHeaders"):
                headers[cid] = (wid, parse_time(created), parse_time(updated), bool(sub))
        except sqlite3.Error:                                      # older Cursor: no headers table
            pass
        rows = con.execute("select key, value from cursorDiskKV where key >= 'composerData:' and key < 'composerData;'")
        for key, value in rows:
            data = _json(value)
            if not isinstance(data, dict):
                continue
            cid = str(data.get("composerId") or key.split(":", 1)[1])
            wid, h_created, h_updated, h_sub = headers.get(cid, (None, None, None, False))
            created = parse_time(data.get("createdAt")) or h_created
            updated = h_updated or parse_time(data.get("lastUpdatedAt")) or parse_time(data.get("conversationCheckpointLastUpdatedAt"))
            info = data.get("subagentInfo") if isinstance(data.get("subagentInfo"), dict) else None
            if info or h_sub:
                parent = (info or {}).get("parentComposerId")
                if parent:
                    helpers[str(parent)].append((created, updated or created))
                continue
            order = data.get("fullConversationHeadersOnly") or []      # can be empty while messages are stored
            inline = data.get("conversation") or []
            if updated and updated < since:
                continue                                           # finished before the window
            if inline:
                bubbles = {b.get("bubbleId"): b for b in inline if isinstance(b, dict)}
                order = order or [{"bubbleId": b.get("bubbleId"), "type": b.get("type")} for b in inline if isinstance(b, dict)]
            else:
                bubbles = {}
                for bkey, bvalue in con.execute("select key, value from cursorDiskKV where key >= ? and key < ?",
                                                (f"bubbleId:{cid}:", f"bubbleId:{cid};")):
                    b = _json(bvalue)
                    if isinstance(b, dict):
                        bubbles[bkey.rsplit(":", 1)[-1]] = b
            SEEN_IDS.add(cid)
            conv = _Conversation(id=cid, created=created)
            ident = data.get("workspaceIdentifier") if isinstance(data.get("workspaceIdentifier"), dict) else {}
            repos = [r.get("repoPath") for r in data.get("trackedGitRepos") or [] if isinstance(r, dict)]
            conv.folder = folders.get(wid or ident.get("id"), "") or _path_of(ident.get("uri")) or next((r for r in repos if r), "")
            # the header list can be cut short (after a summary, or an edited message starts a new branch) while
            # every message stays stored: listed ones in their order first, then the rest by time
            # every message stays stored: listed ones in their order first, then the rest by time. Stored copies of
            # one tool call (it is saved again as it runs) share its toolCallId and are counted once.
            listed = {h.get("bubbleId"): h for h in order if isinstance(h, dict) and h.get("bubbleId") in bubbles}
            rest = sorted((bid for bid in bubbles if bid not in listed), key=lambda bid: str(bubbles[bid].get("createdAt") or ""))
            calls_seen, typed_seen, turn_start = set(), set(), None
            for bid in list(listed) + rest:
                b, head = bubbles[bid], listed.get(bid, {})
                when = parse_time(b.get("createdAt")) or parse_time(head.get("createdAt"))
                if when:
                    conv.times.append(when)
                ms = b.get("turnDurationMs")
                if bid in listed and turn_start and isinstance(ms, (int, float)) and 0 < ms < 86_400_000:
                    conv.times.append(turn_start + dt.timedelta(milliseconds=ms))    # when the agent's turn ended
                if b.get("type") == 1:
                    turn_start = when if bid in listed else turn_start
                    model = (b.get("modelInfo") or {}).get("modelName") if isinstance(b.get("modelInfo"), dict) else None
                    if model:
                        conv.models[str(model)] += 1
                    if b.get("isSimulatedMsg"):
                        continue
                    text = b.get("text") if isinstance(b.get("text"), str) else ""
                    if b.get("createdAt"):
                        if (text, b["createdAt"]) in typed_seen:              # the same message stored twice
                            continue
                        typed_seen.add((text, b["createdAt"]))
                    context = b.get("context") if isinstance(b.get("context"), dict) else {}
                    images = max(len(b.get("images") or []), len(context.get("selectedImages") or []))
                    if images or not is_system_text(text):
                        conv.prompts.append(Prompt(when, typed_text(text), images))
                elif isinstance(b.get("toolFormerData"), dict):
                    call = b["toolFormerData"]
                    if call.get("toolCallId"):
                        if call["toolCallId"] in calls_seen:
                            continue
                        calls_seen.add(call["toolCallId"])
                    args = _json(call.get("params")) if not isinstance(call.get("params"), dict) else call["params"]
                    _tool(conv, str(call.get("name") or ""), args if isinstance(args, dict) else {}, when,
                          failed=call.get("status") in ("error", "cancelled"), result=call.get("result"))
            if not conv.models:
                config = data.get("modelConfig") if isinstance(data.get("modelConfig"), dict) else {}
                if config.get("modelName"):
                    conv.models[str(config["modelName"])] += 1
            if conv.prompts:
                convs[cid] = conv
    finally:
        con.close()
    return convs, helpers


# ── the transcripts ───────────────────────────────────────────────────────────
def _read_transcript(path, folder_name: str) -> _Conversation:
    conv = _Conversation(id=path.stem, folder=folder_name)
    for rec in json_lines(path):
        role = rec.get("role")
        content = (rec.get("message") or {}).get("content") if isinstance(rec.get("message"), dict) else None
        if not isinstance(content, list):
            continue
        if role == "user":
            raw = "\n".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text"
                            and isinstance(p.get("text"), str))
            images = sum(1 for block in IMAGE_FILES.findall(raw) for line in block.splitlines() if IMAGE_LINE.search(line))
            if not images and is_system_text(raw):
                continue
            when = _sent_at(raw)
            if when:
                conv.times.append(when)
            conv.prompts.append(Prompt(when, typed_text(raw), images))
            conv.wrapped.append("<user_query>" in raw)
        elif role == "assistant":
            for part in content:
                if isinstance(part, dict) and part.get("type") == "tool_use":
                    args = part.get("input") if isinstance(part.get("input"), dict) else {}
                    _tool(conv, str(part.get("name") or ""), args, None)
    return conv


def _from_transcripts(since: dt.datetime):
    """{id: conversation} from the agent transcripts changed since `since`."""
    convs, unread = {}, 0
    names = {}
    paths = list(PROJECTS.glob("*/agent-transcripts/*.jsonl")) + list(PROJECTS.glob("*/agent-transcripts/*/*.jsonl"))
    for path in paths:
        if path.parent.name == "subagents":
            continue
        try:
            if mtime(path) < since:
                continue
            project = path.parents[2].name if path.parent.name != "agent-transcripts" else path.parents[1].name
            if project not in names:
                names[project] = _decode_folder(project)
            conv = _read_transcript(path, names[project])
            SEEN_IDS.add(conv.id)
        except Exception:                                          # one bad file must not stop the run
            unread += 1
            continue
        kept = convs.get(conv.id)                                  # the same chat under two project folders
        if conv.prompts and (kept is None or len(conv.prompts) > len(kept.prompts)):
            convs[conv.id] = conv
    return convs, unread


# ── both ──────────────────────────────────────────────────────────────────────
def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", (text or "").lower()).strip()


def _without_repeats(conv: _Conversation) -> _Conversation:
    """The transcript writes a retried turn again right after itself: keep it once."""
    kept, wrapped, last = [], [], None
    for p, w in zip(conv.prompts, conv.wrapped or [True] * len(conv.prompts)):
        key = (_norm(p.text), p.images)
        if key != last:
            kept.append(p)
            wrapped.append(w)
        last = key
    conv.prompts, conv.wrapped = kept, wrapped
    return conv


def _merge(db: _Conversation | None, tr: _Conversation | None) -> _Conversation:
    if tr is not None:
        tr = _without_repeats(tr)
    if tr is None or db is None:
        return db or tr
    known = [(_norm(p.text), p.when) for p in db.prompts]
    last = None
    for p, wrapped in zip(tr.prompts, tr.wrapped):
        words = _norm(p.text)
        same = next((when for k, when in known if k and words and (k == words or k in words or words in k)), False)
        if same is not False:                                      # the database has this one (its text may be
            last = same or last                                    # shorter: the transcript inlines attachments)
            continue
        if not wrapped or not words:
            continue
        if p.when is None and last is not None:
            p.when = last
            db.untimed += 1
        db.prompts.append(p)
        if p.when:
            db.times.append(p.when)
        last = p.when or last
    db.folder = db.folder or tr.folder
    db.prs |= tr.prs
    return db


def collect(since: dt.datetime, until: dt.datetime) -> tuple[list[Session], list[str]]:
    """Cursor conversations with at least one typed prompt in since..until, and short notes on what failed."""
    since, until = local(since), local(until)
    problems = []
    try:
        from_db, helpers = _from_database(since, _workspace_folders())
    except Exception as exc:                                       # a database that can't be read: use transcripts
        from_db, helpers = {}, {}
        problems.append(f"Cursor's chat database could not be read ({exc.__class__.__name__})")
    from_tr, unread = _from_transcripts(since)
    if unread:
        problems.append(f"{unread} Cursor transcript file{'s' if unread != 1 else ''} could not be read")
    sessions = []
    for cid in set(from_db) | set(from_tr):
        conv = _merge(from_db.get(cid), from_tr.get(cid))
        _fill_times(conv)
        spans = helpers.get(cid, [])
        s = Session(tool="Cursor", id=cid, project=conv.folder or most_common(conv.folders), prompts=conv.prompts,
                    times=conv.times or ([conv.created] if conv.created else []), model=most_common(conv.models),
                    subagents=max(len(spans), conv.helper_calls), files_written=unique(conv.written),
                    skills_run=conv.skills, connectors=conv.connectors, tool_calls=conv.tool_calls,
                    commit_times=conv.commit_times, peak_parallel=peak_overlap(spans), prs=conv.prs)
        if conv.untimed:
            s.estimated.add("some prompt times taken from the next message")
        if keep_in_window(s, since, until):
            sessions.append(s)
    return sorted(sessions, key=lambda x: x.start), problems


if __name__ == "__main__":
    import sys
    year = int(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today().year
    got, notes = collect(dt.datetime(year, 1, 1).astimezone(), dt.datetime(year, 12, 31, 23, 59, 59).astimezone())
    print("sessions:", len(got))
    print("prompts:", sum(len(x.prompts) for x in got))
    print("helper agents:", sum(x.subagents for x in got))
    print("notes:", notes)
