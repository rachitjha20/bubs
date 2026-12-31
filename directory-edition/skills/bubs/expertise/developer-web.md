# Dev's web pack

Read this for any web page or front end, in any framework. Load words: web, website, site, page, pages,
frontend, html, css, ui, react, vue, svelte, landing, menu, form, dashboard.
Checked in December 2026. Features that are "Baseline widely available" are safe without fallbacks;
for newer ones, detect the feature and keep a small fallback (under about 50 lines, no heavy polyfill).

## The platform before a library
- Dialogs: a native <dialog> opened with showModal() gives focus trapping, Esc, the top layer and focus
  return for free; don't add role="dialog", aria-modal or a hand-made focus trap. Close with
  <form method="dialog">. Name it with aria-labelledby. Stop the page scrolling under it with CSS
  (overscroll-behavior on the dialog, :has(dialog[open]) on the root), not overflow on body.
- Menus, tooltips, pickers: the popover attribute, with CSS anchor positioning where supported.
- Styling state: :has(), :is(), :where(), :user-invalid, container queries for components, @layer for
  ordering, custom properties for tokens. No global resets that undo the user's settings.
- Colour: one set of tokens with light-dark() or prefers-color-scheme; oklch() for scales you derive.
- Motion: transform and opacity only; View Transitions for page and state changes; everything behind
  prefers-reduced-motion.

## Forms (where generated code goes wrong most)
- A real <form> with a submit <button>; every control has a name and a <label for>; helper buttons get
  type="button". Group with <fieldset> and <legend>.
- Labels stay visible; placeholder is never the label. Required fields marked in the label and with
  required.
- autocomplete on every personal field (name, email, tel, street-address, one-time-code, new-password),
  inputmode for keyboards. Never type="number" for phones, PINs, cards or postcodes. One input per value;
  never split an OTP into boxes. Never block paste.
- Native constraints first (required, minlength, pattern), messages next to the field via
  aria-describedby, aria-invalid on failure, announced with aria-live. Never auto-submit on change.

## Speed
- The largest image above the fold: a real <img> with width and height, fetchpriority="high", never
  lazy-loaded. Every other image loading="lazy", in AVIF or WebP, with srcset.
- Fonts: at most two families, preloaded woff2, font-display: swap, a size-adjusted fallback.
- Scripts: defer or type="module"; third-party scripts late. Main-thread work over 50 ms gets split
  (yield to the browser); over about 250 ms moves to a worker.
- Targets: LCP under 2.5 s, INP under 200 ms, CLS under 0.1 on a mid-range phone.

## Accessibility you can test
- Semantic elements first (button, a, nav, main, h1 to h6 in order); ARIA only where HTML has nothing.
- Every action works by keyboard with a visible focus ring; nothing only on hover.
- <html lang>, a skip link, alt text that says what an image tells, and errors and status changes
  announced. Text resizes to 200% without breaking; nothing needs sideways scroll at 320 px.

## Building the design as drawn
- Copy the design file's tokens into CSS custom properties first and use only them; no framework
  default colours, radii or shadows left showing. Fonts as local files (font hosts are often blocked).
- Every section, word and state in the design is built, with the user's real content. A gap you
  can't build goes in OPEN, never quietly dropped or swapped for a stock pattern.

## Before you hand back
- Open the real pages in a browser at 360 and 1280 wide, with no console errors and no failed
  requests. Tab through every form. Put the screenshot next to the design and fix what differs.

Adapted from Google Chrome's Modern Web Guidance guides (CC BY 4.0): condensed and reworded.
