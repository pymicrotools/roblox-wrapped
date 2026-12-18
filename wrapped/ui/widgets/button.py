"""Flat 8px buttons with hover and press feedback (the default CTk button look is banned)."""

from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Callable

from wrapped.ui import theme
from wrapped.ui.widgets.base import ThemedCanvas, round_rect


class PillButton(ThemedCanvas):
    """kind="primary": yellow accent.  "secondary": quiet outline.  "danger": red outline.

    (Name kept from the old design; the shape is now a soft rectangle.)
    """

    def __init__(
        self,
        master: tk.Misc,
        text: str,
        command: Callable[[], None],
        kind: str = "primary",
        width: int = 170,
        height: int = 44,
        bg_color: theme.Color = theme.CARD,
    ) -> None:
        super().__init__(master, bg_color=bg_color, width=width, height=height)
        self._text, self._command, self._kind = text, command, kind
        self._bw, self._bh = width, height
        self._hover = self._pressed = False
        self._enabled = True
        self.bind("<Enter>", lambda _e: self._set(hover=True))
        self.bind("<Leave>", lambda _e: self._set(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda _e: self._set(pressed=True))
        self.bind("<ButtonRelease-1>", self._on_release)
        self._apply_cursor()
        self.redraw()

    # --- public ---------------------------------------------------------

    def set_text(self, text: str) -> None:
        self._text = text
        self.redraw()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self._hover = self._pressed = False
        self._apply_cursor()
        self.redraw()

    # --- internals ------------------------------------------------------

    def _apply_cursor(self) -> None:
        self.configure(cursor="pointinghand" if self._enabled else "")

    def _set(self, hover: bool | None = None, pressed: bool | None = None) -> None:
        if not self._enabled:
            return
        if hover is not None:
            self._hover = hover
        if pressed is not None:
            self._pressed = pressed
        self.redraw()

    def _on_release(self, e: tk.Event) -> None:
        was_pressed = self._pressed
        self._set(pressed=False)
        if was_pressed and self._enabled and 0 <= e.x <= self._bw and 0 <= e.y <= self._bh:
            self._command()

    def redraw(self) -> None:
        self.delete("all")
        w, h, r = self._bw, self._bh, theme.R_BUTTON
        res = theme.resolve
        if self._kind == "primary":
            if self._enabled:
                fill = theme.ACCENT_PRESS if self._pressed else theme.ACCENT_HOVER if self._hover else theme.ACCENT
                round_rect(self, 0, 0, w, h, r, fill=fill, outline="")
                color = theme.ON_ACCENT
            else:
                round_rect(self, 0, 0, w, h, r, fill=res(theme.TRACK), outline="")
                color = res(theme.MUTED)
        elif self._kind == "danger":
            hot = self._hover and self._enabled
            round_rect(
                self, 1, 1, w - 1, h - 1, r,
                fill=res(theme.NEG) if hot else res(theme.CARD), outline=res(theme.NEG), width=1,
            )  # fmt: skip
            color = theme.ON_NEG if hot else res(theme.NEG if self._enabled else theme.MUTED)
        else:
            lit = self._hover and self._enabled
            fill = theme.TRACK if self._pressed else theme.CARD_HOVER if lit else theme.CARD
            border = theme.BORDER_HOVER if lit else theme.BORDER
            round_rect(self, 1, 1, w - 1, h - 1, r, fill=res(fill), outline=res(border), width=1)
            color = res(theme.TEXT if self._enabled else theme.MUTED)
        self.create_text(w / 2, h / 2 + (1 if self._pressed else 0), text=self._text, fill=color, font=theme.canvas_font(14, "bold"))


class IconButton(ThemedCanvas):
    """Square button with a little gear drawn on it (icon fonts are unreliable in Tk on macOS)."""

    def __init__(self, master: tk.Misc, command: Callable[[], None], size: int = 40, bg_color: theme.Color = theme.BG) -> None:
        super().__init__(master, bg_color=bg_color, width=size, height=size)
        self._command, self._size = command, size
        self._hover = self._pressed = False
        self.configure(cursor="pointinghand")
        self.bind("<Enter>", lambda _e: self._set(hover=True))
        self.bind("<Leave>", lambda _e: self._set(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda _e: self._set(pressed=True))
        self.bind("<ButtonRelease-1>", self._release)
        self.redraw()

    def _set(self, hover: bool | None = None, pressed: bool | None = None) -> None:
        if hover is not None:
            self._hover = hover
        if pressed is not None:
            self._pressed = pressed
        self.redraw()

    def _release(self, e: tk.Event) -> None:
        was = self._pressed
        self._set(pressed=False)
        if was and 0 <= e.x <= self._size and 0 <= e.y <= self._size:
            self._command()

    def redraw(self) -> None:
        self.delete("all")
        s = self._size
        fill = theme.TRACK if self._pressed else (theme.CARD_HOVER if self._hover else theme.CARD)
        border = theme.BORDER_HOVER if self._hover else theme.BORDER
        round_rect(self, 1, 1, s - 1, s - 1, theme.R_BUTTON, fill=theme.resolve(fill), outline=theme.resolve(border), width=1)
        ink = theme.resolve(theme.TEXT if self._hover else theme.MUTED)
        cx = cy = s / 2
        outer, body = s * 0.27, s * 0.20
        pts: list[float] = []
        for k in range(8):  # 8 teeth
            a = math.radians(k * 45)
            for r, da in ((body, -17), (outer, -11), (outer, 11), (body, 17)):
                ang = a + math.radians(da)
                pts += [cx + r * math.cos(ang), cy + r * math.sin(ang)]
        self.create_polygon(pts, fill=ink, outline=ink)
        hole = s * 0.09
        self.create_oval(cx - hole, cy - hole, cx + hole, cy + hole, fill=theme.resolve(fill), outline="")
