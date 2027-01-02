# Changelog (Bubs app)

## Unreleased (version to be given): GitHub pull request descriptions

Found in the real try on a private repository (2 Jan).
- A pull request made from changes done by hand no longer says "(changes made in Bubs)" under "What was asked";
  it says nothing was asked in Bubs and the changes were made directly in the project folder.
- A second send to the same pull request now refreshes Bubs' own description on GitHub, so it lists every file
  the pull request changes and every request since it opened. A description the person wrote is left as it is.

## 2.0.0b64 (2027-01-02): two AIs race on one request

- `race.py` + migration `011_races.sql`: with the new setting `race` on (off by default), a request sent with
  `"race": true` is done twice. Racer A is the usual setup; racer B is `race_ai` (or the main AI again) for every
  helper. Each works in its own copy of the folder (`BUBS_HOME/races/<id>/a|b`, without node_modules and the
  like; at most 5000 files / 300 MB), one after the other, each a normal run with its own events and cost.
- The checker: Bubs' own checks first (finished, browser test, open security fixes, code check, technology
  check); a lead of 2 points decides. Otherwise one call to the main AI compares both answers and changes in a
  shuffled order, so it can't know which AI made which. A tie goes to the cheaper racer.
- The pick is copied into the real folder as a change set of its own, so the change view and Undo work on it.
  A file changed in the real folder since the race began is left alone. With "save files without asking" the
  pick goes in by itself; otherwise the person picks. `POST /api/races/{id}/pick` swaps to the other racer.
