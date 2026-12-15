"""'Live' indicator: a pulsing dot and a ticking timer while a Roblox session is running."""

from __future__ import annotations

import math
import tkinter as tk
from datetime import datetime, timezone

import customtkinter as ctk

from wrapped.stats.labels import format_duration
from wrapped.ui import animate, theme
from wrapped.ui.widgets.base import ThemedCanvas


class LivePill(ctk.CTkFrame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, fg_color=theme.CARD, border_color=theme.BORDER, border_width=1, corner_radius=20, height=40)
        self._dot = ThemedCanvas(self, bg_color=theme.CARD, width=14, height=14)
        self._dot.pack(side="left", padx=(14, 6), pady=13)
        self._label = ctk.CTkLabel(self, text="Not playing", font=theme.font(12, "bold"), text_color=theme.MUTED)
        self._label.pack(side="left", padx=(0, 16))
        self._live_since: datetime | None = None
        self._phase = 0.0
        self._ticks = 0
        self._pulse = animate.loop(self, 50, self._tick)
        self._draw_dot(0.0)

    def set_live(self, since: datetime | None) -> None:
        self._live_since = since
        self._update_label()

    def on_theme_change(self) -> None:
        self._dot.on_theme_change()

    def _update_label(self) -> None:
        if self._live_since is None:
            self._label.configure(text="Not playing", text_color=theme.MUTED)
        else:
            secs = (datetime.now(timezone.utc) - self._live_since).total_seconds()
            self._label.configure(text=f"Playing · {format_duration(max(0, secs))}", text_color=theme.TEXT)

    def _draw_dot(self, k: float) -> None:
        d = self._dot
        d.delete("all")
        if self._live_since is None:
            d.create_oval(3, 3, 11, 11, fill=theme.resolve(theme.MUTED), outline="")
            return
        lime = theme.resolve(theme.LIME)
        halo = theme.lerp_color(lime, theme.resolve(theme.CARD), 0.35 + 0.65 * k)
        r = 4 + 3 * k
        d.create_oval(7 - r, 7 - r, 7 + r, 7 + r, fill=halo, outline="")
        d.create_oval(4, 4, 10, 10, fill=lime, outline="")

    def _tick(self) -> None:
        self._phase += 0.12 if not animate.reduce_motion() else 0.0  # calm: a still dot
        self._draw_dot((math.sin(self._phase) + 1) / 2)
        self._ticks += 1
        if self._ticks % 20 == 0:  # 20 ticks x 50 ms = once a second
            self._update_label()
