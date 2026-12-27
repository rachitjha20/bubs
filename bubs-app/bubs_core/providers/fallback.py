"""Fallback models: when the main provider fails or refuses a call, the same call goes to the next one.

Configured in config.json as ``fallbacks`` (a list of {"provider", "model", "base_url"?}, at most 3) and
``fallback_on`` (which failures move on; default: rate limits, server errors, timeouts, network errors and
refusals). A wrong key, a wrong model name or a bad request never moves on: those are mistakes to fix, and
sending the same request elsewhere would hide them.

The wrapper looks like the main provider to the rest of Bubs (name, model, capabilities, context window and
health are the main one's). A call that a fallback answered carries ``provider_data["fallback"]`` naming the
provider that failed and why, so the run's trace and live view can show it; the usage ledger records the
model that really answered. After a failure the main provider is skipped for ``cooldown`` seconds, so a run
during an outage doesn't wait for it on every call.
"""
import dataclasses
import threading
import time

from .base import ProviderError

KINDS = ("rate_limit", "server", "timeout", "network", "refusal")
NEVER = ("auth", "config", "bad_request")     # mistakes to fix, not outages
MAX_FALLBACKS = 3


class FallbackProvider:
    def __init__(self, primary, fallbacks, on=KINDS, cooldown=60, clock=time.monotonic):
        self.primary = primary
        self.fallbacks = list(fallbacks)[:MAX_FALLBACKS]
        self.on = tuple(k for k in on if k not in NEVER)
        self.cooldown, self._clock = cooldown, clock
        self._down_until = {}           # id(provider) -> clock time before which it is skipped
        self._lock = threading.Lock()

    # Everything not overridden here (plan_window, context_limit, parse_models, key, base...) is the main one's.
    def __getattr__(self, name):
        if name in ("primary", "fallbacks"):
            raise AttributeError(name)
        return getattr(self.primary, name)

    @property
    def name(self):
        return self.primary.name

    @property
    def model(self):
        return self.primary.model

    @model.setter
    def model(self, value):
        self.primary.model = value

    @property
    def capabilities(self):
        return self.primary.capabilities

    @property
    def needs_key(self):
        return self.primary.needs_key

    def __repr__(self):
        return f"<FallbackProvider {self.primary!r} then {', '.join(repr(f) for f in self.fallbacks)}>"

    def chain(self):
        return [self.primary, *self.fallbacks]

    def health(self):
        return self.primary.health()

    # ---- routing
    def _order(self):
        now = self._clock()
        with self._lock:
            up = [p for p in self.chain() if self._down_until.get(id(p), 0) <= now]
            down = [p for p in self.chain() if p not in up]
        return up + down          # a cooling-down provider is still tried last, never dropped

    def _mark(self, p, ok):
        with self._lock:
            if ok:
                self._down_until.pop(id(p), None)
            else:
                self._down_until[id(p)] = self._clock() + self.cooldown

    def _req_for(self, p, req):
        if p is self.primary:
            return req
        # A fallback answers with its own model, whatever the main model or the role's size asked for.
        return dataclasses.replace(req, model=p.model or "", messages=list(req.messages))

    def _moves_on(self, e):
        return e.kind in self.on

    def _note(self, res, failed, spent=()):
        if failed or spent:
            res.provider_data = dict(res.provider_data or {})
        if failed:
            res.provider_data["fallback"] = {"failed": failed, "answered_by": f"{res.provider}/{res.model}"}
        if spent:      # tokens the failed models used before this one answered (the orchestrator records them)
            res.provider_data["spent"] = list(spent)
        return res

    @staticmethod
    def _spent(spent, p, e):
        if getattr(e, "usage", None) is not None:
            spent.append({"provider": getattr(e, "provider", "") or p.name,
                          "model": getattr(e, "model", "") or p.model or "", "usage": e.usage})

    def generate(self, req):
        failed, last, spent = [], None, []
        for p in self._order():
            try:
                res = p.generate(self._req_for(p, req))
            except ProviderError as e:
                if not self._moves_on(e):
                    e.spent = spent
                    raise
                self._spent(spent, p, e)
                self._mark(p, False)
                failed.append({"provider": p.name, "model": p.model or "", "kind": e.kind, "error": str(e)[:300]})
                last = e
                continue
            self._mark(p, True)
            return self._note(res, failed, spent)
        raise _all_failed(last, failed, spent)

    def stream(self, req):
        """Stream from the first provider that starts answering. Once text has been sent, a failure is
        raised as it is (the orchestrator resets the live text and retries the task)."""
        failed, last, spent = [], None, []
        for p in self._order():
            sent = False
            r = self._req_for(p, req)
            try:
                if (p.capabilities or {}).get("streaming") and callable(getattr(p, "stream", None)):
                    gen = p.stream(r)
                    try:
                        for item in gen:
                            if isinstance(item, str):
                                if item:
                                    sent = True
                                yield item
                            else:
                                self._mark(p, True)
                                yield self._note(item, failed, spent)
                                return
                    finally:
                        gen.close()
                    raise ProviderError(f"{p.name}: the stream ended without a final result", "server")
                res = p.generate(r)
                self._mark(p, True)
                if res.text:
                    yield res.text
                yield self._note(res, failed, spent)
                return
            except NotImplementedError:
                if sent:
                    raise
                res = p.generate(r)
                self._mark(p, True)
                if res.text:
                    yield res.text
                yield self._note(res, failed, spent)
                return
            except ProviderError as e:
                if sent or not self._moves_on(e):
                    e.spent = spent
                    raise
                self._spent(spent, p, e)
                self._mark(p, False)
                failed.append({"provider": p.name, "model": p.model or "", "kind": e.kind, "error": str(e)[:300]})
                last = e
        raise _all_failed(last, failed, spent)


def _all_failed(last, failed, spent=()):
    names = ", ".join(f"{f['provider']} ({f['kind']})" for f in failed)
    err = ProviderError(f"every model failed: {names}. Last error: {last}", last.kind if last else "server")
    err.spent = list(spent)       # what each failed model used, so the run still counts it
    return err


def wrap(primary, cfg, make):
    """The main provider, wrapped with the configured fallbacks (or returned as it is when there are none).
    ``make(entry)`` builds a provider from one {"provider", "model", "base_url"} entry."""
    entries = cfg.get("fallbacks") or []
    if not entries:
        return primary
    return FallbackProvider(primary, [make(e) for e in entries[:MAX_FALLBACKS]],
                            on=cfg.get("fallback_on") or KINDS)


def validate(entries, on, known):
    """Check the fallbacks setting; returns an error string or None."""
    if not isinstance(entries, list):
        return "fallbacks must be a list of {provider, model}"
    if len(entries) > MAX_FALLBACKS:
        return f"at most {MAX_FALLBACKS} fallbacks"
    for e in entries:
        if not isinstance(e, dict) or set(e) - {"provider", "model", "base_url"}:
            return "each fallback is {provider, model} (and optionally base_url)"
        if e.get("provider") not in known:
            return f"unknown fallback provider {e.get('provider')!r}"
        for k in ("model", "base_url"):
            if e.get(k) is not None and not isinstance(e.get(k), str):
                return f"fallback {k} must be text"
    if on is not None and (not isinstance(on, list) or set(on) - set(KINDS)):
        return f"fallback_on takes only: {', '.join(KINDS)}"
    return None
