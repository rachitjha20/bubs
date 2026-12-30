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

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ---------------------------------------------------------------- Files and editor round 2 (Desktop 0.18.0)

const KINDS = {
  js: ["JS", "js"], mjs: ["JS", "js"], cjs: ["JS", "js"], jsx: ["JSX", "js"], ts: ["TS", "ts"], tsx: ["TSX", "ts"],
  html: ["HTML", "html"], htm: ["HTML", "html"], vue: ["VUE", "html"], svelte: ["SV", "html"], css: ["CSS", "css"], scss: ["CSS", "css"],
  json: ["JSON", "json"], md: ["MD", "md"], markdown: ["MD", "md"], py: ["PY", "py"], rs: ["RS", "rs"], php: ["PHP", "php"],
  png: ["IMG", "img"], jpg: ["IMG", "img"], jpeg: ["IMG", "img"], gif: ["IMG", "img"], webp: ["IMG", "img"], svg: ["SVG", "img"],
  avif: ["IMG", "img"], ico: ["ICO", "img"], sql: ["SQL", "db"], db: ["DB", "db"], sqlite: ["DB", "db"], txt: ["TXT", "txt"],
  yml: ["YML", "txt"], yaml: ["YML", "txt"], toml: ["TOML", "txt"], env: ["ENV", "txt"], sh: ["SH", "txt"],
};
/** The small mark shown before a file's name: its kind in two to four letters, and a colour class. */
export function fileMark(path) {
  const name = String(path || "").split("/").pop();
  const m = /\.([a-z0-9]+)$/i.exec(name);
  const k = m && KINDS[m[1].toLowerCase()];
  return k ? { label: k[0], cls: k[1] } : { label: "", cls: "plain" };
}
const IMAGES = new Set(["png", "jpg", "jpeg", "gif", "webp", "svg", "avif", "ico", "bmp"]);
/** How a file opens: "image" shows the picture, "markdown" shows it laid out (with an Edit button), else "code". */
export function viewFor(path) {
  const m = /\.([a-z0-9]+)$/i.exec(path || "");
  const ext = m ? m[1].toLowerCase() : "";
  return IMAGES.has(ext) ? "image" : ext === "md" || ext === "markdown" ? "markdown" : "code";
}

/** Files whose name or path matches what was typed, best first: whole name, name start, in the name, in the path,
 *  then the letters in order (so "ordjs" finds orders.js). At most `max`. */
export function findFiles(entries, query, max = 50) {
  const q = String(query || "").trim().toLowerCase();
  if (!q) return [];
  const scored = [];
  for (const e of entries || []) {
    if (e.dir) continue;
    const p = e.path.toLowerCase(), name = p.split("/").pop();
    let score = name === q ? 0 : name.startsWith(q) ? 1 : name.includes(q) ? 2 : p.includes(q) ? 3 : -1;
    if (score < 0) {
      let i = 0;
      for (const c of p) if (c === q[i]) i++;
      if (i === q.length && !q.includes(" ")) score = 4;
    }
    if (score >= 0) scored.push([score, p.length, e.path]);
  }
  scored.sort((a, b) => a[0] - b[0] || a[1] - b[1] || (a[2] < b[2] ? -1 : 1));
  return scored.slice(0, max).map((x) => x[2]);
}

/** Only the changed files and the folders that hold them (for "Changed"). */
export function onlyChanged(entries, changed) {
  const keep = new Set();
  for (const p of changed || []) {
    keep.add(p);
    const parts = p.split("/");
    for (let i = 1; i < parts.length; i++) keep.add(parts.slice(0, i).join("/"));
  }
  return (entries || []).filter((e) => keep.has(e.path));
}

/** Line numbers (1-based, in the file as it is now) that a unified diff adds or changes. */
export function changedLines(diff) {
  const out = [];
  let line = 0;
  for (const l of String(diff || "").split("\n")) {
    const h = /^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(l);
    if (h) { line = Number(h[1]); continue; }
    if (!line || l.startsWith("+++") || l.startsWith("---")) continue;
    if (l[0] === "+") { out.push(line); line++; } else if (l[0] === "-") { /* gone: no line now */ } else line++;
  }
  return out;
}

