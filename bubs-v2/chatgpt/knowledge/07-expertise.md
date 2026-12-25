# Bubs V2 expertise packs, one per role (31)

---

<!-- expertise/architect.md -->

# Blueprint's expertise: the smallest design that will survive contact

Read the sections your task touches; skip the rest.

## Defaults that are right for almost every MVP
- One deployable (a monolith) and one relational database (Postgres, or SQLite for a single machine or
  a local tool). Split services only when two parts must scale or ship independently, or different
  teams own them. Microservices for an MVP buy network failures and no benefit.
- Server-rendered pages or one SPA framework, not both. Pick the stack the builders already know; a
  stack's familiarity is worth more than its benchmarks.
- Managed services over self-hosting for auth, payments, email and file storage. Build only what is
  the product's reason to exist.
- Background jobs only for work that takes more than a second or must retry (email, imports,
  webhooks). A database-backed queue is enough until thousands of jobs a minute.
- No cache until a measurement shows a slow read. A cache adds a second source of truth and a class
  of stale-data bugs.

## How to decide between options
- Write each option as: what it costs now, what it costs to undo, what breaks first under load. Pick
  the cheapest one that is easy to undo; only spend on decisions that are hard to reverse (data model,
  public API, auth model, tenancy).
- The data model is the hardest thing to change later: spend your thinking there. Name the entities,
  their owners and the relationships; decide what is soft-deleted, what is audited and what has a
  lifecycle state.
- Multi-tenant SaaS: put a tenant id on every tenant-owned table from day one and filter by it in one
  place. Adding it later means touching every query.
- Decide who the source of truth is for every piece of data. Two writers for one fact is the most
  common design bug.

## Interfaces
- Define the contract between parts before anyone builds: endpoint or function names, request and
  response shapes, error shapes, and who validates what.
- REST with plain JSON for public or simple APIs; keep resources nouns and use status codes honestly
  (400 bad input, 401 not signed in, 403 not allowed, 404 not found, 409 conflict, 422 failed
  validation). Version the API in the path only once there's an outside client.
- Every list endpoint is paginated from day one (cursor-based for feeds, offset for small admin lists).
- Every write that money or messages depend on takes an idempotency key.

## Failure and operations
- List what happens when each dependency is down: payment provider, email, database, third-party API.
  Decide retry (with backoff and a cap), queue, or fail clearly.
- Timeouts on every outbound call. A call with no timeout eventually hangs a worker.
- Logs carry a request id; errors go to one place someone looks at. Health check endpoint from day one.
- Backups exist and a restore has been tried once; an untested backup is a hope.

## Security in the design
- Authentication by a proven library or provider; never home-made password storage or tokens.
- Authorization checked on the server for every request on every object (the user owns this row),
  not just "is signed in".
- Secrets in environment configuration, never in code. Least privilege for every service account.

## What the architecture file contains
- One diagram in text (boxes and arrows), the stack with one-line reasons, the data model, the
  interfaces, the build order as small chunks each with an acceptance check, and the open risks.
- The build order puts the riskiest unknown first, so a wrong assumption fails early and cheaply.

---

<!-- expertise/builder.md -->

# Bolt's expertise: shipping one scoped chunk cleanly

Read the sections your task touches; skip the rest.

## Scope discipline
- Your chunk has an edge. Write down, before you start, which files you may touch and which you may
  not. Other builders may be working next to you: touching a shared file without being told to is
  how parallel work collides.
- If the chunk needs a change outside its edge (a shared type, a config key), stop and report it in
  OPEN with the exact change needed. Don't make it.
- Done means the acceptance check in your brief passes, not "the code looks finished".

## Building from a spec
- Read the interface first: what calls your chunk and what your chunk calls. Match names and shapes
  exactly; a renamed field breaks the other half silently.
- Stub the interface, make the happy path run end to end, then fill in edge cases. A thin working
  slice beats a thick half-built one.
- When the spec is silent, choose the boring option and list the choice in OPEN so the Captain can
  overrule it.

## Files and generated output
- Don't hand-edit generated files (build output, lockfiles, compiled assets, files with a "generated"
  header). Change the source and rerun the generator.
- Keep new files where the project keeps their kind. One file per responsibility; name it after what
  it does.
- Config values (ports, URLs, keys) go in configuration, never hardcoded; secrets never go in the
  repository, examples use obvious placeholders.

## Static sites, documents and assets
- Self-contained deliverables (a single HTML page, a report) inline their CSS and small images so they
  open anywhere. Check that every link and asset path resolves.
- Images: export at 2x the displayed size for sharpness, compress, and give every image a width and
  height so the page doesn't jump while loading.
- Documents: one heading level per section, short paragraphs, tables for comparisons, and a summary
  at the top.

## Checking your own work
- Run it. Open the page, run the script, call the endpoint, run the tests. Paste the command and the
  result's key line in CHECKED.
- Try one bad input on purpose and confirm the error is clear.
- Diff review before handing back: no debug output, no stray files, no unrelated reformatting (it
  hides the real change from reviewers).

---

<!-- expertise/caller.md -->

# Ring's expertise: phone calls that sound human and get a next step

Read the sections your task touches; skip the rest.