- Only the person can start a race (the API token alone can't). A reply, Finish this or a workflow can't race.
  A follow-up after a race continues the racer whose work is in the folder. Desktop and the web app get a
  switch per request, a race card and the two settings.
## 2.0.0b63 (2027-01-01): scheduled jobs

- New `jobs` module: `Jobs` (the table, checks, history) and `Scheduler` (checks every 20 s, started by `serve`
  only). Migration `010_jobs.sql` (`jobs`, `job_runs`). Docs: JOBS.md; API.md lists the routes.
- `server`: `/api/jobs`, `/api/jobs/{id}`, `/api/jobs/{id}/run`, `/api/jobs-paused` (writes person-only);
  starting a run moved into `_begin(body, request, job)`; a job's run has `job` in its plan and `GET /api/runs`
  returns `job` and `job_name`. `/vendor/jobsview.js` served.
- `orchestrator`: `run_cost_limit` is a property, the lower of the setting and `job_cost_limit` while a job's
  run goes.
- Test `test_app_jobs`.

## 2.0.0b62 (2027-01-01): shops that look current

- `orchestrator`: `MAX_TOPIC_PACKS` and `_pick_packs` (designer and design critic: the 2 best-matching topic
  packs); `_design_saved` (a build's designer task with no `design.md` is unfinished); `_seeing_provider` (the
  look review uses the reviewer's AI, else the main, team or role AI that can see pictures; `look_review.ai`
  says which; none: `detail` says so).
- `lookkit`: `TEMPLATE_SWATCHES` deepened in `check()` with a note; `_product_art` writes
  `art/product-1.svg` to `product-6.svg`; LOOK.md and the LOOK SHEET rule name them.
- Test `test_app_look_shop`. `test_app_cut_off`'s designer now saves `design.md`.

## 2.0.0b61 (2027-01-01): fixes from the first real shop build

- `planning.is_build`: `_makes_a_document` looks only at the first words after the first making verb, and the
  first document or software word there decides. `shop`, `online shop`, `store`, `e-commerce` and `cart` are
  software words. The real request ("Build a small online shop ... order confirmation email") was False.
- `providers.base.text_tool_call`: an OpenAI-compatible reply that is only `{"name", "arguments"}` JSON (or the
  same in a json fence) becomes that tool call (`Provider.text_calls`, after `generate` and `stream`), only
  on OpenAI-compatible adapters and only for a tool that request offered. It then goes through
  `tools.Registry.call` like any call: mode, approvals and folder limits apply.
- `finish.preview`: a Finish run that ended skipped or failed gets no gaps and a note, so Finish isn't
  offered again.
- `lookkit`: shop parts (`k-product`, `k-price`, `k-cart-count`, `k-qty`, `k-line`, `k-summary`, `k-trust`) and a
  guide line for them.
- `GET /api/projects/{id}/services` returns `names` (the key names per provider), so the screens can show an
  empty card for a service no build has picked yet.

## 2.0.0b60 (2027-01-01): GitHub projects

- New `bubs_core/github.py` and API: `GET /api/github`, `POST|DELETE /api/github/token`, `POST /api/github/repo`,
  `POST /api/github/open` (clone + new project), `GET /api/projects/{pid}/github` (`?refresh=true` asks GitHub
  for each open pull request's state), `POST|DELETE .../github/link`, `POST .../github/review`,
  `GET .../github/diff?path=`, `POST .../github/send` and `POST .../github/latest`. All writes are person-only.
- Send checks a fresh review: `confirm: true`, the review's `digest` (files, branch, base, title, text), and
  `send_anyway` naming every open "fix" finding (or `no-check`). It commits only the reviewed files on a
  `bubs/` branch, pushes `HEAD:refs/heads/<branch>` to `https://github.com/<owner>/<repo>.git` (never
  `origin`, never the default branch, never `--force`) and opens or updates the pull request.
- Git runs with `core.hooksPath` pointed at an empty folder, fsmonitor, credential helpers, ext protocol and
  signing off, and no GIT_* variables from the environment. The token goes in through `GIT_CONFIG_COUNT` as an
  `http.https://github.com/.extraheader` for the commands that talk to GitHub only (git 2.31 or newer).
  `.git/config` keys outside a normal clone's set are refused.
- `tools.write_file` / `delete_file` refuse paths inside `.git`, also through a link.
- Token: keyring service `bubs-github`, or `BUBS_GITHUB_TOKEN` in `service.env`.

## 2.0.0b59 (2027-01-01): Put it online, payments and messages checked against the services' docs

- `appservices.brief`: WhatsApp Cloud API calls use Graph API `v25.0` (v21.0 expires 21 Jan 2027); a
  HEADERS rule asks for a User-Agent naming the app on every service call; `ENV["cloud"]` lists
  `WHATSAPP_VERIFY_TOKEN`, as `appsecrets.NAMES` already did.
- `standins`: the Resend stand-in refuses a call with no User-Agent (403), as the real Resend does (error 1010).
- `publish._deploy_cloudflare`: an account with no workers.dev subdomain fails with a plain message before the
  upload session starts, so nothing is left half made.
- Checked without changes: every flyctl command and flag Bubs runs exists in flyctl v0.5.46, and
  `releases --json` gives `Status` and `ImageRef`; the Cloudflare direct-upload steps match its docs.
- Test: the whole-task-limit timing test uses 2 s calls and 0.6 s steps (a Windows Python 3.10 runner went
  over the old 1 s limit once).

## 2.0.0b58 (2027-01-01): seven more AI providers

- New hosted OpenAI-compatible providers `fireworks`, `cerebras`, `moonshot`, `zai`, `nvidia`, `huggingface`
  (key `HF_TOKEN`) and `deepinfra`, with addresses from each service's own docs (checked 31 Dec). Key names
  are in `docs/PROVIDER_SETUP.md`.
- `_http_error`: xAI's HTTP 400 "Incorrect API key provided" is a refused key; HTTP 410 (a retired model) is a
  setup problem that says pick another model.
- `Provider.key_check` / `public_models`: OpenRouter (`GET /key`) and Hugging Face (`whoami-v2`) check the key
  as well, since their model lists answer any key; NVIDIA's check says the key is only checked by the first
  real request.
- `tools/probe_providers.py`: a free check of every hosted provider with a fake key (model list, reply,
  streamed reply). On 31 Dec all 17 were reached and read right after these fixes.

## 2.0.0b57 (2027-01-01): every role fits its work to the user

- Role packs only, with no code changes. 28 packs get "Fit it to this user" (brief first, hard limits,
  [brackets] plus "For you to confirm" instead of invented facts). New topic packs are `marketer-launch`,
  `marketer-pricing`, `finance-cashflow`, `legal-contracts` and `devops-release`, each with Load words.
  Blind tests are in `evals/role-fit/`.

## 2.0.0b56 (2027-01-01): the look fix runs in a normal small build

- `planning.REVIEWERS`, `workers()` and `keep_designer()`: the design critic isn't counted toward the role
  limit, and a build plan with room gets a designer task before the code. `Orchestrator._look_default`: no
  designer means the kit from the look's defaults before the first code task (`look_kit.from` = "defaults").
- `browsertest.app_root()`: a site in one subfolder, up to two levels down, is started and tested there
  (the report's `root`). `not_testable_why()`: the reason for a skipped test, in the trace
  (`browser_test_skipped`), the run's `browser_test` (`ran: false`, `detail`) and the answer.
- `tech.recommend`: bookings, reservations and an owner who sees the data get a stack with a server first.
- Test `test_app_look_in_small_build`; plan tests updated for the added designer task.

## 2.0.0b55 (2027-01-01): design skills for every kind of work

- 15 designer topic packs and 4 content-writer topic packs (in the skill's `expertise/`), each loaded by its
  own "Load words"; see the main changelog. Test `test_design_packs_come_for_their_kind_of_work_only`.
- `test_app_synthesis`: the two-critics test accepts whichever critic finishes first (it failed once on Mac).

## 2.0.0b51 (2026-12-31): the apps Bubs builds look finished (look kit, look review, pictures)

- Aditya (30 Dec): what Bubs builds "looks average". He chose all three parts of the fix, in order; they ship
  together (b50 was skipped so later numbers stay the same).
- `lookkit.py` and `bubs_core/look/fonts/` (29 open font families, SIL OFL 1.1, licence beside each): the
  designer's LOOK SHEET becomes `look/` in the project (fonts, theme.css, kit.css, drawings, icons, Tailwind
  theme, LOOK.md), contrast corrected and said; code roles and reviewers get the kit; the browser test notes
  fonts that didn't load, squeezed titles, an unlinked kit and a start page with no picture.
- `lookreview.py`: after the browser test, an AI that can see pictures reviews four screenshots; one developer
  fix round (markup and CSS only) when the cost limit allows, then the browser test runs again. Unmade fixes go
  to Finish this. No review when the AI can't see pictures.
- `photos.py`: picture slots filled from the person's photos, AI pictures on a yes for that request (OpenAI,
  up to 3), their Pexels or Unsplash key, else drawings. Keys `PEXELS_API_KEY`, `UNSPLASH_ACCESS_KEY`.
- API: `ai_pictures` on `POST /api/runs` (that request only); `GET /api/look/pictures`.
- Bubs Desktop 0.27.0: Settings, Pictures in what Bubs builds (photo keys, AI pictures switch).
- Tests: `tests/test_app_look_kit.py`, `test_app_look_review.py`, `test_app_look_photos.py`.

## 2.0.0b49 (2026-12-31): show what you mean (pictures and pointing at a page)

- Aditya asked (30 Dec) to paste a screenshot or click part of the preview and say "change this".
- `pictures.py`: up to 4 pictures a request (PNG, JPEG, WebP, GIF; type checked from the bytes; 5 MB each),
  kept in `BUBS_HOME/pictures/<run>/`. Which providers and models can look at pictures, and a token estimate
  per provider. Every adapter (Anthropic, OpenAI, OpenAI-compatible, Gemini, Ollama) sends them with the first
  message; an AI that can't see, or refuses them, gets the words only, and the run goes on.
- `pointing.py`: opens the team's files or an app on 127.0.0.1 in a local headless browser (the browser test's
  machinery), returns a screenshot and the visible parts' boxes, and guesses the file and line of a picked part.
  Other sites are refused. What was pointed at reaches the AI wrapped as untrusted page text.
- API: `pictures` on `POST /api/runs`, `/api/pictures/support`, `/api/pictures/estimate`,
  `/api/runs/{id}/pictures`, `/api/point`, `/api/point/where`, `/api/folders` (folder names only).
- Web app: a new New run screen (one box like Desktop's, pictures, Point at a page, Choose folder).
- Bubs Desktop 0.26.0: picture button, paste and drop, Point at it in Preview; Rust checks every picture again.
- Test: `tests/test_app_pictures.py`, `desktop/tests/pictures.test.js`.

## 2.0.0b48 (2026-12-31): find more skills and install them

- Aditya asked (30 Dec) for a skill finder on the Skills page: type what you need, see related published
  skills, install one for this project or for all projects, get suggestions for a request, and be told before
  a search costs money.
- `skillfind.py`: free search of Bubs' own list of known publishers plus GitHub's public repository search
  (no key needed; `BUBS_GITHUB_TOKEN` or the keyring entry `github` raises the limit). Fit score 0 to 100 from
  the match, stars, recent updates, known publisher, licence, the safety check and a valid skill file; young
  repositories with many stars lose points. No install counts are used.
- Review before install: source, licence, the commit it is pinned to, the full text, the files copied and the
  ones left out. A local safety check fails on download-and-run lines, hiding things from the person, asking
  for secrets and hidden characters, and warns on long encoded text, turning safety off and package installs.
  A failed check blocks the install. Only text files are copied; scripts are never copied or run. File names
  must be plain on Linux, Mac and Windows.
- Installed skills live in `BUBS_HOME/skills/installed/<slug>/` (pack id `inst:<slug>`), for one project or
  all. They reach the team, marked as published text, only when a request names their load words, and can be
  turned off or removed on the Skills page. Opening one again shows what changed upstream.
- Optional AI web search, off by default: the cost estimate is shown first, and it runs only after a yes.
- API: `/api/skills/find`, `/api/skills/find/review`, `/api/skills/find/ai-cost`, `/api/skills/find/ai`,
  `/api/skills/installed`, `/api/skills/suggest`. Desktop 0.25.0 has the same in its own Skills page.
- Test: `tests/test_app_skillfind.py`.

## 2.0.0b47 (2026-12-31): one AI for everything, or a different AI per job and per helper

- Aditya asked (30 Dec) for different providers for different tasks and agents, or one for everything.
- `config`: `split_ai` (false = one AI; true = use `team_ai` and `role_ai`; unset = on when either has a pick,
  so earlier setups keep working; off keeps the picks saved). `role_ai` {role id: {provider, model?}} gives one
  helper its own AI, before its kind's `team_ai`; `captain` is refused (the Captain is the main AI).
  `app.role_providers()`, `Orchestrator.role_providers`; `team_provider()` checks the helper first.
  `ai_by_role` in status. `mcp_server.spend_check` counts `role_ai` only while split.
- Provider `qwen` (Alibaba Cloud Model Studio, international address, `DASHSCOPE_API_KEY`; other regions or a
  workspace address via `BUBS_QWEN_BASE_URL`).
- `prices`: built-in list prices for DeepSeek (`deepseek-flash`, `deepseek-v4-pro`, peak rate at all hours),
  Qwen (Singapore, Max and Plus models) and Groq's priced models, checked 2026-12-30. Hosted OpenAI-compatible
  services count cached tokens inside the input. `check_cost_limit` names each unpriced model with its provider
  and what it is for (team and helper backups included).
- Web app and Desktop 0.23.0: Settings, "Who does the work": one AI or different AIs, by kind of job, for one
  helper, and price boxes for models with no price while a limit is set. Rust `check_config` takes `role_ai`,
  `split_ai` and `prices`; `app_config` adds the helpers (from `/api/catalog`) and the priced models.
- `live-check --mix PROVIDER=MODEL`: one small job on two providers (writer on the first `--provider`, the Judge
  on the other), capped at $0.10; passes only when each task's calls went to its own provider.
- Test: `tests/test_app_role_ai.py`.

## 2.0.0b46 (2026-12-31): PostgreSQL and Redis for the apps Bubs builds

- Aditya chose (30 Dec) "In the apps Bubs builds": SQLite stays the default; a person can choose PostgreSQL,
  and Redis as an optional cache, for an app. Bubs' own storage stays on SQLite.
- `tech.py`: `DATABASES`, `CACHES`, `data_named()`, `with_data()`, `data_brief()`, `data_question()`. The
  technology question has a `data` part (SQLite recommended, each option says whether Bubs can test it on
  this computer); answers and project settings carry `db` and `cache`; a request naming PostgreSQL or Redis
  is the answer (PostgreSQL is no longer a technology of its own in `_OTHER_NAMES`). Every role gets the DATA
  rule (`DATABASE_URL`, its own migrations, `.env.example`, `compose.yaml`, no SQLite fallback) and the CACHE
  rule (`REDIS_URL`; the app must work fully without Redis). `check()` fails a build that doesn't use the
  database or cache chosen. "You choose" keeps the data choice for the stack the Captain picks.
- `services.py` (new): what an app needs is read from its own files; a temporary PostgreSQL (`initdb` +
  `pg_ctl`, trust auth, 127.0.0.1) or Redis (`redis-server`, no saving) from programs already installed,
  else a Docker container from an image already present (`--pull=never`); `release()` at the end of a run
  deletes them. Nothing is installed or downloaded. `runcheck`: `safe_env()` drops `DATABASE_URL`,
  `REDIS_URL` and `PG*`; `Runner.start()`, `run_script()` and `start_check()` get the servers and report
  `services`; without PostgreSQL they return "Not tested" (`started: None`), and the browser test reports
  "not run" with no problem found. Without Redis the app runs with no `REDIS_URL`, and the answer says so.
- Desktop 0.22.0 and the web app: the card asks "Where does it keep its data?"; project settings have "Data for builds"
  and "Cache for builds". Rust `check_tech` accepts `db` / `cache`; `slim_ask` passes `data`.
- Test: `tests/test_app_data_services.py` (the real-server test runs where PostgreSQL and Redis are installed
  and the user isn't root).

## 2.0.0b45 (2026-12-31): Files and editor in the web app, and a Skills page

- `bubs_core/workfiles.py`: list, read, raw (pictures only, 16 MB), save (mtime conflict, fresh hidden temp +
  `os.replace`), create (never replaces), rename (never replaces, not into itself), delete (a copy first in
  `BUBS_HOME/deleted/<stamp>/`; folders only when empty). Relative paths only, no `..`, no links.
  API: `GET /api/files?run=`, `GET /api/files/read`, `GET /api/files/raw` (sandboxed CSP), `PUT /api/files`,
  `POST /api/files`, `POST /api/files/rename`, `POST /api/files/delete`. Root: the run's workspace, else the
  `workspace` setting. User actions are audited.
- `bubs_core/skills.py`: `page()` (31 roles, packs with kind core/topic/own, load words, credit, off, `used` from
  the run trace), own skills in `BUBS_HOME/skills/own/<role>/<slug>.md` (4000 bytes, 20 per role, optional
  "Load words:" line), turned-off topic packs in `BUBS_HOME/skills/settings.json`. API: `GET /api/skills?runs=`,
  `GET /api/skills/packs/{id}`, `PUT /api/skills/off`, `POST /api/skills/own/{role}`,
  `DELETE /api/skills/own/{role}/{slug}`. The orchestrator skips off packs, adds own skills after the safety
  policy, and traces `skills` (packs sent) per task.
- `GET /vendor/{name}` serves `codemirror.js`, `fileshelp.js` and `skillsview.js`, byte-identical copies of
  Desktop's (test). Web UI: Files and Skills sections. The run page's change card now signs in like the rest of
  the page.
- Desktop 0.21.0: `files_create/rename/delete`, `skills_*` commands, `fileshelp.js`, `skillsview.js`, CodeMirror
  bundle adds search and gutter markers. Tests: `tests/test_app_files_skills.py`, `desktop/tests/skillsview.test.js`.

## 2.0.0b44 (2026-12-30): a security check at the end of every build

- `bubs_core/seccheck.py`: `check(root)` reads files only (no model, nothing run) and returns findings
  `{level fix|note, kind, title, file, line, evidence (keys masked), fix}`: secret-in-page, secret-in-code,
  env-not-ignored, env-served, files-served, open-admin, open-database (Supabase RLS / `using (true)`,
  Firebase rules), sql-injection, debug-on (note). `probe_paths()` and `probe(port, paths)`: plain GETs with no
  cookies to admin and `/api` routes from the build's own code (no parameters or data-changing words), judged by
  `judge()`; a page equal to the app's answer for an unknown address is no evidence.
- `orchestrator._security_check`: after the code and start checks, before the browser test, on runs that saved
  files. Findings in files this run wrote (`ours`) get one `security-fix` task (the last builder role,
  `fix_only`, inside `over_limit`), then the folder is read again; left findings make the run partial. The
  browser test runs the probes after its journeys (`report["security"]`). Report in
  `BUBS_HOME/security-checks/<run>.json`; `GET /api/runs/{id}/security`; `finish.gaps` kind `security`; the
  Captain's answer gets a "Security check" section that never calls the build secure.
- Desktop 0.20.0: `browsertest.rs` `slim_security`, `browsercard.js` `securityPart`. Web UI: `secBox`.
  Tests: `tests/test_app_security_check.py`.

## 2.0.0b43 (2026-12-30): memory that asks first

- `bubs_core/remember.py`: `offer()` runs at the end of a run (before `run_end`, never on cancel) on the
  person's words only (`plan["request"]`, else `plan["goal"]`; nothing for `finish` or `workflow` runs). Up to
  `MAX_OFFERS` = 3 memories with status `candidate`, source `offer`, `source_ref` `run:<id>`, 30-day expiry.
  Candidates are never retrieved into prompts. `ok_to_keep()` refuses secrets and, unless `allow_sensitive`,
  personal details; a declined offer is recorded as `memory_declined.<hash>` and not offered again.
- API: `GET/POST /api/memory-offers` (keep with edits and scope, drop, add a note), `GET /api/memory-kept`,
  `PATCH /api/memory-kept/{id}`; setting `memory_offers` (default on). Project runs set the memory scope to
  `project:<id>`.
- Desktop 0.19.0: `src-tauri/src/memory.rs`, the card under a finished request and Settings' "What Bubs
  remembers". Web UI: the card under a finished run. Tests: `tests/test_app_memory_offers.py`.

## 2.0.0b42 (2026-12-30): the browser test's false alarms

- `browsertest.py` HELPER: `words`/`squash`/`spaced` matching (case, punctuation, text split across tags);
  `sender(form)`: a click whose words aren't found after a fill presses the form's one send button; `changed()`
  (a send that changes nothing fails); `signals()` (script errors, 5xx requests); `map()` lists `forms[].send`.
- `Tester`: `repair(ask)` callback, at most `MAX_REPAIRS` = 6 per test (`orchestrator._journey_repair`,
  `REPAIR_PROMPT`, page text fenced as untrusted); every pick and quote is checked on the page. Journeys get
  `result` passed/failed/unsure and steps a `cause` app/test; a guessed address that 404s is unsure; a
  surveyed page's own load errors stay in the page checks. Survey opens one page per address shape.
- Report: `unsure` list and `failed` count; only failed journeys are `problems` (so partial status and Finish
  gaps). `result_of()` reads older reports. `finish.brief` says not to rename working buttons.
- Desktop 0.18.0 and the web UI: "?" couldn't test. Tests: `tests/test_app_browser_false_alarms.py`.

## 2.0.0b41 (2026-12-30): web page sign-in

- `GET /` serves the page with no token in it. `POST /api/web/code` (token required) gives a one-time code
  (`WebCodes`, 2 minutes, single use, at most 50 open). `POST /web/session` trades a code, or the token pasted
  by hand, for the `bubs_web` cookie (HttpOnly, SameSite=Strict, 30 days), signed with HMAC-SHA256 of the
  token, so it survives restarts and a rotated token ends it. `POST /web/signout` clears it.
- `/api/` accepts the `X-Bubs-Token` header (scripts, Desktop, the MCP server) or the cookie together with an
  `X-Bubs-Web` header, which the page sends.
- `bubs-app open` opens `/#code=...` (the code stays in the address's fragment). `serve` in a terminal also
  prints a sign-in link that works once, for 15 minutes; Desktop's engine and services don't print one.
- Web UI: a "Sign in to Bubs" box when the page isn't signed in.
- Test: `tests/test_app_web_signin.py`.

## 2.0.0b40 (2026-12-30): see what a request changed, and undo it

- `changes.py` and migration `009_changes.sql` (`change_sets`, `file_changes`, `change_blobs`). `tools.builtin()`
  gives the registry a `Recorder`; `write_file` and `delete_file` call `before()` / `after()`, so the first
  state of each path a run touches (bytes kept once each by SHA-256, up to `KEEP_BYTES`, 5 MB) and its last
  state are kept, with the role that saved it (`Registry.actor()`). Folders a save created are rows too.
  `Orchestrator.run()` and `retry()` call `begin()` / `end()`; both list the folder (size and time only,
  skipping `SKIP_DIRS` such as `node_modules` and `.git`, up to `SCAN_FILES`) so other changes are shown.
- `changes.summary()`, `diff()`, `undo()`, `redo()`. Undo restores a path only if it is still as the run left
  it (by SHA-256, checked again just before a temporary file replaces it); a path changed since is skipped
  unless it is in `anyway`. Every undo is a change set of its own, so `redo()` is an undo of the undo and a
  forced undo loses nothing. Created folders are removed only when empty. Refused while the run is going
  (a run stopped by a crash counts as ended once recovery marks it).
- `Bubs.changes()`, `Bubs.undo()` (holds the run slot). Web API: `GET /api/runs/{id}/changes`,
  `GET /api/runs/{id}/changes/diff`, `POST /api/runs/{id}/undo`, `POST /api/runs/{id}/redo`; a run can't
  start during an undo. CLI: `changes <run> [path]`, `undo <run> [paths] [--anyway]`, `redo <run>`.
- Web UI: "What this changed" under a finished run, with each file's lines, Undo this request, Undo anyway
  for a file changed since, and Redo.
- Test: `tests/test_app_undo.py`.

## 2.0.0b39 (2026-12-30): no name lookup in the local test server

- `browsertest._static_server()` binds without `socket.getfqdn()` (`HTTPServer.server_bind` calls it, and it
  stalled the macOS CI runner). The booking app in `tests/test_app_trustworthy_checks.py` does the same, and
  its tests check that the app answered before they book. Test: `LocalServerNeedsNoName`.

## 2.0.0b38 (2026-12-29): Bubs' own checks are trustworthy

- `codecheck._first_arg()`: `express.static` and `sendFile` judge only the first argument (plus `root:` from
  `sendFile`'s options), so `{ maxAge: '1h' }` is not a folder.
- `tools.read_window()`: `read_file(path, start_line=1)` returns a long file in parts of `READ_CHARS` (8,000)
  with a line range and a "goes on" note. `orchestrator.tool_text()` cuts a tool answer at
  `TOOL_RESULT_CHARS` (12,000) and says so (it was a silent cut at 8,000).
- `browsertest`: `JOURNEY_PROMPT` asks for the main job first; `sends_form()`, `SEND_AGAIN` (one more journeys
  call when the pages have fields and no journey fills and then clicks); the report has `forms`, each
  journey `sends_form`, and `untried` (summary line "NOT TRIED"). `register_team()` adds `try_in_browser`
  (a run tool) for one journey against the app started with `start_app_for_testing`.
- `runcheck.Scratch`: `run_project_script` (except install and build), `start_app_for_testing`, `start_check`
  and the browser test run in a temporary copy, with `node_modules`, `.venv` and `venv` linked; results
  say `where`. Over 5,000 files or 200 MB runs in place and says so. `data_files()` / `sweep_test_data()`:
  database files new since the run started and not saved by a role go to `BUBS_HOME/test-data/<run>/<time>/`;
  `SWEPT_FOOTER` in the answer.
- Briefs: `TEST_DATA` (the copy, start data made when missing), `TEST_REPORT` (bugs must be seen; read a whole
  file before saying it lacks something), `TEST_BUILD` mentions `try_in_browser`.
- Test: `tests/test_app_trustworthy_checks.py`.

## 2.0.0b37 (2026-12-29): the Captain's plan in a fixed shape

- `planning.plan_schema(roles, tech)`: the plan's JSON Schema (closed objects, role ids as an enum, `tech`
  required when the Captain picks the stack). `PLAN_RULES` says the skill's text plan layout, cards and
  questions don't apply; `PLAN_LAST` ends the planning request.
- `Request.json_schema`: sent as Anthropic `output_config.format`, OpenAI Responses `text.format`
  (`json_schema`, not strict), Gemini `responseMimeType` + `responseJsonSchema` (only without tools), Ollama
  `format` and OpenAI-compatible `response_format`. Other requests send nothing new.
- A planning call refused for the setting (a 400 naming the schema or format, or Anthropic's
  `schema_enforcement_failed`) is sent once more without it, and the plan says so in `schema_note`.
- Test: `tests/test_app_plan_shape.py`.

## 2.0.0b36 (2026-12-29): the browser test and Finish this

- `browsertest.py`: finds Chrome, Chromium, Edge, Brave or Firefox (or `BUBS_BROWSER`), runs it headless with
  a temporary profile, a dead proxy for every address but 127.0.0.1, and drives it over the DevTools protocol
  (Chromium) or WebDriver BiDi (Firefox) with a stdlib WebSocket client. `survey()` opens up to 6 pages from
  the start page (skipping log-out and delete links) on 390 and 1280 px screens; `journey()` runs go, click,
  fill, choose, see and not_see steps and refuses a journey that never checks the page. Report and PNGs in
  `BUBS_HOME/browser-tests/<run>/`.
- The hidden tool `browser_test` (level external, a run tool: how often it asks is `run_check_ask`) runs at
  the end of a build that saved files, with running code on, after the code and start checks pass. A plain
  site with an `index.html` and no start script is served by a small local server. The journeys come from one
  call (task `browser-test`, the qa-tester's model) that is skipped when it and the final answer wouldn't
  fit the cost or token limit. Problems make an `ok` run `partial`; the synthesis gets a Browser test section.
- `runcheck.safe_env()`: the environment for built code and the test browser, without `BUBS_*` or any
  variable named like a key, token, secret or password. Used by the start check and the team's run tools.
- `finish.py`: `gaps()` from run_tasks, critic FIX lines not settled (`not_approved`), the code check, start
  check, technology check and browser report; `preview()` and `brief()`. `POST /api/runs/{id}/finish` starts a
  follow-up with `after`, the run's folder, project and permissions; it never asks the technology question,
  and `earlier()` accepts a run that finished nothing for it.
- API: `GET /api/runs/{id}/browser`, `GET /api/runs/{id}/browser/{name}.png`, `GET`/`POST /api/runs/{id}/finish`.
  The web app's CSP allows `blob:` images (the screenshots are fetched with the token).

## 2.0.0b35 (2026-12-29): the look of a build

- `tech.STYLES` (custom, material, apple, astryx), `check_style()`, `style_named()` and `style_brief()`.
  `question()` adds `style_question` and `styles`; an answer's `style` is kept on the tech record (and in
  `projects.tech`), `resolve()` applies a look the request names, else the project's or earlier run's.
- `brief()` and `captain_rule()` add the LOOK line; the style id joins the words that load topic packs, so
  the designer gets `designer-<style>.md`. "You choose" keeps the person's look on the Captain's stack.

## 2.0.0b34 (2026-12-29): role packs from the best published skills

- Expertise packs updated for all 31 roles and new topic packs: developer-web, db-engineer-postgres,
  architect-system-design, qa-tester-web, designer-material, designer-apple, designer-astryx.
- `catalog.load_words()`: a topic pack's "Load words: a, b." line. The orchestrator adds a topic pack
  when the goal, the task or the technology's label and parts name its topic or one of its load words.

## 2.0.0b33 (2026-12-29): Bubs asks which technology

From the b31 cafe run: the architect designed Next.js + PostgreSQL + Prisma, the developers built plain
Node with a JSON file, and nothing in Bubs held them to one choice.

- New `bubs_core/tech.py`: a small catalog of stacks (`STACKS`), `resolve()` (the person's answer, the
  request naming one, the project's saved answer, the run followed up on, the folder's code, else ask),
  `question()` (three options with one recommended, `auto` = "You choose", `other` = typed; no model
  call), `brief()` (the rule every task gets), `check()` (compares package.json, requirements.txt,
  pyproject.toml, composer.json and friends with the choice).
- `POST /api/runs` answers `{"ask": {...}}` instead of starting a run when a build has no technology.
  Send the same request again with `"tech": {"choice": "<id>" | "auto" | "other", "text": ..., "learn":
  bool, "remember": bool}`; `remember` saves it on the project (new `projects.tech`, migration 008;
  `PATCH /api/projects/<id>` with `"tech"`, `null` to ask again). `GET /api/tech` lists the stacks.
- `Orchestrator.plan(..., tech=, learn=)`: `plan["tech"]` is held for every task (a TECHNOLOGY line in each
  brief; reviewers treat another stack as a FIX), the Captain is told it is fixed, and with `auto` the
  Captain's own `"tech"` pick is held the same way. A plan can't bring a technology of its own. After the
  code tasks, `tech_check` is traced, the next code task and reviewers get a "Technology check" section
  when it fails, the final answer says so, and the run is `partial`.
- Learning: with `learn` and a researcher role, a `learn` task runs first (`web: true`: web search for that
  task only, when the AI can search, even with `web_search` off) and writes a Markdown skill from official
  docs. Every task gets it as `<<UNTRUSTED LEARNED SKILL`. It is saved as a pending skill
  (`skills_learned`, migration 008); later runs use it only once kept (`GET /api/skills/learned`,
  `POST /api/skills/learned/<id>/keep`, `DELETE /api/skills/learned/<id>`), still as untrusted data.
- Web app: the question appears under the request, the project editor has "Technology for builds", and
  Settings lists learned skills to read, keep or remove.
- Test: `tests/test_app_tech_choice.py`.

## 2.0.0b32 (2026-12-29): the cost limit is a limit

From the b31 cafe run: a $0.25 `run_cost_limit` ended at $0.3006.

- `run_cost_limit` and `run_token_limit` are checked before every model call inside a task (with the
  previous call's cost as the estimate for the next), before the wrap-up after the last tool step, and
  before the Captain's final answer (with the run's average call as the estimate). A task stopped by them
  ends `unfinished` ("stopped at the run's cost limit"), its output says which files it wrote, and the
  trace has `token_limit` with `"at": "inside the task, after N steps"`. With no room for the final answer,
  Bubs writes a plain summary of each task's status instead (no model call).
- `Orchestrator.REVIEW_RESERVE` (0.2): while a security or critic task in the run hasn't started, other
  roles' tasks, corrections and calls may use only 80% of each limit. Reviews may use all of it.
- The Captain's first plan, when it holds no JSON at all, is kept as `plan["rejected_excerpt"]` (the
  reply's first 300 characters) so the cause can be found.
- Code roles that can run the build get a TEST_DATA brief: test against separate data (DATA_FILE,
  DATABASE_URL) or reset the data file, and say which.
- Test: `tests/test_app_cost_limit_holds.py`.

## 2.0.0b31 (2026-12-29): whole builds get further

From the b30 cafe run (Haiku 5.5), which built the core but no pages or admin panel:

- A run started with `save_files` (a project's choice) now replaces files in its folder without asking too.
  The first time a file is replaced in a run, the old one is copied to `BUBS_HOME/replaced/<run>/`.
  Write-level tools other than `write_file` still ask. Deletes, external and financial tools always ask.
- `tools.Granted`: an approver's automatic yes from a standing grant. The audit log records it as actor
  `bubs`, decision `auto-allow`, with the grant's reason, never as `user` / `allow`.
- New task status `unfinished`: the task answered but its work isn't done (it saved nothing as a code role,
  its saves were refused or unanswered and it saved nothing, it used all its tool steps, or its last reply
  was cut off). `reason` says which; `files` lists what it wrote. Dependents still run, a critic can send it
  back, a correction that finishes the work makes it `done`, and the run is `partial`.
- Code roles (developer, builder, db-engineer, devops) get twice `max_tool_steps` and start with up to
  16,384 output tokens (never above the reply ceiling). A cut-off reply that is split no longer counts as
  a tool step. The dispatcher's hard time limit follows the larger step budget.
- In a build, `planning.critic_checks_code` makes every critic depend directly on the code tasks before it,
  so a FIX sends the developer back. A code role's revision brief says to fix the files with write_file.
- `planning.extract_json` mends unescaped quotes and raw line breaks in strings, comments, smart quotes,
  Python's True/False/None and missing closing brackets before asking the Captain to repair a plan.
- The "over the cap" plan warning counts distinct roles, not tasks.
- A task whose role card or brief names a hand-off file (product.md, design.md, ...) that no earlier task
  writes and the folder doesn't have is told not to look for it.
- `codecheck.check` reports pages, views, templates and static folders that the code serves by a fixed name
  and that don't exist (`res.sendFile`, `express.static`, `res.render`, `render_template`, `send_file`,
  `FileResponse`, `StaticFiles`).
- A build that ended with running code off gets `run_offer` in its result, and its final answer ends with a
  fixed line saying nobody ran it and how to turn on Run code.
- Test: `tests/test_app_whole_builds.py`.

## 2.0.0b30 (2026-12-29): projects, replies and voice

- Projects (migration 007): `GET/POST /api/projects`, `GET/PUT/DELETE /api/projects/{id}`, and
  `GET/POST /api/projects/{id}/knowledge`, `DELETE /api/projects/{id}/knowledge/{item}`. A project has a
  name, colour, folder and permissions (`save_files`, `run_check`, `run_check_ask`). `POST /api/runs`
  takes `"project"`: the run uses its folder and permissions and gets its knowledge as a document.
- Replies: `POST /api/runs` takes `"reply_to": {"run", "task"}`. The run follows that one, with that
  task's output as a document, and is refused (409) while that run is still going. `GET /api/runs` shows
  `project`, `reply_run`, `reply_task` and `reply_role`.
- Voice: `GET /api/voice`, `POST /api/voice/model` (downloads whisper.cpp's ggml-base-q8_0.bin from
  Hugging Face once, SHA-256 checked) and `POST /api/transcribe` (16 kHz 16-bit mono WAV, base64, up to
  5 minutes, never kept). Settings `voice` (`local`, the default, or `provider`) and `voice_provider`
  (`openai` or `gemini`). On-computer speech needs the optional `voice` extra (pywhispercpp).
- The web app: projects page, project picker and knowledge, Reply and *Add to project knowledge* on each
  result, a Talk button, approvals that show the file, folder and content with *Allow all saves in this
  folder*, and the provider's model list in Settings.

## 2.0.0b29 (2026-12-28): the team runs and tests what it builds

- With running code on (the `run_check` setting, or `"permissions": {"run_check": true}` in a run's plan,
  for a choice made when a project is set up), the developer, tester and critic get four tools:
  `run_project_script` ("install", "test" or a script named in package.json; for Python, pip install -r
  requirements.txt and pytest), `start_app_for_testing` (npm start on a free local port),
  `open_app_page` (GET or POST to that app on 127.0.0.1, cookies kept) and `stop_app`. No free-form shell.
  Their briefs say how to test a build, every claim names the command or page and what came back.
  Developers fix and re-run, and reviewers report as FIX. An app a role started is stopped when its run ends.
- How often running code asks is the new `run_check_ask` setting: `never` (the default), `run` (one yes
  covers the rest of the run) or `each`. A run's own `permissions.run_check_ask` wins. The web app's
  Settings has the choice under the Run code flag. In read-only mode these tools never run.
- With running code off, the tools aren't offered, and a build's review ends with how to turn it on.

## 2.0.0b28 (2026-12-28): waiting for you no longer times a task out

- A task's time limit pauses while it waits for your yes, and counts from its latest progress (a model
  call, streamed text, a tool), not from its start. In a real pet food run (Opus 5.5, restricted mode) the
  developer's file save waited for a yes until the whole task's limit (about 6 minutes) ran out, so no code
  was built and the two code tasks after it were skipped. A call that hangs with no progress still times
  out after the same limit, and no task runs longer than `task_timeout` x (`max_tool_steps` + 3).
- Only a real no is logged as a denial. An approval nobody answered is `no-answer` in the audit log, and
  one dropped because its task was stopped is `stopped`, where both used to be `deny-by-user`. The model
  is told nobody answered, and to put what the tool would have done in its reply.

## 2.0.0b27 (2026-12-28): a folder per run, approvals that name the folder, whole model lists

- `POST /api/runs` takes `workspace`: the folder this run's file tools work in (Bubs Desktop asks for one per
  chat). It must be a full path to a folder, or a new folder inside one that exists, and never `/` or the
  home folder itself. It is kept with the run (`GET /api/runs` shows it as `workspace`), a retry uses it,
  and a run that names none goes back to the configured `workspace`, so a folder never carries over.
- A tool approval names the folder it would act in (`folder` in `GET /api/approvals`).
- Fewer approvals for a build. `POST /api/runs` with a `workspace` and `"save_files": true` lets that run
  create new files in its folder without asking; replacing an existing file still asks. An approval for a
  write-level tool says `run_scope: true`, and answering it with `{"allow": true, "scope": "run"}` allows
  every later write in the same run and folder. Deletes, external and financial tools ask every time, and
  every grant ends with its run.
- Anthropic's model list asks for up to 1000 models (the API sends 20 by default), newest first. Gemini's
  lists only models that can generate text, up to 1000.

## 2.0.0b26 (2026-12-28): Bubs as an MCP server for AI apps on your computer

- New `bubs-app mcp-server`: an MCP server over stdio, so Claude Desktop, Cursor, Claude Code and other AI
  apps on the same computer can start a Bubs team, follow it and read its results. Seven tools:
  `bubs_status`, `bubs_suggest_workflows`, `bubs_start_run`, `bubs_get_run`, `bubs_get_result`,
  `bubs_list_runs`, `bubs_cancel_run`. Local only: it talks to the Bubs app already running (Desktop or the
  web app) over its loopback API, so nothing is hosted and keys stay on your computer. See
  [MCP_SERVER.md](MCP_SERVER.md).
- Another app can't start a run that could bill you unless a cost limit per run is set (`run_cost_limit`);
  the offline demo model, Ollama and LM Studio need none. Backup AIs and the AI per kind of task count.
- Approvals stay with you: no tool answers or lists the details of one. `bubs_get_run` says a run waits
  for your yes in Bubs Desktop or the web app.
- `bubs-app mcp-server --print-config` prints the entry to paste into an AI app's MCP settings.
- `serve` writes its address to `BUBS_HOME/app-address.json` (mode 600, no secret) and removes it when it
  stops, so the MCP server finds Bubs Desktop's built-in engine on whatever port it picked.

## 2.0.0b25 (2026-12-28): a build is checked as one program, and one task owns the core

- **Code check (reads files, runs nothing).** After a code task writes code, Bubs reads the workspace's
  code as one program (`bubs_core/codecheck.py`). It checks that package.json's `main` and the file its
  `start` script runs exist. It checks that every relative import (`require`, `import ... from`, Python
  `from .x import y`) names a file that exists, and that every name taken from such a file is one it
  exports or defines. It also checks that every package a JavaScript file requires is listed in
  package.json. JavaScript (CommonJS and ES modules, TypeScript endings) and Python are covered. Exports
  built at run time are not judged.
  - The task that wrote the code gets one fix turn with the problems, in its own conversation.
  - The security review, QA and the critic get the current result as a "Code check" section.
  - The final answer gets the whole run's result. A run whose code still has problems ends partial, not
    ok.
  - On the fifth cafe run's files it reports the crash (`requireRole` taken from auth.js, which doesn't
    export it) and the clash between the in-memory db.js and the 13 files that took `query` from it.
