import re


def normalize(phone):
    """Return the 10-digit Indian mobile number, or None."""
    digits = re.sub(r"[\s\-()+]", "", phone or "")
    if not digits.isdigit():
        return None
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits if len(digits) == 10 else None


def dedupe(contacts):
    """Keep the first contact for each normalized number; drop unusable numbers."""
    seen, out = set(), []
    for name, phone in contacts:
        key = normalize(phone)
        if key is None or key in seen:
            continue
        seen.add(key)
        out.append((name, phone))
    return out
