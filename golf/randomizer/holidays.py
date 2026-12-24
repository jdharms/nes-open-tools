"""
Holidays: the days a seed's dress takes a holiday's colors.

A seed generated on one of these dates draws Peach's dress from the holiday's colors
rather than from every curated color (`golf/randomizer/generate.py`). Only the day itself
counts, by its date: the site's UTC date for a seed generated there, and a daily's own
date for a daily. Every holiday color is one of `peach_dress.DRESS_COLORS`, so a holiday
dress needs nothing new from the manifest or the build.

Each holiday's colors are families, drawn as the everyday dress is with
`palettes.draw_family_color`: a family by its weight, then one of its colors. So the
Fourth of July's red, white and blue are a third each. New Year's Day has no holiday
dress, since no one color says it.

Some holidays move, and can share a day: Easter falls on Masters Sunday in some years
(2031, 2034, 2036). On a shared day each holiday is equally likely, then its family by
weight as on its own day.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from golf.core.palettes import ColorFamily

THURSDAY = 3  # date.weekday()
SUNDAY = 6


@dataclass(frozen=True)
class Holiday:
    name: str
    #: the families a dress is drawn from on the day
    dress: tuple[ColorFamily, ...]


RED = ColorFamily("red", (0x16,))
WHITE = ColorFamily("white", (0x30,))

VALENTINES_DAY = Holiday(
    "Valentine's Day", (ColorFamily("red and pink", (0x16, 0x24, 0x25, 0x35)),)
)
MAR10_DAY = Holiday("MAR10 Day", (RED,))
ST_PATRICKS_DAY = Holiday(
    "St. Patrick's Day",
    (ColorFamily("green", (0x0B, 0x19, 0x29, 0x2A, 0x2B, 0x39, 0x3B)),),
)
CANADA_DAY = Holiday("Canada Day", (RED, WHITE))
INDEPENDENCE_DAY = Holiday(
    "Independence Day",
    (RED, WHITE, ColorFamily("blue", (0x11,))),
)
HALLOWEEN = Holiday("Halloween", (ColorFamily("orange", (0x27,)),))
CHRISTMAS_EVE = Holiday("Christmas Eve", (RED,))
CHRISTMAS_DAY = Holiday("Christmas Day", (RED,))

EASTER = Holiday("Easter", (ColorFamily("pastel", (0x31, 0x33, 0x35, 0x38, 0x39)),))
MASTERS_SUNDAY = Holiday("Masters Sunday", (ColorFamily("green", (0x0B, 0x19)),))
THANKSGIVING = Holiday("Thanksgiving", (ColorFamily("brown", (0x07, 0x17)),))

#: the holidays on the same date every year, by (month, day)
FIXED_DATES: dict[tuple[int, int], Holiday] = {
    (2, 14): VALENTINES_DAY,
    (3, 10): MAR10_DAY,
    (3, 17): ST_PATRICKS_DAY,
    (7, 1): CANADA_DAY,
    (7, 4): INDEPENDENCE_DAY,
    (10, 31): HALLOWEEN,
    (12, 24): CHRISTMAS_EVE,
    (12, 25): CHRISTMAS_DAY,
}


def nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The `n`th `weekday` (`date.weekday()`) of the month."""
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7, weeks=n - 1)


def easter(year: int) -> date:
    """Western Easter Sunday, by the anonymous Gregorian algorithm (Meeus/Jones/Butcher)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    month, day = divmod(h + el - 7 * m + 114, 31)
    return date(year, month, day + 1)


def masters_sunday(year: int) -> date:
    """The second Sunday of April, the Masters' final round."""
    return nth_weekday(year, 4, SUNDAY, 2)


def thanksgiving(year: int) -> date:
    """The fourth Thursday of November, US Thanksgiving."""
    return nth_weekday(year, 11, THURSDAY, 4)


#: the holidays whose date moves, each with what gives it in a year
MOVABLE_DATES: tuple[tuple[Holiday, Callable[[int], date]], ...] = (
    (EASTER, easter),
    (MASTERS_SUNDAY, masters_sunday),
    (THANKSGIVING, thanksgiving),
)

HOLIDAYS: tuple[Holiday, ...] = (
    *FIXED_DATES.values(),
    *(holiday for holiday, _ in MOVABLE_DATES),
)


def holidays_on(day: date) -> tuple[Holiday, ...]:
    """The holidays `day` is: usually none or one, sometimes two."""
    movable = tuple(holiday for holiday, on in MOVABLE_DATES if on(day.year) == day)
    fixed = FIXED_DATES.get((day.month, day.day))
    return movable if fixed is None else (fixed, *movable)


def holiday_dress(day: date) -> tuple[ColorFamily, ...] | None:
    """The families a dress is drawn from on `day`, or None on a day no holiday is.

    On a day two holidays share, each holiday's family weights are scaled to sum to 1, so
    each is equally likely.
    """
    holidays = holidays_on(day)
    if not holidays:
        return None
    if len(holidays) == 1:
        return holidays[0].dress
    return tuple(
        family._replace(weight=family.weight / sum(f.weight for f in holiday.dress))
        for holiday in holidays
        for family in holiday.dress
    )