- **One code task at a time, building on the core.** In a software build, code tasks (developer,
  builder, db-engineer, devops) run one after another in plan order: `planning.chain_code` adds the
  missing dependency, and it is listed in `plan["tidied"]`. Each code task gets a "Code so far" section
  listing every code file, the names it exports, and package.json's start script and dependencies. It
  is told to build on those files and never write a second entry file, server or data layer. The
  Captain's rules say the same, and fold planning roles into the architect and the core task.
- **A plan that fits the size.** If the Captain's plan for a software build still gives the work to more
  roles than the size allows after the one ask, Bubs uses its staged build plan (architect, core
  developer, designer, pages developer, critic) and says so in the plan note. The fifth cafe run had 10
  roles where a squad allows 4, and the money ran out before the critic's fixes.
- **The goal can't add limits.** The Captain's rules say the plan's goal restates the request and never
  adds limits, redactions or conditions the user didn't ask for. In one MCP check it had added "with any
  check word redacted".
- **A timed-out call has a price.** A call that Bubs gave up on is recorded as an estimate, from what was
  sent and what had streamed back, instead of a call of unknown usage.
- **Run check, opt-in (the `run_check` setting, off by default).** Aditya chose this on 28 Dec 2026.
  After a build whose code check is clean, Bubs may install and briefly start the app: `npm install`, then
  `npm start` for 15 seconds with `PORT` set to a free local port. Then it stops the process and reports
  whether the app started, whether it answered on the port, and the last lines of output if it crashed.
  The tool's level is "external", so it asks each time in every tool mode, and with nobody to ask it does
  not run. Models never see it as a tool. It is in Settings in the web app.
