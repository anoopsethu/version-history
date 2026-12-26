# Version History

A year-end recap for designers, like a Wrapped for design work, made entirely on your own computer.

It reads how you worked this year (agent sessions, git commits, screenshots, file names) and renders a
story in a fixed, designed template: story cards, summary images, an MP4 and an offline HTML story.
Nothing is uploaded.

## Install

```bash
npx version-history
```

That puts the skill in `~/.agents/skills/version-history` (read by Codex, Cursor and Gemini CLI), links it
into `~/.claude/skills` and `~/.copilot/skills` for Claude Code and GitHub Copilot, and sets up the renderer;
then type `/version-history` in the agent (`$version-history` in Codex), or say "make my Version History". It needs Python 3.9+, Node.js 18+ and Google Chrome or Edge (or Playwright's
Chromium); the video's ffmpeg comes with the renderer (`ffmpeg-static`). Mac and Windows (Windows is new). Working on the skill itself: `npm install` here, then
`python3 scripts/run.py doctor`.

## Use

```bash
python3 scripts/run.py build                 # this year (in January, last year), into ~/Version History/<year>
python3 scripts/run.py build --no-video      # faster
python3 scripts/run.py build --hide manners,just
python3 scripts/run.py build --sample        # the sample deck, no personal data
```

## How it works

| Layer | File | Job |
| --- | --- | --- |
| Collect | `scripts/collect/*.py` | Read local sources, read-only. Prompt text stays in memory. |
| Count | `scripts/metrics.py` | Turn sessions, git and files into numbers. Words are counted only from a fixed list. |
| Discover | `scripts/discover.py` | Detectors for unusual patterns no card covers, ranked by surprise; the top two become extra cards. |
| Pick | `scripts/deck.py` | Choose the cards that have real data, fill fixed copy, pick a persona and badges. Checks every card against a copy budget. |
| Guard | `scripts/guard.py` | Fail the build if any repo, folder or project name reaches a card. |
| Shape | `scripts/simple.py` | Turn each picked card into a story card: its 3D object, number, line and joke. |
| Draw | `template/story.html` | The locked design. One HTML file: player, card, summary and video modes. |
| Render | `scripts/render.mjs` | Headless browser → PNGs, MP4 (frame by frame, so every run is identical). |

### Sources

| Source | Where | Notes |
| --- | --- | --- |
| Claude Code | `~/.claude/projects` | Deleted after `cleanupPeriodDays` (30 by default). A forked session's copied history counts once |
| Cowork | `~/Library/Application Support/Claude/local-agent-mode-sessions` | Same log format as Claude Code, kept in the app's sandbox |
| Codex | `~/.codex/sessions`, `~/.codex/archived_sessions` | Prompts are the typed `user_message` events; `.zst` and `.gz` files are read too |
| Cursor | Cursor's `state.vscdb` (opened read-only), `~/.cursor/projects/*/agent-transcripts` | The database gives prompts, times, images and tool calls; transcripts fill in typed turns the database no longer has |
| Copilot Chat | VS Code (also Insiders, VSCodium) `workspaceStorage/*/chatSessions`, `globalStorage/emptyWindowChatSessions` | `.json` chats and newer `.jsonl` change logs |
| Gemini CLI | `~/.gemini/tmp/*/chats/session-*.json` | Project folder stored only as a hash, so no repo discovery |
| Antigravity | `~/.gemini/antigravity/brain/<id>/*.metadata.json` + file creation times | Chats are encrypted: days used and conversation count only, never prompts or hours |
| Monthly tally | `~/.version-history/ledger` | Version History's own counts per session; used only for sessions whose logs are gone |
| Git | repos found from session folders and common code folders | Your commits only; identity inferred if git has none |
| Files | screenshot folder, `~/Library/Fonts`, names in Documents/Desktop/Downloads | Names and dates only, never contents |

## Privacy

- No network calls. The renderer loads only local files.
- No prompt text, file path, repo or project name is written anywhere or shown on a card.
- `.data/` in the output folder (counts, deck) is owner-only.
- The monthly tally in `~/.version-history/ledger` holds counts per session, no text. Delete it any time.

## Design

Every inside card is the same four things on one centre line: one of our own 3D objects as a die-cut sticker
(white border traced at load by `stickerize`), what the number is, the number, one line of context, and the
joke in a white speech bubble whose tail points at a small Version History logo at the bottom. The logo holds
still while the cards change. Each card is a bold colour (butter, peach, blush, lilac, sky, mint, ink) printed
tone-on-tone with its own object, like gift-wrap. The cover is cobalt: the logo, "Version History", a 2026
pill, six of the person's own stickers and one description ("Asha’s year in design, told in 12,612 prompts.").
The persona is an ID card with one-line badges ("Also known as"); the summary is a sticker board of up to six
stat cards in the bold colours, each printed with its own object.

Type is Quicksand (SIL OFL, `template/fonts`, inlined), bold throughout with slightly tight tracking (`FONTS.quicksand` in the template; `FONT` in `scripts/simple.py` picks the face). Badge and button
icons are Phosphor (MIT, `template/LICENSE-phosphor.txt`). Cards are 960×1920 (1:2); the stills, the summary
story image and the video follow `CARD_WIDTH` in `scripts/simple.py`.

