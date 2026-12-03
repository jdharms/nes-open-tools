"""
A synthetic competitive field for the ratings health checks (golf/ratings/health.py):
players of known skill playing a daily for some weeks, a theme for each weekday, their
gross drawn from the hole model's course-level form, and what the site would store
computed from it. No production data.

    gross = course rating + true slope * skill + luck

A day's stored slope is what its seed was rated with; `slope_error` sets a theme's true
slope to a multiple of it, as the par 3 Fridays' were before the slope correction
(ADR 0037). `index_offset` holds one player's index that many strokes below what their
rounds give, as an index pulled low would be. `rating_offset` makes a theme's courses
play that many strokes harder than their stored course rating, and `allowance` is the
share of the course handicap a player receives. `blowups` is the strokes the net
double bogey cap takes off a round per index point over scratch, on average: the raw
gross carries them, the adjusted gross and the differential do not.
"""

from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from itertools import combinations

import numpy as np

from golf.ratings.health import Card, HoleScore, Match

THEMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
#: each theme's par and course rating over par and stored slope (the model's scale)
COURSES = {
    "Mon": (72, 2.0, 1.00),
    "Tue": (72, 3.0, 1.05),
    "Wed": (71, 2.5, 0.98),
    "Thu": (72, 4.0, 1.10),
    "Fri": (54, 1.0, 0.85),
    "Sat": (73, 3.5, 1.08),
    "Sun": (72, 2.0, 1.00),
}
START = date(2026, 10, 5)  # a Monday


@dataclass
class Field:
    days: int = 56
    players: int = 14
    #: each player's chance of playing a day
    turnout: float = 0.85
    #: a round's luck, strokes
    luck: float = 3.0
    #: theme to its true slope's multiple of the stored
    slope_error: dict[str, float] = field(default_factory=dict)
    #: player to strokes their index is held below their play
    index_offset: dict[str, float] = field(default_factory=dict)
    #: theme to strokes its courses play over their stored rating
    rating_offset: dict[str, float] = field(default_factory=dict)
    allowance: float = 0.9
    blowups: float = 0.0
    seed: int = 1

    def skills(self) -> dict[str, float]:
        return {
            f"p{i}": float(s) for i, s in enumerate(np.linspace(-16, 14, self.players))
        }

    def build(self) -> tuple[list[Card], list[Match], dict[str, list[HoleScore]]]:
        rng = np.random.default_rng(self.seed)
        skills = self.skills()
        history: dict[str, list[float]] = {p: [] for p in skills}
        cards: list[Card] = []
        matches: list[Match] = []
        holes: dict[str, list[HoleScore]] = {}
        for k in range(self.days):
            day = (START + timedelta(days=k)).isoformat()
            theme = THEMES[k % 7]
            par, over, slope = COURSES[theme]
            cr = par + over + float(rng.normal(0, 0.5))
            true_slope = slope * self.slope_error.get(theme, 1.0)
            today: list[Card] = []
            nets: dict[str, int] = {}
            day_holes: list[HoleScore] = []
            for player, skill in skills.items():
                if rng.random() > self.turnout:
                    continue
                before = _index(history[player]) - self.index_offset.get(player, 0.0)
                true_cr = cr + self.rating_offset.get(theme, 0.0)
                adjusted = round(
                    true_cr + true_slope * skill + rng.normal(0, self.luck)
                )
                capped = int(rng.poisson(self.blowups * max(skill, 0.0)))
                gross = adjusted + capped
                diff = (adjusted - cr) / slope
                better = before - diff
                cut = 2.0 if better >= 10 else 1.0 if better >= 7 else 0.0
                history[player].append(diff)
                after = _index(history[player]) - self.index_offset.get(player, 0.0)
                handicap = round(self.allowance * (before * slope + cr - par))
                nets[player] = gross - handicap
                today.append(
                    Card(
                        day=day,
                        theme=theme,
                        player=player,
                        name=player.upper(),
                        gross=gross,
                        par=par,
                        course_rating=cr,
                        slope=slope,
                        index_used=before,
                        handicap=handicap,
                        adjusted_gross=adjusted,
                        differential=diff,
                        cut=cut,
                        index_before=before,
                        index_after=after,
                        low_mark=None,
                        points=36 + par - (gross - handicap),
                    )
                )
                day_holes.extend(_holes(player, gross, cr, slope, before, par))
            ranked = sorted(today, key=lambda c: -(c.points or 0))
            cards.extend(
                replace(
                    c,
                    position=1 + sum((o.points or 0) > (c.points or 0) for o in today),
                )
                for c in ranked
            )
            for a, b in combinations(sorted(nets), 2):
                halved = nets[a] == nets[b]
                winner = None if halved else a if nets[a] < nets[b] else b
                matches.append(Match(day, a, b, winner))
            holes[day] = day_holes
        return cards, matches, holes

    @property
    def last_day(self) -> str:
        return (START + timedelta(days=self.days - 1)).isoformat()


def _index(diffs: list[float], window: int = 8, best_of: int = 10) -> float:
    """The best `window` of the last `best_of`, blended with a starting index of 0 worth
    4 rounds fading over `window`."""
    if not diffs:
        return 0.0
    recent = sorted(diffs[-best_of:])[:window]
    weight = max(0.0, 4.0 * (1 - len(diffs) / window))
    return sum(recent) / (len(recent) + weight)


def _holes(
    player: str, gross: int, cr: float, slope: float, index: float, par: int
) -> list[HoleScore]:
    """18 holes summing to `gross`, rated to sum to the course rating with spreads
    averaging the slope."""
    pars = [3] * 18 if par == 54 else [4] * 18
    extra = par - sum(pars)
    for i in range(abs(extra)):
        pars[i] += 1 if extra > 0 else -1
    ratings = [p + (cr - par) / 18 for p in pars]
    base = [gross // 18] * 18
    for i in range(gross - sum(base)):
        base[i] += 1
    return [
        HoleScore(player, i + 1, pars[i], ratings[i], slope, base[i]) for i in range(18)
    ]