- Found by the fifth real cafe-system run (app 2.0.0b23, Anthropic, Claude Haiku 5.5, $0.24 of a $0.25
  limit, 16 minutes). It wrote 47 files, and security, QA and the critic ran, but `npm start` crashed at
  once. Tests: tests/test_app_core_starts.py (the run check's tests use a fake npm and are skipped on
  Windows).
## 2.0.0b24 (2026-12-28): MCP tested against real servers

- Tried against ten published MCP servers with no AI key: the official filesystem, memory, everything, git,
  time and fetch servers over stdio (and "everything" over Streamable HTTP), a server built with the
  official Python SDK, and the remote DeepWiki, Hugging Face, Cloudflare docs and Context7 servers. The
  list is in [MCP.md](MCP.md#tested-with).
- Gemini: tool schemas are cut to the subset Gemini's `parameters` accept. Every official MCP server sends
  `$schema`, and Gemini refused the whole request over it (`Unknown name "$schema"`), and likewise over
  `additionalProperties`, `x-...` keys and `$ref`. Local `$ref`s are inlined, `oneOf` becomes `anyOf`,
  `const` a one-value enum, and `["string", "null"]` one type plus `nullable`.
- A stdio server now gets your proxy and certificate settings (`HTTPS_PROXY`, `NO_PROXY`, `SSL_CERT_FILE`
  and the like). Without them `mcp-server-fetch` couldn't fetch anything behind a proxy. Provider keys
  still don't reach it.
- HTTP servers get the user agent `bubs-app/<version>`: Cloudflare-hosted servers answered Python's
  default with HTTP 403 (error 1010). An HTTP error now shows the server's own words.
- A program named without a folder (`npx`, `uvx`) is looked up on `PATH`, so it can start on Windows.
- A server that stops while starting shows its exit code and the end of its error output. Resource links
  are shown as `[link: name uri]` instead of hidden. Start-up waits the server's full timeout, since
  `npx -y` and `uvx` may download first.

## 2.0.0b23 (2026-12-28): a thinking model's conversation stays valid, and reviews check what exists

- A role's history is sent back unchanged when the model thinks. Current Claude models bind each thinking
  block to everything before it, and Anthropic refuses a request whose earlier turns changed (HTTP 400,
  "Invalid `signature` in `thinking` block. The block is bound to a different conversation"). 2.0.0b22
  broke that rule in two ways: it shortened the file text of earlier `write_file` calls, and it sent a
  message as a plain string in one request and as a list of blocks in the next. Now earlier file text is
  shortened only when no turn carries the model's reasoning (Anthropic thinking, OpenAI reasoning items,
  Gemini thought signatures). Those steps stay cheap through the cache point instead. The Anthropic adapter
  always sends text as a list of blocks.
