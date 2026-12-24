// Objective checks for the planted-problem site. Usage: node audit_check.js <siteDir>
const { chromium } = require('playwright');
const path = require('path'), fs = require('fs');
(async () => {
  const dir = path.resolve(process.argv[2]);
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 375, height: 800 }, isMobile: true, hasTouch: true, deviceScaleFactor: 1 });
  const p = await ctx.newPage();
  const errors = [];
  p.on('pageerror', e => errors.push(String(e)));
  p.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await p.goto('file://' + path.join(dir, 'index.html'));
  await p.waitForTimeout(300);
  const r = await p.evaluate(() => {
    const lum = c => { const m = c.match(/[\d.]+/g).map(Number); const [R, G, B] = m.slice(0, 3).map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * R + 0.7152 * G + 0.0722 * B; };
    const bg = el => { while (el) { const c = getComputedStyle(el).backgroundColor; const a = c.match(/[\d.]+/g); if (a && (a.length < 4 || +a[3] > 0.5)) return c; el = el.parentElement; } return 'rgb(255,255,255)'; };
    const low = [];
    document.querySelectorAll('body *').forEach(el => {
      const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      if (!own || el.closest('svg') || el.getClientRects().length === 0) return;
      const s = getComputedStyle(el); const L1 = lum(s.color), L2 = lum(bg(el));
      const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
      const big = parseFloat(s.fontSize) >= 24 || (parseFloat(s.fontSize) >= 18.66 && +s.fontWeight >= 700);
      if (ratio < (big ? 3 : 4.5)) low.push(el.tagName + ':' + ratio.toFixed(2) + ':' + el.textContent.trim().slice(0, 20));
    });
    const hs = [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].map(h => +h.tagName[1]);
    let skip = false; for (let i = 1; i < hs.length; i++) if (hs[i] > hs[i - 1] + 1) skip = true;
    const unlabelled = [...document.querySelectorAll('input:not([type=hidden]),select,textarea')].filter(i =>
      !(i.labels && i.labels.length) && !i.getAttribute('aria-label') && !i.getAttribute('aria-labelledby')).length;
    const small = [...document.querySelectorAll('a,button,input,select,textarea')].filter(e => { const q = e.getBoundingClientRect(); return q.width && q.height && Math.min(q.width, q.height) < 24; }).map(e => e.tagName + (e.textContent || '').trim().slice(0, 10));
    const links = [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href'));
    return { viewport: !!document.querySelector('meta[name=viewport]'), sw: document.documentElement.scrollWidth,
      noAlt: [...document.querySelectorAll('img')].filter(i => !i.hasAttribute('alt')).length, low, skip, unlabelled, small, links };
  });
  const brokenLinks = r.links.filter(h => !h.startsWith('#') && !/^(https?:|mailto:|tel:)/.test(h) && !fs.existsSync(path.join(dir, h.split('#')[0])));
  const anchorsMissing = await p.evaluate(ls => ls.filter(h => h.startsWith('#') && h.length > 1 && !document.getElementById(h.slice(1))), r.links);
  try {
    const ins = await p.$$('form input');
    for (const i of ins) { const t = await i.getAttribute('type'); await i.fill(t === 'email' ? 'a@b.co' : 'Asha'); }
    const btn = await p.$('form button, form [type=submit]'); if (btn) await btn.click();
    await p.waitForTimeout(300);
  } catch (e) { errors.push('submit-flow: ' + e.message.split('\n')[0]); }
  const out = {
    '1 viewport meta': r.viewport, '2 img alt': r.noAlt === 0, '3 no sideways scroll at 375': r.sw <= 375,
    '4 contrast': r.low.length === 0, '5 heading order': !r.skip, '6 inputs labelled': r.unlabelled === 0,
    '7 tap targets >=24px': r.small.length === 0, '8 no broken links': brokenLinks.length === 0 && anchorsMissing.length === 0,
    '9 no JS errors (load+submit)': errors.length === 0 };
  const pass = Object.values(out).filter(Boolean).length;
  console.log(JSON.stringify({ dir: path.basename(dir), pass, out, detail: { sw: r.sw, low: r.low, small: r.small, brokenLinks, anchorsMissing, errors } }));
  await b.close();
})();