/** The message "Ask the team" puts in the chat: the file, the lines, the person's words and the code itself. */
export function askMessage(path, from, to, code, words, lang) {
  const where = !from ? `\`${path}\`` : from === to ? `\`${path}\`, line ${from}` : `\`${path}\`, lines ${from} to ${to}`;
  let lines = String(code || "").replace(/\s+$/, "").split("\n");
  const cut = lines.length > 80;
  if (cut) lines = lines.slice(0, 80);
  const fence = lines.some((l) => l.startsWith("```")) ? "~~~" : "```";
  const block = code ? `\n\n${fence}${lang || ""}\n${lines.join("\n")}${cut ? "\n…" : ""}\n${fence}` : "";
  return `About ${where}: ${String(words || "").trim()}${block}`;
}

/** Where a new file goes, from what was typed: a trailing "/" makes a folder. Inside the folder picked, if any. */
export function newTarget(typed, folder) {
  let t = String(typed || "").trim().replace(/\\/g, "/").replace(/^\/+/, "");
  if (!t || t.split("/").some((p) => p === "..")) return null;
  const dir = t.endsWith("/");
  t = t.replace(/\/+$/, "");
  if (!t) return null;
  return { path: folder && !t.includes("/") ? `${folder}/${t}` : t, folder: dir };
}

/** A little Markdown, escaped first, for .md files: headings, lists, quotes, code blocks, bold, italics, code.
 *  Links show their words and address as text; nothing can run and nothing loads. */
export function mdHtml(text) {
  const out = [];
  let list = null, code = null, para = [];
  const inline = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<i>$2</i>").replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, '$1 <span class="md-url">($2)</span>');
  const flush = () => {
    if (para.length) { out.push(`<p>${inline(para.join(" "))}</p>`); para = []; }
    if (list) { out.push(`<${list.tag}>${list.items.map((x) => `<li>${inline(x)}</li>`).join("")}</${list.tag}>`); list = null; }
  };
  for (const line of String(text || "").split("\n")) {
    if (code) {
      if (/^\s*(```|~~~)/.test(line)) { out.push(`<pre><code>${esc(code.join("\n"))}</code></pre>`); code = null; } else code.push(line);
      continue;
    }
    if (/^\s*(```|~~~)/.test(line)) { flush(); code = []; continue; }
    const h = /^(#{1,6})\s+(.*)$/.exec(line);
    if (h) { flush(); const n = Math.min(h[1].length + 1, 6); out.push(`<h${n}>${inline(h[2])}</h${n}>`); continue; }
    const li = /^\s*([-*+]|\d+[.)])\s+(.*)$/.exec(line);
    if (li) {
      const tag = /\d/.test(li[1]) ? "ol" : "ul";
      if (para.length) flush();
      if (list && list.tag !== tag) flush();
      list = list || { tag, items: [] };
      list.items.push(li[2]);
      continue;
    }
    // A wrapped list item: an indented line right after one belongs to it.
    if (list && /^\s{2,}\S/.test(line)) { list.items[list.items.length - 1] += " " + line.trim(); continue; }
    if (/^\s*>\s?/.test(line)) { flush(); out.push(`<blockquote>${inline(line.replace(/^\s*>\s?/, ""))}</blockquote>`); continue; }
    if (/^\s*([-*_])\s*\1\s*\1[\s\1]*$/.test(line)) { flush(); out.push("<hr>"); continue; }
    if (!line.trim()) { flush(); continue; }
    if (list) flush();
    para.push(line.trim());
  }
  if (code) out.push(`<pre><code>${esc(code.join("\n"))}</code></pre>`);
  flush();
  return out.join("\n");
}

/**
 * Wire the tabs. `since()` gives the start (ms) of the chat on screen, for the "changed" marks, and
 * `run()` its last run (its folder is the one listed); `onTab(tab)` lets the window re-lay itself out.
 * `diffFor(path)` gives what the chat's requests changed in that file (a unified diff, or null), for the green
 * line marks; `seeChanges(path)` opens the chat's change view on it; `ask(text)` sends text as the chat's
 * next message.
 */
export function workspace({ invoke, $, since, run, onTab, dark, diffFor, seeChanges, ask, hasChanges }) {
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
    $("#ws-frame").hidden = !st.url;
  }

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
