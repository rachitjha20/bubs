"""`bubs live-check`: a short, capped test against the real AI services you have keys for.

Everything else in the test suite talks to stand-in servers. This module makes a handful of tiny real calls
per provider, the ones most likely to break against a live API, and writes a report that is safe to send
back: no keys, no prompts from your own work, nothing from your config but the provider and model names.

Stages, per provider (each one call unless it says otherwise):
  models     list the models (free; checks the key and the address)
  reply      one short answer, with usage reported by the provider
  stream     the same, streamed
  tools      a tool round trip: the model calls add_numbers, gets 42 back and answers (2 calls)
  tools-stream  the same round trip, streamed (2 calls; this is how real runs call tools)
  run        a real Bubs run in a throwaway home: the Captain plans, one role answers (2-3 calls), with a
             dollar or token cap
  web        opt-in (--web): one answer that needs the provider's own web search (billed by the provider)
MCP (opt-in, --mcp): start each MCP server in your config.json and list its tools. No tool is called.
"""
import json
import os
import platform
import shutil
import tempfile
import time

from . import BubsError, __version__, keys, prices, security
from .memory import now
from .providers import ProviderError, Request, make

CLOUD = ("anthropic", "openai", "gemini", "mistral", "deepseek", "xai", "groq", "qwen", "openrouter", "together",
         "fireworks", "cerebras", "moonshot", "zai", "nvidia", "huggingface", "deepinfra")
# Cheap models to try when you don't name one. The OpenAI-compatible services have none: name it with --model.
CHEAP = {"anthropic": "claude-haiku-5-5", "openai": "gpt-6-luna", "gemini": "gemini-3.8-flash"}
STAGES = ("models", "reply", "stream", "tools", "tools-stream", "run", "web", "mixed")
REPLY_TOKENS = 600          # room for a thinking model's reasoning before its one-word answer
RUN_TOKEN_CAP = 40000       # the run stage's cap when the model has no price
RUN_COST_CAP = 0.10         # the run stage's cap, in dollars, when it has one

ADD = {"name": "add_numbers", "description": "Add two whole numbers and return the sum.",
       "parameters": {"type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
                      "required": ["a", "b"]}}
TOOL_ASK = ("Use the add_numbers tool to add 17 and 25. Do not do the sum yourself. After the tool answers, "
            "reply with the number only.")


def available(env=None):
    """Providers you have a key for (cloud) or that answer locally are not guessed: only cloud keys count."""
    return [p for p in CLOUD if keys.get(p, env)]


def default_model(provider, given=None):
    return given or os.environ.get(f"BUBS_LIVE_{provider.upper()}_MODEL") or CHEAP.get(provider)


