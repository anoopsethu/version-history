#!/usr/bin/env node
// Version History installer: puts the skill where coding agents look for skills and sets up the video renderer.
// It reads nothing about the person and sends nothing anywhere; the only network use is npm fetching the renderer.
//
// One real copy lives in ~/.agents/skills/version-history, the shared folder Codex, Cursor and Gemini CLI read.
// Claude Code and GitHub Copilot read only their own folders, so each gets a link to that copy when it's installed.
//
//   npx version-history              install or update
//   npx version-history --uninstall  remove the skill (your recaps and ledger stay where they are)
//   npx version-history --make       install, then make the recap right away, no coding agent needed
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SRC = path.resolve(HERE, "..", "skill");
const VERSION = JSON.parse(fs.readFileSync(path.resolve(HERE, "..", "package.json"), "utf8")).version;
const args = process.argv.slice(2);
const flag = f => args.includes(f);
const dirArg = (() => { const i = args.indexOf("--dir"); return i >= 0 ? args[i + 1] : null; })();
const HOME = os.homedir();
const SHARED = path.join(HOME, ".agents", "skills", "version-history");
const DEST = path.resolve(dirArg || SHARED);
const tilde = p => p.replace(HOME, "~");

const tty = process.stdout.isTTY;
const c = (code, s) => (tty ? `\x1b[${code}m${s}\x1b[0m` : s);
const bold = s => c("1", s), dim = s => c("2", s), green = s => c("32", s), yellow = s => c("33", s), red = s => c("31", s);
const ok = s => console.log(`  ${green("✓")} ${s}`);
const warn = s => console.log(`  ${yellow("!")} ${s}`);
const fail = s => { console.log(`  ${red("✗")} ${s}`); process.exit(1); };
const WIN = process.platform === "win32";
// a program on the PATH, found without a shell (Windows has no `sh`)
const has = cmd => {
  const exts = WIN ? (process.env.PATHEXT || ".EXE;.CMD;.BAT").split(";") : [""];
  return (process.env.PATH || "").split(path.delimiter).some(dir => dir && exts.some(ext => {
    try { return fs.statSync(path.join(dir, cmd + ext)).isFile(); } catch { return false; }
  }));
};
const here = p => fs.existsSync(path.join(HOME, p));
const app = name => ["/Applications", path.join(HOME, "Applications")].some(d => fs.existsSync(path.join(d, name)));
const isLink = p => { try { return fs.lstatSync(p).isSymbolicLink(); } catch { return false; } };
const ours = p => { try { return /^name:\s*version-history\s*$/m.test(fs.readFileSync(path.join(p, "SKILL.md"), "utf8")); } catch { return false; } };

// the agents it works with: how to spot one, the skills folder it needs a link in (none = reads ~/.agents/skills), how to start
const AGENTS = [
  { name: "Claude Code", found: here(".claude") || has("claude"), link: ".claude/skills", start: "/version-history" },
  { name: "Codex", found: here(".codex") || has("codex") || app("Codex.app"), link: null, start: "$version-history" },
  { name: "Cursor", found: here(".cursor") || app("Cursor.app"), link: null, start: "/version-history" },
  { name: "GitHub Copilot", found: here(".copilot") || has("copilot") || app("Visual Studio Code.app"), link: ".copilot/skills", start: "/version-history" },
  { name: "Gemini CLI", found: here(".gemini") || has("gemini"), link: null, start: null },
];
const found = AGENTS.filter(a => a.found);
// where links go: the agents that need one, plus the shared folder itself when --dir put the copy elsewhere
const linkPaths = [...(DEST !== SHARED ? [SHARED] : []),
  ...found.filter(a => a.link).map(a => path.join(HOME, a.link, "version-history"))];
// every place an earlier version or this one may have left the skill
const allSpots = [SHARED, ...AGENTS.filter(a => a.link).map(a => path.join(HOME, a.link, "version-history"))];

