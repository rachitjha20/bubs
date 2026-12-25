"""1.6.1: the corner widget's status.json is readable only by pages on this computer (and origins the
user lists), and the server answers only requests addressed to localhost."""
import http.client
import json
import socket
import subprocess
import sys
import time

from helpers import BUBS, Sandbox


class WidgetOrigins(Sandbox):
    def start(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([sys.executable, BUBS, "serve", "--port", str(port)], cwd=self.proj,
                             env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (p.terminate(), p.wait(5)))
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    return port
            except OSError:
                time.sleep(0.1)
        self.fail("serve didn't start")

    def get(self, port, path="/status.json", host=None, origin=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        headers = {"Host": host or f"127.0.0.1:{port}"}
        if origin:
            headers["Origin"] = origin
        c.request("GET", path, headers=headers)
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, body

    def test_only_this_computers_pages_can_read_it(self):
        self.run_bubs("task", "add", "a private goal", "--agent", "researcher")
        port = self.start()
        status, h, body = self.get(port)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["goal"], "a private goal")
        self.assertNotIn("access-control-allow-origin", h)          # same-origin use needs none
        for origin in ("https://example.com", "null", "http://localhost.example.com", "http://127.0.0.1.evil.test"):
            status, h, _ = self.get(port, origin=origin)
            self.assertEqual(status, 200)
            self.assertNotIn("access-control-allow-origin", h, origin)
            self.assertEqual(h.get("vary"), "Origin")
        for origin in ("http://localhost:3000", "http://127.0.0.1:5173", "https://localhost", "http://[::1]:8080"):
            self.assertEqual(self.get(port, origin=origin)[1].get("access-control-allow-origin"), origin)

    def test_other_host_names_are_refused(self):
        port = self.start()
        for host in ("attacker.example", f"attacker.example:{port}", "127.0.0.1.nip.io", ""):
            status, h, body = self.get(port, host=host or " ")
            self.assertEqual(status, 403, host)
            self.assertNotIn(b"goal", body)
        self.assertEqual(self.get(port, "/", host=f"localhost:{port}")[0], 200)
        self.assertEqual(self.get(port, host=f"[::1]:{port}")[0], 200)
        self.assertEqual(self.get(port, "/bubs-widget.js", host="attacker.example")[0], 403)

    def test_listed_origins_are_allowed(self):
        self.run_bubs("config", "set", "widget_origins", "https://board.example, https://wall.example/")
        port = self.start()
        self.assertEqual(self.get(port, origin="https://board.example")[1].get("access-control-allow-origin"),
                         "https://board.example")
        self.assertEqual(self.get(port, origin="https://wall.example")[1].get("access-control-allow-origin"),
                         "https://wall.example")
        self.assertNotIn("access-control-allow-origin", self.get(port, origin="https://other.example")[1])