class Check:
    def __init__(self, provider, model, ledger, web=False, timeout=90, maker=make):
        self.provider, self.model, self.ledger, self.web = provider, model, ledger, web
        self.timeout = timeout
        self.p = maker(provider, model=model)
        self.results = []

    # ---------------------------------------------------------------- helpers
    def _rec(self, res):
        if self.ledger is not None and res is not None:
            self.ledger.record(res, run_id="live-" + self.provider)

    def _req(self, messages, **kw):
        return Request(list(messages), max_tokens=kw.pop("max_tokens", REPLY_TOKENS), timeout=self.timeout, **kw)

    def _stream(self, req):
        chunks, final = [], None
        for item in self.p.stream(req):
            if isinstance(item, str):
                chunks.append(item)
            else:
                final = item
        return chunks, final

    @staticmethod
    def _usage(res):
        u = res.usage
        return {"kind": u.kind, "in": u.input_tokens, "out": u.output_tokens,
                "cache_read": u.cache_read_tokens, "ms": res.latency_ms}

    def stage(self, name, fn):
        t0 = time.monotonic()
        try:
            status, detail, extra = fn()
        except ProviderError as e:
            status, detail, extra = "fail", f"{e.kind}{f' (HTTP {e.status})' if e.status else ''}: {e}", {}
        except BubsError as e:
            status, detail, extra = "fail", str(e), {}
        except Exception as e:  # a bug in Bubs: report it rather than stop the other stages
            status, detail, extra = "fail", f"Bubs error {type(e).__name__}: {e}", {}
        self.results.append({"stage": name, "status": status, "detail": detail,
                             "seconds": round(time.monotonic() - t0, 1), **extra})
        return status

    # ---------------------------------------------------------------- stages
    def models(self):
        h = self.p.health()
        if not h["ok"]:
            return "fail", f"{h.get('kind', '')} {h['detail']}".strip(), {}
        listed = self.model in h["models"] or any(m.endswith("/" + self.model) for m in h["models"])
        return ("ok" if listed else "warn",
                f"{h['detail']}; {self.model} {'is' if listed else 'is NOT'} in the list", {})

    def reply(self):
        res = self.p.generate(self._req([{"role": "user", "content": "Reply with the single word: ready"}]))
        self._rec(res)
        ok = "ready" in (res.text or "").lower()
        bad_usage = res.usage.kind != "actual"
        status = "ok" if ok and not bad_usage else ("warn" if ok else "fail")
        why = [] if ok else [f"expected 'ready', got {res.text[:80]!r}"]
        if bad_usage:
            why.append(f"usage is {res.usage.kind}, not reported by the provider")
        return status, "; ".join(why) or f"stop: {res.stop_reason}", {"usage": self._usage(res)}

    def stream(self):
        chunks, final = self._stream(self._req([{"role": "user", "content": "Count from 1 to 5, separated by spaces."}]))
        self._rec(final)
        text = "".join(chunks)
        if final is None:
            return "fail", "no final result", {}
        ok = "5" in text and final.text.strip() == text.strip()
        return ("ok" if ok else "fail",
                f"{len(chunks)} chunks" + ("" if ok else f"; text {text[:60]!r} vs final {final.text[:60]!r}"),
                {"usage": self._usage(final)})

    def _tool_loop(self, streamed):
        msgs = [{"role": "user", "content": TOOL_ASK}]
        run = (lambda r: self._stream(r)[1]) if streamed else self.p.generate
        first = run(self._req(msgs, tools=[ADD]))
        self._rec(first)
        if not first.tool_calls:
            return "warn", f"the model answered without calling the tool: {first.text[:80]!r}", {}
        call = first.tool_calls[0]
        args = call.get("arguments") or {}
        if call.get("name") != "add_numbers" or {args.get("a"), args.get("b")} != {17, 25}:
            return "fail", f"odd tool call {security.redact(json.dumps(call))[:120]}", {}
        turn = {"role": "assistant", "content": first.text, "tool_calls": first.tool_calls}
        if first.provider_data:
            turn["provider_data"] = first.provider_data
        msgs += [turn, {"role": "tool", "tool_call_id": call["id"], "name": "add_numbers", "content": "42"}]
        second = run(self._req(msgs, tools=[ADD]))
        self._rec(second)
        ok = "42" in (second.text or "")
        kept = sorted((first.provider_data or {}).keys())
        return ("ok" if ok else "fail",
                ("replayed: " + ", ".join(kept) if kept else "nothing extra to replay")
                + ("" if ok else f"; final answer {second.text[:80]!r}"),
                {"usage": self._usage(second)})

    def tools(self):
        return self._tool_loop(False)

    def tools_stream(self):
        return self._tool_loop(True)

    def web_search(self):
        if not (getattr(self.p, "capabilities", {}) or {}).get("web_search"):
            return "skipped", "this provider has no web search in Bubs", {}
        res = self.p.generate(self._req([{"role": "user", "content": "Search the web: what is the latest stable "
                                          "Python version? One line, with the source."}], web_search=True,
                                        max_tokens=1200))
        self._rec(res)
        found = (res.provider_data or {}).get("grounding") or {}
        n = len(found.get("sources") or [])
        return ("ok" if n else "warn", f"{n} sources cited" + ("" if n else "; no grounding came back"),
                {"usage": self._usage(res)})

    def run(self):
        from . import config as cfgmod
        from .app import Bubs
        home = tempfile.mkdtemp(prefix="bubs-live-")
        try:
            mine = (self.ledger.prices if self.ledger is not None else None) or {}
            priced = prices.lookup(self.model, mine)[0] is not None
            cfg = dict(cfgmod.DEFAULTS, provider=self.provider, model=self.model, workspace=os.path.join(home, "ws"),
                       revise=False, max_tokens=1500, prices=mine, mcp_servers={},
                       run_cost_limit=RUN_COST_CAP if priced else 0, run_token_limit=0 if priced else RUN_TOKEN_CAP)
            b = Bubs(cfg=cfg, db_path=os.path.join(home, "bubs.db"))
            try:
                plan = b.orch.plan("Write a two-line tagline for a neighbourhood bakery that bakes sourdough.",
                                   size="solo")
                r = b.orch.run(plan)
                s = b.ledger.summary(r["id"])
                for g in s["groups"]:           # fold the run's calls into this check's totals
                    if self.ledger is not None:
                        self.ledger.db.x("INSERT INTO usage(run_id, provider, model, kind, input_tokens, output_tokens,"
                                         " cache_read_tokens, cache_write_tokens, at) VALUES (?,?,?,?,?,?,?,?,?)",
                                         ("live-" + self.provider, g["provider"], g["model"], g["kind"],
                                          g["input_tokens"], g["output_tokens"], g["cache_read_tokens"],
                                          g["cache_write_tokens"], now()))
            finally:
                b.close()
            can_plan = (getattr(b.provider, "capabilities", {}) or {}).get("plans") is not False
            planned_by = ("Bubs' fallback" if "Planned by Bubs" in (plan.get("note") or "") or not can_plan
                          else "the Captain")
            notes = [f"planned by {planned_by}", f"status {r['status']}",
                     f"{s['totals']['actual']['calls']} calls with provider usage"]
            if plan.get("note"):
                notes.append(security.redact(plan["note"])[:160])
            bad = [f"{i}: {t['status']} ({security.redact(t.get('reason') or '')[:100]})"
                   for i, t in r["tasks"].items() if t["status"] not in ("done", "verified")]
            notes += bad
            status = "ok" if r["status"] == "ok" and planned_by == "the Captain" else ("warn" if r["status"] == "ok" else "fail")
            return status, "; ".join(notes), {"cap": f"${RUN_COST_CAP}" if priced else f"{RUN_TOKEN_CAP} tokens"}
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def mixed(self, other, other_model):
        """One small run on two providers (app 2.0.0b47): the writer on this check's provider, the Judge on
        `other` through role_ai, capped like the run stage. Passes when each task's calls went to its own
        provider and both tasks finished."""
        from . import config as cfgmod
        from .app import Bubs
        home = tempfile.mkdtemp(prefix="bubs-live-mixed-")
        try:
            mine = (self.ledger.prices if self.ledger is not None else None) or {}
            priced = all(prices.lookup(m, mine)[0] is not None for m in (self.model, other_model))
            cfg = dict(cfgmod.DEFAULTS, provider=self.provider, model=self.model, workspace=os.path.join(home, "ws"),
                       revise=False, max_tokens=1500, prices=mine, mcp_servers={}, split_ai=True,
                       role_ai={"critic": {"provider": other, "model": other_model}},
                       run_cost_limit=RUN_COST_CAP if priced else 0, run_token_limit=0 if priced else RUN_TOKEN_CAP)
            b = Bubs(cfg=cfg, db_path=os.path.join(home, "bubs.db"))
            try:
                r = b.orch.run({"goal": "A two-line tagline for a neighbourhood bakery that bakes sourdough.", "tasks": [
                    {"id": "write", "role": "content-writer", "task": "Write a two-line tagline for a neighbourhood bakery that bakes sourdough."},
                    {"id": "check", "role": "critic", "task": "Check the tagline: two lines, about sourdough, no made-up facts.",
                     "deps": ["write"]}]})
                rows = b.db.q("SELECT task_id, provider, model, kind, input_tokens, output_tokens, cache_read_tokens,"
                              " cache_write_tokens FROM usage WHERE run_id=?", (r["id"],))
                s = b.ledger.summary(r["id"])
                for g in s["groups"]:
                    if self.ledger is not None:
                        self.ledger.db.x("INSERT INTO usage(run_id, provider, model, kind, input_tokens, output_tokens,"
                                         " cache_read_tokens, cache_write_tokens, at) VALUES (?,?,?,?,?,?,?,?,?)",
                                         ("live-" + self.provider, g["provider"], g["model"], g["kind"],
                                          g["input_tokens"], g["output_tokens"], g["cache_read_tokens"],
                                          g["cache_write_tokens"], now()))
            finally:
                b.close()
            went = {}
            for row in rows:
                if row["task_id"]:
                    went.setdefault(row["task_id"], set()).add(f"{row['provider']} · {row['model']}")
            want = {"write": f"{self.provider} · {self.model}", "check": f"{other} · {other_model}"}
            right = all(went.get(t) == {w} for t, w in want.items())
            tasks = r.get("tasks") or {}
            ran = all((tasks.get(t) or {}).get("status") in ("done", "verified") for t in want)
            verdict = (tasks.get("check") or {}).get("verdict")
            notes = [f"status {r['status']}"] + [f"{t} on {', '.join(sorted(went.get(t) or {'nothing'}))}" for t in want]
            # The Judge's verdict is the model's opinion of the tagline, not a sign of the two-provider set-up
            # working (31 Dec live test: a FIX made the run "partial" and the check said fail). Said, not judged.
            notes.append(f"Judge's verdict {verdict or 'none given'}")
            notes += [f"{i}: {t['status']} ({security.redact(t.get('reason') or '')[:100]})"
                      for i, t in tasks.items() if t["status"] not in ("done", "verified")]
            spent = {}
            for g in s["groups"]:
                if g.get("cost_usd") is not None:
                    spent[g["provider"]] = spent.get(g["provider"], 0.0) + g["cost_usd"]
                else:
                    spent.setdefault(g["provider"], None)
            notes += [f"{p} ${c:.4f}" if c is not None else f"{p} not priced" for p, c in sorted(spent.items())]
            status = "ok" if r["status"] in ("ok", "partial") and right and ran else "fail"
            return status, "; ".join(notes), {"cap": f"${RUN_COST_CAP}" if priced else f"{RUN_TOKEN_CAP} tokens"}
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def all(self, stop_on_auth=True):
        if self.stage("models", self.models) == "fail" and stop_on_auth:
            for s in [x for x in STAGES[1:] if x != "mixed" and (x != "web" or self.web)]:
                self.results.append({"stage": s, "status": "skipped", "detail": "models failed: check the key first",
                                     "seconds": 0})
            return self.results
        self.stage("reply", self.reply)
        self.stage("stream", self.stream)
        self.stage("tools", self.tools)
        self.stage("tools-stream", self.tools_stream)
        self.stage("run", self.run)
        if self.web:
            self.stage("web", self.web_search)
        return self.results


