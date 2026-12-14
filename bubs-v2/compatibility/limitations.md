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
7. **ChatGPT Skills availability** depends on plan and workspace settings, and admins can restrict
   uploads. Product names and limits change; `runtimes/chatgpt.md` says when they were checked.
8. **Custom GPT instructions** have a size limit, so the GPT gets a compact Captain and the detail lives
   in the knowledge files, which the GPT retrieves rather than always reading in full.
9. **The V1 engine** (ledger, hooks, widget, wakers) is Claude Code only and is not part of V2.
10. **Gemini CLI is unverified.** `runtimes/gemini-cli.md` follows Gemini CLI's documentation; nobody has
    run Bubs V2 in a clean Gemini CLI.
11. **Instruction-level boundaries only.** Simulated roles share one context; the security policy is
    followed by instruction, not enforced by isolation. The runner's separate calls are the only place
    roles get technically separate contexts.
12. **The runner can't tell whether an interrupted side-effect task acted.** On resume it marks it
    "unresolved" and leaves the decision to you.
