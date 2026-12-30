// The full window's right column: Team, Files and Preview tabs.
//
// Files lists the team's folder (the Bubs app's workspace) and opens a file in a small code editor
// (CodeMirror 6, bundled in vendor/). Saving goes through Rust, which checks the path is inside that
// folder and that the file didn't change since it was opened. Preview shows the team's built files
// (bubsfiles: address, served by Rust from the same folder) or an app running on this computer; any
// other site opens in a separate preview window that can't reach Bubs.

/** Files changed since `since` (ms): the ones the current chat's requests wrote. */
export function changedSince(entries, since) {
  if (!since) return [];
  return (entries || []).filter((e) => !e.dir && e.mtime >= since - 1000).map((e) => e.path);
}

/** Rows to draw for the file list: folders open or closed, files under open folders only. */
export function treeRows(entries, open, changed) {
  const ch = new Set(changed || []);
  const rows = [];
  for (const e of entries || []) {
    const parts = e.path.split("/");
    let hidden = false;
    for (let i = 1; i < parts.length; i++) if (!open.has(parts.slice(0, i).join("/"))) { hidden = true; break; }
    if (hidden) continue;
    const name = parts[parts.length - 1];
    const changedInside = e.dir && [...ch].some((p) => p.startsWith(e.path + "/"));
    rows.push({ path: e.path, name, dir: !!e.dir, depth: parts.length - 1, open: e.dir && open.has(e.path), changed: ch.has(e.path) || changedInside });
  }
  return rows;
}

const LANGS = {
  js: "javascript", mjs: "javascript", cjs: "javascript", jsx: "jsx", ts: "typescript", tsx: "tsx",
  py: "python", html: "html", htm: "html", vue: "html", svelte: "html", css: "css", scss: "css",
  json: "json", md: "markdown", markdown: "markdown", rs: "rust", php: "php",
};
/** Which language mode a file opens in ("" = plain text). */
export function langFor(path) {
  const m = /\.([a-z0-9]+)$/i.exec(path || "");
  return m ? LANGS[m[1].toLowerCase()] || "" : "";
}
const LANG_NAMES = { javascript: "JavaScript", jsx: "JavaScript (JSX)", typescript: "TypeScript", tsx: "TypeScript (TSX)", python: "Python", html: "HTML", css: "CSS", json: "JSON", markdown: "Markdown", rust: "Rust", php: "PHP", "": "Plain text" };
export const langName = (l) => LANG_NAMES[l] || "Plain text";

/** Where the team's built files are served: bubsfiles://localhost/ (Linux, macOS) or http://bubsfiles.localhost/ (Windows). */
export function filesBase(windows) {
  return windows ? "http://bubsfiles.localhost/" : "bubsfiles://localhost/";
}

/** What Preview offers first: the built page if there is one, else a hint for an app that needs starting. */
export function previewStart(entries, windows) {
  const top = new Set((entries || []).filter((e) => !e.path.includes("/")).map((e) => e.path));
  if (top.has("index.html")) return { url: filesBase(windows), note: "" };
  for (const d of ["public", "dist", "build", "site", "docs"]) {
    if ((entries || []).some((e) => e.path === `${d}/index.html`)) return { url: filesBase(windows) + d + "/", note: "" };
  }
  if (top.has("package.json")) return { url: "", note: "This app needs starting first (for example npm run dev). Then type the address it shows, such as localhost:5173." };
  return { url: "", note: "Nothing to preview yet. Type the address of an app running on this computer, such as localhost:3000, or any web address." };
}

/** The address bar's text for a preview address: bubsfiles addresses read as "Team's files /path". */
export function shownAddress(url, windows) {
  const base = filesBase(windows);
  return url && url.startsWith(base) ? "Team's files / " + url.slice(base.length) : url || "";
}

import { boxAt, dragBox, pickedLabel, pickName, pointedOf, pointAddress, kindOf, cropPick, dataUrl } from "./pictures.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/**
 * Wire the tabs. `since()` gives the start (ms) of the chat on screen, for the "changed" marks, and
 * `run()` its last run (its folder is the one listed);
 * `onTab(tab)` lets the window re-lay itself out.
 */