def mcp_check(servers):
    """Start each MCP server from config.json and list its tools; no tool is called."""
    from . import mcp
    out = []
    specs, bad = mcp.parse_config(servers or {})
    out += [{"server": n, "status": "fail", "detail": f"config: {e}"} for n, e in bad.items()]
    for name, spec in specs.items():
        t0 = time.monotonic()
        client = None
        try:
            client = mcp.Client(spec)
            tools = client.list_tools()
            out.append({"server": name, "status": "ok", "detail": f"{len(tools)} tools",
                        "seconds": round(time.monotonic() - t0, 1)})
        except Exception as e:
            out.append({"server": name, "status": "fail", "detail": f"{type(e).__name__}: {e}",
                        "seconds": round(time.monotonic() - t0, 1)})
        finally:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
    return out


def scrub(text, env=None):
    """Mask anything secret-looking, and every key value Bubs could read, wherever it appears."""
    env = os.environ if env is None else env
    text = security.redact(text)
    for p in keys.ENV_NAMES:
        k = keys.get(p, env)
        if k and len(k) >= 6:
            text = text.replace(k, "[KEY]")
    return text


def report(checks, mcp_results, ledger, env=None):
    """The Markdown report: safe to paste back (scrubbed of keys; no prompts from your work)."""
    lines = [f"# Bubs live check ({__version__})", "",
             f"{time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} · Python {platform.python_version()} · "
             f"{platform.system()}", ""]
    for c in checks:
        lines += [f"## {c.provider} · {c.model}", "", "| Stage | Result | Seconds | Tokens | Detail |", "|---|---|---|---|---|"]
        for r in c.results:
            u = r.get("usage") or {}
            tok = f"{u.get('in')} in / {u.get('out')} out ({u.get('kind')})" if u else ""
            mark = {"ok": "✓ ok", "warn": "⚠ warn", "fail": "✗ fail", "skipped": "– skipped"}[r["status"]]
            detail = (r["detail"] or "").replace("|", "/").replace("\n", " ")
            lines.append(f"| {r['stage']} | {mark} | {r['seconds']} | {tok} | {detail} |")
        if ledger is not None:
            s = ledger.summary("live-" + c.provider)
            calls = sum(s["totals"][k]["calls"] for k in ("actual", "estimated", "unknown"))
            lines += ["", prices.line(s["cost"]) or ("Cost: nothing was spent." if not calls
                                                     else "Cost: no price for this model (tokens only).")]
        lines.append("")
    if mcp_results is not None:
        lines += ["## MCP servers", "", "| Server | Result | Detail |", "|---|---|---|"]
        lines += [f"| {m['server']} | {m['status']} | {m['detail'].replace('|', '/')} |" for m in mcp_results] or ["| (none in config.json) | | |"]
        lines.append("")
    fails = sum(r["status"] == "fail" for c in checks for r in c.results) + sum(
        m["status"] == "fail" for m in (mcp_results or []))
    lines.append(f"**{fails} failed.** Send this file back as it is: it has no keys in it.")
    return scrub("\n".join(lines), env)
