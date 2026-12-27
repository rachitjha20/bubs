def _weekdays_before(ordinal):
    """Count Monday-Friday days with proleptic ordinal in [1, ordinal).

    date.toordinal() gives 1 for 0001-01-01, which is a Monday, so the
    offset (ordinal - 1) % 7 is the weekday (0 = Monday ... 6 = Sunday).
    """
    m = ordinal - 1  # number of days in [1, ordinal)
    return 5 * (m // 7) + min(m % 7, 5)


def business_days(start, end, holidays=()):
    """Number of working days from start (inclusive) to end (exclusive).

    Counts Monday-Friday dates d with start <= d < end, minus the holidays
    that are themselves weekdays inside that range. Each distinct holiday
    date is subtracted once, even if it is listed more than once. Holidays
    on weekends or outside the range are ignored.

    If end < start, returns -business_days(end, start, holidays). If end ==
    start, returns 0. Runs in time proportional to the number of holidays,
    not the length of the range.
    """
    if end < start:
        return -business_days(end, start, holidays)
    if end == start:
        return 0

    total = _weekdays_before(end.toordinal()) - _weekdays_before(start.toordinal())

    holiday_weekdays = {
        h for h in set(holidays)
        if h.weekday() < 5 and start <= h <= end
    }
    return total - len(holiday_weekdays)
