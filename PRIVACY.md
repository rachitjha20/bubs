# Bubs privacy policy

Last updated: 25 December 2026

Bubs is a Claude plugin made of instructions (skills and role cards) and, in the full edition, a local
Python script. This policy covers both editions.

## What Bubs collects

Nothing. Bubs has no server, account, analytics or telemetry. The maintainer receives no data from your
use of Bubs.

## What stays on your computer

- **Directory edition:** nothing is stored by Bubs itself. It writes only the files that a task you ask
  for needs, such as the code of an app you asked it to build, and a skill you said yes to installing.
- **Full edition:** a task ledger and project memory under `.bubs/` in your project, and settings in
  `~/.bubs/config.json`. A list of the folders where you ran a Bubs job, `~/.bubs/projects.json`, lets
  Bubs Desktop show every job on this computer. These stay on your computer, and you can delete them at
  any time.

## What it reaches on the network

Bubs itself sends no data about you or your conversations anywhere. When a task needs current facts,
Claude uses the web tools already in your session. When you ask Bubs to find or install a skill, it reads
public repositories on GitHub (`github.com`, `api.github.com`, `raw.githubusercontent.com`); in the full
edition this goes through your `gh` command when it is signed in, and anonymously otherwise. The full
edition's corner widget listens only on `127.0.0.1`.

Your conversations with Claude are covered by Anthropic's own privacy policy, not by this one.

## Children

Bubs is not intended for people under 18.

## Contact

Ask questions in [GitHub issues](https://github.com/rachitjha20/bubs/issues). Changes to this policy are
recorded in this file's history.
