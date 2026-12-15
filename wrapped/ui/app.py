"""Main window: header (tabs + live status), the dashboard, navigation and background refresh."""

from __future__ import annotations

import logging
import tkinter as tk
from pathlib import Path

import customtkinter as ctk

from wrapped import settings as settings_store
from wrapped.data import service
from wrapped.stats.periods import PERIOD_LABELS, Period
from wrapped.ui import animate, theme
from wrapped.ui.views.card_studio import CardStudioView
from wrapped.ui.views.dashboard import DashboardView
from wrapped.ui.views.onboarding import OnboardingView
from wrapped.ui.views.settings import SettingsView
from wrapped.ui.widgets.base import walk
from wrapped.ui.widgets.button import IconButton, PillButton
from wrapped.ui.widgets.live_pill import LivePill
from wrapped.ui.widgets.tabs import SlidingTabs
from wrapped.ui.widgets.toast import ToastManager
from wrapped.ui.worker import Worker

log = logging.getLogger(__name__)
PERIODS = list(Period)
REFRESH_MS = 60_000  # full refresh (numbers, chart) once a minute while the app is open
LIVE_POLL_MS = 10_000  # cheap check so the Playing dot reacts quickly


class App(ctk.CTk):
    def __init__(self, db_path: Path | None = None, settings_path: Path | None = None) -> None:
        self._settings_path = settings_path
        self._settings = settings_store.load(settings_path)
        ctk.set_appearance_mode(self._settings.appearance)
        animate.set_reduce_motion(self._settings.reduce_motion)
        super().__init__(fg_color=theme.BG)
        theme.init_fonts()
        self._db_path = db_path
        self.title("Roblox Wrapped")
        self.geometry("1180x760")
        self.minsize(*theme.MIN_WINDOW)

        self._worker = Worker(self)
        self._toasts = ToastManager(self)
        self._token = 0  # newest request wins; older answers are ignored
        self._first_load = True
        self._busy = False
        self._looking_up: set[int] = set()  # place IDs already being fetched
        self._mode = ctk.get_appearance_mode()

        self._build_header()
        self.dashboard = DashboardView(self)
        self.dashboard.pack(fill="both", expand=True, padx=theme.SP_5, pady=(0, theme.SP_5))
        self.studio = CardStudioView(self, self._worker, self._db_path, self._toasts.show)
        self.settings_view = SettingsView(
            self, self._worker, self._db_path, self._settings, self._apply_settings, self._after_delete, self._toasts.show
        )
        self.onboarding = OnboardingView(self, self._worker, self._finish_onboarding)
        self._screen = "dashboard"  # "dashboard" | "studio" | "settings" | "onboarding"

        self._bind_keys()
        self.protocol("WM_DELETE_WINDOW", self._quit)
        self.after(150, lambda: self.refresh(PERIODS[0], do_import=True))
        if not self._settings.onboarded:
            self.after(50, self._show_onboarding)
        self.after(REFRESH_MS, self._periodic)
        self.after(LIVE_POLL_MS, self._poll_live)
        self.after(1000, self._watch_appearance)

    # ------------------------------------------------------------------ layout

    def _build_header(self) -> None:
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=theme.SP_5, pady=(theme.SP_5, theme.SP_4))
        bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(bar, text="Roblox Wrapped", font=theme.font(20, "bold"), text_color=theme.TEXT).grid(row=0, column=0, sticky="w")
        self.tabs = SlidingTabs(bar, [PERIOD_LABELS[p] for p in PERIODS], self._on_tab)
        self.tabs.grid(row=0, column=1)
        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.grid(row=0, column=2, sticky="e")
        self.studio_btn = PillButton(right, "Card Studio", self._toggle_studio, "primary", width=140, height=40, bg_color=theme.BG)
        self.studio_btn.pack(side="left", padx=(0, theme.SP_3))
        self.gear = IconButton(right, self.toggle_settings, size=40, bg_color=theme.BG)
        self.gear.pack(side="left", padx=(0, theme.SP_3))
        self.live = LivePill(right)
        self.live.pack(side="left")

    def _bind_keys(self) -> None:
        for i in range(len(PERIODS)):
            self.bind_all(f"<Command-Key-{i + 1}>", lambda _e, i=i: self.tabs.select(i, notify=True))
        self.bind_all("<Command-w>", lambda _e: self._quit())
        self.bind_all("<Command-Key-6>", lambda _e: self.show_studio())
        self.bind_all("<Command-comma>", lambda _e: self.toggle_settings())
        self.bind_all("<Escape>", lambda _e: self.show_dashboard())

    # ------------------------------------------------------------------ views

    def _toggle_studio(self) -> None:
        self.show_dashboard() if self._screen == "studio" else self.show_studio()

    def toggle_settings(self) -> None:
        if self._screen == "onboarding":
            return
        self.show_dashboard() if self._screen == "settings" else self.show_settings()

    def _views(self) -> dict:
        return {"dashboard": self.dashboard, "studio": self.studio, "settings": self.settings_view, "onboarding": self.onboarding}

    def _show_onboarding(self) -> None:
        self._switch("onboarding")
        self.studio_btn.pack_forget()
        self.gear.pack_forget()
        self.onboarding.on_show()
        self.onboarding.entrance()

    def _finish_onboarding(self) -> None:
        self._settings.onboarded = True
        settings_store.save(self._settings, self._settings_path)
        self.live.pack_forget()  # re-pack all three so they keep their order
        self.studio_btn.pack(side="left", padx=(0, theme.SP_3))
        self.gear.pack(side="left", padx=(0, theme.SP_3))
        self.live.pack(side="left")
        self._switch("dashboard")
        self.refresh(PERIODS[self.tabs.index], do_import=False, animate_in=True)

    def _hide_current(self) -> None:
        self._views()[self._screen].pack_forget()

    def _switch(self, screen: str) -> None:
        self._hide_current()
        self._screen = screen
        view = self._views()[screen]
        view.pack(fill="both", expand=True, padx=theme.SP_5, pady=(0, theme.SP_5))
        if screen == "dashboard":
            self.tabs.grid()
        else:
            self.tabs.grid_remove()
        self.studio_btn.set_text("← Dashboard" if screen == "studio" else "Card Studio")

    def show_studio(self) -> None:
        if self._screen in ("studio", "onboarding"):
            return
        self._switch("studio")
        self.studio.on_show(PERIODS[self.tabs.index])
        self.studio.entrance()

    def show_settings(self) -> None:
        if self._screen in ("settings", "onboarding"):
            return
        self._switch("settings")
        self.settings_view.on_show()

    def show_dashboard(self) -> None:
        if self._screen not in ("dashboard", "onboarding"):
            self._switch("dashboard")

    def _apply_settings(self, new: settings_store.Settings) -> None:
        """Called by the Settings screen: apply the change right away and save it."""
        self._settings = new
        animate.set_reduce_motion(new.reduce_motion)
        ctk.set_appearance_mode(new.appearance)  # the 1s watcher redraws the canvases
        settings_store.save(new, self._settings_path)

    def _after_delete(self) -> None:
        self.live.set_live(None)
        self.refresh(PERIODS[self.tabs.index], do_import=False, animate_in=False)

    # ------------------------------------------------------------------ data

    def _on_tab(self, index: int) -> None:
        self.refresh(PERIODS[index], do_import=False, animate_in=True)

    def refresh(self, period: Period, do_import: bool, animate_in: bool = True) -> None:
        self._token += 1
        token = self._token
        first = self._first_load
        db_path = self._db_path
        self._busy = True

        def job():
            imported = service.run_import(db_path) if do_import else None
            return imported, service.load_dashboard(period, db_path)

        def done(result) -> None:
            if token != self._token:
                return  # a newer request is already on its way
            self._busy = False
            imported, data = result
            self.live.set_live(data.live_since)
            self.dashboard.set_data(data, animate_in=animate_in)
            if first:
                self._first_load = False
                self.dashboard.entrance()
            if imported and imported.sessions_added:
                n = imported.sessions_added
                self._toasts.show(f"{n} new session{'s' if n != 1 else ''} saved")
            self._lookup_games(list(data.stats.per_place))

        self._worker.submit(job, done, self._on_error)

    def _lookup_games(self, place_ids: list[int]) -> None:
        todo = [p for p in place_ids if p not in self._looking_up]
        if not todo:
            return
        self._looking_up.update(todo)
        db_path = self._db_path

        def done(infos) -> None:
            self._looking_up.difference_update(todo)
            self.dashboard.update_games(infos)

        def failed(_e: Exception) -> None:  # offline is fine: names fall back to "Place 123"
            self._looking_up.difference_update(todo)

        self._worker.submit(lambda: service.lookup_games(todo, db_path), done, failed)

    def _on_error(self, error: Exception) -> None:
        self._busy = False
        log.error("Refresh failed: %s", error)
        self._toasts.show("Something went wrong reading your data. Details are in the log file.")

    def _periodic(self) -> None:
        if not self._busy:
            self.refresh(PERIODS[self.tabs.index], do_import=True, animate_in=False)
        self.after(REFRESH_MS, self._periodic)

    def _poll_live(self) -> None:
        """Every 10s: read new log lines and update only the Playing dot."""
        self.after(LIVE_POLL_MS, self._poll_live)
        if self._busy or self._first_load:
            return
        self._busy = True
        db_path = self._db_path

        def done(result) -> None:
            self._busy = False
            _imported, live_since = result
            self.live.set_live(live_since)

        def failed(_e: Exception) -> None:
            self._busy = False

        self._worker.submit(lambda: service.poll_live(db_path), done, failed)

    # ------------------------------------------------------------------ misc

    def _watch_appearance(self) -> None:
        """Plain Tk canvases can't follow light/dark mode by themselves, so we tell them."""
        mode = ctk.get_appearance_mode()
        if mode != self._mode:
            self._mode = mode
            for w in walk(self):
                fn = getattr(w, "on_theme_change", None)
                if callable(fn):
                    fn()
        self.after(1000, self._watch_appearance)

    def report_callback_exception(self, exc, val, tb) -> None:  # type: ignore[override]
        """Log errors from Tk callbacks instead of printing a scary traceback."""
        log.error("UI error", exc_info=(exc, val, tb))

    def _quit(self) -> None:
        self._worker.close()
        try:
            self.destroy()
        except tk.TclError:
            pass
