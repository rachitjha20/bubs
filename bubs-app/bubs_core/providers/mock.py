"""Offline provider for tests and demos. Reports NO usage, so the ledger shows it as 'estimated'."""
import re

from .base import Provider, Result, Usage


class _Recent(list):
    """A list that keeps only the latest 50 items."""
    LIMIT = 50

    def append(self, item):
        super().append(item)
        if len(self) > self.LIMIT:
            del self[0]


class Mock(Provider):
    name = "mock"
    needs_key = False
    capabilities = {"streaming": True, "tools": True, "prompt_cache": False, "usage": False, "web_search": False,
                    "plans": False}   # no model behind it: Bubs plans from the goal's words instead

    def __init__(self, responder=None, **kw):
        super().__init__(model=kw.pop("model", "mock-1"), **kw)
        self.responder = responder or self.default
        # A test that gives its own responder decides what a plan looks like, so it plans like a real model.
        self.capabilities = dict(self.capabilities, plans=responder is not None)
        # The latest requests, for tests. Bounded: the web app can run the demo model for days, and each
        # request holds a whole prompt (about 40 KB), so an unbounded list grew by ~0.5 MB a run.
        self.calls = _Recent()

    @staticmethod
    def default(req):
        """A readable stand-in answer, so the offline demo shows the shape of a run (not real work)."""
        last = req.messages[-1]["content"] if req.messages else ""
        role = re.search(r"ROLE: (\S+)", last)
        rid = role.group(1) if role else "reply"
        do = re.search(r"^DO: (.+)$", last, re.M)
        ask = (do.group(1) if do else "")[:160]
        if rid == "critic":
            return "VERDICT: PASS\nChecked against the goal (offline demo: nothing was really checked)."
        if rid == "captain":
            return ("## Answer\nOffline demo: with a real model, the Captain combines every role's work here.\n\n"
                    "## Next steps\n- Run `setup` and pick a provider (or a local model) to get real answers.")
        return (f"**{rid}** (offline demo)\n\n- Would work on: {ask or 'its part of the goal'}\n"
                "- Connect a model provider for real output.")

    def generate(self, req):
        req.model = req.model or self.model
        self.calls.append(req)
        out = self.responder(req)
        if isinstance(out, Result):
            res = out
        else:
            res = Result(out, Usage(), req.model, "end_turn")
        res.provider, res.model = self.name, res.model or req.model
        from .base import _fill_estimate
        return _fill_estimate(res, req)

    def stream(self, req):
        res = self.generate(req)
        for word in re.findall(r"\S+\s*", res.text):
            yield word
        yield res

    def health(self):
        return {"ok": True, "detail": "offline mock", "models": ["mock-1"]}
