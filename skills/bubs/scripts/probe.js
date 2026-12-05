#!/usr/bin/env node
// Bubs page probe: measures a page once so reviewers don't each rebuild the same Playwright script.
// Run by `bubs.py probe URL` (which stores and summarises the result); prints one JSON object.
// Needs Node and Playwright (`require('playwright')`). Reads nothing but the page; writes only screenshots.
//
//   node probe.js <url> <outdir> <widths e.g. 375,1440> [touchBelow=768]
'use strict';
const fs = require('fs');
const path = require('path');

let chromium;
try { ({ chromium } = require('playwright')); } catch (e) {
  console.log(JSON.stringify({ error: 'playwright_missing', message: 'Node can\'t load Playwright here (npm i -D playwright)' }));
  process.exit(3);
}

const [url, outdir, widthsArg, touchArg] = process.argv.slice(2);
const widths = (widthsArg || '375,1440').split(',').map(Number).filter(Boolean);
const touchBelow = Number(touchArg || 768);

// --- runs inside the page -------------------------------------------------------------------
function collect() {
  const TARGETS = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=link],[tabindex]:not([tabindex="-1"])';
  const sel = (el) => {
    if (el.id) return '#' + el.id;
    let s = el.tagName.toLowerCase();
    if (el.classList.length) s += '.' + [...el.classList].slice(0, 2).join('.');
    const p = el.parentElement;
    if (p && p !== document.body) {
      const same = [...p.children].filter((c) => c.tagName === el.tagName);
      if (same.length > 1) s += `:nth-of-type(${same.indexOf(el) + 1})`;
      return (p.id ? '#' + p.id : p.tagName.toLowerCase() + (p.classList[0] ? '.' + p.classList[0] : '')) + ' > ' + s;
    }
    return s;
  };
  const vis = (el) => {
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    return cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0 && r.width > 0 && r.height > 0;
  };
  const W = document.documentElement.clientWidth;
  const out = { scrollWidth: document.documentElement.scrollWidth, clientWidth: W, title: document.title };
  // widest elements past the right edge
  out.overflow = [...document.querySelectorAll('body *')].filter(vis)
    .map((el) => ({ el, r: el.getBoundingClientRect() }))
    .filter(({ r }) => r.right > W + 1)
    .sort((a, b) => b.r.right - a.r.right).slice(0, 3)
    .map(({ el, r }) => ({ sel: sel(el), right: Math.round(r.right + scrollX) }));
  // text elements: own text, colour, size, box (document coordinates)
  const texts = [];
  for (const el of document.querySelectorAll('body *')) {
    if (!vis(el) || ['SCRIPT', 'STYLE', 'NOSCRIPT', 'SVG'].includes(el.tagName)) continue;
    const nodes = [...el.childNodes].filter((n) => n.nodeType === 3 && n.textContent.trim());
    if (!nodes.length) continue;
    const cs = getComputedStyle(el);
    // the boxes the glyphs actually sit in: not the element's padding, border or rounded corners
    const rects = [];
    for (const n of nodes) {
      const range = document.createRange();
      range.selectNodeContents(n);
      for (const q of range.getClientRects()) {
        if (q.width > 1 && q.height > 1) rects.push({ x: q.left + scrollX, y: q.top + scrollY, w: q.width, h: q.height });
      }
    }
    if (!rects.length) continue;
    texts.push({ sel: sel(el), text: nodes.map((n) => n.textContent).join('').trim().slice(0, 40), color: cs.color,
      size: parseFloat(cs.fontSize), bold: +cs.fontWeight >= 700, rects: rects.slice(0, 6) });
    if (texts.length >= 300) break;
  }
  out.texts = texts;
  // interactive targets
  const targets = [...document.querySelectorAll(TARGETS)].filter(vis).map((el) => {
    const r = el.getBoundingClientRect();
    const p = el.parentElement;
    const inline = el.tagName === 'A' && p && [...p.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    return { el, sel: sel(el), r, inline };
  });
  out.targets = targets.map(({ sel: s, r, inline }, i) => {
    const small = r.width < 24 || r.height < 24;
    let spaced = false;
    if (small && !inline) {  // WCAG 2.5.8 spacing exception: a 24px circle on its centre touches no other target
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      spaced = targets.every((o, j) => {
        if (j === i) return true;
        const nx = Math.max(o.r.left, Math.min(cx, o.r.right)), ny = Math.max(o.r.top, Math.min(cy, o.r.bottom));
        return Math.hypot(cx - nx, cy - ny) >= 12;
      });
    }
    return { sel: s, w: Math.round(r.width), h: Math.round(r.height), small, inline, spaced };
  });
  // names and alt text
  const named = (el) => (el.labels && el.labels.length) || el.getAttribute('aria-label') ||
    el.getAttribute('aria-labelledby') || el.getAttribute('title');
  out.unlabelled = [...document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]),select,textarea')]
    .filter((el) => vis(el) && !named(el)).map(sel);
  out.noAlt = [...document.querySelectorAll('img')].filter((el) => vis(el) && !el.hasAttribute('alt')).map(sel);
  out.coarse = matchMedia('(pointer: coarse)').matches;
  return out;
}

