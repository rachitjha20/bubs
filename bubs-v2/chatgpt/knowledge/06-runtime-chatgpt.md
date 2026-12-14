# Running Bubs V2 in ChatGPT

ChatGPT gives Bubs one conversation and the tools your plan and workspace switch on. There are two
ways in, and they are different things.

| | ChatGPT Skills | Custom GPT |
|---|---|---|
| What you install | the `bubs` skill folder (`SKILL.md` + roles, workflows, references) | instructions + up to 20 knowledge files |
| Is Bubs "installed"? | yes, as a skill ChatGPT can pick or you can @-mention | no: knowledge files are reference material the GPT reads, not an installed skill |
| Where | workspaces with Skills turned on (beta; a workspace owner enables it) | any plan that can create GPTs |
| Use | `bubs-v2-skill.zip` | `chatgpt/custom-gpt-instructions.md` + `chatgpt/knowledge/*.md` |

**Uploading a zip into a GPT's Knowledge does not install a skill.** Use the knowledge files for a GPT
and the skill zip for Skills.

## Install as a skill

1. Check that Skills is available in your workspace (a workspace owner may need to turn it on under
   workspace settings and permissions).
2. Open Skills, choose to create a skill, and upload `bubs-v2-skill.zip` from your computer. The zip has
   one top-level folder, `bubs/`, with `SKILL.md` inside (the Agent Skills format: `name` and
   `description` frontmatter).
3. Start a chat and say "use bubs to …", or @-mention the skill.

## Install as a Custom GPT

1. Create a GPT and open Configure.
2. Paste `chatgpt/custom-gpt-instructions.md` (everything below its line) into Instructions.
3. Upload the files in `chatgpt/knowledge/` under Knowledge.
4. Turn on Web search and Code Interpreter & Data Analysis; Image generation if you want frames or
   images; Canvas optional. Availability depends on your account, workspace and region.

## What Bubs can and can't do here

- **Roles are simulated.** One model plays each role in turn in the same chat. Bubs never says it
  "spawned" or "ran agents in parallel" here, and reviews are labelled self-checks.
- **Workspace agents / ChatGPT Work** may run hosted subagents. Bubs treats that as
  `agents=independent` only when the conversation actually shows a tool that starts one.
- **Web search, code, files, images**: used when the tools are switched on, reported as unavailable
  when they aren't. Calculations always go through code when code is available.
- **No storage between chats** unless your workspace provides memory; the task list lives in the chat.
- **No installs**: Bubs describes a useful skill and you decide whether to upload it.
- **No token or cost figures**: ChatGPT doesn't show the model its usage, so the Bubs Card shows tasks,
  status and roles only.


# Known limitations

1. **Nothing OpenAI-side has been run from this repository.** The ChatGPT skill, the Custom GPT files and
   the OpenAI runner follow the documented formats; the runner is tested only against a fake API.
2. **Simulated roles are not independent.** In ChatGPT and a Custom GPT one model plays every role, so a
   review there is a self-check. Bubs labels it so; it is weaker than an independent check.
3. **No token telemetry in chat runtimes.** The Bubs Card shows tasks, status and roles. Token figures
   appear only where the runtime returns usage (the OpenAI runner).
4. **Browser checks** (QA, design critic, discovery screenshots) need a browser tool. Without one they are
   user-assisted or reported as not measured.
5. **The runner gives roles no code, file or browser tools.** Calculations a role describes there are
   not executed; forecasts from the runner are marked "not computed" unless you run the script it writes.
6. **Codex custom agent files** for the 31 roles are not shipped; Codex uses its built-in worker with the
   role card as the brief.
7. **ChatGPT Skills availability** depends on plan and workspace settings (beta, owner-enabled).
8. **Custom GPT instructions** have a size limit, so the GPT gets a compact Captain and the detail lives
   in the knowledge files, which the GPT retrieves rather than always reading in full.
9. **The V1 engine** (ledger, hooks, widget, wakers) is Claude Code only and is not part of V2.
