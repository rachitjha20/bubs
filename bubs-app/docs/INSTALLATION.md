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

## Application Mode: one command

The installer puts the app in its own Python environment, checks the download's SHA-256 before installing
anything, and adds a `bubs-app` command. It installs the newest published
[release](https://github.com/rachitjha20/bubs/releases), never unreleased work on the main branch. You need Python 3.10 or newer; the installer says how to get it if
it's missing.

**Linux (any distribution) and macOS:**

```bash
curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh | sh
```

**Windows (PowerShell):**

```powershell
irm https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.ps1 | iex
```

Then, in a new terminal:

```bash
bubs-app setup                 # pick a provider or a local model; it names the key to set
bubs-app doctor                # checks the key and the model without using tokens
bubs-app serve                 # the web app on http://127.0.0.1:8765/
```

| Option (sh / PowerShell) | What it does |
|---|---|
| `--version 2.0.0b13` / `-Version 2.0.0b13` | a particular released version instead of the latest |
| `--main` / `-Main` | for testers: the newest zip on the main branch, which may not be released or fully tested |
| `--from bubs-app-2.0.0b13.zip` / `-From ...` | install a zip you downloaded (its `.sha256` must be next to it) |
| `--no-web` / `-NoWeb` | the command line only, without the web app's FastAPI |
| `--keyring` / `-Keyring` | also install `keyring`, to keep keys in the OS keychain |
| `--uninstall` / `-Uninstall` | remove the app (your data in `~/.bubs` stays) |

Where it goes: Linux `~/.local/share/bubs-app` with the command in `~/.local/bin`; macOS
`~/Library/Application Support/bubs-app` and `~/.local/bin`; Windows `%LOCALAPPDATA%\bubs-app`, added to your
user PATH. Nothing needs administrator rights.

**Upgrades.** Bubs checks for a newer release at most once a day and says so in `doctor` and in the web
app (turn it off with the `update_check` setting or `BUBS_NO_UPDATE_CHECK=1`). With the installer,
`bubs-app upgrade` backs up your database, downloads the new release's zip, checks its checksum and installs it.

**As a background service.** `bubs-app service install` starts the web app and its API at login and
restarts it if it stops: a systemd user unit on Linux, a launchd agent on macOS, a Task Scheduler task on
Windows. `service status` and `service uninstall` do what they say. A service doesn't see keys set in a
terminal, so give it the key one of two ways: `bubs-app key set anthropic` (the OS keyring; needs
`--keyring` at install), or a file `~/.bubs/service.env` that you write yourself with lines like
`ANTHROPIC_API_KEY=...` (`chmod 600` it on macOS and Linux; Bubs refuses a file others can read). With a
local model (Ollama, LM Studio) it needs no key at all. Scripts and other programs talk to it with the
token from `bubs-app token`: see [API.md](API.md).

## Application Mode in Docker

For a server, or to keep everything in a container. Build it from the unzipped release zip (it carries the
skill files the app needs):

```bash
unzip bubs-app-2.0.0b13.zip
docker build -t bubs-app bubs-app/
docker run -d --name bubs -p 127.0.0.1:8765:8765 -v bubs-data:/data -e ANTHROPIC_API_KEY bubs-app
docker exec bubs bubs-app token            # the API token; open http://127.0.0.1:8765/
```

With a local model and nothing sent to a cloud service, `bubs-app/compose.yaml` runs Ollama next to Bubs:

```bash
docker compose -f bubs-app/compose.yaml up -d
docker compose -f bubs-app/compose.yaml exec ollama ollama pull llama4   # once
```

then pick provider `ollama` and that model in Settings. The image runs as a normal user, keeps its data in
the `/data` volume and has a health check. Publish the port on `127.0.0.1` as shown: the app answers only
to localhost addresses.

## Application Mode by hand

You need Python 3.10 or newer. Every official Python build includes the SQLite full-text search Bubs uses.
Check with `python3 --version` (Windows: `py --version`).

**1. Get the app.** Download `bubs-app-<version>.zip` and its `.sha256` file from a
[release](https://github.com/rachitjha20/bubs/releases) (the repository's `dist/` folder has unreleased builds), or use the `bubs-app/` folder of a checkout. Check the download:

```bash
sha256sum -c bubs-app-2.0.0b13.zip.sha256                 # macOS: shasum -a 256 -c bubs-app-2.0.0b13.zip.sha256
```

On Windows PowerShell, compare `(Get-FileHash bubs-app-2.0.0b13.zip).Hash` with the first word of the `.sha256` file.

**2. Unzip and set up.** Everything below runs inside the `bubs-app` folder.

```bash
unzip bubs-app-2.0.0b13.zip && cd bubs-app
python3 -m bubs_core setup           # pick Application Mode and a provider; it names the key to set
```

**3. Set the key, in the terminal that runs Bubs** (never in a file, a chat or an issue). Skip this for
Ollama, LM Studio or the offline demo.

```bash
export ANTHROPIC_API_KEY=...         # macOS / Linux; or OPENAI_API_KEY, GEMINI_API_KEY, MISTRAL_API_KEY...
$env:ANTHROPIC_API_KEY = "..."       # Windows PowerShell
```

**4. Check, then run.**

```bash
python3 -m bubs_core doctor          # checks the key and the model name, uses no tokens, ends with what to do
python3 -m bubs_core run "Check if a dog-walking app could work in Pune" --team startup
```

On Windows, type `py` where these steps say `python3`.

**Optional extras.**

```bash
pip install "fastapi>=0.110" "uvicorn>=0.29"   # the web app: then python3 -m bubs_core serve
pip install "keyring>=24"                      # keep keys in the OS keychain instead of env vars
pip install -e ".[web]"                        # or install the package, with the web extra
```

Data lives in `~/.bubs/` (set `BUBS_HOME` to move it): `bubs.db` (memory, runs, usage, audit),
`config.json` (choices only, never keys) and `workspace/` (the only folder agents' file tools can touch).

## Upgrading from an earlier Bubs app

1. Make a backup with the version you have: `python3 -m bubs_core backup`.
2. Unzip the new version into a new folder; your data in `~/.bubs/` stays where it is.
3. Run `python3 -m bubs_core doctor` from the new folder. The database is upgraded the first time the new
   version opens it. An older Bubs then refuses to open it ("written by a newer Bubs") rather than damage
   it; to go back, use the older version with `restore` and the backup from step 1.

## Uninstall

Delete the `bubs-app` folder and `~/.bubs/`. Nothing else is written outside them, except a skill
folder you chose to copy for Claude Code or Codex.
