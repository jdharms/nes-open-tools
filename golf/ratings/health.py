"""
Ratings health: whether course ratings, slopes, indexes and handicaps behave as the
design intends, from what the site stored (docs/competitive/ratings_health.md).

Every check states what healthy is, measures it with its standard error, and flags only
beyond the noise and, for a day type or a player, only when it persists. The checks are
pure functions over plain rows: `Card`, `Match` and `HoleScore`, which `read` and
`read_holes` take from a site database. A check's numbers are its letter and number in
the plan: A1 realized slope, A2 realized course rating, A5 holes, B1 score against
index, B2 outlier differentials, B3 exceptional cuts, B4 caps, B5 big moves and C1 the
stronger player's match share.

Notation, as in the plan: a card's adjusted gross G (each hole no worse than a net
double bogey, as its differential takes it), its seed's stored course rating CR and
slope S (on the model's scale), the index it was scored with I and its stored
differential D = (G - CR) / S. A player's skill from elsewhere on a day is the mean of
their differentials on days of other themes, so a day type's own error does not feed
back into it. The fits and B1 use G, not the raw gross: a raw gross carries the strokes
the cap took off, which would read as a day harder than rated, or an index lower than
its player's play.
"""

import math
import sqlite3
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from enum import IntEnum

import numpy as np


class Status(IntEnum):
    """A check's verdict, ordered so the worst of several is their max: a check without
    enough data counts below a healthy one."""

    INSUFFICIENT = 0
    OK = 1
    WARN = 2
    ALERT = 3

    @property
    def label(self) -> str:
        return self.name.lower()


def worst(statuses: Iterable[Status]) -> Status:
    return max(statuses, default=Status.INSUFFICIENT)


@dataclass(frozen=True)
class Thresholds:
    """Every number the checks judge by, in one place."""

    #: differentials on other themes a player needs for a skill from elsewhere
    skill_rounds: int = 4
    #: cards with a skill from elsewhere a day needs for A1 and A2
    fit_cards: int = 6
    #: a theme's most recent days combined for A1 and A2, from the last
    #: `theme_window_days`, and the days it needs; a theme not played in the last
    #: `recent_days` is not judged at all, so a retired or renamed theme drops off
    theme_days: int = 6
    theme_window_days: int = 60
    persist_days: int = 2
    #: A1: the realized slope's ratio to the stored, its distance from 1
    slope_warn: float = 0.15
    slope_alert: float = 0.30
    #: A2: strokes harder than the course rating says
    rating_warn: float = 1.5
    rating_alert: float = 3.0
    #: standard errors a combined A1 or A2 must also be beyond
    sigmas: float = 2.0
    #: A5: a hole's standard errors from the day's mean
    hole_sigmas: float = 3.0
    #: counted rounds before a card for its player to be in steady state
    steady_rounds: int = 8
    #: B1: a player's last steady-state cards, the fewest judged, the floor on their
    #: standard deviation, and the field's window in days
    player_cards: int = 8
    player_min_cards: int = 5
    player_sd_floor: float = 1.5
    field_days: int = 60
    player_warn: float = 1.5
    player_warn_sigmas: float = 2.0
    player_alert: float = 3.0
    player_alert_sigmas: float = 2.5
    #: B2: the player's other differentials needed, and the z of an outlier
    outlier_others: int = 5
    outlier_z: float = 2.5
    #: B2: a day's better-than-usual outliers, and their share of its field
    outlier_day_warn: tuple[int, float] = (2, 0.15)
    outlier_day_alert: tuple[int, float] = (3, 0.3)
    #: B3: a day's steady-state players taking a cut
    cut_day_warn: int = 2
    cut_day_alert: int = 3
    #: B5: index strokes one steady-state round moves
    big_move: float = 2.0
    #: C1: the allowance's target band, the band beyond which it alerts, the days needed
    share_band: tuple[float, float] = (0.50, 0.60)
    share_alert_band: tuple[float, float] = (0.40, 0.70)
    share_days: int = 5
    #: the window, in days, of flags, lists and C1
    recent_days: int = 28


#: the thresholds the site judges by
DEFAULT = Thresholds()


