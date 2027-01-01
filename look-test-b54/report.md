# Bubs 2.0.0b54 look test — Shanti Yoga Studio

Run `57e39ef819df`, project "Yoga test", 1 Jan 2027. Model: anthropic / claude-haiku-5-5 (same as ~/.bubs/config.json). Cost limit $0.60, running code on (ask: never), save files on, no photo keys, AI pictures off.

## Result in one line

**Status: partial. Cost: $0.145 (70 calls, actual). Time: 20 min 0 s (06:27:17 → 06:47:17 UTC).**
The look features this test was meant to check **did not run at all**: no look kit, no look review, no browser test. The site itself works (I booked a class myself) and looks tidy and warm, but plain.

## Why the look features didn't run (root causes I found in the code)

1. **No designer in the team → no look kit.** The Captain's first plan had 6 roles (architect, design-critic, designer, developer, qa-tester, security). The squad cap is 4, the repair merged them down to architect → developer → critic, dropping the designer. `_after_designer` (orchestrator.py ~835) only writes `look/` after a *designer* task, so no LOOK SHEET, no fonts, no theme.css/kit.css. Nothing told the person the kit was skipped.
2. **No browser test → no look review.** The team put the site in a subfolder `yoga/shanti-yoga/`. `browsertest.can_test()` only looks for a `start` script or `index.html` at the top of the folder; the top `package.json` has no `start` (the developer removed the Node server in the revision) and there is no top `index.html`. So `_browser_test` returned None silently — no `browser_test` trace event, no "skipped because" note. `_review_look` only runs after a browser test that ran, so it never ran either. `GET /api/runs/{id}/browser` → 404 "this run has no browser test".
3. **Technology question recommended "static" for a goal with bookings and an owner view.** I answered with the recommended option as briefed. The developer first built a Node server anyway (tech check flagged the mismatch), then the critic's revision removed it. Bookings end up in localStorage, so the owner only sees bookings made in the same browser. The final answer also muddles this ("not the Node.js stack the request assumed").

## Tasks

| Task | Role | Status | Files |
|---|---|---|---|
| t1 | architect | done (attempts 1) | shanti-yoga/design-spec.md |
| t2 | developer | done (attempts 2) | package.json, shanti-yoga/README.md, shanti-yoga/book.html, shanti-yoga/css/owner.css, shanti-yoga/css/style.css, shanti-yoga/index.html, shanti-yoga/js/booking.js, shanti-yoga/js/data.js, shanti-yoga/js/owner.js, shanti-yoga/js/storage.js, shanti-yoga/js/timetable.js, shanti-yoga/owner.html, shanti-yoga/package.json, shanti-yoga/server.js, shanti-yoga/tests/logic.test.js |
| t3 | critic | done (attempts 2) | — |

Revision: t2 revised once after the critic's FIX; second review still **FIX** (browser checks not run). Trace: code check {"files": 7, "problems": [], "start": {"ran": false, "started": null, "detail": "package.json has no start script"}}.

## look_kit

Not made. No `look_kit` trace event (no designer task). `yoga/look/` does **not** exist — no fonts, no theme.css, no kit.css. The pages do **not** link `/look/theme.css` or `/look/kit.css`; they link only `css/style.css` (+ `css/owner.css` on the owner page). The CSS names "Fraunces" and "Nunito Sans" but ships no font files, so the browser falls back to system fonts (document.fonts is empty).

## look_review

Did not run (no browser test ran, so `_review_look` was never called; no `look_review` trace event). No score, verdict or fixes; no fix round; no browser test after it.

## Browser test journeys

None — the browser test did not run (see cause 2). Passed 0 / failed 0 / unsure 0. No Bubs screenshots exist under home/browser-tests/.

## Security check

{"files": 17, "fix": 0, "note": 0, "ours": 0} — no keys in the page or code, no open data or admin pages found. Note the owner page is a browser-side passphrase check with `OWNER_HASH` empty, so the owner page is locked until set up (the site says so honestly).

## Tech check

{"ok": false, "chosen": "Plain HTML, CSS and JavaScript", "found": ["Node.js (no framework)"], "detail": "The code was built with Node.js (no framework), but the technology chosen was Plain HTML, CSS and JavaScript. That is a different stack from the one the person asked for."}

## Finish gaps (GET /api/runs/{id}/finish)

**review — critic's FIX**

> FIX:
> 1. **Browser checks not run; the booking flow is unverified.** `start_app_for_testing` returned `{"started": false, "detail": "package.json has no start script"}`. `try_in_browser` and `open_app_page` both answered "the app is not running". So the valid booking, invalid phone, full class, owner listing and 360 px layout are all **not run**, not passed. Fix: either give the test runner a way to serve the folder, or have the user accept these checks as not run. A `start` script serving the static files with Node's standard library would be the simplest route, but `design-spec.md` §3 says "n

**tech — technology**

> The code was built with Node.js (no framework), but the technology chosen was Plain HTML, CSS and JavaScript. That is a different stack from the one the person asked for.

## My own try (headless Chromium via Playwright, site served with python http.server)

- Timetable shows 14 classes across Mon–Sun with teacher and spaces left.
- **Booking worked:** Hatha Flow, Mon 07:00, name "Priya Kulkarni", phone "98220 12345" → confirmation "You're booked in", reference shown, booking saved in localStorage (phone stored as 10 digits).
- Owner page: says it's not secure and that the passphrase isn't set up yet; no way to see bookings without editing `js/data.js`.
- Console: only a missing favicon 404.

## How it looks (my honest read of the screenshots)

Calm, warm palette (sand background, clay buttons, sage badges), good spacing on phone, a clear confirmation card. But: system fonts instead of the named ones, no photos or drawings or hero at all, and on desktop the 7-column timetable cards are cramped — "Book a spot" and "Spaces left: 12" wrap onto two lines in every card. On the phone book page the fields run to the right edge. It reads as a clean template, not as a designed studio site — which is what the missing look kit would have been for.

## Screenshots (`screenshots/`)

- `mine-phone-start.png`, `mine-desktop-start.png` — timetable, 390×844 and 1280×800, full page
- `mine-phone-book.png`, `mine-desktop-book.png` — booking page
- `mine-phone-booking-done.png` — finished booking flow (confirmation)
- `mine-phone-start-after-booking.png` — timetable after the booking
- `mine-phone-owner.png` — owner page
- No Bubs browser-test PNGs (none were made).

## Other files

- `bubs-report.md` — Bubs' own run report (GET /api/runs/{id}/report.md)
- `final-answer.md` — the final answer text
- `run-trace-summary.txt` — trace events (non-tool) and final answer
- `finish.json`, `changes.json`, `usage.json`
- `yoga-source.tar.gz` — the built source (no node_modules; none existed)

## Final answer text

See `final-answer.md` (copied verbatim).
