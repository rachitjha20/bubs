"""Offline provider for tests and demos. Reports NO usage, so the ledger shows it as 'estimated'."""
import re

from .base import Provider, Result, Usage


class Mock(Provider):
    name = "mock"
    needs_key = False
    capabilities = {"streaming": True, "tools": True, "prompt_cache": False, "usage": False, "web_search": False}

    def __init__(self, responder=None, **kw):
        super().__init__(model=kw.pop("model", "mock-1"), **kw)
        self.responder = responder or self.default
        self.calls = []

    @staticmethod
    def default(req):
        last = req.messages[-1]["content"] if req.messages else ""
        role = re.search(r"ROLE: (\S+)", last)
        if role and role.group(1) == "critic":
            return "VERDICT: PASS\nChecked against the goal (mock)."
        return f"[mock {role.group(1) if role else 'reply'}] done: {last[:60]}"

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