# -- Inputs ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Card:
    """A player's round on a competitive day, with what the site stored of it."""

    day: str
    theme: str
    player: str
    name: str
    gross: int
    par: int
    course_rating: float
    #: on the model's scale
    slope: float
    #: the index the card was scored with and its handicap; None on a card not filled
    index_used: float | None
    handicap: int | None
    #: the round's step: None on a round that stored none (its seed was unrated)
    adjusted_gross: int | None
    differential: float | None
    cut: float | None
    index_before: float | None
    index_after: float | None
    low_mark: float | None
    #: its result; None before the day is scored
    points: int | None = None
    position: int | None = None

    @property
    def counted(self) -> bool:
        return self.differential is not None


@dataclass(frozen=True)
class Match:
    day: str
    a: str
    b: str
    #: None for a halved match
    winner: str | None


@dataclass(frozen=True)
class HoleScore:
    """One hole of one card, with the hole's stored rating."""

    player: str
    position: int
    par: int
    rating: float
    spread: float
    strokes: int


# -- Numbers --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Estimate:
    value: float
    se: float
    n: int

    def beyond(self, center: float, distance: float, sigmas: float) -> bool:
        """Whether it is more than `distance` from `center`, and that by more than
        `sigmas` standard errors."""
        off = abs(self.value - center)
        return off > distance and off > sigmas * self.se


def _mean_se(values: Sequence[float]) -> Estimate | None:
    if len(values) < 2:
        return None
    arr = np.asarray(values, float)
    return Estimate(
        float(arr.mean()), float(arr.std(ddof=1) / math.sqrt(len(arr))), len(arr)
    )


def combine(estimates: Sequence[Estimate]) -> Estimate | None:
    """Inverse-variance weighted mean."""
    if not estimates:
        return None
    w = np.array([1 / max(e.se, 1e-3) ** 2 for e in estimates])
    v = np.array([e.value for e in estimates])
    return Estimate(
        float((w * v).sum() / w.sum()),
        float(1 / math.sqrt(w.sum())),
        sum(e.n for e in estimates),
    )


def _days_before(today: str, days: int) -> str:
    """The first day of a window of `days` ending on `today`."""
    return (date.fromisoformat(today) - timedelta(days=days - 1)).isoformat()


# -- Per-player context ---------------------------------------------------------------------


@dataclass(frozen=True)
class Context:
    """What several checks share: each card's counted rounds before it, and the cards
    by day and by player."""

    cards: tuple[Card, ...]
    by_day: dict[str, list[Card]]
    by_player: dict[str, list[Card]]
    #: (day, player) to the player's counted rounds before that day
    prior: dict[tuple[str, str], int]
    themes: dict[str, str]

    @classmethod
    def of(cls, cards: Sequence[Card]) -> "Context":
        by_day: dict[str, list[Card]] = defaultdict(list)
        by_player: dict[str, list[Card]] = defaultdict(list)
        for c in sorted(cards, key=lambda c: (c.day, c.player)):
            by_day[c.day].append(c)
            by_player[c.player].append(c)
        prior = {}
        for player, played in by_player.items():
            n = 0
            for c in played:
                prior[(c.day, player)] = n
                n += c.counted
        return cls(
            tuple(cards),
            dict(by_day),
            dict(by_player),
            prior,
            {c.day: c.theme for c in cards},
        )

    def steady(self, card: Card, t: Thresholds) -> bool:
        return self.prior[(card.day, card.player)] >= t.steady_rounds

    def skill(self, card: Card, t: Thresholds) -> float | None:
        """Skill from elsewhere: the player's mean differential on other themes."""
        others = [
            c.differential
            for c in self.by_player[card.player]
            if c.differential is not None and c.theme != card.theme
        ]
        return float(np.mean(others)) if len(others) >= t.skill_rounds else None

    def others(self, card: Card) -> list[float]:
        """The player's counted differentials on other days."""
        return [
            c.differential
            for c in self.by_player[card.player]
            if c.differential is not None and c.day != card.day
        ]


# -- A1, A2: a day's realized slope and course rating ----------------------------------------


@dataclass(frozen=True)
class DayFit:
    day: str
    theme: str
    par: int
    course_rating: float
    slope: float
    #: (player, skill from elsewhere, adjusted gross) for each card with both
    points: tuple[tuple[str, float, int], ...]
    #: the fitted line, gross = intercept + b * skill; None below `fit_cards`
    intercept: float | None
    b: float | None
    #: A1, b / S
    ratio: Estimate | None
    #: A2, the mean of G - CR - S * skill
    rating_error: Estimate | None


