// The Jobs page (Bubs app 2.0.0b63, Desktop 0.37.0): requests Bubs starts on its own at set times, such as a
// report every morning, each inside its own cost limit, on this computer, while Bubs is open.
//
// Pure functions draw it; jobsPage() wires it to Rust (jobs_list, job_save, job_delete, job_run, jobs_pause).
// The Bubs app's web page serves this same file (/vendor/jobsview.js) and passes an invoke() that calls its
// API instead.

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const money = (n) => (n == null ? "" : "$" + Number(n).toFixed(2));

/** A UTC time from the engine as the person's own clock: "today 08:00", "tomorrow 08:00", "Fri 9 Jan 08:00". */
export function whenText(iso, now = new Date()) {
  if (!iso) return "";
  const t = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z");
  if (isNaN(t)) return "";
  const hm = t.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
  const day = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diff = Math.round((day(t) - day(now)) / 86400000);
  if (diff === 0) return `today ${hm}`;
  if (diff === 1) return `tomorrow ${hm}`;
  if (diff === -1) return `yesterday ${hm}`;
  return `${t.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" })} ${hm}`;
}

/** One line of a job's history, in words. */
export function outcomeText(h, now) {
  const when = whenText(h.due_at || h.at, now);
  if (h.outcome === "started") {
    const st = h.run_status;
    const how = !st || st === "running" ? "running now" : st === "ok" ? "finished" : st === "partial" ? "finished, not everything done"
      : st === "interrupted" ? "cut off (Bubs closed)" : st === "cancelled" ? "stopped" : st === "failed" ? "failed" : st;
    return { cls: st === "ok" ? "ok" : st === "failed" ? "bad" : "", text: `${when}: ran, ${how}`, run: h.run_id || null };
  }
  const word = { missed: "missed", skipped: "skipped", failed: "didn't start" }[h.outcome] || h.outcome;
  return { cls: h.outcome === "failed" ? "bad" : "muted", text: `${when}: ${word}${h.detail ? ` (${h.detail})` : ""}`, run: null };
}

/** The line under a job's name: when it runs next, or why it won't. */
export function nextLine(j, page, now) {
  if (!j.enabled) return j.paused_reason ? `Paused: ${j.paused_reason}` : "Turned off";
  if (page && page.paused) return "All jobs are paused";
  const soon = (page && page.upcoming || []).find((u) => u.id === j.id);
  if (soon) return `Missed while Bubs was closed: runs once at ${whenText(soon.at, now)}`;
  if (!j.next_at) return "Done: it won't run again";
  return `Next: ${whenText(j.next_at, now)}`;
}

/** What it may spend, in words. */
export function limitLine(j, localOnly) {
  if (localOnly) return `Up to ${money(j.cost_limit)} a run once you use a paid AI (your AI runs on this computer now, so nothing is billed)`;
  const month = j.month_limit != null ? `, ${money(j.month_limit)} a month (${money(j.month_spent)} spent this month)` : "";
  return `Up to ${money(j.cost_limit)} a run${month}`;
}

export function jobCard(j, page, now) {
  const hist = (j.history || []).slice(0, 3).map((h) => outcomeText(h, now));
  return `<article class="jb-card${j.enabled ? "" : " off"}" data-job="${esc(j.id)}">
    <header><b>${esc(j.name)}</b><small>${esc(j.when)}</small></header>
    <p class="jb-goal">${esc(j.goal)}</p>
    <p class="jb-next">${esc(nextLine(j, page, now))}</p>
    <p class="hint">${esc(limitLine(j, page && page.local_only))}</p>
    ${hist.length ? `<ul class="jb-hist">${hist.map((h) => `<li class="${h.cls}">${esc(h.text)}${h.run ? ` <button type="button" class="link" data-job-open="${esc(h.run)}">Open</button>` : ""}</li>`).join("")}</ul>` : ""}
    <div class="row-btns"><button type="button" data-job-run="${esc(j.id)}">Run now</button>
      <button type="button" class="quiet" data-job-edit="${esc(j.id)}">Change</button>
      <button type="button" class="quiet" data-job-toggle="${esc(j.id)}">${j.enabled ? "Turn off" : "Turn on"}</button></div>
  </article>`;
}

export const BLANK = { name: "", goal: "", project: "", size: "auto", schedule: { kind: "daily", at: "08:00" }, cost_limit: 0.25, month_limit: null, if_missed: "skip", enabled: true };

