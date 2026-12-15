"""Combine per-place play time into per-GAME totals.

One Roblox game (universe) can have several places (lobby, match, ...). Players
think of those as one game, so we merge them when we know the universe.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from wrapped.data.db import GameInfo
from wrapped.stats.periods import PlaceTotal


@dataclass
class GameTotal:
    key: str  # "u123" (universe) or "p456" (place, when the universe is unknown)
    name: str
    seconds: float
    sessions: int
    place_ids: list[int] = field(default_factory=list)
    icon_path: str | None = None
    known: bool = False  # True once Roblox told us the real name


def merge_games(per_place: Mapping[int, PlaceTotal], infos: Mapping[int, GameInfo]) -> list[GameTotal]:
    """Biggest first. Works with no info at all (names fall back to "Place 123")."""
    groups: dict[str, GameTotal] = {}
    best_place_secs: dict[str, float] = {}
    for pid, total in per_place.items():
        info = infos.get(pid)
        key = f"u{info.universe_id}" if info and info.universe_id else f"p{pid}"
        g = groups.get(key)
        if g is None:
            g = groups[key] = GameTotal(key=key, name=f"Place {pid}", seconds=0.0, sessions=0)
        g.seconds += total.seconds
        g.sessions += total.sessions
        g.place_ids.append(pid)
        # Name / icon come from the place that was played the most.
        if info and (info.name or info.icon_path) and total.seconds >= best_place_secs.get(key, -1):
            best_place_secs[key] = total.seconds
            if info.name:
                g.name, g.known = info.name, True
            g.icon_path = info.icon_path or g.icon_path
    return sorted(groups.values(), key=lambda g: g.seconds, reverse=True)