def day_fit(ctx: Context, day: str, t: Thresholds) -> DayFit:
    cards = ctx.by_day[day]
    first = cards[0]
    points = tuple(
        (c.player, s, c.adjusted_gross)
        for c in cards
        if c.adjusted_gross is not None and (s := ctx.skill(c, t)) is not None
    )
    intercept = b = ratio = error = None
    if len(points) >= t.fit_cards:
        x = np.array([p[1] for p in points])
        y = np.array([p[2] for p in points], float)
        sxx = float(((x - x.mean()) ** 2).sum())
        if sxx > 0:
            b = float(((x - x.mean()) * (y - y.mean())).sum() / sxx)
            intercept = float(y.mean() - b * x.mean())
            resid = y - intercept - b * x
            s2 = float((resid**2).sum() / (len(y) - 2))
            se = math.sqrt(s2 / sxx)
            ratio = Estimate(b / first.slope, se / first.slope, len(y))
        error = _mean_se(list(y - first.course_rating - first.slope * x))
    return DayFit(
        day,
        first.theme,
        first.par,
        first.course_rating,
        first.slope,
        points,
        intercept,
        b,
        ratio,
        error,
    )


def _judge(
    est: Estimate | None,
    days: int,
    center: float,
    warn: float,
    alert: float,
    t: Thresholds,
) -> Status:
    if est is None or days < t.persist_days:
        return Status.INSUFFICIENT
    if est.beyond(center, alert, t.sigmas):
        return Status.ALERT
    if est.beyond(center, warn, t.sigmas):
        return Status.WARN
    return Status.OK


@dataclass(frozen=True)
class ShareCheck:
    """C1: the share of points the lower index won in matches between steady-state
    players."""

    share: Estimate | None
    days: int
    matches: int
    status: Status


@dataclass(frozen=True)
class ThemeCheck:
    theme: str
    #: the days combined, newest first
    days: tuple[str, ...]
    ratio: Estimate | None
    ratio_status: Status
    rating_error: Estimate | None
    rating_status: Status
    share: ShareCheck

    @property
    def status(self) -> Status:
        return worst([self.ratio_status, self.rating_status])


def theme_checks(
    fits: Sequence[DayFit],
    shares: dict[str, ShareCheck],
    today: str,
    t: Thresholds,
) -> list[ThemeCheck]:
    """A1 and A2 for each theme played in the last `recent_days`, over its days of the
    last `theme_window_days`."""
    played = _days_before(today, t.recent_days)
    window = _days_before(today, t.theme_window_days)
    by_theme: dict[str, list[DayFit]] = defaultdict(list)
    for f in sorted(fits, key=lambda f: f.day, reverse=True):
        if window <= f.day <= today:
            by_theme[f.theme].append(f)
    out = []
    for theme, theme_fits in sorted(by_theme.items()):
        if theme_fits[0].day < played:
            continue
        recent = [f for f in theme_fits if f.ratio is not None][: t.theme_days]
        ratio = combine([f.ratio for f in recent if f.ratio is not None])
        error = combine([f.rating_error for f in recent if f.rating_error is not None])
        out.append(
            ThemeCheck(
                theme,
                tuple(f.day for f in recent),
                ratio,
                _judge(ratio, len(recent), 1.0, t.slope_warn, t.slope_alert, t),
                error,
                _judge(error, len(recent), 0.0, t.rating_warn, t.rating_alert, t),
                shares.get(theme, ShareCheck(None, 0, 0, Status.INSUFFICIENT)),
            )
        )
    return out


# -- B1: score against index ----------------------------------------------------------------


def expected(card: Card) -> float | None:
    """The adjusted gross the card's index predicts."""
    if card.index_used is None:
        return None
    return card.course_rating + card.slope * card.index_used


def residual(card: Card) -> float | None:
    """Adjusted strokes over what the card's index predicts."""
    e = expected(card)
    if e is None or card.adjusted_gross is None:
        return None
    return card.adjusted_gross - e


