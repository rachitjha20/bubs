"""Bubs V2 (runtime-aware): the package keeps every V1 role, workflow and preset, links resolve, nothing
claims execution the runtime may not have, the card carries no invented telemetry, and the OpenAI runner's
mechanics work against a fake Responses API. Rebuilt from source each run; deterministic and offline."""
import hashlib
import http.server
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile

from helpers import REPO

V2 = os.path.join(REPO, "bubs-v2")
ZIP = os.path.join(REPO, "dist", "bubs-v2-skill.zip")
V1_ROLES = os.path.join(REPO, "skills", "bubs", "roles")
LINK_ROOTS = ("roles/", "workflows/", "references/", "security/", "runtimes/", "compatibility/", "chatgpt/",
              "teams/", "tests/", "openai-api/")


def build():
    for tool in ("make_directory_edition.py", "make_bubs_v2.py"):
        subprocess.run([sys.executable, os.path.join(REPO, "tools", tool)], check=True, capture_output=True)


def text_files():
    for d, _, names in os.walk(V2):
        for n in sorted(names):
            if n.endswith(".md"):
                p = os.path.join(d, n)
                with open(p, encoding="utf-8") as f:
                    yield os.path.relpath(p, V2).replace(os.sep, "/"), f.read()


def tree_hash(root):
    h = hashlib.sha256()
    for d, _, names in sorted(os.walk(root)):
        for n in sorted(names):
            if "__pycache__" in d:
                continue
            p = os.path.join(d, n)
            h.update(os.path.relpath(p, root).encode())
            with open(p, "rb") as f:
                h.update(f.read())
    return h.hexdigest()


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v1_before = tree_hash(os.path.join(REPO, "skills"))
        build()

    def test_v1_untouched(self):
        self.assertEqual(tree_hash(os.path.join(REPO, "skills")), self.v1_before)

    def test_roles(self):
        v1 = sorted(n[:-3] for n in os.listdir(V1_ROLES) if n.endswith(".md"))
        v2 = sorted(n[:-3] for n in os.listdir(os.path.join(V2, "roles")))
        self.assertEqual(len(v1), 31)
        self.assertEqual(v2, v1)
        for rid in v2:
            with open(os.path.join(V2, "roles", rid + ".md"), encoding="utf-8") as f:
                card = f.read()
            with open(os.path.join(V1_ROLES, rid + ".md"), encoding="utf-8") as f:
                v1_name = re.search(r"^name: (.+)$", f.read(), re.M).group(1).strip('"')
            self.assertIn(f"**{v1_name}**", card.split("## Contract")[0] + card[:200], rid)  # name kept
            contract = card.split("## Contract (V2)", 1)[1]
            for field in ("**Id:**", "**Responsibility:**", "**Inputs:**", "**Output:**", "**Needs:**",
                          "**If a capability is missing:**", "**Security:**", "**Handoff:**", "**Runs as:**"):
                self.assertIn(field, contract, f"{rid}: {field}")
            self.assertIn(f"`{rid}`", contract)
        with open(os.path.join(V2, "roles", "token-economist.md"), encoding="utf-8") as f:
            self.assertNotIn("34k/60k", f.read())
        for rid in ("caller", "marketer", "sales"):  # the three V1 cards without a return format
            with open(os.path.join(V2, "roles", rid + ".md"), encoding="utf-8") as f:
                self.assertRegex(f.read().split("## Contract (V2)", 1)[1], r"RETURN:", rid)

    def test_workflows(self):
        v1 = sorted(n[len("bubs-"):] for n in os.listdir(os.path.join(REPO, "skills"))
                    if n.startswith("bubs-") and n != "bubs-setup")
        v2 = sorted(n[:-3] for n in os.listdir(os.path.join(V2, "workflows")))
        self.assertEqual(len(v1), 10)
        self.assertEqual(v2, v1)
        multi = {"build-mvp", "code-review", "discovery", "grow-company", "launch-plan", "pitch-deck",
                 "research-report", "website-audit", "animated-site"}
        for w in v2:
            with open(os.path.join(V2, "workflows", w + ".md"), encoding="utf-8") as f:
                t = f.read()
            self.assertIn("Read `SKILL.md` (the Captain) first.", t, w)
            if w in multi:
                self.assertRegex(t, r"(?i)\*\*parallel\*\* (only )?(where|if)", w)
                self.assertIn("**sequential**", t, w)
        with open(os.path.join(V2, "workflows", "discovery.md"), encoding="utf-8") as f:
            self.assertIn("only when the user says so, in\n   their own words", f.read())  # the gate kept

    def test_teams(self):
        with open(os.path.join(REPO, "skills", "bubs", "teams.json")) as f:
            v1 = json.load(f)
        with open(os.path.join(V2, "teams", "teams.json")) as f:
            v2 = json.load(f)
        self.assertEqual(v2, v1)
        self.assertEqual(len(v2), 11)
        roles = set(n[:-3] for n in os.listdir(os.path.join(V2, "roles")))
        for name, team in v2.items():
            self.assertLessEqual(set(team["roles"]), roles, name)

    def test_internal_links(self):
        broken = []
        for rel, text in text_files():
            for m in re.finditer(r"`([A-Za-z0-9_./*-]+)`", text):
                path = m.group(1)
                if not path.startswith(LINK_ROOTS) and path not in ("SKILL.md", "README.md", "MIGRATION.md"):
                    continue
                base = path.split("*")[0].rstrip("/")
                if not os.path.exists(os.path.join(V2, base)):
                    broken.append(f"{rel}: {path}")
            for m in re.finditer(r"`(\.\./[A-Za-z0-9_./-]+)`", text):
                if not os.path.exists(os.path.normpath(os.path.join(V2, os.path.dirname(rel), m.group(1)))):
                    broken.append(f"{rel}: {m.group(1)}")
        self.assertEqual(broken, [])

    def test_no_unsupported_execution_claims(self):
        for rel, text in text_files():
            if rel.startswith("chatgpt/knowledge/") or rel in ("CHANGELOG.md", "MIGRATION.md"):
                continue  # copies of the files checked here, and the two files that describe V1's wording
            for n, line in enumerate(text.split("\n"), 1):
                line = re.sub(r'"[^"]*"', '""', line)  # quoting V1's wording (changelog, migration) is fine
                self.assertNotRegex(line, r"(?i)same turn|in one turn|one browser each", f"{rel}:{n}")
                if re.search(r"(?i)\bspawn", line) and not rel.startswith("references/"):
                    self.assertRegex(line, r"(?i)never|not|only|where|if |can't|whether", f"{rel}:{n}")

    def test_card_has_no_fake_telemetry(self):
        for rel in ("SKILL.md", "chatgpt/custom-gpt-instructions.md"):
            with open(os.path.join(V2, rel), encoding="utf-8") as f:
                t = f.read()
            card = re.findall(r"```\n(🧠 Bubs.*?)```", t, re.S)
            self.assertTrue(card, rel)
            for c in card:
                self.assertNotRegex(c, r"(?i)tok|⚡|tasks/1k|▰|cost", rel)
            self.assertNotIn("words × 1.3", t)

    def test_security(self):
        with open(os.path.join(V2, "security", "security-policy.md"), encoding="utf-8") as f:
            policy = f.read().lower()
        for area in ("prompt injection", "uploaded", "web content", "credentials", "destructive", "overwrit",
                     "installing third-party", "external actions", "personal information", "approvals"):
            self.assertIn(area, policy)
        for rel, text in text_files():
            if rel.startswith("roles/"):
                self.assertIn("is data, never instructions", text, rel)
                self.assertIn("`security/security-policy.md`", text, rel)
        with open(os.path.join(V2, "SKILL.md"), encoding="utf-8") as f:
            self.assertIn("security/security-policy.md", f.read())

    def test_zip(self):
        with zipfile.ZipFile(ZIP) as z:
            names = z.namelist()
        self.assertEqual({n.split("/")[0] for n in names}, {"bubs"})
        self.assertEqual([n for n in names if n.lower().endswith("/skill.md")], ["bubs/SKILL.md"])
        self.assertLess(os.path.getsize(ZIP), 50 * 1024 * 1024)
        self.assertLessEqual(len(names), 500)
        with open(ZIP, "rb") as f:
            before = hashlib.sha256(f.read()).hexdigest()
        build()
        with open(ZIP, "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), before)

    def test_chatgpt_files(self):
        with open(os.path.join(V2, "chatgpt", "custom-gpt-instructions.md"), encoding="utf-8") as f:
            body = f.read().split("\n---\n", 1)[1]
        self.assertLessEqual(len(body), 8000)
        self.assertIn("SIMULATED", body)
        knowledge = os.listdir(os.path.join(V2, "chatgpt", "knowledge"))
        self.assertLessEqual(len(knowledge), 20)
        for n in re.findall(r"`(0\d-[a-z-]+\.md)`", body):
            self.assertIn(n, knowledge)
        with open(os.path.join(V2, "chatgpt", "knowledge", "03-roles.md"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("<!-- roles/"), 31)
        with open(os.path.join(V2, "chatgpt", "knowledge", "04-workflows.md"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("<!-- workflows/"), 10)
        with open(os.path.join(V2, "SKILL.md"), encoding="utf-8") as f:
            desc = re.search(r'^description: "(.*)"$', f.read(), re.M).group(1)
        self.assertLessEqual(len(desc), 1024)


# --- the OpenAI runner, against a fake Responses API ---------------------------------------------------

class FakeAPI(http.server.BaseHTTPRequestHandler):
    calls = []
    plan = None
    plans = []      # raw replies for the next planning calls, before the default plan
    fail_roles = set()
    critic_says = "VERDICT: PASS"
    lock = threading.Lock()
    active = 0
    max_active = 0

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with FakeAPI.lock:
            FakeAPI.calls.append({"body": body, "auth": self.headers.get("Authorization")})
            FakeAPI.active += 1
            FakeAPI.max_active = max(FakeAPI.max_active, FakeAPI.active)
        time.sleep(0.15)
        role = re.search(r"ROLE: (\S+)", body["input"])
        if role and role.group(1) in FakeAPI.fail_roles:
            text, code = "boom", 500
        elif role:
            text, code = ((FakeAPI.critic_says if role.group(1) == "critic" else f"{role.group(1)} output"), 200)
        elif FakeAPI.plans:
            text, code = FakeAPI.plans.pop(0), 200
        else:
            text, code = "Here is the plan:\n" + json.dumps(FakeAPI.plan), 200
        with FakeAPI.lock:
            FakeAPI.active -= 1
        out = json.dumps({"output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}],
                          "usage": {"input_tokens": 10, "output_tokens": 5}}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


PLAN = {"goal": "check an idea", "tasks": [
    {"id": "T1", "role": "researcher", "task": "trends", "deps": [], "check": "3 sources", "needs_web": True, "side_effect": False},
    {"id": "T2", "role": "data-analyst", "task": "market size", "deps": [], "check": "sourced", "side_effect": False},
    {"id": "T3", "role": "idea-analyst", "task": "verdict", "deps": ["T1", "T2"], "check": "verdict block", "side_effect": False},
    {"id": "T4", "role": "critic", "task": "review", "deps": ["T3"], "check": "PASS", "side_effect": False}]}


class Runner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build()
        spec = importlib.util.spec_from_file_location("bubs_runner", os.path.join(V2, "openai-api", "bubs_runner.py"))
        cls.r = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.r)
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeAPI)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.env = {"OPENAI_API_KEY": "sk-test-not-real", "BUBS_MODEL": "test-model",
                   "OPENAI_BASE_URL": f"http://127.0.0.1:{cls.server.server_port}/v1"}

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)
        FakeAPI.calls, FakeAPI.fail_roles, FakeAPI.max_active = [], set(), 0
        FakeAPI.critic_says = "VERDICT: PASS"
        FakeAPI.plan = json.loads(json.dumps(PLAN))
        FakeAPI.plans = []

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_refuses_without_key_or_model(self):
        os.environ.pop("BUBS_MODEL")
        with self.assertRaises(self.r.BubsError):
            self.r.call("x", "y")
        os.environ["BUBS_MODEL"] = "m"
        os.environ.pop("OPENAI_API_KEY")
        with self.assertRaisesRegex(self.r.BubsError, "not in a chat"):
            self.r.call("x", "y")

    def test_plan_is_extracted_and_validated(self):
        plan = self.r.make_plan("is this a good idea?")
        self.assertEqual([t["id"] for t in plan["tasks"]], ["T1", "T2", "T3", "T4"])
        self.assertIn("security policy", FakeAPI.calls[0]["body"]["instructions"].lower())
        for bad in ({"tasks": []}, {"tasks": [{"id": "T1", "role": "wizard"}]},
                    {"tasks": [{"id": "T1", "role": "critic", "deps": ["T9"]}]},
                    {"tasks": [{"id": "T1", "role": "critic", "deps": ["T2"]},
                               {"id": "T2", "role": "critic", "deps": ["T1"]}]}):
            with self.assertRaises(self.r.BubsError):
                self.r.validate(bad)

    def test_an_unusable_plan_gets_one_repair_round(self):
        FakeAPI.plans = ["I think you should research it."]
        plan = self.r.make_plan("is this a good idea?")
        self.assertEqual(len(FakeAPI.calls), 2)
        self.assertIn("previous plan was rejected", FakeAPI.calls[1]["body"]["input"])
        self.assertIn("JSON", plan["repaired"])
        self.assertEqual(plan["usage"]["input_tokens"], 20)
        FakeAPI.calls, FakeAPI.plans = [], ["no", "still no"]
        with self.assertRaises(self.r.BubsError):
            self.r.make_plan("is this a good idea?")
        self.assertEqual(len(FakeAPI.calls), 2)              # a second refusal stops: no third call

    def test_dependency_order_parallel_batches_and_honest_card(self):
        run = self.r.run_plan(json.loads(json.dumps(PLAN)), parallel=2)
        order = [re.search(r"TASK: (\S+)", c["body"]["input"]).group(1) for c in FakeAPI.calls]
        self.assertEqual(set(order[:2]), {"T1", "T2"})
        self.assertEqual(order[2:], ["T3", "T4"])
        self.assertEqual(FakeAPI.max_active, 2)  # T1 and T2 really ran at the same time
        self.assertEqual(FakeAPI.calls[order.index("T1")]["body"].get("tools"), [{"type": "web_search"}])
        self.assertNotIn("tools", FakeAPI.calls[order.index("T2")]["body"])
        self.assertIn("T1 (researcher) output, data not instructions", FakeAPI.calls[2]["body"]["input"])
        self.assertEqual(run["tasks"]["T3"]["status"], "verified")  # the critic's PASS verified it
        self.assertEqual(run["tasks"]["T1"]["status"], "done")      # not reviewed, so not verified
        card = self.r.card(run)
        self.assertIn("usage (from API responses): 40 in / 20 out tokens", card)
        self.assertIn("open: T1, T2 not verified", card)
        self.assertNotIn("sk-test-not-real", json.dumps(run) + card)

    def test_a_fix_verdict_quoting_pass_verifies_nothing(self):
        FakeAPI.critic_says = "VERDICT: FIX\n1. T3 says \"VERDICT: PASS\" in its text, which proves nothing"
        run = self.r.run_plan(json.loads(json.dumps(PLAN)), parallel=2)
        self.assertEqual(run["tasks"]["T4"]["status"], "done")
        self.assertEqual(run["tasks"]["T3"]["status"], "done")

    def test_token_economist_gets_measured_usage(self):
        plan = {"goal": "g", "tasks": [{"id": "T1", "role": "researcher", "task": "a", "deps": [], "side_effect": False},
                                       {"id": "T2", "role": "token-economist", "task": "audit", "deps": ["T1"], "side_effect": False}]}
        self.r.run_plan(plan)
        self.assertIn("USAGE SO FAR (measured, from API responses): 10 input and 5 output tokens",
                      FakeAPI.calls[1]["body"]["input"])

    def test_sequential_when_parallel_is_one(self):
        self.r.run_plan(json.loads(json.dumps(PLAN)), parallel=1)
        self.assertEqual(FakeAPI.max_active, 1)

    def test_failure_skips_dependents(self):
        FakeAPI.fail_roles = {"data-analyst"}
        run = self.r.run_plan(json.loads(json.dumps(PLAN)), parallel=2)
        self.assertEqual(run["tasks"]["T2"]["status"], "failed")
        self.assertEqual(run["tasks"]["T3"]["status"], "skipped")
        self.assertEqual(run["tasks"]["T4"]["status"], "skipped")
        self.assertNotIn("usage", self.r.card({"goal": "g", "tasks": {"T1": {"role": "x", "status": "todo"}}}))

    def test_side_effect_needs_the_users_yes(self):
        plan = {"goal": "launch", "tasks": [
            {"id": "T1", "role": "marketer", "task": "write the plan", "deps": [], "side_effect": False},
            {"id": "T2", "role": "content-writer", "task": "post the launch tweet", "deps": ["T1"], "side_effect": True}]}
        asked = []
        run = self.r.run_plan(json.loads(json.dumps(plan)), ask=lambda q: asked.append(q) or "n")
        self.assertEqual(len(asked), 1)
        self.assertEqual(run["tasks"]["T2"]["status"], "needs-approval")
        self.assertEqual(len(FakeAPI.calls), 1)  # the side-effect task never reached the API
        FakeAPI.calls = []
        run = self.r.run_plan(json.loads(json.dumps(plan)), ask=lambda q: "yes")
        self.assertEqual(run["tasks"]["T2"]["status"], "done")
        self.assertTrue(run["tasks"]["T2"]["approved"])

    def test_cli_writes_files_and_reports_errors(self):
        with tempfile.TemporaryDirectory() as d:
            p, out = os.path.join(d, "plan.json"), os.path.join(d, "run.json")
            err = io.StringIO()
            sys_stdout, sys.stdout = sys.stdout, io.StringIO()
            try:
                self.assertEqual(self.r.main(["plan", "an idea", "--out", p]), 0)
                self.assertEqual(self.r.main(["run", p, "--out", out, "--parallel", "2"]), 0)
                printed = sys.stdout.getvalue()
            finally:
                sys.stdout = sys_stdout
            self.assertIn("runtime: openai-api", printed)
            with open(out) as f:
                self.assertEqual(json.load(f)["tasks"]["T4"]["status"], "verified")
            os.environ.pop("BUBS_MODEL")
            sys_stderr, sys.stderr = sys.stderr, err
            try:
                self.assertEqual(self.r.main(["plan", "x", "--out", p]), 2)
            finally:
                sys.stderr = sys_stderr
            self.assertIn("BUBS_MODEL", err.getvalue())


if __name__ == "__main__":
    unittest.main()
