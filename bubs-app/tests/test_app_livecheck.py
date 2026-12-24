"""`live-check`: the stages run in order and report ok / warn / fail per stage, a failed key stops the rest,
the report never carries a key (even one a provider echoes back in an error), and the command asks before
spending. Uses the offline mock: the point of live-check is the real services, which tests can't reach."""
import io
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import cli, livecheck
from bubs_core.db import Database
from bubs_core.providers import ProviderError, Result, Usage, make
from bubs_core.usage import Ledger

FAKE_KEY = "sk-ant-" + "x" * 40


def good(req):
    last = req.messages[-1]
    if req.tools:
        if last["role"] == "tool":
            return Result("42", Usage("actual", 30, 2), req.model, "end_turn")
        return Result("", Usage("actual", 40, 10), req.model, "tool_use",
                      tool_calls=[{"id": "c1", "name": "add_numbers", "arguments": {"a": 17, "b": 25}}],
                      provider_data={"anthropic": {"content": []}})
    if "ready" in last["content"]:
        return Result("ready", Usage("actual", 12, 1), req.model, "end_turn")
    return Result("1 2 3 4 5", Usage("actual", 12, 9), req.model, "end_turn")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-lc-")
        self.db = Database(os.path.join(self.tmp, "c.db"))
        self.ledger = Ledger(self.db, {"mock-1": {"input": 1, "output": 1}})
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": self.tmp})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def check(self, responder, **kw):
        return livecheck.Check("mock", "mock-1", self.ledger, maker=lambda name, model: make("mock", responder=responder,
                                                                                              model=model), **kw)


class StagesTest(Base):
    def test_all_stages(self):
        c = self.check(good)
        res = {r["stage"]: r for r in c.all()}
        for s in ("models", "reply", "stream", "tools", "tools-stream"):
            self.assertEqual(res[s]["status"], "ok", res[s])
        self.assertIn("replayed: anthropic", res["tools"]["detail"])
        # the run stage builds its own Bubs from config: the bare mock plans offline, so Bubs' fallback planned it
        self.assertEqual(res["run"]["status"], "warn")
        self.assertIn("planned by Bubs' fallback", res["run"]["detail"])
        self.assertNotIn("web", res)
        cost = self.ledger.summary("live-mock")["cost"]
        self.assertGreater(cost["actual_usd"], 0)

    def test_no_tool_call_is_a_warning(self):
        res = {r["stage"]: r for r in self.check(lambda req: "I think it is 42").all()}
        self.assertEqual(res["tools"]["status"], "warn")
        self.assertEqual(res["reply"]["status"], "fail")
        self.assertIn("expected 'ready'", res["reply"]["detail"])

    def test_wrong_final_answer_fails(self):
        def r(req):
            out = good(req)
            if req.tools and req.messages[-1]["role"] == "tool":
                out.text = "41"
            return out
        res = {x["stage"]: x for x in self.check(r).all()}
        self.assertEqual(res["tools"]["status"], "fail")

    def test_a_bad_key_stops_the_rest(self):
        c = self.check(good)
        c.p.health = lambda: {"ok": False, "detail": "HTTP 401", "models": [], "kind": "auth"}
        res = c.all()
        self.assertEqual(res[0]["status"], "fail")
        self.assertTrue(all(r["status"] == "skipped" for r in res[1:]))
        self.assertNotIn("web", [r["stage"] for r in res])
        self.assertIn("Cost: nothing was spent.", livecheck.report([c], None, self.ledger))
        self.assertEqual(len(self.check(good).p.calls), 0)

    def test_provider_errors_are_reported_per_stage(self):
        def boom(req):
            raise ProviderError(f"rate limited for key {FAKE_KEY}", "rate_limit", status=429)
        res = {r["stage"]: r for r in self.check(boom).all()}
        self.assertEqual(res["reply"]["status"], "fail")
        self.assertIn("rate_limit (HTTP 429)", res["reply"]["detail"])

    def test_web_is_opt_in_and_skipped_without_support(self):
        res = {r["stage"]: r for r in self.check(good, web=True).all()}
        self.assertEqual(res["web"]["status"], "skipped")


