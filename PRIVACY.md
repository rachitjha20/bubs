# Bubs privacy policy

Last updated: 30 December 2026

This policy covers everything in this repository. That means the plugin and skills (the directory edition
and the full edition, plus the portable skill for ChatGPT, Gemini and other assistants), the Bubs app, and
Bubs Desktop.

## What Bubs collects

Nothing. Bubs has no server, account, analytics or telemetry. The maintainer receives no data from your
use of any part of Bubs.

The website, bubs.getarq.in, is separate from Bubs itself. It counts visits with Cloudflare Web Analytics
and counts clicks on its download links as daily totals (system, kind of file, version), with no cookies,
IP addresses or visitor ids. The [website privacy page](https://bubs.getarq.in/privacy/) explains what is
counted, by whom and for how long.

## The plugin and skills

**What stays on your computer**

- **Directory edition and the portable skill:** Bubs itself stores nothing. It writes only the files that
  a task you ask for needs, such as the code of an app you asked it to build, or a skill you said yes to
  installing.
- **Full edition:** a task ledger and project memory under `.bubs/` in your project, and settings in
  `~/.bubs/config.json`. A list of the folders where you ran a Bubs job, `~/.bubs/projects.json`, lets
  Bubs Desktop show every job on this computer. These stay on your computer, and you can delete them at
  any time.

**What it reaches on the network**

Bubs itself sends no data about you or your conversations anywhere. When a task needs current facts,
your assistant uses the web tools already in your session. When you ask Bubs to find or install a skill,
it reads public repositories on GitHub (`github.com`, `api.github.com`, `raw.githubusercontent.com`). In
the full edition this goes through your `gh` command when it is signed in, and anonymously otherwise.

The full edition's corner widget listens only on `127.0.0.1` and answers only requests addressed to this
computer. Only pages served from this computer can read its status (your goal and task list), unless you
allow another address yourself with `widget_origins`.

Your conversations with Claude, ChatGPT, Gemini or another assistant are covered by that company's own
privacy policy, not by this one.

## The Bubs app

**What stays on your computer**

Everything the app keeps is in its home folder, `~/.bubs` by default (or the folder `BUBS_HOME` names):

- the database `bubs.db`: your runs, their tasks and results, the trace of each run, the audit log of tool
  calls and approvals, and memory;
- `config.json` with your settings, and your own role cards under `roles/`;
- the API token for its local web app, `api-token`;
- backups and exports, but only when you make them.

The app refuses to save anything that looks like an API key in `config.json` or in memory. It removes
keys from what it writes to the run record, the trace, the audit log and memory. Keys live in environment
variables or your operating system's keyring, and a background service can also read them from a
`service.env` file that you write yourself. The database is not encrypted by Bubs. Its files are readable
only by your user account, so use your operating system's disk encryption if you need more.

Deleting a run or a memory removes it from the database files. The privacy purge also rebuilds the
database. Neither one reaches copies made outside the database, such as your backups, exports or system
snapshots.

**What it sends, and where**

- **To the AI service you choose.** A run sends its prompts to the provider you set up: Anthropic, OpenAI,
  Gemini, Mistral, DeepSeek, xAI, Groq, OpenRouter, Together, or a server you name. A prompt carries the
  goal, the task, earlier tasks' results, and the memories picked for that task. Any fallback model you list
  gets the same request when the main one fails. With Ollama or LM Studio the model runs on your computer
  and nothing leaves it. With the offline demo model, nothing is sent at all. What each provider keeps is
  set by that provider's policy. The app sends OpenAI `store: false`, and it sets no retention option for
  the others. See [the app's security notes](bubs-app/docs/SECURITY.md).
- **Web search** is off by default. If you turn it on, your provider runs searches based on the prompt.
- **MCP servers and tools** that you add get the data that a tool call sends them. By default, calls that
  change things or reach outside your computer need your yes first, and calls that spend money are refused.
- **The update check.** At most once a day the app reads GitHub's public list of Bubs releases. It sends
  nothing about you or your runs. Turn it off with the `update_check` setting or `BUBS_NO_UPDATE_CHECK=1`.
  `upgrade` downloads a release from GitHub only when you run it.

The app's web page and API listen only on `127.0.0.1`. They refuse requests addressed to any other name,
and every API call needs the token.

## Bubs Desktop

Bubs Desktop keeps one file of its own: its settings, in `~/.config/dev.bubs.desktop/settings.json` on
Linux. It reads the job files that the plugin writes (`state.json` and `roster.json` in `.bubs` folders
listed in `~/.bubs/projects.json`). It also talks to the Bubs app on this computer, using the app's
`api-token`.

It connects only to `localhost`, `127.0.0.1` or `::1`, so neither your jobs nor the token leave your
computer. It sends something to the app only when you ask it to: the words you type in its message box to
start a run, or a request to stop a run. That run then works like any other app run, as described above.

## Children

Bubs is not intended for people under 18.

## Contact

Ask questions in [GitHub issues](https://github.com/rachitjha20/bubs/issues). Report security problems as
[SECURITY.md](SECURITY.md) says. Changes to this policy are recorded in this file's history.