if (flag("--help") || flag("-h")) {
  console.log(`\n  ${bold("Version History")} ${dim("v" + VERSION)}\n\n  npx version-history              install or update the skill\n  npx version-history --make       install, then make your recap now (no coding agent needed)\n  npx version-history --uninstall  remove it\n  --dir <folder>                   keep the skill somewhere other than ${dim("~/.agents/skills/version-history")}\n`);
  process.exit(0);
}

console.log(`\n  ${bold("Version History")} ${dim("v" + VERSION + " · your year in design, made on your own computer")}\n`);

if (flag("--uninstall")) {
  let removed = 0;
  for (const p of [...new Set([...allSpots, DEST])]) {
    if (isLink(p)) { fs.unlinkSync(p); removed++; }
    else if (ours(p)) { fs.rmSync(p, { recursive: true, force: true }); removed++; }
  }
  removed ? ok("Removed the skill from your coding agents") : warn("The skill isn't installed, nothing to remove.");
  console.log(dim(`    Your recaps (~/Version History) and yearly tally (~/.version-history) are untouched. Delete them yourself if you like.\n`));
  process.exit(0);
}

// ── what this computer has ──
if (WIN) warn("Windows support is new. If anything breaks, tell whoever shared this with you.");
else if (process.platform !== "darwin") warn("Made and tested for macOS and Windows. It may work here, but no promises.");
// Python under any of its usual names (Windows calls it python or py; its python3 is often a Store shortcut)
const pyFound = [["python3"], ["python"], ["py", "-3"]].map(([cmd, ...pre]) => {
  const r = spawnSync(cmd, [...pre, "--version"], { encoding: "utf8" });
  const m = r.status === 0 && /Python (\d+)\.(\d+)(\.\d+)?/.exec(`${r.stdout || ""} ${r.stderr || ""}`);
  return m ? { cmd: [cmd, ...pre].join(" "), maj: +m[1], min: +m[2], v: m[0].split(" ")[1] } : null;
}).find(Boolean);
if (!pyFound) fail(`Python 3 is needed. ${WIN ? `Install it from ${bold("python.org")} (tick "Add to PATH")` : `On a Mac, run ${bold("xcode-select --install")}`}, then try again.`);
if (pyFound.maj < 3 || (pyFound.maj === 3 && pyFound.min < 9)) fail(`Python 3.9 or newer is needed (found ${pyFound.v}).`);
ok(`Python ${pyFound.v}`);
found.length ? ok(`Found ${found.map(a => a.name).join(", ")}`)
  : flag("--make") ? ok("No coding agent found: the recap will come from your screenshots, files and git")
  : warn(`No coding agent found. Run ${bold("npx version-history --make")} to make your recap without one.`);
// a browser to draw the cards with: Chrome, or Edge (on every Windows PC)
const roots = ["PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"].map(k => process.env[k]).filter(Boolean);
const browser = [
  ["Google Chrome", ["/Applications/Google Chrome.app", path.join(HOME, "Applications/Google Chrome.app"), ...roots.map(r => path.join(r, "Google/Chrome/Application/chrome.exe"))]],
  ["Microsoft Edge", ["/Applications/Microsoft Edge.app", ...roots.map(r => path.join(r, "Microsoft/Edge/Application/msedge.exe"))]],
].find(([, spots]) => spots.some(p => fs.existsSync(p)))?.[0] || (has("google-chrome") || has("chromium") ? "Chrome" : "");
browser ? ok(`${browser} found (used to draw the cards)`) : warn("No Chrome or Edge found. The first run will offer to download a small browser to draw the cards.");
ok(has("ffmpeg") ? "ffmpeg found (used for the video)" : "The video's ffmpeg comes with the renderer below");

