"""The big gradient hero card: total playtime with a count-up and a comparison chip."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from PIL import Image, ImageTk

from wrapped.ui import animate, images, theme
from wrapped.ui.widgets.base import ThemedCanvas, round_rect

HEIGHT = 210
MARGIN = 32
CHIP_BG = "#2A1670"  # deep violet "glass" chip on the gradient
WHITE = "#FFFFFF"
SOFT_WHITE = "#F0E4FF"


class HeroCard(ThemedCanvas):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg_color=theme.BG, height=HEIGHT)
        self._photo: ImageTk.PhotoImage | None = None
        self._size = (0, 0)
        self._resize_job: str | None = None
        self._anim = animate.AnimGroup()

        # What is shown (set through the methods below, drawn by redraw()).
        self._title = ""
        self._number = "0m"
        self._number_size = 60
        self._sub = ""
        self._chip: tuple[str, str] | None = None  # (text, kind: up|down|flat)
        self._label: str | None = None
        self._loading = True
        self._pulse: animate.Tween | None = None
        self._pulse_t = 0.0
        self._num_id: int | None = None

        self.bind("<Configure>", self._on_configure)

    # --- public API -----------------------------------------------------

    def set_loading(self) -> None:
        self._loading = True
        self._pulse = self._pulse or animate.loop(self, 40, self._pulse_step)
        self.redraw()

    def show(
        self,
        title: str,
        number: str,
        sub: str,
        chip: tuple[str, str] | None = None,
        label: str | None = None,
        number_size: int = 60,
    ) -> None:
        self._loading = False
        if self._pulse:
            self._pulse.cancel()
            self._pulse = None
        self._title, self._number, self._sub = title, number, sub
        self._chip, self._label, self._number_size = chip, label, number_size
        self.redraw()

    def count_up(self, seconds: float, fmt: Callable[[float], str], duration_ms: int = 850) -> None:
        """Tick the big number from 0 up to ``seconds``."""
        self._anim.cancel_all()

        def update(p: float) -> None:
            self._number = fmt(seconds * p)  # remembered, so a redraw never resets it to 0
            if self._num_id is not None:
                self.itemconfigure(self._num_id, text=self._number)

        self._anim.add(animate.tween(self, duration_ms, update, easing=animate.ease_out_cubic))

    # --- drawing --------------------------------------------------------

    def _on_configure(self, e: tk.Event) -> None:
        if (e.width, e.height) == self._size:
            return
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(60, self._rebuild_background)

    def _rebuild_background(self) -> None:
        self._resize_job = None
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10 or h < 10:
            return
        self._size = (w, h)
        base = images.gradient((w, h), theme.GRADIENT, angle_deg=18, radius=theme.R_CARD)
        # Soft blurred blobs give the gradient some depth.
        for color, size, pos in (("#FFFFFF", int(h * 1.6), (int(w * 0.62), -int(h * 0.55))), (theme.VIOLET, int(h * 1.5), (-int(h * 0.4), int(h * 0.1)))):
            blob = images.glow_blob(size, color, 70)
            layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
            layer.paste(blob, pos, blob)
            base = Image.alpha_composite(base, layer)
        base.putalpha(images.rounded_mask((w, h), theme.R_CARD))
        self._photo = ImageTk.PhotoImage(base)
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w, h = self._size
        if self._photo is None or w < 10:
            return
        self.create_image(0, 0, image=self._photo, anchor="nw")

        if self._loading:
            self._draw_skeleton()
            return

        self.create_text(MARGIN, 30, text=self._title.upper(), anchor="nw", fill=SOFT_WHITE, font=theme.canvas_font(12, "bold"))
        self._num_id = self.create_text(
            MARGIN, 52, text=self._number, anchor="nw", fill=WHITE, font=theme.canvas_font(self._number_size, "bold")
        )
        self.create_text(MARGIN, 52 + int(self._number_size * 1.35), text=self._sub, anchor="nw", fill=SOFT_WHITE, font=theme.canvas_font(14))

        if self._chip:
            text, kind = self._chip
            color = {"up": "#7CFF6B", "down": "#FF8A8A"}.get(kind, WHITE)
            self._draw_chip(MARGIN, h - 22, text, color, anchor="sw")
        if self._label:
            self._draw_chip(w - MARGIN, 30, self._label, WHITE, anchor="ne")

    def _draw_chip(self, x: int, y: int, text: str, color: str, anchor: str) -> None:
        t = self.create_text(x, y, text=text, anchor=anchor, fill=color, font=theme.canvas_font(13, "bold"))
        x1, y1, x2, y2 = self.bbox(t)
        bg = round_rect(self, x1 - 12, y1 - 6, x2 + 12, y2 + 6, (y2 - y1 + 12) / 2, fill=CHIP_BG, outline="")
        self.tag_lower(bg, t)
        if anchor == "sw":  # nudge so the chip (not the text) sits on the margin
            self.move(t, 12, 0)
            self.move(bg, 12, 0)
        elif anchor == "ne":
            self.move(t, -12, 0)
            self.move(bg, -12, 0)

    # --- skeleton shimmer -------------------------------------------------

    def _pulse_step(self) -> None:
        import math

        self._pulse_t += 0.0 if animate.reduce_motion() else 0.09
        if self._loading:
            self.redraw()

    def _draw_skeleton(self) -> None:
        import math

        k = (math.sin(self._pulse_t) + 1) / 2
        color = theme.lerp_color("#9C86FF", "#D9A6FF", k)
        round_rect(self, MARGIN, 32, MARGIN + 130, 48, 8, fill=color, outline="")
        round_rect(self, MARGIN, 66, MARGIN + 300, 126, 18, fill=color, outline="")
        round_rect(self, MARGIN, 146, MARGIN + 220, 164, 9, fill=color, outline="")
