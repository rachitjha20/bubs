# Changelog

## Unreleased: app 2.0.0b64 and Bubs Desktop 0.38.0, two AIs race

Aditya (1 Jan) picked "two AIs race": two AIs do the same task and a checker picks the better result.

- **Off by default.** Settings has "Two AIs race" and the second racer's AI (empty = the main AI again). With it
  on, each request has a "Race two AIs" switch, which turns itself off after sending. A race costs about twice as
  much and takes about twice as long (the racers take turns: Bubs runs one request at a time).
- **They can't overwrite each other.** Each racer works in its own copy of the folder, in Bubs' own folder. Your
  folder isn't touched during the race.
- **The checker.** Bubs' own checks first (finished, browser test, security fixes still open, code check); when
  those are close, one call to your main AI compares both answers and changes in a shuffled order, without knowing
  which AI made which. A tie goes to the cheaper racer.
- **Only the pick reaches your folder,** as a change of its own: the change view shows it and Undo takes it back.
  "Use A's work" swaps. A file you changed during the race is left alone. With "save files without asking" the pick
  goes in by itself; otherwise you pick. Only the person can start a race; a follow-up continues the pick.
- Docs: bubs-app/docs/API.md (`/api/races`), bubs-app/docs/CHANGELOG.md.

## Unreleased: app 2.0.0b63 and Bubs Desktop 0.37.0, scheduled jobs

Aditya (1 Jan) picked scheduled jobs: Bubs runs a task on its own at set times, such as a daily report, within
a cost limit.

- **A Jobs page** in Bubs Desktop and the web app (the same `jobsview.js`). A job is a request in your own words,
  a schedule (every day, some weekdays, every few hours, once) and a cost limit per run, with an optional limit
  per calendar month. Run now, Change, Turn off, Pause all jobs, and the last results with a link to each run.
- **Nothing is made up by surprise.** A time that passed while Bubs was closed is marked missed; opening Bubs
  never starts a job because of it, unless the job asks for one run when Bubs opens (two minutes after, once).
  A job that comes due during another run waits up to 30 minutes, then skips that time. A run a job started
  that was cut off is never rerun by itself.
- **Limits hold.** While a job's run goes, the lower of its own limit and your cost limit per run applies.
  After three failures in a row Bubs turns the job off and says why. A job's run asks for your yes like any
  run; nothing is approved because nobody is there.
- Only the person can make, change or start a job; the API token alone can read them. Docs:
  [bubs-app/docs/JOBS.md](bubs-app/docs/JOBS.md).

## Unreleased: app 2.0.0b62 and Bubs Desktop 0.36.0, shops that look current

Aditya (1 Jan), on the plant shop from the first real shop build: "too basic ... not up to the par with current
generation". Beyond the request being read as a document (fixed in 2.0.0b61), that run showed five more causes.

- **A design that wasn't saved isn't done.** A build's designer task that saves no `design.md` now shows as
  unfinished. In the shop run the designer's file came back as text and the task still showed as done. The look
  kit is still written, from the chosen look's starting values.
- **Two design skills, not five.** A designer or design critic gets the two design packs that best match the
  request. The shop run loaded five (shop, dashboard, flows, marketplace and the base), which blurred the brief.
- **The look review finds an AI that can see.** When the reviewer's own AI can't look at pictures, Bubs uses
  another AI whose key is already saved in Bubs that can. It keeps the run's cost limit. When none of them can,
  the answer says so and names the kind of AI to add.
- **No template colours.** Stock Material, Bootstrap and Tailwind swatches (the shop had #4CAF50, #FFC107 and
  #FF5722) are deepened, and the change is said; the designer is told to take colours from the subject's world.
- **A picture for each product.** The kit draws six different product pictures in the look's colours
  (`look/art/product-1.svg` to `product-6.svg`), so a shop's cards no longer all show the same picture.

## Unreleased: app 2.0.0b61 and Bubs Desktop 0.35.0, fixes from the first real shop build

Aditya (1 Jan): prove Bubs works with real accounts. The first real build, a plant shop with Razorpay,
email and WhatsApp, found these.

- **A shop is software, even when it sends email.** Bubs read any request with a word like "email" in it as a
  document, so the shop ran without its technology and services question, its staged team, the look kit
  (fonts, theme, pictures) and the look review. A document word now counts only when it's what the request
  makes ("make a pitch deck for my app"), and shop, store, e-commerce and cart count as software.
- **Tool calls written as text are carried out.** The designer, on an open model through Groq, replied
  with its save-file call as plain text, so the design was never saved and the task still counted as done.
- **Finish this asks once** before it starts a paid run, in Bubs Desktop and the web app. A Finish run that
  did nothing isn't offered Finish again.
- **Shop parts in the look kit**: product cards with a photo area, prices, a cart count, quantity buttons,
  cart lines and an order summary.
- **Services is easy to find**: each project in Bubs Desktop's list has a Services entry, and "Add a service"
  lets you save keys before a build has picked the service (Desktop and the web app).

## Unreleased: app 2.0.0b60 and Bubs Desktop 0.34.0, work on GitHub projects

Aditya (1 Jan): Bubs opens an existing repository, makes changes and sends them as pull requests.

- **Open from GitHub**: type owner/name in Bubs Desktop's New project (or the web app's Projects page) and
  Bubs copies the repository into a folder of its own and makes it a project. This only reads from GitHub.
- **Send as pull request**, under the answer in that project's chat. You see everything first: the
  repository and who can see it, the new `bubs/` branch, the title and description (you can edit both),
  every changed file with lines added and removed and the change itself, what stays behind (secret files,
  local databases) and the security check on exactly the files that go. Only your press of Send sends it.
  More changes later go to the same pull request. **Get latest** goes back to the main branch, up to date.
- **Safe by default**: Bubs never pushes to the main branch and never force-pushes. The token (a
  fine-grained one, for the repositories you pick) lives in your OS keyring or Bubs' private keys file, goes
  to git only for github.com and only for the command that needs it, and never reaches the AI, a log or
  `.git/config`. The repository's hooks never run, a folder whose git settings could run a program is
  refused, and the AI's file tools can't change the `.git` folder. Commits are in your GitHub name with your
  private no-reply address.
