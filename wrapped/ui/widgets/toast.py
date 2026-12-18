"""Toasts: small messages that slide in from the top-right and leave after 3 seconds."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from wrapped.ui import animate, theme

SHOW_MS = 3000


class ToastManager:
    def __init__(self, root: tk.Misc) -> None:
        self._root = root
        self._current: ctk.CTkFrame | None = None
        self._anim = animate.AnimGroup()

    def show(self, text: str) -> None:
        self._anim.cancel_all()
        if self._current is not None:
            self._current.destroy()
        frame = ctk.CTkFrame(self._root, fg_color=theme.CARD, border_color=theme.BORDER_HOVER, border_width=1, corner_radius=theme.R_BUTTON)
        ctk.CTkLabel(frame, text=text, font=theme.font(13, "bold"), text_color=theme.TEXT).pack(padx=18, pady=12)
        self._current = frame
        frame.update_idletasks()
        w = frame.winfo_reqwidth()

        def place_at(offset: float) -> None:
            # offset 1.0 = fully off-screen to the right, 0.0 = resting position
            x = self._root.winfo_width() - w - 24 + offset * (w + 48)
            frame.place(x=int(x), y=16)
            frame.lift()

        def slide_out() -> None:
            self._anim.add(
                animate.tween(
                    frame, 200, lambda p: place_at(p), easing=animate.ease_out_cubic, on_done=lambda: self._dismiss(frame)
                )
            )

        def slide_in_done() -> None:
            self._anim.add(animate.tween(frame, SHOW_MS, lambda _p: None, easing=animate.linear, on_done=slide_out))

        self._anim.add(animate.tween(frame, 250, lambda p: place_at(1 - p), easing=animate.ease_out_cubic, on_done=slide_in_done))

    def _dismiss(self, frame: ctk.CTkFrame) -> None:
        try:
            frame.destroy()
        except tk.TclError:
            pass
        if self._current is frame:
            self._current = None
