"""Craft signals from file names on this computer: screenshots, fonts, and files called "final".

Reads folder listings and file dates only: never file contents. Names are counted, never kept.
Each folder is read with a time limit, so a macOS permission prompt can't stall the run.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import os
import pathlib
import re
import subprocess
import threading

from .common import HOME

SHOT = re.compile(r"^(screen ?shot|screenshot|cleanshot|capture d.écran|bildschirmfoto|captura de pantalla|schermafbeelding|skärmavbild|snímek)", re.I)
FINAL = re.compile(r"final", re.I)
FINAL_EXTRA = re.compile(r"(v\d+|copy|\(\d+\)|new|real|latest|updated|_\d+\b|again|actual)", re.I)
SKIP = {"node_modules", "Library", ".Trash", ".git", "Pods", "build", "dist", "__pycache__", "venv", ".venv"}


@dataclasses.dataclass
class FileStats:
    screenshots: int = 0
    screenshot_months: dict = dataclasses.field(default_factory=dict)
    screenshot_days: dict = dataclasses.field(default_factory=dict)    # "YYYY-MM-DD" -> screenshots
    fonts_added: int = 0
    finals: int = 0
    finals_extra: int = 0          # "final" plus v2 / copy / (1) / new ...
    worst_final_depth: int = 0     # most "final"s in one name
    checked: list = dataclasses.field(default_factory=list)


def _born(st) -> dt.datetime:
    t = getattr(st, "st_birthtime", None) or st.st_mtime
    return dt.datetime.fromtimestamp(t)


def _timed(fn, seconds=20):
    box = {}
    def run():
        try:
            box["v"] = fn()
        except Exception as exc:     # a folder we can't read is skipped
            box["e"] = exc
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(seconds)
    return box.get("v")


def screenshot_folder() -> pathlib.Path:
    try:
        out = subprocess.run(["defaults", "read", "com.apple.screencapture", "location"], capture_output=True, text=True, timeout=5).stdout.strip()
        if out:
            return pathlib.Path(os.path.expanduser(out))
    except (OSError, subprocess.TimeoutExpired):
        pass
    return HOME / "Desktop"


def _shots(folders, year):
    count, months, days, seen = 0, {}, {}, set()
    for folder in folders:
        if not folder.is_dir():
            continue
        for entry in os.scandir(folder):
            if not entry.is_file() or not SHOT.match(entry.name) or entry.path in seen:
                continue
            seen.add(entry.path)
            born = _born(entry.stat())
            if born.year == year:
                count += 1
                months[born.month] = months.get(born.month, 0) + 1
                key = born.date().isoformat()
                days[key] = days.get(key, 0) + 1
    return count, months, days


def _fonts(year):
    n = 0
    for folder in (HOME / "Library" / "Fonts",):
        if folder.is_dir():
            for entry in os.scandir(folder):
                if entry.is_file() and _born(entry.stat()).year == year:
                    n += 1
    return n


def _finals(roots, year, budget=250_000):
    total = extra = worst = 0
    visited = 0
    for root in roots:
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP and not d.startswith(".")]
            for name in filenames:
                visited += 1
                if visited > budget:
                    return total, extra, worst
                if not FINAL.search(name):
                    continue
                try:
                    born = _born(os.stat(os.path.join(dirpath, name)))
                except OSError:
                    continue
                if born.year != year:
                    continue
                total += 1
                if FINAL_EXTRA.search(name) or len(FINAL.findall(name)) > 1:
                    extra += 1
                worst = max(worst, len(FINAL.findall(name)))
    return total, extra, worst


def collect(year: int):
    stats = FileStats()
    problems = []
    shot_dirs = [screenshot_folder(), HOME / "Desktop", HOME / "Desktop" / "Screenshots", HOME / "Pictures" / "Screenshots",
                 HOME / "Pictures", HOME / "Downloads"]
    r = _timed(lambda: _shots(shot_dirs, year))
    if r is None:
        problems.append("files: could not read the screenshot folder")
    else:
        stats.screenshots, stats.screenshot_months, stats.screenshot_days = r
    r = _timed(lambda: _fonts(year), 10)
    stats.fonts_added = r or 0
    r = _timed(lambda: _finals([HOME / "Documents", HOME / "Desktop", HOME / "Downloads"], year), 60)
    if r is None:
        problems.append("files: file-name scan took too long and was skipped")
    else:
        stats.finals, stats.finals_extra, stats.worst_final_depth = r
    return stats, problems


if __name__ == "__main__":
    s, p = collect(dt.date.today().year)
    print("screenshots:", s.screenshots, "| fonts added:", s.fonts_added, "| 'final' files:", s.finals,
          "| final+v2/copy:", s.finals_extra, "| most finals in one name:", s.worst_final_depth)
    print("problems:", p)
