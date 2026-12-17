"""Build the npm package that installs this skill: `npx version-history`.

    python3 scripts/pack.py            assemble dist/npm and make the .tgz (npm pack)
    python3 scripts/pack.py --no-tgz   only assemble dist/npm

The package carries the installer (npm/bin/install.mjs) and a copy of the skill. It leaves out what
only matters while designing it: node_modules (the installer fetches the renderer), caches and any built recap. Publishing is a separate, manual step:
`cd dist/npm && npm publish`.
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST = ROOT / "dist" / "npm"
SKILL_PARTS = ["SKILL.md", "README.md", "scripts", "template", "references"]   # package.json is written trimmed below
SKIP = {"node_modules", "__pycache__", ".DS_Store", ".data", "dist"}
SKIP_FILES = {"pack.py"}                      # the packer itself is not part of the installed skill


def chosen_font() -> str:
    """The face the cards use (FONT in scripts/simple.py), e.g. "quicksand"."""
    m = re.search(r'^FONT = "([a-z0-9-]+)"', (ROOT / "scripts" / "simple.py").read_text(), re.M)
    return m.group(1) if m else "quicksand"


def copy_skill(dest: pathlib.Path) -> None:
    face = chosen_font()
    def ignore(folder, names):
        skip = [n for n in names if n in SKIP or n in SKIP_FILES or n.endswith(".pyc")]
        if pathlib.Path(folder).name == "fonts":    # ship only the face in use and its licence, not the explorations
            skip += [n for n in names if not (n.startswith(face) or n == f"LICENSE-{face}.txt")]
        return skip
    dest.mkdir(parents=True, exist_ok=True)
    for part in SKILL_PARTS:
        src = ROOT / part
        if src.is_dir():
            shutil.copytree(src, dest / part, ignore=ignore)
        elif src.exists():
            shutil.copy2(src, dest / part)


def main() -> None:
    skill_pkg = json.loads((ROOT / "package.json").read_text())
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "bin").mkdir(parents=True)
    shutil.copy2(ROOT / "npm" / "bin" / "install.mjs", DIST / "bin" / "install.mjs")
    (DIST / "bin" / "install.mjs").chmod(0o755)
    shutil.copy2(ROOT / "npm" / "README.md", DIST / "README.md")
    shutil.copy2(ROOT / "npm" / "LICENSE", DIST / "LICENSE")
    copy_skill(DIST / "skill")
    # the installed skill only needs the renderer; the design-time fonts and icons are already baked into the templates
    (DIST / "skill" / "package.json").write_text(json.dumps({k: v for k, v in skill_pkg.items() if k != "devDependencies"}, indent=2) + "\n")
    pkg = {
        "name": "version-history",
        "version": skill_pkg["version"],
        "description": "Your year of designing with AI, packed into fun story cards. Installs the Version History skill for any AI coding agent, made on your own computer.",
        "keywords": ["design", "designers", "year-in-review", "wrapped", "agent-skill", "claude-code", "codex", "cursor", "copilot", "gemini-cli"],
        "homepage": "https://versionhistory.design",
        "repository": skill_pkg.get("repository"),      # npm's page links to the source
        "bugs": skill_pkg.get("bugs"),
        "license": "MIT",
        "type": "module",
        "bin": {"version-history": "bin/install.mjs"},
        "files": ["bin", "skill", "README.md", "LICENSE"],
        "engines": {"node": ">=18"},
    }
    (DIST / "package.json").write_text(json.dumps(pkg, indent=2) + "\n")
    size = sum(f.stat().st_size for f in DIST.rglob("*") if f.is_file())
    print(f"assembled {DIST.relative_to(ROOT)} ({size / 1e6:.1f} MB, {sum(1 for f in DIST.rglob('*') if f.is_file())} files)")
    if "--no-tgz" not in sys.argv:
        r = subprocess.run(["npm", "pack", "--pack-destination", str(ROOT / "dist")], cwd=DIST, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(r.stderr)
        print("package:", "dist/" + r.stdout.strip().splitlines()[-1])


if __name__ == "__main__":
    main()
