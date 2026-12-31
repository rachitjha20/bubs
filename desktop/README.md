# Bubs Desktop

Bubs Desktop is Bubs as an app of its own, like a chat app: you type a request, and Pip the Captain plans
it, hands the parts to the team and shows their work as it happens. Nothing else needs installing or
starting. The Bubs engine is inside Desktop (0.8.0), and Desktop starts it, keeps it running and stops it.

It has two faces:

- **The Bubs window** (0.8.0): your chats at the side, the conversation in the middle, and on the right how
  far this request has got and who on the team is doing what. Settings (the AI, its key, the limit per
  request) are in the same window. Desktop opens with it.
- **Pip**, the small companion that floats in a corner above your other apps, about 72 px across. Click it
  and it opens into a panel with the same chat, the squad, and every Bubs project on this computer. Close
  the Bubs window, or press *Pip mode*, and Pip keeps watch. The button at the top of Pip's panel, or *Open
  the Bubs window* in the tray, brings the window back.

It is a native app built with [Tauri 2](https://tauri.app) and Rust. It runs on Linux, and on Windows 10 and 11
(64-bit) since 0.16.0, and on Macs with Apple Silicon (M1 or later, macOS 11 or later) since 0.24.0. Intel
Macs aren't covered yet, because on-computer voice input has no build for them.

### The engine inside (0.8.0)

The packages carry a private Python (python-build-standalone 3.12, pinned by SHA-256) with the Bubs app's
engine and its web parts, put there by `tools/bundle_engine.sh` when the packages are built. Desktop runs
it on a free port on 127.0.0.1, only for itself, and the page never sees the address or the token. If the
engine stops, Desktop starts it again after 1, 2, 4 … up to 30 seconds, and it stops when Desktop quits,
even if Desktop is killed. Its messages go to `~/.bubs/desktop-engine.log`.

It uses the same folder as the Bubs web app, `~/.bubs` (or `$BUBS_HOME`): the same settings, keys and chats.
So the two share their configuration but don't depend on each other. If you also run `bubs-app serve`,
both work on the same chats (the app's database allows that, and a run is picked up again only when its
heartbeat is a minute old).

Settings → Engine can point Desktop at a Bubs app you run yourself instead, as Desktop 0.7 and older did.
A build without the engine inside (a plain `cargo build` without running the bundle script) uses a Bubs
app installed on this computer, if there is one, and otherwise says that the engine is missing.

The plugin's corner widget (`bubs.py serve`) and the Bubs app's web dashboard (`bubs-app serve`) keep
working as before.

## What it connects to

| Source | What you start | What Bubs Desktop reads |
|---|---|---|
| **Every Bubs plugin job on this computer** (plugin 1.5.7 or later) | Nothing. Install the plugin and Bubs Desktop once; every job you start with `/bubs`, in any folder, shows up by itself | The list of jobs in `~/.bubs/projects.json`, then each job's own `.bubs/state.json` and `.bubs/roster.json`, read from disk once a second (a file that hasn't changed isn't read again) |
| The Bubs app, 2.0.0b4 or later | `bubs-app serve` (or the background service) | `GET /api/squad` once a second with the API token, plus the running run's live events (`/api/runs/<id>/events`). The message box writes too: see below |
| An older plugin's widget server (1.5.6 or earlier) | `python3 skills/bubs/scripts/bubs.py serve` in a project | `GET /status.json` once a second (no token needed). Listed only while no job lists itself |

### Several projects at once

Two or three Claude Code sessions can each run a Bubs job in its own folder at the same time. Each job keeps
its own state in its own `.bubs` folder, so they don't mix tasks or tokens. Once Bubs Desktop finds two or
more, opening the mascot starts on **Projects**: every project at once, the ones that need you first, then
the running ones, then the finished ones. Each row shows the folder's name, its goal, how far it has got
(tasks done, who is working) and its state. Click a row to follow that project in the team chat. A finished
project opens on its result. The button in the title bar names the project on screen and also opens the
list.

By default the panel follows whichever project is working: a project that needs you comes first, then a
running one, then the most recently active. Picking one keeps it on screen (the choice is saved). Ticking
"Follow whichever project is working" goes back to automatic. The mascot shows when any project is working,
and its badge counts every project that needs you, not only the one on screen.

The Bubs app runs one job at a time. A second request while one is going is refused with "a run is already
going".

Reading the job files is read-only. Bubs Desktop reads only `state.json` and `roster.json` inside a folder
named `.bubs` (or the older `.squad`), caps each file's size, and skips any list entry that points anywhere
else. The plugin writes the list only for real jobs (a goal or a task), never for every folder Claude was
opened in. `bubs.py projects` shows the same list, and `bubs.py projects forget <id>` takes a job off it.

The Bubs app and an older widget server both listen on `http://127.0.0.1:8765` by default, so leave
**Type** on *Find out* and Bubs Desktop works out which one is there.

The app's API token is read from `$BUBS_HOME/api-token` (by default `~/.bubs/api-token`) by the Rust side
of Bubs Desktop and sent only in the `X-Bubs-Token` header, only to this computer. Bubs Desktop accepts
only `localhost`, `127.0.0.1` or `::1` addresses, so the token never goes anywhere else. The page never sees
the token: it can't make network requests at all (see `src-tauri/capabilities/main.json` and the CSP in
`src-tauri/tauri.conf.json`).

