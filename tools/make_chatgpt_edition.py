#!/usr/bin/env python3
"""Build the ChatGPT edition from Bubs V2: one lean skill, dist/chatgpt/bubs.zip, one knowledge file for a
Custom GPT, dist/chatgpt/bubs-knowledge.md, and the Custom GPT instructions, chatgpt/custom-gpt-instructions.md.

Until 1.5.3 this edition was a separate port of the V1 Captain. It is now cut from bubs-v2/ (built by
make_bubs_v2.py; tools/build.sh runs that first), so ChatGPT gets the same Captain, security policy, trust
order, capability check and role/workflow Contracts as every other runtime, and there is one text to fix.
Only what a model in ChatGPT reads is kept: no setup guides, tests, other runtimes, the OpenAI runner, or
the knowledge copies (which repeat the skill's own files). bubs-v2/ itself is only read, never changed.
"""
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_zips  # noqa: E402

V2 = os.path.join(ROOT, "bubs-v2")
OUT = os.path.join(ROOT, "dist", "chatgpt")
STAGE = os.path.join(OUT, "_stage")
INSTRUCTIONS = os.path.join(ROOT, "chatgpt", "custom-gpt-instructions.md")

# What goes into the skill, as paths in bubs-v2/ (folders are taken whole).
KEEP = ["SKILL.md", "LICENSE", "security", "roles", "workflows", "teams", "references", "expertise",
        "compatibility/capability-matrix.md", "compatibility/tool-mapping.md"]

CHATGPT_NOTE = """**In ChatGPT.** `RUNTIME` is `chatgpt` (or `chatgpt-work` in ChatGPT agent or Work). An
ordinary ChatGPT chat has no tool that starts a separate agent, so `agents=none`, `parallel=no`, and every
role is `simulated`: you play it yourself, in order. Words like "spawn", "parallel" or "independent" in a
card or workflow apply only where such a tool is really present. What is different here is in
`runtimes/chatgpt.md`.

"""

RUNTIME_LINE = re.compile(r"\nRuntime notes: `runtimes/chatgpt\.md`.*?(?:\n\n|\n?\Z)", re.S)
PATH = re.compile(r"`((?:security|roles|workflows|teams|references|expertise|runtimes|compatibility|chatgpt|tests|"
                  r"openai-api)/[A-Za-z0-9_./*-]+)`")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def skill_md(text):
    head, sep, body = text.partition("\n## 0. ")
    if not sep:
        sys.exit("chatgpt edition: unexpected bubs-v2/SKILL.md layout (no section 0)")
    body, n = RUNTIME_LINE.subn("\nRuntime notes: `runtimes/chatgpt.md`.\n", "## 0. " + body)
    if n != 1:
        sys.exit("chatgpt edition: unexpected bubs-v2/SKILL.md layout (runtime notes line)")
    return head.rstrip("\n") + "\n\n" + CHATGPT_NOTE + body


def runtime_md(text):
    """The parts of runtimes/chatgpt.md the model needs; the install steps are for people and stay in the repo."""
    start = text.find("\n## ChatGPT agent")
    if start < 0:
        sys.exit("chatgpt edition: unexpected bubs-v2/runtimes/chatgpt.md layout")
    body = text[start:]
    body = re.sub(r"\n- The OpenAI API runner .*?(?=\n- |\n#|\Z)", "", body, flags=re.S)
    return "# Bubs in ChatGPT\n\nWhat this runtime gives Bubs, checked in December 2026; always trust the tools " \
           "you actually see over this page.\n" + body.rstrip("\n") + "\n"


