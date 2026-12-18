"""The hero card: label, one huge tabular number (count-up) and a small delta line."""

from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Callable

from wrapped.ui import animate, theme
from wrapped.ui.widgets.base import ThemedCanvas, round_rect
from wrapped.ui.widgets.number import TabularText, number_font

HEIGHT = 200
MARGIN = 28


class HeroCard(ThemedCanvas):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg_color=theme.BG, height=HEIGHT)
        self._anim = animate.AnimGroup()

        # What is shown (set through the methods below, drawn by redraw()).
        self._title = ""
        self._number = "0m"
        self._number_size = 64
        self._sub = ""
        self._chip: tuple[str, str] | None = None  # (text, kind: up|down|flat)
        self._label: str | None = None
        self._loading = True
        self._pulse: animate.Tween | None = None
        self._pulse_t = 0.0
        self._big: TabularText | None = None

        self.bind("<Configure>", lambda _e: self.redraw())

    # --- public API -----------------------------------------------------

    def set_loading(self) -> None:
        self._loading = True
        self._pulse = self._pulse or animate.loop(self, 40, self._pulse_step)
        self.redraw()

    def show(
        self,
        title: str,
        number: str,
        sub: str,
        chip: tuple[str, str] | None = None,
        label: str | None = None,
        number_size: int = 64,
    ) -> None:
        self._loading = False
        if self._pulse:
            self._pulse.cancel()
            self._pulse = None
        self._title, self._number, self._sub = title, number, sub
        self._chip, self._label, self._number_size = chip, label, number_size
        self.redraw()

    def count_up(self, seconds: float, fmt: Callable[[float], str], duration_ms: int = 700) -> None:
        """Tick the big number from 0 up to ``seconds``."""
        self._anim.cancel_all()

        def update(p: float) -> None:
            self._number = fmt(seconds * p)  # remembered, so a redraw never resets it to 0
            if self._big is not None:
                self._big.set(self._number)

        self._anim.add(animate.tween(self, duration_ms, update, easing=animate.ease_out_cubic))

    # --- drawing --------------------------------------------------------

    def redraw(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10 or h < 10:
            return
        res = theme.resolve
        round_rect(self, 1, 1, w - 1, h - 1, theme.R_CARD, fill=res(theme.CARD), outline=res(theme.BORDER), width=1)

        if self._loading:
            self._draw_skeleton()
            return

        self.create_text(MARGIN, 26, text=theme.caps(self._title), anchor="nw", fill=res(theme.MUTED), font=theme.canvas_font(11, "bold"))
        self._big = TabularText(self, MARGIN, 48, number_font(self._number_size), res(theme.ACCENT_INK))
        self._big.set(self._number)
        self.create_text(MARGIN, 48 + int(self._number_size * 1.3), text=self._sub, anchor="nw", fill=res(theme.MUTED), font=theme.canvas_font(14))

        if self._chip:
            text, kind = self._chip
            color = {"up": theme.POS, "down": theme.NEG}.get(kind, theme.MUTED)
            self.create_text(MARGIN, h - 22, text=text, anchor="sw", fill=res(color), font=theme.canvas_font(13, "bold"))
        if self._label:
            t = self.create_text(w - MARGIN - 12, 30, text=self._label, anchor="ne", fill=res(theme.TEXT), font=theme.canvas_font(13, "bold"))
            x1, y1, x2, y2 = self.bbox(t)
            box = round_rect(self, x1 - 12, y1 - 6, x2 + 12, y2 + 6, theme.R_BUTTON, fill=res(theme.CARD_HOVER), outline=res(theme.BORDER), width=1)
            self.tag_lower(box, t)

    # --- skeleton shimmer -------------------------------------------------

    def _pulse_step(self) -> None:
        self._pulse_t += 0.0 if animate.reduce_motion() else 0.09
        if self._loading:
            self.redraw()

    def _draw_skeleton(self) -> None:
        k = (math.sin(self._pulse_t) + 1) / 2
        color = theme.resolve(theme.lerp_tuple(theme.SKELETON_A, theme.SKELETON_B, k))
        round_rect(self, MARGIN, 28, MARGIN + 110, 42, 6, fill=color, outline="")
        round_rect(self, MARGIN, 62, MARGIN + 300, 126, 10, fill=color, outline="")
        round_rect(self, MARGIN, 146, MARGIN + 220, 162, 6, fill=color, outline="")
