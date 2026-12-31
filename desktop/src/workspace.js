// The full window's right column: Team, Files and Preview tabs.
//
// Files lists the team's folder (the Bubs app's workspace) and opens a file in a small code editor
// (CodeMirror 6, bundled in vendor/). Saving goes through Rust, which checks the path is inside that
// folder and that the file didn't change since it was opened. Preview shows the team's built files
// (bubsfiles: address, served by Rust from the same folder) or an app running on this computer; any
// other site opens in a separate preview window that can't reach Bubs.

import { boxAt, dragBox, pickedLabel, pickName, pointedOf, pointAddress, kindOf, cropPick, dataUrl } from "./pictures.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
import { changedSince, treeRows, langFor, langName, filesBase, previewStart, shownAddress, fileMark, viewFor, findFiles, onlyChanged, changedLines, askMessage, newTarget, mdHtml } from "./fileshelp.js";
export { changedSince, treeRows, langFor, langName, filesBase, previewStart, shownAddress, fileMark, viewFor, findFiles, onlyChanged, changedLines, askMessage, newTarget, mdHtml };

/**
 * Wire the tabs. `since()` gives the start (ms) of the chat on screen, for the "changed" marks, and
 * `run()` its last run (its folder is the one listed); `onTab(tab)` lets the window re-lay itself out.
 * `diffFor(path)` gives what the chat's requests changed in that file (a unified diff, or null), for the green
 * line marks; `seeChanges(path)` opens the chat's change view on it; `ask(text)` sends text as the chat's
 * next message.
 */
