"""The ratings health pages (docs/competitive/ratings_health.md): every check over the
stored cards and matches at `/admin/health`, and one competitive day's at
`/admin/dailies/{day}/health`.

Reads only, as `server/admin_ratings.py` is; the checks are `golf/ratings/health.py`,
computed on each view from one transaction's rows.
"""

from dataclasses import dataclass
from datetime import date, datetime

from golf.randomizer.daily import daily_date
from golf.ratings import health
from golf.ratings.params import Parameters

from .dailies import load_daily
from .db import Database

#: the day plot's size and margins, in SVG units
PLOT_WIDTH = 560
PLOT_HEIGHT = 320
PLOT_MARGIN = (40, 16, 36, 48)  # top, right, bottom, left


def health_report(db: Database, now: datetime, parameters: Parameters) -> health.Report:
    with db.transaction() as conn:
        cards, matches = health.read(conn)
    return health.report(
        cards, matches, daily_date(now).isoformat(), parameters.index.soft_cap
    )


@dataclass(frozen=True)
class PlotPoint:
    x: float
    y: float
    player: str
    name: str
    skill: float
    adjusted: int


@dataclass(frozen=True)
class PlotLine:
    x1: float
    y1: float
    x2: float
    y2: float


@dataclass(frozen=True)
class Tick:
    at: float
    label: str


@dataclass(frozen=True)
class Plot:
    """Adjusted gross against skill from elsewhere, in SVG coordinates: each card, the line the
    stored course rating and slope give, and the fitted line."""

    width: int
    height: int
    left: float
    right: float
    top: float
    bottom: float
    points: list[PlotPoint]
    stored: PlotLine
    fitted: PlotLine | None
    x_ticks: list[Tick]
    y_ticks: list[Tick]


def _ticks(lo: float, hi: float, step: float) -> list[float]:
    first = step * -(-lo // step)
    out = []
    v = first
    while v <= hi + 1e-9:
        out.append(v)
        v += step
    return out


def day_plot(fit: health.DayFit, names: dict[str, str]) -> Plot | None:
    if len(fit.points) < 2:
        return None
    top, right, bottom, left = PLOT_MARGIN
    xs = [p[1] for p in fit.points]
    x_lo, x_hi = min(xs) - 1, max(xs) + 1

    def stored_at(x: float) -> float:
        return fit.course_rating + fit.slope * x

    def fitted_at(x: float) -> float:
        assert fit.intercept is not None and fit.b is not None
        return fit.intercept + fit.b * x

    ys = [float(p[2]) for p in fit.points] + [stored_at(x_lo), stored_at(x_hi)]
    if fit.b is not None:
        ys += [fitted_at(x_lo), fitted_at(x_hi)]
    y_lo, y_hi = min(ys) - 1, max(ys) + 1
    x0, x1 = float(left), float(PLOT_WIDTH - right)
    y0, y1 = float(PLOT_HEIGHT - bottom), float(top)

    def sx(v: float) -> float:
        return round(x0 + (v - x_lo) / (x_hi - x_lo) * (x1 - x0), 1)

    def sy(v: float) -> float:
        return round(y0 + (v - y_lo) / (y_hi - y_lo) * (y1 - y0), 1)

    def line(f) -> PlotLine:
        return PlotLine(sx(x_lo), sy(f(x_lo)), sx(x_hi), sy(f(x_hi)))

    return Plot(
        PLOT_WIDTH,
        PLOT_HEIGHT,
        x0,
        x1,
        y1,
        y0,
        [
            PlotPoint(sx(s), sy(g), player, names.get(player, player), s, g)
            for player, s, g in fit.points
        ],
        line(stored_at),
        None if fit.b is None else line(fitted_at),
        [Tick(sx(v), f"{v:+.0f}") for v in _ticks(x_lo, x_hi, 5)],
        [Tick(sy(v), f"{v:.0f}") for v in _ticks(y_lo, y_hi, 5)],
    )


@dataclass(frozen=True)
class DayHealth:
    report: health.DayReport
    plot: Plot | None
    #: the day's seed, its latest attempt
    seed_id: str | None


def day_health(db: Database, day: str) -> DayHealth | None:
    """One day's checks, against every day's cards; None for a day with no rated card."""
    with db.transaction() as conn:
        cards, matches = health.read(conn)
        holes = health.read_holes(conn, day)
    rep = health.day_report(cards, matches, holes, day)
    if rep is None:
        return None
    names = {p.card.player: p.card.name for p in rep.players}
    daily = load_daily(db, date.fromisoformat(day))
    return DayHealth(
        rep, day_plot(rep.fit, names), None if daily is None else daily.seed_id
    )
