"""The Captain's first plan was unreadable in every cafe run, and Bubs paid for a repair call each time. In the
b31 run (29 Dec 2026, Haiku 5.5) the first reply had no JSON in it at all. The planning call sends the whole
Bubs skill as the Captain's text, and the skill tells the Captain to write its plan as text (a capabilities
line, T1 lines, team cards) and to ask a question when one would change the plan; the JSON instruction came
after it and lost.

So (2.0.0b37) the planning rules say the skill's own layout doesn't apply to this reply, the request ends by
asking for the JSON object alone, and the reply's shape is enforced with the provider's structured output
setting (a JSON Schema whose role ids are an enum). A provider or model that refuses the setting gets the
request once more without it. Offline: a mock model, and each adapter's request body."""
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401
from bubs_core import planning
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import ProviderError, Request, Result, Usage, make
from bubs_core.usage import Ledger

GOAL = ("Build a cafe management system with QR menus, an admin panel, orders, WhatsApp messages, "
        "a payment gateway and offers, in the town's colours")
PLAN = ('{"goal": "Cafe system", "tasks": [{"id": "t1", "role": "developer", "task": "Build the core", "deps": [], '
        '"check": "it starts", "needs_web": false, "side_effect": false}, {"id": "t2", "role": "critic", '
        '"task": "Check t1", "deps": ["t1"], "check": "verdict", "needs_web": false, "side_effect": false}]}')
# What the b31 Captain did instead: the skill's own text plan, with no JSON at all.
TEXT_PLAN = ("Capabilities: tools=yes web=no\n\nT1 [developer|independent] Build the core -> app/  deps: -  "
             "CHECK: it starts\nT2 [critic|independent] Check T1  deps: T1  CHECK: verdict")


def is_plan(req):
    return "You are planning only" in (req.system or "")


def walk(schema):
    yield schema
    for v in (schema.get("properties") or {}).values():
        yield from walk(v)
    if isinstance(schema.get("items"), dict):
        yield from walk(schema["items"])


class TheSchema(unittest.TestCase):
    def test_role_ids_are_an_enum_and_every_object_is_closed(self):
        s = planning.plan_schema({"developer": {}, "critic": {}, "designer": {}})
        task = s["properties"]["tasks"]["items"]
        self.assertEqual(task["properties"]["role"]["enum"], ["critic", "designer", "developer"])
        self.assertEqual(set(task["required"]), set(task["properties"]))
        self.assertEqual(s["required"], ["goal", "tasks"])
        self.assertNotIn("tech", s["properties"])
        for obj in walk(s):
            if obj.get("type") == "object":
                self.assertIs(obj["additionalProperties"], False)
        # Only keywords every structured output service takes (no numeric or length limits).
        text = repr(s)
        for word in ("minimum", "maxLength", "minItems", "nullable", "pattern"):
            self.assertNotIn(word, text)

    def test_the_stack_is_part_of_the_plan_when_the_captain_picks_it(self):
        s = planning.plan_schema({"developer": {}}, tech=True)
        self.assertIn("tech", s["required"])
        self.assertEqual(s["properties"]["tech"]["required"], ["label", "parts"])

    def test_the_rules_say_the_skills_text_layout_does_not_apply(self):
        self.assertIn("does not apply to this reply", planning.PLAN_RULES)
        self.assertIn("don't ask anything", planning.PLAN_RULES)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-plan-shape-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder):
        return Orchestrator(Catalog(), make("mock", responder=responder), self.db, self.store, self.ledger)


class ThePlanningCall(Base):
    def test_it_asks_for_the_schema_and_ends_with_the_json_ask(self):
        seen = []

        def answer(req):
            if is_plan(req):
                seen.append(req)
            return Result(PLAN, Usage("actual", 100, 100), req.model, "end_turn")
        plan = self.orch(answer).plan(GOAL)
        self.assertEqual(len(seen), 1)                       # read the first time: no repair call
        self.assertNotIn("note", plan)
        req = seen[0]
        self.assertIsNotNone(req.json_schema)
        roles = req.json_schema["properties"]["tasks"]["items"]["properties"]["role"]["enum"]
        self.assertIn("developer", roles)
        self.assertIn("critic", roles)
        self.assertTrue(req.messages[0]["content"].endswith(planning.PLAN_LAST))
        self.assertNotIn("tech", req.json_schema["properties"])

    def test_with_you_choose_the_schema_asks_for_the_stack(self):
        seen = []

        def answer(req):
            if is_plan(req):
                seen.append(req)
                body = PLAN[:-1] + ', "tech": {"label": "Node.js + Express + SQLite", "parts": ["Node.js"]}}'
                return Result(body, Usage("actual", 100, 100), req.model, "end_turn")
            return Result("ok", Usage("actual", 1, 1), req.model, "end_turn")
        self.orch(answer).plan(GOAL, tech={"id": "auto", "label": "Bubs chooses", "parts": []})
        self.assertIn("tech", seen[0].json_schema["required"])

    def test_a_text_plan_is_still_repaired_once(self):
        calls = []

        def answer(req):
            if is_plan(req):
                calls.append(req)
                return Result(TEXT_PLAN if len(calls) == 1 else PLAN, Usage("actual", 100, 100), req.model, "end_turn")
            return Result("ok", Usage("actual", 1, 1), req.model, "end_turn")
        plan = self.orch(answer).plan(GOAL)
        self.assertEqual(len(calls), 2)
        self.assertIn("repaired once", plan["note"])
        self.assertTrue(plan["rejected_excerpt"].startswith("Capabilities:"))
        self.assertIsNotNone(calls[1].json_schema)


