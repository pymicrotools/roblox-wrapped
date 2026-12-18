"""Fun labels like "Night Owl" and text formatting for durations.

Kept simple and testable: numbers in, short text out.
"""

from __future__ import annotations

from wrapped.stats.periods import PeriodStats


def format_duration(seconds: float) -> str:
    """47h 12m / 1h 05m / 12m / 0m."""
    minutes = int(round(seconds / 60))
    h, m = divmod(minutes, 60)
    if h:
        return f"{h}h {m:02d}m" if m else f"{h}h"
    return f"{m}m"


def format_delta(seconds: float) -> str:
    """Absolute size of a change, e.g. "3h 20m". Under a minute reads "under 1m"."""
    if abs(seconds) < 60:
        return "under 1m"
    return format_duration(abs(seconds))


def fun_label(stats: PeriodStats, top_share: float, game_count: int) -> str | None:
    """A short personality label, or None when there's too little play to judge.

    ``top_share`` = fraction (0..1) of the time spent in the #1 game.
    """
    if stats.total_seconds < 30 * 60:
        return None
    total_h = sum(stats.hour_seconds) or 1.0
    night = sum(stats.hour_seconds[h] for h in (23, 0, 1, 2, 3, 4)) / total_h
    if stats.streak >= 7:
        return "Grinder"
    if game_count >= 10:
        return "Explorer"
    if game_count >= 1 and top_share > 0.6:
        return "Loyal Fan"
    if night >= 0.4:
        return "Night Owl"
    return "Chill Player"


def format_ago(seconds: float) -> str:
    """"just now", "5 minutes ago", "3 hours ago", "2 days ago"."""
    s = max(0, int(seconds))
    if s < 60:
        return "just now"
    for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if s >= size:
            n = s // size
            return f"{n} {unit}{'s' if n != 1 else ''} ago"
    return "just now"  # pragma: no cover


def format_bytes(n: int) -> str:
    """12 KB / 1.2 MB (decimal units, like Finder)."""
    if n < 1000:
        return f"{n} B"
    for unit, size in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if n >= size:
            value = n / size
            return f"{value:.0f} {unit}" if value >= 10 or unit == "KB" else f"{value:.1f} {unit}"
    return f"{n} B"  # pragma: no cover
