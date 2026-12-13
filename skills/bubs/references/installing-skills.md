# Installing skills from GitHub

Check the user's chosen mode with `SQ config`. If they never chose one (no config file yet), it is
**ask**. You may offer the three options below once, and save the answer with `SQ setup --install-mode <mode>`:
- **ask** (default): always show the pick plus the Critic's verdict, the files and where they go
  (`~/.claude/skills/<name>/` unless `--dest` says otherwise), and wait for the user's yes.
- **trusted** (only if the user chose it): install without asking if the Critic passes it and its owner
  is on the trusted list. Otherwise ask.
- **direct** (only if the user chose it): install without asking whenever the Critic passes it.

A Critic FAIL always stops the install, in every mode. Install with:
```bash
SQ skills install <owner/repo> <path> --reviewed      # Critic passed; mode decides if this proceeds
SQ skills install <owner/repo> <path> --yes           # the user explicitly approved
```
The script enforces the mode, pins the commit, and falls back to a shallow clone if the GitHub API refuses.
