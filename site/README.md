# Bubs website

The official site, live at <https://bubs.getarq.in/>. Plain HTML, CSS and vanilla JavaScript: no
framework, no build step, no backend. Every asset path is relative, so the folder works from any
hosting directory.

- `index.html`: the page, with its title, description, social cards and structured data (JSON-LD:
  SoftwareApplication, WebSite, FAQPage; the FAQ answers match the visible FAQ word for word).
- `style.css`, `script.js`: styles and a deferred script (menu, scroll reveals, the hero's
  orchestration sequence with Pause and Replay, the team tabs, the company-mode run, expanding jobs and
  install sections, FAQ, copy buttons). The page is complete with JavaScript off, and every animation
  shows its finished state under `prefers-reduced-motion`. `index.html` links both files with
  `?v=<first 8 hex of sha256(style.css + script.js)>`: update it when either file changes.
- The look: warm ivory `#F5F0E6` and deep navy `#172B4D`, coral `#FF7043` for the Captain and what
  matters most, and one colour per agent group (Core, Strategy gold `#E7B94C`, Product rose
  `#D9A9B7`, Engineering teal `#287C78`, Growth, Operations), used for the groups only. Instrument
  Serif (display), DM Sans (text), IBM Plex Mono (commands and labels).
- The Evaluation section shows both 24 December 2026 rounds. Round one's figures come from
  `evals/README.md`, round two's from `evals/round2/RESULTS.md`. Keep limits, failures and open bugs
  next to the results, mark offline app tests as offline, and describe unfixed bugs without steps to
  trigger them.
- **Adding an install route:** in the Install section, copy one `<details class="inst">` block (the
  comment above the blocks explains the parts), give it a new `id` and add a link to it in the
  platform index. Copy buttons are wired up automatically.
- `404.html`: self-contained not-found page (inline CSS, system fonts).
- `img/`: icons, the social card (`og.png`) and screenshots. Site pictures must stay in `img/`.
- `img/fonts/`: the self-hosted fonts (WOFF2, Latin subset, about 120 KB in all, from Fontsource) and
  their SIL Open Font License texts. No font CDN is used. `og.png` is a 1200×630 capture of the hero.
- `claude-code/`, `chatgpt/`, `gemini/`, `local-ai/`: one guide page per assistant, each with its own title,
  description, canonical address, breadcrumb and FAQ structured data (the FAQ text matches the page).
  They share `style.css` and `script.js` (linked as `../style.css?v=...`, same hash as `index.html`).
- `robots.txt` (allows every crawler, and names the AI search crawlers), `sitemap.xml` (every page),
  `llms.txt` (a short summary for AI assistants) and `llms-full.txt` (the whole site as Markdown, built by
  `python3 tools/site_markdown.py`: run it after changing any page). `.well-known/security.txt` says where to
  report a security problem. `tests/test_site_assets.py` checks the hash, sitemap, canonicals, titles,
  structured data, llms links and that `llms-full.txt` is current.
- `_headers`: security and cache headers for Cloudflare Pages.
- `.htaccess`: the same headers, cache rules and the 404 page for Apache (Hostinger).

The site address appears in `index.html` (canonical, Open Graph, Twitter, JSON-LD), `404.html`
(the "Back to Bubs" link), the guide pages, `robots.txt`, `sitemap.xml`, `llms.txt`, `llms-full.txt`,
`.well-known/security.txt` and `tools/site_markdown.py`. Update all of them together,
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
