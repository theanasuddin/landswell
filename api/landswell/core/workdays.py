"""The days on which somebody's at work to answer."""

from datetime import date, timedelta

# Finland's holidays that don't move, and the day before Christmas.
HOLIDAYS = {(1, 1), (1, 6), (5, 1), (12, 6), (12, 24), (12, 25), (12, 26)}


def workday(day: date, step: int = 1) -> date:
    """This day if people work on it, or else the first one after. With a `step` of -1 it's the
    last one before."""
    while day.weekday() > 4 or (day.month, day.day) in HOLIDAYS:
        day += timedelta(days=step)
    return day
