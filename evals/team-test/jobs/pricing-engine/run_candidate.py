"""Run inside a throwaway folder: imports candidate.py from there and prints each case's result as JSON."""
import json
import sys

sys.path.insert(0, sys.argv[1])
sys.path.insert(0, sys.argv[2])
import cases  # noqa: E402

out = []
try:
    import candidate  # noqa: E402
    fn = candidate.price_order
except Exception as e:  # the code doesn't even load
    print(json.dumps({"load_error": repr(e)[:300]}))
    sys.exit(0)
for name, order in cases.CASES:
    try:
        out.append({"ok": fn(json.loads(json.dumps(order)))})
    except ValueError:
        out.append({"value_error": True})
    except Exception as e:
        out.append({"error": repr(e)[:200]})
print(json.dumps({"results": out}, default=str))
