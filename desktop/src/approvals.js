// What a teammate is asking your OK for, in plain words: the action, the file and folder, and what would go
// in it. Built from the approval Rust passes on (summary, folder, preview). Pure functions, so the tests
// can check them without a window.
import { readApproval } from "./home.js";

/** Built-in tools in words: what pressing "Allow once" lets the teammate do. */
const TOOLS = {
  write_file: { verb: "Save a file", risk: "It creates the file, or replaces it if one with that name is there." },
  delete_file: { verb: "Delete a file", risk: "The file is removed from the folder." },
  read_file: { verb: "Read a file", risk: "" },
  list_files: { verb: "Look inside a folder", risk: "" },
  start_app: { verb: "Start the app it built", risk: "It installs what the app needs and runs it for a short while, in the work folder only." },
  memory_search: { verb: "Search your Bubs memory", risk: "" },
};

const fmtSize = (n) => (n >= 1000 ? `${(n / 1000).toFixed(n >= 10000 ? 0 : 1)}k` : String(n));

/** A tool's name in words, for "Using …" lines: "saving a file" for write_file. */
export function toolWords(name) {
  const t = TOOLS[name];
  return t ? t.verb.charAt(0).toLowerCase() + t.verb.slice(1) : String(name || "").replace(/[_-]+/g, " ");
}

/** The last part of a folder path, for short lines ("cafe" for /home/me/Projects/cafe). */
export function folderName(path) {
  const p = String(path || "").replace(/[\\/]+$/, "");
  return p.split(/[\\/]/).pop() || p;
}

/**
 * One approval, ready to show: {id, who, title, text, path, where, body, more, risk}.
 * title is the action ("Save a file"), path the file, where the full folder, body the start of what
 * would be written, more a line about how much there is ("120 lines, 4.1k characters").
 */
export function describeApproval(a, agents = []) {
  const r = readApproval(a, agents);
  if (r.who === "A teammate") {   // a tool call doesn't say whose it is: the one teammate at work, if only one is
    const busy = (agents || []).filter((x) => x.id !== "manager" && ["working", "thinking", "waiting"].includes(x.state));
    if (busy.length === 1 && busy[0].name) r.who = busy[0].name;
  }
  const pv = (a && a.preview) || {};
  const folder = (a && a.folder) || "";
  if (r.kind !== "tool") {
    const task = (pv && pv.task) || r.what;
    return { id: r.id, kind: "task", who: r.who, title: "Start this part of the work", text: `${r.who} wants to go ahead with:`,
      path: "", where: folder, body: task, more: "", risk: "It may use the AI and cost a little of your limit.", args: [] };
  }
  const name = String(r.what || "").trim();
  const t = TOOLS[name] || { verb: `Use ${name.replace(/[_-]+/g, " ")}`, risk: "" };
  let path = "", body = "", more = "";
  const args = [];
  for (const [k, v] of Object.entries(pv || {})) {
    if (k === "path" && typeof v === "string") { path = v; continue; }
    if (v && typeof v === "object" && typeof v.text === "string") {
      if (!body) {
        body = v.text;
        more = `${v.lines} line${v.lines === 1 ? "" : "s"}, ${fmtSize(v.chars)} characters`;
      } else args.push([k, v.text.slice(0, 200)]);
      continue;
    }
    if (typeof v === "string" && (k === "content" || k === "text") && !body) {
      body = v;
      more = `${v.split("\n").length} line${v.split("\n").length === 1 ? "" : "s"}, ${fmtSize(v.length)} characters`;
      continue;
    }
    args.push([k, typeof v === "string" ? v : JSON.stringify(v)]);
  }
  const verb = t.verb;
  const text = path ? `${r.who} wants to ${verb.charAt(0).toLowerCase() + verb.slice(1)}: ${path}` : `${r.who} wants to ${verb.charAt(0).toLowerCase() + verb.slice(1)}.`;
  return { id: r.id, kind: "tool", tool: name, who: r.who, title: verb, text, path, where: folder, body, more, risk: t.risk, args, forRun: !!(a && a.run_scope) };
}

/** The card for one approval, as HTML. esc is the page's HTML escaper. busy disables the buttons. */
export function approvalCard(d, esc, busy = false) {
  const where = d.where ? `<div class="ap-where" title="${esc(d.where)}"><span>in</span> <b>${esc(folderName(d.where))}</b> <small>${esc(d.where)}</small></div>` : "";
  const file = d.path ? `<div class="ap-file"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5.5 2.5h6l3 3v12h-9z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg><code>${esc(d.path)}</code></div>` : "";
  const body = d.body ? `<details class="ap-body"${d.body.length < 400 ? " open" : ""}><summary>${d.kind === "task" ? "The task" : "What goes in it"}${d.more ? ` <small>${esc(d.more)}</small>` : ""}</summary><pre>${esc(d.body)}</pre></details>` : "";
  const args = d.args.length ? `<dl class="ap-args">${d.args.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>` : "";
  const risk = d.risk ? `<p class="ap-risk">${esc(d.risk)}</p>` : "";
  return `<div class="ap" data-ap="${esc(d.id)}"><div class="ap-head"><b>${esc(d.title)}</b><span>${esc(d.who)} is asking</span></div>
    ${file}${where}${body}${args}${risk}
    <div class="acts"><button type="button" class="btn primary" data-answer="allow" data-id="${esc(d.id)}" ${busy ? "disabled" : ""}>Allow once</button>
    ${d.forRun ? `<button type="button" class="btn" data-answer="run" data-id="${esc(d.id)}" ${busy ? "disabled" : ""} title="Every file this request saves in ${esc(d.where || "its folder")} goes ahead without asking. Deletes and anything outside still ask.">Allow all saves in this folder</button>` : ""}
    <button type="button" class="btn" data-answer="skip" data-id="${esc(d.id)}" ${busy ? "disabled" : ""}>Skip it</button></div>
    ${d.forRun ? `<p class="ap-risk">“Allow all saves” lasts until this request ends. Deleting a file, or anything outside the folder, still asks you.</p>` : ""}</div>`;
}
