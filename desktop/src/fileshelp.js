// What the Files tab and the editor work out, with no page or Tauri in sight: which files changed, the tree,
// file kinds, finding a file, changed lines from a diff, the "Ask the team" message, a little Markdown.
// Bubs Desktop (workspace.js) and the Bubs app's web page (served as /vendor/fileshelp.js) use this same
// file; desktop/tests/workspace.test.js checks that the two copies are identical.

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

// ---------------------------------------------------------------- Files and editor round 2 (Desktop 0.21.0)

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

