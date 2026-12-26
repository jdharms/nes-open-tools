"""Rendering queued seeds' yardage books in the background."""

import threading
import time

import pytest

from golf.randomizer.catalog import Catalog
from golf.randomizer.curation import CurationSnapshot
from golf.randomizer.generate import generate
from golf.randomizer.manifest import Settings
from golf.rendering.hole_renders import HoleRender, HoleRenders
from server.db import Database
from server.prerender import BookPrerenderer
from server.seeds import load_seed_holes
from tests.stored_seeds import store_seed


class RecordingRenders(HoleRenders):
    """Records what it is asked for instead of rendering. Each hole waits for `gate`."""

    def __init__(self, output_dir):
        super().__init__(output_dir)
        self.asked: list[tuple[str, int]] = []
        self.started = threading.Event()
        self.gate = threading.Event()
        self.gate.set()
        self.failures = 0

    def ensure(self, content_hash, pin, hole) -> HoleRender:
        self.started.set()
        assert self.gate.wait(10)
        if self.failures:
            self.failures -= 1
            raise OSError("disk full")
        self.asked.append((content_hash, pin))
        return HoleRender("", "", "", 0, 0)


def wait_until(done) -> None:
    deadline = time.monotonic() + 10
    while not done():
        assert time.monotonic() < deadline
        time.sleep(0.005)


@pytest.fixture
def db():
    database = Database(":memory:")
    database.migrate()
    yield database
    database.close()


@pytest.fixture(scope="module")
def manifest():
    return generate(
        Catalog.load(), CurationSnapshot.load(), Settings(prng_seed="prerender")
    )


@pytest.fixture
def renders(tmp_path) -> RecordingRenders:
    return RecordingRenders(tmp_path)


@pytest.fixture
def prerenderer(db, renders):
    made = BookPrerenderer(db, renders, pause=0)
    made.start()
    yield made
    renders.gate.set()
    made.stop()


def pins(db: Database, seed_id: str) -> list[tuple[str, int]]:
    return [(hole.data_hash, hole.pin_index) for hole in load_seed_holes(db, seed_id)]


def test_queued_seeds_render_every_hole_at_its_pin_in_order(
    db, manifest, renders, prerenderer
):
    first, second = store_seed(db, manifest), store_seed(db, manifest)
    prerenderer.add(first)
    prerenderer.add(second)
    expected = pins(db, first) + pins(db, second)
    wait_until(lambda: len(renders.asked) == len(expected))
    assert renders.asked == expected


def test_a_failed_book_is_logged_and_the_next_still_renders(
    db, manifest, renders, prerenderer, caplog
):
    renders.failures = 1
    broken, fine = store_seed(db, manifest), store_seed(db, manifest)
    prerenderer.add(broken)
    prerenderer.add(fine)
    wait_until(lambda: len(renders.asked) == 18)
    assert renders.asked == pins(db, fine)
    assert f"prerendering the book of seed {broken} failed" in caplog.text


def test_stopping_ends_after_the_hole_in_progress_and_drops_the_queue(
    db, manifest, renders
):
    prerenderer = BookPrerenderer(db, renders, pause=0)
    renders.gate.clear()
    prerenderer.start()
    prerenderer.add(store_seed(db, manifest))
    prerenderer.add(store_seed(db, manifest))
    assert renders.started.wait(10)
    stopper = threading.Thread(target=prerenderer.stop)
    stopper.start()
    wait_until(prerenderer._stop.is_set)
    renders.gate.set()
    stopper.join(10)
    assert not stopper.is_alive()
    assert len(renders.asked) == 1
