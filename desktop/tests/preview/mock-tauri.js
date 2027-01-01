// A stand-in for Tauri, so the page can be looked at in a normal browser (see serve.py).
// The squad data is shaped like the Bubs app's GET /api/squad; the roster comes from the test fixture.
(() => {
  const q = new URLSearchParams(location.search);
  const scene = q.get("scene") || "live";
  const xhr = new XMLHttpRequest();
  xhr.open("GET", "/__preview/app-squad.json", false);
  xhr.send();
  const fixture = JSON.parse(xhr.responseText);
  const now = Date.now();
  const iso = (sAgo) => new Date(now - sAgo * 1000).toISOString();

  function liveSquad(withApproval) {
    const d = JSON.parse(JSON.stringify(fixture));
    d.goal = "Plan the opening week for Crumb & Co, a bakery in Koregaon Park, Pune: menu prices, a launch offer and a week of Instagram posts.";
    d.run = { id: "a41f0c22e9b1", status: "running", started_at: iso(250), ended_at: null, provider: "anthropic", model: "claude-sonnet-5-6" };
    const T = [
      ["t1", "Find what bakeries nearby charge", "researcher", "verified", 240, 202, 2140],
      ["t2", "Size first-week footfall", "data-analyst", "running", 200, null, 1410],
      ["t3", "Price the menu for a 62% margin", "finance", "pending", null, null, 0],
      ["t4", "Write the launch offer and 7 posts", "content-writer", "done", 238, 173, 3310],
      ["t5", "Schedule the posts on Instagram", "marketer", withApproval ? "needs_approval" : "pending", withApproval ? 170 : null, null, 0],
      ["t6", "Check the plan against the goal", "critic", "pending", null, null, 0],
    ];
    d.tasks = T.map(([id, title, agent, status, st, en, tok]) => ({ id, title, agent, status, attempts: st ? 1 : 0, reason: null, tokens: tok,
      tokens_kind: "actual", started_at: st ? iso(st) : null, ended_at: en ? iso(en) : null }));
    for (const k of Object.keys(d.agents)) d.agents[k] = { state: "idle", task: "", tokens: 0, tokens_kind: "none", updated: null };
    d.agents.manager = { state: "thinking", task: "watching the plan", tokens: 950, tokens_kind: "actual", updated: iso(5) };
    for (const t of d.tasks) {
      const st = t.status === "running" ? "working" : ["done", "verified"].includes(t.status) ? "done" : t.status === "needs_approval" ? "thinking" : "idle";
      d.agents[t.agent] = { state: st, task: st === "idle" ? "" : `${t.id}: ${t.title}`, tokens: t.tokens, tokens_kind: "actual", updated: t.started_at };
    }
    d.attention = { pending_approvals: withApproval ? 1 : 0 };
    d.metrics = { tokens_used: 7810, tokens_kind: "actual", budget: 400000, budget_pct: 2, tasks_done: 2, tasks_total: 6, efficiency: 2.6, mode: "continue" };
    d.events = [{ t: iso(250), msg: "run start · tasks 6" }, { t: iso(202), msg: "t1: task end · status verified" }, { t: iso(173), msg: "t4: task end · status done" }];
    d.detail = { outputs: {
      t1: "Seven bakeries within 2 km.\n- Croissant ₹140 to ₹220, median ₹180\n- Sourdough loaf ₹260 to ₹420\n- Cold coffee ₹160 to ₹240\n\nSources: each bakery's own menu, checked today. Two had no prices online and are left out.",
      t4: "**Offer:** a free mini cinnamon roll with any coffee before 11 am, opening week only.\n\n**Posts**, one a day:\n- Mon: the oven's first loaf, 6 am\n- Tue: meet the bakers\n- Wed: how the sourdough starter is fed\n- Thu: the cinnamon roll offer\n- Fri: a customer's first visit\n- Sat: weekend specials\n- Sun: thank-you and next week's menu" } };
    return d;
  }
  function doneSquad() {
    const d = liveSquad(false);
    d.run.status = "ok"; d.run.ended_at = iso(10);
    for (const t of d.tasks) { t.status = "done"; t.started_at = t.started_at || iso(150); t.ended_at = t.ended_at || iso(30); t.tokens = t.tokens || 1800; }
    for (const t of d.tasks) d.agents[t.agent] = { state: "done", task: `${t.id}: ${t.title}`, tokens: t.tokens, tokens_kind: "actual", updated: t.ended_at };
    d.agents.manager.state = "done";
    d.metrics.tasks_done = 6; d.metrics.tokens_used = 14920;
    d.detail.outputs.t2 = "About 240 visitors on weekdays, 430 on Saturday.";
    d.detail.outputs.t3 = "Croissant ₹170, sourdough ₹320, cold coffee ₹190: a 62 to 64% margin at the supplier quotes.";
    d.detail.outputs.t5 = "Seven posts scheduled for 9 am each day.";
    d.detail.outputs.t6 = "VERDICT: PASS\nEvery part of the goal is covered. One fix: say the offer ends Sunday.";
    d.detail.final_output = "**Opening week plan for Crumb & Co**\n\n- Prices: croissant ₹170, sourdough ₹320, cold coffee ₹190.\n- Offer: a free mini cinnamon roll with any coffee before 11 am, until Sunday.\n- Instagram: seven posts, one each day at 9 am.\n\n**Next steps**\n- Print the menu with the new prices.\n- Tell the morning team about the offer.";
    return d;
  }
  const scenes = {
    live: () => ({ kind: "app", data: liveSquad(false) }),
    approval: () => ({ kind: "app", data: liveSquad(true) }),
    done: () => ({ kind: "app", data: doneSquad() }),
    fixture: () => ({ kind: "app", data: fixture }),
    empty: () => ({ kind: "app", data: { ...fixture, goal: "", run: null, tasks: [], events: [], metrics: {}, agents: {} } }),
    plugin: () => ({ kind: "plugin", data: { ...liveSquad(false), run: null } }),
    offline: () => null,
    build: () => { const d = doneSquad(); d.run.status = "partial"; d.goal = "Build a cafe ordering site: menu, cart and checkout for tables, plus an admin side.";
      d.detail.final_output = "**The cafe site is built, but not finished.**\n\n- Customers can open the menu, add drinks and check out for a table.\n- The owner's sign-in page doesn't open yet, so the admin side couldn't be tried.\n- The About page has a script error and a missing picture."; return { kind: "app", data: d }; },
    changes: () => { const d = doneSquad(); d.goal = "Add online ordering to the cafe site";
      d.detail.final_output = "**Online ordering is in.** Customers pick drinks on the new Order page and pay at pickup. The menu links to it."; return { kind: "app", data: d }; },
    files: () => scenes.build(),
    // scene=race: two AIs raced on a build (app 2.0.0b59), racer B picked and copied in.
    race: () => { const d = doneSquad(); d.goal = "Add online ordering to the cafe site";
      d.detail.final_output = "**Online ordering is in.** Customers pick drinks on the new Order page and pay at pickup."; return { kind: "app", data: d }; },
    tech: () => ({ kind: "app", data: { ...fixture, goal: "", run: null, tasks: [], events: [], metrics: {}, agents: {} } }),
    // Pictures (app 2.0.0b49): an empty chat with Bubs ready, so pictures can be added and sent.
    pics: () => ({ kind: "app", data: { ...fixture, goal: "", run: null, tasks: [], events: [], metrics: {}, agents: {} } }),
    seeless: () => ({ kind: "app", data: { ...fixture, goal: "", run: null, tasks: [], events: [], metrics: {}, agents: {} } }),
    // scene=memory: a finished request with "Remember for next time?" under it (app 2.0.0b43)
    // scene=github: a project chat on a GitHub repository, with Send as pull request under the answer (app b60)
    github: () => { const d = doneSquad(); d.goal = "Add a menu page with today's prices and link it from the home page";
      d.detail.final_output = "**The menu page is in.** menu.html lists today's drinks and prices, and the home page links to it."; return { kind: "app", data: d }; },
    memory: () => { const d = doneSquad(); d.goal = "Plan the opening week for Crumb & Co. I run a small bakery in Koregaon Park, Pune. From now on always write prices in rupees with no decimals."; return { kind: "app", data: d }; },
  };
  const squad = (scenes[scene] || scenes.live)();
  const GH = { sent: false };
  const GH_RV = { project: "0123456789ab", repo: "crumbandco/crumb-site", html_url: "https://github.com/crumbandco/crumb-site", private: true,
    who_can_see: "People who can see the private repository crumbandco/crumb-site", connected: true, account: "crumbandco",
    branch: "bubs/add-a-menu-page-01011842", new_branch: true, base: "main", current_branch: "main", update: false, pr: null,
    title: "Add a menu page with today's prices", body: "## What was asked\n\n- Add a menu page with today's prices and link it from the home page\n\n## What changed\n\n- `menu.html` (added)\n- `index.html` (changed)\n- `css/site.css` (changed)\n\n## Checks\n\n- Bubs' security check found no problems in the changed files (a check, not a guarantee).\n\nMade with Bubs. Please review before merging.",
    files: [{ path: "menu.html", status: "added", added: 24, removed: 0 }, { path: "index.html", status: "changed", added: 1, removed: 0 }, { path: "css/site.css", status: "changed", added: 12, removed: 2 }],
    file_count: 3, more_files: 0, left_out: [{ path: ".env", status: "added", why: "secret file" }],
    security: { available: true, fix: 0, note: 0, findings: [], text: "No problems found" }, problems: [], digest: "3f9c1a", can_send: true };
  const n = Number(q.get("projects") || 0);
  if (squad && n) squad.project = "p1";
  const projects = n ? {
    selected: null, auto: true,
    projects: [
      { id: "p1", name: "bakery-launch-job", path: "~/Downloads/BUBS_RELEASE/bakery-launch-job", kind: "plugin", goal: "Plan the opening week for Crumb & Co", state: "running", tasks_done: 2, tasks_total: 6, pending_approvals: 0, working: 1, ended_at: null, updated_at: now - 4000 },
      { id: "p2", name: "whatsapp-store", path: "~/work/whatsapp-store", kind: "plugin", goal: "Set up a WhatsApp order flow for a kirana store", state: "needs_you", tasks_done: 3, tasks_total: 5, pending_approvals: 1, working: 0, ended_at: null, updated_at: now - 60000 },
      { id: "app", name: "Bubs app", path: "http://127.0.0.1:8765", kind: "app", goal: "Rewrite the pricing page", state: "running", tasks_done: 1, tasks_total: 3, pending_approvals: 0, working: 2, ended_at: null, updated_at: now - 90000 },
      { id: "p4", name: "chai-shop-app", path: "~/work/chai-shop-app", kind: "plugin", goal: "Plan a launch for a chai shop app", state: "finished", tasks_done: 2, tasks_total: 2, pending_approvals: 0, working: 0, ended_at: now - 2400000, updated_at: now - 2400000 },
    ].slice(0, Math.max(1, n + (n >= 3 ? 1 : 0))),
  } : null;

  const listeners = {};
  let approvals = [{ id: "a1b2c3d4", kind: "task", summary: "t5 [marketer] Schedule the posts on Instagram", asked_at: now / 1000 - 30 }];
  const settings = { ...(["tech", "pics", "seeless"].includes(scene) ? { engine: "external" } : {}), theme: q.get("theme") || "light", animations: q.get("motion") || "full", backend_url: "http://127.0.0.1:8765", backend_kind: "auto",
    always_on_top: true, click_through: false, default_position: "bottom-right", widget_size: "regular", shortcut: "Ctrl+Alt+B", launch_on_startup: false, display_backend: "auto" };
  const conn = squad ? { state: "online", kind: squad.kind, live: scene === "live" || scene === "approval", url: "http://127.0.0.1:8765", version: "2.0.0b6" }
    : { state: "offline", message: "Nothing answered at http://127.0.0.1:8765", retry_in_ms: 4000, url: "http://127.0.0.1:8765" };
  const TECH_ASK = { kind: "tech", question: "Which technology should the team build this with?", can_learn: true,
    learn_note: "Bubs has no skill for this yet. A researcher reads the official docs on the web first (web search costs a few cents), and Bubs keeps the notes as a skill once you say so.",
    remember: "Use this for every build in this project",
    options: [
      { id: "node-sqlite", label: "Node.js + Express + SQLite", why: "Runs on any computer with nothing else to install, and Bubs can run and test it itself.", runs: true, recommended: true, learn: false },
      { id: "nextjs-postgres", label: "Next.js + PostgreSQL + Prisma", why: "For a product you will host online and grow; needs a PostgreSQL server.", runs: true, recommended: false, learn: true },
      { id: "django", label: "Python + Django + SQLite", why: "Comes with a ready admin panel and logins; Bubs can run and test it itself.", runs: true, recommended: false, learn: false }],
    more: [{ id: "laravel", label: "Laravel (PHP) + MySQL", why: "Popular with PHP hosting.", runs: false, recommended: false, learn: false }],
    style_question: "And which look?",
    styles: [
      { id: "custom", label: "Its own look", why: "Designed for this subject: its colours, type and one memorable touch.", recommended: true },
      { id: "material", label: "Material (Google)", why: "Google's design system: colour roles from one seed colour, familiar Android-style parts.", recommended: false },
      { id: "apple", label: "Apple style", why: "Apple's Human Interface Guidelines: system fonts, Dynamic Type, glass bars over content.", recommended: false },
      { id: "astryx", label: "Astryx (Meta)", why: "Meta's open-source React design system, themed through tokens.", recommended: false }],
    // Payments, email and WhatsApp (app 2.0.0b54)
    services: { question: "Which services should the app use?",
      note: "Everything starts in test mode. Bubs never charges a card or messages a real customer while it builds or tests; you switch each one to live yourself, in Services.",
      parts: [
        { id: "payments", label: "Payments", options: [{ id: "none", label: "None", why: "No payments in this app." },
          { id: "razorpay", label: "Razorpay", why: "UPI, cards and netbanking on Razorpay's own page. Test mode right after sign-up; for India.", recommended: true },
          { id: "stripe", label: "Stripe", why: "Cards and wallets on Stripe Checkout. New Indian businesses need an invite from Stripe." },
          { id: "both", label: "Both", why: "Razorpay for India, Stripe for other countries." }] },
        { id: "email", label: "Email", options: [{ id: "none", label: "None", why: "The app sends no email." },
          { id: "resend", label: "Resend", why: "Free for 3,000 emails a month (100 a day); one API key.", recommended: true },
          { id: "smtp", label: "My own SMTP", why: "Any mail service you already use." }] },
        { id: "whatsapp", label: "WhatsApp", options: [{ id: "none", label: "None", why: "No WhatsApp." },
          { id: "link", label: "Chat link", why: "Free. A button opens the customer's WhatsApp with a ready message.", recommended: true },
          { id: "cloud", label: "Order updates", why: "Through Meta's WhatsApp Cloud API; Meta charges per message." }] }] } };
  let SVC = { where: "a file only you can read in Bubs' own folder", public_url: null, chosen: { payments: "razorpay", email: "resend", whatsapp: "link" },
    providers: [
      { id: "razorpay", part: "payments", mode: "test", keys: {
        test: [{ name: "RAZORPAY_KEY_ID", set: true, shown: "rzp_test_\u2022\u2022\u2022\u20227Qa2" }, { name: "RAZORPAY_KEY_SECRET", set: true, shown: "\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u202291cd" }, { name: "RAZORPAY_WEBHOOK_SECRET", set: false, shown: "" }],
        live: [{ name: "RAZORPAY_KEY_ID", set: false, shown: "" }, { name: "RAZORPAY_KEY_SECRET", set: false, shown: "" }, { name: "RAZORPAY_WEBHOOK_SECRET", set: false, shown: "" }] },
        missing_test: ["RAZORPAY_WEBHOOK_SECRET"], live_blockers: ["live keys missing: RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, RAZORPAY_WEBHOOK_SECRET", "the app has no public address yet (Put it online gives it one)"], webhook: "/webhooks/razorpay" },
      { id: "resend", part: "email", mode: "test", keys: { test: [{ name: "RESEND_API_KEY", set: false, shown: "" }, { name: "EMAIL_FROM", set: true, shown: "Chai Cafe <orders@chaicafe.in>" }], live: [{ name: "RESEND_API_KEY", set: false, shown: "" }, { name: "EMAIL_FROM", set: false, shown: "" }] },
        missing_test: ["RESEND_API_KEY"], live_blockers: ["live keys missing: RESEND_API_KEY, EMAIL_FROM", "the app has no public address yet (Put it online gives it one)"], webhook: null },
      { id: "link", part: "whatsapp", mode: "on", keys: { test: [{ name: "WHATSAPP_NUMBER", set: true, shown: "+91 98765 43210" }] }, missing_test: [], live_blockers: ["the chat link sends nothing, so it has no live mode"], webhook: null }] };
  const BT = { browser: { ran: true, ok: false, browser: "Google Chrome", passed: 1, journeys_note: "", detail: "",
      journeys: [{ name: "Customer orders chai", ok: true, screen: "phone", shot: "09-customer-orders-chai.png", failed_at: null, why: null },
        { name: "Owner signs in and sees today's orders", ok: false, screen: "phone", shot: "10-find-the-gallery.png", failed_at: "Tap “Sign in”", why: "nothing to click that says \"Sign in\"" }],
      pages: [{ path: "/", title: "Chai Cafe", phone_shot: "01-home-phone.png", desktop_shot: "02-home-desktop.png", problems: [] },
        { path: "/menu.html", title: "Menu", phone_shot: "03-menu-html-phone.png", problems: [] },
        { path: "/about.html", title: "About", phone_shot: "05-about-html-phone.png", problems: ["error in the page: Uncaught ReferenceError: nope is not defined", "a file it needs failed to load: 404 /missing.png", "on a phone the page is 908 px wide for a 390 px screen, so it scrolls sideways"] },
        { path: "/checkout.html", title: "Checkout", phone_shot: "07-checkout-html-phone.png", problems: [] }],
      problems: ["/about.html: error in the page: Uncaught ReferenceError: nope is not defined", "/about.html: a file it needs failed to load: 404 /missing.png", "/about.html: on a phone the page is 908 px wide for a 390 px screen, so it scrolls sideways", "journey “Owner signs in and sees today's orders” failed"],
      notes: ["/: hard to read: “Light grey words” has contrast 1.61:1 (needs 4.5:1)"] },
    finish: { gaps: [{ kind: "security", what: "security check (running app)", detail: "GET /api/orders gave 2 people's contact details to a visitor who hadn't signed in (HTTP 200, 2 record(s), fields: email, id, name, phone). Fix: Answer this list only to a signed-in owner or admin; customers see only their own." },
      { kind: "browser", what: "browser test", detail: "journey “Owner signs in and sees today's orders” failed at “Tap “Sign in””: nothing to click that says \"Sign in\"" },
      { kind: "browser", what: "browser test", detail: "/about.html: error in the page: Uncaught ReferenceError: nope is not defined" },
      { kind: "browser", what: "browser test", detail: "/about.html: a file it needs failed to load: 404 /missing.png" },
      { kind: "browser", what: "browser test", detail: "/about.html: on a phone the page is 908 px wide for a 390 px screen" },
      { kind: "look", what: "browser test (how it looks)", detail: "/: hard to read: “Light grey words” has contrast 1.61:1 (needs 4.5:1)" }] },
    // the security check (app 2.0.0b44)
    security: { files: 14, probes: 3, caveat: "This is a check for common mistakes, not a guarantee: it reads the build's files (and, with running code on, asks the running app a few questions without signing in). It does not prove the app is secure.",
      fix_round: { ran: true, found: 3, skipped: "" },
      findings: [{ level: "note", kind: "open-database", title: "The policy \"menu\" on menu lets anyone read every row", file: "supabase/migrations/001.sql", line: 9, evidence: "create policy \"menu\" on menu for select using (true)", ours: true }],
      fixed: [{ level: "fix", title: "An OpenAI key is in a file the browser loads, so anyone who opens the app can read it", file: "public/app.js", line: 3, evidence: "sk-p… (46 characters)" },
        { level: "fix", title: "GET /admin is an admin route with no sign-in check", file: "server.js", line: 18, evidence: "app.get('/admin', (req, res) =>" }],
      open: [{ level: "fix", kind: "open-data", path: "/api/orders", title: "GET /api/orders gave 2 people's contact details to a visitor who hadn't signed in", evidence: "HTTP 200, 2 record(s), fields: email, id, name, phone" }] } };
  // scene=changes (and build): what the request changed, and undo (app 2.0.0b40)
  const CHF = [
    { path: "css/site.css", change: "added", now: "changed-since", undone: false, text: true, added_lines: 2, removed_lines: 0, by: "designer", can_undo: false },
    { path: "index.html", change: "changed", now: "as-left", undone: false, text: true, added_lines: 3, removed_lines: 1, by: "developer", can_undo: true },
    { path: "js/order.js", change: "added", now: "as-left", undone: false, text: true, added_lines: 4, removed_lines: 0, by: "developer", can_undo: true },
    { path: "notes.txt", change: "deleted", now: "as-left", undone: false, text: true, added_lines: 0, removed_lines: 1, by: "developer", can_undo: true },
    { path: "order.html", change: "added", now: "as-left", undone: false, text: true, added_lines: 6, removed_lines: 0, by: "developer", can_undo: true },
    { path: "src/routes/orders.js", change: "changed", now: "as-left", undone: false, text: true, added_lines: 3, removed_lines: 0, by: "developer", can_undo: true }];
  let CH = { state: "changes", running: false, files: CHF, more_files: 0, other: [{ path: "package-lock.json", change: "added" }],
    can_undo: 4, changed_since: 1, redo: false, counts: { added: 3, changed: 1, deleted: 1 } };
  const DIFF = { text: true, cut: false, note: "", diff: "--- before/index.html\n+++ after/index.html\n@@ -1,8 +1,10 @@\n <!doctype html>\n <html>\n-<head><title>Cafe</title></head>\n+<head><title>Cafe</title><link rel=\"stylesheet\" href=\"css/site.css\"></head>\n <body>\n <h1>Our menu</h1>\n <p>Coffee 3</p>\n+<p>Tea 2</p>\n+<a href=\"order.html\">Order online</a>\n </body>\n </html>" };
  const FILES = [["public", 0, 1], ["public/index.html", 3000], ["public/menu.html", 120], ["public/styles.css", 90], ["public/app.js", 3000], ["public/img", 0, 1], ["public/img/chai.png", 3000],
    ["src", 0, 1], ["src/server.js", 3000], ["src/db.js", 3000], ["src/routes", 0, 1], ["src/routes/orders.js", 100], ["src/routes/admin.js", 3000], ["tests", 0, 1], ["tests/orders.test.js", 80],
    ["package.json", 3000], ["README.md", 3000], ["docs", 0, 1], ["docs/menu.md", 100]];
  const FILE_TEXT = { "docs/menu.md": "# Chai Cafe menu\n\nPrices include tax. **Opening week:** a free cookie with any chai.\n\n## Hot\n- Masala chai, ₹60\n- Ginger chai, ₹70\n\n## Cold\n1. Iced chai, ₹90\n2. Cold coffee, ₹110\n\n> Ask about oat milk.\n", "src/routes/orders.js": "import { Router } from \"express\";\nimport { db } from \"../db.js\";\n\nexport const orders = Router();\n\n// A customer orders for a table\norders.post(\"/\", (req, res) => {\n  const { table, items } = req.body;\n  if (!table || !Array.isArray(items) || !items.length) {\n    return res.status(400).json({ error: \"Pick a table and at least one drink\" });\n  }\n  const total = items.reduce((sum, i) => sum + i.price * i.qty, 0);\n  const id = db.prepare(\"INSERT INTO orders (table_no, total) VALUES (?, ?)\").run(table, total).lastInsertRowid;\n  res.status(201).json({ id, total });\n});\n" };
  // The Skills page (app 2.0.0b45): a snapshot of the real catalog (tests/fixtures/skills-page.json).
  const SK = (() => { const x = new XMLHttpRequest(); x.open("GET", "/__preview/skills-page.json", false); x.send(); return JSON.parse(x.responseText); })();
  const LEARNED = [{ id: "0123456789ab", label: "Next.js + PostgreSQL + Prisma", status: "pending", sources: ["https://nextjs.org/docs", "https://www.prisma.io/docs"],
    created_at: iso(60), run_id: "a41f0c22e9b1", chars: 900, body: "# Next.js\n## Version\n16\n## Set up\nnpx create-next-app@latest cafe" }];
  // scene=ai: Settings with different AIs for different jobs (app 2.0.0b47): DeepSeek for code, Qwen for the
  // security helper, and a spending limit with one model Bubs has no price for.
  const PROV = (name, key, def) => ({ name, needs_key: name !== "ollama", key, default_model: def || null, active: name === "anthropic" });
  let AI = { online: true, engine: "builtin", engine_info: { state: "running" }, installed: true, autostart: { state: "off" },
    providers: [PROV("anthropic", "environment variable ANTHROPIC_API_KEY", "claude-opus-5-5"), PROV("openai", "missing", "gpt-6.2-sol"),
      PROV("gemini", "missing", "gemini-3.8-flash"), PROV("deepseek", "keys file", null), PROV("qwen", "missing", null), PROV("groq", "missing", null),
      PROV("mistral", "missing", null), PROV("ollama", "not needed (local)", null)],
    provider: "anthropic", model: "claude-opus-5-5", run_cost_limit: 0.5, max_tokens: 8192, max_tokens_ceiling: 16384, model_tiers: {}, fallbacks: [],
    team_ai_supported: true, role_ai_supported: true, split_ai: q.get("split") !== "one",
    team_ai: { engineering: { provider: "deepseek", model: "deepseek-flash" } },
    role_ai: { security: { provider: "qwen", model: "qwen4-max" }, critic: { provider: "openai", model: "gpt-6.3-astra" }, designer: { provider: "qwen", model: "qwen3.9-coder" } },
    roles: [["security", "Shield", "engineering"], ["critic", "Judge", "core"], ["developer", "Forge", "engineering"], ["designer", "Palette", "product"],
      ["marketer", "Spark", "growth"], ["researcher", "Scout", "core"], ["legal", "Counsel", "operations"], ["strategist", "Compass", "strategy"]]
      .map(([id, name, team]) => ({ id, name, team, does: "" })),
    prices_known: true, priced: ["claude-opus-5-5", "gpt-6.3-astra", "deepseek-flash", "qwen4-max"], prices_yours: {}, keys_file: "~/.bubs/service.env" };
  const MODELS = { deepseek: ["deepseek-flash", "deepseek-v4-pro"], qwen: ["qwen4-max", "qwen3.8-max", "qwen3.7-plus", "qwen3.9-coder"],
    anthropic: ["claude-opus-5-6", "claude-opus-5-5", "claude-sonnet-5-6", "claude-haiku-5-5"], openai: ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-6-luna"] };
  // Find more skills: a snapshot of the real app's answers (tests/fixtures/skill-find.json).
  const SF = (() => { const x = new XMLHttpRequest(); x.open("GET", "/__preview/skill-find.json", false); x.send(); return JSON.parse(x.responseText); })();
  let INSTALLED = [];
  let JOBS = [
    { id: "0a1b2c3d4e5f", name: "Morning sales report", goal: "Read yesterday's orders in the shop folder and write a five-line sales report", when: "Weekdays at 08:00",
      schedule: { kind: "weekly", days: [0, 1, 2, 3, 4], at: "08:00" }, cost_limit: 0.25, month_limit: 5, month_spent: 0.62, if_missed: "skip", enabled: true,
      next_at: iso(-64800), history: [{ outcome: "missed", due_at: iso(86400), detail: "Bubs wasn't open at that time" }, { outcome: "started", due_at: iso(172800), run_id: "a41f0c22e9b1", run_status: "ok" }] },
    { id: "5f4e3d2c1b0a", name: "Check the launch page", goal: "Open bubs-cafe.pages.dev and list anything broken", when: "Every 6 hours",
      schedule: { kind: "hourly", every: 6 }, cost_limit: 0.1, month_limit: null, month_spent: 0.08, if_missed: "once", enabled: false,
      paused_reason: "Bubs paused it after 3 failures in a row. Fix what the last one says, then turn it back on.", next_at: null,
      history: [{ outcome: "failed", at: iso(7200), detail: "it couldn't start: run_cost_limit is set but there's no price for my-local-model" }] },
  ];
  let RACE = { id: "0123456789ab", status: "applied", done: true, has_folder: true, winner: "b", applied: "b", applied_set: "c0ffee123456",
    by: "checker", why: "Racer B checks the table number before taking an order and shows the total before paying; racer A takes an order with no drinks in it.",
    ai_error: null, cost_usd: 0.412, checker_cost_usd: 0.011,
    a: { run: "a41f0c22e9b1", provider: "anthropic", model: "claude-sonnet-5-6", status: "ok", cost_usd: 0.318, files: 5, browser_test: { ok: true, problems: 0 },
      security_fixes_open: 0, checker_score: 6, missing: ["an empty order is accepted"], copy_kept: true },
    b: { run: "b52e1d33f0c2", provider: "groq", model: "openai/gpt-oss-120b", status: "ok", cost_usd: 0.083, files: 6, browser_test: { ok: true, problems: 0 },
      security_fixes_open: 0, checker_score: 8, missing: [], copy_kept: true } };
  const answers = {
    photo_keys: () => ({ keys: { pexels: true, unsplash: false }, file: "~/.bubs/service.env" }),
    save_key: () => "Saved. Only you can read it. The next build that needs photos uses it.",
    ...(scene === "race" ? {
      app_config: () => ({ race_supported: true, race: true, race_ai: { provider: "groq", model: "openai/gpt-oss-120b" } }),
      set_app_config: () => ({}),
      race_view: () => RACE,
      race_pick: (a) => { RACE = { ...RACE, applied: a.side }; return { copied: 4, skipped: [], race: RACE }; },
    } : {}),
    ...(scene === "ai" ? {
      app_config: () => AI,
      provider_models: (a) => ({ ok: !!MODELS[a.provider], models: MODELS[a.provider] || [], detail: MODELS[a.provider] ? "" : "No key saved for it yet." }),
      set_app_config: (a) => (AI = { ...AI, ...a.patch }),
    } : {}),
    // The Jobs page (app 2.0.0b63): two jobs, one that ran and one that was missed while Bubs was closed.
    jobs_list: () => ({ paused: false, local_only: false, max_cost: 50, upcoming: [], jobs: JOBS }),
    job_save: (a) => { const j = JOBS.find((x) => x.id === a.id); if (j) Object.assign(j, a.job); else JOBS.push({ id: "c0ffee000001", when: "Every day at " + ((a.job.schedule || {}).at || ""), history: [], month_spent: 0, enabled: true, next_at: iso(-3600), ...a.job }); return {}; },
    job_delete: (a) => { JOBS = JOBS.filter((x) => x.id !== a.id); },
    job_run: () => ({ id: "a41f0c22e9b1" }),
    jobs_pause: (a) => ({ paused: a.paused, local_only: false, upcoming: [], jobs: JOBS }),
    skills_page: () => ({ roles: SK.page.roles, learned: LEARNED, installed: INSTALLED }),
    skill_find: () => SF.find,
    skill_find_ai_cost: () => ({ usd: 0.041, at_most: 0.093, provider: "anthropic", model: "claude-sonnet-5-6" }),
    skill_find_ai: () => ({ ...SF.find, results: [], free: false, note: "" }),
    skill_review: (a) => (a.repo === SF.review.repo ? SF.review : (() => { throw new Error("couldn't reach GitHub"); })()),
    skill_suggest: (a) => { const said = String(a.goal || "").toLowerCase(); return { suggestions: SF.suggest.suggestions.filter((x) => (x.why || []).some((w) => said.includes(w))) }; },
    skill_install: (a) => { INSTALLED = [{ id: "inst:pdf", kind: "installed", title: "pdf", slug: "pdf", summary: SF.review.about, words: ["pdf", "text", "table", "page", "watermark", "form"],
      repo: a.repo, sha: a.sha, licence: "Apache-2.0", scope: a.scope === "all" ? "all" : [a.project], off: false, used: false }]; return INSTALLED[0]; },
    skill_uninstall: () => { INSTALLED = []; return null; },
    skill_pack: (a) => { if (a.id.startsWith("inst:")) return { id: a.id, kind: "installed", title: "pdf", text: SF.review.files["SKILL.md"], credit: "From anthropics/skills at " + SF.review.sha.slice(0, 7) + " (Apache-2.0)." };
      const p = SK.packs[a.id]; if (!p) throw new Error("That isn't a skill Bubs knows."); return p; },
    skill_off: (a) => { for (const k of INSTALLED) if (k.id === a.id) k.off = a.off; for (const r of SK.page.roles) for (const p of r.packs) if (p.id === a.id) p.off = a.off; return null; },
    own_skill_save: (a) => { const id = `own:${a.role}-${(a.slug || a.title.toLowerCase().replace(/[^a-z0-9]+/g, "-"))}`; const r = SK.page.roles.find((x) => x.id === a.role);
      if (!r.packs.some((p) => p.id === id)) r.packs.push({ id, kind: "own", title: a.title, words: [], summary: "", credit: "", chars: a.text.length, off: false, slug: id.split("-").slice(1).join("-") });
      SK.packs[id] = { id, role: a.role, kind: "own", title: a.title, text: `# ${a.title}\n\n${a.text}`, words: [] }; return { id }; },
    own_skill_delete: (a) => { const r = SK.page.roles.find((x) => x.id === a.role); r.packs = r.packs.filter((p) => p.slug !== a.slug || p.kind !== "own"); return null; },
    learned_skill: (a) => LEARNED.find((k) => k.id === a.id),
    snapshot: () => ({ settings, display: { session: "x11", desktop: "GNOME", backend: "x11", xwayland: false, composited: true, features: [] },
      version: "0.5.0", settings_file: "~/.config/dev.bubs.desktop/settings.json", token_file_default: "~/.bubs/api-token",
      connection: conn, squad, mode: q.get("mode") || "expanded", anchor: { bottom: true, right: true }, projects,
      ...(scene === "ai" ? { app_online: true, app_setup: { provider: "anthropic", model: "claude-opus-5-5", key_missing: false } } : {}),
      ...(scene === "tech" || scene === "files" || scene === "race" || scene === "memory" || scene === "github" || scene === "pics" || scene === "seeless" ? { app_online: true, app_setup: { provider: "anthropic", key_missing: false } } : {}) }),
    list_projects: () => projects,
    list_approvals: () => (q.get("approvals") ? approvals : []),
    answer_approval: (a) => { approvals = approvals.filter((x) => x.id !== a.id); return null; },
    open_app_page: () => null,
    set_mode: (a) => { setTimeout(() => window.__preview.emit("bubs://mode", { mode: a.mode, anchor: { right: true, bottom: true } }), 10); return null; },
    select_project: (a) => { if (projects) { projects.selected = a.id; projects.auto = a.id == null; } return null; },
    // scene=tech: a build comes back with the technology question first (app 2.0.0b33).
    pick_folder: () => (["pics", "seeless"].includes(scene) ? "/home/you/Projects/crumb-site" : null),
    start_run: (a) => (window.__lastStart = a, 0) || (scene === "tech" && !(a.place && a.place.tech) ? { ask: TECH_ASK } : { id: "new-run" }),
    learned_skills: () => (scene === "tech" ? [{ id: "0123456789ab", label: "Next.js + PostgreSQL + Prisma", status: "pending",
      sources: ["https://nextjs.org/docs", "https://www.prisma.io/docs"], created_at: iso(60), run_id: "a41f0c22e9b1", chars: 900,
      body: "# Next.js\n## Version\n16\n## Set up\nnpx create-next-app@latest cafe" }] : []),
    // scene=build: the browser test and Finish this (app 2.0.0b36)
    browser_report: () => (scene === "build" ? BT : { browser: null, finish: null }),
    // Pictures and Point at it (app 2.0.0b49). scene=seeless: the main AI can't look at pictures.
    picture_support: () => ({ provider: scene === "seeless" ? "deepseek" : "anthropic", model: scene === "seeless" ? "DeepSeek V4 Flash" : "Claude Sonnet 5.6",
      sees: scene !== "seeless", max_pictures: 4, max_bytes: 5242880, long_edge: 1568 }),
    picture_estimate: (a) => ({ tokens: (a.sizes || []).reduce((n, s) => n + Math.max(1, Math.ceil(Math.min(1, 1568 / Math.max(s.w, s.h)) ** 2 * s.w * s.h / 750)), 0), usd_per_call: 0.0009 }),
    preview_open: (a) => ({ kind: "local", url: /^(bubsfiles|http:\/\/bubsfiles)/.test(a.url) || !a.url ? `${location.origin}/__preview/site/index.html` : a.url }),
    point_snapshot: async (a) => { const r = await fetch(`/__preview/point?address=${encodeURIComponent(a.address)}&w=${a.width}&h=${a.height}`); const j = await r.json(); if (!r.ok) throw new Error(j.error); return j; },
    point_where: async (a) => (await fetch(`/__preview/where?info=${encodeURIComponent(JSON.stringify(a.info))}`)).json(),
    run_pictures: () => ({ pictures: [] }),
    browser_shot: async (a) => { const r = await fetch(`/__preview/shots/${a.name}`); if (!r.ok) throw new Error("no shot");
      const b = await r.blob(); return await new Promise((ok) => { const f = new FileReader(); f.onload = () => ok(f.result); f.readAsDataURL(b); }); },
    run_changes: () => (["build", "changes", "files", "race"].includes(scene) ? CH : null),
    change_diff: (a) => (a.path === "src/routes/orders.js" ? { text: true, diff: "--- before/src/routes/orders.js\n+++ after/src/routes/orders.js\n@@ -6,4 +6,9 @@\n // A customer orders for a table\n orders.post(\"/\", (req, res) => {\n   const { table, items } = req.body;\n+  if (!table || !Array.isArray(items) || !items.length) {\n+    return res.status(400).json({ error: \"Pick a table and at least one drink\" });\n+  }\n" } : DIFF),
    undo_run: () => { CH = { ...CH, state: "partly-undone", can_undo: 0, redo: true, files: CHF.map((f, i) => ({ ...f, undone: i > 0, can_undo: false })) };
      return { files: 4, skipped: [{ path: "css/site.css", why: "it changed after this request (by you or a later request)" }], changes: CH }; },
    redo_run: () => { CH = { ...CH, state: "changes", can_undo: 4, redo: false, files: CHF }; return { files: 4, skipped: [], changes: CH }; },
    finish_run: () => ({ id: "b52e1d33f0c2", gaps: BT.finish.gaps.length }),
    services_view: () => SVC,
    services_keys: () => SVC, services_test: () => SVC,
    services_address: (a) => { SVC = { ...SVC, public_url: a.url || null, providers: SVC.providers.map((p) => ({ ...p, webhook: p.webhook && a.url ? a.url + p.webhook.replace(/^https?:\/\/[^/]+/, "") : p.webhook, live_blockers: p.live_blockers.filter((b) => !/public address/.test(b)) })) }; return SVC; },
    services_live: () => { SVC = { ...SVC, providers: SVC.providers.map((p) => (p.id === "razorpay" ? { ...p, mode: "live", live_blockers: [] } : p)) }; return SVC; },
    // scene=build or files: the Files tab lists a small cafe site (desktop 0.10.0 editor)
    list_runs: () => (scene === "race" ? [{ id: "a41f0c22e9b1", goal: squad.data.goal, status: "ok", started_at: now - 400000, ended_at: now - 30000, race: "0123456789ab", race_side: "a" },
        { id: "b52e1d33f0c2", goal: squad.data.goal, status: "ok", started_at: now - 200000, ended_at: now - 40000, race: "0123456789ab", race_side: "b" }] : scene === "files" ? [{ id: "a41f0c22e9b1", goal: "Build a chai cafe ordering site", status: "ok", started_at: now - 400000, ended_at: now - 30000, folder: "~/bubs-work/chai-cafe", workspace: "~/bubs-work/chai-cafe" }] : ["memory", "github"].includes(scene) ? [{ id: "a41f0c22e9b1", goal: squad.data.goal, status: "ok", started_at: iso(250), ended_at: iso(10), project: "0123456789ab" }] : null),
    files_list: () => ({ root: "~/bubs-work/chai-cafe", name: "chai-cafe", truncated: false, entries: FILES.map(([path, ago, dir]) => ({ path, dir: !!dir, size: dir ? 0 : 1200, mtime: now - ago * 1000 })) }),
    files_read: (a) => ({ path: a.path, mtime: now - 60000, text: FILE_TEXT[a.path] ?? "// " + a.path + "\n" }),
    files_save: () => ({ saved: true, mtime: Date.now() }),
    files_create: (a) => { FILES.push([a.path, 1, a.folder]); return { path: a.path, dir: !!a.folder, mtime: Date.now() }; },
    files_rename: (a) => { for (const f of FILES) if (f[0] === a.path) f[0] = a.to; return { path: a.to }; },
    files_delete: (a) => { const i = FILES.findIndex((f) => f[0] === a.path); if (i >= 0) FILES.splice(i, 1); return { deleted: a.path, kept: "~/.bubs/deleted/1767100000/" + a.path }; },
    app_projects: () => (scene === "memory" ? [{ id: "0123456789ab", name: "Crumb & Co", color: "#FF7043", folder: null, items: 0, permissions: {} }]
      : scene === "github" ? [{ id: "0123456789ab", name: "crumb-site", color: "#3E8E7E", folder: "/home/you/Projects/crumb-site", items: 0, permissions: {} }] : null),
    github_account: () => ({ connected: scene === "github", account: "crumbandco", token: "OS keyring", token_help: "Make a fine-grained token for only the repositories you want Bubs to work on, with \"Contents: Read and write\" and \"Pull requests: Read and write\".", token_page: "https://github.com/settings/personal-access-tokens/new", git: { found: true } }),
    github_state: () => (scene !== "github" ? { linked: false, can_link: false } : GH.sent
      ? { linked: true, full_name: "crumbandco/crumb-site", default_branch: "main", can_push: true, branch: "bubs/add-a-menu-page-01011842", changes: 0, prs: [{ number: 12, title: "Add a menu page with today's prices", state: "open", branch: "bubs/add-a-menu-page-01011842", url: "https://github.com/crumbandco/crumb-site/pull/12" }] }
      : { linked: true, full_name: "crumbandco/crumb-site", default_branch: "main", can_push: true, branch: "main", changes: 4, prs: [{ number: 11, title: "Fix the opening hours", state: "merged", branch: "bubs/fix-the-opening-hours-12301015", url: "https://github.com/crumbandco/crumb-site/pull/11" }] }),
    github_review: () => GH_RV,
    github_diff: (a) => ({ path: a.path, diff: a.path === "index.html" ? "diff --git a/index.html b/index.html\n--- a/index.html\n+++ b/index.html\n@@ -8,6 +8,7 @@\n <nav>\n   <a href=\"/\">Home</a>\n+  <a href=\"menu.html\">Menu</a>\n   <a href=\"about.html\">About</a>\n </nav>" : "+<h1>Today's menu</h1>\n+<ul>\n+  <li>Croissant ₹170</li>\n+  <li>Sourdough ₹320</li>\n+</ul>", cut: false }),
    github_send: () => { GH.sent = true; return { kind: "opened", pr: { number: 12, url: "https://github.com/crumbandco/crumb-site/pull/12" }, files: 3, branch: GH_RV.branch }; },
    memory_offers: () => (scene === "memory" ? [
      { id: 41, category: "preference", content: "From now on always write prices in rupees with no decimals.", scope: "project:0123456789ab", run: "a41f0c22e9b1", created_at: iso(8), used: 0 },
      { id: 42, category: "fact", content: "I run a small bakery in Koregaon Park, Pune.", scope: "project:0123456789ab", run: "a41f0c22e9b1", created_at: iso(8), used: 0 }] : []),
    answer_memory: () => ({ kept: 2, refused: [] }),
    memory_kept: () => ({ offers_on: true, memory_on: true, memories: scene === "memory" ? [
      { id: 12, category: "preference", content: "Write in plain, short sentences.", scope: "global", run: null, created_at: iso(86400 * 3), used: 7 },
      { id: 15, category: "fact", content: "The bakery is called Crumb & Co and opens at 7 am.", scope: "project:0123456789ab", run: null, created_at: iso(86400), used: 2 }] : [] }),
    edit_memory: () => ({}), forget_memory: () => null, memory_setting: () => ({ offers_on: true, memory_on: true, memories: [] }),
    keep_skill: () => null, tech_list: () => TECH_ASK.options.concat(TECH_ASK.more), stop_run: () => "Stop requested.", update_settings: (a) => Object.assign(settings, a.patch || {}),
  };
  window.__TAURI__ = {
    core: { invoke: async (cmd, args) => (answers[cmd] ? answers[cmd](args || {}) : null) },
    event: { listen: async (ev, fn) => { (listeners[ev] = listeners[ev] || []).push(fn); return () => {}; } },
  };
  window.__preview = { emit: (ev, payload) => (listeners[ev] || []).forEach((fn) => fn({ payload })) };
})();
