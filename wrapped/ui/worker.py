"""Run slow work (log scanning, web requests, stats) off the main thread.

Tk is NOT thread-safe, and on macOS touching widgets from another thread can
crash the app. So: jobs run in a thread pool, and their results are put on a
queue that the main thread empties every 50 ms with ``after``.

Jobs must open their OWN database connection (SQLite connections can't be
shared between threads) and must never touch widgets.
"""

from __future__ import annotations

import logging
import queue
import tkinter as tk
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

log = logging.getLogger(__name__)


class Worker:
    def __init__(self, root: tk.Misc, max_workers: int = 2) -> None:
        self._root = root
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="wrapped")
        self._results: queue.Queue[tuple[Callable[..., None], tuple[Any, ...]]] = queue.Queue()
        self._closed = False
        self._root.after(50, self._poll)

    def submit(
        self,
        job: Callable[[], Any],
        on_done: Callable[[Any], None],
        on_error: Callable[[Exception], None] | None = None,
    ) -> None:
        """Run ``job()`` in the background, then ``on_done(result)`` on the main thread."""

        def run() -> None:
            try:
                result = job()
            except Exception as e:  # noqa: BLE001 - friendly handling happens in on_error
                log.exception("Background job failed")
                self._results.put((on_error or (lambda _e: None), (e,)))
            else:
                self._results.put((on_done, (result,)))

        if not self._closed:
            self._pool.submit(run)

    def _poll(self) -> None:
        try:
            while True:
                fn, args = self._results.get_nowait()
                try:
                    fn(*args)
                except tk.TclError:
                    pass  # the widget was destroyed while the job ran
                except Exception:  # noqa: BLE001
                    log.exception("UI callback failed")
        except queue.Empty:
            pass
        if not self._closed:
            try:
                self._root.after(50, self._poll)
            except tk.TclError:
                pass

    def close(self) -> None:
        self._closed = True
        self._pool.shutdown(wait=False, cancel_futures=True)