@dataclass(frozen=True)
class PlayerCheck:
    player: str
    name: str
    #: their last steady-state cards' mean residual, with its standard error
    residual: Estimate
    #: the rest of the field's mean residual over the window
    field: float
    status: Status
    latest_day: str

    @property
    def against_field(self) -> float:
        return self.residual.value - self.field

    @property
    def z(self) -> float:
        return self.against_field / self.residual.se


def player_checks(ctx: Context, today: str, t: Thresholds) -> list[PlayerCheck]:
    since = _days_before(today, t.field_days)
    recent = _days_before(today, t.recent_days)
    window = [
        (c, r)
        for c in ctx.cards
        if c.day >= since and ctx.steady(c, t) and (r := residual(c)) is not None
    ]
    out = []
    for player, played in ctx.by_player.items():
        if played[-1].day < recent:
            continue
        mine = [
            r for c in played if ctx.steady(c, t) and (r := residual(c)) is not None
        ][-t.player_cards :]
        rest = [r for c, r in window if c.player != player]
        if len(mine) < t.player_min_cards or not rest:
            continue
        # the index is itself a mean of about as many of the player's rounds, so its
        # own noise doubles the variance of their mean residual
        sd = max(float(np.std(mine, ddof=1)), t.player_sd_floor)
        est = Estimate(float(np.mean(mine)), sd * math.sqrt(2 / len(mine)), len(mine))
        field_mean = float(np.mean(rest))
        off = abs(est.value - field_mean)
        z = off / est.se
        if off > t.player_alert and z > t.player_alert_sigmas:
            status = Status.ALERT
        elif off > t.player_warn and z > t.player_warn_sigmas:
            status = Status.WARN
        else:
            status = Status.OK
        out.append(
            PlayerCheck(
                player, played[-1].name, est, field_mean, status, played[-1].day
            )
        )
    return sorted(out, key=lambda p: (-p.status, -abs(p.z)))


# -- B2 to B5: outliers, cuts, caps and moves ------------------------------------------------


@dataclass(frozen=True)
class Outlier:
    """B2: a differential far from the player's others."""

    day: str
    player: str
    name: str
    differential: float
    mean: float
    sd: float
    steady: bool

    @property
    def z(self) -> float:
        return (self.differential - self.mean) / self.sd


def differential_z(ctx: Context, card: Card, t: Thresholds) -> Outlier | None:
    """The card's differential against the player's others; None without enough."""
    others = ctx.others(card)
    if card.differential is None or len(others) < t.outlier_others:
        return None
    sd = float(np.std(others, ddof=1))
    if sd <= 0:
        return None
    return Outlier(
        card.day,
        card.player,
        card.name,
        card.differential,
        float(np.mean(others)),
        sd,
        ctx.steady(card, t),
    )


@dataclass(frozen=True)
class Cut:
    day: str
    player: str
    name: str
    cut: float
    steady: bool


@dataclass(frozen=True)
class Cap:
    """B4: an index more than the soft cap over its player's low mark: held by the caps,
    or what they would hold while they are off."""

    day: str
    player: str
    name: str
    index: float
    low_mark: float

    @property
    def over(self) -> float:
        return self.index - self.low_mark


@dataclass(frozen=True)
class Move:
    """B5: a round that moved its player's index far."""

    day: str
    player: str
    name: str
    before: float
    after: float

    @property
    def delta(self) -> float:
        return self.after - self.before


@dataclass(frozen=True)
class DayFlag:
    day: str
    theme: str
    #: `outliers` (B2) or `cuts` (B3)
    kind: str
    count: int
    field: int
    status: Status


def _move(card: Card, t: Thresholds) -> Move | None:
    if card.index_before is None or card.index_after is None:
        return None
    if abs(card.index_after - card.index_before) < t.big_move:
        return None
    return Move(card.day, card.player, card.name, card.index_before, card.index_after)


def _day_flags(
    ctx: Context,
    day: str,
    outliers: Sequence[Outlier],
    cuts: Sequence[Cut],
    t: Thresholds,
) -> list[DayFlag]:
    field_size = len(ctx.by_day[day])
    theme = ctx.themes[day]
    flags = []
    better = sum(o.z <= -t.outlier_z for o in outliers if o.day == day)
    status = Status.OK
    for level, (count, share) in (
        (Status.ALERT, t.outlier_day_alert),
        (Status.WARN, t.outlier_day_warn),
    ):
        if better >= count and better >= share * field_size:
            status = level
            break
    if status > Status.OK:
        flags.append(DayFlag(day, theme, "outliers", better, field_size, status))
    steady_cuts = sum(c.steady for c in cuts if c.day == day)
    if steady_cuts >= t.cut_day_alert:
        flags.append(DayFlag(day, theme, "cuts", steady_cuts, field_size, Status.ALERT))
    elif steady_cuts >= t.cut_day_warn:
        flags.append(DayFlag(day, theme, "cuts", steady_cuts, field_size, Status.WARN))
    return flags


