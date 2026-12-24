"""Usage ledger: one row per provider call, labelled actual (provider-reported), estimated or unknown.

No savings number is ever computed from estimates and shown as fact. Cache savings come only from the
provider's own cache fields.
"""
from . import prices as pricing
from .memory import now


class Ledger:
    def __init__(self, db, prices=None):
        self.db = db
        self.prices = prices or {}        # your own prices (dollars per million tokens); built-in ones fill in

    def record(self, result, run_id=None, task_id=None):
        """Record one call; returns the row id."""
        u = result.usage
        return self.db.x("INSERT INTO usage(run_id, task_id, provider, model, kind, input_tokens, output_tokens,"
                  " cache_read_tokens, cache_write_tokens, latency_ms, at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  (run_id, task_id, result.provider, result.model, u.kind, u.input_tokens, u.output_tokens,
                   u.cache_read_tokens if u.kind == "actual" else None,
                   u.cache_write_tokens if u.kind == "actual" else None, result.latency_ms, now()))

    def record_unknown(self, provider, model, run_id=None, task_id=None):
        self.db.x("INSERT INTO usage(run_id, task_id, provider, model, kind, at) VALUES (?,?,?,?, 'unknown', ?)",
                  (run_id, task_id, provider, model, now()))

    def summary(self, run_id=None):
        where, args = ("WHERE run_id = ?", (run_id,)) if run_id else ("", ())
        rows = self.db.q(
            "SELECT kind, provider, model, COUNT(*) AS calls, SUM(input_tokens) AS input_tokens,"
            " SUM(output_tokens) AS output_tokens, SUM(cache_read_tokens) AS cache_read_tokens,"
            f" SUM(cache_write_tokens) AS cache_write_tokens, AVG(latency_ms) AS avg_latency_ms FROM usage {where}"
            " GROUP BY kind, provider, model ORDER BY kind, provider, model", args)
        groups = [dict(r) for r in rows]
        totals = {}
        for kind in ("actual", "estimated", "unknown"):
            g = [r for r in groups if r["kind"] == kind]
            totals[kind] = {
                "calls": sum(r["calls"] for r in g),
                "input_tokens": sum(r["input_tokens"] or 0 for r in g) if kind != "unknown" else None,
                "output_tokens": sum(r["output_tokens"] or 0 for r in g) if kind != "unknown" else None,
            }
        cache_read = sum(r["cache_read_tokens"] or 0 for r in groups if r["kind"] == "actual")
        any_cache_field = any(r["cache_read_tokens"] is not None for r in groups if r["kind"] == "actual")
        money = pricing.cost(groups, self.prices)
        return {
            "groups": groups,
            "cost": money,
            "totals": totals,
            "cache": ({"read_tokens": cache_read, "source": "provider usage fields"} if any_cache_field
                      else {"read_tokens": None, "source": "no provider cache evidence"}),
            "note": "actual = reported by the provider; estimated = ~4 characters per token, computed by Bubs; "
                    "unknown = the call ended before usage was reported; cost = tokens x list prices (yours "
                    "where set), not a bill",
        }
