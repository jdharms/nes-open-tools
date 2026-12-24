"""The holidays whose seeds take a holiday's dress colors."""

from datetime import date, timedelta

import pytest

from golf.core.palettes import family_colors
from golf.core.patches.peach_dress import DRESS_COLORS
from golf.randomizer.holidays import (
    CANADA_DAY,
    CHRISTMAS_DAY,
    CHRISTMAS_EVE,
    EASTER,
    HALLOWEEN,
    HOLIDAYS,
    INDEPENDENCE_DAY,
    MAR10_DAY,
    MASTERS_SUNDAY,
    ST_PATRICKS_DAY,
    THANKSGIVING,
    VALENTINES_DAY,
    easter,
    holiday_dress,
    holidays_on,
    masters_sunday,
    thanksgiving,
)


@pytest.mark.parametrize(
    ("day", "holiday"),
    [
        (date(2027, 2, 14), VALENTINES_DAY),
        (date(2027, 3, 10), MAR10_DAY),
        (date(2027, 3, 17), ST_PATRICKS_DAY),
        (date(2027, 3, 28), EASTER),
        (date(2027, 4, 11), MASTERS_SUNDAY),
        (date(2027, 7, 1), CANADA_DAY),
        (date(2027, 7, 4), INDEPENDENCE_DAY),
        (date(2026, 10, 31), HALLOWEEN),
        (date(2026, 11, 26), THANKSGIVING),
        (date(2026, 12, 24), CHRISTMAS_EVE),
        (date(2026, 12, 25), CHRISTMAS_DAY),
    ],
)
def test_each_holiday_is_its_day(day, holiday):
    assert holidays_on(day) == (holiday,)
    assert holiday_dress(day) == holiday.dress


@pytest.mark.parametrize(
    "day",
    [
        date(2027, 1, 1),
        date(2026, 12, 23),
        date(2026, 12, 26),
        date(2027, 2, 13),
        date(2027, 3, 18),
    ],
)
def test_the_days_around_a_holiday_are_not_it(day):
    assert holidays_on(day) == ()
    assert holiday_dress(day) is None


def test_only_one_day_a_year_is_each_holiday():
    year = [date(2027, 1, 1) + timedelta(days=n) for n in range(365)]
    found = [holiday for day in year for holiday in holidays_on(day)]
    assert sorted(h.name for h in found) == sorted(h.name for h in HOLIDAYS)


@pytest.mark.parametrize(
    "day",
    [
        date(2008, 3, 23),
        date(2011, 4, 24),
        date(2019, 4, 21),
        date(2024, 3, 31),
        date(2025, 4, 20),
        date(2026, 4, 5),
        date(2038, 4, 25),
        date(2285, 3, 22),
    ],
)
def test_easter_is_western_easter(day):
    assert easter(day.year) == day


@pytest.mark.parametrize(
    ("year", "day"),
    [(2023, 9), (2024, 14), (2025, 13), (2026, 12)],
)
def test_masters_sunday_is_the_second_sunday_of_april(year, day):
    assert masters_sunday(year) == date(year, 4, day)


@pytest.mark.parametrize(
    ("year", "day"),
    [(2025, 27), (2026, 26), (2027, 25), (2028, 23), (2029, 22), (2030, 28)],
)
def test_thanksgiving_is_the_fourth_thursday_of_november(year, day):
    assert thanksgiving(year) == date(year, 11, day)


def test_a_shared_day_draws_each_holiday_equally():
    day = date(2031, 4, 13)
    holidays = (EASTER, MASTERS_SUNDAY)
    assert holidays_on(day) == holidays
    dress = holiday_dress(day)
    assert dress is not None
    assert family_colors(dress) == family_colors(
        [family for holiday in holidays for family in holiday.dress]
    )
    at = 0
    for holiday in holidays:
        share = dress[at : at + len(holiday.dress)]
        assert sum(family.weight for family in share) == pytest.approx(1)
        at += len(holiday.dress)


@pytest.mark.parametrize("holiday", HOLIDAYS, ids=lambda holiday: holiday.name)
def test_every_holiday_color_is_a_curated_dress_color(holiday):
    colors = family_colors(holiday.dress)
    assert colors and set(colors) <= set(DRESS_COLORS)
    assert len(set(colors)) == len(colors)