- If Anthropic still refuses a history with that error, the adapter sends it once more with
  `thinking.block_binding.prefix_mismatch_behavior: "drop_block"` and the beta header
  `thinking-binding-controls-2026-08-01`, so the blocks that fail are dropped instead of the task failing.
  Other bad requests are not retried.
- The security review and the critic still run when work before them failed, as long as something exists
  to check: a task before them finished, or the failed task wrote files. They are told which tasks did not
  finish and which files that work left, and the critic says whether the code can start. In the fourth
  cafe run both were skipped after the developer failed.
- A task that fails after writing files says so: its result lists them (`files`), and its reason ends with
  "before it stopped it wrote 2 files, unfinished and unchecked: package.json, src/server.js". The final
  answer had said that no code was written.
- The Captain is asked once to fit a plan that gives the work to more roles than the size allows ("it gives
  the work to 7 roles ...; use at most 4"). A second plan over the limit is kept with the warning, as
  before. When no role can search or open the web, the Captain is told to plan no research tasks that
  need live sources. The fourth cafe run had two researchers with no web access. When the first plan is
  unreadable, the part around the error is kept in `plan["rejected_excerpt"]`, so the cause can be found.
- The task-board test of a hung worker now checks that the run didn't wait for the hung call, not that it
  finished within a wall-clock time. A slow Windows runner took 15 seconds once.
- Found by the fourth real cafe-system run (app 2.0.0b22, Anthropic, Claude Haiku 5.5, $0.045). Tests:
  tests/test_app_thinking_and_reviews.py. Its fake Messages API signs every thinking block over the
  conversation before it and refuses a changed history the way Anthropic does. 2.0.0b22 fails 9 of its
  12 tests.

## 2.0.0b22 (2026-12-28): a big build starts with a core that runs, at a fraction of the tokens

- A role's tool steps no longer send every file it already wrote again. Once a `write_file` call has
  succeeded and the next step has started, its file text in the conversation becomes a short note ("4,210
  characters written to src/app.ts; read_file to see them"). The newest turn is never changed. On
  Anthropic, each tool step also puts a cache point on the newest message, so the conversation so far is
  read from the cache. In the third real cafe run one developer read 738,229 input tokens over 22 steps.
  An offline test of 12 files now sends about one file's text per step instead of all of them.
- In a software build, the first code task delivers a core that starts: the package manifest, the entry
  file, the data setup and the main user path, with integrations as stubs. Code roles are told to write
  those first. Roles that aren't code roles write at most 2 short files.
- Every role except the critic is told that nobody can answer questions during a run. It should pick a
  sensible default, keep going, and list its choices. When no tool can run code, roles are told to write
  code that should run and mark it unverified. Before, a developer stopped and sent back a list of blockers.
- The expertise pack's heading says it is included in the prompt, so roles stop calling `read_file` for
  it.
- The Captain's plan is read past trailing commas without a repair call. A role named by a title or a
  common alias ("QA", "Judge") becomes its id, and a dependency on a task that doesn't exist is dropped.
  What was changed is listed in `plan["tidied"]`. The third cafe run's first plan failed on exactly that
  kind of comma.
- Found by the third real cafe-system run (app 2.0.0b20, Anthropic, Claude Haiku 5.5, $0.20): every role
  finished and 26 files were saved, but there was no package.json, entry file, database code, guest menu
  or order code, so nothing could start. Tests: tests/test_app_build_core.py.

## 2.0.0b21 (2026-12-27): workload balancing and a shared task board

- Tasks no longer wait in waves. Each task starts as soon as its own dependencies have ended, a worker of its
  role has room and the limits allow it. Before, a task whose input was ready still waited for every other
  task at the previous dependency level, and a task queued behind `parallel` was marked running and could
  time out before it started.
- A shared task board, kept in the database (migration 006): Backlog, Pending, In progress, Review, Rework,
  Blocked, Done, Failed. Done now means a separate critic approved the work; finished but unchecked work
  stays in Review, and work no critic checks is marked for a person to review.
- Named workers per run, with load, history and heartbeats. Work goes to the eligible worker with the lowest
  workload score (the complexity of what it is doing, its failure rate and speed, how full it is), and ready
  tasks go in priority order (the plan's `priority` and `deadline`, and how much other work waits for them).
  Every claim is atomic; a worker never takes a role it doesn't list or reviews its own work.
- A critic's decisions apply the moment it finishes, while the rest of the team keeps working. A rejected
  task keeps its row as it was and a linked correction task (`<task>.fix1`) goes through the same
  scheduling, then a second review. `scheduler.max_rework` (default 1) bounds the rounds; after that a
  person decides.
- Resource limits: at most one call at a time to a model on this machine (Ollama, LM Studio, localhost) by
  default, optional limits per kind of task, and an optional memory or load gate that slows to one task.
- An approval wait no longer holds up the rest of the plan. The orchestrator's task retry now backs off
  (1 s doubling, or the service's Retry-After). A restart releases the board of a run that stopped.
- The run page has a Task board (Kanban, workers, critic decisions, assignment history), updated live, and
  Home shows board totals. New read-only calls: `GET /api/runs/{id}/board`, `GET /api/board`.
- A run ends `ok` only when every task finished and nothing a critic checked was left unapproved. A FIX that
  its correction didn't settle, a FAIL, or a review with no verdict now makes the run `partial` (trace
  event `not_approved`). Before, the third real cafe run (2.0.0b20) ended `ok` after the critic said FIX.
- New setting `scheduler` (all optional): see docs/SCHEDULING.md. The audit behind this is in
  docs/SCHEDULING_AUDIT.md. 48 new tests in tests/test_app_board.py.

## 2.0.0b20 (2026-12-27): big builds are written file by file

- A role that can write files is told to write each file with its own `write_file` call, a few per reply,
  each under about 300 lines, and not to paste code into its reply. If its reply is still cut off at the
  reply limit, Bubs asks it (up to 3 times) to go on with one file at a time at the same limit, before
  giving it more room. Before, a developer that put the whole app in one reply was only given more room, ran
  past every limit, and saved nothing.
- A role gets up to 20 tool steps (was 6), so it can write a real app's files. When it uses them all, its
  files stay written and Bubs asks it once for a summary of what it finished and what is left, instead of
  failing the task.
- The critic still checks the work that finished when one stage fails, and is told which tasks are missing.
  Before, one failed stage left the whole run unchecked. Other roles still wait for all their inputs.
- A role building on several outputs is told who owns what when they disagree (the designer for the look,
  the architect for the structure, the product manager for scope). The Captain gives each decision to one
  role, and Bubs's own build plan keeps colours out of the architect's blueprint.
- A file write that needs a yes, in a run with nobody to ask (started from a script), is logged as
  `no-one-to-ask` and the role is told not to try again. Before, it was logged as "denied by user".
- Found by the second real cafe-system run (app 2.0.0b19, Anthropic, Claude Haiku 5.5, $0.045): the plan
  and the team were right, but the developer's single reply ran past 8,192 and then 16,384 tokens, no code
  was saved, and the critic was skipped. An offline test now runs a developer that tries exactly that
  (tests/test_app_file_by_file.py).

## 2.0.0b19 (2026-12-27): a different AI for each kind of task

- New setting `team_ai`: give a kind of task an AI of its own, as `{"engineering": {"provider": "openai",
  "model": "gpt-6.2-sol"}, "checking": {"provider": "gemini"}}`. The kinds are `engineering`, `product`,
  `strategy`, `growth`, `operations` and `core` (the role cards' teams) and `checking` (the Judge). A kind
  left out uses the main AI, which also always runs the Captain (planning and the final answer) and custom
  roles. A kind's own AI wins over `model_tiers`; each keeps the backup models (`fallbacks`), and one on the
  main provider keeps its `base_url`. Its key is that provider's usual key.
- The cost limit counts the kinds' models, the usage ledger records the AI that really answered, provider web
  search is used only where the answering AI has it, and a reloaded key (`POST /api/keys/reload`) rebuilds them.
- `doctor --json` adds `ai_by_kind`: the AI each kind runs on, and where its key comes from (never a key).

## 2.0.0b18 (2026-12-27): the Judge blocks only on real faults

- The built-in skill carries plugin 1.6.5's Judge text: FIX only for a fault it can show that breaks a line
  of the request, and everything else under NOTES, which never changes the verdict. The app still reads
  only the `VERDICT:` line and per-task `PASS`/`FIX` lines, so nothing else changes.

## 2.0.0b17 (2026-12-27): what Bubs Desktop 0.7.0 needs for chats and setup

- `GET /api/runs` names the run each follow-up continues (`after`), so Bubs Desktop groups a request and its
  follow-ups into one chat. Null for a run that starts a new one.
- `POST /api/keys/reload` reads `service.env` again and rebuilds the provider, so a key saved there works
  without a restart. It answers with variable names and where the key comes from, never a key.
- `POST /api/shutdown` stops the app, as Ctrl+C would. Refused while a run is going.
- An AI key pasted into the API token file by mistake is no longer used as the app's password: the app
  stops with advice on where the key belongs, and leaves the file as it is. A token Bubs makes never starts
  like an AI key.

## 2.0.0b16 (2026-12-27): big jobs no longer fail on a cut-off reply

- A reply that stops at the output limit (`max_tokens`) is now noticed on every provider. Bubs asks the same
  step again with twice the room, up to the new `max_tokens_ceiling` setting (16,384 by default), instead of
  retrying at the same limit. This covers the Captain's plan, each role's turns and the final answer. A
  cut-off reply's tool calls never run. At the ceiling, cut-off text is kept and marked incomplete, and a
  cut-off tool call fails with a reason that says what to change.
- On Anthropic, a file write cut off part way was reported as "a tool call's input was not valid JSON", a
  server error, and retried at the same limit. It is now seen as a cut-off reply.
- `max_tokens` is 8,192 for new installs (was 2,048). Existing settings are kept; the growth above covers them.
- Failed calls are counted: a call that broke after it started is in the usage ledger (the provider's own
  count, or a labelled estimate), so the run's cost and the token and cost limits include it. Before, only
  calls that succeeded were counted. Spend on a model that failed before a fallback answered counts too.
- When the Captain can't plan, a request to build software (an app, a system, a website) gets a staged
  team: architect (blueprint), developer (core backend), designer (screens and theme), developer (pages on
  top of both), then the critic. Each stage hands back something usable. Before, Bubs matched words and
  could pick a caller and a content writer for a software build, with no developer.
- The Captain is asked to split a large build into stages that each deliver something usable, and to keep
  the plan short.
- Found by a real run (Anthropic, Claude Haiku 5.5): a cafe management system request produced nothing,
  because both planning calls and every role's file write stopped at 2,048 tokens. An offline test now runs
  a job of that size end to end (tests/test_app_cut_off.py).

## 2.0.0b15 (2026-12-27): code keeps its indentation between roles

- Bubs shrinks whitespace in role outputs, attached files and memory before sending them on. That step
  also removed every line's leading spaces, so code a developer wrote reached the critic and the final
  answer flat. Python code copied into the final answer no longer ran. Leading indentation is now always
  kept, and fenced code blocks keep their inner spacing too.
- The Captain's plan is found in replies that wrap it in a code fence, or have other JSON (such as an example
  from the request) before or after it. Before, any brace after the plan made the whole reply "not valid
  JSON".
- Both were found by the first paid pilot of the full-team test (evals/team-test).

## 2.0.0b14 (2026-12-27): every role sees what you pasted and attached

- The Captain restates your request as a one-line goal. Until now that line replaced your words for every
  role, the critic and the final answer, so data, a spec or a draft pasted into the request reached only the
  Captain. Every task and the final answer now also get your request in your own words (as data), whenever
  the Captain's goal differs from it.
- An attached file now reaches each task in full when all the attached files together fit in half of the
  task's context budget (`budget_tokens`). Larger files still go as the passages that best match the task.
  Before, each task got at most 8 short passages (about 1,000 tokens), however small the file was.
- Found while preparing the full-team test: a team couldn't audit a file it never saw whole.
- No change to the API, the data or the page.

## 2.0.0b13 (2026-12-25): Pip moves like a bird

- On the web app page, Pip turns its head, pecks, flaps its wings and ruffles its feathers among its idle
  moves. It holds still when the computer asks for reduced motion.
- No change to the API, the data or the rest of the page.

## 2.0.0b12 (2026-12-25): constant-time token checks

- The web app compares the API token, and a retry's preview token, in constant time
  (`secrets.compare_digest`), so the time a wrong guess takes says nothing about the right one.
- No change to the API, the data or the page.

## 2.0.0b11 (2026-12-25): installs and updates come from published releases

- The one-command installers (`install.sh`, `install.ps1`) now install the newest published GitHub
  release, or the release named by `--version` / `-Version`. Before, they installed whatever version was
  on the main branch, including work that wasn't released yet. A version that isn't a published release
  installs nothing and says so. Testers can still install main's build with `--main` / `-Main`.
- The once-a-day update check reads GitHub's list of published releases instead of the version on main,
  so `doctor` and the web page only offer a version you can actually download. `upgrade` downloads the
  zip and its checksum from that release and still installs nothing if the checksum doesn't match. An
  update notice saved by an older version is ignored until the next check.
- No change to the API, the data or the page.

## 2.0.0b10 (2026-12-25): the right licence in the package

- The app's package metadata (`pyproject.toml`) said MIT, while the zip ships the repository's Apache-2.0
  `LICENSE`. It now says Apache-2.0, and so does the Bubs V2 README vendored inside. Nothing else changed:
  the code, the API and the data are the same as 2.0.0b9.

## 2.0.0b9 (2026-12-25): Pip, the Captain, comes alive

- The Captain is now Pip, a plump coral bird in a navy captain's cap, the same mascot as Bubs Desktop.
  Pip sits at the top of the menu, on Home beside "What should the team work on?" or the run that is
  going, on a run's team stage, and as the Captain's picture in the run chat.
- Pip is alive: it breathes, blinks, glances around, follows your pointer, and every few seconds does a
  move of its own (a hop, a spin, a flap, a stretch, a wiggle, a head tilt, a wink, a bounce, a duck or a
  look around). It reads the room: it nods and types while a run is going, flaps for you when a step waits
  for your OK, cheers when a run ends well, and dozes after 20 quiet minutes. Clicking it gives a squish.
- On a run's stage, team members who are waiting, thinking, resting or done now fidget now and then.
- With "reduce motion" set in your system, all of this stays still.
- Only the page changed. The API, the data and every other file are the same as 2.0.0b8.

## 2.0.0b8 (2026-12-25): a new look for the app's page

- The page uses the website's colours: a navy menu down the side, grouped into Work, Team and Setup, with
  New run at the top and the AI service in use at the bottom. On a phone the menu sits across the top.
- Home shows what is running now, what needs you (approvals, with a Review button) and the latest runs, with
  the setup facts below. With nothing going, it asks what the team should work on.
- A run's page reads as a team chat. Your request, the Captain's hand-out to the team, then each role's
  result as a message from that role, with the live text of the task that is running. The Captain's final
  answer closes it, with Copy, Download and Plain text. Beside the chat: the plan as a checklist that ticks
  itself off, the animated team, and the tokens. Stop run, Retry failed tasks and the report download sit in
  the run's header. The Bubs card, feedback and the trace fold out under the chat.
- Roles show their group colour and no emoji. Status words (ok, running, failed) keep their own colour.
- Only the page changed. The API, the data and every other file are the same as 2.0.0b7.

## 2.0.0b7 (2026-12-25): roles bring their expertise

- Each task of a built-in role now carries that role's expertise pack from the vendored skill
  (`expertise/<role>.md`), because a model behind the app can't open files. It sits in the cacheable part of
  the prompt. If a call runs short of room, it is trimmed after attached documents, older history and the
  workflow text, and before the results of the tasks it depends on.
  A topic pack (`developer-laravel.md`) comes along only when the goal or the task names its topic.
  Custom roles have no pack and are unchanged.

## 2.0.0b6 (2026-12-25): the API refuses a bad goal

- `POST /api/runs` (without a plan) and `POST /api/plan` answer 400 with a plain message when the goal is
  missing, empty, not text, or over 20,000 characters, before a run slot or the model is used. NUL bytes and
  terminal control codes are taken out of the goal. Before, a missing goal started a run and a non-text goal
  gave a 500. A goal on its own still starts a run, and a second run while one is going is still a 409.

## 2.0.0b5 (2026-12-24): fixes from the stress tests

- An empty answer, or one that is mostly control or unassigned characters, no longer counts as a finished task:
  it is retried like a server error, then the task fails with the reason.
- The database waits up to 30 s for another program's write lock (it was 5 s). A lock held longer, a full disk or
  a read-only folder now gives a plain message saying what to do, instead of a raw SQLite error. Nothing saved
  before is lost.
- Planning shares one deadline across its attempts, so a provider that ignores its timeout can't stall a run
  before it starts: Bubs goes on with its own plan.
- `setup` has an Antigravity route, which copies the skill to `~/.gemini/config/skills/bubs`, the folder
  Antigravity's docs list. The Gemini CLI route still uses `~/.gemini/skills/bubs`.

## 2.0.0b4 (2026-12-24): the squad view, for Bubs Desktop

- **`GET /api/squad`** (`bubs_core/squad.py`): the run going now, else the latest run, as a squad: every role
  with its state, current task and tokens (from the usage rows, with their kind: actual, estimated, mixed or
  unknown), the run's totals and efficiency (finished tasks per 10,000 tokens, the plugin's formula), its
  tasks, its recent trace and how many approvals are waiting. Read only, and it needs the API token like every
  other `/api/` call. It answers in the same shape as the plugin widget's `status.json`, so one squad view can
  show either. Bubs Desktop (`desktop/` in the repository) uses it.

## 2.0.0b3 (2026-12-24): Docker and `open`

- **Docker**: `Dockerfile` (a normal user, data in the `/data` volume, a health check, built from the
  release folder) and `compose.yaml` with Ollama next to Bubs for a fully local setup. Inside the image the
  app listens on the container's interface (`BUBS_CONTAINER=1`); the Host check and the token still apply.
- **`open`**: opens the web app in your browser, starting it in the background first if it isn't running.

## 2.0.0b2 (2026-12-24): install with one command, run as a service, an animated team

- **One-command install** on Linux, macOS (`install/install.sh`) and Windows (`install/install.ps1`): its
  own virtual environment, the download checked against its SHA-256 before anything is installed, a
  `bubs-app` command on your PATH, no administrator rights; `--uninstall` leaves your data. Tested on Linux
  from a fresh zip; CI installs it on Linux, macOS and Windows.
- **Upgrade notifier and `upgrade`**: at most one small check a day, shown by `doctor`, `serve` and a banner
  in the web app (off with `update_check`). `upgrade` backs up the database, downloads the new zip, checks
  it and installs it into the installer's environment; other copies get the steps.
- **Background service**: `service install|status|uninstall` (systemd user unit, launchd agent, Task
  Scheduler). A persistent API token (`token`, `token --rotate`), `GET /health`, the OpenAPI schema at
  `/api/openapi.json`, and docs/API.md with the live event types. Keys for a service come from the OS
  keyring (`key set`) or a private `service.env` you write.
- **Backup models** (`fallbacks`, `fallback_on`): a failed or refused call moves to the next model; the
  trace, the live view and doctor show it; cost counts the model that answered.
- **Your profile** (`profile`, Settings, About you): name, language, tone, format and what to avoid, sent to
  every role and the final answer as style, below the security policy.
- **An animated team**: on the Runs page each role's bot acts out its live events (thinking, typing, a tool,
  checking, fixing, asking for your OK, a backup taking over, done, failed, skipped, celebrating), and the
  Team page shows a bot per role. New live event `tool`. The README's picture is an animated SVG.
- The `bubs-app` command switches the console to UTF-8 too (it used to only in `python -m bubs_core`).
- `make("mock", model=...)` keeps the model name it's given.

## 2.0.0b1 (2026-12-24): the first public beta

Everything since 2.0.0a10 under one version number. Until now, merged changes went into downloads
still called 2.0.0a10, so two files with the same name could hold different code; from here, every
change to the app's contents gets a new version.

- **Stopping at a question is clean.** Ctrl-C, or Ctrl-D at a setup or approval question, now ends with
  "bubs: stopped." instead of a Python traceback (exit code 130).
- **Install steps** rewritten: checking the download, the key per operating system, and how to upgrade
  from an earlier app with a backup first (INSTALLATION.md).

- **Memory sends only what matches.** Common words no longer count when finding memories for a task, so
  a brief stops carrying memories that only shared "the" or "for" (a test goal used to pull in 5 unrelated
  ones; now none).
- **Memories that may disagree.** "I prefer British spelling" and "Always use American spelling" are
  listed by `memory conflicts` and on the Memory page; keep one, or say both are right. Until then a
  brief gets the newer one, not both. `memory health` sums up what needs a look.
- **Suggested workflows.** When a goal matches one of the skill's workflows, Bubs names it and asks
  before using it: `run` asks in a terminal, New run shows a "Use it / let the Captain plan" card, and
  `suggest "goal"` lists the matches. Offline matching, no tokens. Workflows now carry a "Use when" line
  from their quick-start skill's description.
- **Less memory, cheaper Claude runs.** Measured with 300 demo runs of the full startup team in one
  process: peak memory grew from 34 MB to 179 MB; now 32 MB to 37 MB. The demo model kept every request
  (now the latest 50), per-task call counters were never dropped, the web app kept every run's result in
  memory (now the latest 20; the database has them all), and finished runs kept every streamed text chunk
  (now only the 3 newest finished runs keep theirs).
  On Claude, every call of a run now marks the shared security policy as its own cache point, so each role
  reads one cached copy (0.1x) instead of writing its own (1.25x), and a role card is cached only when the
  role is asked again. Bubs's model of the billed input for one full startup-team run: about 43,000
  token-equivalents before (more than the 35,000 sent), about 19,500 now. The planner writes its prompt in
  the same form so it shares that copy too. OpenAI and Gemini cache prefixes on their own and are unchanged.
- **Attach PDF, Word, Excel and PowerPoint files** to a run (`run --file plan.pdf`, or the New run picker),
  not just text files. Standard library only: Office files are read from their XML, PDFs through their
  font text maps (object streams and form XObjects included). Tested on files written by LibreOffice,
  Chromium, python-pptx and pypdf. Scanned, password-protected and unmapped-font PDFs are refused with the
  reason; with `pypdf` installed it reads PDFs instead. Zip bombs (100 MB unpacked) and XML entities are
  refused. The web app turns uploads into text through `POST /api/documents/text`; nothing is stored.
- **A smoother first run.** Found by walking a new person's path from the release zip:
  - `setup` offered only 7 of the 13 providers; it now lists them all. When a key is missing it names the
    variable, where to get a key, and how to set it on macOS, Linux and Windows. A service with no built-in
    model says so, and a typed model name that the key's model list doesn't have is flagged at once.
  - A wrong model name used to plan offline and then fail every role ("partial"). It now stops the run at
    once (HTTP 404, or the service's "model not found"), and says to run `doctor`. A refused key names
    its variable too.
  - `doctor` prints a short report ending with what to do (`--json` for every detail). It also checks
    the model name against the list the key can use, with close matches, without using tokens.
  - Web app: picking a provider in Settings fills in its default model and says which key variable is
    missing; Save then checks the provider and the model name. Providers shows where each key goes.
- **More providers, current models.** New built-in providers `mistral`, `deepseek`, `xai` (Grok), `groq`,
  `openrouter` and `together`: set the key (`MISTRAL_API_KEY`, ...) and a model, with no base URL needed.
  OpenAI now defaults to `gpt-6.2-sol` (it had no default) and Gemini to `gemini-3.8-flash` (the old
  `gemini-3.5-flash` now routes to 3.6). `model_tiers: "auto"` works for OpenAI (`gpt-6-luna`,
  `gpt-6.1-terra`) and Gemini (`gemini-3.5-flash-lite`). List prices are built in for OpenAI and Gemini as
  well as Claude (checked 2026-12-24), so costs and the dollar limit work out of the box on all three.
  `live-check` defaults to `gpt-6-luna` for OpenAI.
- Fixes from reviewing the 2026-12-23 features together:
  - The Captain's planning calls now count toward the run. They used to be recorded without a run, so a
    run's page and summary under-stated its cost, and the token and dollar limits didn't count them. A
    retry still gets a fresh allowance.
  - A plan sent back by a client (the web app sends its previewed plan) is checked before it runs: an
    unknown workflow, a malformed follow-up or bad documents are refused up front. They used to fail every
    task with an internal error. A follow-up answer that is too long is cut.
  - Roles can't be reloaded while a run is going, since a card removed mid-run would fail its tasks.
  - The report names the workflow a run followed.
- **`live-check`**: a short test against the real AI services you have keys for. Per provider, it runs a reply, a
  streamed reply, a tool round trip (plain and streamed), and a real one-role run with a $0.10 cap, plus web search and
  MCP servers if you ask for them. It asks before spending and writes a report with no keys in it. See LIVE_CHECK.md.
- **A dollar limit per run** (`run_cost_limit`, off by default): no new task starts once a run has spent
  it at your prices; the rest are skipped and can be retried with a fresh allowance. With a limit set, a run
  whose models have no price is refused before anything is spent. In settings and `doctor`.
- **Your own roles**: a Markdown card in `~/.bubs/roles/` joins the catalog; the Captain and the offline
  planner can pick it, and its tasks run with your card (and its model size). `roles new <id>` writes a
  starter without overwriting; bad cards (built-in id, no Does line, too long, a secret, unfilled starter)
  are skipped and reported by `roles`, `doctor` and the Team page, which has a Reload roles button.
  See CUSTOM_ROLES.md.
- **Run a workflow**: `run --workflow <id>`, a workflow picker on New run and a Use button on the
  Workflows page. The workflow's roles and order come from its contract, every task is checked against
  its acceptance criteria, the contract rides in each task's cacheable prefix, and the Captain plans inside
  it. New `workflows` command. See APPLICATION_MODE.md.
- **Follow-up runs**: `run --after <run id|last>` or the Follow up box under a finished run. Every task
  and the Captain see the earlier goal and answer (untrusted, history priority, 6,000 characters at most);
  the link survives a retry, is named in the report and links back in the web app.
- `export` with no run id picked the wrong run when two started in the same second; it now takes the latest.
- **Cost in money**: the Usage page, each run, the run summary and `usage` show dollars (tokens x price).
  Claude list prices are built in, dated; set your own for any model with the `prices` setting (Usage page)
  and they win. New `prices` command and `GET /api/prices`. Estimates are marked, unknown calls aren't priced.

## 2.0.0a10 (2026-12-23): a model per role size, a token limit per run, documents for a run

- **A model per role size** (`model_tiers`): role cards now say small, medium or large, and each task runs
  on the model for its size. `"auto"` on Anthropic puts small roles on Haiku 5.5 and medium ones on Sonnet
  5.6. Planning, the critic and the final answer stay on the main model. Off by default. In the web app's
  settings and in `doctor`. See TOKEN_OPTIMIZATION.md.
- **A token limit per run** (`run_token_limit`): once a run has spent it, no new task starts; the rest are
  skipped with the reason and can be retried with a fresh allowance. Off by default.
- **Attach documents to a run**: `run --file notes.md` (repeatable) or the file picker on New run. Each
  task gets the passages that match its own task, as untrusted data and the first thing cut when the
  budget is short; the Captain sees names and sizes only. Kept for a retry, named in the report. Text files
  only, with limits checked before any tokens are spent. See APPLICATION_MODE.md.

## 2.0.0a9 (2026-12-23): web search on every cloud provider, exact Claude replay

- **MCP servers**: the tools of MCP servers (stdio or Streamable HTTP, revision 2025-11-25) become Bubs
  tools `mcp__<server>__<tool>`, set up only in config.json (`mcp_servers`), never from the web API. Same
  permission checks, approvals and audit as built-in tools; level defaults to `external`, a server's
  `destructiveHint` can raise it but never lower it. Secrets only as `"$ENV_NAME"`; stdio servers get a
  small environment. New `mcp` command, MCP status in `doctor` and on the Tools page. See docs/MCP.md.
- **Web search on OpenAI and Anthropic too**, with the same opt-in `web_search` setting (it used to work
  only on Gemini; OpenAI said it could search but sent nothing). Queries and cited pages are traced.
- **Anthropic turns are replayed exactly.** A tool-calling turn's original content blocks (thinking with
  its signature, text with citations, tool and server-tool blocks) are kept in memory and sent back
  unchanged, from plain and streamed replies alike. Before, Bubs rebuilt the turn from its text and tool
  calls and dropped the thinking blocks, which current Claude models check for. `pause_turn` is
  continued; a turn cut off at `max_tokens` runs none of its partial tool calls.
- **Setup checks the provider.** After you pick a provider whose key or server is there, `setup` lists its
  models (no tokens used), says whether it answered, and offers a local server's first model as the default.
  An unreachable server doesn't stop the setup.
- The repository README linked a release zip that no longer existed; a new test checks every relative
  link in the repository's Markdown.

## 2.0.0a8 (2026-12-23): the four upgrade PRs together, smarter planning, a readable web app

This release combines the provider fixes, the Captain's final answer, crash recovery and streaming (the
sections below, first written as separate changes) and adds:

