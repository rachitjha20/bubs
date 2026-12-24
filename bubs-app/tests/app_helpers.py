"""Shared bits for the Application Mode tests: import path, a fake HTTP server for provider APIs."""
import http.server
import json
import os
import sys
import threading

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # bubs-app/ (repository or release zip)
REPO = os.path.dirname(APP)
IN_REPO = os.path.isfile(os.path.join(REPO, "tools", "make_bubs_app.py"))
if APP not in sys.path:
    sys.path.insert(0, APP)
# Tests never ask GitHub for a newer version (the update checker has its own tests with a fake opener).
os.environ["BUBS_NO_UPDATE_CHECK"] = "1"


class FakeAPI:
    """Serves queued responses; records every request (path, headers, JSON body).

    Each queued item is (status, body) where body is a dict (sent as JSON), a str (sent raw, e.g. SSE)
    or a list of str lines. body may also be a function of the recorded request that returns
    (status, body): a fake server that checks what it was sent, the way the real API would.
    """

    def __init__(self):
        self.queue, self.requests = [], []
        # Optional: fn(request, body) -> SSE text, applied to a queued dict when the request asked to stream.
        # Lets one canned JSON response exercise both the plain and the streaming path of an adapter.
        self.sse_wrap = None
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _serve(self):
                n = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(n) if n else b""
                outer.requests.append({"method": self.command, "path": self.path,
                                       "headers": {k.lower(): v for k, v in self.headers.items()},
                                       "body": json.loads(raw) if raw else None})
                status, body, headers = outer.queue.pop(0) if outer.queue else (500, {"error": "nothing queued"}, {})
                if callable(body):
                    status, body = body(outer.requests[-1])
                req = outer.requests[-1]
                if outer.sse_wrap and status == 200 and isinstance(body, dict) and (
                        (req["body"] or {}).get("stream") is True or "streamGenerateContent" in req["path"]):
                    body = outer.sse_wrap(req, body)
                data = (json.dumps(body) if isinstance(body, dict) else
                        "".join(body) if isinstance(body, list) else body).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = _serve

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def add(self, body, status=200, headers=None):
        self.queue.append((status, body, headers or {}))

    def close(self):
        self.server.shutdown()
        self.server.server_close()
