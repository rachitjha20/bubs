"""Activity report helpers. Timestamps in our event log are ISO 8601 strings in UTC, e.g. "2026-12-25T23:10:00Z"."""
from datetime import date, datetime


def parse_utc(ts):
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")


def is_today(ts):
    """True if the UTC timestamp ts falls on today's date in UTC."""
    return parse_utc(ts).date() == date.today()


def label(ts):
    """'today' for events from today (UTC), else the date as YYYY-MM-DD."""
    return "today" if is_today(ts) else parse_utc(ts).date().isoformat()
