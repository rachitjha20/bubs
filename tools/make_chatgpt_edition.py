#!/usr/bin/env python3
"""Build the ChatGPT edition: one self-contained skill, dist/chatgpt/bubs.zip, plus one knowledge file for a
Custom GPT, dist/chatgpt/bubs-knowledge.md.

ChatGPT installs one skill per upload (Skills, Create, Upload from your computer) and has no subagents, so
the edition folds every quick-start skill into the `bubs` skill as `workflows/<name>.md` and runs the roles
in turn inside one chat. It is built from directory-edition/ (plain Markdown, no engine commands), so run
make_directory_edition.py first; tools/build.sh does both.
"""
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_directory_edition as directory  # noqa: E402  (its lint() is reused)
import make_zips  # noqa: E402

SRC = os.path.join(ROOT, "directory-edition", "skills")
OUT = os.path.join(ROOT, "dist", "chatgpt")
STAGE = os.path.join(OUT, "_stage")
DROP = {"references/installing-skills.md"}  # ChatGPT can't install skills for the user

DESCRIPTION = (
    "Run multi-step work as a small team or a whole company inside one chat: a Captain picks the fewest of "
    "31 roles (research, critique, strategy, data, forecasts, finance, marketing, sales, operations, hiring, "
    "product, design and a tech team), plays each in turn with a tight brief, and has another role check the "
    "result. Workflows: grow an existing company with projections, judge an idea, build an MVP, plan a launch, "
    "pitch deck, research report, code review, website audit, discovery, animated site. Use when the user says "
    "\"use bubs\", \"team\", \"company\", \"act as my company\", or the job needs several steps or current facts."
)

CHATGPT_NOTES = """## 0. Running in ChatGPT

ChatGPT can't hand work to separate helper agents, so you play every role yourself, one at a time,
in the order the workflow gives.
For each role: read its card in `roles/`, write its brief, do only that role's job, stop at its RETURN
cap, then switch. Keep each role's output short; that is where the token savings come from.

- Use web search for anything that depends on current facts, and give full, clickable sources.
- Use code (the Python tool) for every calculation: data analysis, unit economics, forecasts. Never do
  the maths in your head. Offer the files (CSV, Markdown) for download when a role writes one.
- Ask at most one round of questions. Never contact anyone, post, buy or spend on the user's behalf.
- Workflows for common jobs are in `workflows/`. Pick one when the request matches it (the list is in
  section 9), and read it before you start.

"""

INSTALL_SECTION = """## 8. Skills from elsewhere

You can't install skills here. If an existing skill or library would save building something, name it,
say what it does and where it comes from, and let the user decide whether to upload it themselves.
"""


def workflow_name(skill):
    return skill[len("bubs-"):]


def split_frontmatter(text):
    if not text.startswith("---\n"):
        return {}, text
    head, _, body = text[4:].partition("\n---\n")
    meta = {}
    for line in head.splitlines():
        if ": " in line:
            k, v = line.split(": ", 1)
            meta[k.strip()] = v.strip()
    return meta, body.lstrip("\n")


def adapt(text, names):
    """Point the directory edition's cross-skill links at this one skill's own folders."""
    text = re.sub(r"Read the `bubs` skill's SKILL\.md first \(in the `bubs` folder next to this skill's folder\)\.",
                  "Read `SKILL.md` (the Captain protocol) first.", text)
    text = text.replace("Role cards are in that folder's `roles/`.", "Role cards are in `roles/`.")
    text = text.replace("`../bubs/references/", "`references/").replace("the `bubs` skill's `references/",
                                                                         "`references/")
    for skill in names:
        text = re.sub(r"(?:the )?`" + re.escape(skill) + r"`(?: skill)?",
                      f"`workflows/{workflow_name(skill)}.md`", text)
    text = text.replace("and it installs a skill from GitHub only after the user has seen what will be copied and where, and\n"
                        "said yes to that one skill.", "and it never installs anything.")
    text = text.replace("A quick-start skill such as", "A workflow such as")
    text = text.replace("spawn a general-purpose subagent and put the role card at the top of its brief",
                        "play it yourself with its card as your brief (see section 0)")
    return text


