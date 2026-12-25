# Bubs website

The official site, live at <https://bubs.getarq.in/>. Plain HTML, CSS and vanilla JavaScript: no
framework, no build step, no backend. Every asset path is relative, so the folder works from any
hosting directory.

- `index.html`: the page, with its title, description, social cards and structured data (JSON-LD:
  SoftwareApplication, WebSite, FAQPage; the FAQ answers match the visible FAQ word for word).
- `style.css`, `script.js`: styles and a small deferred script (the phone menu, copy buttons,
  keyboard access for commands that scroll sideways, and opening an evaluation round when a link
  points into it). The page is complete with JavaScript off, and the one load animation (the crew
  slip and its stamp) is skipped under `prefers-reduced-motion`. `index.html` links both files with
  `?v=<first 8 hex of sha256(style.css + script.js)>`: update it when either file changes.
- The look is a risograph zine: white stock `#F6F7F3`, teal `#006A72` fields with white text,
  deep teal `#123F45` for text on paper and the roles section, near-black teal `#0B2E33` for command
  blocks and the footer, red `#D62839` for dots, rules, stamps and the shadow on big type, and yellow
  `#FFE800` as a sparing highlight. Halftone bots, dotted rules, plates slightly out of register.
  Anybody (display, wide and heavy), Atkinson Hyperlegible Next (text) and Atkinson Hyperlegible Mono
  (commands and file names only). No eyebrow labels, section numbers, italic accent words or
  middle-dot strings.
- The Evaluation section shows rounds one to three with their methods and limits, plus the test
  suite. Figures come from `evals/README.md`, `evals/round2/RESULTS.md` and `evals/round3/RESULTS.md`.
  Keep limits, failures and open bugs next to the results, mark offline app tests as offline, and
  describe unfixed bugs without steps to trigger them.
- **Adding an install route:** add a row to the "Other assistants" table in the Install section,
  with an `id` starting `i-`. Copy buttons are wired up automatically.
- `404.html`: self-contained not-found page (inline CSS, system fonts).
- `img/`: icons, the social card (`og.png`) and screenshots. Site pictures must stay in `img/`.
- `img/fonts/`: the self-hosted fonts (WOFF2, Latin subset, about 90 KB in all, from Google Fonts) and
  their SIL Open Font License texts. No font CDN is used. `og.png` is a 1200×630 social card in the same style.
- `robots.txt`, `sitemap.xml`, `llms.txt`: for search engines and AI search.
- `_headers`: security and cache headers for Cloudflare Pages.
- `.htaccess`: the same headers, cache rules and the 404 page for Apache (Hostinger).

The site address appears in `index.html` (canonical, Open Graph, Twitter, JSON-LD), `404.html`
(the "Back to Bubs" link), `robots.txt`, `sitemap.xml` and `llms.txt`. Update all of them together,
and the `lastmod` date in `sitemap.xml` when the page changes.

## Deploy

The live site is Cloudflare Pages, connected to this repository: every push to `main` publishes
`site/`. The steps below are only for static hosting such as Hostinger.

## Deploy on Hostinger

1. In hPanel, open **Domains → Subdomains** and check which folder `bubs.getarq.in` points to
   (for example `public_html/bubs`, or the subdomain's own root).
2. Open **File Manager** (or connect over FTP/SFTP) and go to that folder.
3. Upload the **contents** of `site/`, not the `site` folder itself: `index.html`, `style.css`,
   `script.js`, `404.html`, `img/` (with `img/fonts/`), `robots.txt`, `sitemap.xml`, `llms.txt`, `site.webmanifest` and
   `.htaccess`. File Manager hides dotfiles by default; turn on "show hidden files" to check that
   `.htaccess` arrived. `_headers` and `README.md` are not needed there but do no harm.
4. Open <https://bubs.getarq.in/> and a made-up address such as `/nope` to check the page and the 404.

`.htaccess` sets `ErrorDocument 404 /404.html`, which assumes the subdomain's folder is its web root
(the usual setup). If you serve the site from a sub-path of another domain instead, change it to that
path, for example `/bubs/404.html`. The header and cache rules are wrapped in `<IfModule>`, so a
server without those modules still serves the site.

## Deploy on Cloudflare Pages

The Pages project builds automatically from the `main` branch of the repository:

- Framework preset: **None**
- Build command: *(empty)*
- Build output directory: **`site`**

Cloudflare Pages reads `_headers` for the headers and serves `404.html` for unknown paths on its own;
it ignores `.htaccess`.
