# Installation

## Skill Mode (no install)

Run `python3 -m bubs_core setup`, pick **Skill Mode**, then the place you use it. Or do it by hand:

| Host | How |
|---|---|
| ChatGPT | Skills → Create → Upload `bubs-v2-skill.zip`, or build a Custom GPT from `bubs-v2/chatgpt/` |
| Claude.ai / desktop | Settings → Capabilities → Code execution on; Customize → Skills → Upload `bubs-v2-skill.zip` |
| Gemini CLI (unverified) | Bubs copies the V2 skill to `~/.gemini/skills/bubs` on your yes (Gemini CLI reads Agent Skills from there and asks you to approve it on first use). Check with `/skills list`. Not tested in a clean Gemini CLI. The repository's separate V1 Gemini extension is not the V2 skill |
| Claude Code | Copy `bubs-v2/` to `~/.claude/skills/bubs/` (the wizard can do this, after a yes) |
| Codex | Copy `bubs-v2/` to `.agents/skills/bubs/` in your project (the wizard can do this, after a yes) |
| Other agents | Copy `bubs-v2/` wherever the agent reads `SKILL.md` folders |

Upload-only hosts can't be installed into by a program: the wizard prints the steps and you click.

**Where the skill zip is.** The release zip carries it at `bubs-app/dist/bubs-v2-skill.zip`, and it is
also a separate release asset with its own `.sha256`. In a repository checkout it is `dist/bubs-v2-skill.zip`.
The wizard prints the full path of the one it found. If there is none (for example after a wheel install),
it offers to write one, or run `python -m bubs_core skill-zip --out <file>`. Every zip is checked before it
is kept: one top folder `bubs/`, `SKILL.md` directly inside it, with a `name` and a `description`.

When the wizard copies the skill it writes `.bubs-install.json` in the folder. It will only ever replace a
folder that has that marker, and it moves the old copy to `<folder>.backup-<time>` first. A folder without
the marker (another skill, a Bubs you copied by hand), a symlink or a file is left alone and reported.

## Application Mode

Requirements: Python 3.10 or newer (SQLite with FTS5, which every official Python build includes).

```bash
unzip bubs-app-2.0.0a1.zip && cd bubs-app      # or use the repository's bubs-app/ folder
python3 -m bubs_core setup
```

Optional extras:

```bash
pip install "fastapi>=0.110" "uvicorn>=0.29"   # web app
pip install "keyring>=24"                      # store keys in the OS keychain instead of env vars
pip install -e ".[web]"                        # or install the package with the web extra
```

Data lives in `~/.bubs/` (set `BUBS_HOME` to move it): `bubs.db` (memory, runs, usage, audit),
`config.json` (choices only, never keys) and `workspace/` (the only folder agents' file tools can touch).

## Uninstall

Delete the `bubs-app` folder and `~/.bubs/`. Nothing else is written outside them, except a skill
folder you chose to copy for Claude Code or Codex.
