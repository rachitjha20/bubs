// How the team's messages look: shared by Pip's panel and the full window. makeRender(ui) reads the
// squad, the open "Show work" blocks and the approvals from the page's own state object.
import { fmtTokens } from "./squad.js";
import { bot, pip } from "./avatars.js";
import { elapsed, shortTitle, taskPhase } from "./chat.js";
import { readApproval } from "./home.js";
import { describeApproval, approvalCard, toolWords } from "./approvals.js";

/** Copy a message's words; says whether it worked. The button then reads "Copied" for a moment. */
export async function copyMessage(ui, btn) {
  const text = ui.copies && ui.copies.get(btn.dataset.copy);
  if (!text) return false;
  let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; } catch {
    const t = document.createElement("textarea");   // older WebKitGTK without the async clipboard
    t.value = text; t.style.position = "fixed"; t.style.opacity = "0";
    document.body.appendChild(t); t.select();
    try { ok = document.execCommand("copy"); } catch { ok = false; }
    t.remove();
  }
  const label = btn.querySelector("span");
  if (label) { label.textContent = ok ? "Copied" : "Couldn't copy"; setTimeout(() => { label.textContent = "Copy"; }, 1600); }
  btn.classList.toggle("done", ok);
  return ok;
}

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export function makeRender(ui) {
  const CHECK = `<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2 5.2 4.1 7.3 8 3" fill="none" stroke="#fff" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  const BANG = `<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M5 2.2v3.4" stroke="#fff" stroke-width="1.7" stroke-linecap="round"/><circle cx="5" cy="7.7" r=".95" fill="#fff"/></svg>`;
  const CROSS = `<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M3 3l4 4M7 3 3 7" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/></svg>`;
  const PHASE_FACE = { active: "working", done: "done", unfinished: "thinking", failed: "error", waiting: "thinking", queued: "idle", stopped: "idle" };
  function avatar(a, phase, size = 26) {
    const mark = phase === "done" ? `<span class="tick">${CHECK}</span>` : phase === "waiting" ? `<span class="tick wait">${BANG}</span>`
      : phase === "failed" ? `<span class="tick bad">${CROSS}</span>` : "";
    return `<span class="av" data-phase="${phase}" style="--c:${esc(a.color)}">${a.id === "manager" ? pip(PHASE_FACE[phase] || "idle", { size }) : bot(a.color, PHASE_FACE[phase] || "idle", { size })}${mark}</span>`;
  }
  function agentPhase(a, sq) {
    const mine = sq.tasks.filter((t) => t.agent === a.id).map((t) => taskPhase(t.status));
    for (const p of ["active", "waiting", "failed", "queued", "done"]) if (mine.includes(p)) return p === "queued" && mine.includes("done") ? "active" : p;
    return a.state === "working" || a.state === "thinking" ? "active" : a.state === "done" ? "done" : a.state === "error" ? "failed" : "queued";
  }

  function timeOf(at) {
    return at ? new Date(at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false }) : "";
  }

  const TEAM_LABEL = { lead: "Lead", core: "Core", strategy: "Strategy", product: "Product", engineering: "Engineering",
    growth: "Growth", operations: "Operations", ops: "Operations", custom: "Your role" };
  const roleLabel = (a) => TEAM_LABEL[a.team] || (a.team ? a.team[0].toUpperCase() + a.team.slice(1) : "");

  // A little Markdown, escaped first: headings, bullets, **bold** and `code`. Nothing else is interpreted.
  function md(text) {
    return esc(text).split("\n").map((line) => {
      let l = line.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
      const h = l.match(/^#{1,6}\s+(.*)$/);
      if (h) return `<span class="md-h">${h[1]}</span>`;
      const li = l.match(/^\s*[-*]\s+(.*)$/);
      if (li) return `<span class="md-li">${li[1]}</span>`;
      return l;
    }).join("\n");
  }

  // A result shows its first lines; "Show work" opens the rest.
  function clampBlock(id, text, cls, lines, label = "Show work") {
    const open = ui.open.has(id);
    const long = text.length > lines * 52 || text.split("\n").length > lines;
    return `<div class="${cls}${long && !open ? " clamped" : ""}" style="--lines:${lines}">${md(text.trim())}</div>`
      + (long ? `<button type="button" class="more" data-more="${esc(id)}" aria-expanded="${open}">${open ? "Show less" : label}</button>` : "");
  }

  const agentOf = (id) => (ui.squad.agents.find((x) => x.id === id)) || { id, name: id, color: "#9C9381", state: "idle", team: "custom" };
  const mention = (a) => `<button type="button" class="at" data-agent="${esc(a.id)}" style="--c:${esc(a.color)}">@${esc(a.name)}</button>`;
  const tokText = (n, soFar) => (n ? `<span class="num">${fmtTokens(n)}</span> tokens${soFar ? " so far" : ""}` : "");
  function foot(...parts) {
    const p = parts.filter(Boolean);
    return p.length ? `<div class="m-foot">${p.map((x) => `<span>${x}</span>`).join("")}</div>` : "";
  }

  function planBody(m) {
    const done = m.items.filter((it) => it.phase === "done").length;
    const owners = [...new Map(m.items.map((it) => [it.agent.id, it.agent])).values()];
    const right = (it) => {
      const t = ui.squad.tasks.find((x) => x.id === it.id) || {};
      if (it.phase === "done" && t.started && t.ended) return `<span class="num">${elapsed(t.started, t.ended)}</span>`;
      if (it.phase === "active" && t.started) return `<span class="num" data-since="${t.started}">${elapsed(t.started)}</span>`;
      return { waiting: "needs you", failed: "failed", stopped: "stopped", queued: "next" }[it.phase] || "";
    };
    return `<p>${esc(m.text)} Handing out to ${owners.map(mention).join(" ")}.</p>
      <div class="plan"><div class="plan-head"><span>Plan</span><span>${done} of ${m.items.length} done</span></div>
      <ol>${m.items.map((it) => `<li class="${it.phase}"><span class="mark" aria-label="${PHASE_LABEL[it.phase]}">${it.phase === "done" ? CHECK : it.phase === "waiting" || it.phase === "unfinished" ? BANG : it.phase === "failed" ? CROSS : ""}</span>
        <span class="p-title">${esc(it.title || it.id)}</span>
        <button type="button" class="p-who" data-agent="${esc(it.agent.id)}" title="${esc(it.agent.name)}" aria-label="${esc(it.agent.name)}">${bot(it.agent.color, PHASE_FACE[it.phase], { size: 16 })}</button>
        <span class="p-r">${right(it)}</span></li>`).join("")}</ol></div>`;
  }

  const PHASE_LABEL = { active: "working", done: "done", unfinished: "not finished", failed: "failed", waiting: "needs you", queued: "waiting", stopped: "stopped" };

  function msgBody(m) {
    switch (m.kind) {
      case "request": return `${typeof ui.msgPics === "function" ? ui.msgPics(m) : ""}<div class="bubble">${esc(m.text)}</div>`;
      case "plan": return planBody(m);
      case "start": return `<p class="event">Started <span class="task-ref">${esc(taskTitle(m.task))}</span>${/attempt/.test(m.text) ? `, ${esc(m.text.match(/attempt \d+/)[0])}` : ""}</p>`;
      case "progress": return `${m.tool ? `<p class="tool">${esc(toolWords(m.tool).replace(/^./, (c) => c.toUpperCase()))}…</p>` : ""}
          ${m.note ? `<p class="note">${esc(m.note)}</p>` : ""}
          ${m.text ? `<p class="stream">${esc(m.text.slice(-360))}<span class="caret"></span></p>` : `<div class="typing" aria-label="working"><i></i><i></i><i></i></div>`}
          ${foot(m.since ? `Working for <span data-since="${m.since}">${elapsed(m.since)}</span>` : "", tokText(m.tokens, true))}`;
      case "done": return `<p>${m.unfinished ? `<span class="unfin">Not finished</span>: ${esc(m.unfinished)}` : `<span class="ok">Done</span>${m.title && !m.text ? `: ${esc(m.title)}` : ""}`}</p>
          ${m.text ? clampBlock(m.id, m.text, "work", 4) : ""}${foot(tokText(m.tokens))}`;
      case "failed": return `<p class="bad" title="${esc(m.raw || "")}">${esc(m.text)}</p>${m.next ? `<p class="muted">${esc(m.next)}</p>` : ""}${foot(tokText(m.tokens))}`;
      case "attention": {
        const btns = askButtons(m);
        // With the answer buttons right here, there's no need to send you to the Bubs app.
        const text = btns ? m.text.replace(/ in the Bubs app, under Approvals\.$/, ".").replace(/ Open Approvals in the Bubs app\.?$/, "").replace(/ Answer in the Bubs app\.$/, "") : m.text;
        return `<div class="ask"><p>${esc(text)}</p>${btns}</div>`;
      }
      case "stopped": return `<p class="muted">${esc(m.text)}</p>`;
      case "final": return `<div class="final-card ${esc(m.status)}"><p class="summary">${esc(m.summary)}</p>
          ${m.text ? clampBlock(m.id, m.text, "work", 10, "Show the whole answer") : m.reason ? `<p class="muted">${esc(m.reason)}</p>` : ""}
          ${m.history ? "" : `<button type="button" class="btn read-result" data-show="result">Read the result</button>`}</div>`;
      default: return `<p>${esc(m.text)}${m.typing ? ` <span class="typing inline"><i></i><i></i><i></i></span>` : ""}</p>`;
    }
  }
  // Answer buttons on a "waiting for your OK" message, when the Bubs app holds a matching request.
  function askButtons(m) {
    const agents = ui.squad ? ui.squad.agents : [];
    const all = ui.approvals.map((a) => [readApproval(a, agents), a]);
    const mine = m.task ? all.filter(([r]) => r.task === m.task) : m.id === "approvals" ? all.filter(([r]) => !r.task) : [];
    if (!mine.length) return "";
    // Each one says what it would do (the file, the folder, what goes in it), so a yes is never blind.
    return mine.map(([r, a]) => approvalCard(describeApproval(a, agents), esc, ui.answering.has(r.id))).join("");
  }
  function taskTitle(id) {
    const t = ui.squad && ui.squad.tasks.find((x) => x.id === id);
    return t && t.title ? shortTitle(t.title, ui.squad.goal) : id;
  }

  // A copy button on every message that has words in it. The words are kept here by message id, so the
  // button carries only the id.
  function copyBtn(m) {
    const text = String((m.kind === "final" ? m.text || m.summary : m.text) || "").trim();
    if (!text || m.typing) return "";
    (ui.copies || (ui.copies = new Map())).set(m.id, text);
    return `<button type="button" class="copy" data-copy="${esc(m.id)}" title="Copy this message" aria-label="Copy this message"><svg viewBox="0 0 20 20" aria-hidden="true"><rect x="7" y="7" width="9.5" height="9.5" rx="2" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M13 7V5a1.5 1.5 0 0 0-1.5-1.5h-6A1.5 1.5 0 0 0 4 5v6.5A1.5 1.5 0 0 0 5.5 13H7" fill="none" stroke="currentColor" stroke-width="1.5"/></svg><span>Copy</span></button>`;
  }

  // The row under a message: Copy, plus what the window adds (Reply, keep in the project's knowledge).
  function tools(m) {
    const more = typeof ui.msgTools === "function" ? ui.msgTools(m) : "";
    const c = copyBtn(m);
    return c || more ? `<div class="m-tools">${c}${more}</div>${typeof ui.msgAfter === "function" ? ui.msgAfter(m) : ""}` : "";
  }

  function msgHTML(m, prev) {
    if (m.from === "you") {
      return `<li class="msg you" data-id="${esc(m.id)}">${msgBody(m)}<div class="m-meta">${copyBtn(m)}<span class="num">${timeOf(m.at)}</span></div></li>`;
    }
    const a = agentOf(m.from);
    const cont = prev && prev.from === m.from && prev.kind !== "request";
    const phase = m.kind === "progress" ? "active" : m.kind === "failed" ? "failed" : m.kind === "done" ? "done"
      : m.kind === "attention" ? "waiting" : m.kind === "start" ? "active" : "queued";
    return `<li class="msg ${m.from === "manager" ? "captain" : "agent"} k-${m.kind}${cont ? " cont" : ""}" data-id="${esc(m.id)}">
      <button type="button" class="m-av" data-agent="${esc(a.id)}" aria-label="${esc(a.name)}" tabindex="-1">${cont ? "" : avatar(a, m.kind === "progress" ? "active" : m.kind === "done" ? "done" : m.kind === "failed" ? "failed" : "queued")}</button>
      <div class="m-main">
        ${cont ? "" : `<div class="m-head"><button type="button" class="m-name" data-agent="${esc(a.id)}">${esc(a.name)}</button>
          <span class="m-role">${esc(roleLabel(a))}</span><span class="m-at num">${timeOf(m.at)}</span></div>`}
        ${msgBody(m)}${tools(m)}
      </div></li>`;
  }

  return { copyBtn, CHECK, BANG, CROSS, PHASE_FACE, PHASE_LABEL, avatar, agentPhase, timeOf, roleLabel, md, clampBlock, agentOf, mention, tokText, foot, planBody, msgBody, askButtons, taskTitle, msgHTML };
}
