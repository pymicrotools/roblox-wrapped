"""First-launch welcome: what the app does, the privacy promise, and a check that Roblox logs exist."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from wrapped.data import service
from wrapped.sysutil import open_folder
from wrapped.ui import theme
from wrapped.ui.widgets.base import Card
from wrapped.ui.widgets.button import PillButton
from wrapped.ui.worker import Worker

POINTS = (
    ("01", "Reads files Roblox already saves", "Your play time comes from log files on this Mac. Nothing else."),
    ("02", "No login, ever", "No password, no cookie, no account. It never touches the game."),
    ("03", "Everything stays here", "No analytics, no tracking. The only internet use is public game names and icons."),
)


class OnboardingView(ctk.CTkFrame):
    def __init__(self, master: tk.Misc, worker: Worker, on_done: Callable[[], None]) -> None:
        super().__init__(master, fg_color="transparent")
        self._worker, self._on_done = worker, on_done
        self._folder = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.card = Card(self)
        self.card.grid(row=0, column=0)
        c = self.card
        ctk.CTkLabel(c, text="Welcome to Roblox Wrapped", font=theme.font(28, "bold"), text_color=theme.TEXT).pack(padx=48, pady=(34, 4))
        ctk.CTkLabel(c, text="See how much you play and make cards to share.", font=theme.font(14), text_color=theme.MUTED).pack(padx=48)

        for icon, title, body in POINTS:
            row = ctk.CTkFrame(c, fg_color="transparent")
            row.pack(fill="x", padx=48, pady=(18, 0))
            badge = ctk.CTkLabel(row, text=icon, width=36, height=28, corner_radius=theme.R_SMALL, fg_color=theme.ACCENT, text_color=theme.ON_ACCENT, font=theme.font(12, "bold"))
            badge.pack(side="left", anchor="n", pady=2)
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left", padx=12, fill="x")
            ctk.CTkLabel(col, text=title, anchor="w", font=theme.font(14, "bold"), text_color=theme.TEXT).pack(fill="x")
            ctk.CTkLabel(col, text=body, anchor="w", justify="left", wraplength=420, font=theme.font(12), text_color=theme.MUTED).pack(fill="x")

        self._status = ctk.CTkLabel(c, text="Looking for your Roblox logs…", wraplength=480, justify="center", font=theme.font(13), text_color=theme.TEXT)
        self._status.pack(padx=48, pady=(24, 0))
        self._help = PillButton(c, "Open log folder", self._open, "secondary", width=170, height=36)

        self.start_btn = PillButton(c, "Get started", self._on_done, "primary", width=200, height=48)
        self.start_btn.pack(pady=(18, 34))

    def on_show(self) -> None:
        self._help.pack_forget()

        def done(status) -> None:
            self._folder = status.folder
            if status.found:
                n = status.file_count
                self._status.configure(text=f"Found your Roblox logs ({n} file{'s' if n != 1 else ''}). You're all set.")
            else:
                self._status.configure(
                    text="Couldn't find Roblox logs yet. Have you played Roblox on this Mac? "
                    "You can still continue. Your stats will appear after you play."
                )
                self._help.pack(pady=(10, 0), before=self.start_btn)

        self._worker.submit(service.log_status, done, lambda _e: self._status.configure(text="Couldn't check for logs, but you can continue."))

    def entrance(self) -> None:
        self.card.fade_in(delay_ms=0)

    def _open(self) -> None:
        if self._folder:
            open_folder(self._folder)
