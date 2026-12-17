# Version History

Your year in design, made on your own computer. A year-end recap for designers who work with AI: story
cards, a video with sound, and a summary to post, all built locally from your own agent sessions and git
history. Nothing is uploaded.

## Install

```bash
npx version-history
```

This puts the skill in `~/.agents/skills/version-history`, where Codex, Cursor and Gemini CLI find it,
links it into Claude Code and GitHub Copilot if you have them, and sets up the renderer. Then open your
coding agent in any folder and type `/version-history` (Claude Code, Cursor, Copilot) or
`$version-history` (Codex), or just say "make my Version History".

No coding agent? `npx version-history --make` installs it and makes your recap right away, from your
screenshots, files and git.

## What you need

- A Mac or Windows PC (Windows support is new), ideally with a coding agent: Claude Code, Codex, Cursor, GitHub Copilot or Gemini CLI (without one, use `--make`)
- Node.js 18+ (for `npx`) and Python 3.9+ (on a Mac, `xcode-select --install` adds it; on Windows, python.org)
- Google Chrome or Microsoft Edge (draws the cards). The ffmpeg that makes the video comes with the installer.

## What it reads, and what it doesn't

It counts things in your Claude Code, Cowork, Codex, Cursor, Copilot and Gemini CLI sessions (and the days
you used Antigravity), your own git commits, screenshots and file names, plus the monthly tally of counts it
saved on earlier runs, and turns the counts into cards. It never shows prompt text, file names,
repo or project names: a name guard stops the build if one would reach a card. Your recap lands in
`~/Version History/`, and the files stay on your computer until you choose to share them.

## Update or remove

```bash
npx version-history@latest          # update
npx version-history --make          # make your recap now, no agent needed
npx version-history --uninstall     # remove (your recaps stay)
```

Icons by [Phosphor](https://phosphoricons.com). Type: Quicksand. The 3D stickers are Version History's own.
