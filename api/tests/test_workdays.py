"""Days on which an employer may answer."""

from datetime import date

import pytest

from landswell.core.workdays import easter, workday


@pytest.mark.parametrize(
    "sunday",
    [
        date(2024, 3, 31), date(2025, 4, 20), date(2026, 4, 5), date(2027, 3, 28),
        date(2028, 4, 16), date(2029, 4, 1), date(2030, 4, 21), date(2038, 4, 25),
        # The two years in which the tables make an exception, and the earliest one in sight.
        date(1954, 4, 18), date(1981, 4, 19), date(2008, 3, 23),
    ],
)  # fmt: skip
def test_easter_falls_where_the_calendars_have_it(sunday: date):
    assert easter(sunday.year) == sunday


@pytest.mark.parametrize(
    ("day", "next_one", "one_before"),
    [
        # An ordinary Wednesday, and a weekend.
        (date(2027, 2, 3), date(2027, 2, 3), date(2027, 2, 3)),
        (date(2027, 2, 6), date(2027, 2, 8), date(2027, 2, 5)),
        # Christmas 2026 ends on a Sunday.
        (date(2026, 12, 24), date(2026, 12, 28), date(2026, 12, 23)),
        # From Good Friday to Easter Monday.
        (date(2027, 3, 26), date(2027, 3, 30), date(2027, 3, 25)),
        (date(2027, 3, 29), date(2027, 3, 30), date(2027, 3, 25)),
        # Ascension Day is a Thursday, and many come back on the Friday.
        (date(2027, 5, 6), date(2027, 5, 7), date(2027, 5, 5)),
        # Midsummer Eve.
        (date(2027, 6, 25), date(2027, 6, 28), date(2027, 6, 24)),
        (date(2026, 6, 19), date(2026, 6, 22), date(2026, 6, 18)),
        # Independence Day, a Monday in 2027.
        (date(2027, 12, 6), date(2027, 12, 7), date(2027, 12, 3)),
    ],
)
def test_nobody_answers_on_a_holiday(day: date, next_one: date, one_before: date):
    assert workday(day) == next_one
    assert workday(day, -1) == one_before