// ── copy the skill (keeping the renderer from this copy or an earlier install, so updates are quick) ──
const existed = ours(DEST) || allSpots.some(p => !isLink(p) && ours(p));
const oldWithModules = [DEST, ...allSpots].find(p => !isLink(p) && ours(p) && fs.existsSync(path.join(p, "node_modules")));
const parked = oldWithModules ? fs.mkdtempSync(path.join(os.tmpdir(), "vh-")) : null;
if (parked) fs.renameSync(path.join(oldWithModules, "node_modules"), path.join(parked, "node_modules"));
// a real copy an earlier version left in an agent's folder gives way to a link
for (const p of allSpots) if (p !== DEST && !isLink(p) && ours(p)) fs.rmSync(p, { recursive: true, force: true });
fs.rmSync(DEST, { recursive: true, force: true });
fs.mkdirSync(path.dirname(DEST), { recursive: true });
fs.cpSync(SRC, DEST, { recursive: true });
if (parked) { fs.renameSync(path.join(parked, "node_modules"), path.join(DEST, "node_modules")); fs.rmSync(parked, { recursive: true, force: true }); }
ok(`${existed ? "Updated" : "Installed"} the skill in ${tilde(DEST)}`);

// ── link it into the agents that don't read the shared folder ──
for (const p of linkPaths) {
  if (isLink(p)) fs.unlinkSync(p);
  else if (fs.existsSync(p)) { warn(`${tilde(p)} already holds something else, so it was left alone.`); continue; }
  fs.mkdirSync(path.dirname(p), { recursive: true });
  fs.symlinkSync(DEST, p, WIN ? "junction" : "dir");      // a junction needs no admin rights on Windows
}
const reach = found.map(a => a.name);
if (reach.length) ok(`Ready in ${reach.join(", ")}`);

// ── the renderer (draws the cards and records the video); the skill would also do this on its first run ──
if (!flag("--skip-renderer")) {
  process.stdout.write(`  ${dim("…")} Setting up the renderer and its ffmpeg (one time, a minute or two)`);
  // npm is npm.cmd on Windows, which Node only runs through a shell
  const r = spawnSync("npm", ["install", "--omit=dev", "--no-audit", "--no-fund", "--loglevel=error"], { cwd: DEST, encoding: "utf8", shell: WIN });
  process.stdout.write("\r\x1b[2K");
  r.status === 0 ? ok("Renderer ready") : warn("Couldn't set up the renderer now. The skill will try again on its first run.");
}

// ── --make: build the recap now, the same command an agent would run; other build options pass through ──
if (flag("--make")) {
  const own = new Set(["--make", "--skip-renderer"]);
  const pass = args.filter((a, i) => !own.has(a) && a !== "--dir" && args[i - 1] !== "--dir");
  const [cmd, ...pre] = pyFound.cmd.split(" ");
  console.log(`\n  ${bold("Making your Version History.")} ${dim("It takes 2–3 minutes; the video is most of it.")}\n`);
  const r = spawnSync(cmd, [...pre, path.join("scripts", "run.py"), "build", ...pass], { cwd: DEST, stdio: "inherit", shell: WIN });
  if (r.status !== 0) fail(`The build stopped (the reason is above). A coding agent can usually fix it: ask one to ${bold("make my Version History")}.`);
  console.log(`\n  ${dim("Everything was counted on this computer. Nothing was uploaded.")}\n`);
  process.exit(0);
}

// ── how to start it, in the agents this computer has (all of them if none was spotted) ──
const shown = found.length ? found : AGENTS;
const slash = shown.filter(a => a.start === "/version-history").map(a => a.name);
const rows = [
  ...(slash.length ? [[slash.join(", "), "/version-history"]] : []),
  ...shown.filter(a => a.start && a.start !== "/version-history").map(a => [a.name, a.start]),
  ["Any agent", "“make my Version History”"],
];
const w = Math.max(...rows.map(r => r[0].length)) + 3;
console.log(`
  ${bold("Next:")} open your coding agent in any folder and ask for it:

${rows.map(([who, what]) => `      ${dim(who.padEnd(w))}${bold(what)}`).join("\n")}

  It takes 2–3 minutes and lands in ${bold("~/Version History")}.
  ${dim("No agent? Run")} ${bold("npx version-history --make")} ${dim("instead.")}
  ${dim("Everything is counted on this computer. Nothing is uploaded.")}
`);