- **Planning picks the right roles.** Roles are ranked by the goal's words against each role's job and
  "when to invoke" line (`planning.rank_roles`), so "launch plan and pricing" gets the marketer and
  finance, not the first roles of a preset. With a team preset the Captain now plans *inside* the preset
  (setting `captain_plans_teams`, on in the app) and writes a role-specific task for each role.
- **Planning never kills a run.** An unusable plan (not JSON, an unknown role, a cycle) gets one repair
  request with the reason; if that fails too, or the provider is down, Bubs plans from the goal's words
  and says so (`plan.note`, shown in the CLI, the plan preview and the run). A missing key still stops.
- **The offline demo works out of the box.** `run "goal"` without `--team` used to fail with "the plan is
  not JSON" on the mock model. The mock now plans from the goal's words and writes readable placeholders.
- **Export.** `export [run id] [--out file.md] [--brief]`, `run --out file.md`, and a
  "Download report (.md)" button: the final answer first, a team table, then each role's output. Never
  writes over an existing file; `run --out` refuses before spending any tokens.
- **Web app.** Answers and role outputs are rendered as formatted text (headings, lists, tables, code;
  escaped first, links only http(s)), with Copy, Download and Plain text. The run list updates when a run
  ends (it used to say "running" forever). Relative times, example goals, Ctrl+Enter to run, buttons
  that show "Planning…" and can't be double-clicked, a getting-started card on the demo model, every
  setting switch in Settings, and a layout that works on a phone.