Bubs Desktop sends only two kinds of writes, both to the Bubs app, and only when you ask: `POST /api/runs`
with the words you typed in the message box (`{"goal": …}`, nothing else), and `POST /api/runs/<id>/cancel`
when you click *Stop run* twice. Rust builds both requests. The page passes only the words or the run id,
which Rust checks first (no empty requests, under 4,000 characters, run ids of letters and digits only).
It never sends an address, a header or a run plan. The run then works like any other run in the app: the
app's own approval rules decide which tools it may use.

There is no demo mode. If no job is found and nothing answers at the address, the panel says so and keeps
looking: job files once a second, the address every 5 seconds. Data from a backend that has stopped
answering is greyed out and marked as not live.

## Install (Windows)

Download `Bubs_<version>_x64-setup.exe` from the latest
[release](https://github.com/rachitjha20/bubs/releases) (or, for a newer untested build, the
**bubs-desktop-windows** artifact of the **desktop** workflow) and run it. It installs for you only, in
`%LOCALAPPDATA%\Bubs`, with no administrator rights, and puts Bubs in the Start menu. The installer isn't
signed yet, so Windows SmartScreen warns the first time: choose *More info*, then *Run anyway*. Bubs keeps
its settings, keys and chats in `%USERPROFILE%\.bubs`, the same folder as on Linux.

## Install (macOS)

