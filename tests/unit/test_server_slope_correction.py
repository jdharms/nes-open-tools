"""The slope correction (ADR 0037): migration 15 corrects every stored seed's spreads to
the competitive field's gamma and clears the counted rounds' steps, and the startup step
scores them again; the days before the cut-over keep the cards and results they were
shown, and the days from it on are filled again and rescored."""

from dataclasses import replace

import pytest

from golf.qr.payload import HoleRecord
from golf.randomizer.catalog import Catalog
from golf.randomizer.curation import CurationSnapshot
from golf.randomizer.generate import generate
from golf.randomizer.manifest import Settings
from golf.ratings import sitedb
from golf.ratings.handicap import daily_handicap
from golf.ratings.rules import DailyRules
from golf.ratings.seed import rate_seed
from server.dailies import correct_slopes
from server.db import Database
from server.migrations import MIGRATIONS, SLOPE_CORRECTION_GAMMA
from server.ratings import Ratings, _load_run, refit, seed_rating
from server.rounds import restore_round, void_round
from server.submissions import submit_scan
from tests.stored_seeds import checked_in_catalog, store_seed
from tests.unit.test_server_ratings import DAY, NOW, PARAMETERS, make_daily, play_all
from tests.unit.test_server_submissions import Player

#: the gamma the site's runs were fitted at before the correction
OLD_GAMMA = 0.44302934714963826
OLD = replace(PARAMETERS, model=replace(PARAMETERS.model, gamma=OLD_GAMMA))
NEW = replace(PARAMETERS, model=replace(PARAMETERS.model, gamma=SLOPE_CORRECTION_GAMMA))
RULES = NEW.index
DAILY = DailyRules.from_parameters(NEW)
EARLY, BEFORE, CUT_OVER = "2026-11-17", "2026-11-18", "2026-11-19"


def strokes(n: int) -> tuple[HoleRecord, ...]:
    return (HoleRecord(n, 2),) * 18


@pytest.fixture(scope="module")
def manifests():
    catalog, curation = Catalog.load(), CurationSnapshot.load()
    return [
        generate(catalog, curation, Settings(prng_seed=f"slope{i}")) for i in range(6)
    ]


@pytest.fixture
def db():
    """A database as the site's was before the correction: migrated to 14."""
    database = Database(":memory:")
    database.migrate(MIGRATIONS[:14])
    yield database
    database.close()


@pytest.fixture
def seeds(db, manifests):
    """Seeds 0 and 1 played and a run fitted at the old gamma; 2 to 5 rated by it."""
    ratings = Ratings(checked_in_catalog(), OLD)
    played = [store_seed(db, m) for m in manifests[:2]]
    play_all(db, played)
    refit(db, ratings, DAY, NOW, min_rounds=5)
    return played + [store_seed(db, m, rater=ratings) for m in manifests[2:]]


def scan(db: Database, seed: str, name: str, n: int, at: str):
    return submit_scan(
        db, Player(db, seed, name).scan(holes=strokes(n)), now=at, index_rules=RULES
    ).round


@pytest.fixture
def played(db, seeds):
    """ann and bo play two days before the cut-over and the cut-over day, and each plays
    the fifth seed on its own, ann before the cut-over and bo after it opens. Their
    rounds the day before the cut-over are scored at the index their first gave them,
    where the slope matters."""
    make_daily(db, EARLY, seeds[5], rules=DAILY)
    make_daily(db, BEFORE, seeds[2], rules=DAILY)
    make_daily(db, CUT_OVER, seeds[3], rules=DAILY)
    rounds = {
        "ann_early": scan(db, seeds[5], "ann", 4, f"{EARLY}T12:00:00Z"),
        "bo_early": scan(db, seeds[5], "bo", 6, f"{EARLY}T12:30:00Z"),
        "ann_before": scan(db, seeds[2], "ann", 4, f"{BEFORE}T12:00:00Z"),
        "bo_before": scan(db, seeds[2], "bo", 6, f"{BEFORE}T12:30:00Z"),
        "ann_free": scan(db, seeds[4], "ann", 5, f"{BEFORE}T13:00:00Z"),
        "ann_cut": scan(db, seeds[3], "ann", 4, f"{CUT_OVER}T12:00:00Z"),
        "bo_free": scan(db, seeds[4], "bo", 5, f"{CUT_OVER}T12:15:00Z"),
        "bo_cut": scan(db, seeds[3], "bo", 6, f"{CUT_OVER}T12:30:00Z"),
    }
    return rounds


def rows(db: Database, sql: str, *args) -> list[dict]:
    with db.transaction() as conn:
        return [dict(r) for r in conn.execute(sql, args)]


def day_state(db: Database, day: str) -> dict:
    return {
        table: rows(db, f"SELECT * FROM {table} WHERE day = ? ORDER BY 1, 2, 3", day)
        for table in (
            "daily_cards",
            "daily_card_holes",
            "daily_results",
            "daily_matches",
        )
    }


def index_row(db: Database, public_id: str) -> dict:
    return rows(db, "SELECT * FROM round_indexes WHERE round_public_id = ?", public_id)[
        0
    ]


def correct(db: Database) -> list[str] | None:
    db.migrate()
    return correct_slopes(db, RULES, from_day=CUT_OVER)


