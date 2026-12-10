"""Tests for XNYS calendar session cutoffs (after-hours close / maintenance window)."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from app.core.calendar import get_latest_closed_session
from app.core.errors import ValidationError

# Session closes once after-hours trading ends (session_close + 4 hours):
# - Regular day (16:00 ET close) -> 20:00 ET (start of 20:00-21:00 ET maintenance break)
# - Early-close day (13:00 ET close) -> 17:00 ET
XNYS_CASES = [
    (
        "CAL-01_regular_intraday",
        "2026-11-23T11:00:00-05:00",
        "2026-11-23T16:00:00+00:00",
        date(2026, 11, 20),
    ),
    (
        "CAL-02A_after_hours_at_legacy_1615_cutoff",
        "2026-11-23T16:15:00-05:00",
        "2026-11-23T21:15:00+00:00",
        date(2026, 11, 20),
    ),
    (
        "CAL-02B_one_second_before_2000_et",
        "2026-11-23T19:59:59-05:00",
        "2026-11-24T00:59:59+00:00",
        date(2026, 11, 20),
    ),
    (
        "CAL-03_exact_2000_et_maintenance_start",
        "2026-11-23T20:00:00-05:00",
        "2026-11-24T01:00:00+00:00",
        date(2026, 11, 23),
    ),
    (
        "CAL-04_thanksgiving_holiday",
        "2026-11-26T18:00:00-05:00",
        "2026-11-26T23:00:00+00:00",
        date(2026, 11, 25),
    ),
    (
        "CAL-05A_early_close_after_hours_at_legacy_1315_cutoff",
        "2026-11-27T13:15:00-05:00",
        "2026-11-27T18:15:00+00:00",
        date(2026, 11, 25),
    ),
    (
        "CAL-05B_early_close_one_second_before_1700_et",
        "2026-11-27T16:59:59-05:00",
        "2026-11-27T21:59:59+00:00",
        date(2026, 11, 25),
    ),
    (
        "CAL-06_early_close_exact_1700_et",
        "2026-11-27T17:00:00-05:00",
        "2026-11-27T22:00:00+00:00",
        date(2026, 11, 27),
    ),
    (
        "CAL-07A_weekend_sunday_morning",
        "2026-11-29T10:00:00-05:00",
        "2026-11-29T15:00:00+00:00",
        date(2026, 11, 27),
    ),
    (
        "CAL-07B_weekend_sunday_overnight_open",
        "2026-11-29T21:30:00-05:00",
        "2026-11-30T02:30:00+00:00",
        date(2026, 11, 27),
    ),
    (
        "CAL-08A_summer_dst_after_hours_at_legacy_1615_cutoff",
        "2026-07-02T16:15:00-04:00",
        "2026-07-02T20:15:00+00:00",
        date(2026, 7, 1),
    ),
    (
        "CAL-08B_summer_dst_one_second_before_2000_edt",
        "2026-07-02T19:59:59-04:00",
        "2026-07-02T23:59:59+00:00",
        date(2026, 7, 1),
    ),
    (
        "CAL-08C_summer_dst_exact_2000_edt",
        "2026-07-02T20:00:00-04:00",
        "2026-07-03T00:00:00+00:00",
        date(2026, 7, 2),
    ),
    (
        "CAL-09_next_day_midnight_et_overnight_continuity",
        "2026-11-24T00:00:00-05:00",
        "2026-11-24T05:00:00+00:00",
        date(2026, 11, 23),
    ),
]

TAIPEI_MAINTENANCE_WINDOW_CASES = [
    # Winter (EST, UTC-5): 20:00-21:00 ET == 09:00-10:00 Asia/Taipei next day
    ("winter_before_0900_tpe", "2026-11-24T08:59:59+08:00", date(2026, 11, 20)),
    ("winter_at_0900_tpe", "2026-11-24T09:00:00+08:00", date(2026, 11, 23)),
    ("winter_in_window_0930_tpe", "2026-11-24T09:30:00+08:00", date(2026, 11, 23)),
    ("winter_end_window_1000_tpe", "2026-11-24T10:00:00+08:00", date(2026, 11, 23)),
    # Summer (EDT, UTC-4): 20:00-21:00 ET == 08:00-09:00 Asia/Taipei next day
    ("summer_before_0800_tpe", "2026-07-03T07:59:59+08:00", date(2026, 7, 1)),
    ("summer_at_0800_tpe", "2026-07-03T08:00:00+08:00", date(2026, 7, 2)),
    ("summer_in_window_0830_tpe", "2026-07-03T08:30:00+08:00", date(2026, 7, 2)),
    ("summer_end_window_0900_tpe", "2026-07-03T09:00:00+08:00", date(2026, 7, 2)),
]


@pytest.mark.parametrize("case_id,now_et,now_utc,expected", XNYS_CASES)
def test_xnys_calendar_cases(case_id: str, now_et: str, now_utc: str, expected: date) -> None:
    dt_et = datetime.fromisoformat(now_et)
    dt_utc = datetime.fromisoformat(now_utc)
    assert get_latest_closed_session(dt_et) == expected, f"{case_id} (ET) mismatch"
    assert get_latest_closed_session(dt_utc) == expected, f"{case_id} (UTC) mismatch"


@pytest.mark.parametrize("case_id,now_tpe,expected", TAIPEI_MAINTENANCE_WINDOW_CASES)
def test_taipei_maintenance_window_cutoffs(case_id: str, now_tpe: str, expected: date) -> None:
    dt_tpe = datetime.fromisoformat(now_tpe)
    assert get_latest_closed_session(dt_tpe) == expected, f"{case_id} (Asia/Taipei) mismatch"


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValidationError):
        get_latest_closed_session(datetime(2026, 11, 23, 20, 0))
