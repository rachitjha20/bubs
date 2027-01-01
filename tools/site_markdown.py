#!/usr/bin/env python3
"""Build site/llms-full.txt: the website's text as plain Markdown, for AI assistants and answer engines.

It reads site/index.html and each guide page listed in site/sitemap.xml, keeps headings, paragraphs,
lists, table rows and code, and drops navigation, the footer, scripts, styles and SVG drawings. Then it
appends the product documents written in Markdown (DOCS below) as they are.
Run it after changing any page:  python3 tools/site_markdown.py   (a test checks the file is current).
"""
import html.parser
import pathlib
import re
import urllib.parse
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
BASE = "https://bubs.getarq.in/"
DOCS = ("ai-product-profile.md", "features.md", "architecture.md", "local-installation.md", "integrations.md",
        "security.md", "changelog.md", "faq.md", "comparison.md")
SKIP = {"script", "style", "svg", "nav", "footer", "button", "head", "template"}
BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "pre", "tr", "summary", "dt", "dd", "figcaption", "blockquote"}


class _Md(html.parser.HTMLParser):
    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.url, self.out, self.buf, self.skip, self.pre, self.stack = url, [], [], 0, 0, []
        self.href = None

    def flush(self, prefix=""):
        text = "".join(self.buf)
        self.buf = []
        if not self.pre:
            text = re.sub(r"\s+", " ", text).strip()
        if text.strip():
            self.out.append(prefix + text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.skip or tag in SKIP or "aria-hidden" in a and a["aria-hidden"] == "true" or "sr-only" in (a.get("class") or ""):
            if tag not in ("br", "img", "input", "meta", "link", "use", "path", "line", "circle"):
                self.skip += 1
            return
        if tag in BLOCK:
            self.flush(self._prefix())
            self.stack.append(tag)
        if tag == "pre":
            self.pre += 1
            self.buf.append("```\n")
        elif tag == "code" and not self.pre:
            self.buf.append("`")
        elif tag in ("td", "th"):
            self.buf.append(" | ")
        elif tag == "a":
            self.href = a.get("href")
            self.buf.append("[")
        elif tag == "br":
            self.buf.append(" ")

    def handle_endtag(self, tag):
        if self.skip:
            if tag not in ("br", "img", "input", "meta", "link", "use", "path", "line", "circle"):
                self.skip -= 1
            return
        if tag == "code" and not self.pre:
            self.buf.append("`")
        elif tag == "a":
            href = self.href or ""
            if href and not re.match(r"[a-z]+:", href):
                href = urllib.parse.urljoin(self.url, href)
            self.buf.append(f"]({href})" if href else "]")
            self.href = None
        if tag == "pre":
            self.buf.append("\n```")
            self.flush("")
            self.pre -= 1
            if self.stack and self.stack[-1] == "pre":
                self.stack.pop()
            return
        if tag in BLOCK:
            prefix = self._prefix()
            if self.stack:
                self.stack.pop()
            self.flush(prefix)

    def _prefix(self):
        top = self.stack[-1] if self.stack else ""
        return {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### ", "li": "- ", "summary": "### "}.get(top, "")

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def page_text(path, url):
    src = path.read_text(encoding="utf-8")
    main = re.search(r"<main\b.*?</main>", src, re.S)
    p = _Md(url)
    p.feed(main.group(0) if main else src)
    p.flush()
    lines = [re.sub(r"\[\]\([^)]*\)", "", ln).rstrip() for ln in p.out]
    lines = [ln for ln in lines if ln.strip() and ln.strip() not in ("-", "|")]
    return "\n\n".join(lines)


def build():
    urls = re.findall(r"<loc>(.*?)</loc>", (SITE / "sitemap.xml").read_text(encoding="utf-8"))
    parts = ["# Bubs: the full website as Markdown",
             "> Generated from the pages at " + BASE + " by tools/site_markdown.py. "
             "A shorter summary is at " + BASE + "llms.txt."]
    for url in urls:
        rel = url[len(BASE):]
        path = SITE / rel / "index.html" if rel else SITE / "index.html"
        parts.append("---\n\nSource: " + url + "\n\n" + page_text(path, url))
    for name in DOCS:
        parts.append("---\n\nSource: " + BASE + name + "\n\n" + (SITE / name).read_text(encoding="utf-8").strip())
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    out = SITE / "llms-full.txt"
    text = build()
    if "--check" in sys.argv:
        sys.exit(0 if out.exists() and out.read_text(encoding="utf-8") == text else 1)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)} ({len(text):,} characters)")
