"""Activity bar chart drawn on a canvas. Bars grow from 0 with a stagger; hover shows a tooltip."""

from __future__ import annotations

import tkinter as tk

from wrapped.stats.labels import format_duration
from wrapped.stats.periods import Series
from wrapped.ui import animate, theme
from wrapped.ui.widgets.base import ThemedCanvas, round_rect

PAD_L, PAD_R, PAD_T, PAD_B = 4, 4, 24, 26
BAR_MS = 400


class BarChart(ThemedCanvas):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg_color=theme.CARD, height=170)
        self._series: Series | None = None
        self._progress: list[float] = []
        self._hover: int | None = None
        self._anim = animate.AnimGroup()
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)

    # --- data ------------------------------------------------------------

    def set_series(self, series: Series, animate_bars: bool = True) -> None:
        self._anim.cancel_all()
        self._series = series
        n = len(series.buckets)
        self._hover = None
        if not animate_bars or n == 0:
            self._progress = [1.0] * n
            self.redraw()
            return
        self._progress = [0.0] * n
        stagger = min(30.0, 300.0 / max(1, n - 1))
        total = BAR_MS + stagger * (n - 1)

        def update(t: float) -> None:
            elapsed = t * total
            self._progress = [
                animate.ease_out_cubic(max(0.0, min(1.0, (elapsed - i * stagger) / BAR_MS))) for i in range(n)
            ]
            self.redraw()

        self._anim.add(animate.tween(self, int(total), update, easing=animate.linear))

    # --- drawing ---------------------------------------------------------

    def _geometry(self):
        w, h = self.winfo_width(), self.winfo_height()
        n = len(self._series.buckets) if self._series else 0
        plot_w = max(1, w - PAD_L - PAD_R)
        slot = plot_w / n if n else plot_w
        return w, h, n, slot, h - PAD_T - PAD_B

    def redraw(self) -> None:
        self.delete("all")
        s = self._series
        w, h, n, slot, plot_h = self._geometry()
        if s is None or n == 0 or w < 20:
            return
        base_y = PAD_T + plot_h
        border = theme.resolve(theme.BORDER)
        muted = theme.resolve(theme.MUTED)
        max_s = max((b.seconds for b in s.buckets), default=0.0)

        # faint guide lines
        for frac in (0.0, 0.5, 1.0):
            if max_s <= 0 and frac == 0.5:
                continue  # keep the middle clear for the "no play time" message
            y = base_y - plot_h * frac
            self.create_line(PAD_L, y, w - PAD_R, y, fill=border, dash=(2, 4) if frac else None)

        if max_s <= 0:
            self.create_text(w / 2, PAD_T + plot_h / 2, text="No play time here yet", fill=muted, font=theme.canvas_font(13))
        else:
            self.create_text(PAD_L, 8, text=format_duration(max_s), anchor="nw", fill=muted, font=theme.canvas_font(11))

        bar_w = max(3.0, slot * 0.62)
        for i, b in enumerate(s.buckets):
            cx = PAD_L + slot * (i + 0.5)
            if max_s > 0 and b.seconds > 0:
                height = max(4.0, plot_h * (b.seconds / max_s) * self._progress[i])
                is_top = b.seconds == max_s
                if is_top or i == self._hover:
                    color = theme.ACCENT  # the biggest bar (and whatever you point at) is yellow
                else:
                    color = theme.resolve(theme.NEUTRAL_BAR)
                round_rect(self, cx - bar_w / 2, base_y - height, cx + bar_w / 2, base_y, min(theme.R_SMALL, bar_w / 2), fill=color, outline="")
            else:
                # empty slot: a small dot on the baseline so the axis still reads
                self.create_oval(cx - 2, base_y - 2, cx + 2, base_y + 2, fill=border, outline="")
            if i % s.label_every == 0:
                self.create_text(cx, h - 12, text=b.label, fill=muted, font=theme.canvas_font(10))

        if self._hover is not None and 0 <= self._hover < n:
            self._draw_tooltip(self._hover, slot, base_y, plot_h, max_s)

    def _draw_tooltip(self, i: int, slot: float, base_y: float, plot_h: float, max_s: float) -> None:
        b = self._series.buckets[i]  # type: ignore[union-attr]
        w = self.winfo_width()
        cx = PAD_L + slot * (i + 0.5)
        top = base_y - (plot_h * (b.seconds / max_s) if max_s else 0)
        t = self.create_text(cx, max(14, top - 22), text=f"{b.title or b.label}  ·  {format_duration(b.seconds)}", fill=theme.resolve(theme.ON_INVERSE), font=theme.canvas_font(11, "bold"))
        x1, y1, x2, y2 = self.bbox(t)
        shift = max(0, 6 - (x1 - 8)) - max(0, (x2 + 8) - (w - 6))
        self.move(t, shift, 0)
        bg = round_rect(self, x1 - 8 + shift, y1 - 4, x2 + 8 + shift, y2 + 4, 6, fill=theme.resolve(theme.INVERSE), outline="")
        self.tag_lower(bg, t)

    # --- hover -----------------------------------------------------------

    def _on_motion(self, e: tk.Event) -> None:
        if not self._series or not self._series.buckets:
            return
        _w, _h, n, slot, _ph = self._geometry()
        i = int((e.x - PAD_L) // slot) if slot else None
        i = i if i is not None and 0 <= i < n else None
        if i != self._hover:
            self._hover = i
            self.redraw()
        self.configure(cursor="")

    def _on_leave(self, _e: tk.Event) -> None:
        if self._hover is not None:
            self._hover = None
            self.redraw()
