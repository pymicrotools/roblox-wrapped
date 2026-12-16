"""Settings: where the logs are, look & feel, your data, and a clear privacy promise."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import customtkinter as ctk

from wrapped import __version__, settings as settings_store
from wrapped.data import service
from wrapped.stats.labels import format_ago, format_bytes
from wrapped.sysutil import open_folder
from wrapped.ui import theme
from wrapped.ui.widgets.base import Card
from wrapped.ui.widgets.button import PillButton
from wrapped.ui.widgets.chips import ChipGroup
from wrapped.ui.worker import Worker


class SettingsView(ctk.CTkScrollableFrame):
    def __init__(
        self,
        master: tk.Misc,
        worker: Worker,
        db_path: Path | None,
        current: settings_store.Settings,
        on_change: Callable[[settings_store.Settings], None],
        on_data_deleted: Callable[[], None],
        toast: Callable[[str], None],
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self._worker, self._db_path, self._toast = worker, db_path, toast
        self._s, self._on_change, self._on_deleted = current, on_change, on_data_deleted
        self._log_folder: Path | None = None
        self._confirming = False

        self._logs_status = self._card("Roblox logs", "The only thing this app reads.")
        self._logs_text = self._line(self._logs_status)
        self._logs_btn = PillButton(self._logs_status, "Open log folder", self._open_logs, "secondary", width=170, height=38)
        self._logs_btn.pack(anchor="w", padx=22, pady=(4, 18))

        look = self._card("Look & feel")
        ctk.CTkLabel(look, text="Appearance", anchor="w", font=theme.font(13), text_color=theme.TEXT).pack(fill="x", padx=22, pady=(0, 6))
        self.appearance = ChipGroup(
            look, [("system", "Match my Mac"), ("light", "Light"), ("dark", "Dark")], current.appearance, self._set_appearance
        )
        self.appearance.pack(fill="x", padx=22)
        row = ctk.CTkFrame(look, fg_color="transparent")
        row.pack(fill="x", padx=22, pady=(14, 18))
        self._motion_var = tk.BooleanVar(value=current.reduce_motion)
        ctk.CTkSwitch(
            row, text="Reduce motion", variable=self._motion_var, command=self._set_motion,
            progress_color=theme.ACCENT, fg_color=theme.TRACK, button_color=theme.SWITCH_KNOB, button_hover_color=theme.SWITCH_KNOB,
            text_color=theme.TEXT, font=theme.font(13), switch_width=38, switch_height=20,
        ).pack(side="left")  # fmt: skip
        ctk.CTkLabel(row, text="Skips animations and shimmer", font=theme.font(12), text_color=theme.MUTED).pack(side="left", padx=12)

        data = self._card("Your data", "Stored only on this Mac.")
        self._data_text = self._line(data)
        brow = ctk.CTkFrame(data, fg_color="transparent")
        brow.pack(fill="x", padx=22, pady=(6, 6))
        PillButton(brow, "Open data folder", self._open_data, "secondary", width=170, height=38).pack(side="left")
        self._delete_btn = PillButton(brow, "Delete all data…", self._ask_delete, "danger", width=170, height=38)
        self._delete_btn.pack(side="left", padx=12)
        self._confirm_row = ctk.CTkFrame(data, fg_color="transparent")
        self._confirm_text = ctk.CTkLabel(
            self._confirm_row, anchor="w", justify="left", wraplength=620, font=theme.font(12), text_color=theme.TEXT,
            text="This erases every saved session, game name and icon. Your saved cards are not touched. It can't be undone.",
        )  # fmt: skip
        self._confirm_text.pack(fill="x", pady=(0, 8))
        crow = ctk.CTkFrame(self._confirm_row, fg_color="transparent")
        crow.pack(fill="x")
        self._yes_btn = PillButton(crow, "Yes, delete everything", self._do_delete, "danger", width=200, height=38)
        self._yes_btn.pack(side="left")
        PillButton(crow, "Cancel", self._cancel_delete, "secondary", width=110, height=38).pack(side="left", padx=12)
        ctk.CTkFrame(data, fg_color="transparent", height=12).pack()

        about = self._card("About")
        ctk.CTkLabel(
            about, anchor="w", justify="left", wraplength=640, font=theme.font(13), text_color=theme.TEXT,
            text=(
                "Roblox Wrapped only reads log files that Roblox already saves on this Mac.\n"
                "It never logs in to Roblox, never asks for a password or cookie, never touches the game, "
                "and sends no analytics. The only internet use is public game names and icons."
            ),
        ).pack(fill="x", padx=22)  # fmt: skip
        ctk.CTkLabel(about, anchor="w", text=f"Version {__version__}", font=theme.font(12), text_color=theme.MUTED).pack(
            fill="x", padx=22, pady=(10, 18)
        )

    # ------------------------------------------------------------------ building blocks

    def _card(self, title: str, subtitle: str = "") -> Card:
        card = Card(self)
        card.pack(fill="x", pady=(0, theme.SP_4))
        ctk.CTkLabel(card, text=theme.caps(title), anchor="w", font=theme.font(11, "bold"), text_color=theme.MUTED).pack(
            fill="x", padx=22, pady=(18, 0 if subtitle else 10)
        )
        if subtitle:
            ctk.CTkLabel(card, text=subtitle, anchor="w", font=theme.font(12), text_color=theme.MUTED).pack(fill="x", padx=22, pady=(0, 10))
        return card

    def _line(self, card: Card) -> ctk.CTkLabel:
        label = ctk.CTkLabel(card, text="Checking…", anchor="w", justify="left", wraplength=640, font=theme.font(13), text_color=theme.TEXT)
        label.pack(fill="x", padx=22, pady=(0, 6))
        return label

    # ------------------------------------------------------------------ public

    def on_show(self) -> None:
        """Refresh the facts every time the screen opens (in the background)."""
        self._cancel_delete()

        def job():
            return service.log_status(), service.data_overview(self._db_path)

        def done(result) -> None:
            status, overview = result
            self._log_folder = status.folder
            if status.found:
                ago = format_ago((datetime.now(timezone.utc) - status.newest).total_seconds()) if status.newest else "unknown"
                self._logs_text.configure(text=f"Found {status.file_count} log file{'s' if status.file_count != 1 else ''}. Roblox last wrote one {ago}.")
            else:
                self._logs_text.configure(text="Couldn't find Roblox logs. Have you played Roblox on this Mac? Play for a minute, then come back.")
            if overview.sessions:
                since = overview.first_session.astimezone().strftime("%b %-d, %Y") if overview.first_session else ""
                size = format_bytes(overview.db_bytes + overview.icons_bytes)
                self._data_text.configure(
                    text=f"{overview.sessions} play session{'s' if overview.sessions != 1 else ''} across {overview.games} "
                    f"game{'s' if overview.games != 1 else ''}, since {since}. Uses {size}."
                )
            else:
                self._data_text.configure(text="Nothing saved yet. Sessions appear here after you play Roblox.")
            self._data_dir = overview.data_dir

        self._worker.submit(job, done, lambda _e: self._toast("Couldn't read your settings info."))

    # ------------------------------------------------------------------ actions

    def _set_appearance(self, key: str) -> None:
        self._s.appearance = key
        self._on_change(self._s)

    def _set_motion(self) -> None:
        self._s.reduce_motion = self._motion_var.get()
        self._on_change(self._s)

    def _open_logs(self) -> None:
        if self._log_folder and self._log_folder.is_dir():
            open_folder(self._log_folder)
        else:
            self._toast("The Roblox log folder doesn't exist yet. Play Roblox first.")

    def _open_data(self) -> None:
        open_folder(getattr(self, "_data_dir", None) or (self._db_path.parent if self._db_path else Path.home()), create=True)

    def _ask_delete(self) -> None:
        if self._confirming:
            return
        self._confirming = True
        self._confirm_row.pack(fill="x", padx=22, pady=(4, 0), after=self._delete_btn.master)

    def _cancel_delete(self) -> None:
        self._confirming = False
        self._confirm_row.pack_forget()

    def _do_delete(self) -> None:
        self._yes_btn.set_enabled(False)

        def done(_r) -> None:
            self._yes_btn.set_enabled(True)
            self._cancel_delete()
            self.on_show()
            self._on_deleted()
            self._toast("All data deleted.")

        def failed(_e: Exception) -> None:
            self._yes_btn.set_enabled(True)
            self._toast("Couldn't delete everything. Details are in the log file.")

        self._worker.submit(lambda: service.delete_all_data(self._db_path), done, failed)
