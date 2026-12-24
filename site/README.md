# Bubs website

The official site, live at <https://bubs.getarq.in/>. Plain HTML, CSS and vanilla JavaScript: no
framework, no build step, no backend. Every asset path is relative, so the folder works from any
hosting directory.

- `index.html`: the page, with its title, description, social cards and structured data (JSON-LD:
  SoftwareApplication, WebSite, FAQPage; the FAQ answers match the visible FAQ word for word).
- `style.css`, `script.js`: styles and a small deferred script (mobile menu, FAQ accordion, copy
  buttons). The page is complete with JavaScript off. The only animation numbers the steps of the
  hero drawing, and it is off under `prefers-reduced-motion`.
- The look ("the Dispatch"): warm paper `#F2EEE5`, ink `#191815`, one accent, signal vermilion
  `#B83A1B`, fine rules, and three typefaces: Instrument Serif (display), IBM Plex Sans (text) and
  IBM Plex Mono (commands and labels). The hero and company-mode drawings are inline SVG and HTML.
- **Adding an install route:** in the Install section, copy one `<article class="inst">` block (the
  comment above the blocks explains the parts), give it a new `id` and add a link to it in the
  platform index. Copy buttons are wired up automatically.
- `404.html`: self-contained not-found page (inline CSS, system fonts).
- `img/`: icons, the social card (`og.png`) and screenshots. Site pictures must stay in `img/`.
- `img/fonts/`: the self-hosted fonts (WOFF2, Latin subset, about 120 KB in all, from Fontsource) and
  their SIL Open Font License texts. No font CDN is used. `og.png` is a 1200×630 capture of the hero.
- `robots.txt`, `sitemap.xml`, `llms.txt`: for search engines and AI search.
- `_headers`: security and cache headers for Cloudflare Pages.
- `.htaccess`: the same headers, cache rules and the 404 page for Apache (Hostinger).

The site address appears in `index.html` (canonical, Open Graph, Twitter, JSON-LD), `404.html`
(the "Back to Bubs" link), `robots.txt`, `sitemap.xml` and `llms.txt`. Update all of them together,
and the `lastmod` date in `sitemap.xml` when the page changes.

## Deploy on Hostinger (bubs.getarq.in)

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