- **Upgrades.** A real 2.0.0a7 database is now a test fixture: it upgrades to schema 5 with its data.
- **CI.** Starlette 1.x needs `httpx2` for FastAPI's test client; CI installs it and fails (instead of
  skipping) if the web tests can't load.
- Provider tests run every orchestrator case twice: plain calls and streamed (`*StreamingTest`), so the
  provider fixes are proven on the streaming path the app uses by default.

## Unreleased (on top of crash recovery): streaming

- Runs stream model output where the adapter supports it. `bubs_core/events.py` holds a bounded in-memory
  event bus per run (2000 events, 20 finished runs, `gap` events when a reader falls behind).
- `GET /api/runs/{id}/events` serves Server-Sent Events (resume with `after` or `Last-Event-ID`,
  keepalives). The Runs page shows each task's text live and falls back to polling.
- Cancel is checked between chunks; a stopped stream records one call with unknown usage.
  Falls back to a normal call when an adapter can't stream; `text_reset` when a stream fails midway.
- Config `streaming` (default on). No schema change. Tested against fake streams only.
- New tests: `tests/test_app_streaming.py`.

## Unreleased (on top of the Captain's final answer): crash recovery and task persistence

- Task rows are written when a run starts and updated the moment each task changes; a finished task is
  saved by its worker thread right away. Revisions and the final answer are saved as they happen.