export function workspace({ invoke, $, since, run, onTab, dark, point }) {
  const windows = /Windows/i.test(navigator.userAgent);
  const st = {
    tab: "team", entries: [], root: "", name: "", truncated: false, listErr: "", loading: false, open: new Set(),
    file: null, // { path, mtime, text (as saved), lang }
    dirty: false, saveNote: "", saveErr: false, conflict: false,
    url: "", history: [], at: -1, previewNote: "",
    pointing: null, // { snap, picked, where, busy, err } while "Point at it" is on
  };
  let cm = null, view = null, langBox = null, themeBox = null, loadingCm = null;

  async function editorLib() {
    if (!loadingCm) loadingCm = import("./vendor/codemirror.js");
    return loadingCm;
  }
  function themeExt(lib) {
    const { EditorView, HighlightStyle, syntaxHighlighting, tags: t } = lib;
    const hs = HighlightStyle.define([
      { tag: [t.keyword, t.operatorKeyword, t.modifier], color: "var(--cm-kw)" },
      { tag: [t.string, t.special(t.string), t.regexp], color: "var(--cm-str)" },
      { tag: [t.number, t.bool, t.null, t.atom], color: "var(--cm-num)" },
      { tag: [t.comment, t.meta], color: "var(--ink-3)", fontStyle: "italic" },
      { tag: [t.tagName, t.typeName, t.className], color: "var(--cm-tag)" },
      { tag: [t.attributeName, t.propertyName], color: "var(--cm-attr)" },
      { tag: [t.function(t.variableName), t.function(t.propertyName)], color: "var(--cm-fn)" },
      { tag: [t.heading], fontWeight: "600", color: "var(--cm-tag)" },
      { tag: [t.link, t.url], color: "var(--cm-str)", textDecoration: "underline" },
      { tag: t.invalid, color: "var(--bad)" },
    ]);
    return [EditorView.theme({
      "&": { height: "100%", fontSize: "12.5px", backgroundColor: "var(--ground)", color: "var(--ink)" },
      ".cm-scroller": { fontFamily: "var(--mono)", lineHeight: "1.6" },
      ".cm-gutters": { backgroundColor: "var(--ground-2)", color: "var(--ink-3)", borderRight: "1px solid var(--line)" },
      ".cm-activeLine": { backgroundColor: "color-mix(in oklab, var(--ground-3) 45%, transparent)" },
      ".cm-activeLineGutter": { backgroundColor: "var(--ground-3)" },
      ".cm-cursor": { borderLeftColor: "var(--coral)" },
      "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": { backgroundColor: "color-mix(in oklab, var(--coral) 28%, transparent) !important" },
      ".cm-panels": { backgroundColor: "var(--ground-2)", color: "var(--ink)", borderColor: "var(--line)" },
      ".cm-searchMatch": { backgroundColor: "var(--run-wash)" },
      ".cm-tooltip": { backgroundColor: "var(--ground)", border: "1px solid var(--line)" },
    }, { dark: dark() }), syntaxHighlighting(hs)];
  }
  function langExt(lib, lang) {
    switch (lang) {
      case "javascript": return lib.javascript();
      case "jsx": return lib.javascript({ jsx: true });
      case "typescript": return lib.javascript({ typescript: true });
      case "tsx": return lib.javascript({ typescript: true, jsx: true });
      case "python": return lib.python();
      case "html": return lib.html();
      case "css": return lib.css();
      case "json": return lib.json();
      case "markdown": return lib.markdown();
      case "rust": return lib.rust();
      case "php": return lib.php();
      default: return [];
    }
  }

  // ---------------------------------------------------------------- files
  async function loadList() {
    st.loading = true; st.listErr = ""; draw();
    try {
      const r = await invoke("files_list", { run: run() || null });
      st.entries = r.entries || []; st.root = r.root || ""; st.name = r.name || ""; st.truncated = !!r.truncated;
      // Open the folders that hold what this chat changed, so they're in sight.
      for (const p of changedSince(st.entries, since())) {
        const parts = p.split("/");
        for (let i = 1; i < parts.length; i++) st.open.add(parts.slice(0, i).join("/"));
      }
    } catch (err) { st.listErr = String(err); st.entries = []; }
    st.loading = false;
    draw();
  }
  async function openFile(path) {
    if (st.dirty && st.file && st.file.path !== path && !confirmLeave()) return;
    try {
      const r = await invoke("files_read", { path });
      st.file = { path: r.path, mtime: r.mtime, text: r.text, why: r.why || "", lang: langFor(r.path) };
      st.dirty = false; st.saveNote = ""; st.saveErr = false; st.conflict = false;
      await showEditor();
    } catch (err) { st.saveNote = String(err); st.saveErr = true; }
    draw();
  }
  // Leaving unsaved edits takes a second click on the same file within a few seconds (no browser dialogs).
  let leaveArmed = 0;
  function confirmLeave() {
    if (Date.now() - leaveArmed < 4000) { leaveArmed = 0; return true; }
    leaveArmed = Date.now();
    st.saveNote = "You have changes that aren't saved. Save them with Ctrl+S, or click the other file again to drop them.";
    st.saveErr = true; draw();
    return false;
  }
  async function showEditor() {
    const host = $("#ws-editor");
    if (!st.file || st.file.text == null) { if (view) { view.destroy(); view = null; } host.innerHTML = ""; return; }
    cm = await editorLib();
    const { EditorView, EditorState, Compartment, basicSetup, keymap } = cm;
    langBox = langBox || new Compartment();
    themeBox = themeBox || new Compartment();
    const state = EditorState.create({
      doc: st.file.text,
      extensions: [
        keymap.of([{ key: "Mod-s", preventDefault: true, run: () => { save(false); return true; } }]),
        basicSetup, langBox.of(langExt(cm, st.file.lang)), themeBox.of(themeExt(cm)),
        EditorView.updateListener.of((u) => {
          if (!u.docChanged) return;
          const dirty = u.state.doc.toString() !== st.file.text;
          if (dirty !== st.dirty) { st.dirty = dirty; st.saveNote = ""; st.conflict = false; draw(); }
        }),
        EditorView.updateListener.of((u) => { if (u.selectionSet || u.docChanged) drawCursor(u.state); }),
      ],
    });
    if (view) view.setState(state); else view = new EditorView({ state, parent: host });
    drawCursor(state);
    view.focus();
  }
  function drawCursor(state) {
    const head = state.selection.main.head, line = state.doc.lineAt(head);
    const el = $("#ws-pos");
    if (el) el.textContent = `Line ${line.number}, column ${head - line.from + 1}`;
  }
  async function save(force) {
    if (!view || !st.file) return;
    const text = view.state.doc.toString();
    try {
      const r = await invoke("files_save", { path: st.file.path, text, seen: st.file.mtime || 0, force: !!force });
      if (r.conflict) {
        st.conflict = true; st.saveErr = true;
        st.saveNote = "This file changed on disk since you opened it (the team may have written it again).";
      } else {
        st.file.text = text; st.file.mtime = r.mtime; st.dirty = false; st.conflict = false; st.saveErr = false;
        st.saveNote = "Saved.";
        const e = st.entries.find((x) => x.path === st.file.path);
        if (e) e.mtime = r.mtime;
      }
    } catch (err) { st.saveErr = true; st.saveNote = String(err); }
    draw();
  }

  // ---------------------------------------------------------------- preview
  async function go(raw, push = true) {
    if (!raw) return;
    st.previewNote = "";
    if (st.pointing) { st.pointing = null; $("#ws-pask").hidden = true; }
    try {
      const r = await invoke("preview_open", { url: raw });
      if (r.kind === "web") {
        st.previewNote = "That site opened in its own preview window. It can't reach Bubs, your keys or your files.";
      } else {
        st.url = r.url;
        if (push) { st.history = st.history.slice(0, st.at + 1); st.history.push(r.url); st.at = st.history.length - 1; }
        const f = $("#ws-frame");
        f.src = "about:blank";
        setTimeout(() => { f.src = r.url; }, 10);
      }
    } catch (err) { st.previewNote = String(err); }
    draw();
  }
  function step(d) {
    const at = st.at + d;
    if (at < 0 || at >= st.history.length) return;
    st.at = at;
    go(st.history[at], false);
  }

  // ---------------------------------------------------------------- tabs and drawing
  function setTab(tab) {
    st.tab = tab;
    document.body.dataset.ws = tab;
    onTab(tab);
    if (tab === "files") loadList();
    if (tab === "preview") {
      (st.entries.length ? Promise.resolve() : loadList()).then(() => {
        if (!st.url) {
          const s = previewStart(st.entries, windows);
          if (s.url) go(s.url); else { st.previewNote = s.note; draw(); }
        }
      });
    }
    draw();
  }
  function draw() {
    for (const b of document.querySelectorAll("[data-ws-tab]")) {
      b.classList.toggle("on", b.dataset.wsTab === st.tab);
      b.setAttribute("aria-selected", String(b.dataset.wsTab === st.tab));
    }
    const changed = changedSince(st.entries, since());
    const badge = changed.length ? `${changed.length} changed` : "";
    for (const el of document.querySelectorAll("[data-ws-count]")) el.textContent = badge;
    // file list
    const rows = treeRows(st.entries, st.open, changed);
    const list = st.listErr ? `<p class="ws-none">${esc(st.listErr)}</p>`
      : st.loading && !rows.length ? `<p class="ws-none">Reading the folder…</p>`
      : !rows.length ? `<p class="ws-none">The team hasn't written any files yet.</p>`
      : rows.map((r) => `<button type="button" class="ws-row${r.dir ? " dir" : ""}${st.file && st.file.path === r.path ? " on" : ""}" data-path="${esc(r.path)}" data-dir="${r.dir ? 1 : 0}" style="--d:${r.depth}" title="${esc(r.path)}">
          <i aria-hidden="true">${r.dir ? (r.open ? "▾" : "▸") : ""}</i><span>${esc(r.name)}</span>${r.changed ? `<em>${r.dir ? "•" : "changed"}</em>` : ""}</button>`).join("")
        + (st.truncated ? `<p class="ws-none">Only the first ${st.entries.length} entries are listed.</p>` : "");
    const tree = $("#ws-tree");
    if (tree.dataset.html !== list) { tree.innerHTML = list; tree.dataset.html = list; }
    $("#ws-folder").textContent = st.name || "Team's folder";
    $("#ws-folder").title = st.root;
    // editor head
    const f = st.file;
    $("#ws-path").textContent = f ? f.path : "No file open";
    $("#ws-lang").textContent = f ? langName(f.lang) : "";
    $("#ws-pos").hidden = !f || f.text == null;
    $("#ws-state").textContent = !f ? "" : f.text == null ? "Read only" : st.dirty ? "Not saved" : "Saved";
    $("#ws-state").className = "ws-chip " + (!f ? "" : st.dirty ? "warn" : "ok");
    $("#ws-save").hidden = !f || f.text == null;
    $("#ws-save").disabled = !st.dirty;
    const why = $("#ws-why");
    why.hidden = !(f && f.text == null) && !!f;
    why.textContent = !f ? "Pick a file on the left to read or change it. Ctrl+S saves." : f.text == null ? f.why : "";
    const note = $("#ws-note");
    note.textContent = st.saveNote;
    note.className = "ws-note" + (st.saveErr ? " err" : "");
    $("#ws-overwrite").hidden = !st.conflict;
    $("#ws-reload").hidden = !st.conflict;
    // preview
    const addr = $("#ws-url");
    if (document.activeElement !== addr) addr.value = shownAddress(st.url, windows);
    $("#ws-back").disabled = st.at <= 0;
    $("#ws-fwd").disabled = st.at >= st.history.length - 1;
    $("#ws-pnote").textContent = st.previewNote;
    $("#ws-pnote").hidden = !st.previewNote;
    const P = st.pointing;
    $("#ws-frame").hidden = !st.url || !!P;
    $("#ws-pbanner").hidden = !P;
    $("#ws-pointing").hidden = !P;
    const pb = $("#ws-point");
    pb.classList.toggle("on", !!P);
    pb.querySelector("span").textContent = P ? (P.busy ? "Opening…" : "Pointing…") : "Point at it";
    pb.disabled = !P && !pointAddress(st.url);
    pb.title = pointAddress(st.url) ? "Point at the part of this page you want changed"
      : "Open the team's page or an app on this computer first, then point at the part you want changed";
    if (P) {
      $("#ws-pmsg").hidden = !(P.busy || P.err);
      $("#ws-pmsg").textContent = P.busy ? "Taking a picture of the page…" : P.err || "";
      $("#ws-pwrap").hidden = !P.snap;
    }
  }

  // ---------------------------------------------------------------- point at it (app 2.0.0b49)
  // Bubs opens the page in a headless browser on this computer and sends back a picture of it with the
  // boxes of what's on it; the person clicks or drags on that picture. Nothing runs in the live preview.
  async function startPoint() {
    const address = pointAddress(st.url);
    if (!address) return;
    const fr = $("#ws-frame"), w = Math.round(fr.clientWidth || 1000), h = Math.round(fr.clientHeight || 700);
    st.pointing = { busy: true, snap: null, picked: null, where: null, err: "" };
    draw();
    try {
      const snap = await invoke("point_snapshot", { address, runId: run() || null, width: Math.max(320, w), height: Math.max(320, h) });
      if (!st.pointing) return;
      st.pointing.snap = snap;
      $("#ws-pimg").src = snap.image;
    } catch (err) { if (st.pointing) st.pointing.err = String(err).replace(/^Error:\s*/, ""); }
    if (st.pointing) st.pointing.busy = false;
    marks();
    draw();
  }
  function stopPoint() {
    st.pointing = null;
    $("#ws-pask").hidden = true;
    marks();
    draw();
  }
  const scale = () => { const img = $("#ws-pimg"), P = st.pointing; return img && P && P.snap && P.snap.width ? img.clientWidth / P.snap.width : 1; };
  function mark(box, cls, label) {
    const wrap = $("#ws-pwrap"), s = scale(), [x, y, w, h] = box;
    const d = document.createElement("div");
    d.className = cls;
    Object.assign(d.style, { left: `${x * s - 4}px`, top: `${y * s - 4}px`, width: `${w * s + 8}px`, height: `${h * s + 8}px` });
    wrap.appendChild(d);
    if (label) {
      const t = document.createElement("div");
      t.className = "ws-ptag";
      t.innerHTML = label;
      wrap.appendChild(t);
      // Beside the part when there's room (so it hides nothing above it), else above it, else below.
      const right = (x + w) * s + 14, room = wrap.clientWidth - right;
      if (room > 220) Object.assign(t.style, { left: `${right}px`, top: `${Math.max(0, y * s + (h * s - 24) / 2)}px`, maxWidth: `${room - 10}px` });
      else { const top = y * s - 32; Object.assign(t.style, { left: `${Math.max(0, x * s)}px`, top: `${top < 0 ? (y + h) * s + 10 : top}px` }); }
    }
  }
  function marks(hover) {
    const wrap = $("#ws-pwrap");
    wrap.querySelectorAll(".ws-phl, .ws-ptag").forEach((n) => n.remove());
    const P = st.pointing;
    if (!P || !P.snap) return;
    if (hover && hover !== P.picked) mark(hover.box, "ws-phl hover");
    if (P.picked) {
      const b = P.picked;
      mark(b.box, "ws-phl", `<em>${esc(kindOf(b))}</em> ${b.area ? "you dragged" : esc(b.text ? "“" + b.text.slice(0, 60) + "”" : "")}${P.where ? ` · ${esc(P.where.file)}${P.where.line ? ", line " + P.where.line : ""}` : ""}`);
    }
  }
  async function pick(b) {
    const P = st.pointing;
    if (!P) return;
    P.picked = b; P.where = null;
    const ask = $("#ws-pask");
    ask.hidden = !b;
    marks();
    if (!b) return;
    const s = scale(), wrap = $("#ws-pwrap");
    $("#ws-pwhat").textContent = `What should change in the ${pickedLabel(b)}?`;
    $("#ws-pwhere").textContent = "Bubs sends a picture of this part, its words and where it is in the files.";
    const left = Math.min(Math.max(0, b.box[0] * s), Math.max(0, wrap.clientWidth - 310));
    Object.assign(ask.style, { left: `${left}px`, top: `${(b.box[1] + b.box[3]) * s + 16}px` });
    setTimeout(() => $("#ws-ptext").focus(), 10);
    if (b.area) return;
    try {
      const r = await invoke("point_where", { info: { ...b, page: P.snap.page }, runId: run() || null });
      if (st.pointing === P && P.picked === b && r && r.found && r.found[0]) { P.where = r.found[0]; marks(); }
    } catch { /* the file is a guess; without it the words and the picture still go */ }
  }
  async function usePick(send) {
    const P = st.pointing;
    if (!P || !P.picked || !point) return;
    const b = P.picked, words = $("#ws-ptext").value.trim();
    if (send && !words) { $("#ws-ptext").focus(); return; }
    const blob = await cropPick($("#ws-pimg"), b.box);
    const url = await dataUrl(blob);
    const ok = await point({ blob, url, w: 0, h: 0, name: pickName(b, P.snap.page), pointed: pointedOf(b, P.snap.page, P.where) }, words, send);
    if (ok === false) return;
    $("#ws-ptext").value = "";
    if (send) stopPoint(); else { P.picked = null; $("#ws-pask").hidden = true; marks(); }
  }
  (() => {
    const wrap = $("#ws-pwrap");
    let down = null;
    const at = (e) => { const r = $("#ws-pimg").getBoundingClientRect(), s = scale(); return [(e.clientX - r.left) / s, (e.clientY - r.top) / s]; };
    wrap.addEventListener("mousemove", (e) => {
      const P = st.pointing;
      if (!P || !P.snap) return;
      const p = at(e);
      if (down) { const d = dragBox(down, p, 2); marks(d); return; }
      marks(boxAt(P.snap.boxes, p[0], p[1]));
    });
    wrap.addEventListener("mouseleave", () => { if (!down) marks(); });
    wrap.addEventListener("mousedown", (e) => { if (e.button !== 0 || !st.pointing || !st.pointing.snap) return; e.preventDefault(); down = at(e); });
    window.addEventListener("mouseup", (e) => {
      if (!down || !st.pointing || !st.pointing.snap) { down = null; return; }
      const p = at(e), d = dragBox(down, p);
      const first = down;
      down = null;
      pick(d || boxAt(st.pointing.snap.boxes, first[0], first[1]));
    });
  })();

  // ---------------------------------------------------------------- events
  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-ws-tab]");
    if (t) { setTab(t.dataset.wsTab === st.tab && t.closest(".bar") ? "team" : t.dataset.wsTab); return; }
    const row = e.target.closest(".ws-row");
    if (row) {
      const p = row.dataset.path;
      if (row.dataset.dir === "1") { if (st.open.has(p)) st.open.delete(p); else st.open.add(p); draw(); } else openFile(p);
    }
  });
  $("#ws-refresh").addEventListener("click", loadList);
  $("#ws-ext").addEventListener("click", () => invoke("files_open_folder").catch((err) => { st.saveNote = String(err); st.saveErr = true; draw(); }));
  $("#ws-save").addEventListener("click", () => save(false));
  $("#ws-overwrite").addEventListener("click", () => save(true));
  $("#ws-reload").addEventListener("click", () => { if (st.file) { st.dirty = false; openFile(st.file.path); } });
  $("#ws-go").addEventListener("submit", (e) => { e.preventDefault(); const v = $("#ws-url").value.trim(); go(v.startsWith("Team's files / ") ? filesBase(windows) + v.slice(15) : v); });
  $("#ws-back").addEventListener("click", () => step(-1));
  $("#ws-fwd").addEventListener("click", () => step(1));
  $("#ws-reload-page").addEventListener("click", () => { if (st.url) go(st.url, false); });
  $("#ws-files-page").addEventListener("click", () => go(previewStart(st.entries, windows).url || filesBase(windows)));
  $("#ws-point").addEventListener("click", () => (st.pointing ? stopPoint() : startPoint()));
  $("#ws-pstop").addEventListener("click", stopPoint);
  $("#ws-pask").addEventListener("submit", (e) => { e.preventDefault(); usePick(true); });
  $("#ws-padd").addEventListener("click", () => usePick(false));
  $("#ws-ptext").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); usePick(true); } });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && st.pointing) { e.preventDefault(); stopPoint(); } });

  return {
    setTab,
    /** The theme changed: recolour the editor. */
    retheme() { if (view && cm && themeBox) view.dispatch({ effects: themeBox.reconfigure(themeExt(cm)) }); },
    /** The chat on screen changed or a run ended: the "changed" marks follow it. */
    refresh() { if (st.tab === "files" || st.tab === "preview") loadList(); else draw(); },
    get tab() { return st.tab; },
  };
}