def test_the_migration_corrects_every_seeds_spreads_and_slope(db, seeds):
    before = rows(db, "SELECT * FROM seed_hole_ratings ORDER BY seed_id, position")
    courses = rows(db, "SELECT * FROM seed_ratings ORDER BY seed_id")
    db.migrate()
    after = rows(db, "SELECT * FROM seed_hole_ratings ORDER BY seed_id, position")
    ratio = SLOPE_CORRECTION_GAMMA / OLD_GAMMA
    for old, new in zip(before, after, strict=True):
        assert new["spread"] == pytest.approx(1 + ratio * (old["spread"] - 1))
        assert new["rating"] == old["rating"]
        assert new["stroke_index"] == old["stroke_index"]
    for course in courses:
        rating = seed_rating(db, course["seed_id"])
        assert rating is not None
        stored = rows(
            db, "SELECT * FROM seed_ratings WHERE seed_id = ?", course["seed_id"]
        )[0]
        assert stored["slope"] == pytest.approx(rating.slope)
        assert stored["course_rating"] == course["course_rating"]
        assert stored["slope"] != pytest.approx(course["slope"])


def test_the_days_before_the_cut_over_keep_their_cards_and_results(db, played):
    kept = day_state(db, BEFORE)
    shown = index_row(db, played["ann_before"].public_id)
    assert correct(db) == [CUT_OVER]
    assert day_state(db, BEFORE) == kept
    now = index_row(db, played["ann_before"].public_id)
    assert now["index_before"] == shown["index_before"]
    # its step is scored again under the corrected slope
    assert now["differential"] != pytest.approx(shown["differential"])


def test_every_counted_round_is_stepped_under_the_corrected_slopes(db, played):
    correct(db)
    for key in ("ann_before", "bo_before", "ann_cut", "bo_cut"):
        row = index_row(db, played[key].public_id)
        assert row["rules_hash"] is not None
    row = index_row(db, played["ann_before"].public_id)
    seed = rows(
        db,
        "SELECT seed_id FROM daily_seeds WHERE day = ?",
        BEFORE,
    )[0]["seed_id"]
    rating = seed_rating(db, seed)
    assert rating is not None
    assert row["differential"] == pytest.approx(
        (row["adjusted_gross"] - rating.course_rating) / rating.slope
    )


def test_the_cut_over_days_cards_are_filled_again_from_the_corrected_index(db, played):
    correct(db)
    seed = rows(db, "SELECT seed_id FROM daily_seeds WHERE day = ?", CUT_OVER)[0][
        "seed_id"
    ]
    rating = seed_rating(db, seed)
    assert rating is not None
    for name in ("ann", "bo"):
        cut = index_row(db, played[f"{name}_cut"].public_id)
        before = index_row(db, played[f"{name}_before"].public_id)
        assert cut["index_before"] == pytest.approx(before["index_after"])
        card = rows(
            db,
            "SELECT * FROM daily_cards WHERE round_public_id = ?",
            played[f"{name}_cut"].public_id,
        )[0]
        assert card["index_used"] == pytest.approx(cut["index_before"])
        assert card["handicap"] == daily_handicap(
            cut["index_before"], rating, DAILY.allowance
        )
    assert (
        rows(db, "SELECT count(*) AS n FROM daily_results WHERE day = ?", CUT_OVER)[0][
            "n"
        ]
        == 2
    )


def test_other_rounds_from_the_cut_over_on_store_the_corrected_index(db, played):
    ann_shown = index_row(db, played["ann_free"].public_id)["index_before"]
    correct(db)
    assert index_row(db, played["ann_free"].public_id)["index_before"] == ann_shown
    bo_free = index_row(db, played["bo_free"].public_id)
    bo_before = index_row(db, played["bo_before"].public_id)
    assert bo_free["index_before"] == pytest.approx(bo_before["index_after"])


def test_the_correction_runs_once(db, played):
    assert correct(db) == [CUT_OVER]
    steps = rows(db, "SELECT * FROM round_indexes ORDER BY round_public_id")
    assert correct_slopes(db, RULES, from_day=CUT_OVER) is None
    assert rows(db, "SELECT * FROM round_indexes ORDER BY round_public_id") == steps


def test_a_restored_round_before_the_cut_over_comes_back_as_shown(db, played):
    kept = day_state(db, BEFORE)
    correct(db)
    # whatever the seed's stored ratings say now, the card keeps what it was shown
    with db.transaction() as conn:
        conn.execute(
            """
            UPDATE seed_hole_ratings SET rating = rating + 1
            WHERE seed_id = (SELECT seed_id FROM daily_seeds WHERE day = ?)
            """,
            (BEFORE,),
        )
    public_id = played["ann_before"].public_id
    user = played["ann_before"].user_id
    void_round(db, public_id, admin_id=user)
    restore_round(db, public_id, admin_id=user)
    assert day_state(db, BEFORE) == kept


def test_a_run_fitted_at_another_gamma_rates_new_seeds_at_the_parameters(db, seeds):
    with db.transaction() as conn:
        run_id = conn.execute("SELECT id FROM ratings_runs").fetchone()["id"]
        old = _load_run(conn, run_id)
        new = _load_run(conn, run_id, SLOPE_CORRECTION_GAMMA)
    catalog = checked_in_catalog()
    with db.transaction() as conn:
        slots = [
            sitedb.slot_from(catalog, *row)
            for row in conn.execute(
                """
                SELECT hole_id, transforms, data_hash, pin_index, par, distance,
                       wind_speed, wind_direction
                FROM seed_holes WHERE seed_id = ? ORDER BY position
                """,
                (seeds[4],),
            )
        ]
    was, now = rate_seed(old.model, slots), rate_seed(new.model, slots)
    ratio = SLOPE_CORRECTION_GAMMA / OLD_GAMMA
    assert now.course_rating == pytest.approx(was.course_rating)
    for a, b in zip(was.holes, now.holes, strict=True):
        assert b.spread == pytest.approx(1 + ratio * (a.spread - 1))