Download `Bubs_<version>_aarch64.dmg` from the latest [release](https://github.com/rachitjha20/bubs/releases)
(or, for a newer untested build, the **bubs-desktop-macos** artifact of the **desktop** workflow), open it and drag Bubs to Applications. Start it from Applications:
Bubs can't find its engine when it is started from a folder reached through a symbolic link. Bubs is signed
only locally (ad hoc), not by an Apple developer account, so macOS stops it the first time. Go to System Settings, Privacy & Security, scroll down and choose
*Open Anyway* next to Bubs, then confirm. On macOS 15 and later, right-click and *Open* no longer skips this.
macOS asks once for the microphone, the first time you use voice. Bubs keeps its settings, keys and chats in
`~/.bubs`, as on Linux.

## Install (Linux)

Download the AppImage or the `.deb` from the build artifacts of the **desktop** workflow on GitHub (or
build them yourself, below).

```bash
# AppImage: no install needed
chmod +x Bubs_0.6.1_amd64.AppImage
./Bubs_0.6.1_amd64.AppImage

# or the Debian/Ubuntu package
sudo apt install ./Bubs_0.6.1_amd64.deb
bubs-desktop
```

It needs WebKitGTK 4.1 and GTK 3 (Ubuntu 22.04 or later, Debian 12 or later, Fedora 37 or later). The
`.deb` pulls them in. The tray icon uses AppIndicator: on GNOME, install the *AppIndicator and KStatusNotifierItem
Support* extension, or use the shortcut and the commands below instead.

### Snap

`snap/snapcraft.yaml` packages the release `.deb` as the **bubs-desktop** snap (strict confinement,
core26, GNOME extension). It isn't in the Snap Store yet; once it is, `sudo snap install bubs-desktop`
installs it. To build and try it on Ubuntu 26.04:

```bash
cd desktop
sudo snapcraft pack --destructive-mode     # add --pro esm-apps,esm-infra if Ubuntu Pro is attached
sudo snap install --dangerous ./bubs-desktop_*_amd64.snap
sudo snap connect bubs-desktop:audio-record   # voice input; this plug isn't connected automatically
```

To package a new version, change `version`, `source` and `source-checksum` to that release's `.deb`.

What confinement changes, checked on a test install:

- Bubs keeps its settings, keys and chats in `~/snap/bubs-desktop/current/.bubs`, not `~/.bubs`, so the
  snap doesn't share them with the Bubs plugin or a Bubs app installed outside it.
- The bundled engine runs inside the snap. Projects anywhere in your home folder work, and so do
  removable drives once `removable-media` is connected; hidden folders right in your home folder don't.
- There's no Node.js inside, so MCP servers started with `npx` don't run.
- The microphone goes through ALSA to PulseAudio or PipeWire, via the `audio-record` plug.

## Using it

- **Click** the mascot to open the squad. **Drag** the mascot or the panel's top bar to move it. Drop it
  near a screen edge and it snaps to the edge. It remembers where it was, and on which monitor.
- The panel opens away from the nearest screen edges, so a mascot in the bottom-right corner opens up and to
  the left. Drag the small grip in the free corner to resize the panel. The size is kept.
- **Ctrl+Alt+B** (you can change it) opens and collapses Bubs from any app.
- **Esc** goes back to the squad from an agent or Settings, then collapses.
- The **×** button collapses to the mascot. The **–** button hides Bubs. Bring it back from the tray or
  the shortcut, or by running `bubs-desktop` again.
- The ring around the mascot turns while agents are working. A coral badge counts what needs you: approvals
  waiting in the Bubs app, blocked tasks, and agents that hit an error.
- The mascot is Pip, a coral bird in a navy captain's cap (the Captain, also in the chat and the panel's top bar). It is alive. It breathes, blinks at its own pace, glances around and follows your pointer, and
  squishes when you click it. Every few seconds it does a move of its own: a hop, a spin, a stretch, a
  wiggle, a head tilt, a wink, a wing flap, a duck-and-pop or a look around. Its face shows how the team
  is doing: it reads along and nods while the team works, bounces and waves its antenna when something needs
  you, spins and hops when a run ends well, dozes after twenty quiet minutes, and goes grey when Bubs isn't
  connected. Settings, Look, Animation: *Reduced* keeps the faces and blinks without the movement; *Off*
  stops it all.

### When something needs you

A task or a tool call in the Bubs app that needs your yes shows **Allow once** and **Skip it** right where
you see it: in the team chat, on the project's row in Projects, and, while the panel is closed, in a note
that opens beside the mascot. The note shows each new request once. *Open* takes you to that project, and
the × closes the note (the badge stays until it is answered). Allow once lets that one request through.
Skip it says no, and the team carries on without it. An unanswered request is turned down by the app after
10 minutes, as before.

A plugin job asks for its yes inside Claude, where it runs, so for those Bubs Desktop shows that it is
waiting and doesn't offer buttons.

### A finished run

A finished project opens on its result: the Captain's answer, who did what, and **Copy**. With the Bubs app,
**Open in the Bubs app** opens the run's page in your browser for the full report. *See the team chat* goes
back to how the work happened. The chat's last message has a *Read the result* button too.

From a terminal, or a desktop shortcut you make yourself:

```bash
bubs-desktop            # start, or bring the running one forward and open it
bubs-desktop --toggle   # open or collapse
bubs-desktop --collapse
bubs-desktop --quit
```

### The team chat

Every message comes from something the backend reported. Nothing is scripted, and no progress is made up.

| Message | Comes from |
|---|---|
| Your request | the run's goal (the app) or the job's goal (the plugin) |
| Captain: "Got it…", then the plan | the run starting; the planned tasks and who has each. The plan is a checklist that ticks itself off as tasks end, with who has each task and how long it took |
| "Started …" (a short line) | the task's start time |
| Teammate typing | the task is running. From the Bubs app you also see the text it is writing as it streams, the tool it is using, and how long it has been going |
| Teammate: "Done" | the task ended. From the Bubs app it includes the task's own output, cut short; *Show work* opens it in full. Its tokens are shown under it |
| Teammate: failed | the task failed, with the reason the backend gave |
| Teammate: waiting for your OK | the task waits for an approval (in the Bubs app, under Approvals) or is blocked |
| Captain: wrap-up | the run ended. From the Bubs app this is the Captain's final answer; otherwise tasks done and tokens |