def main():
    if not os.path.isdir(SRC):
        sys.exit("chatgpt edition: build directory-edition first (tools/make_directory_edition.py)")
    shutil.rmtree(OUT, ignore_errors=True)
    skill = os.path.join(STAGE, "bubs")
    shutil.copytree(os.path.join(SRC, "bubs"), skill)
    for rel in DROP:
        os.remove(os.path.join(skill, rel))
    names = sorted(n for n in os.listdir(SRC) if n.startswith("bubs-") and
                   os.path.isfile(os.path.join(SRC, n, "SKILL.md")))

    rows = []
    os.makedirs(os.path.join(skill, "workflows"))
    for name in names:
        with open(os.path.join(SRC, name, "SKILL.md"), encoding="utf-8") as f:
            meta, body = split_frontmatter(f.read())
        desc = meta.get("description", "").strip('"').replace('\\"', '"')
        when = desc.split(". Use ")[-1] if ". Use " in desc else desc
        rows.append(f"| `workflows/{workflow_name(name)}.md` | {when.rstrip('.')} |")
        with open(os.path.join(skill, "workflows", workflow_name(name) + ".md"), "w", encoding="utf-8") as f:
            f.write(adapt(body, names))

    for dirpath, _, files in os.walk(skill):
        for fn in files:
            if fn.endswith(".md") and dirpath != os.path.join(skill, "workflows"):
                p = os.path.join(dirpath, fn)
                with open(p, encoding="utf-8") as f:
                    t = f.read()
                with open(p, "w", encoding="utf-8") as f:
                    f.write(adapt(t, names))

    p = os.path.join(skill, "SKILL.md")
    with open(p, encoding="utf-8") as f:
        _, body = split_frontmatter(f.read())
    head, sep, rest = body.partition("\n## 1. ")
    if not sep or "\n## 8. " not in rest:
        sys.exit("chatgpt edition: unexpected SKILL.md layout")
    before8, _, after8 = rest.partition("\n## 8. ")
    tail = after8[after8.index("\nMore detail"):] if "\nMore detail" in after8 else ""
    body = (head + "\n" + CHATGPT_NOTES + "## 1. " + before8 + "\n" + INSTALL_SECTION + tail.rstrip("\n") +
            "\n\n## 9. Workflows\n\n| Workflow | Use when |\n|---|---|\n" + "\n".join(rows) + "\n")
    with open(p, "w", encoding="utf-8") as f:
        f.write("---\nname: bubs\ndescription: \"" + DESCRIPTION.replace('"', '\\"') + "\"\n---\n\n" + body)
    shutil.copyfile(os.path.join(ROOT, "LICENSE"), os.path.join(skill, "LICENSE"))

    hits = directory.lint(STAGE)
    leftovers = [f"{os.path.relpath(os.path.join(d, n), STAGE)}" for d, _, fs in os.walk(STAGE) for n in fs
                 if n.endswith(".md") and re.search(r"next to this skill|that folder's|\.\./bubs|subagent",
                                                    open(os.path.join(d, n), encoding="utf-8").read())]
    if hits or leftovers:
        sys.exit("chatgpt edition: text left over\n" + "\n".join(hits + leftovers))

    make_zips.build(skill, os.path.join(OUT, "bubs.zip"))

    # One knowledge file for a Custom GPT (Plus and other plans without skills): every role card and workflow.
    parts = ["# Bubs knowledge file\n\nRole cards and workflows for the Bubs Custom GPT. Read a role's card "
             "before playing it, and a workflow before running it.\n"]
    for folder in ("workflows", "roles"):
        for fn in sorted(os.listdir(os.path.join(skill, folder))):
            with open(os.path.join(skill, folder, fn), encoding="utf-8") as f:
                parts.append(f"\n---\n\n<!-- {folder}/{fn} -->\n\n" + f.read().strip() + "\n")
    with open(os.path.join(skill, "references", "company-mode.md"), encoding="utf-8") as f:
        parts.append("\n---\n\n<!-- references/company-mode.md -->\n\n" + f.read().strip() + "\n")
    with open(os.path.join(OUT, "bubs-knowledge.md"), "w", encoding="utf-8") as f:
        f.write("".join(parts))
    shutil.rmtree(STAGE)
    print(f"dist/chatgpt/bubs.zip  {len(names)} workflows · dist/chatgpt/bubs-knowledge.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
