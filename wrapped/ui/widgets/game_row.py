"""One row of the Top Games list: rank badge, rounded icon, name, animated bar, time."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk
from PIL import ImageTk

from wrapped.stats.games import GameTotal
from wrapped.stats.labels import format_duration
from wrapped.ui import animate, images, theme
from wrapped.ui.widgets.base import ThemedCanvas, bind_hover, round_rect

ICON = 44
BAR_H = 8


class AnimatedBar(ThemedCanvas):
    """Progress bar that grows to a fraction. The #1 game gets the gradient."""

    def __init__(self, master: tk.Misc, bg_color: theme.Color) -> None:
        super().__init__(master, bg_color=bg_color, height=BAR_H)
        self._fraction = 0.0
        self._gradient = False
        self._photo: ImageTk.PhotoImage | None = None
        self._anim = animate.AnimGroup()
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_fraction(self, target: float, gradient: bool, delay_ms: int = 0, animate_bar: bool = True) -> None:
        self._anim.cancel_all()
        self._gradient = gradient
        start = self._fraction
        if not animate_bar:
            self._fraction = target
            self.redraw()
            return

        def update(p: float) -> None:
            self._fraction = animate.lerp(start, target, p)
            self.redraw()

        self._anim.add(animate.tween(self, 700, update, delay_ms=delay_ms))

    def redraw(self) -> None:
        self.delete("all")
        w = self.winfo_width()
        if w < 4:
            return
        round_rect(self, 0, 0, w, BAR_H, BAR_H / 2, fill=theme.resolve(theme.TRACK), outline="")
        fw = int(w * max(0.0, min(1.0, self._fraction)))
        if fw < 2:
            return
        fw = max(fw, BAR_H)
        if self._gradient:
            img = images.gradient((fw, BAR_H), theme.GRADIENT, angle_deg=0, radius=BAR_H // 2)
            self._photo = ImageTk.PhotoImage(img)
            self.create_image(0, 0, image=self._photo, anchor="nw")
        else:
            round_rect(self, 0, 0, fw, BAR_H, BAR_H / 2, fill=theme.VIOLET, outline="")


class GameRow(ctk.CTkFrame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, fg_color=theme.CARD, corner_radius=14, height=62)
        self.grid_propagate(False)
        self.grid_columnconfigure(2, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._rank = ctk.CTkLabel(self, width=28, height=28, corner_radius=14, text="1", font=theme.font(12, "bold"), fg_color=theme.TRACK, text_color=theme.MUTED, compound="center")
        self._rank.grid(row=0, column=0, padx=(12, 8), pady=0)
        self._icon = ctk.CTkLabel(self, text="", width=ICON, height=ICON, fg_color="transparent")
        self._icon.grid(row=0, column=1, padx=(0, 12))

        mid = ctk.CTkFrame(self, fg_color="transparent")
        mid.grid(row=0, column=2, sticky="ew")
        mid.grid_columnconfigure(0, weight=1)
        self._name = ctk.CTkLabel(mid, text="", anchor="w", font=theme.font(14, "bold"), text_color=theme.TEXT)
        self._name.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        self._bar = AnimatedBar(mid, theme.CARD)
        self._bar.grid(row=1, column=0, sticky="ew", padx=(0, 4))

        right = ctk.CTkFrame(self, fg_color="transparent")
        right.grid(row=0, column=3, padx=(8, 14))
        self._time = ctk.CTkLabel(right, text="", anchor="e", font=theme.font(14, "bold"), text_color=theme.TEXT)
        self._time.pack(anchor="e")
        self._sub = ctk.CTkLabel(right, text="", anchor="e", font=theme.font(11), text_color=theme.MUTED)
        self._sub.pack(anchor="e")

        bind_hover(
            self,
            lambda: self.configure(fg_color=theme.CARD_HOVER),
            lambda: self.configure(fg_color=theme.CARD),
        )

    def on_theme_change(self) -> None:
        self._bar.on_theme_change()

    def set_game(self, game: GameTotal, rank: int, top_seconds: float, delay_ms: int = 0, animate_bar: bool = True) -> None:
        first = rank == 1
        if first:
            self._rank.configure(
                image=images.gradient_image(28, 28, theme.GRADIENT_SHORT, 14), fg_color="transparent", text_color=theme.ON_ACCENT
            )
        else:
            self._rank.configure(image=None, fg_color=theme.TRACK, text_color=theme.MUTED)
        self._rank.configure(text=str(rank))
        self.set_icon(game.icon_path)
        name = game.name if len(game.name) <= 30 else game.name[:29] + "…"
        self._name.configure(text=name)
        self._time.configure(text=format_duration(game.seconds))
        self._sub.configure(text=f"{game.sessions} session{'s' if game.sessions != 1 else ''}")
        frac = game.seconds / top_seconds if top_seconds > 0 else 0.0
        self._bar.set_fraction(frac, gradient=first, delay_ms=delay_ms, animate_bar=animate_bar)

    def set_icon(self, path: str | None) -> None:
        img = images.game_icon(path, ICON, 11)
        self._icon.configure(image=img)