// --- contrast from real pixels: screenshot with text hidden, read it back through a canvas -------
const lum = ([r, g, b]) => {
  const f = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
};
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
const rgb = (s) => (s.match(/[\d.]+/g) || [0, 0, 0]).slice(0, 3).map(Number);

async function backgrounds(browser, png, boxes) {
  const page = await browser.newPage();
  const res = await page.evaluate(async ({ data, boxes }) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + data;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const g = c.getContext('2d');
    g.drawImage(img, 0, 0);
    return boxes.map((rects) => {
      const px = [];
      for (const b of rects) {  // inset 1px: the box edge can catch a neighbouring border
        const x = Math.max(0, Math.ceil(b.x) + 1), y = Math.max(0, Math.ceil(b.y) + 1);
        const w = Math.min(Math.floor(b.w) - 2, img.width - x), h = Math.min(Math.floor(b.h) - 2, img.height - y);
        if (w < 1 || h < 1) continue;
        const d = g.getImageData(x, y, w, h).data;
        const step = Math.max(1, Math.floor((w * h) / 300));
        for (let i = 0; i < w * h; i += step) px.push([d[i * 4], d[i * 4 + 1], d[i * 4 + 2]]);
      }
      return px.length ? px : null;
    });
  }, { data: png.toString('base64'), boxes });
  await page.close();
  return res;
}

(async () => {
  const browser = await chromium.launch();
  const result = { url, at: new Date().toISOString(), widths: [] };
  try {
    for (const w of widths) {
      const touch = w < touchBelow;
      const ctx = await browser.newContext({ viewport: { width: w, height: 900 }, hasTouch: touch, isMobile: touch });
      const page = await ctx.newPage();
      const consoleErrors = [], failed = [];
      page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text().slice(0, 160)); });
      page.on('pageerror', (e) => consoleErrors.push(String(e).slice(0, 160)));
      page.on('requestfailed', (r) => failed.push(`${r.url()} (${(r.failure() || {}).errorText || 'failed'})`));
      page.on('response', (r) => { if (r.status() >= 400) failed.push(`${r.url()} (${r.status()})`); });
      let resp;
      try {
        resp = await page.goto(url, { waitUntil: 'networkidle', timeout: 30000 });
      } catch (e) {
        const why = (String(e).match(/net::[A-Z_]+|Timeout [^\n]*/) || [String(e).split('\n')[0]])[0];
        throw new Error(`couldn't load ${url} (${why}): is the server running? (bubs.py probe … --serve "<cmd>")`);
      }
      const data = await page.evaluate(collect);
      fs.mkdirSync(outdir, { recursive: true });
      const fold = path.join(outdir, `probe-${w}.png`), full = path.join(outdir, `probe-${w}-full.png`);
      await page.screenshot({ path: fold });
      await page.screenshot({ path: full, fullPage: true });
      await page.addStyleTag({ content: '*{color:transparent!important;text-shadow:none!important;caret-color:transparent!important}' });
      const bare = await page.screenshot({ fullPage: true });
      const bgs = await backgrounds(browser, bare, data.texts.map((t) => t.rects));
      const contrast = [];
      data.texts.forEach((t, i) => {
        const px = bgs[i];
        if (!px || !px.length) return;
        const fg = rgb(t.color);
        const worst = Math.min(...px.map((p) => ratio(fg, p)));
        const need = t.size >= 24 || (t.bold && t.size >= 18.66) ? 3 : 4.5;
        if (worst < need) contrast.push({ sel: t.sel, text: t.text, ratio: +worst.toFixed(2), need, size: t.size });
      });
      contrast.sort((a, b) => a.ratio / a.need - b.ratio / b.need);
      result.widths.push({
        width: w, touch, coarse: data.coarse, status: resp && resp.status ? resp.status() : 0,
        scrollWidth: data.scrollWidth, overflow: data.scrollWidth > w ? data.overflow : [],
        contrast: contrast.slice(0, 8), contrastFailures: contrast.length, textsChecked: data.texts.length,
        smallTargets: touch ? data.targets.filter((t) => t.small && !t.inline && !t.spaced).map(({ sel: s, w: tw, h }) => ({ sel: s, w: tw, h })) : [],
        smallButSpaced: touch ? data.targets.filter((t) => t.small && (t.inline || t.spaced))
          .map(({ sel: s, w: tw, h, inline }) => ({ sel: s, w: tw, h, why: inline ? 'inline link' : 'spacing' })) : [],
        unlabelled: data.unlabelled, noAlt: data.noAlt,
        consoleErrors: consoleErrors.slice(0, 5), failedRequests: failed.slice(0, 5),
        screenshots: { fold, full },
      });
      await ctx.close();
    }
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify(result));
})().catch((e) => { console.log(JSON.stringify({ error: 'probe_failed', message: String(e.message || e).slice(0, 300) })); process.exit(1); });