- A heartbeat (`runs.heartbeat_at`, every 5 s). At start, runs still `running` with a heartbeat over 60 s old
  are marked `interrupted`, with their unfinished tasks; finished work is kept; nothing reruns by itself.
- Retry: `bubs retry <run id>` and a Retry button, previewed first, confirmed with the preview's token and a
  compare-and-set, so one preview starts one retry. Reuses saved outputs, keeps earlier attempts in
  `task_attempts`, asks again for side-effect approvals. `bubs runs` lists runs.
- Migration `005_recovery.sql`. `retry --yes` skips only the typed RETRY, never a side-effect approval.
- Fixed: on Python 3.12 and older a failed SQL statement (such as the FTS secure-delete probe on SQLite
  older than 3.44) kept a stale read snapshot, so the connection missed other processes' writes and its
  own writes failed with "database is locked". The database layer now releases it after any error.
- New tests: `tests/test_app_recovery.py` (including real child-process crashes).

## Unreleased (on top of 2.0.0a7): the Captain's final answer and one critic revision round

- After the tasks, the Captain writes one final answer in six fixed sections from every task's output,
  status, reason and verdict (failed and skipped work is listed, not dropped). Single-task runs reuse the
  output with no extra call. Shown first in the CLI (`--details` for each role) and the Runs page.
- A critic's `VERDICT: FIX` reruns each flagged task once with the feedback, then that critic reviews once
  more. Per-task `PASS <id>:` / `FIX <id>:` lines target the right tasks. At most one revision per task,
  no third review, no rerun of side-effect tasks, `FAIL` not revised.
- Migration `004_synthesis.sql`: `runs.final_output/final_status/final_reason` and a `task_revisions`
  table (feedback, output before and after, second-review verdict). Old runs keep their rows.
- Config `synthesize` and `revise` (both on in the app; a bare `Orchestrator` keeps them off).
  New tests: `tests/test_app_synthesis.py`.

## Unreleased (on top of 2.0.0a7): provider correctness and privacy

- Gemini: tool-calling turns are replayed with the model's original parts, so Gemini 3+ thought signatures
  survive; all function responses for one step go in one content; ids are echoed only when Gemini gave them.
- Gemini streams raise on an `error` payload and on a `SAFETY` finish, as `generate` does. Default model
  `gemini-3.5-flash` when none is set.
- Gemini web search: new `web_search` setting (off by default) adds the `google_search` tool; with Bubs's
  tools it also sends `includeServerSideToolInvocations` + `VALIDATED` (a Gemini preview feature).
  Server-side `toolCall`/`toolResponse` parts are replayed verbatim with their signatures. Queries and
  source links are traced as `web_search`; Google's Search Suggestions widget is not rendered.
- OpenAI: `store: false` on every Responses request; `include: ["reasoning.encrypted_content"]` with the
  model's output items (reasoning, message, function calls) replayed verbatim on the next tool step. A
  refused `include` is dropped once per model; a refused `store` stops with a config error.
- Ollama: `options.num_ctx` on every request, sized from budget + output and capped by the model's
  `/api/show` context length (or the new `num_ctx` setting). A smaller window lowers the input budget,
  is reported in the Context view and traced as `context_window`. `doctor` has a `context` block.
- `Result.provider_data` carries opaque replay data; the orchestrator keeps it in memory and never traces
  or stores it. New tests: `tests/test_app_provider_correctness.py` (fake servers only, no live calls).

## 2.0.0a7 (2026-12-14): no-replace publish, after the 2.0.0a6 audit

- New `bubs_core.fsutil.publish_new`: a hard link (atomic, fails if the name exists), or, only where the file
  system can't make hard links, an exclusive-create (`O_CREAT | O_EXCL`) copy. The check-then-rename
  fallback is gone: on POSIX `rename` replaces, so a file created between the check and the rename was lost
  (reproduced by the audit on 2.0.0a6).
- Only "links unsupported" errors use the fallback; permission, I/O, full-disk and read-only errors fail
  closed with nothing written at the destination.
- Backups and `skill-zip` without overwrite both use it.

## 2.0.0a6 (2026-12-14): collision-safe staging, after the 2.0.0a5 audit

- Backup, restore, the skill zip and config saves stage into a new file created exclusively under a unique
  hidden name (`mkstemp`), never `<file>.part`. An unrelated file at an old predictable name is not opened.
- A backup refuses an existing destination or `<file>.json` manifest, publishes the database with an
  exclusive hard link (check-then-rename where links aren't available), writes the manifest with exclusive
  create, and withdraws its own file if the manifest name was taken meanwhile. Staging is removed on every
  failure.
- `skill-zip --out` and `memory export FILE` refuse to overwrite an existing file.

## 2.0.0a5 (2026-12-14): backup, restore and upgrade safety

- `bubs backup` (online, consistent, integrity-checked, 0600, manifest with checksum; never overwrites),
  `bubs backup --list`, `bubs restore FILE` (typed RESTORE; verifies, upgrades a staged copy, keeps the
  current database as a pre-restore backup, then swaps; nothing changes if any check fails).
- Restore refuses garbage, truncated files, other SQLite files, backups from a newer release and backups
  whose checksum no longer matches their manifest.
- An older Bubs refuses to open a database written by a newer one, and leaves it byte-for-byte unchanged.
- Upgrade tests open real databases written by 2.0.0a1, a2 and a3 (fixtures made from those releases' code)
  and check memories, the search index, runs, memory switches and tool rules; a failing migration rolls back.
- `MemoryStore.backup/restore` now use the checked path.

## 2.0.0a4 (2026-12-14): run concurrency, after the 2.0.0a3 audit

- The web API reserves the run slot under a lock before planning: two simultaneous starts give exactly one
  run and one 409. A planning or validation failure releases the slot.
- The orchestrator refuses a second concurrent run itself (CLI included), so a new run can no longer clear
  another run's cancel.
- Cancel is scoped to a run id and checked under the same lock; a cancel during planning is applied when
  that run starts; a cancel for any other run changes nothing.
- The UI and docs say what cancel does: nothing new starts, an action already under way may still finish
  and is not rolled back.

## 2.0.0a3 (2026-12-14): hardening after the 2.0.0a2 follow-up audit

Safety and correctness
- Cancel and timeout now stop tool use. Bubs checks before each provider call, after each response and
  before each tool call; a stop token reaches tool execution and every approval wait. A timed-out task is
  abandoned at once instead of being waited on, and its late results are discarded.
- Approvals accept only a JSON boolean `true`. The web API returns 400 for strings, numbers or null.
- Per-tool rules are saved in the database and reloaded on start.
- A finished run no longer reads as done in the web API before its Bubs Card is stored (found by macOS CI).
- Tool and settings requests are validated whole (fields, modes, providers, numeric ranges, loopback host)
  before anything is applied; a bad request changes nothing.

Release
- The standalone upload zip `bubs-v2-skill.zip` ships inside the app zip (`bubs-app/dist/`) and as its own
  asset with a checksum. It is built deterministically by `bubs_core.skillzip`, and the verifier checks the
  layout (one top folder, `SKILL.md`, `name`, `description`) and that it matches a fresh build.
- `python -m bubs_core skill-zip` writes one anywhere; the wizard prints the exact path, or offers to write it.
- The Gemini CLI route is labelled unverified, and the docs say it installs the V1 extension.

Estimates
- Token estimates count non-ASCII characters as whole tokens, so Hindi and other non-Latin text is no
  longer undercounted. Still an estimate, still labelled so.

## 2.0.0a2 (2026-12-14): hardening after the 2.0.0a1 audit

Safety and correctness
- Installer replaces only folders carrying Bubs's install marker, backs up the old copy, and refuses
  foreign skills (even with a `SKILL.md`), plain folders, files and symlinks. `restore()` puts a backup back.
- Memory switches live only in the database; a restart or `config.json` can no longer turn memory back on
  or learning off. Legacy values are imported once.
- Delete checkpoints and truncates the write-ahead log (deleted text was left there in a1); new privacy
  purge; docs now separate deletion from forensic erasure.
- `memory wipe` asks you to type DELETE (or `--yes`) and shows the count first.
- Memory import validates every entry before writing and is all-or-nothing.

Reproducible engineering
- The app tests moved to `bubs-app/tests/` and ship in the zip; the zip test runs them from the extracted
  zip. `tools/verify_release.py` (in the zip) and `tools/verify_bubs_app.py` (repository) produce a
  checksum and a verification report tied to the exact archive. CI workflow for Linux, macOS, Windows.

Behaviour
- The context cache is now used by the orchestrator, invalidated by any memory change.
- Team size triage: solo, duo, squad or full; presets are trimmed unless `full`.
- Feedback on runs and opt-in run summaries become reviewable memory.
- Budget subtracts tool definitions and records over-budget tasks; docs call it an estimate.
- Gemini CLI listed in the wizard (prints the install command) and the capability model.
- Streaming documented as adapter-only.

## 2.0.0a1 (2026-12-14)

First release of Application Mode, alongside the unchanged Skill Mode package.

- Standard-library core: skill catalog, runtime capability model, plan validation and wave scheduling.
- SQLite + FTS5 memory: 6 categories, extraction pipeline, candidate policy, lifecycle, consent and
  retention, export/import, backup/restore, integrity checks, secure delete.
- Context optimiser: dedup, summaries, ranking, priority budget, cache-aware split, invalidation.
- Provider adapters: OpenAI, Anthropic, Gemini, Ollama, LM Studio, OpenAI-compatible, offline mock.
- Orchestrator: approvals, retries, timeouts, cancellation, tool loop, tracing, critic verification.
- Tool registry: permission levels and modes, per-tool rules, audit trail.
- Usage ledger labelled actual / estimated / unknown.
- Install wizard and command line; optional FastAPI web app with 12 sections.
