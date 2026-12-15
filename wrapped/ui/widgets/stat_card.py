"""Small stat card: muted label on top, big value below. Takes data in; never queries the DB."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from wrapped.ui import animate, theme
from wrapped.ui.widgets.base import Card


class StatCard(Card):
    def __init__(self, master: tk.Misc, title: str, accent: theme.Color = theme.TEXT) -> None:
        super().__init__(master, corner_radius=theme.R_CARD - 4)
        self.grid_columnconfigure(0, weight=1)
        self._title = ctk.CTkLabel(self, text=title.upper(), anchor="w", font=theme.font(11, "bold"), text_color=theme.MUTED)
        self._title.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 0))
        self._value = ctk.CTkLabel(self, text="–", anchor="w", font=theme.font(26, "bold"), text_color=accent)
        self._value.grid(row=1, column=0, sticky="ew", padx=16, pady=(2, 0))
        self._sub = ctk.CTkLabel(self, text="", anchor="w", font=theme.font(11), text_color=theme.MUTED)
        self._sub.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 12))
        self.enable_hover()

    def set_text(self, value: str, sub: str = "") -> None:
        self._value.configure(text=value)
        self._sub.configure(text=sub)

    def count_up(self, target: float, fmt: Callable[[float], str], sub: str = "", duration_ms: int = 800) -> None:
        """Animate the number from 0 to ``target`` (``fmt`` turns each step into text)."""
        self._sub.configure(text=sub)
        self._anim.cancel_all()
        self._anim.add(
            animate.tween(self, duration_ms, lambda p: self._value.configure(text=fmt(target * p)), easing=animate.ease_out_cubic)
        )