# -- C1: the stronger player's match share ---------------------------------------------------


def share_check(
    ctx: Context, matches: Sequence[Match], t: Thresholds, judge: bool = True
) -> ShareCheck:
    """C1 over `matches`: each scored for the player with the lower index, 1 for a win
    and a half for a halved match, between steady-state players."""
    cards = {(c.day, c.player): c for c in ctx.cards}
    by_day: dict[str, list[float]] = defaultdict(list)
    for m in matches:
        a, b = cards.get((m.day, m.a)), cards.get((m.day, m.b))
        if a is None or b is None or a.index_used is None or b.index_used is None:
            continue
        if not (ctx.steady(a, t) and ctx.steady(b, t)) or a.index_used == b.index_used:
            continue
        stronger = a if a.index_used < b.index_used else b
        by_day[m.day].append(
            0.5 if m.winner is None else float(m.winner == stronger.player)
        )
    n = np.array([len(v) for v in by_day.values()], float)
    total = int(n.sum())
    if total == 0:
        return ShareCheck(None, 0, 0, Status.INSUFFICIENT)
    shares = np.array([np.mean(v) for v in by_day.values()])
    p = float((n * shares).sum() / total)
    d = len(by_day)
    # matches on one day share a field: the error is from the spread of daily shares
    se = (
        math.sqrt(d / (d - 1) * float((n**2 * (shares - p) ** 2).sum())) / total
        if d > 1
        else float("inf")
    )
    est = Estimate(p, se, total)
    if not judge or d < t.share_days:
        return ShareCheck(est, d, total, Status.INSUFFICIENT)
    lo, hi = t.share_band
    alo, ahi = t.share_alert_band
    misses = p + t.sigmas * se < lo or p - t.sigmas * se > hi
    if misses and not alo <= p <= ahi:
        status = Status.ALERT
    elif misses:
        status = Status.WARN
    else:
        status = Status.OK
    return ShareCheck(est, d, total, status)


# -- The report -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Section:
    name: str
    status: Status


@dataclass(frozen=True)
class Report:
    today: str
    fits: list[DayFit]
    themes: list[ThemeCheck]
    players: list[PlayerCheck]
    outliers: list[Outlier]
    cuts: list[Cut]
    caps: list[Cap]
    moves: list[Move]
    day_flags: list[DayFlag]
    share: ShareCheck
    #: the window of flags and lists starts here
    since: str = ""
    sections: list[Section] = field(default_factory=list)


