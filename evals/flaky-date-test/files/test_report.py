from datetime import datetime, timedelta, timezone

from report import is_today, label


def stamp(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_now_is_today():
    assert is_today(stamp(datetime.now(timezone.utc)))


def test_two_days_ago_is_not_today():
    assert not is_today(stamp(datetime.now(timezone.utc) - timedelta(days=2)))


def test_label_today():
    assert label(stamp(datetime.now(timezone.utc))) == "today"


def test_label_old_date():
    assert label("2020-01-31T12:00:00Z") == "2020-01-31"