class GeminiBadKeyTest(unittest.TestCase):
    """Found by live-check against the real Gemini API: a wrong key comes back as HTTP 400, not 401."""
    def test_400_api_key_not_valid_is_auth(self):
        import email.message
        import urllib.error
        from bubs_core.providers.base import _http_error
        body = b'{"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}}'
        e = urllib.error.HTTPError("https://x", 400, "Bad Request", email.message.Message(), io.BytesIO(body))
        self.assertEqual(_http_error("gemini", e).kind, "auth")
        e2 = urllib.error.HTTPError("https://x", 400, "Bad Request", email.message.Message(), io.BytesIO(b'{"error": "bad field"}'))
        self.assertEqual(_http_error("gemini", e2).kind, "bad_request")


class ReportTest(Base):
    def test_no_key_survives(self):
        def leak(req):
            raise ProviderError(f"invalid x-api-key {FAKE_KEY}", "auth", status=401)
        c = self.check(leak)
        c.all()
        weird = "plainkeyvalue123456"            # a key that doesn't look like one still gets masked
        text = livecheck.report([c], [], self.ledger, env={"ANTHROPIC_API_KEY": FAKE_KEY, "OPENAI_API_KEY": weird})
        c.results.append({"stage": "x", "status": "fail", "detail": f"echo {weird}", "seconds": 0})
        text2 = livecheck.report([c], [], self.ledger, env={"OPENAI_API_KEY": weird})
        self.assertNotIn(FAKE_KEY, text)
        self.assertNotIn(weird, text2)
        self.assertIn("[KEY]", text2)
        self.assertIn("failed.**", text)

    def test_counts_failures(self):
        c = self.check(good)
        c.all()
        self.assertIn("**0 failed.**", livecheck.report([c], None, self.ledger))
        self.assertIn("**1 failed.**", livecheck.report([c], [{"server": "x", "status": "fail", "detail": "no"}],
                                                        self.ledger))


class McpTest(unittest.TestCase):
    def test_lists_tools_and_reports_bad_entries(self):
        fake = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_mcp_server.py")
        out = {m["server"]: m for m in livecheck.mcp_check({
            "fake": {"command": [sys.executable, fake]},
            "broken": {"command": "not a list"}})}
        self.assertEqual(out["fake"]["status"], "ok", out["fake"])
        self.assertRegex(out["fake"]["detail"], r"^\d+ tools$")
        self.assertEqual(out["broken"]["status"], "fail")


class CliTest(unittest.TestCase):
    def run_cli(self, args, env, answer="n"):
        tmp = tempfile.mkdtemp(prefix="bubs-lccli-")
        try:
            out = io.StringIO()
            clean = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
            with mock.patch.dict(os.environ, {**clean, "BUBS_HOME": tmp, **env}, clear=True), \
                    mock.patch("bubs_core.keys.keyring_get", lambda *a: None, create=True), redirect_stdout(out):
                code = cli.main(["live-check", *args, "--out", os.path.join(tmp, "r.md")], ask=lambda _: answer)
            return code, out.getvalue()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_nothing_to_check(self):
        with mock.patch("bubs_core.livecheck.available", lambda env=None: []):
            code, out = self.run_cli([], {})
        self.assertEqual(code, 1)
        self.assertIn("No API key found", out)

    def test_hosted_services_need_a_model(self):
        code, out = self.run_cli(["--provider", "mistral"], {})
        self.assertEqual(code, 1)
        self.assertIn("--model mistral=<model>", out)

    def test_asks_before_spending(self):
        with mock.patch("bubs_core.livecheck.Check") as C:
            code, out = self.run_cli(["--provider", "anthropic"], {}, answer="n")
        self.assertEqual(code, 1)
        self.assertIn("claude-haiku-5-5", out)
        self.assertIn("Nothing was sent.", out)
        C.assert_not_called()


if __name__ == "__main__":
    unittest.main()
