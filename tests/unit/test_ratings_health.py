"""The ratings health checks (golf/ratings/health.py) on a synthetic field: quiet on a
healthy one, and each injected error caught by the check meant to catch it."""

from dataclasses import replace

import pytest

from golf.ratings.health import (
    Card,
    Estimate,
    HoleScore,
    Status,
    Thresholds,
    combine,
    day_report,
    hole_checks,
    report,
    worst,
)
from tests.synthetic_field import Field

SOFT_CAP = 3.0


def run(**kwargs):
    field = Field(**kwargs)
    cards, matches, holes = field.build()
    return (
        field,
        cards,
        matches,
        holes,
        report(cards, matches, field.last_day, SOFT_CAP),
    )


def themes(rep):
    return {t.theme: t for t in rep.themes}


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_a_healthy_field_raises_no_alert(seed):
    *_, rep = run(seed=seed)
    assert all(s.status < Status.ALERT for s in rep.sections)
    for theme in rep.themes:
        assert theme.status == Status.OK
        assert theme.ratio is not None and abs(theme.ratio.value - 1) < 0.15
    assert rep.share.status == Status.OK


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_themes_slope_too_small_alerts_on_that_theme(seed):
    *_, rep = run(seed=seed, slope_error={"Fri": 1.6})
    by_theme = themes(rep)
    friday = by_theme["Fri"]
    assert friday.ratio_status == Status.ALERT
    assert friday.ratio is not None and friday.ratio.value > 1.3
    assert [t.theme for t in rep.themes if t.ratio_status == Status.ALERT] == ["Fri"]
    assert rep.sections[0].status == Status.ALERT
    # the Fridays' over-credited rounds: better-than-usual outliers and cuts
    assert any(f.theme == "Fri" for f in rep.day_flags)


def test_a_themes_course_rating_too_low_alerts_on_that_theme():
    *_, rep = run(rating_offset={"Thu": 4.0})
    by_theme = themes(rep)
    thursday = by_theme["Thu"]
    assert thursday.rating_status == Status.ALERT
    assert thursday.rating_error is not None
    assert 3 < thursday.rating_error.value < 5
    assert all(t.rating_status < Status.WARN for t in rep.themes if t.theme != "Thu")


def test_an_index_held_below_play_flags_its_player():
    *_, rep = run(index_offset={"p3": 6.0})
    first = rep.players[0]
    assert (first.player, first.status) == ("p3", Status.ALERT)
    assert first.against_field > 4


@pytest.mark.parametrize(("allowance", "low"), [(1.5, True), (0.5, False)])
def test_an_allowance_far_off_target_alerts(allowance, low):
    *_, rep = run(allowance=allowance)
    assert rep.share.status == Status.ALERT
    assert rep.share.share is not None
    assert (rep.share.share.value < 0.4) == low


def test_strokes_the_cap_took_off_flag_nothing():
    """Weak players' raw gross carries strokes the net double bogey cap took off; the
    checks judge the adjusted gross the differentials were made from."""
    _, cards, matches, _, rep = run(blowups=0.25)
    assert any(c.gross > (c.adjusted_gross or 0) for c in cards)
    assert all(t.status == Status.OK for t in rep.themes)
    assert all(p.status == Status.OK for p in rep.players)
    # judged on the raw gross, the same rounds would flag
    raw = [replace(c, adjusted_gross=c.gross) for c in cards]
    raw_rep = report(raw, matches, max(c.day for c in cards), SOFT_CAP)
    assert any(t.rating_status > Status.OK for t in raw_rep.themes) or any(
        p.status > Status.OK for p in raw_rep.players
    )


