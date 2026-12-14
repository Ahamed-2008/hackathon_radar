"""M2: date-format parsers. Fake inline inputs only (format examples, no real events)."""
from __future__ import annotations

from datetime import date

from radar.normalize import (
    normalize_mode,
    parse_ctftime_utc,
    parse_devfolio_date,
    parse_devpost_range,
    parse_mlh_range,
    parse_unstop_iso,
)


def test_devfolio_ddmmyy():
    assert parse_devfolio_date("Starts 16/12/26") == date(2026, 12, 16)
    assert parse_devfolio_date("Opens 30/01/27") == date(2027, 1, 30)
    assert parse_devfolio_date("15/01/27") == date(2027, 1, 15)
    assert parse_devfolio_date("garbage") is None


def test_devpost_range_cross_month():
    s, e = parse_devpost_range("Nov 19 - Dec 14, 2026")
    assert s == date(2026, 11, 19) and e == date(2026, 12, 14)


def test_devpost_range_same_month():
    s, e = parse_devpost_range("Dec 02 - 14, 2026")
    assert s == date(2026, 12, 2) and e == date(2026, 12, 14)


def test_devpost_range_year_wrap():
    # start month later than end month -> start belongs to previous year
    s, e = parse_devpost_range("Dec 28 - Jan 03, 2027")
    assert s == date(2026, 12, 28) and e == date(2027, 1, 3)


def test_ctftime_utc_to_ist():
    # 19:00 UTC -> 00:30 IST next day (date shifts forward)
    start, finish = parse_ctftime_utc("2026-12-17T19:00:00+00:00", "2026-12-19T07:00:00+00:00")
    assert start.date() == date(2026, 12, 18)       # 00:30 IST on the 18th
    assert (start.hour, start.minute) == (0, 30)
    assert finish.date() == date(2026, 12, 19)      # 12:30 IST on the 19th


def test_mlh_yearless_season_jan():
    # season 2027: JAN -> 2027
    s, e = parse_mlh_range("JAN 15 - 16", 2027)
    assert s == date(2027, 1, 15) and e == date(2027, 1, 16)


def test_mlh_yearless_season_dec_boundary():
    # season 2027: DEC -> 2026 (Aug-Dec map to Y-1)
    s, e = parse_mlh_range("DEC 05 - 06", 2027)
    assert s == date(2026, 12, 5) and e == date(2026, 12, 6)


def test_mlh_cross_month_and_year_wrap():
    s, e = parse_mlh_range("DEC 31 - JAN 02", 2027)
    assert s == date(2026, 12, 31) and e == date(2027, 1, 2)


def test_unstop_iso_ist():
    dt = parse_unstop_iso("2027-02-06T18:36:00+05:30")
    assert dt.date() == date(2027, 2, 6) and dt.hour == 18


def test_mode_normalisation():
    assert normalize_mode("Offline") == "onsite"
    assert normalize_mode("In-Person") == "onsite"
    assert normalize_mode("Digital") == "online"
    assert normalize_mode("Online") == "online"
    assert normalize_mode("Hybrid") == "hybrid"
    assert normalize_mode(None) == "not stated"
    assert normalize_mode("whatever") == "not stated"
