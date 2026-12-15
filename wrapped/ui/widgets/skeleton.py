"""Shimmering placeholder block shown while data loads (never a blank area)."""

from __future__ import annotations

import math
import tkinter as tk

import customtkinter as ctk

from wrapped.ui import animate, theme


class Skeleton(ctk.CTkFrame):
    def __init__(self, master: tk.Misc, height: int = 62, corner_radius: int = 14) -> None:
        super().__init__(master, fg_color=theme.SKELETON_A, corner_radius=corner_radius, height=height)
        self._phase = 0.0
        self._loop: animate.Tween | None = None

    def start(self) -> None:
        if self._loop is None:
            self._loop = animate.loop(self, 45, self._step)

    def stop(self) -> None:
        if self._loop is not None:
            self._loop.cancel()
            self._loop = None

    def _step(self) -> None:
        self._phase += 0.0 if animate.reduce_motion() else 0.12
        k = (math.sin(self._phase) + 1) / 2
        self.configure(fg_color=theme.lerp_tuple(theme.SKELETON_A, theme.SKELETON_B, k))
