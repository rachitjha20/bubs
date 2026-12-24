"""Skill Mode packages per host runtime. Copying into a folder is done only on a yes from the user;
for upload-only hosts Bubs prints the steps, because only the user can install there.

Safety: Bubs replaces a folder only when it carries Bubs's own install marker. Anything else (another
skill, a plain folder, a symlink, an older Bubs copied by hand) is left alone and reported. A replaced
install is moved to a timestamped backup, never deleted.
"""
import datetime as dt
import json
import os
import shutil

from . import BubsError, __version__
from .catalog import skill_dir

MARKER = ".bubs-install.json"

RUNTIMES = {
    "chatgpt": {"label": "ChatGPT (Skills or a Custom GPT)", "how": "upload",
                "steps": ["In ChatGPT open Skills, then Create, then Upload, and pick the zip (plans with Skills). Or build a Custom GPT: paste "
                          "bubs/chatgpt/custom-gpt-instructions.md (inside the zip) into Instructions and upload the files in "
                          "bubs/chatgpt/knowledge/.",
                          "Turn on web search in the GPT or chat if you want current facts."]},
    "claude-ai": {"label": "Claude.ai or Claude desktop", "how": "upload",
                  "steps": ["In Claude turn on Code execution (Settings, Capabilities), then Customize, Skills, Upload the zip.",
                            "Turn on web search for current facts."]},
    "claude-code": {"label": "Claude Code", "how": "copy", "target": os.path.join("~", ".claude", "skills", "bubs")},
    "codex": {"label": "OpenAI Codex (this project only)", "how": "copy", "target": os.path.join(".agents", "skills", "bubs")},
    # Gemini CLI reads Agent Skills (SKILL.md folders) from ~/.gemini/skills/ (user) or .gemini/skills/
    # (workspace), per its docs/cli/skills.md. So the V2 skill is copied there like for Claude Code.
    "gemini-cli": {"label": "Gemini CLI (unverified)", "how": "copy", "verified": False,
                   "target": os.path.join("~", ".gemini", "skills", "bubs"),
                   "notes": ["Gemini CLI asks you to approve the skill the first time it activates it. Run /skills list "
                             "in a session to check that bubs is listed.",
                             "For Antigravity (the IDE or its CLI) pick the Antigravity route instead: it reads a different folder.",
                             "Unverified: this route has not been tested in a clean Gemini CLI install. Bubs's "
                             "notes for this runtime are in the skill's runtimes/gemini-cli.md.",
                             "The repository also has a separate V1 Gemini extension (gemini extensions install with "
                             "the repository address). It is not the V2 skill; don't install both."]},
    # The Gemini app replaced Gems with skills (Nov-Dec 2026) and takes a SKILL.md upload on the web
    # (support.google.com/gemini/answer/17094296, checked 2026-12-24).
    "gemini-app": {"label": "Gemini app (gemini.google.com skills, unverified)", "how": "upload", "verified": False,
                   "steps": ["Unzip the skill zip. On the web, in the Gemini app open Customize, then Skills, then Upload, and "
                             "select the bubs folder (it has SKILL.md in its main folder). Uploading works on the web only.",
                             "Type / and pick bubs in a chat, or let Gemini use it when a task matches.",
                             "Unverified: nobody has uploaded Bubs to the Gemini app yet. See the skill's runtimes/gemini-app.md."]},
    # Antigravity reads global skills from ~/.gemini/config/skills/ (first) and ~/.agents/skills/, and workspace
    # skills from .agents/skills/ (antigravity.google/docs/skills, checked 2026-12-24). Not ~/.gemini/skills/.
    "antigravity": {"label": "Antigravity (IDE or CLI, unverified)", "how": "copy", "verified": False,
                    "target": os.path.join("~", ".gemini", "config", "skills", "bubs"),
                    "notes": ["Antigravity shows every skill's name and description to the agent and reads SKILL.md when "
                              "a task matches; you can also type /bubs.",
                              "For one project only, copy the bubs folder to .agents/skills/bubs in that project instead.",
                              "Unverified: nobody has run Bubs in Antigravity yet. See the skill's runtimes/gemini-cli.md."]},
    "other": {"label": "Any other agent that reads SKILL.md folders", "how": "copy", "target": None},
}


def zip_step():
    """The first upload step, naming a skill zip path that exists, or the command that makes one."""
    from . import skillzip
    shipped = skillzip.find_shipped()
    if shipped:
        return f"Use the skill zip at {shipped}"
    return "Make the skill zip first: python -m bubs_core skill-zip (it prints the exact path of the file it wrote)."


def steps(runtime):
    r = RUNTIMES[runtime]
    if r["how"] == "upload":
        return [zip_step()] + r["steps"]
    if r["how"] == "command":
        return r["steps"]
    return [f"Copy the skill folder to {r['target'] or 'the folder your agent reads skills from'}.",
            "Start a new session so the agent picks it up, then say \"use bubs\"."] + list(r.get("notes", []))


def resolve(runtime, dest=None, project_dir=None):
    target = dest or RUNTIMES[runtime].get("target")
    if not target:
        raise BubsError("no destination for this runtime; pass one")
    target = os.path.expanduser(target)
    if not os.path.isabs(target):
        target = os.path.join(project_dir or os.getcwd(), target)
    return os.path.abspath(target)


def inspect(target):
    """What is at the target: 'missing', 'bubs' (our marker), 'symlink', 'file', or 'foreign'."""
    if os.path.islink(target):
        return "symlink", None
    if not os.path.exists(target):
        return "missing", None
    if not os.path.isdir(target):
        return "file", None
    try:
        with open(os.path.join(target, MARKER), encoding="utf-8") as f:
            info = json.load(f)
        if info.get("product") == "bubs" and os.path.isfile(os.path.join(target, "SKILL.md")):
            return "bubs", info
    except (OSError, ValueError):
        pass
    return "foreign", None


def copy_skill(runtime, dest=None, project_dir=None, replace=True):
    """Install the skill. Returns {"path", "backup"}. Raises BubsError instead of touching anything unknown."""
    target = resolve(runtime, dest, project_dir)
    kind, info = inspect(target)
    if kind in ("symlink", "file", "foreign"):
        what = {"symlink": "a symlink", "file": "a file", "foreign": "a folder Bubs didn't install"}[kind]
        raise BubsError(f"{target} is {what}; Bubs won't change it. Move it away or pick another folder.")
    backup = None
    if kind == "bubs":
        if not replace:
            raise BubsError(f"Bubs {info.get('version')} is already installed at {target}")
        backup = f"{target}.backup-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}"
        os.rename(target, backup)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    try:
        shutil.copytree(skill_dir(), target, ignore=shutil.ignore_patterns("__pycache__"))
        with open(os.path.join(target, MARKER), "w", encoding="utf-8") as f:
            json.dump({"product": "bubs", "version": __version__, "runtime": runtime,
                       "installed_at": dt.datetime.now(dt.timezone.utc).isoformat()}, f, indent=2)
    except Exception:
        shutil.rmtree(target, ignore_errors=True)   # our own half-copy only
        if backup:
            os.rename(backup, target)
        raise
    return {"path": target, "backup": backup}


def restore(target, backup):
    """Put a backup made by copy_skill back. The current folder must be ours."""
    if inspect(target)[0] not in ("bubs", "missing") or inspect(backup)[0] != "bubs":
        raise BubsError("restore works only between Bubs installs")
    if os.path.exists(target):
        shutil.rmtree(target)
    os.rename(backup, target)
    return target