Copy voice: simple English a friend would use, written first for designers in India. Short sentences,
no idioms or wordplay that needs native-speaker nuance, and jokes from everyday office and home life
(chai breaks, appraisals, the family WhatsApp group). Say "AI" rather than "agents" unless the card is
about agents. Indian English spelling (colour, favourite). Most cards have two or three punchlines picked
by a hash of the person's name, so two people with the same numbers still get different jokes.

The 3D stickers are Version History's own set of 48 (`template/illustrations`), made with ChatGPT's image generation
from one shared style brief, so they need no credit line (`SHOW_CREDIT` in `scripts/simple.py` stays off). The brief and
the tools that cut and trim them are in `../explorations/stickers`.

### Motion, sound and the player

- No sliding between cards. Every element enters on its own (stickers are pasted: they arrive a little large
  and lifted, then press flat; text rises; the year pill and badges pop), holds, then leaves; the next card
  opens in a soft circle from where its sticker lands. An animated card does not animate what is inside it,
  and only the outermost pieces leave. Cards hold for about 3.6 s in the video.
- The video has sound: `scripts/audio.py` synthesises a marimba-and-bells jingle, a sticky slap for each
  sticker (timed to the frame it touches the card, `HIT`), a pop for each badge and a soft whoosh between
  cards, from sine waves and noise only, so there are no audio files to license. Mixed to -16 LUFS.
- The player sits on a dark page with a soft glow in the current card's colour. Click the card's sides or use
  the keys (one line of hints under the card: ← → Move, Space Pause, R Replay, M Mute, F Full screen; A still
  turns animations off, from the card's controls or the key, without a hint of its own). To the right, centred on the
  card: Share, Save video, Save image, Pause/Play, Replay; on narrow screens they become a row under the card.
  A small ring shows while the deck loads.
- After rendering, `embed_media` in `scripts/run.py` puts the caption (long, plus a short one for X, Threads and Bluesky), summary image,
  both videos (9:16 and 16:9) and every card as a JPEG in both shapes inside the HTML (about 45 MB), so Save and Share work from that one file and nothing is uploaded. Share opens a menu of sites;
  opening it copies the summary image to the clipboard, and picking a site waits for that copy to finish, saves the
  image to Downloads once (some post boxes don't take a pasted image: LinkedIn's ignores it, so the toast after picking it says to
  attach the image from Downloads; on X, pasting works) and opens the site's post box with the caption.
- Performance: keep inline images out of CSS custom properties (the wallpaper uses generated per-icon rules)
  and keep per-card variables off `<body>`; either made the player freeze for a second at each card.

## Distribution

- `npx version-history` installs one copy in `~/.agents/skills/version-history` and links it into the agents
  that only read their own folder (Claude Code, GitHub Copilot), then sets up the renderer once. It moves an
  older install out of `~/.claude/skills` and keeps its renderer. The installer is `npm/bin/install.mjs`
  (checks Python under any of its names, the coding agents present, Chrome or Edge; no shell needed, so it runs
  on Windows; links are junctions there; `--uninstall`, `--dir`). The story player has live sound (synthesised in
  the page, same jingle and sticker sounds as the video) with a Sound button and the M key.
- `npx version-history --make` installs the same way, then runs the build itself (for people without a coding agent;
  other build options such as `--name` pass through).
- `python3 scripts/pack.py` assembles `dist/npm` (installer + a trimmed copy of the skill, no node_modules or
  brand explorations) and makes `dist/version-history-<version>.tgz`. Published on npm as `version-history`
  (0.1.0, account `anoopsethu`, 2FA on). For a new release: bump `version` in `package.json`, repack, then
  `cd dist/npm && npm publish` and approve the two-step check in the browser.
  Test a build without publishing: `npx --package dist/version-history-<version>.tgz version-history`.
- `landing/` is the landing page: one screen on desktop, static (`index.html` + `assets/`: the Quicksand font, the
  rocket pattern tile and four stickers). The tower of feature blobs runs on a small physics script inside the page
  (springs, drag and throw, a jelly stage), with a still fallback for reduced motion. Easter eggs: ⌘Z (or a click on
  the logo) rewinds the headline through old drafts and ⌘⇧Z brings it back, and each version brings another card of
  the logo to the front (undo tucks the front card behind, redo lifts the back one over; the latest version is the usual logo); a line above the title shows only late at
  night, on 31 December and in the first week of January (from the visitor's own clock; `?clock=2026-12-31T18:00`
  previews one); the copy tooltip says something new each time; knocking a blob pops; a note waits in the console.
  `404.html` is the not-found page ("This page was deleted in v2."). An older, longer landing page is kept in
  `../archive/landing-full`, not used.
- The landing page is live at https://versionhistory.design (Cloudflare, static assets served by a Worker, no
  workers.dev address). `deploy/wrangler.jsonc` points at `landing/`; to update the site, run `npx wrangler deploy`
  from `deploy/` while signed in to the Cloudflare account that holds the domain.

