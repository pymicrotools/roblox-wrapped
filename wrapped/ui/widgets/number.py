"""Big numbers with tabular digits.

Every digit gets the same width, so a count-up (0 -> 47h 12m) never jiggles.
Tk can't switch on a font's "tabular figures", so each character is placed by hand.
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont

from wrapped.ui import theme


class TabularText:
    """Draws ``text`` on a canvas with equal-width digits. Call ``set()`` as often as you like."""

    def __init__(self, canvas: tk.Canvas, x: float, y: float, font: tuple[str, int, str], fill: str, anchor: str = "nw") -> None:
        self._c = canvas
        self._x, self._y, self._fill, self._anchor = x, y, fill, anchor
        self._font = font
        self._measure = tkfont.Font(font=font)
        self._cell = max(self._measure.measure(d) for d in "0123456789")
        self._tag = f"tab{id(self)}"
        self._text = ""

    def set(self, text: str) -> None:
        self._text = text
        self._c.delete(self._tag)
        x = self._x
        # Anchors we use: "nw" (left) and "ne" (right-aligned).
        if self._anchor == "ne":
            x -= self.width(text)
        for ch in text:
            if ch.isdigit():
                self._c.create_text(x + self._cell / 2, self._y, text=ch, anchor="n", fill=self._fill, font=self._font, tags=self._tag)
                x += self._cell
            else:
                self._c.create_text(x, self._y, text=ch, anchor="nw", fill=self._fill, font=self._font, tags=self._tag)
                x += self._measure.measure(ch)

    def width(self, text: str | None = None) -> int:
        t = self._text if text is None else text
        return sum(self._cell if ch.isdigit() else self._measure.measure(ch) for ch in t)

    def recolor(self, fill: str) -> None:
        self._fill = fill
        self._c.itemconfigure(self._tag, fill=fill)

    @property
    def text(self) -> str:
        return self._text


def number_font(size: int) -> tuple[str, int, str]:
    return theme.canvas_font(size, "bold")
