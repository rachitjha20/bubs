// Pictures with a request and pointing at a page ("show what you mean", app 2.0.0b49). The pure parts are
// here so they can be tested without a window: which box is under the pointer, what a picked part is
// called, the crop around it, and the words under the message box. Pictures are shrunk in the page
// (longest side 1568) before Rust and the app check them again. Words read from a page reach the team as
// page text, never as instructions: the app wraps them.

export const LONG_EDGE = 1568;
export const MAX_PICTURES = 4;
export const TYPES = ["image/png", "image/jpeg", "image/webp", "image/gif"];

const KIND = {
  a: "link", button: "button", img: "picture", svg: "picture", picture: "picture", input: "field", textarea: "field",
  select: "choice", h1: "heading", h2: "heading", h3: "heading", h4: "heading", h5: "heading", h6: "heading",
  p: "text", span: "text", li: "list item", ul: "list", ol: "list", nav: "menu", header: "top bar", footer: "footer",
  form: "form", table: "table", label: "label", section: "section", article: "section", main: "main part", aside: "side part",
};

/** What a part of a page is called in plain words. */
export function kindOf(b) {
  if (!b) return "part";
  if (b.area) return "area";
  if (b.role === "button") return "button";
  return KIND[b.tag] || "part";
}

/** The smallest box under the point (x, y in page pixels), or null. */
export function boxAt(boxes, x, y) {
  let best = null;
  for (const b of boxes || []) {
    const [bx, by, bw, bh] = b.box || [];
    if (x >= bx && x <= bx + bw && y >= by && y <= by + bh && (!best || bw * bh < best.box[2] * best.box[3])) best = b;
  }
  return best;
}

/** A dragged box from two corners, or null when it's too small to be a drag (a click). */
export function dragBox(a, b, min = 8) {
  const w = Math.abs(b[0] - a[0]), h = Math.abs(b[1] - a[1]);
  if (w < min || h < min) return null;
  return { area: true, box: [Math.round(Math.max(0, Math.min(a[0], b[0]))), Math.round(Math.max(0, Math.min(a[1], b[1]))), Math.round(w), Math.round(h)] };
}

/** The part of the screenshot to keep around a box: some room on every side, inside the picture. */
export function cropRect(box, width, height, pad = 28) {
  const [x, y, w, h] = box;
  const sx = Math.max(0, Math.floor(x - pad)), sy = Math.max(0, Math.floor(y - pad));
  return { sx, sy, sw: Math.max(1, Math.min(width - sx, Math.ceil(w + pad * 2))), sh: Math.max(1, Math.min(height - sy, Math.ceil(h + pad * 2))) };
}

/** The short label on a picked part. */
export function pickedLabel(b) {
  if (!b) return "";
  if (b.area) return "the area you dragged";
  const t = String(b.text || "").trim();
  return t ? `${kindOf(b)} “${t.length > 60 ? t.slice(0, 59) + "…" : t}”` : kindOf(b);
}

/** The name of the picture a pick makes. */
export function pickName(b, page) {
  if (b && b.area) return `Area on ${page || "the page"}`;
  const t = String((b && b.text) || "").trim();
  return t ? `“${t.length > 40 ? t.slice(0, 39) + "…" : t}” ${kindOf(b)}` : `The ${kindOf(b)} you pointed at`;
}

/** What goes to the app about a pick: known fields only. */
export function pointedOf(b, page, where) {
  const out = { page: page || "", box: b.box };
  if (b.area) out.area = true;
  else for (const k of ["tag", "text", "selector", "id", "classes", "role", "label", "href"]) if (b[k]) out[k] = b[k];
  if (where && where.file) { out.file = where.file; if (where.line) out.line = where.line; }
  return out;
}

/** The address the app is asked to open for a preview address: the team's files, or an app here. */
export function pointAddress(url) {
  const u = String(url || "");
  const files = u.match(/^(?:bubsfiles:\/\/localhost|http:\/\/bubsfiles\.localhost)(\/[^?#]*)?/);
  if (files) return "files:" + decodeURIComponent(files[1] && files[1] !== "/" ? files[1] : "/index.html");
  if (/^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?(\/|$)/i.test(u)) return u;
  return null;
}

/** The line under the message box once pictures are there. */
export function picNote(n, est, sup) {
  if (!n) return "";
  const pics = `${n} picture${n === 1 ? "" : "s"}`;
  if (sup && sup.sees === false) return `${pics}. The team gets only the words about them.`;
  let cost = "";
  if (est && est.tokens) {
    cost = `, about ${Number(est.tokens).toLocaleString("en")} tokens each time a teammate reads them`;
    if (est.usd_per_call != null) cost += ` (about $${est.usd_per_call < 0.01 ? Number(est.usd_per_call).toFixed(4) : Number(est.usd_per_call).toFixed(3)})`;
  }
  return `${pics}${cost}. They stay with this chat on this computer.`;
}

/** The warning above the box when the main AI can't look at pictures, or "". */
export function cantSee(sup, n) {
  if (!n || !sup || sup.sees !== false) return "";
  return `${sup.model || sup.provider || "Your AI"} can't look at pictures. Send it anyway and the team only gets your words and what you pointed at, or pick an AI that can see in Settings.`;
}

/** The smaller size a picture is sent at (same shape), or the size itself when it's small enough. */
export function fitSize(w, h, max = LONG_EDGE) {
  const s = Math.min(1, max / Math.max(w || 1, h || 1));
  return { w: Math.max(1, Math.round(w * s)), h: Math.max(1, Math.round(h * s)), scaled: s < 1 };
}

// ------------------------------------------------------------------ in the page only (canvas, blobs)

/** A picture shrunk to LONG_EDGE as {blob, w, h, url}. Throws with a sentence for a file that isn't a picture. */
export async function shrink(blob, max = LONG_EDGE) {
  let bmp;
  try { bmp = await createImageBitmap(blob); } catch { throw new Error("That file isn't a picture Bubs can read."); }
  const f = fitSize(bmp.width, bmp.height, max);
  if (!f.scaled && TYPES.includes(blob.type) && blob.size <= 4 * 1024 * 1024) {
    bmp.close && bmp.close();
    return { blob, w: f.w, h: f.h, url: await dataUrl(blob) };
  }
  const c = document.createElement("canvas");
  c.width = f.w; c.height = f.h;
  c.getContext("2d").drawImage(bmp, 0, 0, f.w, f.h);
  bmp.close && bmp.close();
  let out = await new Promise((r) => c.toBlob(r, "image/png"));
  if (out.size > 2.5 * 1024 * 1024) out = await new Promise((r) => c.toBlob(r, "image/jpeg", 0.9));
  return { blob: out, w: f.w, h: f.h, url: await dataUrl(out) };
}

export function dataUrl(blob) {
  return new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result)); r.onerror = no; r.readAsDataURL(blob); });
}

/** The part of a screenshot (an <img> already loaded) around a box, with an orange frame, as a PNG blob. */
export async function cropPick(img, box) {
  const { sx, sy, sw, sh } = cropRect(box, img.naturalWidth, img.naturalHeight);
  const c = document.createElement("canvas");
  c.width = sw; c.height = sh;
  const g = c.getContext("2d");
  g.drawImage(img, sx, sy, sw, sh, 0, 0, sw, sh);
  g.strokeStyle = "#FF6B45"; g.lineWidth = 3;
  g.strokeRect(box[0] - sx - 4, box[1] - sy - 4, box[2] + 8, box[3] + 8);
  return new Promise((r) => c.toBlob(r, "image/png"));
}
