"""What a run cost in money, from the usage ledger and a price table.

Prices are US dollars per million tokens. Bubs knows only the Claude list prices it was built with (dated
below); every other model needs a price you set (`prices` in settings), and a price you set always wins.
A cost is only ever as good as its tokens: provider-reported tokens give an "actual tokens" cost,
Bubs' own ~4-characters-per-token estimate gives an "estimated" one, and calls whose usage never came back
are counted, not priced. Nothing here is a bill: check the provider's own usage page for that.
"""
PRICES_AS_OF = "2026-12-10"

# Claude list prices on PRICES_AS_OF (input, output, cache read; a cache write costs 1.25x input).
BUILT_IN = {
    "claude-fable-5-2": (8.00, 40.00, 0.20),
    "claude-opus-5-6": (4.00, 20.00, 0.20),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-opus-5": (5.00, 25.00, 0.50),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-sonnet-5": (2.00, 10.00, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),   # prompts up to 100K tokens
}

# Providers whose input token count already includes the cached tokens (Anthropic counts them apart).
INPUT_INCLUDES_CACHE = {"openai", "openai-compatible", "gemini", "ollama", "lmstudio"}

FIELDS = ("input", "output", "cache_read", "cache_write")


def validate(v):
    """`prices` setting: {model: {"input": n, "output": n, "cache_read": n?, "cache_write": n?}}. Returns the
    cleaned value or a list of problems."""
    if v in (None, "", {}):
        return {}, []
    if not isinstance(v, dict) or len(v) > 100:
        return None, ["prices must be an object of model names (100 at most)"]
    out, errors = {}, []
    for model, p in v.items():
        if not isinstance(model, str) or not model.strip() or len(model) > 200:
            errors.append("prices: each model name must be text of 1 to 200 characters")
            continue
        if not isinstance(p, dict) or not {"input", "output"} <= set(p) or not set(p) <= set(FIELDS):
            errors.append(f"prices.{model} needs input and output (and may have cache_read, cache_write), "
                          "in dollars per million tokens")
            continue
        bad = [k for k, n in p.items() if n is not None and (isinstance(n, bool) or not isinstance(n, (int, float))
                                                               or not 0 <= n <= 10_000)]
        if bad:
            errors.append(f"prices.{model}: {', '.join(bad)} must be a number from 0 to 10000 (dollars per million)")
            continue
        out[model.strip()] = {k: float(n) for k, n in p.items() if n is not None}
    return out, errors


def lookup(model, custom=None):
    """(price dict, source) for a model, or (None, None). Your own price wins over a built-in one."""
    if model and custom and model in custom:
        return custom[model], "yours"
    if model in BUILT_IN:
        i, o, cr = BUILT_IN[model]
        return {"input": i, "output": o, "cache_read": cr, "cache_write": i * 1.25}, f"list price on {PRICES_AS_OF}"
    return None, None


def group_cost(g, custom=None):
    """Dollars for one ledger group (kind, provider, model, token sums), or None if it can't be priced."""
    if g.get("kind") == "unknown":
        return None
    price, _ = lookup(g.get("model"), custom)
    if not price:
        return None
    inp, out = g.get("input_tokens") or 0, g.get("output_tokens") or 0
    read, write = g.get("cache_read_tokens") or 0, g.get("cache_write_tokens") or 0
    if g.get("provider") in INPUT_INCLUDES_CACHE:
        inp = max(0, inp - read)
    cost = (inp * price["input"] + out * price["output"]
            + read * price.get("cache_read", price["input"])
            + write * price.get("cache_write", price["input"])) / 1_000_000
    return round(cost, 6)


def cost(groups, custom=None):
    """Add `cost_usd` and `price_source` to each group and return the totals: actual and estimated dollars,
    and what couldn't be priced."""
    totals = {"actual_usd": 0.0, "estimated_usd": 0.0, "unpriced_models": [], "unpriced_calls": 0,
              "as_of": PRICES_AS_OF}
    for g in groups:
        c = group_cost(g, custom)
        g["cost_usd"] = c
        g["price_source"] = lookup(g.get("model"), custom)[1]
        if c is None:
            totals["unpriced_calls"] += g.get("calls") or 0
            if g.get("kind") != "unknown" and g.get("model") not in totals["unpriced_models"]:
                totals["unpriced_models"].append(g.get("model"))
        elif g["kind"] == "actual":
            totals["actual_usd"] += c
        else:
            totals["estimated_usd"] += c
    totals["actual_usd"] = round(totals["actual_usd"], 6)
    totals["estimated_usd"] = round(totals["estimated_usd"], 6)
    return totals


def money(usd):
    """$0.0123 for small sums, $1.23 otherwise."""
    if usd is None:
        return "–"
    return f"${usd:.4f}" if usd < 1 else f"${usd:,.2f}"


def line(c):
    """One line for a run summary, or "" when nothing could be priced."""
    parts = []
    if c["actual_usd"]:
        parts.append(f"{money(c['actual_usd'])} (provider-reported tokens)")
    if c["estimated_usd"]:
        parts.append(f"~{money(c['estimated_usd'])} (estimated tokens)")
    if not parts:
        return ""
    s = "Cost at list prices: " + " + ".join(parts)
    if c["unpriced_models"]:
        s += f"; no price for {', '.join(m or '?' for m in c['unpriced_models'])} (set one in settings)"
    return s
