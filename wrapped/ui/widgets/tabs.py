"""Time tabs with a flat yellow marker that GLIDES to the selected tab.

Drawn on one canvas so the pill sits UNDER the text (separate label widgets
would paint their own background over the pill and hide it).
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence

from wrapped.ui import animate, theme
from wrapped.ui.widgets.base import ThemedCanvas, round_rect

TAB_W = 92
TAB_H = 32
PAD = 4


class SlidingTabs(ThemedCanvas):
    def __init__(self, master: tk.Misc, labels: Sequence[str], on_select: Callable[[int], None]) -> None:
        self._labels = list(labels)
        n = len(self._labels)
        super().__init__(master, bg_color=theme.BG, width=TAB_W * n + PAD * 2, height=TAB_H + PAD * 2)
        self._on_select = on_select
        self._index = 0
        self._hover: int | None = None
        self._pill_x = float(PAD)
        self._anim = animate.AnimGroup()
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.redraw()

    # --- drawing ----------------------------------------------------------

    def redraw(self) -> None:
        self.delete("all")
        w, h = int(self.cget("width")), int(self.cget("height"))
        round_rect(
            self, 1, 1, w - 1, h - 1, theme.R_BUTTON + 2,
            fill=theme.resolve(theme.CARD), outline=theme.resolve(theme.BORDER), width=1,
        )  # fmt: skip
        px = round(self._pill_x)
        round_rect(self, px, PAD, px + TAB_W, PAD + TAB_H, theme.R_BUTTON, fill=theme.ACCENT, outline="")
        for i, text in enumerate(self._labels):
            # The text turns dark once the marker is mostly underneath it.
            near = abs(self._pill_x - (PAD + i * TAB_W)) < TAB_W * 0.5
            if near:
                color = theme.ON_ACCENT
            elif i == self._hover:
                color = theme.resolve(theme.TEXT)
            else:
                color = theme.resolve(theme.MUTED)
            self.create_text(PAD + i * TAB_W + TAB_W / 2, h / 2, text=text, fill=color, font=theme.canvas_font(13, "bold"))

    # --- input ------------------------------------------------------------

    def _tab_at(self, x: int) -> int | None:
        i = (x - PAD) // TAB_W
        return int(i) if 0 <= i < len(self._labels) else None

    def _on_click(self, e: tk.Event) -> None:
        i = self._tab_at(e.x)
        if i is not None:
            self.select(i, notify=True)

    def _on_motion(self, e: tk.Event) -> None:
        i = self._tab_at(e.x)
        self.configure(cursor="pointinghand" if i is not None else "")
        if i != self._hover:
            self._hover = i
            self.redraw()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hover = None
        self.configure(cursor="")
        self.redraw()

    # --- selection --------------------------------------------------------

    def select(self, index: int, notify: bool = False, animate_pill: bool = True) -> None:
        if index == self._index:
            return
        old_x, new_x = self._pill_x, float(PAD + index * TAB_W)
        self._index = index
        self._anim.cancel_all()

        def update(p: float) -> None:
            self._pill_x = animate.lerp(old_x, new_x, p)
            self.redraw()

        if animate_pill:
            self._anim.add(animate.tween(self, 260, update, easing=animate.ease_out_cubic))
        else:
            update(1.0)
        if notify:
            self._on_select(index)

    @property
    def index(self) -> int:
        return self._index