def report(
    cards: Sequence[Card],
    matches: Sequence[Match],
    today: str,
    soft_cap: float | None,
    t: Thresholds = DEFAULT,
) -> Report:
    """Every check over the stored cards and matches up to `today`."""
    cards = [c for c in cards if c.day <= today]
    matches = [m for m in matches if m.day <= today]
    ctx = Context.of(cards)
    since = _days_before(today, t.recent_days)
    fits = [day_fit(ctx, day, t) for day in sorted(ctx.by_day)]
    recent_matches = [m for m in matches if m.day >= since]
    by_theme: dict[str, list[Match]] = defaultdict(list)
    for m in recent_matches:
        if m.day in ctx.themes:
            by_theme[ctx.themes[m.day]].append(m)
    shares = {
        theme: share_check(ctx, ms, t, judge=False) for theme, ms in by_theme.items()
    }
    themes = theme_checks(fits, shares, today, t)
    players = player_checks(ctx, today, t)
    recent = [c for c in ctx.cards if c.day >= since]
    outliers = sorted(
        (
            o
            for c in recent
            if (o := differential_z(ctx, c, t)) is not None and abs(o.z) >= t.outlier_z
        ),
        key=lambda o: (o.day, o.z),
        reverse=True,
    )
    cuts = sorted(
        (
            Cut(c.day, c.player, c.name, c.cut, ctx.steady(c, t))
            for c in recent
            if c.cut
        ),
        key=lambda c: (c.day, -c.cut),
        reverse=True,
    )
    caps = []
    if soft_cap is not None:
        for played in ctx.by_player.values():
            last = next(
                (c for c in reversed(played) if c.index_after is not None), None
            )
            if last is None or last.day < since:
                continue
            index, low = last.index_after, last.low_mark
            if index is not None and low is not None and index - low > soft_cap:
                caps.append(Cap(last.day, last.player, last.name, index, low))
    moves = sorted(
        (
            move
            for c in recent
            if ctx.steady(c, t) and (move := _move(c, t)) is not None
        ),
        key=lambda move: (move.day, abs(move.delta)),
        reverse=True,
    )
    day_flags = [
        flag
        for day in sorted({c.day for c in recent}, reverse=True)
        for flag in _day_flags(ctx, day, outliers, cuts, t)
    ]
    share = share_check(ctx, recent_matches, t)
    sections = [
        Section("Course ratings and slopes", worst(th.status for th in themes)),
        Section(
            "Indexes",
            worst(
                [p.status for p in players]
                + [f.status for f in day_flags]
                + ([Status.OK] if players else [])
            ),
        ),
        Section("Fairness", share.status),
    ]
    return Report(
        today,
        fits,
        themes,
        players,
        outliers,
        cuts,
        sorted(caps, key=lambda c: -c.over),
        moves,
        day_flags,
        share,
        since,
        sections,
    )


# -- One day --------------------------------------------------------------------------------


@dataclass(frozen=True)
class PlayerDay:
    card: Card
    #: counted rounds before the day
    prior: int
    skill: float | None
    expected: float | None
    residual: float | None
    outlier: Outlier | None
    move: Move | None
    flags: tuple[str, ...]


@dataclass(frozen=True)
class HoleCheck:
    position: int
    par: int
    rating: float
    spread: float
    #: strokes over what each player's index predicts, the field's mean
    residual: Estimate | None
    z: float | None
    flagged: bool


@dataclass(frozen=True)
class DayReport:
    fit: DayFit
    ratio_status: Status
    rating_status: Status
    players: list[PlayerDay]
    holes: list[HoleCheck]
    flags: list[DayFlag]
    #: every match of the day between players of different indexes, steady or not
    share: ShareCheck


def hole_checks(
    cards: Sequence[Card], holes: Sequence[HoleScore], t: Thresholds
) -> list[HoleCheck]:
    index = {c.player: c.index_used for c in cards}
    by_hole: dict[int, list[HoleScore]] = defaultdict(list)
    for h in holes:
        by_hole[h.position].append(h)
    rows = []
    for position, scores in sorted(by_hole.items()):
        first = scores[0]
        resid = [
            h.strokes - (h.rating + h.spread * i / 18)
            for h in scores
            if (i := index.get(h.player)) is not None
        ]
        rows.append((position, first, _mean_se(resid)))
    estimates = [e for _, _, e in rows if e is not None]
    center = float(np.mean([e.value for e in estimates])) if estimates else 0.0
    out = []
    for position, first, est in rows:
        z = None
        if est is not None and est.se > 0:
            z = (est.value - center) / est.se
        out.append(
            HoleCheck(
                position,
                first.par,
                first.rating,
                first.spread,
                est,
                z,
                z is not None and abs(z) >= t.hole_sigmas,
            )
        )
    return out


