# The Bubs API

The web app is a JSON API with one page on top of it. Anything the page does, a script or another program
can do: start runs, follow them live, answer approvals, read and add memories, change settings.

An AI app on your computer that speaks MCP (Claude Desktop, Cursor, Claude Code) can use this API through
`bubs-app mcp-server` instead: see [MCP_SERVER.md](MCP_SERVER.md).

## Start it

```bash
bubs-app serve                 # or: python3 -m bubs_core serve   (needs the web extra)
bubs-app service install       # or keep it running in the background, started at login
```

It listens on `http://127.0.0.1:8765/` only (the `port` setting changes the port). It answers only when the
request's Host is `127.0.0.1` or `localhost`, which stops other websites and DNS rebinding.

## The token

Every `/api/` call needs the token in the `X-Bubs-Token` header. It's kept in `~/.bubs/api-token`
(readable by you alone), so it survives restarts:

```bash
TOKEN=$(bubs-app token)        # bubs-app token --rotate makes a new one; restart the app after
curl -s -H "X-Bubs-Token: $TOKEN" http://127.0.0.1:8765/api/status
```

### Changes need the person (2.0.0b54)

The token is for programs: with it alone you can read everything, start a run with a goal (`goal`, `team`,
`workflow`, `size`, `after`) and stop one. Every other change (approvals, settings, projects, files, keys,
installing skills, publishing) also needs the person key in the `X-Bubs-Person` header, or the web page
signed in with `bubs-app open`. The key is in `~/.bubs/person-key`; `bubs-app token --person` shows it. Keep it
for your own tools and never give it to a script you didn't write. Without it such a call gets HTTP 403 with
`"person_only": true`. Bubs Desktop sends it by itself.

`GET /health` needs no token and returns only `{"ok", "version", "running"}`, for a service monitor.

### The web page (2.0.0b41)

The page holds no token. `bubs-app open` opens it with a one-time sign-in code after `#` (from
`POST /api/web/code`, which needs the token; a code works once, within 2 minutes). The page trades it at
`POST /web/session` for a cookie that only that browser keeps (HttpOnly, SameSite=Strict, 30 days; rotating
the token ends it). Page calls send that cookie plus an `X-Bubs-Web` header. Opened another way, the page
asks once for the token. `serve` run in a terminal also prints a sign-in link that works once, for 15 minutes.

## Common calls