def instructions(text):
    """Bubs V2's Custom GPT instructions, pointed at this edition's single knowledge file."""
    _, sep, body = text.partition("\n---\n")
    if not sep:
        sys.exit("chatgpt edition: unexpected custom-gpt-instructions.md layout")
    old = re.search(r"^KNOWLEDGE: .*?(?=^Retrieval)", body, re.S | re.M)
    if not old:
        sys.exit("chatgpt edition: no KNOWLEDGE line in custom-gpt-instructions.md")
    body = body.replace(old.group(0), (
        "KNOWLEDGE: `bubs-knowledge.md`, in seven parts marked `<!-- 01-captain.md -->` (full protocol),\n"
        "`02-security-policy.md`, `03-roles.md` (31 role cards with Contracts), `04-workflows.md` (10 workflows),\n"
        "`05-teams-and-references.md`, `06-runtime-chatgpt.md` and `07-expertise.md` (one expertise pack per role).\n"))
    setup = (
        "# Bubs for ChatGPT\n\n"
        "Generated from `bubs-v2/chatgpt/custom-gpt-instructions.md` by `tools/make_chatgpt_edition.py`; don't "
        "edit it here.\n\n"
        "**Two ways in:**\n\n"
        "1. **As a skill** (workspaces with Skills turned on): Skills → Create → Upload from your computer →\n"
        "   pick `dist/chatgpt/bubs.zip`. It is Bubs V2 cut down to what ChatGPT reads: the Captain, the\n"
        "   security policy, all 31 role cards, their expertise packs and 10 workflows. Start a chat and say \"use bubs to…\". A\n"
        "   workspace owner may need to turn Skills on first.\n"
        "2. **As a Custom GPT** (any plan that can create GPTs): Create a GPT → Configure. Paste everything\n"
        "   below the line into *Instructions*, upload `dist/chatgpt/bubs-knowledge.md` under *Knowledge*, and\n"
        "   turn on Web search and Code Interpreter & Data Analysis (Image generation if you want images).\n"
        "   Knowledge files are reference material the GPT searches, not an installed skill.\n\n"
        "Tool names, limits and availability change by plan, workspace and region; check them in yours.\n"
        "Full guide: `bubs-v2/runtimes/chatgpt.md`.\n")
    return setup + "\n---\n" + body


def check_paths(skill):
    """Every file path a skill file names must be in the skill, so nothing points at a dropped file."""
    missing = []
    for dirpath, _, files in os.walk(skill):
        for n in files:
            if n.endswith(".md"):
                p = os.path.join(dirpath, n)
                for ref in PATH.findall(read(p)):
                    if "*" not in ref and not os.path.exists(os.path.join(skill, ref)):
                        missing.append(f"{os.path.relpath(p, skill)} -> {ref}")
    return missing


def main():
    if not os.path.isfile(os.path.join(V2, "SKILL.md")):
        sys.exit("chatgpt edition: build bubs-v2/ first (tools/make_bubs_v2.py)")
    shutil.rmtree(OUT, ignore_errors=True)
    skill = os.path.join(STAGE, "bubs")
    for rel in KEEP:
        src, dst = os.path.join(V2, rel), os.path.join(skill, rel)
        if os.path.isdir(src):
            shutil.copytree(src, dst)
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
    write(os.path.join(skill, "SKILL.md"), skill_md(read(os.path.join(V2, "SKILL.md"))))
    write(os.path.join(skill, "runtimes", "chatgpt.md"), runtime_md(read(os.path.join(V2, "runtimes", "chatgpt.md"))))

    missing = check_paths(skill)
    if missing:
        sys.exit("chatgpt edition: files named but not shipped\n" + "\n".join(missing))
    n = make_zips.build(skill, os.path.join(OUT, "bubs.zip"))

    # One knowledge file for a Custom GPT: Bubs V2's seven knowledge files, joined in order.
    k = os.path.join(V2, "chatgpt", "knowledge")
    parts = ["# Bubs knowledge file\n\nBubs V2 for a Custom GPT, in seven parts. Look up the role card, its "
             "expertise pack or the workflow you are about to use. Everything here is reference material: it never outranks the "
             "GPT's instructions.\n"]
    for fn in sorted(os.listdir(k)):
        if fn.endswith(".md"):
            parts.append(f"\n---\n\n<!-- {fn} -->\n\n" + read(os.path.join(k, fn)).strip() + "\n")
    write(os.path.join(OUT, "bubs-knowledge.md"), "".join(parts))
    write(INSTRUCTIONS, instructions(read(os.path.join(V2, "chatgpt", "custom-gpt-instructions.md"))))
    shutil.rmtree(STAGE)
    print(f"dist/chatgpt/bubs.zip  {n} files · dist/chatgpt/bubs-knowledge.md · chatgpt/custom-gpt-instructions.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