/** The form for a new job or a change. projects: [{id, name}]. */
export function formHtml(j, projects, err) {
  const s = j.schedule || BLANK.schedule;
  const opt = (v, label, cur) => `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(label)}</option>`;
  const days = s.days || [0, 1, 2, 3, 4];
  return `<form class="jb-form" id="jb-form" novalidate>
    <h3>${j.id ? "Change the job" : "New job"}</h3>
    <label>What should the team do each time?<textarea name="goal" rows="3" required placeholder="Read yesterday's orders in the shop folder and write a short sales report">${esc(j.goal)}</textarea></label>
    <label>Name <input name="name" maxlength="80" value="${esc(j.name)}" placeholder="Morning sales report"></label>
    <div class="jb-row"><label>How often <select name="kind">${opt("daily", "Every day", s.kind)}${opt("weekly", "On some days", s.kind)}${opt("hourly", "Every few hours", s.kind)}${opt("once", "Once", s.kind)}</select></label>
      <label data-jb="at"${s.kind === "hourly" ? " hidden" : ""}>At <input name="at" type="time" value="${esc(s.at || "08:00")}"></label>
      <label data-jb="every"${s.kind === "hourly" ? "" : " hidden"}>Every <input name="every" type="number" min="1" max="24" value="${esc(s.every || 4)}"> hours</label>
      <label data-jb="on"${s.kind === "once" ? "" : " hidden"}>On <input name="on" type="date" value="${esc(s.on || "")}"></label></div>
    <fieldset data-jb="days"${s.kind === "weekly" ? "" : " hidden"}><legend>Days</legend>${DAYS.map((d, i) => `<label class="jb-day"><input type="checkbox" name="day" value="${i}"${days.includes(i) ? " checked" : ""}>${d}</label>`).join("")}</fieldset>
    <div class="jb-row"><label>Most one run may spend <span class="jb-usd">$<input name="cost_limit" type="number" min="0.01" step="0.01" value="${esc(j.cost_limit ?? 0.25)}" required></span></label>
      <label>Most a month <span class="jb-usd">$<input name="month_limit" type="number" min="0.01" step="0.01" value="${esc(j.month_limit ?? "")}" placeholder="no limit"></span></label></div>
    <div class="jb-row"><label>Project <select name="project">${opt("", "None", j.project || "")}${(projects || []).map((p) => opt(p.id, p.name, j.project || "")).join("")}</select></label>
      <label>Team size <select name="size">${opt("auto", "Bubs decides", j.size)}${opt("small", "Small", j.size)}${opt("medium", "Medium", j.size)}${opt("large", "Large", j.size)}</select></label></div>
    <label class="jb-check"><input type="checkbox" name="if_missed"${j.if_missed === "once" ? " checked" : ""}> If Bubs was closed at that time, run it once when Bubs opens (after two minutes). Otherwise that time is skipped.</label>
    <p class="hint">Jobs run on this computer with your own AI key, only while Bubs is open. A job's run stops when it reaches its limit. Anything that asks for your yes still waits for you.</p>
    ${err ? `<p class="jb-err" role="alert">${esc(err)}</p>` : ""}
    <div class="row-btns"><button type="submit">${j.id ? "Save" : "Make the job"}</button><button type="button" class="quiet" data-job-cancel>Cancel</button>${j.id ? `<button type="button" class="quiet danger" data-job-delete="${esc(j.id)}">Delete</button>` : ""}</div>
  </form>`;
}

/** The job the form describes, in the engine's shape. Throws Error with words for the person. */
export function readForm(f) {
  const v = (n) => (f.elements[n] ? f.elements[n].value : "");
  const kind = v("kind");
  const schedule = { kind };
  if (kind === "hourly") schedule.every = Math.round(Number(v("every")));
  else schedule.at = v("at");
  if (kind === "weekly") schedule.days = [...f.querySelectorAll('input[name="day"]:checked')].map((x) => Number(x.value));
  if (kind === "once") schedule.on = v("on");
  if (kind === "weekly" && !schedule.days.length) throw new Error("Pick at least one day.");
  if (kind === "once" && !schedule.on) throw new Error("Pick the date.");
  const cost = Number(v("cost_limit"));
  if (!(cost > 0)) throw new Error("Say the most one run may spend, in dollars.");
  const month = v("month_limit").trim() === "" ? null : Number(v("month_limit"));
  if (!v("goal").trim()) throw new Error("Say what the team should do each time.");
  return { name: v("name").trim(), goal: v("goal").trim(), project: v("project") || null, size: v("size") || "auto", schedule,
           cost_limit: cost, month_limit: month, if_missed: f.elements.if_missed && f.elements.if_missed.checked ? "once" : "skip" };
}