class AProviderThatRefusesTheSetting(Base):
    def test_gets_the_request_again_without_it(self):
        calls = []

        def answer(req):
            if is_plan(req):
                calls.append(req.json_schema)
                if req.json_schema:
                    raise ProviderError("anthropic: HTTP 400. Service said: output_config.format: structured "
                                        "outputs are not supported", "bad_request", 400)
                return Result(PLAN, Usage("actual", 100, 100), req.model, "end_turn")
            return Result("ok", Usage("actual", 1, 1), req.model, "end_turn")
        plan = self.orch(answer).plan(GOAL)
        self.assertEqual(len(calls), 2)
        self.assertIsNotNone(calls[0])
        self.assertIsNone(calls[1])
        self.assertEqual([t["id"] for t in plan["tasks"] if t["role"] != "designer"], ["t1", "t2"])
        self.assertIn("planned without it", plan["schema_note"])
        self.assertNotIn("note", plan)                     # not a repair: the Captain's plan was fine

    def test_schema_enforcement_failed_is_tried_again_without_it(self):
        calls = []

        def answer(req):
            if is_plan(req):
                calls.append(req.json_schema)
                if req.json_schema:
                    raise ProviderError("anthropic: the reply didn't match the tool schema (schema_enforcement_failed)",
                                        "server")
                return Result(PLAN, Usage("actual", 100, 100), req.model, "end_turn")
            return Result("ok", Usage("actual", 1, 1), req.model, "end_turn")
        plan = self.orch(answer).plan(GOAL)
        self.assertEqual(len(calls), 2)
        self.assertEqual([t["role"] for t in plan["tasks"]][:2], ["designer", "developer"])   # designer: 2.0.0b56

    def test_a_key_problem_is_not_retried(self):
        calls = []

        def answer(req):
            if is_plan(req):
                calls.append(1)
                raise ProviderError("anthropic: HTTP 401. invalid x-api-key", "auth", 401)
            return Result("ok", Usage("actual", 1, 1), req.model, "end_turn")
        with self.assertRaises(ProviderError):
            self.orch(answer).plan(GOAL)
        self.assertEqual(len(calls), 1)

    def test_a_rate_limit_falls_back_as_before(self):
        def answer(req):
            if is_plan(req):
                raise ProviderError("anthropic: HTTP 429", "rate_limit", 429)
            return Result("ok", Usage("actual", 1, 1), req.model, "end_turn")
        plan = self.orch(answer).plan(GOAL)
        self.assertIn("couldn't plan", plan["note"])
        self.assertNotIn("schema_note", plan)


class EachAdapterSendsIt(unittest.TestCase):
    SCHEMA = planning.plan_schema({"developer": {}, "critic": {}})

    def body(self, name, schema, **kw):
        from bubs_core.providers import REGISTRY
        p = REGISTRY[name](key="k", model="m", **kw)
        _, body = p.build(Request([{"role": "user", "content": "plan"}], system="rules", json_schema=schema))
        return body

    def test_anthropic(self):
        self.assertEqual(self.body("anthropic", self.SCHEMA)["output_config"],
                         {"format": {"type": "json_schema", "schema": self.SCHEMA}})
        self.assertNotIn("output_config", self.body("anthropic", None))

    def test_openai(self):
        fmt = self.body("openai", self.SCHEMA)["text"]["format"]
        self.assertEqual((fmt["type"], fmt["schema"]), ("json_schema", self.SCHEMA))
        self.assertNotIn("text", self.body("openai", None))

    def test_gemini(self):
        cfg = self.body("gemini", self.SCHEMA)["generationConfig"]
        self.assertEqual(cfg["responseMimeType"], "application/json")
        self.assertEqual(cfg["responseJsonSchema"], self.SCHEMA)
        self.assertNotIn("responseJsonSchema", self.body("gemini", None)["generationConfig"])

    def test_ollama(self):
        self.assertEqual(self.body("ollama", self.SCHEMA)["format"], self.SCHEMA)
        self.assertNotIn("format", self.body("ollama", None))

    def test_openai_compatible(self):
        rf = self.body("openai-compatible", self.SCHEMA, base_url="http://127.0.0.1:1/v1")["response_format"]
        self.assertEqual(rf["json_schema"]["schema"], self.SCHEMA)
        self.assertNotIn("response_format", self.body("openai-compatible", None, base_url="http://127.0.0.1:1/v1"))

    def test_a_task_request_carries_no_schema(self):
        self.assertIsNone(Request([]).json_schema)


if __name__ == "__main__":
    unittest.main()