- Not yet: forks (for repositories you can't push to), GitLab and Bitbucket.

## Unreleased: app 2.0.0b59 and Bubs Desktop 0.33.0, fixes found checking Put online, payments and messages against the services' own docs

- **WhatsApp order updates** use Graph API v25.0. Apps built with v21.0 would have stopped sending when Meta
  retires it on 21 Jan 2027. The webhook's WHATSAPP_VERIFY_TOKEN is now in the app's list of settings too.
- **Email through Resend**: built apps send a User-Agent header on every service call. Resend refuses a call
  without one (403, error 1010), and the local stand-in now does the same, so Bubs' own tests catch it.
- **Cloudflare**: a new account with no workers.dev address gets a plain message before anything is uploaded,
  instead of failing half way.

## Unreleased: app 2.0.0b58 and Bubs Desktop 0.32.0, seven more AI providers

Aditya (31 Dec): "not just groq but all the llm service provider".

- **Seven more AI services**: Fireworks AI, Cerebras, Moonshot AI (Kimi), Z.ai (GLM), NVIDIA, Hugging Face and
  DeepInfra. Pick them in Bubs Desktop or the web app, and save their keys under **Key for**.
- **Any other OpenAI-compatible server in Bubs Desktop**: a Server address box appears for that choice, so it
  no longer needs config.json. Switching to another provider clears it.
- **Clearer key messages**: xAI's wrong-key answer, retired models, and services whose model list is public.
- A free fake-key check reached all 17 hosted services. Only Claude and Groq have done real work so far.

## Unreleased: app 2.0.0b57, Bubs Desktop 0.31.0 and plugin 1.6.8, every role fits its work to the user

Aditya (31 Dec): skills for all roles "on industrial level", so even basic work "feels designed with the
theme and requirements of the user". This covers the roles the design release didn't.

- **Fit it to this user**, in 28 role packs (sales keeps its earlier pack). Each role writes the user's
  brief from their own words before it starts: audience, voice, real content and limits. It checks the
  result against that brief before it hands back, including a swap test: could a competitor send this
  by changing the name?
- **Limits are hard.** A discount, budget, price, date, hours or headcount the user set is never exceeded,
  widened or applied beyond its condition. If the work needs more, the role tells the user and never
  offers it to a customer.
- **No invented facts.** Anything the user didn't give goes in [brackets] and under "For you to confirm".
  That includes offers, rewards, follow-up dates, contact routes, policies and counts. The user's facts
  stay word for word. Laws and tax dates are marked "confirm with a lawyer/accountant" unless a source is
  named.
- **New topic packs**, loaded only when the job names them: `marketer-launch`, `marketer-pricing`,
  `finance-cashflow`, `legal-contracts`, `devops-release`. Sources and licences are listed in
  `docs/skill-sources.md`: Anthropic knowledge-work plugins (Apache-2.0) and Corey Haines' marketingskills
  (MIT).
- **Tested blind** (`evals/role-fit/RESULTS.md`): 18 ordinary jobs, old and new packs, written by Claude
  Sonnet 5.6 and judged by Claude Opus 5.5 without labels.
  - Round 1: new picked 8 of 12.
  - Fresh jobs: new picked 10 of 16, and invented details fell from 34 to 9.
  - Retest: data analyst 4 of 4, sales 2 of 4, so sales keeps its old pack.
  - No user limit was broken in any draft after the limits rule.

## Unreleased: app 2.0.0b56 and Bubs Desktop 0.30.0, the look fix runs in a normal small build

The paid test build on beta 10 (1 Jan 2027, a yoga studio booking site, $0.145) ran none of the look fix.
This release fixes the four causes it found.

- **The designer stays in small builds.** The design critic no longer counts toward a size's role limit,
  the same as the critic. A build plan that has room gets one designer task before the code, and the
  Captain is told to keep the designer when it is asked to merge roles. A build with no room for a designer
  still gets the look kit, written from the chosen look's starting values before the first code task, and the
  answer says so.
- **A site in a subfolder is tested.** The browser test, and so the look review, now opens the one site it
  finds up to two folders down (such as `yoga/shanti-yoga/`). It serves the project's `look/` kit to that site.
  It doesn't guess between two sites.
- **A skipped browser test is said.** When Bubs can't open the build in a browser, the run, the trace and the
  answer say why, and the look review says that no one looked at the pages.
- **A server when someone else must see the data.** The technology question now puts a stack with a server
  first when the request has bookings, reservations, appointments or enquiries, or an owner or admin who sees
  what people send. Before, a booking site was offered plain HTML first, so each booking stayed in the
  visitor's own browser.
- **Tested in a normal small build:** the Captain plans a squad build of the same request with the same six
  roles. The look kit, a real browser test of the subfolder site and the look review all run.

## Unreleased: app 2.0.0b55, Bubs Desktop 0.29.0 and plugin 1.6.7, design skills for every kind of work

Aditya (31 Dec): design skills "for each and every type of web design, app design, content and others", at a
professional standard even on a basic website, and made for the user's own theme and requirements.

- **15 designer packs, one per kind of work:** landing pages, online shops, booking sites for local businesses,
  portfolios and agencies, blogs, news and docs, marketplaces and listings, dashboards and work tools, phone
  apps, forms and flows (signup, onboarding, checkout), games, emails and newsletters, social posts and ads,
  slides and decks, logos and brand kits, print and documents. Each sets the screens, their order, the states
  and the checks for its kind; the look the user chose still wins.
- **4 writing packs for the content writer:** website words, social media, email, blogs and articles.
- **Only what the request needs:** a pack comes with a task only when the goal or task names its kind
  ("salon booking site", "pitch deck"), so a run pays for 1 or 2 of them, about 600 to 700 tokens each.
- **Made for this user:** the designer lists 5 things from the subject's own world before choosing colours, and
  runs a swap test (if the page still works with another business's name, it is a template). The design critic
  checks the same, checks that the kind of work has what its visitors need, and measures the gap under the
  header. The web developer builds the design file's tokens, sections and states as drawn.
- **Tested** on 7 ordinary briefs (eatery, pottery shop, invoicing waitlist, dairy dashboard, plant care app,
  pitch deck, Diwali carousel), old skills against new, by looking at the pages. Both picked up each theme; the
  new skills added what each kind needs. Two flaws the pictures showed were fixed in the packs.
- Sources and licences (UI UX Pro Max, Vercel Web Interface Guidelines, Matthew Blode's agent skills, Open
  Design's email template, Charlie Hills' social media skills): `docs/skill-sources.md`.
- A test that assumed which of two critics finishes first now accepts either.

## Unreleased: app 2.0.0b54 and Bubs Desktop 0.28.0, put a finished app online, payments and messages in the apps Bubs builds, and safer running

Three parts in one release (the planned b52 and b53 versions were folded into this one).

### Put a finished app online in one step

Aditya chose "Put it online in one step", with Cloudflare for static sites and Fly.io for apps with a server.
Built on a branch and tested against fake hosts only; no real account has been used yet.

- **Put it online.** Under a project chat's last answer, in Bubs Desktop and the web app. A static site goes to
  Cloudflare (free, a workers.dev address). An app with a server goes to Fly.io, about $2.34 a month for a
  small machine and a 1 GB disk, which Fly's free $5 a month may cover. Both use the person's own account.
- **One review before anything goes:** the address, the host and a cost estimate (ticked when it isn't free),
  what is uploaded, what is left out (`.env` and other secret files, local databases, `.git`, dependency
  folders, what `.gitignore` names, links out of the project), the secrets the app needs (names only, values
  go to the host's secret store and Bubs keeps no copy) and the security check on exactly those files. A
  "fix" finding locks Publish; "Publish anyway" must name each one. Publish is refused if the files changed
  since the review. Only the person's own press publishes: no role, plan step, schedule or MCP call can.
- **SQLite data is kept.** On Fly.io a SQLite app always gets its own disk, and its data is snapshotted before
  an update. A SQLite app is never sent to a host without a disk.
- **Updates, failures, offline.** "Update online copy" shows what changed. A failed first deploy is removed so
  it costs nothing; a failed update puts the previous version back. "Take offline" stops the address and keeps
  the data; deleting from the host is a separate step where you type the app's name.
- **Hosting in Settings.** Paste a Cloudflare API token or a Fly.io deploy token once. It goes to the OS
  keyring or the private keys file, is never shown again, and never reaches the AI or code the team runs.
  Fly.io's official flyctl can be downloaded into Bubs' own folder, checked against its release checksum.
- After publishing, Bubs loads the live pages (GET only, no forms) and says what it saw.

### Payments, email and WhatsApp in the apps Bubs builds

Aditya chose "Payments and messages" on 30 Dec: apps Bubs builds can take payments and send real emails and
WhatsApp messages. Stripe takes new Indian businesses by invite only, so Razorpay is offered as well.

- **Asked once, with the technology.** The technology question now asks which services the app uses:
  payments (Razorpay, Stripe or both), email (Resend or your own SMTP) and WhatsApp (a free chat link, or
  order updates through Meta's Cloud API). A request that names them ("with a payment gateway and WhatsApp")
  picks them for you. The answer is kept with the project's technology.
- **Built the safe way.** Every role is told the same pattern: buyers pay on the service's own hosted page,
  an order is paid only when a signed notice arrives (checked over the raw body, constant-time, once per
  event), the server sets the price, keys come only from environment variables, and WhatsApp messages go only
  to customers who ticked a consent box, as templates the owner had approved.
- **Test mode only while Bubs works.** Builds and their tests talk to local stand-ins for Stripe, Razorpay,
  Resend, SMTP and the Cloud API, which send correctly signed notices back. Nothing real is charged or sent.
  The browser test also sends each webhook route a wrongly signed notice; a route that accepts it is a problem.
- **The code check** finds keys written in code or in browser-readable variables, webhook routes that check
  no signature or compare it with a plain `==`, orders marked paid from the return page, prices taken from the
  page, the app's own card or UPI PIN fields, and WhatsApp sends with no consent check.
- **Services panel** (Bubs Desktop project settings, and the web app's Projects page): type each service's
  test and live keys. They are kept outside the project folder (the system keyring, or a file only you can
  read), are never shown again (only the last 4 characters), and Bubs' AI helpers can't read them; the AI's
  file tools no longer open `.env` files either. **Go live** is your own press: it needs live keys, a public
  address, a tick that you tried it in test mode there, and the words "I understand".

### A fence around the code Bubs runs, and changes that need you

Hardening of how Bubs runs the code it builds and who can make changes.

- **A fence around code Bubs runs.** With Run code on, the build's own commands (install, tests, start) run
  fenced off: they can read the system and their own tools, change only their project, its scratch copy,
  temporary files and package caches, and can't open Bubs' own folder, the home folder's credential folders or
  other programs. On Linux this is Landlock (kernel 5.13 and later, no admin rights) with a filter on local
  sockets; on macOS the system sandbox. Where Bubs can't set up a fence (Windows for now), Run code asks before
  every command, whatever the setting says.
- **Changes need you.** Bubs' API token is for programs (the MCP server, scripts): it reads, starts a run with a
  goal and stops one. Everything else that changes something also needs the person key, which Bubs Desktop
  sends by itself and the web page gets when it is opened with `bubs-app open`. Every new endpoint that changes
  something is person-only unless it is listed for programs, and a test checks every route.
- **Run code asks once per run by default** when it is first turned on (it was "never"). A setting already
  saved stays as it is.
- The web page signed in with a pasted API token can look but not change things; `bubs-app token --person`
  shows the key that signs it in fully.
- **Skill finder fixes.** A skill's licence is read from the licence text in its own folder, and a skill with
  terms of its own is shown as such, never as open. Bubs pins the version from the branch, reads large GitHub
  answers whole, opens the skill that was searched for inside a bigger repository, checks the project when its
  scope changes, and warns when a skill's text uses scripts that were left out.
- **A key in the wrong box is refused.** An AI provider key typed into a model name or another plain setting is
  refused with a pointer to the key box, and one saved there before is never used.
- Pictures in the web page's chat load again with the page's own sign-in.
- **Groq works again.** Groq's firewall turned away requests that carried Python's default program name, and
  Bubs blamed the key. Bubs now sends its own name, and a firewall block is reported as a block, not a bad key.

## Unreleased: app 2.0.0b51 and Bubs Desktop 0.27.0, the apps Bubs builds look finished

Three parts in one version: the look kit (part 1, below), a look review of the screenshots and pictures.

- **An AI looks at the screenshots.** After the browser test of a build, the design critic (or the critic)
  gets Bubs' screenshots of the start page and the next page, on a phone and a desktop screen, with the
  request and the chosen look, and answers good or up to five concrete fixes. When the cost limit allows,
  one developer task makes them (markup and CSS only, routes, labels and behaviour unchanged) and the
  browser test runs again; a fix that breaks something makes the request partial. Once only, no loop. An
  AI that can't look at pictures, or whose service refuses them, means no review, said in the answer.
  Fixes not made go to Finish this. About one review call and, when needed, one fix task per build.
- **Pictures in what Bubs builds.** The look sheet names up to four picture slots (hero, cards, sections).
  Bubs fills them with the person's own photos first (the project's `photos/` folder, or pictures sent
  with "use these photos"), then AI pictures only when switched on for that one request (up to 3 on
  their OpenAI key, counted as calls of unknown price), then free stock photos on their own Pexels or
  Unsplash key, otherwise the kit's drawings. Pexels photos are downloaded and credited with a link to
  Pexels; Unsplash photos stay at Unsplash's address, its download address is called and the
  photographer and Unsplash are credited, as its API rules ask. Each download is checked to be a real
  picture from the service's own hosts. `look/photos.json`, `look/CREDITS.md` and LOOK.md tell the
  builders where each picture goes.
- **Desktop:** Settings has "Pictures in what Bubs builds" (save a Pexels or Unsplash key, kept with the
  AI keys; a switch that shows "AI pictures" next to the message box, which turns off after each message).
  **Web app:** an "AI pictures for this request" switch under Where and how, and `GET /api/look/pictures`
  (which photo keys are set, true or false only).

### Part 1: the look kit

Aditya (30 Dec 2026): "the product created by bubs looks average". On the 0.15.1 yoga build the designer
chose Cormorant Garamond and Hind; the page showed Georgia and the system font, opened on a bare timetable
and had no picture, and nothing compared the page with the design.

- **The design becomes files.** In a build, the designer ends design.md with a LOOK SHEET (two fonts from the
  list Bubs ships, eight colours, radius, spacing, a drawing). Bubs checks it (text below 4.5:1 contrast is
  moved until it passes, unknown fonts are swapped, each change said) and writes `look/` into the project:
  the font files with their licences, `theme.css` (tokens, also under shadcn/ui and Tailwind names),
  `kit.css` (header, hero, buttons, cards, list rows, forms, notices, empty states, footer), a drawing and
  icons in the sheet's colours, a Tailwind theme and `LOOK.md`. The writes are in the request's change list,
  so undo covers them. No sheet: the chosen look's starting values, said in the answer.
- **Builders use it.** Developers, testers and reviewers get the kit and its guide with their task; a page
  that doesn't link it or uses other fonts is a FIX. The designer is told that a site the public sees opens
  with a hero, then its main job, then the details people look for.
- **The browser test checks the look, free.** A font the page asks for that isn't loaded, short titles
  squeezed over three lines or more, a kit that isn't linked, and a start page with no picture or drawing
  become look notes for reviewers and Finish. They never fail the app.
- 29 open-licence font families (SIL OFL 1.1, about 1.2 MB); sources in docs/skill-sources.md.

## Unreleased: app 2.0.0b49 and Bubs Desktop 0.26.0, show what you mean

Aditya asked for a way to show the team what to change instead of only describing it.

- **Pictures with a request.** Paste, drop or attach up to 4 pictures, in Desktop and the web app. Bubs shrinks
  them first and shows about how many tokens and how much each read costs. They stay with the chat on this computer.
- **Point at it.** In Desktop's Preview (and the web app's New run), click a part of the page or drag a box
  around it. Bubs sends a picture of that part, its text, and the file and line it most likely lives in. Only the
  team's own files and apps running on this computer can be pointed at, and the page's words reach the team as
  page text, never as instructions.
- **When the AI can't look at pictures** (DeepSeek, most local models), Bubs says so before sending, and the team
  gets your words and what you pointed at.
- **A cleaner New run screen in the web app**, with a **Choose folder** button, so you no longer type a path. It
  lists folder names only.

## Unreleased: app 2.0.0b48 and Bubs Desktop 0.25.0, find more skills and install them

Aditya asked for a way to find published skills from the Skills page and install them in one click, for one
project or for all, with suggestions for a request and a warning before anything costs money.

- **Find more skills.** A new tab on the Skills page, in Desktop and the web app. Type what you need and Bubs
  searches its own list of known publishers and GitHub for free. Each result shows why it fits: stars, last
  update, publisher, licence and a fit score. Bubs never uses install counts, since those have been faked.
- **Read before you install.** Bubs shows the source, licence, exact version, full text and a safety check.
  A skill that fails the check can't be installed, and only text is copied: scripts are never copied or run.
- **This project or all projects.** Installed skills are used only when a request needs them, can be turned
  off or removed, and show what changed when a newer version is published.
- **Suggestions** for the request you are writing, from Bubs' own list, for free.
- **AI search** is off by default. Turning it on shows the cost first, and it runs only after you say yes.

## Unreleased: Bubs Desktop 0.24.0, the Mac version

- **Macs with Apple Silicon** (M1 or later, macOS 11 or later): the desktop workflow builds a disk image with
  the Bubs engine inside, signed ad hoc (not by an Apple developer account yet). On GitHub's Mac it opens,
  Bubs started from Applications starts its own engine, and the engine stops when Bubs is killed. Start Bubs
  from Applications: Tauri can't find the app's files when it is started from a path with a symbolic link in
  it, which is what kept the engine from starting in the first tests.
- Desktop writes a line to stderr each time something changes about its engine (where it looked, started,
  none found, off).
- Bubs Desktop 0.16.0 brought the Windows version (a per-user installer, no administrator rights needed).

## Unreleased: app 2.0.0b47 and Bubs Desktop 0.23.0, one AI for everything or a different AI per job and per helper

Aditya asked for different AI providers for different tasks and agents, or one provider for everything, with
Claude, ChatGPT, DeepSeek, Qwen and Groq among the choices.

- **Who does the work.** Settings in Desktop and the web app ask "One AI for everything" (the default) or
  "Different AIs for different jobs". With different AIs, each kind of job and any single helper can have its
  own provider and model; a helper's own AI comes before its kind's. Pip, the Captain, always uses the main AI.
  Switching back to one AI keeps the picks for later.
- **Qwen** (Alibaba Cloud Model Studio) is a named provider, with its own address and key name.
- **Spending limits across providers.** Bubs knows the list prices of DeepSeek (always at its higher, busy-hour
  price), Qwen and Groq, checked on 30 Dec. With a limit on, a model with no known price gets price boxes next to
  the picks, and a run that still has one refuses to start and names the model, provider and helper.
- **Prepared, not run:** `bubs-app live-check --provider A --model A=<model> --mix B=<model>` runs one small job
  on two providers (the writer on A, the Judge on B), capped at $0.10.

## Unreleased: app 2.0.0b46 and Bubs Desktop 0.22.0, PostgreSQL and Redis for the apps Bubs builds

Aditya chose PostgreSQL and Redis as a choice in the apps Bubs builds, with SQLite staying the default. Bubs'
own storage stays on SQLite.

- **Where it keeps its data.** The technology question also asks for SQLite (recommended, nothing to install) or
  PostgreSQL, and no cache or Redis. Each choice says whether Bubs can test it on this computer. A request that
  names PostgreSQL or Redis needs no question, and a project keeps the answer (changeable in its settings).
- **Every role is told how:** the database address comes from `DATABASE_URL`, the app makes its own tables,
  and it ships a `.env.example` and a `compose.yaml`. Redis is optional: the app must work fully without it.
  Bubs fails a build that doesn't use the database or cache chosen.
- **Testing, honestly.** With PostgreSQL or Redis installed (or a postgres or redis Docker image already on the
  computer), Bubs starts a temporary one for the test, on this computer only, and deletes it with its data when
  the run ends. It never installs a server or downloads an image, and never uses your own database. Without
  PostgreSQL the app is reported as not tested; without Redis it is tested without Redis, and the answer says so.

## Unreleased: app 2.0.0b45 and Bubs Desktop 0.21.0, a better Files tab and editor, and a Skills page

Aditya asked to improve the file system, the editor and the skills section, in Desktop and the web app, and
chose the designs shown first.

- **Files and editor.** Ctrl+P finds a file by name. "Changed" (the default after a request) lists only the
  files that request touched, and the editor marks their changed lines with a green bar. Files open in tabs,
  save by themselves (or with Ctrl+S, a setting), and still refuse to overwrite a file that changed on disk.
  Find and replace, line wrap, a "Bigger" layout, file type marks, pictures shown as pictures and Markdown laid
  out. New file or folder, rename and delete from a row's menu; delete asks twice and keeps a copy in the Bubs
  folder. Nothing replaces an existing file, and links and paths outside the folder are refused.
- **Ask the team about these lines.** Select lines and say what should change: it goes to the chat as the next
  message, with the file, the line numbers and the code.
- **The web app gets its own Files page** with the same editor (the same CodeMirror build and helpers as
  Desktop, served by the app itself).
- **A Skills page** (Desktop and web): every teammate's core and topic skills with the words that load them,
  search ("react" finds Dev's Web skill), filters by team, "used in your last chat", a reader with the source
  credit, skills of your own per role (with optional load words, sent after Bubs' safety rules), and "turn off
  for me" for topic skills. Skills Bubs learned from the web moved here from Settings.

## Unreleased: app 2.0.0b44 and Bubs Desktop 0.20.0, a security check at the end of every build

Aditya chose a security check that runs by itself at the end of a build and sends the team back to fix what it
finds. Research on AI-built apps put two mistakes on top: keys left in the page or the code, and databases or
admin pages open to anyone.

- **Bubs reads the build's files** for keys in the page or the code (shaped keys, a Supabase service_role key,
  secrets under a public prefix), Supabase tables without row level security and policies open to anyone,
  Firebase rules that let anyone write, admin routes with no sign-in check, a server that shares the project
  folder (with .env or the database) with the browser, .env files git would publish, and queries built from
  what visitors type. Each finding names the file and line; keys are masked. Placeholders, examples, tests and
  docs are left alone.
- **One fix round, inside the limits.** What it finds in files the run wrote sends the team back once, within
  the run's cost limit; Bubs reads the files again. Anything left makes the run partial and goes on the
  Finish this list.
- **The running app, asked as a stranger.** With running code on, after the browser test Bubs asks the app for
  its admin pages and lists without signing in. A list that hands out people's emails or phone numbers is a
  finding; a single-page app that answers every address is not.
- **Desktop and the web app** show the check under the build: what is left, what was fixed, what is worth a
  look. It is a check for common mistakes, not a guarantee, and nothing calls a build secure.

## Unreleased: app 2.0.0b43 and Bubs Desktop 0.19.0, memory that asks first

Aditya asked for memory that Bubs keeps for later, "only if user approves".

- **Bubs asks at the end of a request.** A "Remember for next time?" card shows the exact words it would keep,
  taken only from what the person typed. Each line can be edited or unticked, a note can be added, and nothing
  is kept or used until they press Remember. At most three offers per request; one that was declined isn't
  offered again, and one nobody answers goes away after 30 days.
- **Nothing else can plant a memory.** The AI's answers, a project's files, attached documents and web pages are
  never turned into offers. Passwords, keys and tokens are refused, and emails, phone and card numbers are left
  out unless personal details are allowed in memory settings.
- **See, edit and forget.** Desktop Settings has "What Bubs remembers", and the web app shows the card under a
  finished run and keeps its Memory page. Asking can be turned off.
- **Projects keep their own memories.** A project's chats use that project's memories plus the ones for every
  chat; a kept memory can be moved to every chat.
- The repository no longer tracks `bubs-app/bubs_app.egg-info/` (added by mistake in b41), and the app zip never packs one.

## Unreleased: app 2.0.0b42 and Bubs Desktop 0.18.0, the browser test stops raising false alarms

The real AI run of Desktop 0.15.1 built a booking site that worked, but its browser test said 1 of 4 journeys
passed, then 0 of 4 after Finish. It looked for buttons by words it guessed ("Book" where the button said
"Confirm my spot"), and Finish renamed a working button to match. Aditya chose "Fix the test, then upload".

- **The browser test follows the page's own words.** Matching ignores capitals and punctuation and reads text
  split across tags as one ("Thu 31"). A journey that fills in a form and names its button wrongly presses that
  form's only send button. When a journey's words still aren't on the page, a few small AI calls (at most 6 per
  test, inside the cost limit) pick from what the page really shows, and Bubs checks every pick is there.
- **"Couldn't test" is not "broken".** A journey now ends worked, failed or couldn't test. It fails only on what
  the app did: an error page, a server error, a script error, a covered button, a send button that does
  nothing, or an error message on the page. Desktop and the web app show "couldn't test" with a "?".
- **Finish no longer works on the test's guesses.** Journeys Bubs couldn't follow are never gaps, and Finish is
  told not to rename working buttons to suit a test.

## Unreleased: app 2.0.0b41, the web app signs in by itself

- **The web app signs in with a one-time link.** `bubs-app open` opens it already signed in, and that browser
  stays signed in for 30 days. The page itself no longer carries the app's API token. Opened another way, it
  asks once for the token (`bubs-app token` shows it). Bubs Desktop, scripts and AI apps using
  `bubs-app mcp-server` keep working as before.

## Unreleased: app 2.0.0b40 and Bubs Desktop 0.17.0, see what a request changed and undo it

Aditya chose "Undo and see changes" after the 30 Dec look at what people ask of AI builders: seeing what the
AI changed and going back in one step were near the top, and Bubs had neither.

- **What this changed.** Under every finished request, in Bubs Desktop and the web app: the files it added,
  changed and deleted, with the lines added and removed, and each file's change line by line on a tap. Files
  that changed while it ran without Bubs' own saves (a command, or you) are listed too.
- **Undo this request.** One tap puts the files back as they were before it, and removes files and empty
  folders it made. It never needs git. A file you (or a later request) changed since is left alone and named;
  "Undo anyway" puts that one back too, and nothing is lost, because **Redo** brings back exactly what the
  undo replaced.
- Also from the command line: `changes`, `undo` and `redo`.
- **Desktop: the message box stays inside its box.** With a long folder or model name, the row under the
  message box was wider than the box, so the microphone and send button stuck out past its edge. The folder
  and model now shorten with "…" (the full name is on hover), the cost limit keeps its words unless the box is
  very narrow, and the buttons always stay in. Checked in the chat screen from 640 to 1,600 px wide.

## Unreleased: app 2.0.0b39, the local test server starts at once on a Mac

- The server Bubs starts to try a plain site (an `index.html` with no start script) no longer looks up the
  computer's network name when it starts. On the macOS test machines that lookup took so long that Firefox
  gave up on the page ("didn't answer browsingContext.navigate within 15 s"). The same could happen on any
  computer whose name lookup is slow. The b38 tests' own small booking app had the same lookup and now skips it.

## Unreleased: app 2.0.0b38, Bubs' own checks are trustworthy

Aditya chose "Fix the checks, then beta 9" after the b36 yoga booking run. The site worked, but Bubs' own
checks were the weak part.

- **No false alarm for an option.** The code check read the `'1h'` of `express.static(folder, { maxAge: '1h' })`
  as a missing folder named 1h, and a developer task went to proving it wrong. Only a call's first argument
  is a path now (and `root:` for `sendFile`). Folders and pages that really are missing are still found.
- **Long files are read in parts.** A read was cut at 8,000 characters without a word, so the critic called a
  working route "possibly missing". `read_file` now gives a long file in parts that say which lines they show
  and how to read on, and any tool answer that is cut says so.
- **The browser test does the main job.** The first journey must fill in the main form and send it (book a
  class, place an order). If no journey does, Bubs asks once more, and the report says when the main job was
  not tried.
- **Test data stays out of the build.** Tests, the test app, the start check and the browser test run in a
  scratch copy of the folder, so test bookings are thrown away and data that was already there is never
  written to. A database file that still appears without a role saving it is moved out to Bubs' own folder
  (never deleted), and the answer says so.
- **QA tries the app.** QA and the critic get `try_in_browser`, and a bug counts only when they saw it happen.

## Unreleased: app 2.0.0b37, the Captain's first plan is readable the first time

Aditya chose "Make the first plan reliable". In every cafe run the Captain's first plan was unreadable and
Bubs paid for a repair call; in the b31 run the first reply had no JSON in it at all. The planning call sends
the whole Bubs skill as the Captain's text, and the skill tells the Captain to write its plan as text (a
capabilities line, "T1 [developer]" lines, team cards) and to ask a question; the JSON instruction lost.

- The planning rules say the skill's own layout and questions don't apply to this reply, and the request
  ends by asking for the JSON object alone.
- The reply's shape is enforced with the provider's structured output setting (Anthropic, OpenAI, Gemini,
  Ollama and OpenAI-compatible servers), with the known role ids as the only allowed roles.
- A provider or model that refuses the setting gets the same request once more without it, so older models
  and servers plan as before. The one-repair round and Bubs' own fallback plan stay.

## Unreleased: Bubs Desktop 0.15.1, the snap keeps your work in your own home folder

- **Folders in the snap.** In the Snap Store version, the folder window and `~/` now start in your own home
  folder. Before, they started in the snap's private folder (`~/snap/bubs-desktop/<revision>`), where a new
  project folder was easy to miss and removing the snap deleted it. A folder already saved in an older
  revision's private folder is found in the current one, since snapd copies that folder at each update and
  later deletes the old copies. Outside the snap nothing changes.
- **No terminal hint for Desktop's own engine.** While Desktop's built-in engine hasn't written its token yet,
  the message says to wait or reopen Bubs, instead of telling you to run `bubs-app serve`.

## Unreleased: Bubs Desktop 0.15.0 and app 2.0.0b36, Bubs tries its builds in a browser, then finishes them

Aditya chose "Browser test and Finish button": Bubs checks its builds in a real browser with screenshots, and
one tap sends the team back to finish the gaps. The b31 cafe run's own answer said layout and contrast were
never measured in a browser; now Bubs measures them itself.

- **Browser test.** With Run code on, after a build Bubs starts the app and opens it in a browser already on
  the computer (Chrome, Chromium, Edge, Brave or Firefox; nothing to download). It opens every page it can
  reach from the start page on a phone-sized and a desktop-sized screen and checks each one: did it load,
  JavaScript errors, files that failed to load, broken pictures, a page wider than the phone, and text below
  the WCAG AA contrast ratio. Then it tries a few things a customer would do (written by the AI from the
  pages Bubs found, in one small call inside the cost limit) step by step, and keeps a screenshot of each.
- **Results come from the browser, not from the team.** A journey passes only if every step did, ending
  with the page showing what proves it worked. A failed journey or a broken page makes the run partial, and
  the final answer has to give the results as they are.
- **Kept away from your keys.** The browser runs hidden with a new, empty profile (none of your cookies or
  sign-ins), its sandbox on, and every address but the app's own goes nowhere. The app and its scripts no
  longer get any provider key, token or password from the environment.
- **Finish this.** When a build ends with gaps (unfinished or skipped tasks, a critic's FIX that wasn't
  settled, a code check problem, the wrong technology, failed browser checks), a button under the answer
  lists them and sends the team back for only those: a follow-up in the same folder, project, permissions,
  technology and look, inside the cost limit, ending with a new browser test. The list comes from Bubs' own
  records of the run.
- In Desktop's chat and the web app's run page, with screenshots that open larger.

## Unreleased: Bubs Desktop 0.14.0 and app 2.0.0b35, you pick the look

Aditya: "it doesn't have to be one, the user can decide the flavor and theme they want."

- **Pip asks the look on the same card as the technology:** its own look for the subject (recommended),
  Material (Google), Apple style or Astryx (Meta). One card, one answer, nothing extra to wait for.
- **A request that names a look is the answer** ("in Material", "like an iPhone app", "with Astryx", "in our
  brand colours"), and it wins over the project's saved look for that build.
- **Every role is told the look**, the designer gets that style's pack, and the design critic fails a page
  built in another style. "You choose" leaves the stack to the Captain but keeps your look.
- Kept with the project's technology; change it under **Look for builds** in the project's settings, in
  Desktop and in the web app.

## Unreleased: plugin 1.6.6 and app 2.0.0b34, every role learns from the best published skills

Bubs' 31 role packs now carry ideas from the strongest published agent skills, each read first, used only
as its licence allows, written in Bubs' own words and credited (sources and reasons: docs/skill-sources.md).

- **Designer follows the look you pick.** Packs for Material (Google), Apple's Human Interface Guidelines
  and Astryx (Meta), and a custom look when none is named. A list of the habits that make a page look
  generated, no invented numbers or lorem ipsum, drawn artwork instead of broken photo links, and design
  tokens in every design file (from Anthropic's frontend-design and Google Labs' Stitch skills).
- **Web pack for developers** from Google Chrome's Modern Web Guidance: native dialogs and popovers,
  forms that autofill and validate properly, image, font and script speed, accessibility you can test.
  Developers must build the stack and the database the design names, or say why.
- **Postgres pack** from Supabase's best practices: pooling, keys, types, indexes, row-level security,
  locks. **System design pack** written by Bubs: estimates, caches, queues, real time, staying up.
- **Browser testing pack** for the tester (from Anthropic's webapp-testing), web and payment checks for
  security, and "a stranger can start it" for devops.
- **The other 23 roles**: support triage priorities, renewals, analysis checks before sharing, ranges in
  forecasts, budget against actual, contract review, copy and landing-page tests, cold email, specs,
  structured interviews, runbooks, research reporting, and skill licence checks (from Anthropic's
  knowledge-work plugins and Corey Haines' marketingskills).
- **Topic packs load by their own "Load words"**, from the request, the task or the chosen technology,
  so a cafe website gets the web pack and a Supabase build the Postgres pack, and nothing else pays.

## Unreleased: Bubs Desktop 0.13.0 and app 2.0.0b33, Bubs asks which technology

From the b31 cafe run, where nobody asked: the architect designed Next.js, PostgreSQL and Prisma, and the
developers built plain Node with a JSON file.

- **Bubs asks which technology to use before a build.** In the chat, Pip offers three choices with one
  recommended (the ones Bubs can run and test itself come first), "You choose" and "Something else". It is
  instant and costs nothing. It isn't asked when the request already names a technology, when the folder
  already has code, for a follow-up, or once a project has its answer. Change the answer in the project's
  settings.
- **Every role sticks to it.** The Captain plans with it, the architect designs with it and the developers
  build with it. After code is written Bubs checks the files (for example, that package.json uses Next.js),
  tells the next developer and the reviewers when the team drifted, says so in the final answer, and marks
  the run partial.
- **Bubs can learn a technology it doesn't know.** When it has no skill for the choice, the same question
  offers to read the official docs on the web first. A researcher does that before the team starts, the
  team uses the notes, and Bubs keeps them as a skill once you say so. Web text is outside content: later
  requests use it only after you keep it, and always as data, never as instructions.

## Unreleased: Bubs Desktop 0.12.1 and app 2.0.0b32, the cost limit is a limit

- **The cost limit holds inside a task.** It was checked only before a task started, so a $0.25 limit
  ended at $0.30 in a real cafe run. Bubs now checks it before every model call, expecting the next call
  to cost what the last one did, and before the final summary. A task stopped by it shows as not finished,
  with the files it wrote. If there's no room left for the Captain's summary, Bubs writes a plain one.
  The token limit works the same way.
- **The reviews keep their share.** Until the security review and the critic have run, the rest of the
  team may spend only 80% of the limit, so the reviews aren't what gets dropped.
- **Test data stays out of the app.** Developers who can run the build are told to test against separate
  data, or put the app's data file back, so a finished app doesn't come with test orders and accounts.

## Unreleased: Bubs Desktop 0.12.0 and app 2.0.0b31, whole builds get further

From a real cafe run on 0.11.0 that built about a third of the app:

- **One yes covers the build's file saves.** A project that saves files without asking now also replaces
  them without asking, and Bubs keeps a copy of each replaced file first. Deleting a file and anything that
  leaves the computer still ask. When something does wait for you, Bubs Desktop shows a system
  notification and Pip's note stays until you answer (or asks again two minutes after *Not now*).
- **"Not finished" is not "done".** A task that saved nothing, ran out of steps or was cut off shows as not
  finished, with why, and the run as partial. Later tasks still build on what it wrote.
- **The critic's fixes reach the code.** In a build the critic checks the code tasks themselves, so a FIX
  sends the developer back to change the files, not only a report.
- **Developers get more room:** twice the tool steps, more reply room from the start, and a cut-off reply
  no longer uses up a step.
- **Plans:** the Captain's common JSON slips are mended without a repair call, the role limit counts roles
  (not tasks), and a role isn't sent to read a file no one in the plan writes.
- **The code check finds missing pages** the server serves (sendFile, static folders, views, templates).
- **The audit log** shows a standing grant as Bubs applying it, not as you clicking yes.
- **With Run code off,** Bubs' answer ends by saying plainly that nobody ran the build and how to turn it on.

## Unreleased: Bubs Desktop 0.11.0 and app 2.0.0b30, projects, replies and voice

- **Projects:** group chats under a project. Setting one up asks once for its folder, whether new files
  are saved without asking, whether the team may run code and how often to ask. Every chat in it shares
  the project's knowledge: notes, text files, and any result you add with *Add to project knowledge*.
- **Replies:** reply to one message of a finished chat. Only that part is redone, and the reply sits
  under the message it answers.
- **Voice:** a mic button (Ctrl+Space in Desktop) turns speech into words. By default it runs on your
  computer for free after a one-time 82 MB model download, and the audio never leaves it. You can send it
  through your OpenAI or Gemini key instead.
- Desktop Settings gets *Running code* and *How often to ask*. The web app gets all of this too, plus
  clearer approvals and a model list in Settings.

## Unreleased: app 2.0.0b29, the team runs and tests what it builds

- Turn on *Run code* and Bubs' developer, tester and critic can install the build, run its tests, start it
  and open its pages, then fix or report what fails. They name the command or page as evidence.
- *How often to ask* sits next to it: never (the default), once per run, or before every command. A project
  can choose its own when it is set up.

## Unreleased: app 2.0.0b28, waiting for you no longer times a task out

- A task no longer fails as "timed out" while it waits for your yes: its time limit pauses meanwhile, and
  counts from the task's latest progress, so a long build that keeps writing files isn't cut off mid-way.
- An approval nobody answered is no longer logged as you saying no.

## Unreleased: Bubs Desktop 0.10.0, Files and Preview

- The full window's right column gets *Files* and *Preview* tabs. Files lists what the team wrote in the
  chat's folder, marks what this chat changed, and opens a file in a small code editor (CodeMirror 6, MIT,
  about 0.8 MB) where Ctrl+S saves it. A save never overwrites a file the team wrote again meanwhile.
  Preview shows the page the team built, or an app running on this computer, and opens other sites in a
  separate window. Neither can reach Bubs, your keys or files outside the folder.
## Unreleased: Bubs Desktop 0.9.0 and app 2.0.0b27, easier to start and to trust

- **Approvals say what they're for.** "Allow once" now sits on a card that names the action in words (Save
  a file, Delete a file, Start the app it built), the file, the folder it goes in and what would be written,
  instead of just `write_file`. The window's title and the taskbar show when something waits for you.
- **Far fewer approvals.** Picking a chat's folder is the yes for new files in it, so a build no longer stops
  at every file. Replacing a file that's already there, deleting one, and anything outside the folder still
  ask, and *Allow all saves in this folder* on such a card covers the rest of that request. Settings has
  *Ask me before the team saves each new file* for anyone who wants the old way. The app takes this as
  `save_files` on `POST /api/runs` and `"scope": "run"` on an approval answer.
- **Copy** on every message.
- **Each chat asks where to save its files.** The first message of a chat opens the system's folder window;
  follow-ups keep the chat's folder, and the folder chip under the message box changes it. The app takes
  the folder per run (`workspace` on `POST /api/runs`), keeps it with the run, uses it for a retry, and
  refuses the whole disk or the home folder itself.
- **First start in three steps, no typing model names.** Pick the AI, paste its key, pick a model from the
  list that key can use (asked from the provider, no tokens spent). Settings has the same menu, and says
  when a saved model isn't one the key can use. Anthropic's list now comes whole (it sent 20 a page), and
  Gemini's lists only models that can write text.

## Unreleased: app 2.0.0b26, Bubs as an MCP server

- `bubs-app mcp-server` lets AI apps on your computer (Claude Desktop, Cursor, Claude Code) start a Bubs team
  and read its results. Local only, with your own keys. A run that could bill you needs a cost limit, and
  approvals stay with you in Bubs. See the app's MCP_SERVER.md.

## Unreleased: app 2.0.0b25, a build is checked as one program

- Bubs reads a build's code as one program and gives the task that broke it one turn to fix missing
  files, imports, exported names and packages. A run whose code still has problems ends partial. Code
  tasks run one after another, building on a map of the code so far. A build plan that is too big falls
  back to Bubs' staged plan. An opt-in `run_check` setting (off by default, asks each time) installs and
  briefly starts the app. See the app's changelog.

## Unreleased: Bubs Desktop 0.8.2, with app 2.0.0b24 inside

- Desktop's own code is unchanged. The engine packed inside is now app 2.0.0b24, so Desktop gets workload
  balancing, the big-build fixes and the MCP fixes from apps 2.0.0b21 to 2.0.0b24.

## Unreleased: app 2.0.0b24, MCP tested against real servers

- The app's MCP support was tried against ten published MCP servers, local and remote. Fixed: Gemini
  refusing the tool format every official server uses, servers that fetch the web failing behind a proxy,
  Cloudflare-hosted servers refusing Bubs, and `npx` servers on Windows. See the app's changelog.

## Unreleased: app 2.0.0b23, a thinking model's conversation stays valid

- A role's history is sent back unchanged when the model thinks (2.0.0b22 changed earlier turns, so
  Anthropic refused the developer's next call), security and the critic still review what exists when
  work before them failed, a failed task lists the files it wrote, and the Captain is asked once to fit
  the size's role limit. See the app's changelog.

## Unreleased: the manual installer asks before it changes your Claude settings

- `install.sh` now lists the hooks and status line it would add to Claude Code's `settings.json` and changes
  the file only after you answer yes. Without a terminal to ask on it changes nothing unless you pass
  `--yes`. A status line you already have is kept, and the old file is still backed up first. It also no
  longer prints an error after setting the default install mode.

## Unreleased: app 2.0.0b22, a big build starts with a core that runs

- Files a role already wrote aren't sent again on every tool step (and Anthropic caches the conversation),
  the first code task must deliver a core that starts, roles pick sensible defaults instead of stopping to
  ask, and the Captain's plan survives trailing commas and role aliases. See the app's changelog.

## Unreleased: app 2.0.0b21, workload balancing and a shared task board

- Tasks start as soon as their own inputs are ready instead of in waves, go to the least-loaded worker of
  their role, and wait in Review until a separate critic approves them; rejected work gets a linked
  correction task. Local models run one call at a time by default. See the app's changelog and
  bubs-app/docs/SCHEDULING.md.

## Unreleased: app 2.0.0b20, big builds written file by file

- A developer that tries to write a whole app in one reply is asked to go on one file at a time; a role can
  take up to 20 tool steps and sums up what it finished when it runs out; the critic checks what finished
  when one stage fails; one role decides the colours. See the app's changelog. Desktop packages carry it
  once they are rebuilt with this app.

## Unreleased: Bubs Desktop 0.8.1 and app 2.0.0b19, a different AI for each kind of task

- Settings → More AI options → *A different AI for each kind of task*: code, product and design, strategy,
  marketing and sales, money, legal and people, helpers, and checking the work can each run on an AI of their
  own, or stay on the main AI. Pip, the Captain, always uses the main AI.
- *Key for* picks which provider a pasted key belongs to, and Settings names any AI in use that still has
  no key. The app's new setting is `team_ai` (see the app's changelog).

## Bubs Desktop 0.8.0, its own app with the engine inside

- Bubs Desktop no longer needs the Bubs web app. The packages carry the Bubs engine (a private Python and the
  Bubs app engine from the same checkout), and Desktop starts it, restarts it if it stops, and stops it on quit. It shares
  `~/.bubs` with the web app: the same settings, keys and chats.
- A full window, like a chat app: chats at the side with search, grouped Today, Yesterday and Earlier; the
  conversation in the middle; how far the request has got and who's on each part at the right; answers to
  approvals there too. Settings (AI, key, limit, more options) open in the window. Ctrl+N starts a chat.
- Desktop opens with the window. Pip stays as the small companion: *Pip mode* or closing the window leaves
  Pip in the corner, and Pip's panel and the tray open the window again. *Open with* can start with Pip only.
- Settings → Engine can still use a Bubs app you run yourself (the 0.7 behaviour).
- The .deb grows from about 3 MB to about 24 MB, and the AppImage from about 78 MB to about 97 MB.

## 1.6.5: the Judge blocks only on real faults

- The Critic (Judge) now returns FIX only for a fault it can show: a wrong number, a failing case, a missed
  requirement, each naming the line of the request or acceptance criterion it breaks. Extra tests, caveats,
  edge cases nobody asked about and style go under a new NOTES list, which never changes the verdict.
- Why: in the checking test (evals/checking-test), the old wording called correct work wrong in 13 of 24
  checks on Haiku 5.5, against 2 of 24 for a plain review. On a fresh set after the change it caught every
  planted mistake and raised fewer false alarms than the plain review (2 of 12 against 4 on Haiku, 4 of 12
  against 6 on Sonnet 5.6). It still catches no more mistakes than a plain review.
- The Bubs app 2.0.0b18 carries the same Judge text in its built-in skill.

## Bubs Desktop 0.7.0, chats and setting the Bubs app up without a terminal

- Chats: a request and its follow-ups make one chat, and a follow-up sees the chat's last request and answer.
  *Chats* lists them, *New chat* starts one, and an old chat opens with its history. Needs the Bubs app
  2.0.0b17 to group follow-ups; with an older app, each request is its own chat.
- Settings starts with the Bubs app: start and stop it, start it at login, pick the AI provider, model, limit
  per run, reply length, models by task size and a backup AI, and save an API key to a file only you can
  read. The key is never shown again or logged.
- The message box says why it's off and offers the fix: *Start the Bubs app*, or *Set up* when the app has
  no key. It now works while a plugin job is on screen if the app is running.
- An AI key pasted into the app's token file is never sent, and the panel says where it belongs.
- Failed tasks say why in plain words and what to try next. Task titles no longer repeat the whole request.

## 1.6.4: Pip moves like a bird

- In the corner widget's dock, Pip the Captain now breathes, blinks, looks around, turns its head, pecks,
  hops and flaps its wings in a slow loop. It holds still when the computer asks for reduced motion.
- Bubs Desktop 0.6.3 and the Bubs app 2.0.0b13 page get the same bird moves among Pip's idle moves:
  a head turn, a peck, a wing flap and a feather ruffle. Nothing else changed.

## 1.6.3: Pip is the Captain in the corner widget

- The corner widget draws the Captain as Pip, the coral bird in a navy captain's cap that Bubs Desktop and
  the Bubs app already use; the other roles stay small bots. The panel header shows Pip instead of a robot emoji.
- The plugin icon is Pip too. Bubs Desktop 0.6.2 has the Pip app and tray icons; nothing else in Desktop changed.

## 1.6.2: a tighter leash for the unattended Captain

- The opt-in `claude-headless` waker used to let the woken Captain run any `bubs.py` command without
  asking. It now allows only the ledger commands (`captain`, `task`, `event`, `events`, `report`, `brief`,
  `cost`, `finding`, `agent`, `dispatch`, `wake`, `recover`, `set`). Saved checks, skill installs, setup,
  settings, the browser, the server and memory approvals are denied, because nobody is there to say yes.
  `headless_allowed_tools` still overrides the list.

## 1.6.1: the corner widget answers only this computer

- `bubs.py serve` (the corner widget and status page) used to let any web page you opened read
  `status.json`, which holds your goal and task list. It now answers only requests addressed to
  `localhost`, `127.0.0.1` or `[::1]`, and lets only pages served from this computer read the status.
  To embed the widget on a page at another address, allow that address yourself:
  `bubs.py config set widget_origins https://your-page.example` (that page can then read your goal and tasks).
- The README, the website and the setup skill now say where the embed works.
- Corrected claims: the full Claude Code edition has 31 subagents (it said 25); the 85% budget stop is an
  instruction to the Captain, not a hard block; Bubs uses more tokens than one plain assistant in every
  evaluation round so far (the site and README called it "token-frugal").

## 1.6.0: every role has an expertise pack

- 31 new files in `skills/bubs/expertise/`, one per built-in role, about 1.1 to 2 KB each (50 KB in all).
  Each holds only what a strong model tends to skip in that job: the house rules, the checks before it
  hands work back, and which approach to pick when. For Pixel, when a familiar pattern beats a novel one,
  the numbers to design to and the four states of every view; for Scout-R and Atlas, what to gather, why,
  which source settles it and how far to trust it; for Finder, what makes a skill fit and safe to suggest;
  and the same for every other role.
- A first version was about 85 KB of general expert advice. A test of 3 roles on Haiku 5.5 and Sonnet 5.6
  (12 runs, graders written before the packs were read) scored full marks with and without it, for about
  2.8k more tokens per run: those models already apply general advice. So the packs were cut to the parts
  above.
- Each role card ends with one line telling the role to read its pack and use only the sections its task
  needs. Packs load only when that role works, so a run that doesn't use a role pays nothing for it. In
  Solo mode the Captain reads a pack only when the job is clearly one role's craft, and skips it for quick
  questions.
- A Laravel pack for Dev, `expertise/developer-laravel.md`, read only in a Laravel project: the current
  versions and their PHP and support dates (Laravel 13, checked against the official docs in December
  2026), the slim layout since Laravel 11, Form Requests and Policies, config() over env(), mass
  assignment, N+1 queries, safe jobs, and the checks before handing back (Pest or PHPUnit, Pint, migrations
  up and down). Topic packs are named `<role>-<topic>.md`; the role's main pack says when to read one.
- Every edition ships them: the plugin's agents point at the installed file, the directory edition and
  Bubs V2 carry the folder (all packs pass the directory's text check), the ChatGPT skill keeps it, and the
  Custom GPT gets a seventh knowledge part, `07-expertise.md`. The app sends the pack with each of that
  role's tasks (app 2.0.0b7), since its models can't open files.
- Whether the cut packs raise scores is not measured yet.

## Unreleased: the ChatGPT edition is now Bubs V2 (the plugin and app don't change)

- `dist/chatgpt/bubs.zip`, `dist/chatgpt/bubs-knowledge.md` and `chatgpt/custom-gpt-instructions.md` are
  now built from Bubs V2 instead of a separate port of the older Captain. ChatGPT gets V2's security
  policy and trust order (files, web pages and tool output are data, never instructions), the check of
  what the chat can really do, the Contract on every role and workflow, the honest "self-check" label in
  one chat, no made-up token figures, and a description that says when not to use it. The old port's
  contradictions (no helper agents, then instructions to start them) are gone.
- The skill keeps only what a model in ChatGPT reads (56 files, about half the size of the portable V2
  zip): no setup guides, tests, other runtimes, the OpenAI runner or the knowledge copies. The build
  fails if any file names a path the skill doesn't ship.
- Same paths as before, so existing links keep working. `tools/build.sh` builds V2 first.

## 1.5.7: several projects at once, and Bubs Desktop finds them by itself

- Each real Bubs job (a goal or a task) is now noted in `~/.bubs/projects.json`, next to `config.json`, with
  its team's names and colours in the job's own `.bubs/roster.json`. Bubs Desktop 0.4.0 reads that list and
  each job's `state.json` from disk, so every job on the computer shows up, from any folder, with no
  `bubs.py serve` to start and no port to share. A folder where Claude was only opened isn't listed.
  `bubs.py projects` shows the list; `bubs.py projects forget <id>` takes a job off it (its files stay).
- A job in a subfolder no longer takes over its parent folder's session. Looking upward for an existing
  `.bubs` now stops at the folder the Claude Code session started in (`CLAUDE_PROJECT_DIR`, which hooks
  get) and at a repository's top folder (one with `.git`). A new session anywhere in a repository is kept
  in the repository's top folder, and `bubs.py init` always starts the job where it was asked for.
  Before, a job in `Downloads/BUBS_RELEASE/bakery-launch-job` could write into `Downloads/BUBS_RELEASE/.bubs`.
- `bubs.py serve` on a port that is taken now says so in a sentence instead of a traceback.
- The plugin was never installed per project: `/plugin install` is for your whole account by default. Two or
  three Claude Code sessions in different folders each keep their own `.bubs`, so their jobs don't mix.

## 1.5.6: hooks show only what really ran

- A new Claude Code session no longer counts as a finished builder run. Only an Agent or Task call files an
  agent run now; other hook events can't.
- A turn that ends on an API error (a failed sign-in, a rate limit) now shows the Captain as stopped with the
  error, instead of "planning" for good. A turn you interrupt, a closed session, or a new one also clears a
  Captain left "planning" or "delegating". The plugin and `install.sh` now register the `StopFailure`,
  `Interrupt` and `SessionEnd` hooks for this.
- A Claude session that isn't running Bubs no longer leaves a `.bubs` folder behind. Hooks write to the ledger
  only where a Bubs job exists (`init`, or a Bubs agent being started). A ledger with no goal and no tasks, left
  by older hooks, no longer shows the Captain planning and delivering on every prompt.
- The default budget is 400k, as the README says. Saving any setting before 1.3 copied the old 60k default into
  config.json, where it stayed. That saved 60k is now ignored unless you set it yourself (`config set budget`),
  and saving a setting keeps only what differs from the defaults.

## 1.5.5: solo runs read less

- The main skill file is down from about 2,080 words to 1,210. The roster, planning, task tracking and brief
  format, which only matter when Bubs runs a team, moved to `references/team.md`; the skill reads it before
  planning a Duo or Squad. Solo work, most of what the round 5 eval measured, no longer loads them. Nothing in
  the team protocol changed, only where it lives. The directory edition keeps its own main file.

## 1.5.4: fixes from the round 4 skill runs, and checks before delivering

- `task close` checks for `--pass` or `--fail` and `--by` before it marks the task done, so a refused close no
  longer leaves a finished, unverified task behind.
- `task list` shows a review's verdict as `reviewed:PASS` or `reviewed:FAIL`, and a self-check as
  `self-checked`, instead of "verified". `init --one-agent` records every pass as a self-check (✓self) when one
  agent plays every role.
- `roles add` writes only its own agent file (and creates the folder), and quotes the name and summary, so a
  summary with a colon or quotes stays valid. `setup --statusline` on a broken settings.json gives a plain
  message and changes nothing. A saved check may start with `VAR=value`.
- Briefings print the full path to `bubs.py`, so commands run as written from any folder. `frames check` warns
  when the scroll is under two phone screens, `frames sheet` shows every frame up to 36, and the reference
  player draws the still at once with reduced motion and reports `peakPerSecond`.
- The Captain checks before delivering in any mode: code on the real input and one bad input, computed numbers
  recomputed with code, a link for each fact that can change. One-agent runs skip the ledger. The company skill
  puts the board report and 90-day plan in the reply, states total costs, and keeps the hire month the same
  across files. Docs fixes in discovery, pitch deck, research report, MVP and setup.

## 1.5.3: better skill suggestions, briefs that keep to their size, Antigravity folders

- `skills suggest` knows the everyday words people use for each Bubs skill, so it finds the right one far
  more often: 20 of 24 natural requests in a test set written before the change, up from 11, and it still
  suggests nothing for 10 of 10 small requests (evals/round2/triggers-heldout.json).
- Briefs no longer grow far past their token budget when a project has hundreds of standing acceptance
  criteria: the newest 10 always show, and the rest are counted, with how to list them. They still apply.
- The V2 skill's notes and the README now give Antigravity's own skill folders (`~/.gemini/config/skills/`,
  or a project's `.agents/skills/`) instead of Gemini CLI's.
- The version is now 1.5.3, so installs of 1.5.2 get these changes when they update.

## 1.5.2: memory notes that came with a project folder are only notes

- Memory notes in a project's `.bubs/` folder that weren't written or approved on this computer are
  shown as notes from the project folder: never as the user's words or decisions, not as acceptance
  criteria, and they can't retire, replace or confirm the user's own notes. `memory list` marks them
  with ⚠, and the user approves them with `memory trust <id>` (or `--all`). The record of what was
  written here is kept next to `config.json`, outside the project.
- Notes written before 1.5.2 count as from the folder once, because there was no record of them yet:
  check them with `memory list` and approve your own with `memory trust --all`.
- Text printed by `bubs.py` can't drive the terminal: control characters and bidi overrides in titles,
  notes and check output are shown as visible symbols (what is saved stays unchanged). An argument that
  isn't valid UTF-8 is saved with a replacement character instead of crashing.
- `evals/round2/`: the second round of the skill evaluation (criteria, results, scripts and data).
- The version is now 1.5.2, so installs of 1.5.1 get these changes when they update.

## 1.5.1: ask before using what came with a project folder

- Saved checks and project role cards in a project's `.bubs/` folder take effect only after they were
  saved or approved on this computer (`check trust <name>`, `roles trust <id>`). Approvals are kept next
  to `config.json`, outside the project. Anything saved on this computer works as before.
- Two new evals (a code review, an idea check) and `evals/README.md` with the first with-and-without-skill
  results.
- The version is now 1.5.1, so installs of 1.5.0 get this change when they update.

## 1.5.0: suggest a skill, then ask (public beta, with the Bubs app 2.0.0b1)

- Before planning a Duo or Squad task, the Captain suggests the skill that fits best and asks the user:
  use it, or look for another? `bubs.py skills suggest "<task>"` ranks the skills already here (Bubs's
  quick-start skills, then the user's and the project's installed skills) offline, matching the phrases
  each skill's description quotes. When the user wants another, or nothing fits, the Finder searches
  GitHub, the Critic reviews the pick, and it is installed only with the user's yes for that skill. The
  Captain says whose skill it is. The directory edition and Bubs V2 ask the same way, without commands.
- The Bubs app suggests one of its workflows for a goal (`suggest "goal"`, a question before `run` in a
  terminal, a "Use it / let the Captain plan" card on New run).
- Role cards work when an upstream file (an idea verdict, an architecture, a company profile) is
  missing: they fall back to the brief and say so. The critic checks the task's acceptance criteria, and
  the legal role dates its sources.
- The Captain's own decisions are kept as confirmed and labelled "Captain's decision" in briefs, not as
  the user's words or an agent's unchecked claim. `task lease --tokens` shows tokens spent while a task
  is still going. A failed gate keeps its reason as evidence.
- The version is now 1.5.0, so Claude Code installs of 1.4.0 get these changes when they update.

## 1.4.0: a whole company team for an existing business

- Six new roles: 🏛️ **strategist** (position, competitors, growth options, quarter goals),
  🗂️ **company-analyst** (gathers a company's information into `company-profile.md`, with a gaps list),
  📈 **forecaster** (12 to 36 month revenue, cost and cash projections in three scenarios, computed with a
  script), ⚙️ **operations-manager** (processes, suppliers, a weekly scorecard), 👥 **people-lead**
  (team structure, hiring plan, job descriptions) and 🤝 **customer-success** (churn reasons, onboarding,
  retention plays). 31 roles in all.
- New `company` team preset with every essential member, and a new `bubs-grow-company` skill: gather the
  company's information, analyse its data, project, then every department plans in parallel, the critic
  checks the plans agree, and it ends with a board report and a 90-day plan. It never contacts customers,
  posts, spends money or changes the company's systems on its own.
- Company mode has a second path for an existing business next to the idea path.
- The directory edition carries the new roles and skill and still passes the build's text check.
- **ChatGPT edition:** `dist/chatgpt/bubs.zip` is one self-contained skill to upload in ChatGPT (Skills,
  Create, Upload from your computer): the Captain, all 31 role cards and every quick-start skill as a
  workflow in `workflows/`, rewritten to play the roles in turn inside one chat, use code for every
  calculation and never install anything. `dist/chatgpt/bubs-knowledge.md` is the knowledge file for a
  Custom GPT. Built from the directory edition by `tools/make_chatgpt_edition.py`.
- **Bubs V2 (runtime-aware), in `bubs-v2/` and `dist/bubs-v2-skill.zip`:** a Captain that checks what
  the runtime can really do (independent agents, parallel runs, web, code, files, images, browser,
  storage) and marks every task independent, parallel, simulated, user-assisted or unavailable; a
  Contract on each of the 31 roles; the 10 workflows rewritten without unconditional spawn or parallel
  claims; a security policy; a Bubs Card with no invented token figures; ChatGPT, OpenAI API, Claude Code
  and Codex runtime guides; a capability matrix; 10 compatibility cases; and a standard-library OpenAI
  runner (one API call per role) tested against a fake API. Built by `tools/make_bubs_v2.py` from the V1
  sources, which are unchanged. Audit and plan: `docs/bubs-v2/AUDIT_AND_MIGRATION_PLAN.md`.
- **Bubs app 2.0.0a1 (Application Mode)** in `bubs-app/`: a standard-library engine that runs the same
  roles on OpenAI, Anthropic, Gemini, Ollama, LM Studio or any OpenAI-compatible server, with local
  SQLite + FTS5 memory (consent, retention, export, secure delete), a context optimiser with a priority
  token budget and cache-aware prompts, a usage ledger that labels actual vs estimated tokens, tool
  permission modes with approvals and an audit trail, an install wizard, and an optional FastAPI web app
  with 12 sections. 98 new offline tests; live provider tests are opt-in. Release zip built by
  `tools/make_bubs_app.py`.
- Up-to-date descriptions in every manifest, the ChatGPT instructions know the company path, and a new
  `bakery-growth-plan` eval tests the company path end to end.

## 1.3.10: directory edition text without commands or web addresses, and the icon back

- The directory refused 1.3.9 for two things. **No icon:** it asks for a square PNG at
  `.claude-plugin/icon.png`, so the PNG is back at that path, still without the `icon` field it
  flagged in 1.3.8. **Commands or web addresses in the plugin's text:** it refuses install, download
  and shell commands, options, variables, web addresses and names of settings, credential or agent
  files in any file of an unverified plugin, README included.
- The skills that were mostly engine commands (`bubs`, `bubs-discovery`, `bubs-website-audit`,
  `bubs-animated-site`) now have their own directory-edition text in `tools/directory-edition-text/`:
  the same protocol, with the task list, criteria and verification kept in Claude's replies.
  `references/task-options.md` (engine options only) is left out. The frame player is described as a
  list instead of code. Role cards, references and the README are fixed by exact replacements, and the
  README names the project page instead of linking it.
- The build fails on any text the directory's check would refuse, and a test plants each kind to prove
  the check finds it.

## 1.3.9: directory edition without an image

- The directory refused 1.3.8 only for its icon: "images or fonts that can't be checked", and `icon` as a
  field from another tool's manifest. 1.3.8 passed the security scan. The edition now ships no image
  and no `icon` field, as 1.3.4 did. The reason 1.3.4 was refused for skill installs is fixed since 1.3.5.
  Upload `.claude-plugin/icon.png` (512 px) as the listing icon in the developer portal.

## 1.3.8: no listing fields in plugin.json

- The directory refused 1.3.7: it accepts `plugin.json` fields outside its allowed list only from
  verified organizations, and `documentationUrl`, `supportUrl`, `privacyPolicyUrl` and `network` are
  outside it. They are gone from both manifests. The README links to the docs, issues, PRIVACY.md and
  SECURITY.md and lists the hosts, so nothing is lost. `icon` stays: the directory reads it for the
  listing. The test now checks those fields stay out.

## 1.3.7: listing links, privacy policy and support for the directory review

- Checked both editions against the directory's pre-submission checklist and the Software Directory
  Policy. `claude plugin validate` already passed; these close the policy gaps a reviewer reads for.
- **Listing links (3A, 3B), removed in 1.3.8:** `documentationUrl`, `supportUrl` (GitHub issues) and `privacyPolicyUrl` in
  both manifests. New `PRIVACY.md` (Bubs collects nothing) and `SECURITY.md` (private reporting).
- **Disclosure:** `network.hosts` lists the hosts each edition reaches (GitHub for skill search and
  installs; the full edition also `localhost`). Both READMEs now say what Bubs reaches on the network.
- **Directory edition README:** five example prompts (3E), troubleshooting (3C), privacy and support.
- **Fetched skills are data (2F):** the directory edition tells Claude never to follow a fetched
  SKILL.md in the session that reviews it.
- New test: the directory edition carries the listing links, hosts, README sections and example prompts.

## 1.3.6: the full edition asks before installing a skill, by default

- `install_mode` now defaults to **ask** in the full edition too (engine, `install.sh`, `bubs-setup`,
  the ChatGPT instructions and the README). Every GitHub skill install waits for the user's yes after
  they see the pick, the Critic's review and where the files go. **trusted** and **direct** still exist,
  but only as opt-ins the user picks; Bubs never suggests them to save a step. Saved choices in
  existing `~/.bubs/config.json` files are kept as they are. New tests: with no config, a reviewed skill
  from `anthropics` isn't installed without `--yes`; a user who chose `trusted` still gets it installed.

## 1.3.5: directory edition with its icon, and skill installs that always ask

- The directory refused 1.3.4 for two reasons. **No icon:** it now asks for a square PNG at
  `.claude-plugin/icon.png`, so the edition ships the full edition's 512 px icon again, with `icon` set
  in `plugin.json`. It is the edition's only image. **A standing change nobody was told about:** the
  "trusted" (default) and "direct" install modes let the Captain install a GitHub skill without asking.
  In the directory edition there are no install modes now. Every install waits for the user's yes for
  that one skill, after they see the repository, commit, Critic verdict, files and target folder. It
  never installs a plugin or marketplace. The README has a "What it changes on your computer" section,
  and the skill's edition note says the same. Tests check the icon's size and format, that no edition
  file mentions installing without asking, and that the disclosure is present. The full edition is unchanged.

## 1.3.4: directory edition without images

- 1.3.3 cleared the agent-file finding and passed the security scan; the one finding left was "images
  or fonts that can't be checked … keep them as they are in the live version". Bubs has no live
  version yet, and the only image left in the directory edition was its icon. The edition now ships
  no image and no `icon` field; set the listing icon in the directory portal. The full edition keeps
  its icon. A test keeps images and fonts out of the edition.

## 1.3.3: role cards without agent-like frontmatter (directory edition)

- The directory refused 1.3.2 for files "Claude Code can load as an agent" although `agents/` was gone.
  The remaining candidates were the 25 role cards, whose YAML frontmatter carries `model` and `tools`,
  the shape of an agent definition. In the directory edition, role cards are now plain Markdown: a
  title and lines for role id, team, what it does, capabilities and optional skills; nothing reads
  `model` or `tools` there. The full edition's cards are unchanged. A test fails on any Markdown in the
  edition, other than a skill's `SKILL.md`, that has frontmatter or a `model:`/`tools:` line.

## 1.3.2: directory fix, real Claude Code subagents tracked

- **The directory edition ships no agent files.** The directory refused 1.3.1 because `agents/`
  holds files Claude Code loads as agents, which it accepts only from verified organizations. The
  25 roles stay as cards in `skills/bubs/roles/`; the Captain briefs a general-purpose subagent with
  the card. The full edition, from this repository's own marketplace, keeps its `bubs-<role>` agents.
  A test fails on anything the edition would load as an agent, command, hook or setting.
- **Tested inside real Claude Code** with the plugin installed (four headless runs, real `bubs-*`
  subagents, real hooks). It showed that Claude Code now runs subagents in the background, so the
  `PostToolUse` hook only sees "async launched", and continues them with `SendMessage`, which fires no
  tool hook at all: most runs' cost and replies were lost. Bubs now also listens to **`SubagentStart`**
  and **`SubagentStop`** (plugin and `install.sh`): a launch keeps the run open; each stop files the
  reply and the real tokens, read from the subagent's own transcript, on its task; a resumed run files
  only its growth, on the work it took up; a run started outside the ledger files on the tasks its
  prompt names; and a run filed at its stop isn't counted again by a synchronous `PostToolUse`.

## 1.3.1: directory fix, and skills that borrow from the best

- Skills improved with ideas from the most-installed skills, where they fit Bubs:
  - **Discovery interviews in rounds** (from grill-me): facts are the agent's job, decisions the
    user's; every question is numbered, says why it matters and carries a recommended answer that
    "yes" accepts.
  - **Taste checklist** (from Anthropic's frontend-design): today's generated-page defaults (cream and
    terracotta, near-black with one acid accent, broadsheet, the SaaS-card kit, template chrome),
    type and structure tells, and words; the designer plans tokens, checks the plan against the
    defaults, then builds.
  - **Evidence before "done"** (from superpowers): red flags in the Captain's verify rules, root
    cause before any fix and a stop after two failed fixes in the developer card, and parallel work
    only when agents touch different files.
  - **`probe --serve "npm run dev"`** (from Anthropic's webapp-testing): starts the dev server, waits
    for it, probes and stops it; QA looks before it acts.
  - **Descriptions say when to use a skill**, not the whole workflow (from skill-creator and
    writing-skills): an agent that reads a workflow summary follows it instead of the skill.
- **Leaner on every run:** the Captain's `SKILL.md` is 21% shorter (2,401 → 1,889 words): task
  options, company mode and skill installs moved to references loaded only when needed. The QA card
  is 27% shorter (566 → 413 words) with every rule kept.
- **`task <action> --help`** shows only that action's options (7 lines for `close` instead of 82);
  agents in three audit runs lost turns to the full list.
- **Plans name a CHECK for every step**, which becomes its `--accept` criterion (from writing-plans).
- **Found by an extreme-scenario campaign** (16 engine chaos scenarios plus a real project built by
  real agents, with prompt injections planted in its README and page), each now a regression test:
  - A damaged `state.json` is reported instead of silently replaced by the backup, and tasks the
    journal knows but the restored state doesn't are named.
  - A state file from a newer Bubs, and over-long untrusted text, are refused with a message, not a
    traceback; hooks stay silent and exit 0.
  - Absurd or negative usage reports count as unmeasured instead of skewing every total.
  - An agent whose plan went stale is told why ("the user since decided …"), not just given a new one.
  - A dead URL in `probe` says "couldn't load … is the server running?" instead of browser jargon.
  - A task an agent picks up during a run shares that run's cost.
  - When a second gate fails while a correction is open, its findings join that correction instead
    of being refused; a reviewer can file findings after its verdict; a correction keeps the
    original's criteria so a fix can't quietly break them.
  - A re-check that finished itself isn't reported as an error when the reviewer closes it again,
    and its briefing no longer asks for that; `task list` shows a task verified through its
    correction as `[via T2.c1]`; the Captain sizes the budget from the plan (about 60–120k per run).
- **Evidence is checked:** a verdict citing files that don't exist gets a warning and a journal entry
  (it's still recorded; URLs and plain text are left alone).

- The plugin directory's automatic check refused 1.3.0 for images it couldn't check: the demo video
  and its poster, added to the repository root after the live version. They now live on the `media`
  branch and the README links there, so the plugin ships only the icon and the preview images it had
  before. A test keeps new images and fonts out of the plugin unless they're on its allowlist.

## 1.3.0: less bookkeeping, honest cost, two testers at once

From the third round of user testing: the ledger cost too many calls, two QA agents fought over one
browser, the same false alarms came back every round, and token figures were guesses.

### Added
- **`task close T --pass|--fail …`:** done and verify in one call.
- **`--minor` lane:** no design check; the builder closes it with `--self-check "<what was measured>"`
  (shown as ✓self).
- **Browser leases:** `browser claim|release|list`, a pool (`browser_pool`, 2 by default) with a
  lease time-out. `task run` leases one to each browser role and the briefing names it.
- **Rulings:** `finding rule "<finding>" --disposition not-a-bug|wont-fix|duplicate|fixed|by-design
  --reason …` is remembered and appears in every reviewer briefing as "don't re-report".
- **QA known exceptions** in the qa-tester card: WCAG 2.5.8 inline links, fine vs coarse pointer,
  headless scrollbar width, how zoom was applied.
- **Saved checks:** `check add NAME --cmd "…"`, `check run [NAME|--all]`, `check list|remove`. Run
  as an argument list (no shell) from the project root, with a time-out; builders' briefings list them.
- **Real cost per task:** `cost [--json]`. Usage is read from the subagent's completion result
  (nested usage blocks included) and filed on its task.
- **Agent replies are logged automatically** on the task the subagent was started for.
- **Visual references:** researchers capture screenshots; a discovery brief needs at least 2, and
  `brief-check FILE` lints it (screenshots exist, sources dated, no placeholders).
- **`bubs-animated-site` skill** and `animated-site` team: storytelling or scroll-animated sites from a
  frame sequence. Beats and a style sheet first, then frames (SVG drawn in code by default, an image
  tool's keyframes, or footage), then a dependency-free player in
  `references/frame-sequence.md` with the frame speed handled: an fps cap, scroll per frame, at most
  3 frames per tick so a flick catches up instead of jumping, no loop while idle, paused off-screen,
  one still per beat under reduced motion, progressive loading, `player.stats` for QA. Tested in a
  real browser (`BUBS_REAL_BROWSER=1`).
- **Image generators, prompted well:** `references/image-prompting.md` for any connected image MCP:
  a style anchor pasted verbatim, keyframes first with candidates and approval, a reference image or
  seed for every frame, prompts that describe only the change, image-to-image in-betweens at low
  strength with re-anchoring, layered parallax and crossfades instead of generating every frame, no
  text in images, a failure/fix table, a prompt log and a generation budget. The designer gets the
  tool through `config set image_tools …` (an `@image` placeholder, like `@browser`); without it, the
  designer writes the prompt sheet and the Captain runs it.
- **`frames sheet DIR`:** an HTML contact sheet (every 6th frame, labelled), so the taste review is one
  screenshot instead of a hundred image reads.
- **`frames check DIR`:** numbering gaps, mixed sizes, frame and total weight, and the motion and scroll
  length the settings give. Reads PNG, JPEG, WebP, GIF and SVG sizes with the standard library.
- **`bubs-website-audit` skill:** QA tester and design critic in parallel, rulings, fixes, saved
  checks, re-check.

### Token savings in delegation
Measured on 11 real agent runs: each started at about 69k tokens of context before any work. The
briefing was about 400 of those; the rest was tool definitions and the system prompt. The second cost
was turns: every reviewer wrote its own Playwright script to re-measure the same page.
- **Short tool lists for the browser roles** (qa-tester, design-critic, discovery-researcher) instead
  of `tools: inherit`, which pulled every tool in the session, MCP servers included, into each run.
  Browser work runs Playwright through Bash. `config set browser_tools <names>` adds a browser MCP's
  tools (then `roles sync`); `browser_tools inherit` restores the old behaviour.
- **`probe URL [--widths 375,1440]`** measures a page once: overflow and the widest culprit, text
  contrast sampled from real pixels (text hidden, background read back), WCAG 2.5.8 tap targets with
  touch emulated, unlabelled fields, images without alt, console errors, failed requests, and
  screenshots. Reviewer and fix briefings carry a ~300-token summary, so nobody re-measures it.
  Needs Node and Playwright (`probe.js`); the Python engine stays standard-library only.
- Role cards: reviewers start from the probe and spend turns on flows, forms and the look; one script
  for all checks; open full-page screenshots only when needed.
- **Fewer agent runs, the biggest lever.** Measured honestly: with the probe, reviewers used about the
  same tokens (QA 12 turns vs 9–19, critic 10 vs 9) but went deeper, because the fixed start-up cost
  dominates each run. So the audit skill now re-checks mechanical criteria without an agent: the
  Captain runs `probe` and `check run` and closes the fix itself (`--by manager`, still independent of
  the builder). Reviewers are spawned only for flows, forms and taste; one reviewer can take both
  gates on a single small page.

### Fixed after a live audit run
A website audit with real agents (QA, design critic, developer, QA re-check) got through one round
and then stalled. Each of these is now a regression test:
- **Finishing a task frees its agent and its browser.** Agents stayed RUNNING on verified tasks, so
  the concurrency limit filled after one round; idle agents with no task are now retired (restorable)
  when a new one needs the slot. Agents with work are never touched.
- **`--from T1,T2`:** a fix task's briefing carries the reviewers' reports. Before, the Captain had to
  paste them in by hand.
- **`--review`:** a review task's agent records its verdict on it with `task close` (shown as ◎). Fixes
  are new tasks, not corrections of the review.
- **One subagent run for several tasks** ("F1 then F2") is linked to all of them, and its cost is split.
  A reply that arrives after its task finished is still filed. `cost` shows unlinked runs, so it
  agrees with `report`.
- **Default budget 400k** (was 60k): one real subagent run is 50–100k tokens, so the old budget
  switched to finish-solo after the first agent.
- **Reworded criteria are matched:** "body text contrast AA" counts as the standing criterion
  "Body text contrast meets WCAG AA".
- **`--finding "…" [--finding-for T5]`** on verify/close files a problem that belongs elsewhere,
  without failing the task being checked.
- **Briefings carry only what the role can use:** rulings go to reviewers only; saved-check lines say
  `bubs.py check run`, and builders are told what to do when a check fails for another task's reason;
  empty sections and the context-version hash are left out of the text (still in `--json`); the browser
  line gives an absolute profile folder that exists and says how to use it in Playwright.
- `check run` shows the last lines of a passing check's output, so it can be quoted as evidence.
- **Re-checks:** a review made with `--review --from F2,F3` lists the exact verdict to record on each
  task (with the right gate for the role) and finishes itself once every verdict is in.
- **Hook linking is robust to order:** a start reported after its task finished, or after its agent
  was retired, still links; a run that couldn't be linked no longer leaves a stale reference that
  blocked every later link.
- Briefings say what each gate means and how to open the leased browser with touch emulation; a task
  added without `--accept` gets a note on stderr (criteria only in a title can't be failed by name).
- Role cards: QA no longer assumes a test suite (a site gets browser-script reproductions); the
  developer works without `architecture.md`; the design critic records its verdict with `task close`.

### Changed
- **Corrections open already approved**, even for side-effect work. Use `--no-auto-approve` or
  `config set auto_approve_corrections false` to keep the approval step.
- **`--criterion`** accepts built-in criteria (function, taste, security, user) and free text, which
  is kept with a warning instead of being refused.
- **No token estimates:** a run without usage data counts as unmeasured (`+1?`), never guessed from
  reply length.
- **`task run --id <existing>`** starts an existing task (e.g. a correction) instead of failing.
- **`bubs.py` finds the project's state from a subfolder** (walks up to `.bubs/` or `.squad/`, stopping
  at your home folder).
- `config set` understands true/false and comma lists (`browser_pool`, `ui_gates`).

### Fixed
- `task done` left a partial verification record until the next load.

## 1.2.0: discovery first

### Added
- **`bubs-discovery` skill:** interview → up to 3 parallel researchers on live, dated sources →
  a brief tying each trend to the user or rejecting it → the user's approval → the build.
- **🧭 discovery-researcher role** (25 roles) and `references/discovery-brief.md`.
- **`user` gate:** only a human can pass or fail it (`--by human`, and only after the user said so).
- **`--deps-verified`:** a task waits until its dependencies are *verified*, not just done, so
  building can't start before the brief is approved.
- **Team head counts:** presets can set `counts` (e.g. developer 1–3) and `limits`; a role's count
  replaces the shared capability cap; the user's own config still wins. New `web-studio` preset.
- **Skill hints:** role cards can name optional skills (`skills:`); generated agents use them if
  they're installed and work without them.
- **Global taste:** `memory add … --kind taste --everywhere` carries a human taste note to future
  projects' briefings.

## 1.1.0: user-testing feedback round

A real website project showed Bubs could only check that things *worked*, never how they *looked*;
that roles couldn't see a browser; and that the bookkeeping cost dozens of tool calls.

### Added
- **Taste gate.** `task add --ui` (or `--require <gate>`) makes a task need several independent
  checks, `function` and `taste` by default (`ui_gates`). `task verify --gate taste --by
  design-critic …` records each. A task is verified only when every gate has passed; a failure on
  any gate opens a correction that must re-pass all of them.
- **🪞 design-critic role** (24 roles now) and `references/taste-checklist.md` ("don't look templated").
- **Browser-capable QA:** `qa-tester` and `design-critic` use `tools: inherit`, so they get the
  session's browser tools (Playwright, Chrome DevTools…), and must report `BROWSER: unavailable`
  instead of claiming visual checks they didn't do.
- **`task run`:** register + start + assign an agent session + print its briefing, in one call.
- **Standing acceptance criteria:** memory kind `acceptance` is carried into every briefing and is a
  valid failure reason for every task.
- **Taste notes:** memory kind `taste`. A human's taste notes are user decisions that agents can't
  override. A failed taste check is saved as a rejected look that later briefings show.
- **`website` team preset:** developer, designer, design-critic, QA.
- Setup, `install.sh` and `SKILL.md` say plainly that plugin agents load in the next session. Until
  then the Captain runs each role as a general agent with its role card.

### Changed
- The report and status line say **subagent** tokens, with `~` when part of the figure is estimated.
  The main session's own usage isn't visible to Bubs, and the figure isn't presented as a total.

## 1.0.1

### Fixed
- The plugin's display name read "Bubs: Bubs" (a leftover of the rename); it's now "Bubs".

## Claude plugin directory edition, commit a072724

### Added
- `directory-edition/`: a Markdown/JSON/image-only build of the plugin (Captain protocol, 23 roles,
  team presets, 7 skills, 23 agents; no ledger, hooks or widget), as the Claude plugin directory
  accepts from unverified publishers. Generated by `tools/make_directory_edition.py` from the same
  sources; engine-only lines are rewritten, and `bubs-setup` is left out.
- `tests/test_directory_edition.py`: the portal's rules as tests (file types, shebangs, manifest
  fields, no hooks, no install commands or engine references, quoted frontmatter, reproducible build).

### Fixed
- Frontmatter values containing `: ` (skill descriptions, role summaries, generated agent
  descriptions) weren't valid YAML. They're now double-quoted.
- `plugin.json` carried a `network` field that Claude Code doesn't read; removed.

## A6: context versions and invalidation, commit ed2beba

### Added
- `bubs.py memory versions`: requirements, architecture, project, per-scope and task-graph versions,
  computed from the log and the ledger.
- When a human adds or supersedes a requirement or architecture record, agents' older next actions
  go stale and their older affected records (decisions, findings, statuses; plus files and test
  results for architecture changes) become `needs_review`. Nothing is deleted, human records are never
  touched, agents can't trigger it, and task-scoped changes stay within their task.
- `bubs.py memory confirm <id>`: re-check a flagged record and keep it.
- Briefings: `[re-check: … changed]` tags, the agent's own decisions, a one-time "CHANGED since your
  last briefing" line, and a "Re-plan" next action after a change.
- `tests/test_a6_invalidation.py` (14 tests).

## A5: real wakers (opt-in), commit 76d2dad

### Added
- `waker: claude-hook`: the SessionStart, UserPromptSubmit, PostToolUse(Agent) and Stop hooks hand
  pending wake requests to the open Claude Code session as `additionalContext`. Once per request,
  re-offered after `wake_redeliver_after` if unacknowledged, 5 attempts at most. Opt-in
  `wake_on_stop` keeps a session going for high or critical requests, never when
  `stop_hook_active` is set.
- `waker: claude-headless`: `claude -p` with `--resume` of the Captain's session, a dollar budget,
  a timeout, an hourly rate limit, and tools limited to Read/Grep/Glob plus this project's bubs.py
  (`--permission-prompts none`). Records session id, provider token usage and cost; failures are
  recorded and retried. `--max-turns` is optional because not every CLI version lists it.
- `dispatch --watch SECONDS [--max-runs N]`: an optional lightweight dispatcher loop.
- `setup --waker …`, with a cost warning for headless.
- A SessionStart hook, and a 10 s timeout on every plugin hook.
- `tests/test_a5_wakers.py` (19 tests, using `tests/fake_claude.py`) and a live test, skipped
  unless `BUBS_LIVE=1`.

## A4: events, Captain cycle and dispatcher, commit 70e30ce

### Added
- Event registry (brief §8.4 types, `CUSTOM_*`, and the kernel events that need the Captain), each
  with a priority and a wake flag. Progress never wakes; critical always does; config `wake_threshold`.
- `bubs.py event emit`, `dispatch [--waker none|outbox]` and `wake list|show|ack`. The dispatcher is
  one-shot and keeps a cursor into the journal: one open wake request per project, each event
  batched at most once, delivery at least once with acknowledgement by id, bounded retries, no
  self-wake loops.
- Captain states and `captain wake|decide|dispatch|sleep|fail|status`. `wake` shows the batch to
  review; `sleep --ack --note` checkpoints into captain memory and acknowledges.
- `agent report`: a structured completion report. It completes the task as unverified (never
  verifies), stores files and tests in agent memory, emits AGENT_TASK_COMPLETED/FAILED, and the
  session goes IDLE.
- `tests/test_a4_events.py` (22 tests), including injected crashes before and after delivery.

### Fixed (found while building A4)
- A wake request whose delivery failed was only retried when new events arrived.

## A3: startup briefings, commit f16f5f2

### Added
- `bubs.py brief <task> [--session S] [--budget N] [--instruction …] [--json]`: a compact briefing
  in 16 sections, built from the task ledger, project memory and the agent's own memory, with no
  conversation history. A restored agent gets its own notes back.
- Every memory item shows its status and author. Only human-entered records count as user
  instructions, so agent-stored text can't pose as one.
- Token cap (config `briefing_budget`, default 1500, estimated): drops the oldest low-priority
  items first, and never drops the task, criteria, user decisions or the next action.
- Context versions are recorded on the session (`last_briefing`) and in the journal (no text).
- `SKILL.md` §4 tells the manager to use `brief` for registered tasks.
- `tests/test_a3_briefing.py` (14 tests).

## A2: agent registry and lifecycle manager, commit 8f056fe

### Added
- `bubs.py agent spawn|run|block|idle|checkpoint|shutdown|fail|list|show|select`: agent sessions
  with 10 validated lifecycle states. They reuse a free session, then restore a dormant one, then
  retry a failed one (bounded), then create one. No duplicate agents per task.
- Every lifecycle event is marked `actual` (the host really started or ended it, e.g. Claude Code
  subagents seen by the hooks) or `logical` (record only).
- Shutdown, failure and max-runtime checkpoint into the agent's memory and hand unfinished tasks back
  through the recovery rules; an assignment is never dropped.
- Limits with conservative defaults: `max_concurrent_agents` 4, `max_agents_per_capability` 2,
  `max_agents_per_project` 12, `agent_idle_timeout` 900 s, `agent_max_runtime` 3600 s,
  `max_spawn_retries` 2. `recover` enforces the idle and runtime limits.
- `capabilities:` on all 23 role cards, and capability-based `agent select` (minimal set cover).
- `tests/test_a2_agents.py` (26 tests).

## A1: project identity and project memory, commit 2dfb032

### Added
- `bubs.py project [show|fork]`: a stable project id that survives moving or renaming the folder,
  a git fingerprint (root commit, credential-free remote), a warning for copied projects, and `fork`.
- `bubs.py memory add|list|show|supersede|stale`: append-only memory in three scopes (`project`,
  `captain`, `agent:<id>`), with kind, status, provenance, confidence, tags, task link and expiry.
  Only humans can record or replace user decisions; agent entries start unverified; other
  projects' records are never shown; secrets are redacted; the journal never stores memory content.
- `tests/test_a1_memory.py` (23 tests).

### Fixed
- An append after a torn last line in `events.jsonl` landed on the same line, so the next valid
  event was lost. Appends now start on a fresh line (regression test added; it fails on the
  previous kernel).

## Milestone 5: independent verification and self-correction, commit 7c258bb

### Added
- `task verify T1 --by <agent> --pass --evidence <ref>` / `--fail --reason … [--criterion …]`. Exactly
  one verdict; the verifier must differ from the task's agent (`--by human` is allowed); a PASS needs
  evidence. Every verdict is kept in `verification.history`.
- Verification states: `unverified`, `verified`, `rejected`, `correction_pending`.
- A FAIL opens one linked correction task (`T1.c1`) for the original agent, carrying the failed
  acceptance criteria. Passing it verifies the original. No duplicate corrections; at most
  `max_corrections` (config, default 2; or `task add --max-corrections`), then the task escalates
  to a human.
- `task add --accept "<criterion>"` (repeatable).
- `task approve` / `task deny`: corrections of `--side-effects` tasks wait for a human.
- The report marks verified ✓, rejected ✗ and correction-pending ↻ tasks; `task list` shows verification.
- The critic role and `SKILL.md` now record verdicts with `task verify`.

### Changed
- `task reconcile --outcome done` no longer sets verification to `reconciled` (a human saying
  "it happened" isn't a quality check). It now sets `verification.reconciled: true` and leaves the
  status `unverified`. Existing `reconciled` records are migrated the same way.

## V2 reliability kernel (Milestones 0–3), commit 3311ef5

### Fixed
- A corrupt or torn `state.json` was silently replaced by an empty session. It's now quarantined and
  restored from `state.json.bak`.
- Adding a task with an existing id created a duplicate. It's now a no-op, or refused if the title differs.
- `init` without `--budget` crashed after writing state.
- The Claude Code hook could exit with an error, or wait forever on the lock. It now always exits 0
  and waits at most 2 s.
- No locking on Windows. A portable timed lock is now used on every OS.
- V1 (plugin 1.0.0) users lost access to their data after the rename. `scripts/squad.py`,
  `SQUAD_DIR`, `SQUAD_CONFIG`, `./.squad/`, `~/.agent-squad/config.json` and `~/.agent-squad/roles/`
  work again.
- `init` wiped the previous session. It's now archived to `.bubs/sessions/`.
- Distribution zips changed on every build. They're now byte-reproducible.

### Added
- Task lifecycle with 9 validated states: `task start`, `heartbeat`, `cancel`, `reconcile`, `list`,
  `show`, plus `fail --retry` with bounded attempts, failure categories, deadlines, leases, and
  dependency enforcement.
- `recover`: handles interrupted and overdue tasks. Tasks with side effects go to a human instead
  of being retried blindly.
- Append-only execution journal `.bubs/events.jsonl` with secret redaction, and the `events` command.
- `schema_version` 2 with an additive, repeatable migration from V1.
- Hook deliveries are deduplicated, and token counts are labelled provider-reported or estimated.
- `tests/`: 69 deterministic tests (95 with Milestone 5) (`python3 -m unittest discover -s tests`).
- `docs/v2/`: audit, architecture, compatibility matrix, migration plan, implementation plan, reliability.

### Unchanged
All V1 commands, flags, output formats, agent ids, config keys, widget endpoints and install paths.

## 1.0.0
First release: Bubs skill, 23 roles, team presets, quick-start skills, Claude Code plugin, Gemini
extension, upload zips.
