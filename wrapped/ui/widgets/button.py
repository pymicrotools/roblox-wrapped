"""Pill buttons with hover glow and press feedback (the default CTk button look is banned)."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from PIL import Image, ImageTk

from wrapped.imaging import gradient
from wrapped.ui import theme
from wrapped.ui.widgets.base import ThemedCanvas, round_rect


class PillButton(ThemedCanvas):
    """kind="primary": gradient fill.  "secondary": quiet outlined pill.  "danger": coral outline."""

    def __init__(
        self,
        master: tk.Misc,
        text: str,
        command: Callable[[], None],
        kind: str = "primary",
        width: int = 170,
        height: int = 46,
        bg_color: theme.Color = theme.CARD,
    ) -> None:
        super().__init__(master, bg_color=bg_color, width=width, height=height)
        self._text, self._command, self._kind = text, command, kind
        self._bw, self._bh = width, height
        self._hover = self._pressed = False
        self._enabled = True
        base = gradient((width, height), theme.GRADIENT, 0, height // 2)
        glow = Image.blend(base, Image.new("RGBA", base.size, (255, 255, 255, 255)), 0.16)
        glow.putalpha(base.getchannel("A"))
        dim = Image.blend(base, Image.new("RGBA", base.size, (0, 0, 0, 255)), 0.22)
        dim.putalpha(base.getchannel("A"))
        self._imgs = {n: ImageTk.PhotoImage(im) for n, im in (("base", base), ("hover", glow), ("press", dim))}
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
        w, h = self._bw, self._bh
        if self._kind == "primary":
            if self._enabled:
                key = "press" if self._pressed else "hover" if self._hover else "base"
                self.create_image(0, 0, image=self._imgs[key], anchor="nw")
                color = "#FFFFFF"
            else:
                round_rect(self, 1, 1, w - 1, h - 1, h / 2, fill=theme.resolve(theme.TRACK), outline="")
                color = theme.resolve(theme.MUTED)
        elif self._kind == "danger":
            hot = self._hover and self._enabled
            round_rect(
                self, 1, 1, w - 1, h - 1, h / 2,
                fill=theme.resolve(theme.CORAL) if hot else theme.resolve(theme.CARD),
                outline=theme.resolve(theme.CORAL), width=1,
            )  # fmt: skip
            color = "#FFFFFF" if hot else theme.resolve(theme.CORAL if self._enabled else theme.MUTED)
        else:
            fill = theme.CARD_HOVER if self._hover and self._enabled else theme.TRACK
            border = theme.VIOLET if self._hover and self._enabled else theme.resolve(theme.BORDER)
            if self._pressed:
                fill = theme.BORDER
            round_rect(self, 1, 1, w - 1, h - 1, h / 2, fill=theme.resolve(fill), outline=border, width=1)
            color = theme.resolve(theme.TEXT if self._enabled else theme.MUTED)
        self.create_text(w / 2, h / 2 + (1 if self._pressed else 0), text=self._text, fill=color, font=theme.canvas_font(14, "bold"))


class IconButton(ThemedCanvas):
    """Round button with a little gear drawn on it (emoji/icon fonts are unreliable in Tk on macOS)."""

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
        import math

        self.delete("all")
        s = self._size
        fill = theme.BORDER if self._pressed else (theme.CARD_HOVER if self._hover else theme.CARD)
        self.create_oval(1, 1, s - 1, s - 1, fill=theme.resolve(fill), outline=theme.VIOLET if self._hover else theme.resolve(theme.BORDER))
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