The row of faces under the title bar is the team on this run, the Captain first. A turning ring means that
one is working, a tick means done, and a coral mark means they need you. Click a face to see that teammate's
work. Next to them: tasks done, the time so far and the tokens used. If you scroll up to read, new messages
don't pull you back down. A *Show new activity* button takes you there instead.

### Giving the team work

With the Bubs app connected, type a request in the box at the bottom of the chat and press Enter
(Shift+Enter starts a new line). Your message shows at once, and the Captain is shown reading it while the
app plans. Then the plan, the hand-offs and the work appear as usual. The app runs one request at a time.
While a run is going the box waits, and *Stop run* (click it twice) asks the app to stop: nothing new starts,
but a step already under way may still finish. If the app refuses a request, the reason is shown under the
box and your words are put back, so nothing you typed is lost.

With only the plugin around, the box is switched off and says why. The plugin's team works inside Claude, so
it takes requests there: ask Claude with `/bubs`, and the job shows up in the chat as the team works. When
the Bubs app is running too, the box works even while a plugin job is on screen: the request goes to the
app's team, in a new chat.

When the Bubs app isn't running, the box says so and offers *Start the Bubs app*. When the app has no AI key
for its provider yet, the box waits and offers *Set up*, which opens Settings. On the offline demo model it
works but says the answers are only samples.

When a task fails, the chat says why in plain words and what to try next (for example, a reply cut off at
the reply length: raise it in Settings), with the app's own message on hover. A plan the app made without
the Captain no longer repeats your whole request in every task: each line shows that teammate's focus.

### Chats (0.7.0, with the Bubs app 2.0.0b17)

A chat is a request and the follow-ups you send after it. A follow-up remembers: every task of it, and the
Captain, see the chat's last request and answer. *Chats* lists them all, newest first, with how many
messages each has. *New chat* starts a fresh one. Pick an old chat to read it again, earlier requests and
the Captain's answers first, then send a follow-up there. The chat at the top of the Team chat tab names the
chat you're in; click it for the list.

Chats come from the Bubs app's own records (each follow-up run notes the run it continues), so the web app
and Desktop see the same history. With a Bubs app older than 2.0.0b17, every request is a chat of its own.
The app still runs one request at a time, so while one runs, other chats wait.

### Setting up the AI (0.7.0)

Settings starts with the AI, so nobody needs a terminal. With Desktop's own engine (0.8.0), there is no app to
start or stop, so those two switches only show when Desktop uses a Bubs app you run yourself:

- **Start** and **Stop** it. Start runs `bubs-app serve` on the port of the backend address (Bubs looks for
  `bubs-app` on the PATH and in `~/.local/bin`). Its messages go to `~/.bubs/desktop-started-app.log`. Stop
  asks the app to stop (app 2.0.0b17), and waits for a run to end first.
- **Start the Bubs app when I log in** installs the app's own login service (`bubs-app service install`),
  or removes it.
- **First start** (0.9.0): while the AI isn't set up (the offline demo, or a provider with no key), the window
  opens on three steps: pick the AI, paste its key, pick a model from the list that key can use. Bubs asks the
  provider for that list (no tokens spent), so there's no model name to type. *Skip for now* keeps the demo;
  *Set the AI up step by step* in Settings opens it again.
- **AI provider, model and limit per run** in US dollars (0 = no limit). The model is a menu of the models
  your key can use (0.9.0); *Type another name…* is there for one the list doesn't show. *More AI options*: the reply length
  (the most tokens a reply starts with, and the longest a cut-off reply may grow to), a different model for small, medium and large tasks from the same
  provider, and a backup AI that takes over when the main one is busy or down.
- **A different AI for each kind of task** (0.8.1, app 2.0.0b19), also under *More AI options*: code, product
  and design, strategy, marketing and sales, money, legal and people, helpers, and checking the work can each
  have their own provider and model, or stay on the main AI. Pip, the Captain, always uses the main AI.
