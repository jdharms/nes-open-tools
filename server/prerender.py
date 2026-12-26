"""Rendering seeds' yardage books in the background, before anyone opens them (ADR 0054).

`BookPrerenderer` is one thread and a queue of seed ids. The site queues each seed once it
is stored: `/generate` and `/mystery` from their route, and a daily from the rollover. The
thread renders what the seed's book would (`render_hole` in `server/yardage_book.py`) into
the same cache.

Nothing depends on it. The queue is in memory, so a restart drops what is waiting, and a
book renders whatever its holes still lack when it is opened.
"""

import logging
import queue
import threading
import time

from golf.rendering.hole_renders import HoleRenders

from .db import Database
from .seeds import load_seed_holes
from .yardage_book import render_hole

log = logging.getLogger(__name__)

#: seconds the thread waits after each hole. Rendering holds the interpreter lock much of
#: the time, so without a pause every request would slow down until a book is done.
PRERENDER_PAUSE = 0.05


class BookPrerenderer:
    def __init__(
        self, db: Database, renders: HoleRenders, pause: float = PRERENDER_PAUSE
    ):
        self._db = db
        self._renders = renders
        self._pause = pause
        #: seed ids to render; None wakes the thread to stop
        self._queue: queue.SimpleQueue[str | None] = queue.SimpleQueue()
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="prerender-books", daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        """End the thread after the hole in progress, dropping what is queued."""
        self._stop.set()
        self._queue.put(None)
        self._thread.join()

    def add(self, seed_id: str) -> None:
        """Queue a stored seed's book. Returns at once."""
        self._queue.put(seed_id)

    def _run(self) -> None:
        while (seed_id := self._queue.get()) is not None and not self._stop.is_set():
            started = time.perf_counter()
            try:
                finished = self._render(seed_id)
            except Exception:
                # the book tries again when it is opened
                log.exception("prerendering the book of seed %s failed", seed_id)
                continue
            if finished:
                log.info(
                    "prerendered the book of seed %s in %.1f s",
                    seed_id,
                    time.perf_counter() - started,
                )

    def _render(self, seed_id: str) -> bool:
        """Render the seed's book a hole at a time; False when stopped partway."""
        for hole in load_seed_holes(self._db, seed_id):
            if self._stop.is_set():
                return False
            render_hole(self._db, self._renders, hole)
            self._stop.wait(self._pause)
        return True