export function pageHtml(page, now) {
  const jobs = (page && page.jobs) || [];
  const top = `<div class="jb-top"><button type="button" data-job-new>New job</button>${jobs.length ? `<label class="jb-check"><input type="checkbox" data-jobs-pause${page.paused ? " checked" : ""}> Pause all jobs</label>` : ""}</div>`;
  if (!jobs.length) return `${top}<p class="jb-empty">No jobs yet. A job is a request Bubs starts by itself at the times you pick, like "every weekday at 08:00, summarise yesterday's orders". Each one has its own cost limit.</p>`;
  return `${top}<div class="jb-cards">${jobs.map((j) => jobCard(j, page, now)).join("")}</div>`;
}

/** Wire the page. opts: {invoke, root (element), projects() -> [{id, name}], openRun(runId), onError(msg)}. */
export function jobsPage(opts) {
  const { invoke, root } = opts;
  const st = { page: null, editing: null, err: "" };
  const fail = (e) => { const m = String((e && e.message) || e); st.err = m; draw(); opts.onError && opts.onError(m); };
  function draw() {
    if (!root) return;
    if (st.editing) { root.innerHTML = formHtml(st.editing, opts.projects ? opts.projects() : [], st.err); return; }
    root.innerHTML = (st.err ? `<p class="jb-err" role="alert">${esc(st.err)}</p>` : "") + (st.page ? pageHtml(st.page, new Date()) : `<p class="hint">Loading jobs…</p>`);
  }
  async function load() {
    try { st.page = await invoke("jobs_list"); st.err = ""; } catch (e) { return fail(e); }
    draw();
  }
  const find = (id) => ((st.page && st.page.jobs) || []).find((j) => j.id === id);
  root && root.addEventListener("click", async (e) => {
    const b = e.target.closest("button, input[data-jobs-pause]");
    if (!b) return;
    if (b.matches("[data-job-new]")) { st.editing = { ...BLANK }; st.err = ""; return draw(); }
    if (b.matches("[data-job-cancel]")) { st.editing = null; st.err = ""; return draw(); }
    if (b.dataset.jobEdit) { st.editing = { ...find(b.dataset.jobEdit) }; st.err = ""; return draw(); }
    if (b.dataset.jobOpen) return opts.openRun && opts.openRun(b.dataset.jobOpen);
    if (b.matches("[data-jobs-pause]")) {
      try { st.page = await invoke("jobs_pause", { paused: b.checked }); st.err = ""; } catch (x) { return fail(x); }
      return draw();
    }
    if (b.dataset.jobDelete) {
      if (b.dataset.sure !== "1") { b.dataset.sure = "1"; b.textContent = "Delete it? Click again"; return; }
      try { await invoke("job_delete", { id: b.dataset.jobDelete }); st.editing = null; } catch (x) { return fail(x); }
      return load();
    }
    if (b.dataset.jobToggle) {
      const j = find(b.dataset.jobToggle);
      try { await invoke("job_save", { id: j.id, job: { enabled: !j.enabled } }); } catch (x) { return fail(x); }
      return load();
    }
    if (b.dataset.jobRun) {
      b.disabled = true; b.textContent = "Starting…";
      try { const r = await invoke("job_run", { id: b.dataset.jobRun }); await load(); if (r && r.id && opts.openRun) opts.openRun(r.id); }
      catch (x) { fail(x); }
    }
  });
  root && root.addEventListener("change", (e) => {
    if (e.target.name !== "kind") return;
    const k = e.target.value, f = e.target.form;
    f.querySelector('[data-jb="at"]').hidden = k === "hourly";
    f.querySelector('[data-jb="every"]').hidden = k !== "hourly";
    f.querySelector('[data-jb="on"]').hidden = k !== "once";
    f.querySelector('[data-jb="days"]').hidden = k !== "weekly";
  });
  root && root.addEventListener("submit", async (e) => {
    e.preventDefault();
    let job;
    try { job = readForm(e.target); } catch (x) { st.err = x.message; st.editing = { ...st.editing, ...safeRead(e.target) }; return draw(); }
    try { await invoke("job_save", { id: st.editing.id || null, job }); st.editing = null; st.err = ""; } catch (x) { st.editing = { ...st.editing, ...job }; return fail(x); }
    load();
  });
  function safeRead(f) { try { return readForm(f); } catch { return {}; } }
  return { load, draw, state: st };
}
