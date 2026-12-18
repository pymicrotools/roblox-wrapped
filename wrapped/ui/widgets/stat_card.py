"""Small stat card: muted caps label on top, big tabular number below. Takes data in; never queries the DB."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from wrapped.ui import animate, theme
from wrapped.ui.widgets.base import Card, ThemedCanvas
from wrapped.ui.widgets.number import TabularText, number_font


class _Value(ThemedCanvas):
    """The number itself, drawn with equal-width digits."""

    def __init__(self, master: tk.Misc, size: int) -> None:
        super().__init__(master, bg_color=theme.CARD, height=int(size * 1.35))
        self._size = size
        self._text = "–"
        self._tab: TabularText | None = None
        self.bind("<Configure>", lambda _e: self.redraw())

    def set(self, text: str) -> None:
        self._text = text
        if self._tab is not None:
            self._tab.set(text)

    def redraw(self) -> None:
        self.delete("all")
        self._tab = TabularText(self, 0, 0, number_font(self._size), theme.resolve(theme.TEXT))
        self._tab.set(self._text)

    def on_theme_change(self) -> None:
        self._bg_color = theme.CARD
        super().on_theme_change()


class StatCard(Card):
    def __init__(self, master: tk.Misc, title: str) -> None:
        super().__init__(master)
        self.grid_columnconfigure(0, weight=1)
        self._title = ctk.CTkLabel(self, text=theme.caps(title), anchor="w", font=theme.font(10, "bold"), text_color=theme.MUTED)
        self._title.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 0))
        self._value = _Value(self, 28)
        self._value.grid(row=1, column=0, sticky="ew", padx=16, pady=(4, 0))
        self._sub = ctk.CTkLabel(self, text="", anchor="w", font=theme.font(11), text_color=theme.MUTED)
        self._sub.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 12))
        self.enable_hover()

    def set_text(self, value: str, sub: str = "") -> None:
        self._value.set(value)
        self._sub.configure(text=sub)

    def count_up(self, target: float, fmt: Callable[[float], str], sub: str = "", duration_ms: int = 600) -> None:
        """Animate the number from 0 to ``target`` (``fmt`` turns each step into text)."""
        self._sub.configure(text=sub)
        self._anim.cancel_all()
        self._anim.add(animate.tween(self, duration_ms, lambda p: self._value.set(fmt(target * p)), easing=animate.ease_out_cubic))