def day_report(
    cards: Sequence[Card],
    matches: Sequence[Match],
    holes: Sequence[HoleScore],
    day: str,
    t: Thresholds = DEFAULT,
) -> DayReport | None:
    """The checks of one day, `cards` and `matches` being every day's; None for a day
    with no cards."""
    ctx = Context.of(cards)
    if day not in ctx.by_day:
        return None
    fit = day_fit(ctx, day, t)
    players = []
    outliers = []
    cuts = []
    for c in ctx.by_day[day]:
        out = differential_z(ctx, c, t)
        if out is not None and abs(out.z) >= t.outlier_z:
            outliers.append(out)
        if c.cut:
            cuts.append(Cut(c.day, c.player, c.name, c.cut, ctx.steady(c, t)))
        move = _move(c, t)
        r = residual(c)
        flags = []
        if out is not None and abs(out.z) >= t.outlier_z:
            flags.append("outlier")
        if c.cut:
            flags.append("cut")
        if move is not None:
            flags.append("big move")
        players.append(
            PlayerDay(
                c,
                ctx.prior[(day, c.player)],
                ctx.skill(c, t),
                expected(c),
                r,
                out,
                move,
                tuple(flags),
            )
        )
    players.sort(
        key=lambda p: (p.card.position is None, p.card.position or 0, p.card.gross)
    )
    one_day = Context.of(ctx.by_day[day])
    # on the day alone, every player's prior is 0: score every match between indexes
    all_steady = replace(t, steady_rounds=0)
    share = share_check(
        one_day, [m for m in matches if m.day == day], all_steady, False
    )
    single = [e for e in (fit.ratio,) if e is not None]
    error = [e for e in (fit.rating_error,) if e is not None]
    one = replace(t, persist_days=1)
    return DayReport(
        fit,
        _judge(combine(single), len(single), 1.0, t.slope_warn, t.slope_alert, one),
        _judge(combine(error), len(error), 0.0, t.rating_warn, t.rating_alert, one),
        players,
        hole_checks(ctx.by_day[day], holes, t),
        _day_flags(ctx, day, outliers, cuts, t),
        share,
    )


# -- Reading a site database ----------------------------------------------------------------

_CARDS_SQL = """
SELECT c.day, d.theme_name, c.user_id, coalesce(u.global_name, u.username),
       r.total_strokes, s.par, s.course_rating, s.slope, c.index_used, c.handicap,
       i.adjusted_gross, i.differential, i.cut, i.index_before, i.index_after,
       i.low_mark,
       dr.points, dr.position
FROM daily_cards c
JOIN dailies d ON d.day = c.day AND d.withdrawn_at IS NULL
JOIN rounds r ON r.public_id = c.round_public_id
JOIN users u ON u.id = c.user_id
JOIN entries e ON e.id = r.entry_id
JOIN seed_ratings s ON s.seed_id = e.seed_id
LEFT JOIN round_indexes i ON i.round_public_id = c.round_public_id
LEFT JOIN daily_results dr ON dr.day = c.day AND dr.user_id = c.user_id
ORDER BY c.day, c.user_id
"""

_MATCHES_SQL = """
SELECT m.day, m.user_a, m.user_b, m.winner_id
FROM daily_matches m JOIN dailies d ON d.day = m.day AND d.withdrawn_at IS NULL
"""

_HOLES_SQL = """
SELECT c.user_id, rh.position, h.par, hr.rating, hr.spread, rh.strokes
FROM daily_cards c
JOIN dailies d ON d.day = c.day AND d.withdrawn_at IS NULL
JOIN rounds r ON r.public_id = c.round_public_id
JOIN entries e ON e.id = r.entry_id
JOIN round_holes rh ON rh.round_id = r.id
JOIN seed_holes h ON h.seed_id = e.seed_id AND h.position = rh.position
JOIN seed_hole_ratings hr ON hr.seed_id = e.seed_id AND hr.position = rh.position
WHERE c.day = ?
ORDER BY c.user_id, rh.position
"""


def read(conn: sqlite3.Connection) -> tuple[list[Card], list[Match]]:
    """Every card on a day not withdrawn whose round is recorded and whose seed is
    rated, and every match of those days."""
    cards = [
        Card(
            day=row[0],
            theme=row[1],
            player=str(row[2]),
            name=row[3],
            gross=row[4],
            par=row[5],
            course_rating=row[6],
            slope=row[7],
            index_used=row[8],
            handicap=row[9],
            adjusted_gross=row[10],
            differential=row[11],
            cut=row[12],
            index_before=row[13],
            index_after=row[14],
            low_mark=row[15],
            points=row[16],
            position=row[17],
        )
        for row in conn.execute(_CARDS_SQL)
    ]
    matches = [
        Match(row[0], str(row[1]), str(row[2]), None if row[3] is None else str(row[3]))
        for row in conn.execute(_MATCHES_SQL)
    ]
    return cards, matches


def read_holes(conn: sqlite3.Connection, day: str) -> list[HoleScore]:
    return [
        HoleScore(str(row[0]), *row[1:]) for row in conn.execute(_HOLES_SQL, (day,))
    ]
