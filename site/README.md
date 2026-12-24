# Bubs website

The static site published on Cloudflare Pages. Plain HTML and images, no build step.

- `index.html`: the page, with its title, description, social cards and structured data.
- `robots.txt`, `sitemap.xml`, `llms.txt`: for search engines and AI search.
- `_headers`: security and cache headers that Cloudflare Pages applies.

The site address appears in `index.html`, `robots.txt`, `sitemap.xml` and `llms.txt`. Update all of
them together, and the `lastmod` date in `sitemap.xml` when the page changes.
