"""One small tween engine used by the whole UI.

* ``tween`` calls ``on_update(progress 0..1)`` about 60 times a second using real
  elapsed time (so slow frames never make animations run long).
* Everything is cancellable. Views keep an ``AnimGroup`` and call ``cancel_all()``
  when they hide/rebuild, so no ``after`` loops leak onto destroyed widgets.
* "Reduce motion": ``set_reduce_motion(True)`` makes every animation jump
  straight to its end.
"""

from __future__ import annotations

import time
import tkinter as tk
from collections.abc import Callable

FRAME_MS = 16
_reduce_motion = False


def set_reduce_motion(on: bool) -> None:
    global _reduce_motion
    _reduce_motion = on


def reduce_motion() -> bool:
    return _reduce_motion


# --- easing ----------------------------------------------------------------


def linear(t: float) -> float:
    return t


def ease_out_cubic(t: float) -> float:
    return 1 - (1 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    return 4 * t**3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_out_back(t: float, s: float = 1.70158) -> float:
    return 1 + (s + 1) * (t - 1) ** 3 + s * (t - 1) ** 2


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


# --- tween -----------------------------------------------------------------


class Tween:
    """Handle for a running animation. Call ``cancel()`` to stop it."""

    def __init__(self) -> None:
        self._after_id: str | None = None
        self.cancelled = False
        self.finished = False
        self._widget: tk.Misc | None = None

    def cancel(self) -> None:
        self.cancelled = True
        if self._after_id is not None and self._widget is not None:
            try:
                self._widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
        self._after_id = None


def tween(
    widget: tk.Misc,
    duration_ms: int,
    on_update: Callable[[float], None],
    easing: Callable[[float], float] = ease_out_cubic,
    on_done: Callable[[], None] | None = None,
    delay_ms: int = 0,
) -> Tween:
    """Animate progress 0 -> 1. Stops quietly if ``widget`` is destroyed."""
    tw = Tween()
    tw._widget = widget

    def finish() -> None:
        tw.finished = True
        if on_done:
            on_done()

    if _reduce_motion or duration_ms <= 0:
        on_update(easing(1.0))
        finish()
        return tw

    started = 0.0

    def step() -> None:
        tw._after_id = None
        if tw.cancelled:
            return
        try:
            if not widget.winfo_exists():
                return
            p = min(1.0, (time.perf_counter() - started) / (duration_ms / 1000))
            on_update(easing(p))
            if p >= 1.0:
                finish()
            else:
                tw._after_id = widget.after(FRAME_MS, step)
        except tk.TclError:  # widget destroyed mid-animation
            tw.cancelled = True

    def begin() -> None:
        nonlocal started
        tw._after_id = None
        if tw.cancelled:
            return
        started = time.perf_counter()
        step()

    try:
        tw._after_id = widget.after(max(0, delay_ms), begin)
    except tk.TclError:
        tw.cancelled = True
    return tw


def loop(widget: tk.Misc, interval_ms: int, fn: Callable[[], None]) -> Tween:
    """Call ``fn`` every ``interval_ms`` until cancelled (pulses, live timers)."""
    handle = Tween()
    handle._widget = widget

    def tick() -> None:
        handle._after_id = None
        if handle.cancelled:
            return
        try:
            if not widget.winfo_exists():
                return
            fn()
            handle._after_id = widget.after(interval_ms, tick)
        except tk.TclError:
            handle.cancelled = True

    try:
        handle._after_id = widget.after(interval_ms, tick)
    except tk.TclError:
        handle.cancelled = True
    return handle


class AnimGroup:
    """Collects tweens so a view can cancel them all at once."""

    def __init__(self) -> None:
        self._items: list[Tween] = []

    def add(self, t: Tween) -> Tween:
        self._items = [i for i in self._items if not (i.finished or i.cancelled)]
        self._items.append(t)
        return t

    def cancel_all(self) -> None:
        for t in self._items:
            t.cancel()
        self._items.clear()
