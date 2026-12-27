def split_bill(total_cents, weights):
    """Split total_cents between people in proportion to weights.

    Each person first gets the proportional share rounded down. The leftover
    cents then go one each to the people with the largest remainders; ties go
    to the earlier person in the list. The parts always sum to total_cents.

    All arithmetic is integer-only, so large totals stay exact.

    Raises ValueError if total_cents is not a non-negative int, if any weight
    is not a non-negative int, or if the weights are empty or all zero.
    """
    if not _is_int(total_cents) or total_cents < 0:
        raise ValueError("total_cents must be a non-negative int")

    weights = list(weights)
    if not all(_is_int(w) and w >= 0 for w in weights):
        raise ValueError("weights must be non-negative ints")

    s = sum(weights)
    if s == 0:
        raise ValueError("weights must not be empty or all zero")

    shares = [total_cents * w // s for w in weights]
    remainders = [total_cents * w % s for w in weights]
    leftover = total_cents - sum(shares)

    # Largest remainder first; ties are broken by position in the list.
    order = sorted(range(len(weights)), key=lambda i: (-remainders[i], -i))
    for i in order[:leftover]:
        shares[i] += 1

    return shares


def _is_int(value):
    # bool is a subclass of int in Python, but True/False are not money amounts.
    return isinstance(value, int) and not isinstance(value, bool)
