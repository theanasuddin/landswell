"""The days on which somebody's at work to answer."""

from datetime import date, timedelta
from functools import cache

# Finland's holidays that don't move, and the day before Christmas.
HOLIDAYS = {(1, 1), (1, 6), (5, 1), (12, 6), (12, 24), (12, 25), (12, 26)}


def workday(day: date, step: int = 1) -> date:
    """This day if people work on it, or else the first one after. With a `step` of -1 it's the
    last one before."""
    while day.weekday() > 4 or (day.month, day.day) in HOLIDAYS or day in _moving(day.year):
        day += timedelta(days=step)
    return day


def easter(year: int) -> date:
    """Easter Sunday: the one after the first full moon of spring, by the church's tables. This
    is how Oudin wrote them down, and it holds from 1900 to 2199 and well beyond."""
    century = year // 100
    golden = year % 19
    age = (century - century // 4 - (century - (century - 17) // 25) // 3 + 19 * golden + 15) % 30
    age -= (age // 28) * (1 - (age // 28) * (29 // (age + 1)) * ((21 - golden) // 11))
    weekday = (year + year // 4 + age + 2 - century + century // 4) % 7
    days = age - weekday
    month = 3 + (days + 40) // 44
    return date(year, month, days + 28 - 31 * (month // 4))


@cache
def _moving(year: int) -> frozenset[date]:
    """Good Friday, Easter Monday, Ascension Day, and the Friday on which Finland leaves for
    Midsummer."""
    sunday = easter(year)
    from_19_june = (date(year, 6, 19 + day) for day in range(7))
    midsummer_eve = next(day for day in from_19_june if day.weekday() == 4)
    return frozenset({*(sunday + timedelta(days=after) for after in (-2, 1, 39)), midsummer_eve})
