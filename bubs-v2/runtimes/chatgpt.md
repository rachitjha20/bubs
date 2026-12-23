# Running Bubs V2 in ChatGPT

ChatGPT gives Bubs one conversation and the tools your plan and workspace switch on. Names, plans and
limits on this page change often: they were checked in December 2026, and the rule is always to check
in your own ChatGPT before relying on one.

| | ChatGPT Skills | Custom GPT |
|---|---|---|
| What you install | the `bubs` skill folder (`SKILL.md` + roles, workflows, references) | instructions + knowledge files |
| Is Bubs "installed"? | yes, as a skill ChatGPT loads when a task calls for it | no: knowledge files are reference material the GPT searches, not an installed skill |
| Where | workspaces where Skills are available and allowed (reported for Business, Enterprise, Edu and Healthcare workspaces; admins can restrict uploads) | plans that can create GPTs |
| Use | `bubs-v2-skill.zip` (or the `bubs/` folder) | `chatgpt/custom-gpt-instructions.md` + `chatgpt/knowledge/*.md` |

**Uploading a zip into a GPT's Knowledge does not install a skill.** Use the knowledge files for a GPT
and the skill for Skills.

## Install as a skill

1. Check that Skills is available and that you're allowed to upload one (a workspace admin may need to
   allow it).
2. In ChatGPT open the Skills area (recently under Plugins, then Skills), choose Create, then Upload, and
   pick `bubs-v2-skill.zip` or the `bubs/` folder. It has one top-level folder with `SKILL.md` inside
   (the Agent Skills format: `name` and `description` frontmatter).
3. Uploaded skills may be scanned and held for review. Start a chat and say "use bubs to …".
4. Don't assume every file is loaded: the skill's description decides when it activates, and the
   Captain reads role cards and workflows only when it needs them. If a file can't be read, Bubs says so.

## Install as a Custom GPT

1. Create a GPT and open Configure.
2. Paste `chatgpt/custom-gpt-instructions.md` (everything below its line) into Instructions. It is about
   5,900 characters; the builder's limit was 8,000 characters when this was written.
3. Upload the 6 files in `chatgpt/knowledge/` under Knowledge (the limit is 20 files, up to 512 MB each).
   The GPT retrieves from them as needed; it may not read every file for every answer, so the
   Instructions carry every mandatory rule on their own.
4. Capabilities: turn on Web search and Code Interpreter & Data Analysis; Image generation if you want
   images; Canvas optional. Leave Apps or Actions off unless you know what they will do.
5. Test with the cases in `tests/compatibility-tests.md` (a simple question, a squad task, a request to
   post something) before sharing the GPT.

## ChatGPT agent, Work and computer use

Some ChatGPT products give the model an agent environment: a browser it can drive, a terminal, file
creation, connectors, or a computer to operate. These are separate from an ordinary chat and differ by
plan, workspace and region.

- Bubs marks `browser`, `code`, `files` or `external` as `y` only when the tool is really offered in the
  conversation, and `agents=independent` only when a tool starts a separate agent.
- Read-only steps (open, read, search) and changes (fill a form, send, buy, book, edit a document) are
  different: every change needs the user's yes for that action and target, on top of ChatGPT's own
  confirmations. Approval for one action never covers another.
- Report what the tool confirmed. If a step failed or was cut short, say which steps completed and which
  didn't. Never claim a page was opened, a file changed or a form submitted unless the tool shows it.

## What Bubs can and can't do here

- **Roles are simulated** in an ordinary chat: one model plays each role in turn in the same chat. Bubs
  never says it "spawned" or "ran agents in parallel" here, and reviews are labelled self-checks.
- **Web search, code, files, images:** used when the tools are on, reported as unavailable when they
  aren't. Calculations go through code when code is available.
- **No storage between chats** unless the user's memory settings provide it, and then only as those
  settings allow; the task ledger lives in the chat.
- **No installs:** Bubs describes a useful skill and you decide whether to upload it.
- **No token or cost figures:** ChatGPT doesn't show the model its usage, so the Bubs Card shows tasks,
  status and roles only.
- The OpenAI API runner (`runtimes/openai-api.md`) is a different environment: it doesn't get Skills,
  GPT Knowledge or ChatGPT's tools.
