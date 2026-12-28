"""A tiny MCP server for the tests: stdio (default) or Streamable HTTP (``--http``, prints its URL).

Tools: echo (read-only hint), wipe (destructive hint), fail (isError), env (shows FAKE_TOKEN, HTTPS_PROXY and
whether OPENAI_API_KEY reached it), links (resource links), and with --many 30 extra tools over two pages.
Logs a non-JSON line to stdout first, as some real servers do. ``--die`` writes an error to stderr and exits,
as a real server does when it can't start. Over HTTP, a request with Python's default user agent gets
HTTP 403 "error code: 1010", as Cloudflare-hosted servers answered on 28 Dec 2026."""
import http.server
import json
import os
import sys
import threading

MANY = "--many" in sys.argv


def tools(cursor):
    base = [
        {"name": "echo", "description": "Echo the text back", "annotations": {"readOnlyHint": True},
         "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
        {"name": "wipe", "description": "Delete everything", "annotations": {"destructiveHint": True},
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "fail", "description": "Always fails", "inputSchema": {"type": "object", "properties": {}}},
        {"name": "env", "description": "Show env", "inputSchema": {"type": "object", "properties": {}}},
        {"name": "links", "description": "Resource links", "inputSchema": {"type": "object", "properties": {}}},
        {"name": "weird.name/with spaces", "description": "x" * 5000, "inputSchema": {"type": "object"}},
    ]
    if not MANY:
        return {"tools": base}
    extra = [{"name": f"t{i}", "inputSchema": {"type": "object"}} for i in range(30)]
    if cursor is None:
        return {"tools": base + extra[:15], "nextCursor": "p2"}
    return {"tools": extra[15:]}


def handle(msg):
    m, p = msg.get("method"), msg.get("params") or {}
    if m == "initialize":
        return {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                "serverInfo": {"name": "fake-mcp", "version": "0.1"}}
    if m == "tools/list":
        return tools(p.get("cursor"))
    if m == "tools/call":
        name, args = p.get("name"), p.get("arguments") or {}
        if name == "echo":
            return {"content": [{"type": "text", "text": "echo: " + str(args.get("text"))}]}
        if name == "wipe":
            return {"content": [{"type": "text", "text": "wiped"}]}
        if name == "fail":
            return {"content": [{"type": "text", "text": "it broke"}], "isError": True}
        if name == "env":
            return {"content": [{"type": "text", "text": json.dumps(
                {"FAKE_TOKEN": os.environ.get("FAKE_TOKEN"), "openai": "OPENAI_API_KEY" in os.environ,
                 "proxy": os.environ.get("HTTPS_PROXY")})}]}
        if name == "links":
            return {"content": [{"type": "resource_link", "uri": "demo://doc/1", "name": "Doc one"},
                                {"type": "resource_link", "uri": "demo://doc/2"}]}
        return {"content": [{"type": "image", "data": "x"}]}
    raise KeyError(m)


def answer(msg):
    if "id" not in msg:
        return None
    try:
        return {"jsonrpc": "2.0", "id": msg["id"], "result": handle(msg)}
    except KeyError:
        return {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "no such method"}}


def stdio():
    print("fake-mcp starting (a log line, not JSON-RPC)", flush=True)
    for line in sys.stdin:
        if not line.strip():
            continue
        out = answer(json.loads(line))
        if out:
            print(json.dumps(out), flush=True)


class H(http.server.BaseHTTPRequestHandler):
    sessions = set()

    def log_message(self, *a):
        pass

    def do_POST(self):
        if self.headers.get("user-agent", "").startswith("Python-urllib"):
            body = b"error code: 1010"
            self.send_response(403)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        msg = json.loads(self.rfile.read(int(self.headers["content-length"])))
        sid = self.headers.get("mcp-session-id")
        if msg.get("method") != "initialize" and sid not in H.sessions:
            self.send_response(400)
            self.end_headers()
            return
        out = answer(msg)
        self.send_response(200 if out else 202)
        if msg.get("method") == "initialize":
            H.sessions.add("s-1")
            self.send_header("mcp-session-id", "s-1")
        if out:
            body = ("event: message\ndata: " + json.dumps(out) + "\n\n").encode()
            self.send_header("content-type", "text/event-stream")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.end_headers()

    def do_DELETE(self):
        H.sessions.discard(self.headers.get("mcp-session-id"))
        self.send_response(204)
        self.end_headers()


if __name__ == "__main__":
    if "--http" in sys.argv:
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        print(f"http://127.0.0.1:{srv.server_address[1]}/mcp", flush=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        sys.stdin.read()                  # run until the test closes stdin
    elif "--die" in sys.argv:
        print("Error: None of the specified directories are accessible", file=sys.stderr, flush=True)
        sys.exit(1)
    else:
        stdio()
