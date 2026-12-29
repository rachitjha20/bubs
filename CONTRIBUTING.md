# Contributing to Bubs

Thanks for helping. Bug reports, platform reports ("it worked or failed in X") and small fixes are the
most useful right now.

## Reporting

- **A bug:** open an issue with the "Bug" form: what you ran, what you expected, what happened, and your
  versions (the plugin version from `/plugin` in Claude Code or `.claude-plugin/plugin.json`, and
  `bubs-app --version` for the app).
- **A platform report:** the "Platform report" form. Only Claude Code is tested end to end, so a report
  from ChatGPT, Gemini, Codex or another assistant helps a lot, good or bad.
- **A security problem:** don't open an issue. Follow [SECURITY.md](SECURITY.md).

## Changing code

1. Edit the source, not generated files. Skills and role cards live in `skills/`; the Bubs V2 text lives
   in `tools/v2-text/`. Then run `bash tools/build.sh`, which regenerates `claude-agents/`, `bubs-v2/`,
   `directory-edition/` and `dist/`. The build fails if the directory edition picks up text it can't ship.
2. Run the tests, all offline:
   - `python3 -m unittest discover -s tests` (the plugin, skills, editions, docs and website; also runs
     the app's tests)
   - `cd bubs-app && python3 -m unittest discover -s tests` (the app; install FastAPI and httpx to run
     the web app tests too)
   - Desktop: see [desktop/README.md](desktop/README.md).
3. After changing a website page, run `python3 tools/site_markdown.py` (a test fails if `site/llms-full.txt`
   is stale). If you change `site/style.css` or `site/script.js`, update the `?v=` hash in every page's
   links (the failing test prints the value).
4. A change to the app's contents needs a new app version (`bubs-app/bubs_core/__init__.py` and
   `bubs-app/pyproject.toml`), and a plugin fix needs a plugin version bump (`.claude-plugin/`), with a
   changelog entry, or existing users won't get it.

An idea taken from someone else's skill or guide needs a licence that allows it, a credit line in the
pack, and a row in [docs/skill-sources.md](docs/skill-sources.md).

Keep claims on the website and in the README to what the code and the published evaluations show.