def test_a_theme_not_played_lately_is_not_judged():
    """A retired or renamed theme drops off, its old alert with it; a theme back after a
    break combines only its days of the window."""
    t = Thresholds()
    field = Field(slope_error={"Fri": 1.6})
    cards, matches, _ = field.build()
    # Fridays stop after the first four weeks
    cards = [c for c in cards if c.theme != "Fri" or c.day < "2026-11-02"]
    rep = report(cards, matches, field.last_day, SOFT_CAP, t)
    assert "Fri" not in themes(rep)
    assert rep.sections[0].status < Status.ALERT
    # a Friday played again the next day: judged on that day alone, the old ones out of
    # the window
    again = "2026-11-30"
    back = [*cards, *(replace(c, day=again) for c in cards if c.day == "2026-10-30")]
    rep = report(back, matches, again, SOFT_CAP, replace(t, theme_window_days=14))
    assert themes(rep)["Fri"].days == (again,)


def test_the_report_sees_nothing_after_its_day():
    field = Field()
    cards, matches, _ = field.build()
    rep = report(cards, matches, "2026-10-20", SOFT_CAP)
    assert max(f.day for f in rep.fits) == "2026-10-20"


def test_too_few_days_is_insufficient_not_healthy():
    *_, rep = run(days=7)
    assert all(t.status == Status.INSUFFICIENT for t in rep.themes)
    assert rep.sections[0].status == Status.INSUFFICIENT
    assert rep.share.status == Status.INSUFFICIENT


def test_a_newcomers_moves_and_cuts_do_not_flag():
    *_, rep = run(days=14)
    assert rep.moves == []
    assert all(f.kind != "cuts" for f in rep.day_flags)


def test_a_cap_holding_is_listed():
    field = Field(days=14)
    cards, matches, _ = field.build()
    last = max(c.day for c in cards if c.player == "p0")
    cards = [
        replace(c, low_mark=(c.index_after or 0) - 4)
        if (c.player, c.day) == ("p0", last)
        else c
        for c in cards
    ]
    rep = report(cards, matches, field.last_day, SOFT_CAP)
    assert [(c.player, round(c.over, 6)) for c in rep.caps] == [("p0", 4.0)]


def test_a_days_report_judges_the_day_alone():
    field = Field(slope_error={"Fri": 1.6})
    cards, matches, holes = field.build()
    friday = "2026-11-20"
    rep = day_report(cards, matches, holes[friday], friday)
    assert rep is not None
    assert rep.fit.theme == "Fri"
    assert rep.ratio_status == Status.ALERT
    positions = [p.card.position or 0 for p in rep.players]
    assert positions == sorted(positions) and 0 not in positions
    assert len(rep.holes) == 18
    assert rep.share.share is not None
    assert day_report(cards, matches, [], "2027-01-01") is None


def _card(player: str, index: float) -> Card:
    return Card(
        day="2026-11-20",
        theme="Fri",
        player=player,
        name=player,
        gross=60,
        par=54,
        course_rating=55.0,
        slope=0.8,
        index_used=index,
        handicap=0,
        adjusted_gross=None,
        differential=None,
        cut=None,
        index_before=None,
        index_after=None,
        low_mark=None,
    )


def test_a_hole_far_from_the_days_others_is_flagged():
    cards = [_card(f"p{i}", float(i)) for i in range(8)]
    holes = [
        HoleScore(
            c.player, pos, 3, 3.0, 1.0, 3 + (2 if pos == 5 else 0) + (i + pos) % 2
        )
        for i, c in enumerate(cards)
        for pos in range(1, 19)
    ]
    checks = hole_checks(cards, holes, Thresholds())
    assert [h.position for h in checks if h.flagged] == [5]


def test_combine_weights_by_inverse_variance():
    est = combine([Estimate(1.0, 0.1, 5), Estimate(2.0, 0.2, 5)])
    assert est is not None
    assert est.value == pytest.approx(1.2)
    assert est.se == pytest.approx((1 / (100 + 25)) ** 0.5)
    assert est.n == 10


def test_worst_counts_insufficient_below_ok():
    assert worst([Status.INSUFFICIENT, Status.OK]) == Status.OK
    assert worst([]) == Status.INSUFFICIENT
