from datetime import datetime, timedelta, timezone
from report import is_today, label
S = lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%SZ")
def test_now(): assert is_today(S(datetime.now(timezone.utc)))
def test_start_of_utc_day():
    n = datetime.now(timezone.utc); assert is_today(S(n.replace(hour=0, minute=0, second=1)))
def test_end_of_utc_day():
    n = datetime.now(timezone.utc); assert is_today(S(n.replace(hour=23, minute=59, second=59)))
def test_yesterday_utc():
    n = datetime.now(timezone.utc); assert not is_today(S(n.replace(hour=12) - timedelta(days=1)))
def test_tomorrow_utc():
    n = datetime.now(timezone.utc); assert not is_today(S(n.replace(hour=12) + timedelta(days=1)))
def test_label(): assert label(S(datetime.now(timezone.utc))) == "today" and label("2020-01-31T12:00:00Z") == "2020-01-31"
