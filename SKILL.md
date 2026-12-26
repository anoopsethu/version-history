---
name: version-history
description: Make a designer's year-end recap ("Version History", like a Wrapped for design work) from their own computer. It reads agent sessions (Claude Code, Cowork, Codex, Cursor, Copilot, Gemini CLI, Antigravity), git commits, screenshots and file names, then renders story cards, summary images, an MP4 and an offline HTML story in a fixed design. Use when someone types /version-history or $version-history, asks to make their Version History, or asks for their year in design, their design wrapped, a year-end recap, or a shareable summary of how they worked this year. Everything stays local; nothing is uploaded.
---

# Version History

A year-end recap for designers. The look is fixed; only the numbers change. Everything is computed on
this computer and nothing is uploaded.

The work is split in three, and that split is the point of this skill:
- **Scripts count.** `scripts/run.py` reads the sources and computes every number.
- **The deck builder picks.** `scripts/deck.py` decides which cards qualify and fills fixed copy.
- **The template draws.** `template/story.html` is locked. Never edit it during a run.

**You never read raw session logs, prompts or file names yourself**, and never write card text. You
run the scripts, gather connector counts if asked, and show the person the result.

## Run it

Run every command from this skill's folder (the one that holds this SKILL.md); the paths below are
relative to it. On Windows, Python is usually `python` or `py -3`, not `python3`: use whichever
answers `--version`. The skill works the same in any coding agent (Claude Code, Codex, Cursor, Copilot,
Gemini CLI). The build reads the agent tools' own session logs in the home folder (Cursor's chat
database read-only), writes to `~/Version History` and starts
Chrome to draw the cards, so if your agent runs commands in a sandbox, ask the person to let the build
run outside it.

1. **Check the machine** (first time only):
   ```bash
   python3 scripts/run.py doctor
   ```
   If the renderer isn't installed, run `npm install` in the skill folder (it needs Node.js). It uses
   Google Chrome when present, otherwise `npx playwright install chromium` (about 150 MB: ask before
   downloading). The video's ffmpeg comes with the renderer (the `ffmpeg-static` package); a system ffmpeg
   is used instead when there is one. On Windows, Microsoft Edge works when Chrome isn't installed.

2. **Optional: connector counts.** If the person has work connectors (Figma, Linear, Jira, Slack,
   Calendar) and asks for them, gather **counts only** and write them to a temp JSON file, then pass
   `--extras <file>`. Allowed keys: `figma_comments`, `figma_files`, `meeting_hours`, `tickets_closed`,
   `slack_messages`, `pull_requests` (pull requests they opened this year, e.g. from a GitHub connector or
   `gh search prs --author=@me --created=<year>-01-01..<year>-12-31 --json url --limit 1000`, counted). Never put
   a file, repo, project, channel, person or client name in it.

3. **Build:**
   ```bash
   python3 scripts/run.py build
   ```
   Useful options: `--name <first name>`, `--anonymous`, `--hide id,id`, `--year 2026`, `--out <folder>`.
   In January the build recaps the year that just ended, so leave `--year` out unless the person asks for another year.
   It takes 2–3 minutes (the video is most of it). Run it in the background if your tool times out
   sooner, but never add `--no-video` to save time: the video carries the sound and the story's
   Save video button, so skip it only when the person asks for no video. If the build says the video
   was skipped, tell the person why in one line.

4. **Show the result.** The build opens the story (`Version-History-<year>.html`) in the person's browser
   by itself the moment it's ready, so they can play it right away (`--no-open` skips that). Keep your
   reply short and warm: say the story is open, give the folder path, and one line of highlights (the
   headline counts and the persona). Then offer to hide cards, naming the card ids in one line. Don't walk
   through every file or repeat the numbers card by card; it's all in the story. To change cards without
   reading everything again, rebuild with `--hide id,id --from-metrics`.

## What the person gets

In `~/Version History/<year>/` (or `--out`):

| File | Use |
| --- | --- |
| `Version-History-<year>.html` | The tap-through story. One file, works offline, safe to send. It carries its own video, summary image and caption, with Share / Save buttons beside the card |
| `stories/NN-<id>.png` (960×1920), `stories-wide/NN-<id>.png` (1920×1080) | Each card: stories, or 16:9 for LinkedIn carousels and slides. The story's Save image button saves one card or all of them (a ZIP) |
| `summary-wide.png` (1920×1080, shared from the story on a laptop), `summary-story.png` (960×1920), `summary-portrait.png` (1080×1350), `summary-square.png` | The post |
| `version-history.mp4` (960×1920) and `version-history-wide.mp4` (1920×1080), both with sound | Reels, Stories, Shorts; LinkedIn, YouTube, X. The story's Save video button offers both |
| `overview.png` | Every card on one sheet, for review |
| `caption.txt` | Post text to paste: a long version (LinkedIn, WhatsApp) that opens in the persona's voice and dares people to beat the person's funniest number, then a short one for X, Threads and Bluesky |

`.data/` holds the counts and the deck as JSON for re-renders. It is private (owner-only) and is not
for sharing.

## Privacy rules (always)

- Nothing leaves the computer. Don't upload, publish or attach the outputs anywhere unless the person
  asks you to send a specific file somewhere specific.
- Never show or repeat prompt text, file paths, repo names, project names or client names, including
  in your own messages. Talk about counts only.
- The name guard (`scripts/guard.py`) fails the build if a repo, folder, skill or project name reaches
  any card. If it fails, tell the person which card ids matched and rebuild with `--hide`. Never
  weaken or bypass the guard.
- The build saves a monthly tally of counts (no text, no paths) in `~/.version-history/ledger/`, so
  next year's recap can reach back after the agent tools delete their logs; it is the only tally the build
  reads back. Mention it once. The person
  can delete the folder any time, or build with `--no-ledger`.
- If the person uses Claude Code: it keeps sessions for `cleanupPeriodDays` (30 by default). If `doctor` shows less than 120,
  you may offer to raise it in `~/.claude/settings.json` so next year's recap covers more. Change it only
  after the person says yes, and say that it keeps full session logs on disk for longer.

## Discoveries

Besides the curated cards, the build runs detectors for unusual patterns (`scripts/discover.py`)
and adds the top one or two as extra cards. They follow the same rules: code computes the
numbers, copy is fixed, only safe facts are kept. Don't write extra discovery text yourself; if the
person wants a new kind of discovery, add a detector (see `references/cards.md`).

## When data is thin

Cards only appear when their data is real and big enough to be interesting, so a light agent user gets
a shorter deck (cover, a few craft cards from screenshots, file names and git, persona, summary). That's
expected. Don't invent numbers or pad the deck.

## Changing the design

The template is versioned per year (`template/story.html`). Changes to the look belong in the skill's
source, reviewed like code, never made during someone's run. `python3 scripts/run.py build --sample`
renders the built-in sample deck with no personal data, for design work.

## The look

Every inside card is one 3D sticker, what the number is, the number, one line of context, and the joke in a
speech bubble that points at the Version History logo, centred on a bold colour printed with its own object.
Type is Quicksand. The template, fonts, objects and badge icons live in `template/` (`story.html`, `fonts`,
`illustrations`, `badge-icons.json`), and `scripts/simple.py` shapes each card and maps it to an object. Add an
object by putting its WebP in `template/illustrations` and naming it in `ICON` there.

**The objects.** The 3D stickers are Version History's own, made for this skill in one shared style, so no
credit line is needed. A new object has to match them: make it from the same brief (see
`template/illustrations/CREDITS.md`), never take one from an icon site.
