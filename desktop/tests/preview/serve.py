"""Preview Bubs Desktop's page in a normal browser, with Tauri faked by mock-tauri.js.

    python3 desktop/tests/preview/serve.py        # then open http://127.0.0.1:8790/?scene=live

/window.html is the full window. Scenes: live (a run in progress), done (the fixture's finished run), approval, offline, plugin, empty, tech (a build gets the technology question),
changes (a finished request with what it changed and Undo), build (a finished build with its browser test and Finish this; set BUBS_PREVIEW_SHOTS to a folder of
screenshots from a browser test, such as ~/.bubs/browser-tests/<run>).
Add &theme=dark for the dark look and &projects=3 to show the project switcher with three projects.
Only for looking at the page: nothing here talks to a real Bubs backend.
"""
import http.server
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", "..", "src"))
FIXTURES = os.path.normpath(os.path.join(HERE, "..", "fixtures"))


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=SRC, **kw)

    def log_message(self, *a):
        pass

    def send_file(self, path, ctype):
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("content-type", ctype)
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?", 1)[0]
        if p in ("/", "/index.html", "/window.html"):
            page = "window" if p == "/window.html" else "index"
            with open(os.path.join(SRC, page + ".html"), encoding="utf-8") as f:
                html = f.read()
            js = "window.js" if page == "window" else "app.js"
            html = html.replace(f'<script type="module" src="{js}">',
                                f'<script src="/__preview/mock-tauri.js"></script>\n<script type="module" src="{js}">')
            body = html.encode()
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.send_header("cache-control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif p == "/__preview/mock-tauri.js":
            self.send_file(os.path.join(HERE, "mock-tauri.js"), "text/javascript")
        elif p.startswith("/__preview/shots/") and os.environ.get("BUBS_PREVIEW_SHOTS"):
            # scene=build: real browser-test screenshots from a folder you name (any report folder)
            name = os.path.basename(p)
            path = os.path.join(os.environ["BUBS_PREVIEW_SHOTS"], name)
            if name.endswith(".png") and os.path.isfile(path):
                self.send_file(path, "image/png")
            else:
                self.send_error(404)
        elif p == "/__preview/skills-page.json":
            self.send_file(os.path.join(FIXTURES, "skills-page.json"), "application/json")
        elif p == "/__preview/skill-find.json":
            self.send_file(os.path.join(FIXTURES, "skill-find.json"), "application/json")
        elif p == "/__preview/app-squad.json":
            self.send_file(os.path.join(FIXTURES, "app-squad.json"), "application/json")
        else:
            super().do_GET()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8790
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
