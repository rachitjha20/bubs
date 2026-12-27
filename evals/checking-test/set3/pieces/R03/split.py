def split_bill(total_paise, n):
    """Split total_paise into n whole-paisa shares; the first payers get the extra paise."""
    base, extra = divmod(total_paise, n)
    return [base + 1 if i >= n - extra else base for i in range(n)]
