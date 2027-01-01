"""The days of the demo's story, counted from today, so that it always ends today.

An employer who'd have called on a Saturday did so on Friday.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from landswell.core.workdays import workday

ZONE = ZoneInfo("Europe/Helsinki")
# Employers call on workdays between these. The rest of her search happens in the evening.
OFFICE_HOURS = range(9, 18)


def moment(today: date, days: int, at: time) -> datetime:
    """So many days ago."""
    day = today - timedelta(days=days)
    if at.hour in OFFICE_HOURS:
        day = workday(day, -1)
    return datetime.combine(day, at, ZONE)


def soon(today: date, days: int) -> date:
    """A workday in so many days or a little earlier. When there's none left, it's later."""
    day = today + timedelta(days=days)
    before = workday(day, -1)
    return before if before > today else workday(day)
