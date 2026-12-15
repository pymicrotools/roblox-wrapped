"""Selectable chips (wrap onto several lines) and gradient theme swatches."""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from collections.abc import Callable, Sequence

from PIL import ImageTk

from wrapped.cards.render import CardTheme
from wrapped.imaging import gradient
from wrapped.ui import theme
from wrapped.ui.widgets.base import ThemedCanvas, round_rect

CHIP_H = 32
GAP = 8


class ChipGroup(ThemedCanvas):
    """Pick one of several options. The selected chip is filled with the accent gradient."""

    def __init__(
        self,
        master: tk.Misc,
        options: Sequence[tuple[str, str]],  # (key, label)
        value: str,
        on_change: Callable[[str], None],
        bg_color: theme.Color = theme.CARD,
    ) -> None:
        super().__init__(master, bg_color=bg_color, height=CHIP_H)
        self._choices = list(options)
        self._value = value
        self._on_change = on_change
        self._hover: str | None = None
        self._boxes: list[tuple[str, int, int, int, int]] = []  # key, x0, y0, x1, y1
        self._photos: dict[int, ImageTk.PhotoImage] = {}
        self._measure = tkfont.Font(font=theme.canvas_font(12, "bold"))
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda _e: self._set_hover(None))

    @property
    def value(self) -> str:
        return self._value

    def set_value(self, key: str) -> None:
        self._value = key
        self.redraw()

    def _layout(self, width: int) -> int:
        self._boxes.clear()
        x = y = 0
        for key, label in self._choices:
            w = self._measure.measure(label) + 32
            if x and x + w > width:
                x, y = 0, y + CHIP_H + GAP
            self._boxes.append((key, x, y, x + w, y + CHIP_H))
            x += w + GAP
        return y + CHIP_H

    def redraw(self) -> None:
        self.delete("all")
        width = max(self.winfo_width(), 50)
        needed = self._layout(width)
        if int(self.cget("height")) != needed:
            self.configure(height=needed)  # the parent grows with the number of lines
        for (key, x0, y0, x1, y1), (_k, label) in zip(self._boxes, self._choices):
            w = x1 - x0
            if key == self._value:
                photo = self._photos.get(w) or self._photos.setdefault(
                    w, ImageTk.PhotoImage(gradient((w, CHIP_H), theme.GRADIENT_SHORT, 0, CHIP_H // 2))
                )
                self.create_image(x0, y0, image=photo, anchor="nw")
                color = "#FFFFFF"
            else:
                hovering = key == self._hover
                round_rect(
                    self, x0 + 1, y0 + 1, x1 - 1, y1 - 1, CHIP_H / 2,
                    fill=theme.resolve(theme.CARD_HOVER if hovering else theme.TRACK),
                    outline=theme.VIOLET if hovering else theme.resolve(theme.BORDER),
                )  # fmt: skip
                color = theme.resolve(theme.TEXT if hovering else theme.MUTED)
            self.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=label, fill=color, font=theme.canvas_font(12, "bold"))

    def _key_at(self, x: int, y: int) -> str | None:
        for key, x0, y0, x1, y1 in self._boxes:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return key
        return None

    def _click(self, e: tk.Event) -> None:
        key = self._key_at(e.x, e.y)
        if key and key != self._value:
            self._value = key
            self.redraw()
            self._on_change(key)

    def _motion(self, e: tk.Event) -> None:
        self._set_hover(self._key_at(e.x, e.y))

    def _set_hover(self, key: str | None) -> None:
        if key != self._hover:
            self._hover = key
            self.configure(cursor="pointinghand" if key else "")
            self.redraw()


class ThemeSwatches(ThemedCanvas):
    """A row of little gradient squares: one per card theme."""

    SIZE = 46
    GAP = 14

    def __init__(
        self,
        master: tk.Misc,
        themes: Sequence[CardTheme],
        value: str,
        on_change: Callable[[str], None],
        bg_color: theme.Color = theme.CARD,
    ) -> None:
        h = self.SIZE + 26
        super().__init__(master, bg_color=bg_color, height=h)
        self._themes = list(themes)
        self._value = value
        self._on_change = on_change
        self._hover: str | None = None
        self._photos = {
            t.key: ImageTk.PhotoImage(gradient((self.SIZE, self.SIZE), t.stops, 45, 14)) for t in self._themes
        }
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", lambda e: self._set_hover(self._key_at(e.x, e.y)))
        self.bind("<Leave>", lambda _e: self._set_hover(None))

    @property
    def value(self) -> str:
        return self._value

    def set_value(self, key: str) -> None:
        self._value = key
        self.redraw()

    def _x(self, i: int) -> int:
        return 4 + i * (self.SIZE + self.GAP)

    def _key_at(self, x: int, y: int) -> str | None:
        for i, t in enumerate(self._themes):
            if self._x(i) <= x <= self._x(i) + self.SIZE and 0 <= y <= self.SIZE + 6:
                return t.key
        return None

    def redraw(self) -> None:
        self.delete("all")
        for i, t in enumerate(self._themes):
            x = self._x(i)
            selected, hovering = t.key == self._value, t.key == self._hover
            if selected:  # white ring around the chosen theme
                round_rect(self, x - 4, 0, x + self.SIZE + 4, self.SIZE + 8, 18, fill="", outline=theme.resolve(theme.TEXT), width=2)
            self.create_image(x, 4, image=self._photos[t.key], anchor="nw")
            color = theme.TEXT if selected or hovering else theme.MUTED
            self.create_text(x + self.SIZE / 2, self.SIZE + 20, text=t.name, fill=theme.resolve(color), font=theme.canvas_font(10, "bold" if selected else "normal"))

    def _click(self, e: tk.Event) -> None:
        key = self._key_at(e.x, e.y)
        if key and key != self._value:
            self._value = key
            self.redraw()
            self._on_change(key)

    def _set_hover(self, key: str | None) -> None:
        if key != self._hover:
            self._hover = key
            self.configure(cursor="pointinghand" if key else "")
            self.redraw()
