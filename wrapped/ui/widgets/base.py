"""Shared building blocks: themed canvas, rounded rectangles, cards, hover helpers."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from wrapped.ui import animate, theme


class ThemedCanvas(tk.Canvas):
    """A Tk canvas that follows light/dark mode (plain canvases can't take tuples).

    The app calls ``on_theme_change()`` when the appearance flips; subclasses
    implement ``redraw()``.
    """

    def __init__(self, master: tk.Misc, bg_color: theme.Color, **kw) -> None:
        self._bg_color = bg_color
        super().__init__(master, bg=theme.resolve(bg_color), highlightthickness=0, bd=0, **kw)

    def on_theme_change(self) -> None:
        self.configure(bg=theme.resolve(self._bg_color))
        self.redraw()

    def redraw(self) -> None:  # pragma: no cover - overridden
        pass


def round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kw) -> int:
    """Rounded rectangle on a canvas (Tk has none built in)."""
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]  # fmt: skip
    return canvas.create_polygon(pts, smooth=True, **kw)


def walk(widget: tk.Misc):
    """Yield a widget and all of its descendants."""
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def bind_hover(
    widget: tk.Misc,
    on_enter: Callable[[], None],
    on_leave: Callable[[], None],
    cursor: str | None = None,
) -> None:
    """Hover for a widget AND everything inside it, without flicker.

    Moving between child widgets fires Leave on the parent, so on Leave we check
    where the pointer really is before deciding it left.
    """
    state = {"inside": False}

    def inside() -> bool:
        try:
            x, y = widget.winfo_pointerxy()
            wx, wy = widget.winfo_rootx(), widget.winfo_rooty()
            return wx <= x < wx + widget.winfo_width() and wy <= y < wy + widget.winfo_height()
        except tk.TclError:
            return False

    def enter(_e=None) -> None:
        if not state["inside"]:
            state["inside"] = True
            on_enter()

    def leave(_e=None) -> None:
        def check() -> None:
            if state["inside"] and not inside():
                state["inside"] = False
                on_leave()

        widget.after(20, check)

    for w in walk(widget):
        w.bind("<Enter>", enter, add="+")
        w.bind("<Leave>", leave, add="+")
        if cursor:
            try:
                w.configure(cursor=cursor)
            except tk.TclError:
                pass


class Card(ctk.CTkFrame):
    """Rounded surface with a subtle border. The basic building block of the dashboard."""

    def __init__(self, master: tk.Misc, **kw) -> None:
        kw.setdefault("fg_color", theme.CARD)
        kw.setdefault("border_color", theme.BORDER)
        kw.setdefault("border_width", 1)
        kw.setdefault("corner_radius", theme.R_CARD)
        super().__init__(master, **kw)
        self._anim = animate.AnimGroup()

    def fade_in(self, delay_ms: int = 0, duration_ms: int = 450) -> None:
        """Tk can't fade widgets, so blend the card surface from the page color up."""

        def update(p: float) -> None:
            self.configure(
                fg_color=theme.lerp_tuple(theme.BG, theme.CARD, p),
                border_color=theme.lerp_tuple(theme.BG, theme.BORDER, p),
            )

        def done() -> None:
            self.configure(fg_color=theme.CARD, border_color=theme.BORDER)

        update(0.0)
        self._anim.add(animate.tween(self, duration_ms, update, on_done=done, delay_ms=delay_ms))

    def enable_hover(self) -> None:
        """Lift on hover: the border glows violet and the surface lightens a step."""
        glow = (theme.VIOLET, theme.VIOLET)

        def to(target: float) -> None:
            self._hover_target = target
            self._anim.add(
                animate.tween(
                    self,
                    160,
                    lambda p: self.configure(
                        fg_color=theme.lerp_tuple(theme.CARD, theme.CARD_HOVER, p if target else 1 - p),
                        border_color=theme.lerp_tuple(theme.BORDER, glow, (p if target else 1 - p) * 0.9),
                    ),
                )
            )

        bind_hover(self, lambda: to(1), lambda: to(0))
