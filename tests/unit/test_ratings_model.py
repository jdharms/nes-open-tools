"""The hole model on synthetic rounds: it recovers what generated them, is anchored to
the reference holes, and rates a hole nobody played from its baseline."""

import json
from dataclasses import replace

import numpy as np
import pytest

from golf.ratings.estimate import fit_gamma
from golf.ratings.model import Observation, Slot, behind, fit
from golf.ratings.params import LEARNING, ModelParams
from golf.ratings.run import StoredModel, rebuilt, stored
from golf.ratings.seed import rate_seed
from golf.ratings.sitedb import terrain_key

PARAMS = ModelParams(
    sigma2=0.25,
    tau2={"skill": 1.0, "layout": 0.1, "terrain": 0.05, "pin": 0.01},
    gamma=0.3,
    mirror_term=False,
)
PARS = [4, 3, 5, 4, 4, 3, 4, 5, 4] * 2
DISTANCE = {3: 180, 4: 400, 5: 550}


def course(name: str, extra: float = 0.0) -> list[Slot]:
    return [
        Slot(
            f"{name}/{i:02}", f"{name}-{i}", 0, par, DISTANCE[par] + int(100 * extra), 0
        )
        for i, par in enumerate(PARS)
    ]


REFERENCE = course("ref")
HARD = course("hard", extra=1.0)


def world(indexes: dict[str, float], rounds: int, seed: int = 0) -> list[Observation]:
    """Rounds on the reference and a hard course: a hole's true rating is its par plus
    an offset, the reference's offsets averaging zero."""
    rng = np.random.default_rng(seed)
    offset = {
        s.hole_id: v for s, v in zip(REFERENCE, rng.normal(0, 0.3, 18), strict=True)
    }
    mean = np.mean(list(offset.values()))
    offset = {k: v - mean for k, v in offset.items()}
    offset |= {s.hole_id: 0.8 for s in HARD}
    out = []
    for player, index in indexes.items():
        for _ in range(rounds):
            for slot in REFERENCE + HARD:
                rating = slot.par + offset[slot.hole_id]
                spread = 1 + PARAMS.gamma * (rating - 4)
                mean_strokes = rating + spread * index / 18
                out.append(
                    Observation(player, slot, round(mean_strokes + rng.normal(0, 0.5)))
                )
    return out


TRUE = {"a": -6.0, "b": 0.0, "c": 9.0, "d": 18.0}


@pytest.fixture(scope="module")
def model():
    return fit(world(TRUE, rounds=12), PARAMS, REFERENCE)


def test_recovers_indexes(model):
    for player, index in TRUE.items():
        assert model.index(player) == pytest.approx(index, abs=1.5)


def test_reference_holes_average_par_and_spread_one(model):
    rated = rate_seed(model, REFERENCE)
    assert rated.course_rating == pytest.approx(rated.par, abs=1e-6)
    assert rated.slope == pytest.approx(1.0, abs=1e-6)


def test_hard_course_rates_harder_and_wider(model):
    rated = rate_seed(model, HARD)
    assert rated.course_rating - rated.par == pytest.approx(18 * 0.8, abs=2.0)
    assert rated.slope > 1.1


def test_expected_score_is_course_rating_plus_slope_times_index(model):
    rated = rate_seed(model, HARD)
    direct = sum(model.expected(s, 9.0) for s in HARD)
    assert rated.expected(9.0) == pytest.approx(direct)


def test_a_new_player_leaves_the_others_alone():
    before = fit(world(TRUE, rounds=12), PARAMS, REFERENCE)
    joined = world(TRUE | {"weak": 40.0}, rounds=12)
    after = fit(joined, PARAMS, REFERENCE)
    for player in TRUE:
        assert after.index(player) == pytest.approx(before.index(player), abs=0.5)


def test_unplayed_hole_is_rated_from_its_baseline(model):
    new = Slot("new/01", "never-seen", 2, 4, 400, 0)
    rating, _ = model.rating(new)
    baseline = model.fixed["intercept"] + model.fixed["par4"]
    centered = (400 - model.centers[4]) / 100 * model.fixed["distance"]
    assert rating == pytest.approx(baseline + centered)


def test_mirror_only_hole_takes_its_twins_terrain():
    assert terrain_key(["mirror@1"], "flipped", "twin") == ("twin", True)
    assert terrain_key([], "plain", "plain") == ("plain", False)
    assert terrain_key(["mirror@1", "hazards@2:35:5"], "redrawn", "twin") == (
        "redrawn",
        False,
    )
    assert terrain_key(["mirror@1"], "flipped", None) == ("flipped", False)


def test_a_rebuilt_run_rates_as_the_fitted_model(model):
    """A run keeps the model's parts, so a rebuilt model rates any slot as the fit does:
    a new wind, and an unseen terrain falling back on its layout."""
    kept = stored(model)
    again = rebuilt(StoredModel.from_parts(kept.header(), kept.effect_rows()), PARAMS)
    known = HARD[3]
    redrawn = replace(known, terrain="never-played", wind=9)
    for slot in (known, redrawn, replace(known, pin=3), replace(REFERENCE[0], wind=4)):
        assert again.rating(slot) == pytest.approx(model.rating(slot), abs=1e-12)
    # the unseen terrain still carries its layout's effect, not just the baseline
    baseline = replace(redrawn, hole_id="never-seen-layout")
    assert model.rating(redrawn)[0] - model.rating(baseline)[0] == pytest.approx(
        model.effects["layout"][known.hole_id]
    )


def test_a_stored_model_survives_json(model):
    kept = stored(model)
    header = json.loads(json.dumps(kept.header()))
    assert StoredModel.from_parts(header, kept.effect_rows()) == kept


