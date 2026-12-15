"""Dashboard: hero total, top games, activity chart and small stat cards.

The view never touches the database. It receives ``DashData`` (built in a
background thread) and updates its widgets. Widgets are reused between tabs, so
switching tabs doesn't flicker.
"""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from wrapped.data.service import DashData
from wrapped.stats.games import GameTotal, merge_games
from wrapped.stats.labels import format_delta, format_duration
from wrapped.stats.periods import PERIOD_LABELS, PERIOD_NAMES, Period
from wrapped.ui import animate, theme
from wrapped.ui.widgets.bar_chart import BarChart
from wrapped.ui.widgets.base import Card
from wrapped.ui.widgets.game_row import GameRow
from wrapped.ui.widgets.hero import HeroCard
from wrapped.ui.widgets.skeleton import Skeleton
from wrapped.ui.widgets.stat_card import StatCard

MAX_ROWS = 6
CHART_TITLES = {
    Period.TODAY: "Activity today, hour by hour",
    Period.WEEK: "Activity this week",
    Period.MONTH: "Activity this month",
    Period.YEAR: "Activity this year",
    Period.ALL: "Activity over time",
}


class DashboardView(ctk.CTkFrame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, fg_color="transparent")
        self._anim = animate.AnimGroup()
        self._data: DashData | None = None
        self._shown_games: list[tuple[str, str, str | None]] = []
        self._period = Period.TODAY

        self.grid_columnconfigure(0, weight=3, uniform="cols")
        self.grid_columnconfigure(1, weight=2, uniform="cols", minsize=340)
        self.grid_rowconfigure(0, weight=1)

        # ---- left column: hero, chart, stat cards ----
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, theme.SP_4))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)

        self.hero = HeroCard(left)
        self.hero.grid(row=0, column=0, sticky="ew", pady=(0, theme.SP_4))

        self.chart_card = Card(left)
        self.chart_card.grid(row=1, column=0, sticky="nsew", pady=(0, theme.SP_4))
        self.chart_card.grid_columnconfigure(0, weight=1)
        self.chart_card.grid_rowconfigure(1, weight=1)
        self._chart_title = ctk.CTkLabel(self.chart_card, text="", anchor="w", font=theme.font(14, "bold"), text_color=theme.TEXT)
        self._chart_title.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 0))
        self.chart = BarChart(self.chart_card)
        self.chart.grid(row=1, column=0, sticky="nsew", padx=16, pady=(4, 12))

        stats_row = ctk.CTkFrame(left, fg_color="transparent")
        stats_row.grid(row=2, column=0, sticky="ew")
        self.stat_sessions = StatCard(stats_row, "Sessions", theme.CYAN)
        self.stat_longest = StatCard(stats_row, "Longest", theme.CYAN)
        self.stat_streak = StatCard(stats_row, "Streak", theme.LIME)
        self.stat_hour = StatCard(stats_row, "Peak hour", theme.TEXT)
        self._stat_cards = [self.stat_sessions, self.stat_longest, self.stat_streak, self.stat_hour]
        for i, card in enumerate(self._stat_cards):
            stats_row.grid_columnconfigure(i, weight=1, uniform="stats")
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else theme.SP_3 // 2, 0 if i == 3 else theme.SP_3 // 2))

        # ---- right column: top games ----
        self.games_card = Card(self)
        self.games_card.grid(row=0, column=1, sticky="nsew")
        self.games_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self.games_card, text="Top games", anchor="w", font=theme.font(16, "bold"), text_color=theme.TEXT).grid(
            row=0, column=0, sticky="ew", padx=20, pady=(18, 8)
        )
        self._rows: list[GameRow] = []
        self._skeletons: list[Skeleton] = []
        for i in range(MAX_ROWS):
            row = GameRow(self.games_card)
            row.grid(row=i + 1, column=0, sticky="ew", padx=10, pady=2)
            row.grid_remove()
            self._rows.append(row)
            sk = Skeleton(self.games_card)
            sk.grid(row=i + 1, column=0, sticky="ew", padx=14, pady=4)
            self._skeletons.append(sk)
        self._empty = ctk.CTkLabel(
            self.games_card, text="", wraplength=280, justify="center", font=theme.font(13), text_color=theme.MUTED
        )
        self._empty.grid(row=MAX_ROWS + 1, column=0, padx=24, pady=24)
        self._empty.grid_remove()
        self.games_card.grid_rowconfigure(MAX_ROWS + 2, weight=1)

        self.show_loading()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def on_theme_change(self) -> None:
        for r in self._rows:
            r.on_theme_change()

    def entrance(self) -> None:
        """Cards fade in one after another (first launch only)."""
        for i, card in enumerate([self.chart_card, self.games_card, *self._stat_cards]):
            card.fade_in(delay_ms=60 + i * 60)

    def show_loading(self) -> None:
        self.hero.set_loading()
        self._empty.grid_remove()
        for r in self._rows:
            r.grid_remove()
        for s in self._skeletons:
            s.grid()
            s.start()

    def set_period(self, period: Period) -> None:
        self._period = period

    def set_data(self, data: DashData, animate_in: bool = True) -> None:
        """Show fresh numbers. Called on the main thread with data built in a worker."""
        self._data = data
        st = data.stats
        self._period = st.period
        self._anim.cancel_all()
        self._show_hero(data, animate_in)

        # chart
        self._chart_title.configure(text=CHART_TITLES[st.period])
        self.chart.set_series(st.series, animate_bars=animate_in)

        # stat cards
        n = st.session_count
        self.stat_sessions.count_up(n, lambda v: str(int(round(v))), "played" if n else "none yet") if animate_in else self.stat_sessions.set_text(str(n), "played" if n else "none yet")
        self.stat_longest.count_up(st.longest_seconds, format_duration, "in one go") if animate_in else self.stat_longest.set_text(format_duration(st.longest_seconds), "in one go")
        streak = st.streak
        sub = "days in a row" if streak != 1 else "day in a row"
        self.stat_streak.count_up(streak, lambda v: str(int(round(v))), sub) if animate_in else self.stat_streak.set_text(str(streak), sub)
        hour = st.most_active_hour
        self.stat_hour.set_text("–" if hour is None else f"{hour:02d}:00", "when you play most" if hour is not None else "no data yet")

        self._render_games(animate_in)

    def update_games(self, infos: dict) -> None:
        """Names and icons arrived from Roblox: refresh the list without re-animating."""
        if self._data is None:
            return
        self._data.infos.update(infos)
        self._data.games = merge_games(self._data.stats.per_place, self._data.infos)
        self._render_games(animate_bars=False)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _show_hero(self, data: DashData, animate_in: bool) -> None:
        st = data.stats
        title = PERIOD_LABELS[st.period]
        name = PERIOD_NAMES[st.period][0]

        if st.locked:
            sub = (
                f"{name} Wrapped unlocks in {st.unlock_in_days} day{'s' if st.unlock_in_days != 1 else ''}"
                if st.tracked_days
                else "Play some Roblox and I'll start counting!"
            )
            big = f"{st.tracked_days} day{'s' if st.tracked_days != 1 else ''} tracked" if st.tracked_days else "Nothing tracked yet"
            self.hero.show(title, big, sub, number_size=40)
            return

        games = len(data.games)
        if st.total_seconds <= 0:
            msgs = {
                Period.TODAY: "No Roblox time yet today. Go play, I'll keep count!",
                Period.ALL: "Nothing saved yet. Play some Roblox and it will show up here.",
            }
            sub = msgs.get(st.period, "No Roblox time in this period yet.")
            self.hero.show(title, "0m", sub)
            return

        sub = f"{st.session_count} session{'s' if st.session_count != 1 else ''} · {games} game{'s' if games != 1 else ''}"
        chip = None
        delta = st.delta_seconds
        if delta is not None and st.period is not Period.ALL:
            versus = PERIOD_NAMES[st.period][1]
            if abs(delta) < 60:
                chip = (f"Same as {versus}", "flat")
            elif delta > 0:
                chip = (f"▲ {format_delta(delta)} vs {versus}", "up")
            else:
                chip = (f"▼ {format_delta(delta)} vs {versus}", "down")
        self.hero.show(title, format_duration(0) if animate_in else format_duration(st.total_seconds), sub, chip, data.label)
        if animate_in:
            self.hero.count_up(st.total_seconds, format_duration)

    def _render_games(self, animate_bars: bool) -> None:
        data = self._data
        assert data is not None
        for s in self._skeletons:
            s.stop()
            s.grid_remove()
        games = data.games[:MAX_ROWS]

        signature = [(g.key, g.name, g.icon_path) for g in games]
        top = games[0].seconds if games else 0.0
        if not animate_bars and signature == self._shown_games:
            return
        self._shown_games = signature

        for i, row in enumerate(self._rows):
            if i < len(games):
                row.grid()
                row.set_game(games[i], i + 1, top, delay_ms=i * 70, animate_bar=animate_bars)
            else:
                row.grid_remove()

        if games:
            self._empty.grid_remove()
        else:
            self._empty.configure(text=self._empty_message(data))
            self._empty.grid()

    @staticmethod
    def _empty_message(data: DashData) -> str:
        if data.logs_missing and data.total_sessions == 0:
            return "Couldn't find Roblox logs. Have you played Roblox on this Mac?"
        if data.total_sessions == 0:
            return "No sessions saved yet. Play some Roblox and your games will show up here!"
        return "Nothing played in this period yet."