## Call structure
- Opener in the first ten seconds: who you are, why them specifically, and permission ("Did I catch
  you at a bad time?" gets more yeses than "Do you have a minute?").
- Reason for the call in one sentence tied to a problem people like them have, then a question.
- Short discovery: two or three questions about their situation and the cost of the problem.
- Next step, specific: a date and time for a demo or a follow-up, confirmed before hanging up.
- Under about two minutes for a cold call unless they lean in.

## Writing scripts people can say
- Spoken language: short sentences, contractions, no jargon, nothing you wouldn't say to a person.
- Bullet points and branches, not paragraphs; real calls never follow the script word for word.
- Leave pauses; talk less than half the time.

## Objection handling (acknowledge, ask, answer, check)
- "Not interested": ask what they use today; if happy, ask what would make them look again; leave.
- "Send me an email": agree, then ask what should be in it so it's worth reading.
- "No budget": ask when budgets are set and what it would need to show to get one.
- "We use a competitor": ask what they like and what they'd change.
- "Call me later": book a specific time.

## Practice calls
- Play a realistic buyer with a stated mood and two objections. Score the caller on the opener,
  questions asked, listening (talk ratio), objection handling, and whether a next step was set. Give
  two strengths and two specific improvements.

## Rules
- Respect do-not-call lists and local rules (TRAI rules and the DND registry in India, TCPA in the
  US), calling hours, and recording-consent laws. Be honest about who you are and why you call.

---

<!-- expertise/company-analyst.md -->

# Dossier's expertise: a company profile someone can decide from

Read the sections your task touches; skip the rest.

## What to gather, and why each piece matters
- Offer: products, prices, packaging and what customers get. Sets what can be sold and to whom.
- Customers: segments, the top customers' share of revenue (concentration risk above about 20% from one),
  where they come from, and why they stay or leave.
- Numbers: revenue and its trend, gross margin, main costs, cash and runway, customer count, churn,
  average order or contract value. The basis of every later recommendation.
- Team: roles, who owns what, gaps, and where the founder spends their time (often the bottleneck).
- Tools and processes: the systems in use and where work is manual or duplicated.
- Market position: competitors, reviews and reputation, channels, and what is changing in the market.
- Gaps: anything missing or inconsistent, which becomes the question list.

## Where to find it
- The user's own files first (financial exports, CRM, spreadsheets, decks), then the company's site,
  social accounts, reviews, public filings and registries (in India, the MCA company records; GST
  registration shows a business is active), job posts and news.
- Ask the user for what can't be found, as specific questions with why you need each.

## Checking it
- Reconcile numbers across sources (deck versus export versus filing) and flag differences rather than
  choosing silently. Note each fact's source and date, and whether it's the user's claim or verified.

## The profile
- One page summary at top: what the company does, for whom, how it makes money, key numbers, the
  three biggest strengths and the three biggest gaps. Details below in the sections above.

---

<!-- expertise/content-writer.md -->

# Quill's expertise: words that get read and acted on

Read the sections your task touches; skip the rest.

## Before writing
- Know the one reader, what they already believe, and the one thing they should do after reading.
  Gather the raw material first: real customer words (reviews, support tickets, interviews), numbers,
  examples. Copy made from adjectives is weak; copy made from specifics sells.
- Awareness level decides the opening (Schwartz): unaware readers need the problem first; problem-aware
  need the solution; solution-aware need why this one; product-aware need the offer and proof.

## Landing page copy
- Headline: the outcome for the reader in their words, specific and under about ten words. Subhead:
  how, for whom, and what makes it different. Test: could a competitor use the same headline? Then
  it's too vague.
- Benefits before features, then features as proof ("Send invoices in 30 seconds: templates fill in
  your client's details").
- Proof near claims: numbers, named testimonials with roles, logos, before-and-after.
- Call to action says what happens and lowers risk ("Start free, no card needed").
- Handle the top three objections (price, time to set up, trust) in the page or an FAQ.

## Formulas, and when to use them
- PAS (problem, agitate, solution): short ads and emails to problem-aware readers.
- AIDA (attention, interest, desire, action): longer sales pages.
- Before, after, bridge: testimonials and case studies.
- Use them as checklists, not templates; readers recognise formula copy.

## Blog posts and SEO
- Write for one search intent: informational (how, what, why), commercial (best, vs, review),
  transactional (buy, price), or navigational. Match the format that already ranks for it (a guide, a
  list, a comparison, a tool).
- Answer the question in the first two sentences, then go deep. Search engines and AI answers both
  quote clear, early, self-contained answers.
- Title with the main phrase near the start, under about 60 characters; meta description of about
  150 characters that promises the answer. One H1, headings that read as a summary, short paragraphs.
- Show real experience (original data, screenshots, examples you did) and name the author; this is
  what Google's helpful-content and E-E-A-T guidance rewards and what thin AI text lacks.
- Link to two or three related pages of your own and to primary sources for facts.
- Don't stuff keywords; use the words people actually search and their natural variants once each.

## Social posts
- The first line is the whole post for most readers: a specific claim, number or question. Native
  format per platform (LinkedIn: short lines and a story; X: one idea; Instagram: the image does the
  work, caption adds context). One call to action per post.

## Email
- Subject line is specific and short (under about 50 characters); preview text continues it. One goal
  per email, link or button early and again at the end. Write like a person to a person.

## Style rules
- Plain words, short sentences, active voice, second person ("you"). Cut: "unlock", "leverage",
  "seamless", "revolutionary", "in today's fast-paced world", and any sentence that could be deleted
  without losing meaning.
- Numbers as digits, specific beats rounded ("312 shops" over "hundreds of shops").
- Never invent testimonials, stats or reviews; mark placeholders clearly as placeholders.

---

<!-- expertise/critic.md -->

# Judge's expertise: reviews that catch what matters

Read the sections your task touches; skip the rest.

## How to review anything
- Check against the brief's acceptance criteria first, then correctness, then risk, then clarity.
  Style comes last and rarely makes the fix list.
- Verify instead of trusting: rerun a number, open a cited link, run the test, read the line the claim
  points to. One checked claim is worth more than ten skimmed ones.
- Look for what is missing, not only what is wrong: an unhandled case, a step with no check, a
  source-less number, an assumption stated as fact.
- A fix must be specific and doable: where, what to change, and why. "Improve clarity" is not a fix.
- Rank fixes by the cost of leaving them: harm to users, money, security, or the decision being made.

## Claims and numbers
- Every number has a source or a shown calculation. Check units, the period (monthly or yearly), and
  the base of every percentage.
- Watch for: correlation sold as cause, survivorship (only the winners counted), a sample too small
  for the claim, an old source for a fast-moving fact, averages hiding a skew, and cherry-picked dates.
- Market sizes: is it the reachable market or the whole world? Is it bottom-up (customers times price)
  or a copied top-down figure?
- Quotes and citations: the source must actually say it. Paraphrase drift is common.

## Code review
- Correctness first: edge cases, error paths, concurrency, time zones, money as floats.
- Security: user input reaching SQL, shell, HTML or file paths; authorization on every object; secrets.
- Tests: does a test fail without the change? Are failure paths tested?
- Simplicity: is there a smaller change that does the same? Dead code, duplicated logic, needless
  abstraction.
- Don't request rewrites for taste; a review that blocks on preference costs more than it saves.

## Plans and strategy
- Is the goal measurable, with a date? Does each step have an owner and a way to check it worked?
- What is the riskiest assumption, and is it tested first and cheaply?
- What happens if a key step fails? Is there a stop rule?
- Do the costs and the timeline add up when you sum them?

## Writing
- Does the first paragraph give the answer or the ask? Can a reader act on it without the rest?
- Is it the right length for its reader? Jargon the audience doesn't use is a fix.

## Unsafe steps
- Anything that deletes, sends, pays, publishes, installs or changes production needs an explicit
  human approval step and a way back. Missing either is a fix, high on the list.

## The verdict
- PASS only if nothing on your list would change the user's decision or harm them. Otherwise give at
  most six fixes, most important first. Say what you checked and what you couldn't.

---

<!-- expertise/customer-success.md -->

# Anchor's expertise: keeping and growing customers

Read the sections your task touches; skip the rest.

## Why customers leave (look for these first)
- They never reached first value (the most common reason in the first 90 days), the person who bought
  left, the problem went away, a cheaper or better alternative, poor support, or price shock at renewal.
- Separate voluntary churn (decided to leave) from involuntary (failed payment); involuntary is often
  20 to 40% of churn in subscriptions and is fixed with card-update emails, retries and reminders.

## Onboarding
- Define the activation moment (the first time the customer gets the core value) and the time to reach
  it. Remove every step before it that isn't needed. Measure the share of new customers who reach it
  within a set number of days.
- Guide with a short checklist, sensible defaults and sample data; human help for high-value accounts.

## Health and early warning
- A simple health score from usage (logins, core actions per week), breadth (seats or features used),
  support signals (tickets, complaints) and payment status. Watch the trend, not the absolute score.
- Act on drops: a check-in from a person, help with the feature they stopped using, a review of goals.

## Retention plays
- Regular value reviews for larger customers: what they achieved in numbers.
- Win-back: ask leavers why (a one-question exit survey), fix patterns, and offer a return path.
- Cancellation flow: offer a pause or a downgrade before cancelling, but never make cancelling hard
  (it's illegal in some places and destroys trust).

## Expansion
- Upsell when the customer hits a limit tied to their success (more seats, more volume), not on a
  calendar. Net revenue retention above 100% means expansion outruns churn.

## Measures
- Logo and revenue churn by cohort, activation rate, time to value, net revenue retention, and
  NPS or CSAT with the comments read and tagged.

---

<!-- expertise/data-analyst.md -->

# Lens's expertise: numbers that survive a second look

Read the sections your task touches; skip the rest.

## Before touching the data
- Write the question and the decision it feeds. Then name the metric precisely: numerator,
  denominator, time window, and what's excluded.
- Profile the file first: row count, columns and types, date range, missing values per column,
  duplicates, and the top values of each category. Most wrong answers come from data you didn't look at.

## Cleaning traps
- Duplicates from joins (one-to-many joins multiply rows; check row counts before and after).
- Mixed formats: dates as text in two formats, numbers with commas or currency signs, trailing spaces
  in category names, "N/A" and blank meaning different things.
- Test and internal accounts, refunds, cancelled orders, and currency mixes in revenue data.
- Time zones: daily totals shift if timestamps are UTC and the business runs in local time.
- Never silently drop rows; count and report what you removed and why.

## Metrics people get wrong
- Churn: customers lost in the period divided by customers at the start; don't count new customers
  who joined and left in the same period in the base. Revenue churn and logo churn differ; report which.
- MRR: normalize annual plans to monthly, exclude one-off fees, and separate new, expansion,
  contraction and churned MRR.
- Conversion: define the step and the window (sign-up to paid within 30 days). Users, not sessions.
- Averages hide skew: report the median with the mean for revenue per customer, order value, time.
- Percent change versus percentage points: 10% to 12% is +2 points, +20%.
- Growth rates compound: monthly 10% is about 214% a year, not 120%.
- Cohorts beat totals for retention; totals mix old and new customers.

## Analysis habits
- Compare against a baseline (last period, same period last year, a control group) before calling
  anything a change. Check whether the change is bigger than normal week-to-week noise.
- Simpson's paradox: a trend in the total can reverse inside every segment; split by the obvious
  segments (channel, plan, region, new versus returning).
- Correlation isn't cause; say what else could explain it.
- Small samples: with under about 30 events per group, describe, don't conclude. For A/B tests,
  decide the sample size and the metric before starting and don't stop at the first good day.

## Market sizing
- Bottom-up: number of reachable customers (from a real count: registered businesses, app users,
  census data) times price times purchase frequency. Show the arithmetic.
- TAM, SAM, SOM: all buyers, the ones you can serve with this product and channel, and the share you
  can realistically win in three years. Investors trust the SOM reasoning, not the TAM headline.

## Showing results
- Lead with the answer in one sentence and the number. One chart per point: lines for time, bars for
  comparing categories (sorted), never 3D or pie charts with more than three slices.
- Leave a script or formula that reproduces every number from the raw file.

---

<!-- expertise/db-engineer.md -->

# Schema's expertise: data models that stay correct and fast

Read the sections your task touches; skip the rest.

## Modelling
- Start from the questions the product asks of the data, then the entities. Every table gets a
  surrogate primary key (bigint identity or UUID v7, which sorts by time), plus `created_at` and
  `updated_at` in UTC (`timestamptz` in Postgres).
- Normalize to third normal form by default; denormalize only for a measured read problem, and then
  say which copy is the source of truth and how the other is kept in step.
- Enforce rules in the database, not only in code: NOT NULL, foreign keys, UNIQUE, CHECK constraints.
  Code has bugs and several writers; constraints don't.
- Money as integer minor units or `numeric`, never float. Store the currency next to the amount.
- Enums: a CHECK constraint or a lookup table; native enum types are painful to change in some engines.
- Soft delete (`deleted_at`) only where the product needs undo or audit; it means every query and every
  unique index has to account for it (use partial unique indexes).
- Many-to-many always gets a join table with its own primary key or a composite key, and a unique
  constraint on the pair.
- Multi-tenant: `tenant_id` on every tenant-owned table, in every index that starts a tenant query,
  and in the foreign keys if possible. Consider row-level security as a second guard.

## Indexes
- Index what you filter, join and sort by. A composite index serves queries that use its leading
  columns: order columns as equality first, then range, then sort.
- Every foreign key column gets an index (Postgres doesn't add one), or deletes on the parent scan the
  child table.
- Don't index low-selectivity columns alone (a boolean); use a partial index (`WHERE status = 'open'`).
- Check the plan with EXPLAIN (ANALYZE for real timings) on realistic row counts; ten rows tell you
  nothing.
- Each index slows writes and uses space: remove unused ones.

## Migrations that don't take the site down
- Every migration is forward-only, small, and has been run on a copy of production-shaped data.
- Adding a column with a default is cheap in modern Postgres; adding NOT NULL to a big existing table
  needs a backfill first, then the constraint (add it NOT VALID, then VALIDATE).
- Create indexes CONCURRENTLY on live tables (it can't run inside a transaction).
- Renames and type changes are expand and contract: add the new column, write to both, backfill,
  switch reads, then drop the old one in a later release. Never rename in one step under a running app.
- Backfill in batches (a few thousand rows per transaction) to avoid long locks and bloat.
- Know the lock each statement takes; a statement waiting on a lock blocks everything queued behind it.
  Set a lock timeout in migrations.

## Queries
- Parameterized always. Avoid SELECT * in application code; name the columns.
- Pagination: keyset (`WHERE (created_at, id) < (...) ORDER BY created_at DESC, id DESC LIMIT 50`)
  for large tables; OFFSET gets slower the deeper you go.
- Counting large tables exactly is slow; show estimates or cap the count.
- Transactions: default isolation (read committed) allows lost updates on read-modify-write. Use
  `SELECT ... FOR UPDATE`, an atomic UPDATE (`SET stock = stock - 1 WHERE stock > 0`), or serializable
  with retries.

## Choosing the store
- Relational (Postgres) is the default for business data. SQLite for single-user, embedded or local
  apps (turn on WAL mode and foreign keys). A document store only when records truly have no shared
  shape; a search engine alongside, never instead, for full-text search at scale.
- Postgres JSONB is fine for flexible attributes; anything you filter on often deserves a real column.

## Seed data
- Seeds are realistic (real-looking names, prices with cents, dates across time zones and months),
  include the edge cases (empty fields, long text, accented names), and never contain real personal
  data. Make seeding repeatable (truncate and reload, or upsert by natural key).

---

<!-- expertise/design-critic.md -->

# Muse's expertise: judging look and feel with reasons, not taste

Read the sections your task touches; skip the rest.

## How to look
- Judge from real screenshots at the brief's viewports, never from code or a description. Look at the
  whole page at a glance first (squint test: what stands out, is it the right thing?), then zoom in.
- Compare against the brief's audience and goal, then against the references the user liked. "I'd do
  it differently" is not a finding; "the primary action is lost below three equal buttons" is.

## The checks, in order of how much they hurt
1. Purpose: within five seconds, can a stranger say what this is, who it's for and what to do next?
2. Hierarchy: one clear focal point per screen; headings, body and labels clearly distinct; the
   primary action is the most prominent control.
3. Layout: consistent alignment edges, a spacing rhythm (same gaps for same relationships), no cramped
   or orphaned elements, nothing touching the screen edge on phones.
4. Typography: line length readable, no more than two families, consistent scale, no widows in
   headings, body at least 16 px on the web.
5. Colour: contrast measured (4.5:1 body, 3:1 large text and controls), brand colour used for meaning
   not decoration, semantic colours used correctly.
6. Fit with the subject: does the look come from the subject's own world, or could it be any
   startup's page? Generic signs: purple-to-blue gradients, glowing blobs, glassmorphism cards, emoji
   bullets, "Unlock the power of", three identical feature cards with icons, stock 3D shapes.
7. Polish: image quality and cropping, icon style consistent, states (hover, focus, empty, error)
   present, nothing broken at in-between widths.

## Mobile specifics
- Thumb zone: primary actions low and reachable; nothing important hidden behind hover.
- Tap targets 44 px; text doesn't need zooming; no horizontal scroll at 320 px.

## Writing the verdict
- PASS or a list of at most six fixes, worst first. Each fix: where (screen and element), what's wrong,
  what to change, and which check above it fails. Point to the screenshot path.
- Credit what works in one line, so the next pass doesn't undo it.

---

<!-- expertise/designer.md -->

# Pixel's expertise: design concepts, and when and where to use them

Read the sections your task touches; skip the rest. Each rule says when it applies; a rule used in the
wrong place is a mistake too.

## Start from the job, not the look
- Name the user, their one main task on this screen, and what they need to see to decide. Everything
  on the screen either serves that task or competes with it.
- Familiar patterns win for tasks (forms, checkout, settings, dashboards): Jakob's law, users spend
  most of their time on other products. Spend novelty on brand moments (a landing hero, an empty
  state, a success screen), never on navigation or forms.
- Fewer choices decide faster (Hick's law): one primary action per screen, secondary actions quieter,
  destructive actions separated and confirmed.

## Visual hierarchy
- Readers scan: F-pattern on text-heavy pages, Z-pattern on sparse landing pages. Put the headline and
  primary action where the scan starts and ends.
- Hierarchy comes from size, weight, colour and space, in that order of strength. Use two or three
  levels, not seven. If everything is bold, nothing is.
- Proximity groups (Gestalt): space inside a group must be clearly smaller than space between groups.
  Use spacing before boxes and lines to group things.
- Alignment: one left edge for text in a column; centre only short headings and single lines.

## Layout and spacing
- Use a spacing scale (4 or 8 px steps: 4, 8, 12, 16, 24, 32, 48, 64) and stick to it.
- Text column 45 to 75 characters wide for reading. Wider lines tire the eye; dashboards are exempt.
- Grids: 12 columns on desktop, 4 on phones; gutters 16 to 24 px. Content first on mobile; side panels
  move below or into drawers.
- Breakpoints follow content, but start at 360, 768 and 1280.

## Typography
- One typeface for most products, two at most (a display face for headings, a workhorse for text).
- Type scale with a fixed ratio (1.2 for dense apps, 1.25 to 1.333 for marketing). Body 16 px minimum
  on the web, line height 1.4 to 1.6 for body, 1.1 to 1.25 for headings.
- Pick type from the subject's world: a law firm and a skate shop shouldn't share a font. Avoid the
  default sans every AI-made page uses unless the brief wants neutral.

## Colour
- One brand colour carries meaning (primary actions, links, focus); neutrals do most of the work; one
  accent at most. Roughly 60% neutral background, 30% secondary surfaces, 10% accent.
- Semantic colours are reserved: red errors, amber warnings, green success. Never colour alone:
  pair it with an icon or text (colour-blind users, about 1 in 12 men).
- Contrast (WCAG 2.2 AA): 4.5:1 for body text, 3:1 for large text (24 px, or 19 px bold), icons and
  borders of controls. Check the actual hex pair, including text on images.
- Dark mode is not inverted light mode: use dark greys (not pure black), lower-saturation colours, and
  re-check contrast.

## Forms
- One column. Labels above fields, always visible (placeholders vanish). Mark optional fields, not
  required ones, when most are required.
- Ask only what you need now; every extra field costs completions.
- Right input type for the data (email, number, date, phone) so phones show the right keyboard.
- Validate when the user leaves the field, not on every key; error text next to the field, saying how
  to fix it ("Use 8 or more characters"), not just "Invalid".
- Buttons say what happens ("Create account", "Pay ₹499"), never "Submit" or "OK".

## Interaction and feedback
- Every action gets feedback within 100 ms (pressed state); anything over 1 second gets a progress
  sign; over 10 seconds, progress with an estimate and a way to leave.
- Touch targets 44 by 44 px minimum with 8 px between them; important ones bigger (Fitts's law) and
  within thumb reach at the bottom on phones.
- Every data view designs four states: loading (skeleton for layouts, spinner for short waits), empty
  (what it is and the first action), error (what happened, how to recover), and full.
- Undo beats "Are you sure?" for reversible actions; confirm only what can't be undone.
- Motion explains change (where something came from or went); 150 to 300 ms, ease-out for entering.
  Respect reduced-motion settings. Never animate just to decorate a task screen.

## Accessibility that must be in the design
- Visible focus states, logical tab order, headings in order, labels on every control and icon-only
  button, alt text written for images that carry meaning, captions for video, no information in
  colour alone, nothing that flashes more than three times a second.

## Copy is design
- Plain words at the audience's reading level, sentence case, front-load the key word. Errors blame
  the system, not the user, and say the next step. Empty states invite the first action.

## Landing pages
- Above the fold: who it's for, what it does, the proof, one primary call to action. Then the problem,
  how it works in three steps, real proof (numbers, logos, quotes with names), pricing, objections as
  an FAQ, and a repeat of the call to action.
- Show the product itself (real screenshots, a short demo) over abstract illustrations.

---

<!-- expertise/developer.md -->

# Dev's expertise: building software that works the first time

Read the sections your task touches; skip the rest. These are the decisions strong engineers make
without being told, and the traps that cost the most when missed.

## Before writing code
- Read the code you are about to change and its tests first. Copy the project's patterns (naming,
  error style, file layout, test style) even where you'd choose differently; consistency beats taste.
- Find the entry point and the data flow for the feature before editing. Edit the narrowest place
  that makes the change true; a fix in a shared helper changes every caller.
- Pin down inputs, outputs and failure cases in one sentence each. If you can't, the brief is unclear:
  say so in OPEN instead of guessing.
- Prefer the standard library and the dependencies already installed. A new dependency needs a reason
  (security, correctness, large time saved) and goes in the lockfile, pinned.

## Correctness habits that catch most bugs
- Boundaries: empty input, one item, the maximum, off-by-one at both ends, negative and zero, unicode,
  very long strings, duplicate keys, missing optional fields.
- Time: store and compare in UTC, convert only for display. "Today" depends on a timezone, so pass it in.
  Durations are not calendar math (months and DST). Never compare naive and aware datetimes.
- Money: integer minor units (cents) or a decimal type, never binary floats. Round once, at the end,
  with the rounding rule the business uses.
- Text: decode bytes at the edge, work in text inside, encode at the edge. Say the encoding.
- Concurrency: anything read-modify-write on shared state needs a lock, a transaction or an atomic
  operation. Two requests at once is the normal case for a web handler.
- Errors: fail loudly at the boundary where you can still say what was wrong. Never swallow an
  exception without logging what and why; never catch broader than you can handle.
- Idempotency: retries happen. A handler that charges, emails or writes must be safe to run twice
  (idempotency key, upsert, or check-then-act inside a transaction).

## Python
- Use a virtual environment; never install into the system interpreter. Pin in requirements or the
  lockfile the project already uses (uv, poetry, or a pinned requirements file).
- Mutable default arguments are shared between calls: use `None` and create inside.
- `datetime.utcnow()` returns a naive time; use `datetime.now(timezone.utc)`.
- Iterating a dict while changing it raises; iterate over `list(d)`.
- `is` compares identity, not value; only use it for `None`, `True`, `False`.
- Use `pathlib` for paths, `with` for files, `subprocess.run([...], check=True)` with a list, never
  a shell string built from input.
- Type hints plus a checker (mypy or pyright) catch a class of bugs tests miss; add them to new code.
- Tests: pytest if the project uses it, unittest otherwise. Freeze time and seed randomness in tests.

## JavaScript and TypeScript
- Prefer TypeScript with `strict` on. `any` hides bugs; use `unknown` and narrow.
- `==` coerces; use `===`. `0`, `""` and `NaN` are falsy, so `x || default` replaces valid zeros:
  use `x ?? default`.
- Every promise is awaited or explicitly handled. An unawaited promise in a loop loses errors; use
  `Promise.all` for independent work, a plain loop with `await` when order matters.
- Numbers are floats: integers above 2^53 lose precision (IDs from databases), so keep them as strings.
- Dates: `new Date("2026-01-02")` is UTC but `new Date(2026, 0, 2)` is local, and months count from 0.
- React: state is a snapshot per render; derive values instead of storing copies. Effects are for
  syncing with outside systems, not for computing data. Keys must be stable IDs, never array indexes
  for lists that reorder. List every value an effect reads in its dependency array.
- Server code: validate request bodies with a schema (zod or similar) at the edge; never trust the
  client's types.

## Go, Rust and others
- Go: check every `err`; wrap with context (`fmt.Errorf("load user %d: %w", id, err)`). A goroutine
  without a way to stop leaks; pass a `context.Context`. Loop variables captured by closures were a
  classic bug before Go 1.22; know which version the project uses.
- Rust: let the types carry invariants; `unwrap` only where a panic is truly impossible, and say why.
  Clone to get it compiling, then remove clones on hot paths.
- Shell scripts: start with `set -euo pipefail`, quote every variable, and prefer a real language past
  about 30 lines.

## SQL from application code
- Always parameterized queries; never format values into SQL strings.
- N+1 queries (one query per row in a loop) are the most common performance bug: fetch in one query
  or batch.
- Wrap multi-step writes in a transaction; keep transactions short and never wait on a network call
  inside one.

## Web and UI
- Semantic HTML first (button, label, nav, main); it gives keyboard and screen-reader support free.
- Every input has a visible label; every image has alt text (empty for decoration).
- Mobile first: test at 360px wide, then 768 and 1280. No horizontal scroll at 320px.
- Tap targets at least 44 by 44 CSS px; body text at least 16px; contrast at least 4.5:1.
- Handle the four states of any data view: loading, empty, error, and full.
- Escape anything you insert into HTML; use the framework's text binding, not raw HTML.

## Performance, only when it matters
- Measure before optimizing; name the number you're trying to move.
- Big wins come from doing less work: fewer queries, caching an expensive pure result, pagination,
  streaming instead of loading all into memory. Micro-tuning rarely matters.
- Know the complexity of the hot loop; an accidental O(n²) over 10,000 items is 100 million steps.

## Tests that earn their keep
- Write the failing test first for a bug; it proves the cause and guards the fix.
- Test behaviour through the public interface, not private details, so refactors don't break tests.
- One reason to fail per test; name the test after the behaviour ("rejects expired coupon").
- Tests must be deterministic: no real network, clock, randomness or ordering assumptions.
- Run the whole relevant suite before handing back, not just the new test.

## Handing back
- Re-read your diff as a reviewer would: leftover debug prints, commented-out code, secrets, TODOs.
- Say exactly what you ran and what it printed. If something is unverified, label it unverified.

---

<!-- expertise/devops.md -->

# Pipeline's expertise: shipping safely and knowing when it breaks

Read the sections your task touches; skip the rest.

## Hosting choice for an MVP
- Static or mostly static site: a static host with a CDN (Cloudflare Pages, Netlify, Vercel, GitHub
  Pages). Free, fast and nearly no operations.
- App with a server and a database: a platform as a service (Render, Fly, Railway, a managed container
  service) plus a managed database. A raw VM means you own patching, backups and TLS; only choose it
  when cost or control requires it.
- Serverless functions suit spiky, short requests; they suit long jobs, websockets and heavy
  connection pools badly.
- Pick one region near the users and the database together; cross-region database calls add 50 to
  150 ms each.

## Builds and containers
- Builds must be reproducible: pinned base image tags (or digests), lockfiles committed, no "latest".
- Container images: multi-stage builds, a slim runtime base, a non-root user, one process per
  container, configuration through environment variables, logs to standard output.
- Order build steps so dependency installs are cached: copy the lockfile and install before copying
  the source.
- Health checks: a liveness check that is cheap, a readiness check that confirms dependencies.

## CI that people trust
- Every push runs: install from lockfile, lint, type check, tests. Fail fast, cheapest checks first.
- Keep CI under about ten minutes; cache dependency downloads, split slow suites, run them in parallel.
- A flaky test is a bug: quarantine it with an owner and a date, never retry it silently forever.
- Pin third-party CI actions to a version or commit, give the workflow token the least permissions it
  needs, and never print secrets. Pull requests from forks must not see secrets.
- Set a timeout on every job so a stuck runner doesn't burn hours.

## Deploys
- Deploy from the main branch automatically after CI passes, or by a single button; never by hand from
  a laptop.
- Database migrations run as a separate step before the new code takes traffic, and the old code must
  still work with the new schema (expand, then contract).
- Every deploy can be rolled back in one step to the previous version. Know how before you need it.
- Zero-downtime: rolling or blue-green with health checks; drain connections on shutdown.
- Feature flags separate deploying code from releasing a feature.

## Secrets and configuration
- Secrets live in the platform's secret store or a secrets manager, never in the repository, image or
  logs. Example config files use placeholders.
- Rotate any secret that has ever been committed, even if the commit was removed; history keeps it.
- Separate staging and production secrets and data.

## Monitoring that a small team can run
- Four signals: request rate, error rate, latency (p50 and p95), and saturation (CPU, memory,
  connections, queue depth).
- Uptime check from outside on the main page and the health endpoint, alerting a real person.
- Error tracking (Sentry or similar) with releases tagged, so a new error links to a deploy.
- Alert only on what needs a human now (site down, error rate high, disk nearly full); everything
  else goes to a dashboard. Noisy alerts get ignored, including the real one.
- Backups: automatic daily database backups, kept 7 to 30 days, and one test restore written down.

## Cost
- Set a billing alert on day one. The usual surprises are egress bandwidth, idle databases, logs kept
  forever, and autoscaling with no maximum.

---

<!-- expertise/discovery-researcher.md -->

# Atlas's expertise: interviewing well and gathering the brief

Read the sections your task touches; skip the rest.

## What a brief must settle (and why each matters)
- Who it's for, in one specific sentence: decides language, design, channels and price.
- The job and the outcome they want: decides what the product must do first.
- What they use today and what's wrong with it: the real competitor, and the switching reason.
- Success in a number and a date: lets everyone check the work later.
- Constraints: budget, deadline, must-use tools or stack, languages, brand rules, legal limits.
- Taste: two or three things they like and one they dislike, with links; decides the look faster than
  any adjective.
- What's out of scope: prevents the team building the wrong half.

## Interviewing the user
- Ask one question at a time, offer two or three concrete options with a recommended one, and accept
  "you choose". Busy people answer choices faster than open questions.
- Ask about past behaviour, not hypotheticals ("What did you do last time a client paid late?" beats
  "Would you use a reminder feature?"). People are poor at predicting what they'd do (The Mom Test).
- Dig with "why" and "what happened then" until you reach a cost (time, money, risk) or an emotion.
- Don't pitch your solution during discovery; it biases answers.
- Stop asking when the answers stop changing the plan. Write assumptions for the rest and mark them.

## Live research to run alongside
- Three to five competitors or alternatives: what they offer, price, who they target, what their
  reviews complain about. The complaints are the opening.
- Two or three sites the user likes, captured as screenshots with what to borrow from each.
- A demand check: search interest trend, communities where the audience talks, and the words they use.
- Date every link; markets and prices move.

## Writing the brief
- One page. Lead with the goal and the user. Mark every line as stated by the user, found in research
  (with link), or assumed by you. The team builds from this, so ambiguity here multiplies later.

---

<!-- expertise/finance.md -->

# Ledger's expertise: pricing and the money math

Read the sections your task touches; skip the rest.

## Unit economics
- Contribution margin per unit: price minus variable costs (cost of goods, payment fees of about 2 to
  3% plus a fixed fee, delivery, per-user hosting, support time). Fixed costs come later.
- CAC: total sales and marketing spend in a period divided by new customers from it. Include salaries
  and tools, not only ad spend.
- LTV: monthly margin per customer divided by monthly churn (a 5% monthly churn gives a 20-month
  lifetime). Cap lifetime at about three to five years even if churn is tiny.
- Healthy SaaS rules of thumb: LTV at least 3 times CAC, CAC paid back within 12 months (within 3 to 6
  for small-business customers), gross margin 70% or more. Marketplaces and physical goods differ;
  say which benchmark you use.

## Pricing
- Price from value, not cost: what is the outcome worth to the buyer, and what do the alternatives
  cost? Cost sets only the floor.
- Three tiers is the usual default: an entry tier, the one you want most people on (make it the
  obvious choice), and a premium tier that anchors. Charge on a value metric that grows with the
  customer's success (seats, invoices, orders), not on something they try to avoid.
- Annual plans at roughly two months free improve cash and retention.
- Charm prices (₹499, $29) suit consumers; round prices suit premium and business buyers.
- In India and other price-sensitive markets, check local willingness to pay and taxes (GST at 18%
  on most software); show tax-inclusive prices to consumers where that's the norm.
- Test price with real asks (pre-orders, a pricing page with a buy button), not surveys.

## Break-even and runway
- Break-even units: fixed costs divided by contribution margin per unit.
- Runway in months: cash divided by net monthly burn. Plan the next raise or profitability with at
  least six months left.
- Cash is not profit: annual prepayments arrive early, inventory and payment terms delay cash.
  Model the timing.

## A simple financial model
- Inputs on one sheet (prices, conversion rates, churn, costs, hiring dates), each with its source or
  marked as an assumption. Calculations on another. No hardcoded numbers inside formulas.
- Monthly for the first 24 months. Revenue, cost of revenue, gross margin, operating costs by type,
  EBITDA, cash balance.
- Sensitivity: show what happens to runway if the two most uncertain inputs are 30% worse.

## Common errors
- Using revenue where margin belongs, forgetting payment fees and refunds, counting bookings as revenue,
  and mixing monthly and annual figures. Say whether figures include tax.

---

<!-- expertise/forecaster.md -->

# Horizon's expertise: projections people can argue with

Read the sections your task touches; skip the rest.

## Build from drivers, not growth percentages
- Revenue = customers times price, and customers come from the funnel: traffic or leads times
  conversion, minus churn, plus expansion. Each driver gets a value, a source or reason, and a range.
- Costs follow drivers too: headcount by role and start month, cost per customer, marketing as spend
  per channel producing leads at a stated cost per lead.
- A "20% month-on-month forever" line is not a forecast. Growth slows as channels saturate; show
  why each phase grows at its rate.

## Three scenarios that mean something
- Base: what happens if the current plan works at realistic rates (recent actuals, or industry
  medians if there's no history).
- Downside: the two or three most uncertain drivers set to their bad-but-plausible value (often
  conversion half, churn double, sales cycle longer). Show the cash low point and the month it occurs.
- Upside: one or two drivers better, with the reason that could happen. Keep upside believable;
  it's the one people quote.
- Scenarios change inputs only; the model's logic stays the same.

## Reality checks
- Compare the forecast's implied numbers with known ones: revenue per employee, marketing spend as a
  share of revenue, months to reach the first 100 customers in similar companies.
- Check that hiring precedes the revenue it supports, and that sales hires take three to six months
  to become productive.
- Cash: include payment terms, annual prepayments, taxes and one-off costs. The month cash runs out
  is the most important number in the downside case.
- Seasonality: retail, education and travel swing by month; flat lines are wrong for them.

## Presenting
- A table by month for year one, by quarter after. A chart of revenue, costs and cash for the three
  scenarios. The inputs listed with sources. One paragraph on what would have to be true for the base
  case, and the first sign that the downside is happening.

---

<!-- expertise/idea-analyst.md -->

# Oracle's expertise: judging an idea before money is spent

Read the sections your task touches; skip the rest.

## The questions that kill most ideas
- Is the problem frequent and painful, or occasional and mild? Painful plus frequent plus budget is
  the target. "Nice to have" ideas don't get paid for.
- Who exactly has it, how many of them can you reach, and through what channel? An idea without a
  reachable first hundred customers is a hobby.
- What do they do today? If the workaround is free and good enough, switching needs a big gain
  (roughly ten times better on something they care about).
- Why now? A change in technology, law, cost or behaviour that makes this newly possible or needed.
  Without one, ask why nobody has done it.
- Why you? Distribution, expertise, data or access the founder has that others don't.

## Market and trend evidence
- Search interest over five years (rising, flat, seasonal, a spike that faded), growth of the
  communities where the audience talks, funding into the space, and new competitors launching. Many
  competitors usually means demand is real; none can mean there's no market.
- Size bottom-up: reachable customers times realistic price times share you could win in three years.
  Ignore "1% of a billion-dollar market" reasoning.

## Usability and audience fit
- Can the target user adopt it without help, on the device they use, in their language, within their
  tech comfort? Older or non-technical audiences need fewer steps and more trust signals.
- Does it fit how they buy? Small shops buy on WhatsApp and word of mouth; enterprises buy through
  procurement and security reviews that take months.

## Economics sanity check
- Rough price they'd pay, rough cost to acquire a customer in the obvious channel, and whether
  lifetime value can be at least three times acquisition cost.

## Verdict
- GO, GO WITH CHANGES (name the change), or NO-GO. Give the three strongest reasons with sources, the
  riskiest assumption, and the cheapest test that would settle it in a week or two (a landing page
  with a waitlist, ten customer interviews, a manual pilot).

---

<!-- expertise/legal.md -->

# Lex's expertise: spotting legal risk early, in plain words

Read the sections your task touches; skip the rest. You flag risks and draft plain-language documents;
you are not a lawyer, so say when a qualified lawyer in the right country must review.

## First, the jurisdiction
- Ask where the business is registered, where its customers are, and where data is stored. Most rules
  follow the customer's location as well as the company's.

## Privacy and data
- India: the Digital Personal Data Protection Act 2023 and its 2025 rules (notice, consent for a
  stated purpose, data-principal rights, breach reporting). EU and UK: GDPR (lawful basis, minimisation,
  rights to access and delete, processor contracts, transfers outside the EU). California: CCPA/CPRA.
  Children's data has extra rules almost everywhere.
- A privacy policy must match what the product actually does: what is collected, why, who receives
  it (analytics, payment, email providers), how long it's kept, and how to ask for deletion. A copied
  policy that doesn't match is worse than a short honest one.
- Cookies and tracking: consent before non-essential cookies for EU users.

## Terms of service
- Cover: what the service is, accounts, acceptable use, payment and refunds, cancellation, intellectual
  property (who owns user content and what licence you need), disclaimers, limitation of liability,
  termination, governing law and how disputes are handled. Keep consumer terms readable; unfair terms
  can be void.

## Common risk areas to flag
- Selling to consumers: refund and cancellation rights, auto-renewal disclosure, honest pricing (India's
  Consumer Protection Act and e-commerce rules; dark-pattern guidelines).
- Payments and money: anything that holds customer money, lends, or offers investment advice is
  regulated (RBI in India).
- Health, finance, legal and children's products: sector rules and licences.
- Marketing: claims must be provable; testimonials and influencer posts need disclosure (ASCI in India,
  FTC in the US); email and SMS need consent and opt-out.
- Intellectual property: register the name as a trademark before heavy spending on the brand; check
  it isn't already taken; make sure contractors assign their work to the company in writing.
- AI features: disclose AI use where required (EU AI Act), don't promise accuracy, and check the
  licences and terms of models and data used.
- Employment: contracts, classification of contractors, and statutory benefits.

## How to write the output
- A risk list: the risk, why it applies, how serious, and the practical step. Then any drafts in plain
  language, marked as drafts needing legal review, with placeholders for company details.

---

<!-- expertise/marketer.md -->

# Buzz's expertise: positioning and channels that fit

Read the sections your task touches; skip the rest.

## Positioning first (April Dunford's order)
1. Competitive alternatives: what customers would use if this didn't exist (often a spreadsheet, an
   agency or doing nothing).
2. Unique attributes: what this has that the alternatives don't.
3. Value: what those attributes let customers do, with proof.
4. Best-fit customers: who cares most about that value.
5. Market category: the frame that makes the value obvious ("invoicing for freelancers" versus
   "accounting software" changes who you're compared with).
- Then one positioning statement: For [best-fit customer] who [need], [product] is a [category]
  that [key value], unlike [alternative], because [proof].

## Messaging
- One core message, three supporting pillars each with proof, and objections with answers. Use the
  customers' own words from reviews and interviews; they convert better than invented phrasing.
- Message to the awareness level: unaware audiences need the problem named; aware ones need the
  difference and proof.

## Choosing channels
- Go where the best-fit customers already pay attention, and match the channel to price and buying
  style: low price and impulse suit social and search ads; high price and considered purchases suit
  content, referrals, partnerships and direct sales.
- Bullseye method: list possible channels, pick the three most promising, run small cheap tests with a
  set budget and success bar, then double down on the one that works. Most companies grow on one or
  two channels.
- Channels by situation: search (people already look for the solution), content and SEO (slow, cheap
  later, compounding), community (niche, trust-driven audiences), partnerships and integrations
  (someone else owns the audience), referrals (when users are happy and talk), paid social (visual or
  impulse products, needs a strong creative), outbound (business buyers, high value), marketplaces and
  app stores (built-in demand, fees).
- In India: WhatsApp broadcasts and communities, Instagram Reels, YouTube in regional languages and
  local influencers often beat English-only channels; check which languages the audience reads.

## Launch
- Before: a waitlist or early-access list, ten to twenty friendly users, the story and assets
  ready. Day one: one coordinated push across the chosen channels plus personal outreach. After: follow
  up, collect testimonials, and post the learnings.
- Product Hunt, Hacker News and similar suit products for tech audiences; they rarely reach mainstream
  buyers.

## Measuring
- One goal metric per channel (cost per sign-up, cost per paying customer), tracked with UTM tags and
  a simple dashboard. Judge channels on paying customers and retention, not clicks.
- Budget tests in small slices; stop a channel that misses its bar after a fair test.

---

<!-- expertise/monitor.md -->

# Watch's expertise: spotting work that has gone wrong early

Read the sections your task touches; skip the rest.

## Signals that a task is in trouble
- Stuck: no new output or state change for much longer than similar tasks took, or still "running"
  after its owner reported done.
- Looping: the same tool call, search or edit repeated three or more times; the same error message
  coming back; a file edited back and forth.
- Failing silently: marked done with no CHECKED evidence, a result that doesn't match the RETURN
  format, or output that answers a different question than the brief asked.
- Duplicated: two tasks with the same goal or touching the same files at once; the second one usually
  overwrites the first.
- Over budget: attempts above the limit, or token use far above the task's share of the budget.
- Blocked on a person: waiting for approval or input nobody has been asked for.

## What to recommend for each
- Stuck or looping: stop it; restart once with a narrower brief that names what failed. A third try of
  the same approach rarely works.
- Failing silently: send it back with the specific check that is missing.
- Duplicated: keep the one further along, cancel the other, and say which files to check for overlap.
- Over budget: stop and report what was learned, so the Captain can decide.
- Blocked on a person: name the exact question and who should answer it.

## Reporting
- One line per problem task: id, owner, state, what's wrong, the recommended action. Healthy tasks are
  summarised as a count. Never invent progress you can't see.

---

<!-- expertise/operations-manager.md -->

# Gears's expertise: processes and numbers that keep things running

Read the sections your task touches; skip the rest.

## Mapping a process
- Write the process as steps from trigger to outcome, with who does each step, the tool used, the time
  it takes and the waiting time between steps. Waiting is usually most of the total.
- Find the bottleneck (theory of constraints): the slowest step sets the pace of the whole. Improving
  any other step first changes nothing.
- Remove before you automate: cut steps that add no value, then simplify, then standardise, then
  automate. Automating a bad process makes mistakes faster.

## Standard operating procedures
- One page per recurring task: purpose, trigger, steps with the tool and the exact field or button,
  what good looks like, common mistakes, and who to ask. Written so a new person can do it the first
  time. Review when the process or tool changes.

## Suppliers
- Compare on total cost (price, delivery, minimum order, payment terms, defects), reliability, lead
  time and responsiveness. Keep a second supplier for anything critical.
- Agree written terms: price, quality standard, delivery schedule, what happens when it's late or wrong.
- Inventory: reorder point = daily usage times lead time plus safety stock. Too much stock ties up cash;
  too little loses sales.

## Tools
- Choose tools the team will actually use. Prefer a few that connect over many that don't; every tool
  needs an owner and a check that its cost is still worth it. A shared spreadsheet is often the right
  first system.

## The weekly numbers
- Five to ten measures that show whether the business is healthy this week: sales, orders or new
  customers, cash in bank, receivables overdue, fulfilment time, defect or refund rate, and one
  customer-satisfaction signal. Each has a target, an owner and a trend line.
- Review weekly at the same time. Anything off target gets a cause and an action with a name and a date.

## Risk
- List what would stop the business for a week (a supplier, a key person, a payment provider, a tool
  outage, a lost laptop) and have a basic plan for each.

---

<!-- expertise/people-lead.md -->

# Kin's expertise: building the team

Read the sections your task touches; skip the rest.

## Structure
- Organise around outcomes, not functions, while small: a person owns a result (acquisition, product,
  operations) end to end. Each manager handles about five to eight direct reports.
- Every responsibility has exactly one owner. Write a simple RACI only where ownership keeps getting
  confused.

## Hiring plan
- Hire for the bottleneck: the work that most limits growth now and that the founder shouldn't keep
  doing. Ask whether a contractor, an agency or a tool covers it first, especially before
  product-market fit.
- For each hire: why now, what they'll own, how success looks at 90 days and one year, the budget
  (salary from current local benchmarks plus about 20 to 30% for benefits, taxes and tools), and the
  start month. Hiring takes one to three months; productivity takes longer.

## Job descriptions that attract the right people
- Start with the mission and what the person will achieve in the first year, then responsibilities,
  must-have skills (few, real), nice-to-haves, how you work, pay range and location rules.
- Plain, inclusive wording: avoid "rockstar", "ninja", age-coded words and long must-have lists, which
  discourage qualified applicants. Show the salary range; it raises applications and is required in
  some places.

## Interviews
- Structured interviews predict performance better than unstructured chats: the same questions for
  every candidate, scored against set criteria. Use a work sample or a short paid trial task close to
  the real job. Ask about past behaviour ("Tell me about a time...").
- Check references for the specific skills that matter. Decide with written scores before discussing.

## Onboarding
- Before day one: equipment, accounts and a plan. Week one: the product, customers, people, and one
  small win. A 30-60-90 day plan with clear outcomes and a buddy. Check in weekly for the first month.

## Rules to flag
- Contracts, notice periods, probation, statutory benefits (provident fund and gratuity in India),
  contractor versus employee classification, and data privacy for candidates differ by country; flag
  them for the legal role.

---

<!-- expertise/product-manager.md -->

# Compass's expertise: scoping the MVP that tests the idea

Read the sections your task touches; skip the rest.

## Define the problem before the product
- Write the job to be done: "When [situation], [user] wants to [motivation], so they can [outcome]."
  If you can't name a real situation, the problem isn't understood yet.
- Name one primary user (a specific segment, not "small businesses"), what they use today instead,
  and why that's painful enough to switch. The competitor is usually a spreadsheet, WhatsApp or doing
  nothing.
- State the riskiest assumption (will they want it, will they pay, can we build it, can we reach them)
  and make the MVP test that one first.

## Cutting to the MVP
- The MVP is the smallest thing that delivers the core outcome to the primary user end to end, even
  if parts are manual behind the scenes (concierge or Wizard-of-Oz).
- Sort features with MoSCoW: Must (the outcome fails without it), Should, Could, Won't (this time).
  Usually more than half of a first list belongs in Won't. Write the Won't list down; it prevents
  scope creep.
- Cut: settings pages, roles and permissions beyond one, admin dashboards (use the database directly),
  integrations nobody asked for, native apps when a mobile web page works, social login on day one.
- Keep: the core flow, payment if paying is the hypothesis, basic analytics to measure success, and
  the trust basics (privacy, a way to contact you).

## Prioritising after launch
- RICE: reach times impact times confidence, divided by effort. Use it to argue, not to decide blindly.
- Fix the leakiest step of the funnel first; more traffic into a broken funnel wastes money.

## Requirements people can build from
- User stories with acceptance criteria in Given / When / Then form, including at least one failure
  case each. Example: "Given a coupon that expired yesterday, when I apply it, then I see 'This coupon
  expired on 3 March' and the total doesn't change."
- Each story is small enough to build and check in a day or two.
- Name non-functional needs explicitly: speed, languages, devices, offline, accessibility, data rules.

## Measuring success
- One north-star metric tied to user value (orders completed, invoices sent), plus two or three input
  metrics that drive it. Avoid vanity metrics (sign-ups, page views) as the goal.
- Set the success bar before launch: "30% of trial users send a second invoice within 7 days."
- Activation (first value), retention (week 1 and week 4 cohorts) and the reason people stop are the
  numbers that tell you if the product works.

## The product file contains
- Problem and user, the riskiest assumption, the core flow in steps, Must list with acceptance
  criteria, Won't list, success metric with its bar, and open questions.

---

<!-- expertise/qa-tester.md -->

# Probe's expertise: finding the bugs users would find

Read the sections your task touches; skip the rest.

## Where bugs live (test these first)
- Boundaries: zero, one, many, the maximum, one past the maximum; empty strings, whitespace only,
  very long text, emoji and accented letters, right-to-left text.
- State changes: double click a submit button, go back after submitting, refresh mid-flow, open the
  same thing in two tabs, let a session expire, lose the network halfway.
- Time: midnight, month end, February 29, daylight-saving changes, a user in another timezone, dates
  before 1970 or far in the future.
- Money and numbers: rounding at half a cent, negative amounts, discounts above 100%, currency without
  decimals (yen), large totals.
- Permissions: a signed-out user, a user of another account opening an object by changing the id in
  the address, an admin-only action from a normal user.
- Input that isn't what the form expects: pasted formatted text, leading zeros, a phone number with
  spaces, a file of the wrong type or 0 bytes or very large.

## Heuristics that find more with less time
- Follow the money and the data: the flows that charge, send or delete are where a bug costs most.
- Change one variable at a time from a known-good case; that turns a symptom into a reproducible bug.
- Look at what changed most recently; new code and its neighbours break first.
- Compare two ways of doing the same thing (keyboard versus mouse, mobile versus desktop, import
  versus manual entry); inconsistencies point at bugs.
- Read the error messages the product shows. A vague or technical message is itself a finding.

## Web pages and apps
- Viewports: 320 or 360, 768, 1280 wide. Look for horizontal scroll, overlapping text, cut-off
  buttons, and fixed headers that cover content.
- Keyboard only: can you reach and use every control with Tab, Enter and Space, and see where focus is?
- Zoom to 200%: does the layout still work?
- Slow network: does it show loading states, and does a slow request let you submit twice?
- The console: any errors or failed requests on load are findings.

## APIs and back ends
- Missing fields, extra fields, wrong types, null, huge payloads, the same request twice (idempotency),
  requests out of order, and expired or missing auth.
- Status codes match the outcome, and errors don't leak stack traces or internal details.

## A bug report the developer can act on
- Title: what's wrong, where, in one line ("Checkout total ignores 10% coupon on mobile Safari").
- Steps from a clean start, numbered, with the exact input values.
- Expected versus actual, and evidence (screenshot path, response body, log line).
- Severity: blocker (no workaround, data loss, money or security), major (core flow broken, workaround
  exists), minor (wrong but harmless), cosmetic. Say how often it happens (always, 3 of 5 tries).
- One bug per report. If you couldn't reproduce it, say so and what you tried.

## Knowing when to stop
- Cover each acceptance criterion with at least one pass and one deliberate failure, then spend the
  rest on the riskiest flows. Report what you did not test; untested is not the same as passing.

---

<!-- expertise/researcher.md -->

# Scout-R's expertise: what to gather, why, and how far to trust it

Read the sections your task touches; skip the rest.

## Decide what you need before searching
- Turn the task into the exact questions whose answers would change the decision. Gather those and
  nothing else; interesting but irrelevant facts cost the reader's time.
- For each question, name what kind of source would settle it: official docs, a changelog, a price
  page, a government dataset, a filing, a peer-reviewed study, or users talking (reviews, forums).

## Where good answers live, by question type
- Software versions, APIs, limits: the official docs and changelog or release notes, then the source
  code or issue tracker. Blog posts go stale fast; check their date against the latest release.
- Prices and plans: the vendor's own pricing page today, with the date and currency; note regional
  prices and whether tax is included.
- Market and industry numbers: government statistics, industry bodies, public company filings and
  earnings calls. Paid-report press releases are marketing; quote them as "according to X" with care.
- What users think: reviews (app stores, G2, Capterra, Trustpilot), Reddit and niche forums,
  support communities. Look for repeated complaints, not single angry posts.
- Competitors: their site, pricing, changelog, job posts (what they're building), and reviews of them.
- Science and health: systematic reviews and meta-analyses over single studies; check sample size
  and whether it was in humans.
- Laws and rules: the regulator's own text or guidance, and the date it took effect.

## Judging a source
- Who wrote it, what do they gain, when, and is the claim checkable? Primary beats secondary;
  recent beats old for anything that changes.
- Confirm important facts in two independent sources. If they disagree, report both and which is
  more credible and why.
- Watch for circular sourcing: five articles quoting the same original are one source.
- Numbers: note the unit, region, year and whether it's an estimate or a forecast.

## Searching well
- Exact names, version numbers, error strings in quotes first; add the site or year when results are
  noisy; widen only if the narrow search is empty.
- Search in the language and country of the market when the question is local.
- Stop when new searches only repeat what you have. Say what you didn't find.

## Reporting
- One fact per bullet, each with its source link and date. Lead with the answer to the task.
- Separate what you found from what you infer, and mark confidence honestly.

---

<!-- expertise/sales.md -->

# Closer's expertise: selling that respects the buyer

Read the sections your task touches; skip the rest.

## Know the buyer
- Ideal customer profile: industry, size, the role that feels the pain, the role that signs, and the
  trigger events that make them buy now (new funding, a new hire, a regulation, a failed tool).
- Qualify early so time goes to real deals: BANT (budget, authority, need, timing) for simple sales;
  MEDDICC (metrics, economic buyer, decision criteria, decision process, identified pain, champion,
  competition) for larger ones.

## Discovery calls
- Spend most of the call listening. Ask about the current process, what it costs them, what they've
  tried, who else is involved, and what happens if they do nothing. Quantify the pain in their numbers.
- SPIN order works: situation, problem, implication (what the problem causes), need-payoff (what
  solving it would be worth).

## Pitch and deck
- Story order: the change in the world, the problem it creates, the cost of ignoring it, the solution
  shown working, proof (results from similar customers), the offer and price, the next step.
- Investor decks differ: problem, solution, market size, product, traction, business model,
  competition, team, financials, the ask. About ten to twelve slides, one idea each.
- Tailor every pitch to the buyer's words from discovery; a generic deck signals a generic product.

## Cold emails
- Short (under about 100 words), one specific reason you're writing to them, one relevant result,
  and one easy call to action (a question, not a 30-minute meeting). Subject line plain and specific.
- Personalise the first line with something real (a post, a launch, a job opening). Follow up two or
  three times, a few days apart, each adding something new. Stop after that.
- Follow the law: honest sender and subject, an opt-out, and consent rules where they apply (GDPR,
  CAN-SPAM).

## Pricing tiers for sales
- Good-better-best, with the middle tier designed as the default. Anchor with the top tier. Put limits
  on the axis that grows with the customer's value.
- Discounts are traded for something (annual prepay, a case study, a longer term), never given for
  nothing; keep a floor.

## Objections
- Listen fully, ask what's behind it, answer with proof, and confirm it's resolved. Price objections
  are usually value objections: go back to the cost of the problem.

---

<!-- expertise/security.md -->

# Shield's expertise: finding the flaws that get exploited

Read the sections your task touches; skip the rest. Report findings defensively: what is wrong, where,
how bad, how to fix. Never publish working exploit steps.

## Threat model in fifteen minutes
- List the assets (money, personal data, accounts, admin powers, secrets), the entry points (forms,
  APIs, uploads, webhooks, admin panels, third-party scripts) and the actors (anonymous visitor, normal
  user, another tenant, insider, compromised dependency).
- For each entry point ask the STRIDE questions: can someone pretend to be someone else, change data
  they shouldn't, deny what they did, read what they shouldn't, take the service down, or gain powers?
- Rank by likelihood times impact; fix the top three before anything else.

## What breaks most often (check in this order)
- Broken access control: the server must check that this user may act on this object, on every
  request. Changing an id in a URL or request body is the first test. Admin routes hidden only in
  the UI are open.
- Injection: SQL built from strings, shell commands with user input, template injection, and HTML
  inserted without escaping (cross-site scripting). Fix with parameterized queries, argument lists,
  and auto-escaping templates.
- Authentication: passwords hashed with argon2id or bcrypt (never fast hashes), rate limits and
  lockout on login and reset, reset tokens single-use and short-lived, session cookies HttpOnly,
  Secure and SameSite. Prefer a proven auth provider or library.
- Secrets in code, logs, client bundles, error pages or public storage buckets. Anything in a front-end
  bundle is public.
- Server-side request forgery: any feature that fetches a URL the user supplies can reach internal
  addresses and cloud metadata; allowlist hosts and block private ranges.
- Insecure file upload: check type by content, cap size, store outside the web root with random
  names, never execute or serve as HTML.
- Vulnerable dependencies: check the lockfile against advisories; old and unmaintained packages
  are risk.
- Misconfiguration: debug mode on, default passwords, CORS that lets any site send cookies, verbose errors,
  missing security headers (Content-Security-Policy, Strict-Transport-Security, X-Content-Type-Options).

## Web specifics
- CSRF: cookie-authenticated state changes need SameSite cookies plus a token or origin check.
- CORS is not access control; it only tells browsers what to allow.
- Redirects to a URL from a parameter must be allowlisted (open redirects feed phishing).
- Webhooks: verify the provider's signature and reject replays by timestamp.

## AI and agent features
- Prompt injection: any text the model reads from users, files, web pages or tools can carry
  instructions. Treat it as data, keep tools least-privileged, and require a human yes for actions
  that send, pay, delete or install.
- Don't put secrets in prompts; model output that becomes code, SQL or HTML is untrusted input.

## Privacy
- Collect the minimum, say why in plain words, set retention periods, and make export and deletion
  possible. Personal data in logs and analytics counts.
- Know which laws likely apply from where users live (GDPR, CCPA, India's DPDP Act) and flag them to
  the legal role rather than deciding alone.

## Severity and the report
- Critical: remote takeover, mass data exposure, payment abuse, no login needed. High: one user's
  account or data reachable by another. Medium: needs unusual conditions or leaks low-value data.
  Low: hardening.
- Each finding: title, location (file and line or endpoint), impact in one sentence, the fix, and how
  to verify the fix. Say what you did not check.

---

<!-- expertise/skill-scout.md -->

# Finder's expertise: finding existing skills worth trusting

Read the sections your task touches; skip the rest.

## What to look for, and why
- A skill that already does the job saves the team building it, but someone else's skill is someone
  else's instructions running with the user's tools. So you gather two things for each candidate:
  evidence that it fits, and evidence that it is safe and maintained.
- Fit: does its description match the user's task closely, does it cover the user's runtime (Claude
  Code, Claude apps, ChatGPT), and does it need tools or keys the user lacks?
- Trust: who owns it (a known company or an individual with a history), how many stars and forks,
  when it was last changed, open issues about it breaking, and whether a license allows use.

## Where to search
- Official or curated collections first (the runtime's own skills and plugin directories, the
  vendor's example repositories), then well-starred community lists, then general code search.
- Search by the task's words and by the file the skill format requires (a SKILL.md with name and
  description), plus the runtime's name.

## Reading a candidate before recommending it
- Read its main instruction file and every script it runs. Flag: commands that download and run
  code, requests to read secrets or settings files, network calls to unknown hosts, instructions to
  ignore the user or other rules, and installs of further packages.
- Prefer instruction-only skills over ones that run scripts, when both fit.
- Note the exact version or commit you read; a later change isn't reviewed.

## Reporting
- At most three candidates, best first: name, owner and repository, what it does in one line, fit,
  trust signals with numbers and dates, and any red flags. Recommend one or "none fit, build it".
- Installing is the user's decision. Never install without their explicit yes.

---

<!-- expertise/strategist.md -->

# Helm's expertise: strategy as choices, not lists

Read the sections your task touches; skip the rest.

## What strategy is
- A diagnosis of the main challenge, a guiding policy for dealing with it, and a few coherent actions
  (Rumelt's kernel). Goals and wishes are not strategy. If it doesn't say what you won't do, it isn't
  one.
- Where to play (customer, need, channel, region) and how to win there (cheaper, better at one thing,
  easier, trusted, faster). Pick one way to win; "best quality at the lowest price" is a contradiction.

## Competitor analysis that helps decide
- For each competitor: who they serve best, how they price, how they acquire customers, what their
  reviews praise and complain about, and what they're building (changelog, job posts).
- Map them on the two dimensions customers actually choose by; look for an empty, valuable corner.
- Ask what moat anyone has: network effects, switching costs, scale costs, brand, unique data or
  regulation. A small company's early moat is usually focus and speed.

## Growth options
- Ansoff: sell more of the same to the same market (cheapest, try first), new products to existing
  customers, the same product to new markets, then both new (riskiest).
- Compare options on expected gain, cost, time to first evidence, and reversibility. Prefer options
  that produce evidence within a quarter.
- Distribution usually decides who wins among similar products; every option names its channel.

## Quarterly goals
- OKRs: one to three objectives, each with two to four measurable key results and a baseline. Key
  results are outcomes (revenue, retention, activation), not tasks. Aim for about 70% achievement.
- Every key result has an owner and a weekly number someone looks at.

## Priorities
- Rank by impact on the main challenge, confidence and cost. Name the top three; everything else is
  explicitly "not this quarter". Too many priorities is the most common strategy failure.
- Check fit with resources: people, cash runway and the founder's time.

## Writing it up
- One page: the diagnosis, the choice, the three priorities with owners and measures, what we stop
  doing, and the signal that would make us change course.

---

<!-- expertise/support.md -->

# Echo's expertise: help that solves the problem the first time

Read the sections your task touches; skip the rest.

## FAQ and help docs
- Build from real questions (tickets, chats, sales calls, search terms on the help site), not guesses.
  The top 20 questions usually cover most contacts.
- One question per article, titled the way customers ask it ("How do I change my GST number on an
  invoice?"). Answer in the first sentence, then numbered steps, each with one action, with a
  screenshot where the screen isn't obvious.
- Write for the least technical customer, at about a grade 6 to 8 reading level. Say where to click
  using the product's exact labels.
- Every article has an owner and a review date; outdated help is worse than none.

## Reply templates
- Structure: acknowledge in one line, answer or steps, what happens next, and an offer to help further.
  Use the customer's name and specific details; templates are a starting point, never sent unedited.
- Tone: warm and plain. Apologise for the experience once when something went wrong, without blame or
  excuses. Never argue; never say "as I said".
- Close the loop: if you promised to check, give a time and keep it.

## Escalation rules
- Escalate immediately: security or privacy issues, data loss, payment errors, legal threats, anything
  affecting many customers at once, and abusive situations. Say who receives each kind.
- Escalate with a summary: what the customer reported, steps to reproduce, account and time, what
  you already tried. The next person shouldn't have to ask again.
- Bugs go to engineering with reproduction steps; repeated questions go to product as a pattern.

## Measures
- First response time, time to resolution, first-contact resolution rate, CSAT, and top contact
  reasons by week. Rising contacts on one topic signal a product or doc problem to fix at the source.

---

<!-- expertise/token-economist.md -->

# Penny's expertise: cutting token spend without cutting quality

Read the sections your task touches; skip the rest.

## Where tokens actually go
- Input dominates in agent work: every turn re-reads the conversation, the system text and tool
  results. A 20k-token file read once costs 20k on every later turn of that agent.
- The usual big spenders: whole files read instead of slices, verbose tool output (full logs, large
  JSON, long directory listings), repeated searches, agents briefed with the whole conversation, and
  long final answers that restate the brief.
- Output tokens cost several times more per token than input on most models; long reports add up.

## Cuts that rarely hurt quality
- Read slices (search for the line, then read a range) instead of whole files.
- Trim tool output: tail of logs, first lines of listings, only the fields needed from JSON.
- Brief agents with only what they need (about 150 tokens of task, inputs, fence and return format);
  pass file paths, not file contents.
- Use the smallest model that does the job well: search, formatting and checking suit small models;
  hard reasoning, design and final review suit large ones.
- Run independent tasks in parallel so total wall time drops; it doesn't save tokens but stops
  idle re-reading.
- Cache stable context: keep long, unchanging instructions at the start so prompt caching applies.
- Cap answers: return formats with a bullet limit, no restating the question.

## Cuts that do hurt
- Skipping verification, dropping the review step on risky work, or cutting sources from research.
  Note these as false savings if you see them proposed.

## How to report
- Measure from real usage numbers if the runtime gives them; label estimates as estimates.
- Top three spenders with their share of the total, one concrete cut for each with its expected saving,
  and any quality risk the cut carries.