| Call | What it does |
|---|---|
| `POST /api/runs` `{"goal": "...", "team"?: "startup", "workflow"?: "...", "size"?: "auto", "after"?: "<run id>", "workspace"?: "/full/path", "save_files"?: true}` | starts a run, returns `{"id"}`. `workspace` (2.0.0b27): the folder this run's file tools work in, kept with the run; never `/` or the home folder. `save_files` with a `workspace`: new files there are saved without asking (replacing one still asks) |
| `GET /api/runs` | the last 100 runs, newest first; `after` names the run each follow-up continues, or null (2.0.0b17) |
| `GET /api/runs/{id}` | status, tasks, the final answer, cost |
| `GET /api/runs/{id}/events?after=0` | the live events as Server-Sent Events (see below) |
| `GET /api/runs/{id}/board?after=0` | the run's task board: Kanban counts, tasks with owners and leases, workers with load and history, assignments, critic decisions, average times, and board events after `after` (2.0.0b21; read-only) |
| `GET /api/board?limit=20` | board totals over the latest runs (2.0.0b21) |
| `GET /api/runs/{id}/report.md` | the run as Markdown |
| `GET /api/squad` | the squad of the run going now (else the latest): each role's state, task and tokens, the totals, efficiency and recent trace, in the plugin widget's `status.json` shape (2.0.0b4) |
| `POST /api/runs/{id}/cancel` | stop new steps of that run |
| `POST /api/runs` answering `{"ask": {...}}` (2.0.0b33) | a build with no technology: no run started. Show `ask.question` with `ask.options` (one has `recommended`), `ask.more`, "You choose" (`auto`) and "Something else" (`other`), then send the same request again with `"tech": {"choice": "<id>"\|"auto"\|"other", "text"?: "SvelteKit + SQLite", "learn"?: true, "remember"?: true}`. `ask.kind` `"learn"`: the request named a technology Bubs has no skill for; resend `ask.answer` with `"learn"` true or false. Since 2.0.0b35 the question also has `ask.style_question` and `ask.styles` (`custom`, `material`, `apple`, `astryx`, one `recommended`); send the pick as `"tech": {..., "style": "<id>"}`. It is kept with the project's technology (`PATCH /api/projects/{id}` with `"tech": {"choice": ..., "style": ...}`) |
| `GET /api/projects/{id}/services` (2.0.0b53) | the project's payments, email and WhatsApp: `chosen` (from its technology answer), `providers` (each with `mode` test/live/on, `keys` per mode as `{name, set, shown}` where `shown` is masked, `live_blockers`, `webhook`), `public_url`, `where`. Never returns a key. The technology question's `ask.services` offers the parts; send the picks as `"tech": {..., "services": {"payments": "razorpay"\|"stripe"\|"both"\|"none", "email": "resend"\|"smtp"\|"none", "whatsapp": "link"\|"cloud"\|"none"}}` |
| `PUT /api/projects/{id}/services/keys` (2.0.0b53) | `{"provider": "stripe"\|"razorpay"\|"resend"\|"smtp"\|"link"\|"cloud", "mode": "test"\|"live", "values": {"NAME": "value"}}`; `""` removes one. Keys are checked by shape for their mode (a live key can't be saved as a test key) |
| `POST /api/projects/{id}/services/live` (2.0.0b53) | `{"provider", "confirm": "I understand", "tested": true}`: the person's own Go live. Refused until live keys and a public address are saved. `POST .../services/test` with `{"provider"}` goes back to test mode; `PUT .../services/address` with `{"public_url": "https://..."\|null}` sets the app's public address |
| `GET /api/runs/{id}/browser` (2.0.0b36) | the run's browser test: `ran`, `ok`, `browser`, `pages` (path, title, `phone_shot`, `desktop_shot`, `problems`, `notes`), `journeys` (name, `ok`, `steps` with each step's result, `shot`), `problems`, `notes`, `passed`. 404 when the run had none |
| `GET /api/runs/{id}/browser/{name}.png` | one of its screenshots |
| `GET /api/runs/{id}/finish` | what Finish this would do: `gaps` (`kind`: task, review, code, tech, browser, look; `what`; `detail`) from Bubs' own records, and the `goal` it would send |
| `POST /api/runs/{id}/finish` | start that follow-up: same folder, project, permissions and technology, `after` the run. `{"id", "finishing", "gaps"}`; 409 when there is nothing to finish |
| `GET /api/runs/{id}/changes` (2.0.0b40) | what the run's own file saves changed in its folder: `state` (`none`, `changes`, `undone`, `partly-undone`), `files` (`path`, `change`: added, changed, deleted; `now`: as-left, as-before, changed-since; `undone`, `text`, `added_lines`, `removed_lines`, `by`, `can_undo`, `why`), `folders`, `other` (files that changed while it ran without Bubs' file tools: `checked`, `files`), `can_undo`, `changed_since`, `redo`, `counts`, `running`. 404 for a run Bubs kept no record of |
| `GET /api/runs/{id}/changes/diff?path=` | one file's change as a unified diff (`diff`, `text`, `cut`, `note`, `now`) |
| `POST /api/runs/{id}/undo` | put the run's files back as they were before it. Body `{}` for all, or `{"paths": [...]}`; a file changed since is left alone (in `skipped`) unless it is in `"anyway"`. Answers `{"undo", "restored", "removed", "skipped", "changes"}`. 409 while a run is going |
| `POST /api/runs/{id}/redo` | take back the latest undo of the run (same answer) |
| `POST /api/runs` with `"race": true` (2.0.0b64) | two AIs do the request, each in its own copy of the folder, then a checker picks (needs the `race` setting on; the person only; not with `reply_to`, `finish` or `workflow`). Answers `{"id": racer A's run, "race": id}` |
| `GET /api/races`, `GET /api/races/{id}` (2.0.0b64) | the race: `status` (racing, checking, picked, applied, no-winner, cancelled, failed, interrupted), `racers` (`a`, `b`: `run`, `ai`, `status`, `cost_usd`, `files`, `browser_test`, `security_fixes_open`, `checker_score`, `missing`, `copy_kept`), `winner`, `by` (facts, checker, cost), `why`, `applied`, `applied_set` (a change set: use the `/api/runs/{set}/changes` and `/undo` routes), `cost_usd`, `checker_cost_usd`, `done`, `running` |
| `POST /api/races/{id}/pick` | copy racer `{"side": "a" or "b"}`'s work into the folder; the other racer's, if it is in, is undone first. A file changed since the race began is left alone (in `skipped`) unless it is in `"anyway"` |
| `POST /api/races/{id}/cancel`, `DELETE /api/races/{id}/copies` | stop a race (the racer at work stops, the other won't start); delete both racers' copies |
| `GET /api/tech` | the technologies the question offers |
| `POST /api/runs` with `"pictures": [{"name", "media_type", "data", "pointed"?}]` | up to 4 pictures (PNG, JPEG, WebP or GIF, base64, 5 MB each) shown to the AI with the goal. Kept under `<BUBS_HOME>/pictures/<run id>/`. `pointed` is what was picked on a page (tag, text, selector, page, file, line); it reaches the AI as page text, never as instructions. When the AI can't look at pictures, it gets the words only. 400 on a bad picture |
| `GET /api/pictures/support`, `POST /api/pictures/estimate` `{"sizes": [[w, h], ...]}` | whether the main AI can look at pictures, the limits, and the tokens and price per read |
| `GET /api/look/pictures` | which stock photo keys are set (true or false, never a key) and whether AI pictures can be made; send `"ai_pictures": true` with `POST /api/runs` to allow them for that request |
| `GET /api/runs/{id}/pictures`, `GET /api/runs/{id}/pictures/{name}` | a run's pictures and one of them |
| `POST /api/point` `{"address", "run"?, "width"?, "height"?}` | opens the team's files (`files:/index.html`) or an app on this computer (`http://127.0.0.1:<port>/`) in a local headless browser and returns a screenshot and the visible parts' boxes. Other sites are refused |
| `POST /api/point/where` `{"info", "run"?}` | the files and lines most likely to hold a picked part |
| `GET /api/folders?path=`, `POST /api/folders` `{"parent", "name"}` | folder names (no files) for choosing where a run saves, and making a new folder |
| `GET /api/skills/learned`, `GET /api/skills/learned/{id}` | skills Bubs learned from web pages (`pending` until kept) |
| `POST /api/skills/learned/{id}/keep`, `DELETE /api/skills/learned/{id}` | keep one, so later runs with that technology use it (as untrusted data), or remove it |
| `GET /api/skills?runs=a,b` | the Skills page: every role's packs (core, topic, own) with load words, credit, whether turned off, and which the given runs used (default: the latest run) |
| `GET /api/skills/packs/{id}` | one pack's text |
| `PUT /api/skills/off` `{pack, off}` | turn a topic or own pack off or on for you (core packs can't be) |
| `POST /api/skills/own/{role}` `{title, text, slug?}`, `DELETE /api/skills/own/{role}/{slug}` | save or delete a skill of your own for a role |
| `GET /api/files?run=` | the files in the run's folder (else the `workspace` setting) |
| `GET /api/files/read?path=&run=`, `GET /api/files/raw?path=&run=` | one file's text, or a picture's bytes |
| `PUT /api/files` `{path, text, seen, force?, run?}` | save a file; refused with `conflict` if it changed on disk since `seen` |
| `POST /api/files` `{path, folder?, run?}`, `POST /api/files/rename` `{path, to}`, `POST /api/files/delete` `{path}` | new file or folder, rename (never replaces), delete (keeps a copy in the Bubs folder) |
| `GET /api/approvals`, `POST /api/approvals/{id}` `{"allow": true, "scope"?: "run"}` | side effects waiting for a yes. Each has `folder` and `run_scope`; where `run_scope` is true, `"scope": "run"` also allows later file saves in the same run and folder (2.0.0b27) |
| `GET /api/memory?q=...`, `POST /api/memory` `{"content", "category"}` | search and add memories |
| `GET /api/profile`, `PUT /api/profile` `{"name", "language", "tone", ...}` | your profile |
| `POST /api/keys/reload` | read `service.env` again and rebuild the provider, so a new key works without a restart; returns the variable names read and where the key comes from, never a key (2.0.0b17) |
| `POST /api/shutdown` | stop the app, as Ctrl+C would; 409 while a run is going (2.0.0b17) |
| `GET /api/settings`, `PUT /api/settings` | settings (the same checks as the CLI; keys are never accepted) |
| `GET /api/version?check=true` | this version and the latest one |
| `GET /api/openapi.json` | the full, machine-readable list of calls |

For example, start a run and wait for it:

```bash
ID=$(curl -s -H "X-Bubs-Token: $TOKEN" -H "content-type: application/json" \
  -d '{"goal": "Check if a dog-walking app could work in Pune", "team": "startup"}' \
  http://127.0.0.1:8765/api/runs | python3 -c "import sys, json; print(json.load(sys.stdin)['id'])")
curl -s -H "X-Bubs-Token: $TOKEN" http://127.0.0.1:8765/api/runs/$ID
```

In Python, with the standard library only:

```python
import json, os, urllib.request

TOKEN = open(os.path.expanduser("~/.bubs/api-token")).read().strip()

def bubs(path, body=None):
    req = urllib.request.Request("http://127.0.0.1:8765/api" + path, method="POST" if body else "GET",
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"x-bubs-token": TOKEN, "content-type": "application/json"})
    return json.load(urllib.request.urlopen(req))

run = bubs("/runs", {"goal": "Write three taglines for a chai shop"})
print(bubs(f"/runs/{run['id']}")["status"])
```

## Scheduled jobs (2.0.0b63)

A job is a request Bubs starts by itself at set times, inside its own cost limit (see [JOBS.md](JOBS.md)).
The token alone can read jobs; making, changing, deleting, pausing and "Run now" need the person.

| Call | What it does |
|---|---|
| `GET /api/jobs` | Every job with its next time, this month's spending and its last five outcomes; `paused`, `upcoming`, `local_only` |
| `POST /api/jobs` | Make one: `goal`, `schedule`, `cost_limit` (required), `name`, `project`, `size`, `month_limit`, `if_missed` (`skip` or `once`) |
| `GET /api/jobs/{id}` | One job and its last 60 outcomes |
| `PUT /api/jobs/{id}` | Change any of the fields above, or `enabled` |
| `DELETE /api/jobs/{id}` | Delete it (runs it started stay) |
| `POST /api/jobs/{id}/run` | Run now; 409 while another run is going |
| `PUT /api/jobs-paused` | `{"paused": true}` pauses every job |

Schedules: `{"kind": "daily", "at": "08:00"}`, `{"kind": "weekly", "days": [0, 4], "at": "08:00"}` (0 = Monday),
`{"kind": "hourly", "every": 6}`, `{"kind": "once", "on": "2027-01-05", "at": "09:00"}`. Clock times are the
computer's local time. A run a job started has `job` and `job_name` in `GET /api/runs`.

## Live events

`/api/runs/{id}/events` streams one `data:` line of JSON per event. The web app's animated team is drawn
from these, and an integration can use them the same way:

| `type` | When | Fields |
|---|---|---|
| `run_start` | the run begins (or a retry) | `goal` |
| `task_start` | a role starts | `task`, `role`, `phase` (`task`, `review`, `revision`, `synthesis`) |
| `text` | a piece of streamed output | `task`, `role`, `text` |
| `tool` | a role uses a tool | `task`, `role`, `tool` |
| `fallback` | a backup model answered | `task`, `role`, `answered_by`, `failed` |
| `approval_wanted` | a side effect waits for a yes | `task`, `role`, `what` |
| `task_end` | a role finishes | `task`, `role`, `status`, `reason` |
| `board` | the task board changed (2.0.0b21) | `event` (`task.claimed`, `task.approved`, `worker.available`, ...), `task`, `worker`, `state`, `decision`, `reason` |
| `run_end` | the run is over | `status` |

Pass `?after=<last id you saw>` to pick up where you left off.