def field(
    indexes: dict[str, float], gamma: float, daily: bool, seed: int, rounds: int
) -> list[Observation]:
    """Rounds as `world` makes them, under another gamma, flagged daily or not."""
    rng = np.random.default_rng(seed)
    out = []
    for player, index in indexes.items():
        for _ in range(rounds):
            for slot in REFERENCE + HARD:
                rating = slot.par + (0.8 if slot in HARD else 0.0)
                spread = 1 + gamma * (rating - 4)
                strokes = round(rating + spread * index / 18 + rng.normal(0, 0.5))
                out.append(Observation(player, slot, strokes, daily))
    return out


def test_gamma_on_the_daily_rounds_is_the_competitive_fields():
    # the daily field separates evenly; weak players off the dailies, steeply
    competitive = field(
        {"a": -18.0, "b": -9.0, "c": 0.0, "d": 9.0}, 0.1, True, seed=1, rounds=30
    )
    weak = field({"w": 30.0, "x": 45.0}, 0.6, False, seed=2, rounds=10)
    rounds = competitive + weak
    every = fit_gamma(rounds, REFERENCE, PARAMS)
    daily = fit_gamma(rounds, REFERENCE, PARAMS, daily_only=True)
    # the shared hole ratings pull it a little toward every round's
    assert daily == pytest.approx(0.1, abs=0.12)
    assert every > daily + 0.15


def test_gamma_on_the_daily_rounds_needs_some():
    with pytest.raises(ValueError, match="no daily rounds"):
        fit_gamma(world(TRUE, rounds=2), REFERENCE, PARAMS, daily_only=True)


def test_wind_costs_its_speed_plus_how_far_it_blows_against_play():
    """Strokes made with a crosswind costing 0.03 per unit of speed, and 0.04 more per
    unit straight into play (so a tailwind takes 0.04 back): both are recovered."""
    rng = np.random.default_rng(3)
    cross, head = 0.03, 0.04
    out = []
    for player, index in TRUE.items():
        for _ in range(12):
            for slot in REFERENCE + HARD:
                windy = replace(
                    slot,
                    wind=int(rng.integers(0, 11)),
                    direction=16 * int(rng.integers(16)),
                )
                rating = slot.par + (0.8 if slot in HARD else 0.0)
                against = -np.cos(windy.direction / 256 * 2 * np.pi)
                rating += windy.wind * (cross + head * against)
                spread = 1 + PARAMS.gamma * (rating - 4)
                strokes = round(rating + spread * index / 18 + rng.normal(0, 0.5))
                out.append(Observation(player, windy, strokes))
    model = fit(out, PARAMS, REFERENCE)
    assert model.fixed["wind"] == pytest.approx(cross, abs=0.01)
    assert model.fixed["headwind"] == pytest.approx(head, abs=0.01)
    tail = replace(HARD[0], wind=8, direction=0x00)
    into = replace(HARD[0], wind=8, direction=0x80)
    assert model.rating(into)[0] - model.rating(tail)[0] == pytest.approx(
        2 * 8 * model.fixed["headwind"]
    )


def test_a_run_kept_from_before_the_headwind_term_rates_as_it_did(model):
    old = replace(
        model, fixed={k: v for k, v in model.fixed.items() if k != "headwind"}
    )
    slot = replace(HARD[2], wind=7, direction=0x80)
    calm = replace(slot, direction=0x00)
    assert old.rating(slot) == old.rating(calm)
    assert old.rating(slot)[0] == pytest.approx(
        model.rating(slot)[0] - model.fixed["headwind"] * 7
    )


LEARNERS = {"a": (-6.0, 0.0), "b": (0.0, 4.0), "c": (9.0, 12.0), "d": (18.0, 2.0)}


def learning_world(rounds: int, seed: int = 0) -> list[Observation]:
    """Each player of LEARNERS (index now, strokes per round worse on their first round)
    improves along the learning curve; the improvers mostly played the hard course
    early and the reference late, so one skill for all time makes the hard course look
    harder than it is."""
    rng = np.random.default_rng(seed)
    out = []
    for player, (index, first) in LEARNERS.items():
        full = behind(0, rounds - 1)
        for k in range(rounds):
            back = behind(k, rounds - 1)
            then = index + first * back / full
            course = HARD if k < rounds // 2 else REFERENCE
            for slot in course:
                rating = slot.par + (0.8 if slot in HARD else 0.0)
                spread = 1 + PARAMS.gamma * (rating - 4)
                strokes = round(rating + spread * then / 18 + rng.normal(0, 0.5))
                out.append(Observation(player, slot, strokes, behind=back))
    return out


def test_learning_credits_early_rounds_to_inexperience_not_to_the_holes():
    rounds = learning_world(rounds=20)
    learning = replace(PARAMS, tau2=PARAMS.tau2 | {LEARNING: 0.01})
    with_curves = fit(rounds, learning, REFERENCE)
    one_skill = fit(rounds, PARAMS, REFERENCE)
    truth = 18 * 0.8
    with_err = abs(rate_seed(with_curves, HARD).course_rating - 72 - truth)
    one_err = abs(rate_seed(one_skill, HARD).course_rating - 72 - truth)
    assert with_err < 1.0 < one_err
    gained = {
        p: with_curves.index_at(p, behind(0, 19)) - with_curves.index(p)
        for p in LEARNERS
    }
    for player, (index, _first) in LEARNERS.items():
        assert with_curves.index(player) == pytest.approx(index, abs=1.5)
    assert np.mean(list(gained.values())) == pytest.approx(4.5, abs=1.5)
    assert max(gained, key=gained.__getitem__) == "c"
    assert with_curves.learning > 0


def test_without_the_learning_group_a_player_has_one_skill(model):
    assert model.learning == 0.0
    assert model.index_at("c", 2.0) == model.index("c")