- **API key**: pick the provider under *Key for* (the main AI's, or another one in use), paste the key and press *Save key*. Bubs Desktop writes it to `~/.bubs/service.env`, a file only
  you can read (mode 600), and the app reads it again at once (app 2.0.0b17; older apps on their next
  start). The key is never shown again, logged, or sent anywhere but that file: the panel only learns where
  a key comes from, such as "environment variable ANTHROPIC_API_KEY".

**Where files go** (0.9.0, app 2.0.0b27): every chat saves its files in one folder you pick. The first
message of a chat opens the system's folder window, follow-ups keep the folder, and the folder chip under the
message box changes it. The page only gets back the path you picked; Rust sends it with the request.

**Approvals** (0.9.0): when a teammate needs your OK, the card says what for in words (Save a file, Delete a
file, Start the app it built), with the file, the folder and what would be written, before *Allow once* or
*Skip it*.

The token file is the app's own password, which the app makes. If it holds what looks like an AI key, Bubs
Desktop won't send it and says where the key belongs instead, and the app (2.0.0b17) refuses to start with
the same advice, without changing or deleting the file.

### What this changed, and Undo (0.17.0, needs app 2.0.0b40)

Under every finished request, **What this changed** lists the files the team's own saves added, changed or
deleted in the folder, with the lines added and removed. Tap a file to see each line that changed. Files that
changed while it ran without the team's saves (a command it ran, or you) are listed too.

**Undo this request** puts those files back as they were before it, and removes the files and empty folders
it made. It works in any folder, with or without git. A file you (or a later request) changed since is left
alone and named; open it and pick **Undo anyway** to put that one back too. **Redo** brings back exactly what
an undo replaced, so nothing you wrote is lost. Undo waits while a request is going.

### Browser test and Finish this (0.15.0, needs app 2.0.0b36)

With **Run code** on (in Settings or the project's setup), after a build Bubs starts the app and opens it in a
browser already on your computer: Chrome, Chromium, Edge, Brave or Firefox, hidden, with a new empty profile
and only the app's own pages. It opens the pages it can reach on a phone-sized and a desktop-sized screen,
tries a few things a customer would do, and shows under the answer what worked and what didn't, with a
screenshot of each (click one to see it larger). Nothing is downloaded; with no such browser it says so.

When Bubs' own checks find gaps (tasks that didn't finish, a critic's fix that wasn't settled, a code
problem, failed browser checks), **Finish this** under the answer sends the team back for only those, in the
same folder, keeping the technology and the look. It is a new message in the same chat, inside your cost
limit, and ends with a new browser test.

### Which look (0.14.0, needs app 2.0.0b35)

The same card also asks which look the build should have: **Its own look** (recommended, designed for the
subject), **Material (Google)**, **Apple style** or **Astryx (Meta)**. The designer, the developers and the
design critic all follow it. A request that already names a look ("in Material", "like an iPhone app", "our
brand colours") is the answer. In a project it is kept with the technology and can be changed under
**Look for builds** in the project's settings.

### Which technology (0.13.0, needs app 2.0.0b33)

Before a build, Pip asks in the chat which technology the team should use: three choices with one
recommended, **You choose**, or **Something else**. In a project the answer is kept ("Use this for every
build in this project") and can be changed under the project's settings, **Technology for builds**. Pip
doesn't ask when the request names a technology, when the folder already has code, or for a follow-up.

When Bubs has no skill for the choice, the question also offers to read its official docs on the web first.
What it learns shows as a card under the answer and in **Skills** (the page): later requests
use it only after you keep it.

### Cost limit (0.12.1, bundles app 2.0.0b32)

The cost limit set in Settings now holds inside a task and for the final summary, and keeps 20% for the
security review and critic. No other change in Desktop itself.

### Whole builds (0.12.0, needs app 2.0.0b31)

When a teammate waits for your OK and the window isn't in front, Bubs Desktop shows a **system
notification** saying what is asked, and the taskbar marks the window. Pip's note for it stays until you
answer; *Not now* brings it back two minutes later if it is still waiting. A project that saves files
without asking now replaces them without asking too (the app keeps a copy of each replaced file). A task
that didn't finish its work says **Not finished** and why, instead of Done.

### Projects, replies and voice (0.11.0, needs app 2.0.0b30)

**Projects** sit in the left rail above the chats. *New project* asks once for a name, a colour, the
folder, whether new files are saved without asking, whether the team may run the code it builds and how
often to ask. Each chat in the project uses that folder and those choices, and shares the project's
**knowledge**: notes, text files, and any result you keep with *Add to project knowledge*.

**Reply** under a finished message redoes only that part, and the reply shows nested under the message
it answers. The **mic** in the message box (Ctrl+Space) turns speech into words: on this computer by
default (free, an 82 MB model downloaded once, audio never leaves it), or through your OpenAI or Gemini
key (Settings, Voice). Desktop records with cpal and sends the recording only to its own engine.

Settings also has **Running code**: let the team run what it builds, and ask never, once per chat or
before every command. A project's own choice wins.

### Files and Preview (0.10.0)

For work that builds something, the full window's right column has three tabs: **Team** (as before),
**Files** and **Preview**. The *Files* and *Preview* buttons at the top of the chat open them too.

- **Files** lists the folder the chat's team worked in (the folder of its last request, else the Bubs app's
  workspace). Files written during this chat are marked *changed*, and the folders holding them open by
  themselves. Pick a file to read or change it in the editor, with colours for JavaScript, TypeScript,
  Python, HTML, CSS, JSON, Markdown, Rust and PHP, line numbers, search (Ctrl+F) and undo. **Ctrl+S** or
  *Save* saves it. If the team wrote the file again after you opened it, nothing is overwritten: you choose
  *Load theirs* or *Save mine anyway*. Files over 2 MB and pictures or other non-text files aren't opened.
  *Open in my editor* opens the folder in the program your computer uses for folders.
- **Preview** shows the page the team built, straight from the folder (its `index.html`, or one in
  `public/`, `dist/`, `build/`, `site/` or `docs/`), or any app running on this computer: type its address,
  such as `localhost:5173`. Back, forward and reload work on the addresses you open there. Any other web
  address opens in a separate *Bubs preview* window.

The editor is [CodeMirror 6](https://codemirror.net) (MIT), about 0.8 MB, bundled in `src/vendor/`. The
preview uses the system web view Desktop already runs in, so it adds nothing to the download.

What it can and can't reach: the page only names a file by its path inside the folder. Rust finds the folder
itself, refuses `..`, absolute paths and links, and only saves files that already exist, through a new file
that then replaces the old one in one step. Pages shown in Preview and in the preview window can't call any
Bubs command (no capability names them), can't see the window around them, and only the full window's Preview
tab is served the team's files. A page from an app running on this computer can't read them either.

### Settings

The Bubs app's setup (above), then the backend address and type, the token file, launch at login, always on top, a click-through mascot, the
default corner, size (compact 64 px / 340×500, regular 72 px / 370×580, large 80 px / 400×650), theme
(system, light, dark), animation (full, reduced, off), the shortcut, and the display backend. They're kept in
`~/.config/dev.bubs.desktop/settings.json`, along with the window's mode, spot and size, so Bubs comes back
the way you left it.

**Click-through** lets clicks pass through the collapsed mascot to whatever is under it. It is off unless
you turn it on, and it switches itself off when you open the panel, from the tray, with the shortcut,
when you run `bubs-desktop` again, and every time Bubs restarts. So there is always a way back.

## X11 and Wayland

Bubs Desktop checks the desktop session when it starts and lists what works under **Settings → This
desktop**, with a reason for anything that doesn't.

| | X11 | Wayland, through XWayland (the default) | Native Wayland |
|---|---|---|---|
| Transparent window | with a compositor (all mainstream desktops) | yes | yes |
| Always on top | yes | yes on GNOME and KDE | no, the compositor decides |
| Saved position | yes | yes | no, the compositor places it |
| No taskbar entry | yes | yes | depends on the compositor |
| Global shortcut | yes | yes while any X11 or XWayland app has focus, so bind `bubs-desktop --toggle` as a desktop shortcut too | no, bind `bubs-desktop --toggle` |

On a Wayland session Bubs Desktop runs itself through XWayland (`GDK_BACKEND=x11`), because native Wayland
doesn't let a window place itself or stay on top. If `GDK_BACKEND` is already set, Bubs uses that. To try
native Wayland anyway, set **Display backend** to *Native Wayland* and restart Bubs.

Without a compositor (a bare X11 window manager), the window can't be see-through. Bubs then draws a solid
panel and a square behind the mascot, and says so in Settings.

If the window is blank or flickers on an NVIDIA card, start it with `WEBKIT_DISABLE_DMABUF_RENDERER=1
bubs-desktop`. That is a known WebKitGTK issue, not a Bubs one.

## Develop

```bash
# Ubuntu/Debian build dependencies (Tauri 2)
sudo apt install libwebkit2gtk-4.1-dev build-essential curl wget file libxdo-dev libssl-dev \
  libayatana-appindicator3-dev librsvg2-dev libasound2-dev
# Rust (rustup) and Node 18+, then:
cd desktop
npm install
npm run dev        # runs the app with the page reloading as you edit src/
npm test           # the page's squad model (node --test), against fixtures from both real backends
(cd src-tauri && cargo test)   # settings, placement, the project list, the backend address and SSE parsing
npm run build      # release build plus AppImage and .deb in src-tauri/target/release/bundle/
```

To try it against real data without an AI key, start a job or two with the plugin (1.5.7 or later) in any
folders. Bubs Desktop finds them by itself:

```bash
python3 ../skills/bubs/scripts/bubs.py init "Try Bubs Desktop"
python3 ../skills/bubs/scripts/bubs.py set researcher working "Scan competitor pricing" --tokens 1200
python3 ../skills/bubs/scripts/bubs.py projects      # the jobs Bubs Desktop lists
```

To look at the page in any browser, with made-up data and no Rust build:

```bash
python3 tests/preview/serve.py      # then open http://127.0.0.1:8790/?scene=live&projects=3
```

Scenes: `live`, `approval`, `done`, `empty`, `plugin`, `offline`; add `&theme=dark`, `&approvals=1` (a request
waiting in the Bubs app) and `&mode=collapsed` (the mascot, and its note when something needs you). The fake data is only for
looking at the page and never ships in the app.

Or run the Bubs app with its built-in `mock` provider (`bubs-app setup`, choose mock), start `bubs-app serve`,
and start a run from its web page.

### How it's built

```
desktop/
  src/                  the page: plain HTML, CSS and JavaScript modules, no build step
    index.html          mascot, squad panel, agent detail, settings
    app.js              draws what Rust sends; asks Rust for every change
    squad.js            one squad model from either backend (tested with node --test)
    chat.js             the team chat, built from the squad model and the live run events (tested too)
    avatars.js          the Bubs bots, the same drawing as the plugin widget's
    fonts/              DM Sans, IBM Plex Mono, Instrument Serif (SIL OFL), as on the website
    workspace.js        the full window's Files and Preview tabs (tested too)
    vendor/             CodeMirror 6 (MIT), built by tools/codemirror/build.sh from the pinned packages
  src-tauri/
    src/lib.rs          app setup, commands, settings changes, single instance, shortcut
    src/window.rs       collapsed and expanded placement, edges, snapping, monitors, saving the spot
    src/backend.rs      connection, detection, polling, live events, reconnection, token handling
    src/projects.rs     every plugin job on this computer, read from its own files (read-only, size-capped)
    src/tray.rs         tray icon and menu
    src/display.rs      X11 / Wayland detection, the XWayland choice, the features report
    src/settings.rs     the settings file (atomic writes, safe defaults)
    src/files.rs        the Files tab's folder: list, read, save, and the bubsfiles: address for Preview
    capabilities/       what the page may call: listening to Rust's events, nothing else
  icons-src/            the icon and tray icon as SVG (npm run icons regenerates the PNGs)
```

The page receives these events from Rust: `bubs://squad` (the followed project's data, with its `project` id),
`bubs://projects` (every project found: id, name, path, kind, goal, state, working, tasks done and total,
pending approvals, when it ended and was last active, plus which one is followed), `bubs://connection`,
`bubs://activity` (live run events from the Bubs app), `bubs://mode`, `bubs://settings`,
`bubs://display`, `bubs://moved` and `bubs://open`. For the Bubs app, the squad data also carries
`detail`: each finished task's output and the Captain's final answer. Rust reads these from
`GET /api/runs/<id>` again only when a task or the run changes. It calls `snapshot`, `set_mode`, `update_settings`,
`restart_connection`, `start_drag`, `start_resize`, `start_run`, `stop_run`, `list_projects`,
`select_project` (an id, or `null` to follow the latest), `list_approvals` (id, kind, summary and time only,
never the request's details), `answer_approval` (an id and yes or no), `open_app_page` (the Bubs app's page
in the browser, at the saved address, which is always this computer), `files_list` (a run id or `null`),
`files_read`, `files_save` (a path, the text, the change time it was read at, and whether to save anyway),
`files_open_folder`, `preview_open` (an address; says where it opened) and `quit_app`. `set_mode` also takes
`peek`: the mascot with a note beside it.

## What has been tested, and what hasn't

Tested on Ubuntu 24.04 in a virtual X display (Xvfb) with the Openbox window manager and the picom
compositor, against the real plugin server and the real Bubs app (with its mock provider):
transparency around the mascot, always on top and no taskbar entry (checked with `xprop`), drag and
edge snapping, click to open and collapse, the shortcut, the saved spot and mode after a restart, opening
away from the edges, the installed `.deb`, the live events of a running app run, and reconnecting after
the backend stopped and started again. Since 0.3.0: sending a request from the message box, a refused one
(a run already going), stopping a run, and the switched-off box with the plugin. Since 0.4.0: three plugin
jobs in three folders at once (one running, one waiting for an approval, one finished), found from their
files with no server, following the one that needs you first, switching with the Project menu (saved after a
restart), and a job's change showing within a second. Since 0.6.0: a real Bubs app run with a task that
needed a yes, the note opening beside the closed mascot, *Allow once* letting the task run, and the panel
opening on Projects with the app run and three plugin jobs. Since 0.7.0: starting the Bubs app from the
message box, a request, a follow-up and a second follow-up in one chat (checked in the app's run list), a new
chat, the Chats list, reopening the older chat with its history, choosing a provider, model and limit, saving
a key (the file is mode 600 and the key is in no log), the box turning on once the key was there, and Stop.
Since 0.10.0, in the real window against the Bubs app: the Files list with the chat's changed files marked,
opening and saving a file (no temporary file left), a save refused when the file changed on disk meanwhile,
the team's page in Preview with its CSS and script, an app on `localhost` in Preview, another site opening in
its own window, and a test page in Preview finding no Bubs functions, no access to the window around it, and
(served from `localhost`) no access to the team's files. Not tested yet: macOS and Windows, and a snap.
Since 0.8.0, with no Bubs app installed: the engine inside the extracted `.deb` starting by itself, the
window's welcome, a request from it, a follow-up in the same chat, the chats and history after a restart,
Settings in the window, the engine killed and started again within seconds, the engine stopping with
Desktop, *Pip mode* and back to the window from Pip's panel, and the dark theme.

Not tested yet: the AppImage's engine on a real desktop, a real AI key through the engine inside, a real GNOME or KDE session, native Wayland and XWayland, a real tray, launch at login,
two or more real monitors (the virtual X servers here show GTK only one, so the rules for several
monitors are covered by unit tests only), mixed-DPI monitors, and a person's own Mac. Please report what you see on your own desktop.

Since 0.16.0, on GitHub's Windows machines (Windows Server, by CI on every change): the installer installs
for the user with no administrator rights, the installed Bubs starts its own engine (up in about 8 s), the
engine answers, and when Bubs is killed outright the engine stops within a second. The page and Rust tests
pass there too. Not tested on Windows: a person's own Windows 10 or 11 computer, SmartScreen's warning,
the window itself (looks, clicks, tray, the shortcut, Pip's transparency), the microphone, a real AI key,
uninstalling, and screens with scaling.

Since 0.24.0, on GitHub's Mac machines (Apple Silicon, by CI on every change): the disk image opens, Bubs
copied to `~/Applications` starts its own engine (up in about 8 s), the engine answers, and when Bubs is killed
outright the engine stops within a second. The page and Rust tests pass there too. Not tested on a Mac:
Gatekeeper's first-start prompt on a downloaded copy, the window itself, the menu bar icon, the shortcut, Pip's
transparency, the microphone prompt and voice, and a real AI key.
