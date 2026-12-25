/* Bubs corner widget: cute bots that show what each agent is doing.
 * Embed anywhere:  <script src="bubs-widget.js" data-src="/status.json"></script>
 * Without a reachable data-src it runs a demo so you can see it move.          */
(() => {
  const me = document.currentScript;
  const SRC = (me && me.dataset.src) || "/status.json";
  const POS = (me && me.dataset.position) || "bottom-right";
  const DEFAULT_ROSTER = {
    manager: { emoji: "🧠", name: "Captain", color: "#FF7043", team: "lead", summary: "plans and delegates" },
    "idea-analyst": { emoji: "🔮", name: "Oracle", color: "#a46bff", team: "strategy", summary: "idea gate" },
    researcher: { emoji: "🔎", name: "Scout-R", color: "#1fb6ff", team: "core", summary: "research" },
    critic: { emoji: "⚖️", name: "Judge", color: "#ff5c8a", team: "core", summary: "critical thinking" },
    architect: { emoji: "📐", name: "Blueprint", color: "#4b7bec", team: "engineering", summary: "architect" },
    "db-engineer": { emoji: "🗄️", name: "Schema", color: "#20bf6b", team: "engineering", summary: "DB engineer" },
    developer: { emoji: "💻", name: "Dev", color: "#26de81", team: "engineering", summary: "developer" },
    marketer: { emoji: "📣", name: "Buzz", color: "#fd9644", team: "growth", summary: "marketing" },
    sales: { emoji: "💼", name: "Closer", color: "#eb3b5a", team: "growth", summary: "sales" },
    caller: { emoji: "📞", name: "Ring", color: "#fc5c65", team: "growth", summary: "calling" },
  };
  const MAX_DOCK = 7;
  const css = `
  :host{all:initial}
  *{box-sizing:border-box;font-family:ui-rounded,"SF Pro Rounded","Nunito",system-ui,sans-serif}
  .wrap{position:fixed;${POS.includes("left") ? "left" : "right"}:18px;${POS.includes("top") ? "top" : "bottom"}:18px;
    z-index:2147483000;display:flex;flex-direction:column;align-items:${POS.includes("left") ? "flex-start" : "flex-end"};gap:22px;
    --bg:#ffffff;--fg:#1d1b2e;--mut:#6d6a85;--line:#ece9f6;--chip:#f6f4fc;--shadow:0 10px 40px rgba(60,40,140,.18)}
  @media (prefers-color-scheme:dark){.wrap{--bg:#1b1a26;--fg:#f1effa;--mut:#a29fbb;--line:#2c2a3c;--chip:#242233;--shadow:0 10px 40px rgba(0,0,0,.5)}}
  .dock{display:flex;align-items:flex-end;gap:2px;padding:8px 10px 6px;background:var(--bg);border-radius:999px;
    box-shadow:var(--shadow);cursor:pointer;border:1px solid var(--line);transition:transform .2s}
  .dock:hover{transform:translateY(-2px)}
  .bot{position:relative;width:34px;height:40px;display:flex;justify-content:center;transition:transform .3s}
  .bot svg{width:34px;height:40px;overflow:visible}
  .bot.working{animation:hop .7s ease-in-out infinite}
  .bot.thinking{animation:sway 1.6s ease-in-out infinite}
  .bot.idle{opacity:.55;transform:scale(.86)}
  .bot.done{animation:pop .5s ease-out 1}
  .bot.error{animation:shake .4s linear 2}
  @keyframes hop{0%,100%{transform:translateY(0)}50%{transform:translateY(-5px)}}
  @keyframes sway{0%,100%{transform:rotate(-5deg)}50%{transform:rotate(5deg)}}
  @keyframes pop{0%{transform:scale(1)}40%{transform:scale(1.25)}100%{transform:scale(1)}}
  @keyframes shake{0%,100%{transform:translateX(0)}25%{transform:translateX(-3px)}75%{transform:translateX(3px)}}
  .eye{animation:blink 4s infinite;transform-box:fill-box;transform-origin:center}
  @keyframes blink{0%,92%,100%{transform:scaleY(1)}95%{transform:scaleY(.1)}}
  .ant{transform-box:fill-box;transform-origin:center}
  .working .ant{animation:glow .8s ease-in-out infinite}
  @keyframes glow{50%{filter:brightness(1.6) drop-shadow(0 0 4px currentColor)}}
  .bubble{position:absolute;top:-16px;left:50%;transform:translateX(-50%);background:var(--bg);border:1px solid var(--line);
    border-radius:10px;padding:3px 6px;display:none;gap:3px;box-shadow:0 2px 8px rgba(0,0,0,.08)}
  .working .bubble,.thinking .bubble{display:flex}
  .bubble i{width:4px;height:4px;border-radius:50%;background:var(--mut);animation:dot 1.2s infinite}
  .bubble i:nth-child(2){animation-delay:.15s}.bubble i:nth-child(3){animation-delay:.3s}
  .thinking .bubble i{animation-duration:2s}
  @keyframes dot{0%,60%,100%{opacity:.3;transform:translateY(0)}30%{opacity:1;transform:translateY(-3px)}}
  .zz{position:absolute;top:-8px;right:-2px;font-size:9px;color:var(--mut);display:none;animation:zz 2.4s infinite}
  .idle .zz{display:block}
  @keyframes zz{0%{opacity:0;transform:translate(0,4px)}50%{opacity:1}100%{opacity:0;transform:translate(4px,-6px)}}
  .meter{width:6px;height:34px;margin-left:6px;border-radius:6px;background:var(--chip);overflow:hidden;display:flex;align-items:flex-end;align-self:center}
  .meter b{display:block;width:100%;background:linear-gradient(#ff7a59,#7c5cff);transition:height .5s}
  .panel{width:min(340px,calc(100vw - 36px));max-height:min(520px,70vh);overflow:auto;background:var(--bg);color:var(--fg);border-radius:20px;
    box-shadow:var(--shadow);border:1px solid var(--line);padding:14px 14px 10px;display:none;font-size:13px}
  .open .panel{display:block;animation:rise .2s ease-out}
  @keyframes rise{from{opacity:0;transform:translateY(8px)}}
  .hd{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px}
  .hd b{font-size:14px}.x{border:0;background:var(--chip);color:var(--mut);border-radius:50%;width:24px;height:24px;cursor:pointer}
  .goal{color:var(--mut);margin-bottom:10px;line-height:1.35}
  .stats{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:10px}
  .stat{background:var(--chip);border-radius:12px;padding:7px 8px}
  .stat small{display:block;color:var(--mut);font-size:10.5px}.stat span{font-weight:700;font-size:15px}
  .bar{height:6px;background:var(--chip);border-radius:6px;overflow:hidden;margin:-2px 0 10px}
  .bar b{display:block;height:100%;background:linear-gradient(90deg,#2ecc71,#f5c400,#ff5c8a);transition:width .5s}
  .row{display:flex;align-items:center;gap:8px;padding:6px 4px;border-top:1px solid var(--line)}
  .row .av{width:26px;height:30px;flex:none}.row .av svg{width:26px;height:30px}
  .row .nm{flex:1;min-width:0}.row .nm b{font-size:12.5px}.row .nm small{color:var(--mut);margin-left:4px;font-size:10.5px}
  .row .nm div{color:var(--mut);font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .pill{font-size:10.5px;padding:2px 7px;border-radius:999px;background:var(--chip);color:var(--mut);flex:none}
  .pill.working{background:#e7f8ee;color:#1e8f50}.pill.thinking{background:#eef0ff;color:#5a4bd6}
  .pill.done{background:#e9f6ff;color:#1677b8}.pill.error{background:#ffe9ef;color:#c4204f}
  @media (prefers-color-scheme:dark){.pill.working{background:#16342a;color:#6be3a0}.pill.thinking{background:#26224a;color:#a99cff}
    .pill.done{background:#132b3d;color:#7cc6ff}.pill.error{background:#3d1622;color:#ff8aa9}}
  .tok{font-variant-numeric:tabular-nums;color:var(--mut);font-size:11px;width:38px;text-align:right;flex:none}
  .ev{margin-top:8px;border-top:1px solid var(--line);padding-top:6px;color:var(--mut);font-size:11px;line-height:1.55}
  .team{font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--mut);margin:10px 4px 2px;font-weight:700}
  .more{align-self:center;font-size:11px;color:var(--mut);padding:0 4px;font-weight:700}
  .brand{display:inline-flex;align-items:center;gap:6px}.brand-pip svg{width:20px;height:22px;display:block}
  .demo{font-size:10px;color:var(--mut);text-align:center;margin-top:6px}
  /* Pip in the dock moves like a bird (the same 9 s loop as the README): wing flaps, a turn of the head, pecks and a hop. */
  .bot .pp-all,.bot .pp-squash,.bot .pp-lean,.bot .pp-breath,.bot .pp-head,.bot .pp-wing{transform-box:fill-box}
  .bot .pp-all{transform-origin:50% 100%;animation:pp-hop 9s ease-in-out infinite}.bot .pp-squash{transform-origin:50% 100%;animation:pp-squash 9s ease-in-out infinite}
  .bot .pp-lean{transform-origin:50% 100%;animation:pp-lean 9s ease-in-out infinite}.bot .pp-breath{transform-origin:50% 100%;animation:pp-breath 3s ease-in-out infinite}
  .bot .pp-head{transform-origin:50% 92%;animation:pp-head 9s ease-in-out infinite}
  .bot .pp-wl{transform-origin:95% 8%;animation:pp-flapL 9s ease-in-out infinite}.bot .pp-wr{transform-origin:5% 8%;animation:pp-flapR 9s ease-in-out infinite}
  @keyframes pp-breath{0%,100%{transform:scale(1,1)}50%{transform:scale(1.015,1.03)}}
  @keyframes pp-head{0%,20%{transform:rotate(0) translateY(0)}25%,33%{transform:rotate(6deg)}38%,46%{transform:rotate(-7deg)}50%,54%{transform:rotate(0) translateY(0)}57%{transform:translateY(5px)}59%{transform:translateY(0)}62%{transform:translateY(5px)}64%,100%{transform:translateY(0) rotate(0)}}
  @keyframes pp-lean{0%,20%{transform:rotate(0)}25%,33%{transform:rotate(3deg)}38%,46%{transform:rotate(-3deg)}50%,54%{transform:rotate(0) scaleY(1)}57%,62%{transform:scaleY(.96)}59%{transform:scaleY(1)}64%,100%{transform:rotate(0) scaleY(1)}}
  @keyframes pp-hop{0%,74%{transform:translateY(0)}79%{transform:translateY(-12px)}84%{transform:translateY(0)}87%{transform:translateY(-4px)}90%,100%{transform:translateY(0)}}
  @keyframes pp-squash{0%,71%{transform:scale(1,1)}74%{transform:scale(1.06,.92)}78%{transform:scale(.97,1.04)}84%{transform:scale(1.07,.92)}87%,100%{transform:scale(1,1)}}
  @keyframes pp-flapL{0%,6%,17%,72%,90%,100%{transform:rotate(0)}8%,12%,16%{transform:rotate(38deg)}10%,14%{transform:rotate(-8deg)}75%,79%,83%{transform:rotate(42deg)}77%,81%,85%{transform:rotate(-6deg)}93%{transform:rotate(10deg)}95%{transform:rotate(0)}}
  @keyframes pp-flapR{0%,6%,17%,72%,90%,100%{transform:rotate(0)}8%,12%,16%{transform:rotate(-38deg)}10%,14%{transform:rotate(8deg)}75%,79%,83%{transform:rotate(-42deg)}77%,81%,85%{transform:rotate(6deg)}93%{transform:rotate(-10deg)}95%{transform:rotate(0)}}
  @media (prefers-reduced-motion:reduce){*{animation:none!important}}`;

  // The Captain is Pip, the coral captain bird (the same drawing as Bubs Desktop and the Bubs app); the face shows the state.
  const pipSVG = (state) => {
    const N = "#172B4D", th = state === "thinking";
    const eyes = state === "done"
      ? `<path d="M41 64 q6 -8 12 0 M67 64 q6 -8 12 0" stroke="${N}" stroke-width="4" fill="none" stroke-linecap="round"/>`
      : state === "idle"
      ? `<path d="M41.5 63 q5.5 4 11 0 M67.5 63 q5.5 4 11 0" stroke="${N}" stroke-width="3.6" fill="none" stroke-linecap="round"/>`
      : state === "error"
      ? `<path d="M42 58 l10 10 M52 58 l-10 10 M68 58 l10 10 M78 58 l-10 10" stroke="${N}" stroke-width="3.6" stroke-linecap="round"/>`
      : `<ellipse class="eye" cx="47" cy="${th ? 61 : 63}" rx="5.5" ry="7" fill="${N}"/><ellipse class="eye" cx="73" cy="${th ? 61 : 63}" rx="5.5" ry="7" fill="${N}"/>
         <circle cx="49" cy="${th ? 58 : 60}" r="2.2" fill="#fff"/><circle cx="75" cy="${th ? 58 : 60}" r="2.2" fill="#fff"/>`;
    const beak = state === "working"
      ? `<path d="M53 69 q7 -3 14 0 l-7 4z" fill="#E7B94C"/><path d="M54 74.5 l6 -1.5 l6 1.5 q-6 5 -12 0z" fill="#D7A63A"/>`
      : `<path d="M53 70 q7 -3 14 0 q-7 9 -14 0z" fill="#E7B94C"/>`;
    return `<svg viewBox="14 10 92 102" aria-hidden="true"><g class="pp-all"><g class="pp-squash">
      <path d="M50 99 v6 m-4 0 h8 M70 99 v6 m-4 0 h8" stroke="#D7A63A" stroke-width="3" stroke-linecap="round"/>
      <g class="pp-lean"><g class="pp-wing pp-wl"><path d="M33 63 q-17 5 -14 26 q10 -2 18 -12 z" fill="#E85A30"/></g>
      <g class="pp-wing pp-wr"><path d="M87 63 q17 5 14 26 q-10 -2 -18 -12 z" fill="#E85A30"/></g>
      <g class="pp-breath"><ellipse cx="60" cy="70" rx="35" ry="32" fill="#FF7043"/><ellipse cx="60" cy="82" rx="22" ry="17" fill="#FFE3D3"/></g>
      <g class="pp-head">${eyes}${beak}
      <path d="M33 44 q2 -20 27 -21 q25 1 27 21z" fill="${N}"/><rect x="33" y="38" width="54" height="6" fill="#FBF8F2"/>
      <path d="M30 44 h60 q-2 7 -30 7 q-28 0 -30 -7z" fill="#0E1C36"/><circle class="ant" cx="60" cy="31" r="3.4" fill="#E7B94C" style="color:#E7B94C"/></g>
    </g></g></g></svg>`;
  };

  const botSVG = (color, state) => {
    const eyes = state === "done"
      ? `<path d="M10 19 q3 -3 6 0 M20 19 q3 -3 6 0" stroke="#fff" stroke-width="2.2" fill="none" stroke-linecap="round"/>`
      : state === "error"
      ? `<path d="M10 16 l5 5 M15 16 l-5 5 M21 16 l5 5 M26 16 l-5 5" stroke="#fff" stroke-width="2" stroke-linecap="round"/>`
      : state === "idle"
      ? `<path d="M10 19 h6 M20 19 h6" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/>`
      : `<ellipse class="eye" cx="13" cy="${state === "thinking" ? 16.5 : 18.5}" rx="2.6" ry="3.2" fill="#fff"/>
         <ellipse class="eye" cx="23" cy="${state === "thinking" ? 16.5 : 18.5}" rx="2.6" ry="3.2" fill="#fff"/>`;
    const mouth = state === "working"
      ? `<ellipse cx="18" cy="25.5" rx="2.2" ry="1.6" fill="#fff" opacity=".9"/>`
      : state === "error" ? `<path d="M14 27 q4 -3 8 0" stroke="#fff" stroke-width="1.8" fill="none" stroke-linecap="round"/>`
      : `<path d="M14.5 24.5 q3.5 3 7 0" stroke="#fff" stroke-width="1.8" fill="none" stroke-linecap="round"/>`;
    return `<svg viewBox="0 0 36 40" aria-hidden="true">
      <line x1="18" y1="7" x2="18" y2="2.5" stroke="${color}" stroke-width="2"/>
      <circle class="ant" cx="18" cy="2.5" r="2.6" fill="${color}" style="color:${color}"/>
      <rect x="3" y="7" width="30" height="26" rx="12" fill="${color}"/>
      <rect x="3" y="7" width="30" height="26" rx="12" fill="url(#g)" opacity=".25"/>
      <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
      ${eyes}${mouth}
      <circle cx="8.5" cy="23.5" r="2" fill="#fff" opacity=".28"/><circle cx="27.5" cy="23.5" r="2" fill="#fff" opacity=".28"/>
      <ellipse cx="18" cy="38" rx="9" ry="1.6" fill="#000" opacity=".1"/>
    </svg>`;
  };

  const host = document.createElement("div");
  host.id = "bubs-widget";
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `<style>${css}</style><div class="wrap" part="wrap">
      <div class="panel" role="dialog" aria-label="Bubs"></div>
      <div class="dock" role="button" tabindex="0" aria-label="Open Bubs panel"><div class="bots" style="display:flex;gap:2px"></div>
        <div class="meter" title="token budget"><b></b></div></div></div>`;
  const wrap = root.querySelector(".wrap"), dock = root.querySelector(".dock"),
    bots = root.querySelector(".bots"), panel = root.querySelector(".panel"), meter = root.querySelector(".meter b");
  const toggle = () => wrap.classList.toggle("open");
  dock.addEventListener("click", toggle);
  dock.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), toggle()));
  (document.body ? Promise.resolve() : new Promise((r) => addEventListener("DOMContentLoaded", r)))
    .then(() => document.body.appendChild(host));

  const k = (n) => (n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n || 0));
  const esc = (s) => String(s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  let lastKey = "";

  function render(d, demo) {
    const roster = d.roster || DEFAULT_ROSTER, m = d.metrics || {};
    const all = Object.keys(roster).filter((id) => id === "manager" || (d.agents[id] && d.agents[id].state !== "idle"));
    const rank = { working: 0, thinking: 1, error: 2, done: 3, idle: 4 };
    const ids = ["manager", ...all.filter((i) => i !== "manager")
      .sort((x, y) => rank[d.agents[x].state] - rank[d.agents[y].state])].slice(0, MAX_DOCK);
    const extra = all.length - ids.length;
    const key = ids.map((id) => id + d.agents[id].state).join() + extra;
    if (key !== lastKey) {
      lastKey = key;
      bots.innerHTML = ids.map((id) => {
        const s = d.agents[id].state;
        return `<div class="bot ${s}" title="${esc(roster[id].name)}: ${s}"><div class="bubble"><i></i><i></i><i></i></div>
          <span class="zz">z</span>${id === "manager" ? pipSVG(s) : botSVG(roster[id].color, s)}</div>`;
      }).join("") + (extra > 0 ? `<span class="more">+${extra}</span>` : "");
    }
    meter.style.height = Math.min(100, m.budget_pct || 0) + "%";
    panel.innerHTML = `
      <div class="hd"><b class="brand"><span class="brand-pip">${pipSVG("awake")}</span>Bubs</b><button class="x" aria-label="Close">×</button></div>
      <div class="goal">${esc(d.goal) || "No goal yet: run <code>bubs.py init</code>"}</div>
      <div class="stats">
        <div class="stat"><small>tokens</small><span>${k(m.tokens_used)}</span><small>of ${k(m.budget)}</small></div>
        <div class="stat"><small>tasks</small><span>${m.tasks_done || 0}/${m.tasks_total || 0}</span><small>done</small></div>
        <div class="stat"><small>efficiency</small><span>${m.efficiency || 0}</span><small>tasks / 10k tok</small></div>
      </div>
      <div class="bar" title="${m.budget_pct || 0}% of budget · mode ${m.mode || "continue"}"><b style="width:${Math.min(100, m.budget_pct || 0)}%"></b></div>
      ${Object.keys(roster).filter((id) => id === "manager" || roster[id].team !== "core" || (d.agents[id] && d.agents[id].state !== "idle"))
        .map((id, i, arr) => {
        const a = d.agents[id] || { state: "idle", tokens: 0 }, r = roster[id];
        const head = i === 0 || roster[arr[i - 1]].team !== r.team ? `<div class="team">${esc(r.team || "team")}</div>` : "";
        return `${head}<div class="row"><div class="av">${id === "manager" ? pipSVG(a.state) : botSVG(r.color, a.state)}</div>
          <div class="nm"><b>${esc(r.name)}</b><small>${esc(r.summary || id)}</small><div>${esc(a.task) || "—"}</div></div>
          <span class="tok">${k(a.tokens)}</span><span class="pill ${a.state}">${a.state}</span></div>`;
      }).join("")}
      ${(d.events || []).length ? `<div class="ev">${d.events.slice(-4).reverse().map((e) => "· " + esc(e.msg)).join("<br>")}</div>` : ""}
      ${demo ? `<div class="demo">demo mode · start <code>bubs.py serve</code> for live data</div>` : ""}`;
    panel.querySelector(".x").onclick = () => wrap.classList.remove("open");
  }

  // ---- demo simulation (used when the status endpoint is unreachable)
  const demo = (() => {
    const flow = [
      ["idea-analyst", "T1: judge idea (trend, usability, audience)"], ["architect", "T2: architecture.md"],
      ["db-engineer", "T3: schema + migration"], ["marketer", "T4: positioning + channels"],
      ["developer", "T5: booking API (MVP slice)"], ["sales", "T6: pitch, emails, pricing"],
      ["caller", "T7: call script + objections"], ["critic", "T8: claims match the build?"],
    ];
    const st = { goal: "AI appointment reminders for dental clinics", agents: {}, tasks: [], events: [], metrics: {} };
    let tick = 0;
    return () => {
      const step = Math.floor(tick / 2) % (flow.length + 2), phase = tick % 2;
      Object.keys(DEFAULT_ROSTER).forEach((id) => (st.agents[id] = st.agents[id] || { state: "idle", task: "", tokens: 0 }));
      if (step === 0 && phase === 0) { Object.values(st.agents).forEach((a) => Object.assign(a, { state: "idle", task: "", tokens: 0 })); st.events = []; }
      flow.forEach(([id, task], i) => {
        const a = st.agents[id];
        // parallel phase: steps 2-6 run two at a time
        const active = i === step || (i >= 2 && i <= 6 && i === step + 1);
        if (i < step) { a.state = "done"; a.task = task; }
        else if (active) { a.state = phase ? "working" : "thinking"; a.task = task; a.tokens += 900; }
      });
      if (phase === 1 && step > 0 && step <= flow.length) st.events.push({ msg: `${flow[step - 1][0]} → done` });
      if (step === 1 && phase === 0) st.events.push({ msg: "🔮 VERDICT: GO 21/25 · audience: sector (dental clinics)" });
      st.agents.manager = { state: step >= flow.length ? "done" : "working", task: step >= flow.length ? "board report delivered" : "running the company", tokens: 1200 + tick * 60 };
      const used = Object.values(st.agents).reduce((s, a) => s + a.tokens, 0), done = Math.min(step, flow.length);
      st.metrics = { tokens_used: used, budget: 80000, budget_pct: +(100 * used / 80000).toFixed(1), tasks_done: done, tasks_total: flow.length,
        efficiency: used ? +(done / (used / 10000)).toFixed(2) : 0, mode: "continue" };
      tick++;
      return st;
    };
  })();

  let live = null;
  async function poll() {
    try {
      if (location.protocol === "file:") throw 0;
      const r = await fetch(SRC, { cache: "no-store" });
      if (!r.ok) throw 0;
      live = true;
      render(await r.json(), false);
    } catch {
      if (live) { live = false; }
      render(demo(), true);
    }
  }
  poll();
  setInterval(poll, 1000);
  window.BubsWidget = { open: () => wrap.classList.add("open"), close: () => wrap.classList.remove("open") };
})();
