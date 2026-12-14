"""Skill Mode packages per host runtime. Copying into a folder is done only on a yes from the user;
for upload-only hosts Bubs prints the steps, because only the user can install there."""
import os
import shutil

from .catalog import skill_dir

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

RUNTIMES = {
    "chatgpt": {"label": "ChatGPT (Skills or a Custom GPT)", "how": "upload",
                "steps": ["Get bubs-v2-skill.zip (in dist/ of the repository or the release zip).",
                          "In ChatGPT open Skills, then Create, then Upload, and pick the zip (plans with Skills). Or build a Custom GPT: paste "
                          "chatgpt/custom-gpt-instructions.md into Instructions and upload the files in chatgpt/knowledge/.",
                          "Turn on web search in the GPT or chat if you want current facts."]},
    "claude-ai": {"label": "Claude.ai or Claude desktop", "how": "upload",
                  "steps": ["Get bubs-v2-skill.zip.", "In Claude turn on Code execution (Settings, Capabilities), then Customize, Skills, Upload the zip.",
                            "Turn on code execution and web search for full use."]},
    "claude-code": {"label": "Claude Code", "how": "copy", "target": os.path.join("~", ".claude", "skills", "bubs")},
    "codex": {"label": "OpenAI Codex (this project only)", "how": "copy", "target": os.path.join(".agents", "skills", "bubs")},
    "other": {"label": "Any other agent that reads SKILL.md folders", "how": "copy", "target": None},
}


def steps(runtime):
    r = RUNTIMES[runtime]
    if r["how"] == "upload":
        return r["steps"]
    return [f"Copy the skill folder to {r['target'] or 'the folder your agent reads skills from'}.",
            "Start a new session so the agent picks it up, then say \"use bubs\"."]


def copy_skill(runtime, dest=None, project_dir=None):
    """Copy bubs-v2/ to the runtime's skill folder. Returns the path. Never overwrites a different folder."""
    r = RUNTIMES[runtime]
    target = dest or r.get("target")
    if not target:
        raise ValueError("no destination for this runtime; pass dest")
    target = os.path.expanduser(target)
    if not os.path.isabs(target):
        target = os.path.join(project_dir or os.getcwd(), target)
    if os.path.exists(target):
        if not os.path.isfile(os.path.join(target, "SKILL.md")):
            raise FileExistsError(f"{target} exists and is not a Bubs skill; not touching it")
        shutil.rmtree(target)
    shutil.copytree(skill_dir(), target, ignore=shutil.ignore_patterns("__pycache__"))
    return target
