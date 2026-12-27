import re
from decimal import Decimal

UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}

# One <number><unit> part: digits with an optional decimal part, then a unit letter.
_PART = re.compile(r"([0-9]+(?:\.[0-9]+)?)([dhms])", re.IGNORECASE)
_SPACES = re.compile(r"\s*")


def parse_duration(text):
    """Turn '1h30m', '1.5h' or '2d 4h' into seconds (int).

    Raises ValueError for blank text, unknown units, junk between or around
    parts, a unit without a number, a repeated unit, or a total that is not a
    whole number of seconds (e.g. '0.3s').
    """
    text = text.strip()
    if not text:
        raise ValueError("empty duration")

    total = Decimal(0)
    seen = set()
    pos = 0
    while True:
        match = _PART.match(text, pos)
        if match is None:
            raise ValueError(f"invalid duration: {text!r}")
        number, unit = match.group(1), match.group(2).lower()
        if unit in seen:
            raise ValueError(f"unit repeated in duration: {text!r}")
        seen.add(unit)
        total += Decimal(number) * UNITS[unit]
        pos = match.end()
        pos = _SPACES.match(text, pos).end()
        if pos == len(text):
            break

    if total != total.to_integral_value():
        raise ValueError(f"duration is not a whole number of seconds: {text!r}")
    return int(total)
