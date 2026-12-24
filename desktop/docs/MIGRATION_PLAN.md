# Bubs Desktop: what was found, and the migration plan

Written 2026-12-24, before and during the first build. The sections marked **Plan** are future work. The
rest describes what exists.

## 1. What Bubs had

| Piece | Where | What it gives a squad view |
|---|---|---|
| Plugin ledger and corner widget | `skills/bubs/scripts/bubs.py serve`, `skills/bubs/ui/bubs-widget.js` | `GET /status.json`: goal, metrics (tokens used, budget, budget %, tasks done/total, efficiency = tasks per 10k tokens, mode), agents (state, task, tokens), the last 12 tasks, the last 8 events, and the roster (name, emoji, colour, team, summary). Polled every second. No token, no CORS limits (`Access-Control-Allow-Origin: *`). |
| Bubs app | `bubs-app/` (`bubs-app serve`, FastAPI) | runs, tasks, usage, trace and live run events (SSE) behind the `X-Bubs-Token` header, from `~/.bubs/api-token`. No per-role view of tokens: usage per task existed only in the database. |

The widget's information, all of which Bubs Desktop keeps: the bots and their states (idle, thinking,
working, done, error), Captain first, agents by team, each one's summary, current task and tokens, the three
stats (tokens of budget, tasks done, efficiency), the budget bar and its mode, and the latest events. The
widget's demo mode is the only thing left out: the brief rules out made-up agents and numbers.

## 2. Decisions

1. **Both backends, one shape.** The desktop app reads the plugin's `/status.json` as it is. For the app, a
   new read-only route, `GET /api/squad` (`bubs_core/squad.py`), answers in the same shape from the database:
   the run going now (or the latest), each role's state and task from its task rows, tokens per role from the
   usage rows (with their kind: actual, estimated, mixed or unknown), and the trace as events. It needs the
   token like every other `/api/` route. That is the only backend change, and it is why the app goes to
   2.0.0b4.
2. **Rust owns the connection.** The app's API sends no CORS headers and needs the token, so the page can't
   and shouldn't call it. Rust polls (and follows the running run's SSE stream) and sends the results to the
   page as events. The page gets no HTTP, file or shell permission.
3. **Loopback only.** The token is sent only to `localhost`, `127.0.0.1` or `::1`, in a header, never in an
   address or a log line.
4. **Polling plus SSE.** Neither backend has a squad-wide push channel. A one-second poll of a local server is
   cheap. While an app run is going, its SSE stream makes task starts and ends show at once, and streams the
   output into the agent's detail view.
5. **XWayland by default on Wayland.** Native Wayland lets no window place itself, stay on top or grab a key,
   so on Wayland Bubs sets `GDK_BACKEND=x11` before GTK starts, unless the user set it. What still doesn't
   work is listed in Settings instead of being pretended.
6. **No new frontend framework.** The page is plain HTML, CSS and ES modules served by Tauri, like the rest of
   Bubs (standard library only). The bot drawing is the plugin widget's, redrawn without its shared
   gradient id.
7. **The look** follows the website's "Dispatch" palette and fonts (ivory, navy, coral, the group colours),
   because Aditya turned down the generic dark SaaS look.

## 3. What the first build does

See [`../README.md`](../README.md): the collapsed mascot and expanded panel, placement and snapping, monitors,
the tray, the shortcut, launch at login, settings, single instance, click-through with every way out, and
AppImage and `.deb` packages from `npm run build` and from CI.

## 4. Plan

- **Try it on a real desktop.** GNOME on Wayland (XWayland), KDE, and an X11 session; a real tray; launch at
  login; two monitors with different scaling.
- **Windows and macOS builds** in CI (`tauri build` on `windows-latest` and `macos-latest`). The code already
  avoids Linux-only calls outside `#[cfg(target_os = "linux")]`. macOS needs `macOSPrivateApi` (set) for the
  transparent window, which keeps it out of the Mac App Store. Both need code signing before a public release.
- **Approvals from the panel.** The app exposes `GET/POST /api/approvals`; the desktop shows how many are
  waiting but doesn't answer them yet. Answering one is a side effect, so it would need its own confirm step.
- **A layer-shell window on Wayland** (wlr-layer-shell, for Sway, Hyprland and KDE) would give native
  always-on-top there. GNOME doesn't support layer-shell.
