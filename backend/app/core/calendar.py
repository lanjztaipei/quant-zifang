"""XNYS trading calendar helpers (pure function with injected `now`)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import cast
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import pandas as pd

from app.core.errors import ValidationError

ET_TZ = ZoneInfo("America/New_York")
# After-hours trading runs 4 hours past the XNYS core close:
# - Regular session (16:00 ET close) -> 20:00 ET (start of the 20:00-21:00 ET maintenance break)
# - Early-close session (13:00 ET close) -> 17:00 ET
AFTER_HOURS_DURATION = timedelta(hours=4)


@lru_cache(maxsize=4)
def _get_xnys_calendar(end_year: int | None = None) -> xcals.ExchangeCalendar:
    if end_year is None:
        return xcals.get_calendar("XNYS")
    return xcals.get_calendar("XNYS", end=f"{end_year}-12-31")


def get_latest_closed_session(now: datetime) -> date:
    """Return the latest fully closed XNYS trading session date for `now`.

    A trading session counts as closed once after-hours trading ends
    (`now >= session_close + 4 hours`):
    - Regular days (16:00 ET close): 20:00 ET, aligning daily settlement and
      order planning with the 20:00-21:00 ET market-wide maintenance break
      (09:00-10:00 Asia/Taipei in winter, 08:00-09:00 in summer).
    - Early-close days (such as the day after Thanksgiving at 13:00 ET): 17:00 ET.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValidationError("now 必須包含時區資訊")

    now_et = now.astimezone(ET_TZ)
    today_et = now_et.date()

    calendar = _get_xnys_calendar()
    if today_et > calendar.last_session.date():
        calendar = _get_xnys_calendar(today_et.year + 1)

    today_timestamp = pd.Timestamp(today_et)
    if calendar.is_session(today_timestamp):
        close_utc = calendar.session_close(today_timestamp).to_pydatetime()
        if now >= close_utc + AFTER_HOURS_DURATION:
            return today_et
        return cast(date, calendar.previous_session(today_timestamp).date())

    return cast(date, calendar.date_to_session(today_timestamp, direction="previous").date())