export function workspace({ invoke, $, since, run, onTab, dark, diffFor, seeChanges, ask, hasChanges, point }) {
  const windows = /Windows/i.test(navigator.userAgent);
  const pref = (k, d) => { try { const v = localStorage.getItem("bubs.files." + k); return v == null ? d : v === "1"; } catch { return d; } };
  const setPref = (k, v) => { try { localStorage.setItem("bubs.files." + k, v ? "1" : "0"); } catch { /* private mode */ } };
  const st = {
    tab: "team", entries: [], root: "", name: "", truncated: false, listErr: "", loading: false, open: new Set(),
    only: "", q: "", tabs: [], active: "", // tabs: { path, mtime, text (as saved), lang, view, why, state, dirty, md, marks }
    saveNote: "", saveErr: false, conflict: false,
    autosave: pref("autosave", true), wrap: pref("wrap", true), wide: false,
    creating: null, renaming: null, menu: "", delArmed: { path: "", at: 0 }, asking: null,
    url: "", history: [], at: -1, previewNote: "",
    pointing: null, // { snap, picked, where, busy, err } while "Point at it" is on
  };
  let cm = null, view = null, boxes = null, loadingCm = null, autoTimer = 0;
  const cur = () => st.tabs.find((t) => t.path === st.active) || null;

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
      ".cm-gutterElement.cm-bubs-ch": { boxShadow: "inset 3px 0 0 var(--ok)", color: "var(--ink)" },
      ".cm-cursor": { borderLeftColor: "var(--coral)" },
      "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": { backgroundColor: "color-mix(in oklab, var(--coral) 28%, transparent) !important" },
      ".cm-panels": { backgroundColor: "var(--ground-2)", color: "var(--ink)", borderColor: "var(--line)" },
      ".cm-panel.cm-search input, .cm-panel.cm-search button": { fontFamily: "var(--sans)", fontSize: "12px" },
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
  // The green bar beside lines this chat's requests changed: a gutter class on those lines.
  function markExt(lib) {
    const { StateField, StateEffect, RangeSet, GutterMarker, gutterLineClass } = lib;
    class Changed extends GutterMarker { constructor() { super(); this.elementClass = "cm-bubs-ch"; } }
    const mark = new Changed();
    const setMarks = StateEffect.define();
    const field = StateField.define({
      create: () => RangeSet.empty,
      update(v, tr) {
        for (const e of tr.effects) if (e.is(setMarks)) {
          const doc = tr.state.doc;
          return RangeSet.of(e.value.filter((n) => n >= 1 && n <= doc.lines).map((n) => mark.range(doc.line(n).from)), true);
        }
        return tr.docChanged ? v.map(tr.changes) : v;
      },
    });
    return { setMarks, ext: [field, gutterLineClass.from(field)] };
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
    st.menu = ""; st.asking = null;
    const have = st.tabs.find((t) => t.path === path);
    if (have) { await activate(path); return; }
    try {
      const kind = viewFor(path);
      const r = await invoke("files_read", { path });
      const t = { path: r.path, mtime: r.mtime, text: r.text, why: r.why || "", lang: langFor(r.path), view: kind,
        md: kind === "markdown", state: null, dirty: false, marks: [] };
      if (kind === "image") { t.text = null; t.why = ""; }
      st.tabs.push(t);
      if (st.tabs.length > 8) { const drop = st.tabs.find((x) => !x.dirty && x.path !== t.path); if (drop) closeTab(drop.path, true); }
      await activate(t.path);
      loadMarks(t);
    } catch (err) { st.saveNote = String(err); st.saveErr = true; draw(); }
  }
  async function loadMarks(t) {
    if (!diffFor || t.text == null) return;
    try {
      const d = await diffFor(t.path);
      t.marks = d ? changedLines(d) : [];
      t.hasChanges = !!d;
    } catch { t.marks = []; }
    if (t.path === st.active && view && boxes) view.dispatch({ effects: boxes.marks.setMarks.of(t.marks) });
    else t.pendingMarks = true;
    draw();
  }
  function stash() {
    const t = cur();
    if (t && view && t.text != null) t.state = view.state;
  }
  async function activate(path) {
    stash();
    st.active = path; st.saveNote = ""; st.saveErr = false; st.conflict = false;
    await showEditor();
    draw();
  }
  function closeTab(path, quiet) {
    const t = st.tabs.find((x) => x.path === path);
    if (!t) return;
    if (t.dirty && !quiet) {
      if (Date.now() - (t.closeArmed || 0) > 4000) {
        t.closeArmed = Date.now();
        st.saveNote = `${path} has changes that aren't saved. Save them with Ctrl+S, or close it again to drop them.`;
        st.saveErr = true; draw(); return;
      }
    }
    const i = st.tabs.indexOf(t);
    st.tabs.splice(i, 1);
    if (st.active === path) {
      const next = st.tabs[i] || st.tabs[i - 1];
      st.active = next ? next.path : "";
      showEditor().then(draw);
    } else draw();
  }
  function editorState(t) {
    const { EditorView, EditorState, basicSetup, keymap } = cm;
    return EditorState.create({
      doc: t.text,
      extensions: [
        keymap.of([{ key: "Mod-s", preventDefault: true, run: () => { save(false); return true; } }]),
        basicSetup, boxes.lang.of(langExt(cm, t.lang)), boxes.theme.of(themeExt(cm)),
        boxes.wrap.of(st.wrap ? EditorView.lineWrapping : []), boxes.marks.ext,
        EditorView.updateListener.of((u) => {
          if (u.docChanged) {
            const tab = cur();
            if (!tab || tab.text == null) return;
            const dirty = u.state.doc.toString() !== tab.text;
            if (dirty !== tab.dirty) { tab.dirty = dirty; st.saveNote = ""; st.conflict = false; draw(); }
            if (dirty && st.autosave && !st.conflict) { clearTimeout(autoTimer); autoTimer = setTimeout(() => save(false, true), 1200); }
          }
          if (u.selectionSet || u.docChanged) drawCursor(u.state);
        }),
      ],
    });
  }
  async function showEditor() {
    const host = $("#ws-editor"), t = cur();
    const pic = $("#ws-view");
    pic.hidden = true; pic.innerHTML = "";
    if (t && t.view === "image") {
      pic.hidden = false;
      pic.innerHTML = `<figure class="ws-pic"><img alt="${esc(t.path)}" src="${esc(filesBase(windows) + t.path.split("/").map(encodeURIComponent).join("/"))}?v=${t.mtime}"><figcaption>${esc(t.path)}</figcaption></figure>`;
    } else if (t && t.view === "markdown" && t.md && t.text != null) {
      pic.hidden = false;
      pic.innerHTML = `<article class="ws-md">${mdHtml(view && t.state ? t.state.doc.toString() : t.text)}</article>`;
    }
    if (!t || t.text == null || (t.view === "markdown" && t.md)) {
      host.hidden = true;
      return;
    }
    host.hidden = false;
    cm = await editorLib();
    const { Compartment } = cm;
    boxes = boxes || { lang: new Compartment(), theme: new Compartment(), wrap: new Compartment(), marks: markExt(cm) };
    if (!t.state) t.state = editorState(t);
    if (view) view.setState(t.state); else view = new cm.EditorView({ state: t.state, parent: host });
    // A tab opened before a theme or wrap change catches up now.
    view.dispatch({ effects: [boxes.theme.reconfigure(themeExt(cm)), boxes.wrap.reconfigure(st.wrap ? cm.EditorView.lineWrapping : [])] });
    if (t.pendingMarks || t.marks.length) { view.dispatch({ effects: boxes.marks.setMarks.of(t.marks) }); t.pendingMarks = false; }
    drawCursor(view.state);
    view.focus();
  }
  function drawCursor(state) {
    const head = state.selection.main.head, line = state.doc.lineAt(head);
    const el = $("#ws-pos");
    if (el) el.textContent = `Line ${line.number}, column ${head - line.from + 1}`;
  }
  async function save(force, auto) {
    const t = cur();
    if (!view || !t || t.text == null) return;
    const text = view.state.doc.toString();
    if (text === t.text && !force) return;
    try {
      const r = await invoke("files_save", { path: t.path, text, seen: t.mtime || 0, force: !!force });
      if (r.conflict) {
        st.conflict = true; st.saveErr = true;
        st.saveNote = "This file changed on disk since you opened it (the team may have written it again). Nothing was saved.";
      } else {
        t.text = text; t.mtime = r.mtime; t.dirty = view.state.doc.toString() !== text; st.conflict = false; st.saveErr = false;
        st.saveNote = auto ? "Saved by itself" : "Saved.";
        const e = st.entries.find((x) => x.path === t.path);
        if (e) e.mtime = r.mtime;
      }
    } catch (err) { st.saveErr = true; st.saveNote = String(err); }
    draw();
  }

  // ---------------------------------------------------------------- new, rename, delete
  async function createFrom(typed) {
    const folder = st.creating && st.creating.folder;
    const target = newTarget(typed, folder);
    if (!target) { st.creating = null; draw(); return; }
    try {
      const r = await invoke("files_create", { path: target.path, folder: target.folder });
      st.creating = null;
      const parts = r.path.split("/");
      for (let i = 1; i < parts.length; i++) st.open.add(parts.slice(0, i).join("/"));
      if (target.folder) st.open.add(r.path);
      await loadList();
      if (!target.folder) openFile(r.path);
    } catch (err) { st.saveNote = String(err); st.saveErr = true; draw(); }
  }
  async function renameTo(from, typed) {
    st.renaming = null;
    const to = String(typed || "").trim();
    const dir = from.includes("/") ? from.slice(0, from.lastIndexOf("/") + 1) : "";
    const full = to.includes("/") ? to : dir + to;
    if (!to || full === from) { draw(); return; }
    try {
      const r = await invoke("files_rename", { path: from, to: full });
      for (const t of st.tabs) if (t.path === from || t.path.startsWith(from + "/")) { t.path = r.path + t.path.slice(from.length); if (st.active.startsWith(from)) st.active = t.path; }
      st.saveNote = `Renamed to ${r.path}.`; st.saveErr = false;
      await loadList();
    } catch (err) { st.saveNote = String(err); st.saveErr = true; draw(); }
  }
  async function remove(path) {
    if (st.delArmed.path !== path || Date.now() - st.delArmed.at > 4000) { st.delArmed = { path, at: Date.now() }; draw(); return; }
    st.delArmed = { path: "", at: 0 }; st.menu = "";
    try {
      const r = await invoke("files_delete", { path });
      for (const t of [...st.tabs]) if (t.path === path) closeTab(t.path, true);
      st.saveNote = r.kept ? `Deleted ${r.deleted}. A copy is kept in ${r.kept}.` : `Deleted the empty folder ${r.deleted}.`;
      st.saveErr = false;
      await loadList();
    } catch (err) { st.saveNote = String(err); st.saveErr = true; draw(); }
  }

  // ---------------------------------------------------------------- ask the team
  function openAsk() {
    const t = cur();
    if (!t) return;
    let from = 0, to = 0, code = "";
    if (view && t.text != null && !(t.view === "markdown" && t.md)) {
      const sel = view.state.selection.main, doc = view.state.doc;
      if (!sel.empty) {
        from = doc.lineAt(sel.from).number; to = doc.lineAt(Math.max(sel.from, sel.to - 1)).number;
        code = doc.sliceString(doc.line(from).from, doc.line(to).to);
      } else {
        from = to = doc.lineAt(sel.head).number;
        code = doc.line(from).text;
      }
    }
    st.asking = { path: t.path, from, to, code, lang: t.lang === "javascript" ? "js" : t.lang };
    draw();
    setTimeout(() => $("#ws-asktext").focus(), 10);
  }
  function sendAsk() {
    const a = st.asking, words = $("#ws-asktext").value.trim();
    if (!a || !words) return;
    ask(askMessage(a.path, a.from, a.to, a.code, words, a.lang));
    $("#ws-asktext").value = "";
    st.asking = null;
    st.saveNote = "Sent to the team. Their change shows up here once it is saved."; st.saveErr = false;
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
    if (tab === "team") setWide(false);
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
  function setWide(on) {
    st.wide = on;
    document.body.classList.toggle("ws-big", on);
    onTab(st.tab);
  }
  function rowHtml(r, mark) {
    const m = fileMark(r.path), sel = st.active === r.path;
    if (st.renaming && st.renaming === r.path) {
      return `<form class="ws-row ws-edit" style="--d:${r.depth}" data-rename="${esc(r.path)}"><i></i><input value="${esc(r.name)}" aria-label="New name for ${esc(r.name)}" spellcheck="false"></form>`;
    }
    const armed = st.delArmed.path === r.path && Date.now() - st.delArmed.at < 4000;
    const menu = st.menu === r.path ? `<span class="ws-menu" role="menu"><button type="button" data-ws-act="rename" data-path="${esc(r.path)}">Rename</button>${r.dir ? `<button type="button" data-ws-act="newin" data-path="${esc(r.path)}">New file here</button>` : ""}<button type="button" class="${armed ? "armed" : ""}" data-ws-act="delete" data-path="${esc(r.path)}">${armed ? "Delete it? Click again" : "Delete"}</button></span>` : "";
    return `<div class="ws-rowwrap${st.menu === r.path ? " menu-open" : ""}"><button type="button" class="ws-row${r.dir ? " dir" : ""}${sel ? " on" : ""}" data-path="${esc(r.path)}" data-dir="${r.dir ? 1 : 0}" style="--d:${r.depth}" title="${esc(r.path)}">
      <i aria-hidden="true">${r.dir ? (r.open ? "▾" : "▸") : ""}</i>${r.dir ? "" : `<span class="ft ${m.cls}" aria-hidden="true">${esc(m.label)}</span>`}<span class="nm">${esc(r.name)}</span>${mark}</button><button type="button" class="ws-more" data-ws-menu="${esc(r.path)}" aria-label="More for ${esc(r.name)}" title="Rename or delete">⋯</button>${menu}</div>`;
  }
  function draw() {
    for (const b of document.querySelectorAll("[data-ws-tab]")) {
      b.classList.toggle("on", b.dataset.wsTab === st.tab);
      b.setAttribute("aria-selected", String(b.dataset.wsTab === st.tab));
    }
    const changed = changedSince(st.entries, since());
    const badge = changed.length ? `${changed.length} changed` : "";
    for (const el of document.querySelectorAll("[data-ws-count]")) el.textContent = badge;
    const only = st.only || (changed.length ? "changed" : "all");
    $("#ws-nchanged").textContent = changed.length || "";
    for (const b of document.querySelectorAll("[data-ws-only]")) { b.classList.toggle("on", b.dataset.wsOnly === only); b.setAttribute("aria-pressed", String(b.dataset.wsOnly === only)); }
    $("#ws-wide").setAttribute("aria-pressed", String(st.wide));
    $("#ws-wide").classList.toggle("on", st.wide);
    $("#ws-wide span").textContent = st.wide ? "Smaller" : "Bigger";
    // file list
    let list;
    const creating = st.creating ? `<form class="ws-row ws-edit" style="--d:0" data-create="1"><i>+</i><input placeholder="${st.creating.folder ? esc(st.creating.folder) + "/" : ""}name.js, or a folder/ to make a folder" aria-label="Name of the new file" spellcheck="false"></form>` : "";
    const mark = (r) => r.changed ? `<em>${r.dir ? "•" : "changed"}</em>` : "";
    if (st.listErr) list = `<p class="ws-none">${esc(st.listErr)}</p>`;
    else if (st.q.trim()) {
      const hits = findFiles(st.entries, st.q);
      list = hits.length ? hits.map((p, i) => { const m = fileMark(p), name = p.split("/").pop(), dir = p.slice(0, -name.length).replace(/\/$/, "");
        return `<button type="button" class="ws-row hit${i === 0 ? " first" : ""}${st.active === p ? " on" : ""}" data-path="${esc(p)}" data-dir="0" style="--d:0" title="${esc(p)}"><i></i><span class="ft ${m.cls}" aria-hidden="true">${esc(m.label)}</span><span class="nm">${esc(name)}</span><small>${esc(dir)}</small>${changed.includes(p) ? "<em>changed</em>" : ""}</button>`; }).join("")
        : `<p class="ws-none">No file is called anything like “${esc(st.q.trim())}”.</p>`;
    } else {
      const shown = only === "changed" ? onlyChanged(st.entries, changed) : st.entries;
      const open = only === "changed" ? new Set(shown.filter((e) => e.dir).map((e) => e.path)) : st.open;
      const rows = treeRows(shown, open, changed);
      const untouched = st.entries.filter((e) => !e.dir).length - changed.length;
      list = st.loading && !rows.length ? `<p class="ws-none">Reading the folder…</p>`
        : !st.entries.length ? `<p class="ws-none">The team hasn't written any files yet.</p>`
        : only === "changed" && !rows.length ? `<p class="ws-none">This chat hasn't changed any file yet. <button type="button" class="ws-link" data-ws-only="all">Show all files</button></p>`
        : rows.map((r) => rowHtml(r, mark(r))).join("")
          + (only === "changed" && untouched > 0 ? `<p class="ws-none">${untouched} other file${untouched === 1 ? "" : "s"} weren't touched. <button type="button" class="ws-link" data-ws-only="all">Show all</button></p>` : "")
          + (st.truncated ? `<p class="ws-none">Only the first ${st.entries.length} entries are listed.</p>` : "");
    }
    list = creating + list;
    const tree = $("#ws-tree");
    if (tree.dataset.html !== list) {
      const focusIn = tree.contains(document.activeElement) && document.activeElement.tagName === "INPUT";
      if (!focusIn) {
        tree.innerHTML = list; tree.dataset.html = list;
        const inp = tree.querySelector("form input");
        if (inp) { inp.focus(); if (st.renaming) { const n = inp.value, dot = n.lastIndexOf("."); inp.setSelectionRange(0, dot > 0 ? dot : n.length); } }
      }
    }
    $("#ws-folder").textContent = st.name || "Team's folder";
    $("#ws-folder").title = st.root;
    // open files
    const tabsHtml = st.tabs.map((t) => { const m = fileMark(t.path), name = t.path.split("/").pop();
      return `<span class="ws-etab${t.path === st.active ? " on" : ""}" role="tab" aria-selected="${t.path === st.active}" data-etab="${esc(t.path)}" title="${esc(t.path)}"><span class="ft ${m.cls}" aria-hidden="true">${esc(m.label)}</span>${esc(name)}${t.dirty ? `<i class="dirty" title="Not saved"></i>` : ""}<button type="button" class="x" data-eclose="${esc(t.path)}" aria-label="Close ${esc(name)}">✕</button></span>`; }).join("");
    const et = $("#ws-etabs");
    if (et.dataset.html !== tabsHtml) { et.innerHTML = tabsHtml; et.dataset.html = tabsHtml; }
    et.hidden = !st.tabs.length;
    // editor head
    const f = cur();
    const parts = f ? f.path.split("/") : [];
    $("#ws-path").innerHTML = f ? parts.slice(0, -1).map((p) => esc(p) + " › ").join("") + `<b>${esc(parts[parts.length - 1])}</b>` : "No file open";
    $("#ws-path").title = f ? f.path : "";
    const code = f && f.text != null && !(f.view === "markdown" && f.md);
    $("#ws-lang").textContent = f ? (f.view === "image" ? "Picture" : langName(f.lang)) : "";
    $("#ws-pos").hidden = !code;
    $("#ws-state").textContent = !f || f.view === "image" ? "" : f.text == null ? "Read only" : f.dirty ? "Not saved" : "Saved";
    $("#ws-state").className = "ws-chip " + (!f ? "" : f.dirty ? "warn" : "ok");
    $("#ws-tools").hidden = !f;
    $("#ws-findin").hidden = !code;
    $("#ws-wrap").hidden = !code;
    $("#ws-wrap").setAttribute("aria-pressed", String(st.wrap)); $("#ws-wrap").classList.toggle("on", st.wrap);
    $("#ws-mdview").hidden = !(f && f.view === "markdown" && f.text != null);
    $("#ws-mdview").textContent = f && f.md ? "Edit" : "Show laid out";
    $("#ws-seech").hidden = !(f && seeChanges && (f.hasChanges || (hasChanges && hasChanges(f.path))));
    $("#ws-ask").disabled = !f || f.view === "image";
    $("#ws-save").hidden = !code;
    $("#ws-save").disabled = !(f && f.dirty);
    $("#ws-auto").hidden = !code;
    $("#ws-auto").setAttribute("aria-pressed", String(st.autosave));
    $("#ws-auto").textContent = st.autosave ? "Saves by itself" : "Saves with Ctrl+S";
    const why = $("#ws-why");
    why.hidden = !!(f && (f.text != null || f.view === "image"));
    why.textContent = !f ? "Pick a file on the left to read or change it. Ctrl+P finds one by name." : f.text == null ? f.why : "";
    const note = $("#ws-note");
    note.textContent = st.saveNote;
    note.className = "ws-note" + (st.saveErr ? " err" : "");
    $("#ws-overwrite").hidden = !st.conflict;
    $("#ws-reload").hidden = !st.conflict;
    const pop = $("#ws-askpop");
    pop.hidden = !st.asking;
    if (st.asking) {
      const a = st.asking;
      $("#ws-askwhat").textContent = !a.from ? `Ask the team about ${a.path.split("/").pop()}` : a.from === a.to ? `Ask the team about line ${a.from}` : `Ask the team about lines ${a.from} to ${a.to}`;
    }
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
    const o = e.target.closest("[data-ws-only]");
    if (o) { st.only = o.dataset.wsOnly; st.q = ""; $("#ws-q").value = ""; draw(); return; }
    const mm = e.target.closest("[data-ws-menu]");
    if (mm) { st.menu = st.menu === mm.dataset.wsMenu ? "" : mm.dataset.wsMenu; draw(); return; }
    const act = e.target.closest("[data-ws-act]");
    if (act) {
      const p = act.dataset.path;
      if (act.dataset.wsAct === "rename") { st.menu = ""; st.renaming = p; draw(); }
      else if (act.dataset.wsAct === "newin") { st.menu = ""; st.open.add(p); st.creating = { folder: p }; draw(); }
      else remove(p);
      return;
    }
    const close = e.target.closest("[data-eclose]");
    if (close) { closeTab(close.dataset.eclose); return; }
    const et = e.target.closest("[data-etab]");
    if (et) { if (et.dataset.etab !== st.active) activate(et.dataset.etab); return; }
    const row = e.target.closest(".ws-row[data-path]");
    if (row && !row.matches("form")) {
      st.menu = "";
      const p = row.dataset.path;
      if (row.dataset.dir === "1") { if (st.open.has(p)) st.open.delete(p); else st.open.add(p); draw(); } else openFile(p);
      return;
    }
    if (st.menu && !e.target.closest(".ws-menu")) { st.menu = ""; draw(); }
  });
  document.addEventListener("submit", (e) => {
    const f = e.target;
    if (f.matches("[data-create]")) { e.preventDefault(); createFrom(f.querySelector("input").value); }
    if (f.matches("[data-rename]")) { e.preventDefault(); renameTo(f.dataset.rename, f.querySelector("input").value); }
  });
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "p") {
      e.preventDefault();
      if (st.tab !== "files") setTab("files");
      $("#ws-q").focus(); $("#ws-q").select();
      return;
    }
    if (e.key === "Escape") {
      const inEdit = e.target.closest && e.target.closest("#ws-tree form");
      if (inEdit) { st.creating = null; st.renaming = null; e.target.blur(); draw(); return; }
      if (st.asking) { st.asking = null; draw(); return; }
      if (st.menu) { st.menu = ""; draw(); }
    }
  });
  document.addEventListener("focusout", (e) => {
    const f = e.target.closest && e.target.closest("#ws-tree form");
    if (!f) return;
    setTimeout(() => {
      if (f.isConnected && !f.contains(document.activeElement)) {
        if (f.matches("[data-rename]") && f.querySelector("input").value.trim()) renameTo(f.dataset.rename, f.querySelector("input").value);
        else { st.creating = null; st.renaming = null; draw(); }
      }
    }, 120);
  });
  $("#ws-q").addEventListener("input", (e) => { st.q = e.target.value; draw(); });
  $("#ws-q").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { const hit = findFiles(st.entries, st.q)[0]; if (hit) { openFile(hit); st.q = ""; e.target.value = ""; } }
    if (e.key === "Escape") { st.q = ""; e.target.value = ""; draw(); }
  });
  $("#ws-new").addEventListener("click", () => {
    const t = cur();
    st.creating = { folder: t && t.path.includes("/") ? t.path.slice(0, t.path.lastIndexOf("/")) : "" };
    st.q = ""; $("#ws-q").value = ""; if (st.only === "changed") st.only = "all";
    draw();
  });
  $("#ws-refresh").addEventListener("click", loadList);
  $("#ws-ext").addEventListener("click", () => invoke("files_open_folder").catch((err) => { st.saveNote = String(err); st.saveErr = true; draw(); }));
  $("#ws-save").addEventListener("click", () => save(false));
  $("#ws-overwrite").addEventListener("click", () => save(true));
  $("#ws-reload").addEventListener("click", () => { const t = cur(); if (t) { const p = t.path; t.dirty = false; closeTab(p, true); openFile(p); } });
  $("#ws-wide").addEventListener("click", () => { if (st.tab === "team") setTab("files"); setWide(!st.wide); draw(); });
  $("#ws-wrap").addEventListener("click", () => {
    st.wrap = !st.wrap; setPref("wrap", st.wrap);
    if (view && cm && boxes) view.dispatch({ effects: boxes.wrap.reconfigure(st.wrap ? cm.EditorView.lineWrapping : []) });
    draw();
  });
  $("#ws-findin").addEventListener("click", () => { if (view && cm) { cm.openSearchPanel(view); } });
  $("#ws-auto").addEventListener("click", () => { st.autosave = !st.autosave; setPref("autosave", st.autosave); if (st.autosave) save(false, true); draw(); });
  $("#ws-mdview").addEventListener("click", async () => { const t = cur(); if (!t) return; stash(); t.md = !t.md; await showEditor(); draw(); });
  $("#ws-seech").addEventListener("click", () => { const t = cur(); if (t) seeChanges(t.path); });
  $("#ws-ask").addEventListener("click", () => (st.asking ? (st.asking = null, draw()) : openAsk()));
  $("#ws-askno").addEventListener("click", () => { st.asking = null; draw(); });
  $("#ws-askpop").addEventListener("submit", (e) => { e.preventDefault(); sendAsk(); });
  $("#ws-asktext").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendAsk(); } });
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
    retheme() { if (view && cm && boxes) view.dispatch({ effects: boxes.theme.reconfigure(themeExt(cm)) }); },
    /** The chat on screen changed or a run ended: the "changed" marks follow it. */
    refresh() {
      for (const t of st.tabs) { t.hasChanges = false; loadMarks(t); }
      if (st.tab === "files" || st.tab === "preview") loadList(); else draw();
    },
    get tab() { return st.tab; },
    get wide() { return st.wide; },
  };
}
