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
    tech: () => ({ kind: "app", data: { ...fixture, goal: "", run: null, tasks: [], events: [], metrics: {}, agents: {} } }),
    // Pictures (app 2.0.0b49): an empty chat with Bubs ready, so pictures can be added and sent.
    pics: () => ({ kind: "app", data: { ...fixture, goal: "", run: null, tasks: [], events: [], metrics: {}, agents: {} } }),
    seeless: () => ({ kind: "app", data: { ...fixture, goal: "", run: null, tasks: [], events: [], metrics: {}, agents: {} } }),
  };
  const squad = (scenes[scene] || scenes.live)();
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
      { id: "astryx", label: "Astryx (Meta)", why: "Meta's open-source React design system, themed through tokens.", recommended: false }] };
  const BT = { browser: { ran: true, ok: false, browser: "Google Chrome", passed: 1, journeys_note: "", detail: "",
      journeys: [{ name: "Customer orders chai", ok: true, screen: "phone", shot: "09-customer-orders-chai.png", failed_at: null, why: null },
        { name: "Owner signs in and sees today's orders", ok: false, screen: "phone", shot: "10-find-the-gallery.png", failed_at: "Tap “Sign in”", why: "nothing to click that says \"Sign in\"" }],
      pages: [{ path: "/", title: "Chai Cafe", phone_shot: "01-home-phone.png", desktop_shot: "02-home-desktop.png", problems: [] },
        { path: "/menu.html", title: "Menu", phone_shot: "03-menu-html-phone.png", problems: [] },
        { path: "/about.html", title: "About", phone_shot: "05-about-html-phone.png", problems: ["error in the page: Uncaught ReferenceError: nope is not defined", "a file it needs failed to load: 404 /missing.png", "on a phone the page is 908 px wide for a 390 px screen, so it scrolls sideways"] },
        { path: "/checkout.html", title: "Checkout", phone_shot: "07-checkout-html-phone.png", problems: [] }],
      problems: ["/about.html: error in the page: Uncaught ReferenceError: nope is not defined", "/about.html: a file it needs failed to load: 404 /missing.png", "/about.html: on a phone the page is 908 px wide for a 390 px screen, so it scrolls sideways", "journey “Owner signs in and sees today's orders” failed"],
      notes: ["/: hard to read: “Light grey words” has contrast 1.61:1 (needs 4.5:1)"] },
    finish: { gaps: [{ kind: "browser", what: "browser test", detail: "journey “Owner signs in and sees today's orders” failed at “Tap “Sign in””: nothing to click that says \"Sign in\"" },
      { kind: "browser", what: "browser test", detail: "/about.html: error in the page: Uncaught ReferenceError: nope is not defined" },
      { kind: "browser", what: "browser test", detail: "/about.html: a file it needs failed to load: 404 /missing.png" },
      { kind: "browser", what: "browser test", detail: "/about.html: on a phone the page is 908 px wide for a 390 px screen" },
      { kind: "look", what: "browser test (how it looks)", detail: "/: hard to read: “Light grey words” has contrast 1.61:1 (needs 4.5:1)" }] } };
  // scene=changes (and build): what the request changed, and undo (app 2.0.0b40)
  const CHF = [
    { path: "css/site.css", change: "added", now: "changed-since", undone: false, text: true, added_lines: 2, removed_lines: 0, by: "designer", can_undo: false },
    { path: "index.html", change: "changed", now: "as-left", undone: false, text: true, added_lines: 3, removed_lines: 1, by: "developer", can_undo: true },
    { path: "js/order.js", change: "added", now: "as-left", undone: false, text: true, added_lines: 4, removed_lines: 0, by: "developer", can_undo: true },
    { path: "notes.txt", change: "deleted", now: "as-left", undone: false, text: true, added_lines: 0, removed_lines: 1, by: "developer", can_undo: true },
    { path: "order.html", change: "added", now: "as-left", undone: false, text: true, added_lines: 6, removed_lines: 0, by: "developer", can_undo: true }];
  let CH = { state: "changes", running: false, files: CHF, more_files: 0, other: [{ path: "package-lock.json", change: "added" }],
    can_undo: 4, changed_since: 1, redo: false, counts: { added: 3, changed: 1, deleted: 1 } };
  const DIFF = { text: true, cut: false, note: "", diff: "--- before/index.html\n+++ after/index.html\n@@ -1,8 +1,10 @@\n <!doctype html>\n <html>\n-<head><title>Cafe</title></head>\n+<head><title>Cafe</title><link rel=\"stylesheet\" href=\"css/site.css\"></head>\n <body>\n <h1>Our menu</h1>\n <p>Coffee 3</p>\n+<p>Tea 2</p>\n+<a href=\"order.html\">Order online</a>\n </body>\n </html>" };
  const answers = {
    photo_keys: () => ({ keys: { pexels: true, unsplash: false }, file: "~/.bubs/service.env" }),
    save_key: () => "Saved. Only you can read it. The next build that needs photos uses it.",
    snapshot: () => ({ settings, display: { session: "x11", desktop: "GNOME", backend: "x11", xwayland: false, composited: true, features: [] },
      version: "0.5.0", settings_file: "~/.config/dev.bubs.desktop/settings.json", token_file_default: "~/.bubs/api-token",
      connection: conn, squad, mode: q.get("mode") || "expanded", anchor: { bottom: true, right: true }, projects,
      ...(["tech", "pics", "seeless"].includes(scene) ? { app_online: true, app_setup: { provider: "anthropic", key_missing: false } } : {}) }),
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
    run_changes: () => (["build", "changes"].includes(scene) ? CH : null),
    change_diff: () => DIFF,
    undo_run: () => { CH = { ...CH, state: "partly-undone", can_undo: 0, redo: true, files: CHF.map((f, i) => ({ ...f, undone: i > 0, can_undo: false })) };
      return { files: 4, skipped: [{ path: "css/site.css", why: "it changed after this request (by you or a later request)" }], changes: CH }; },
    redo_run: () => { CH = { ...CH, state: "changes", can_undo: 4, redo: false, files: CHF }; return { files: 4, skipped: [], changes: CH }; },
    finish_run: () => ({ id: "b52e1d33f0c2", gaps: BT.finish.gaps.length }),
    keep_skill: () => null, tech_list: () => TECH_ASK.options.concat(TECH_ASK.more), stop_run: () => "Stop requested.", update_settings: (a) => Object.assign(settings, a.patch || {}),
  };
  window.__TAURI__ = {
    core: { invoke: async (cmd, args) => (answers[cmd] ? answers[cmd](args || {}) : null) },
    event: { listen: async (ev, fn) => { (listeners[ev] = listeners[ev] || []).push(fn); return () => {}; } },
  };
  window.__preview = { emit: (ev, payload) => (listeners[ev] || []).forEach((fn) => fn({ payload })) };
})();
