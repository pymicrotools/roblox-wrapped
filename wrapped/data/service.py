"""Background jobs for the UI: import logs, build dashboard data, look up games.

Every function opens its OWN database connection, because they run in worker
threads (SQLite connections can't be shared between threads). None of them
touch any UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from wrapped.data import db, roblox_api
from wrapped.data.db import GameInfo
from wrapped.data.importer import ImportResult, import_logs
import os

from wrapped.logs.locate import default_log_dir, find_log_files
from wrapped.logs.parser import Session
from wrapped.stats.games import GameTotal, merge_games
from wrapped.stats.labels import fun_label
from wrapped.stats.periods import Period, PeriodStats, compute_stats

LIVE_WINDOW = timedelta(seconds=60)  # Roblox logs a heartbeat about every 20s, so 60s of silence = it quit


@dataclass
class DashData:
    stats: PeriodStats
    games: list[GameTotal]
    infos: dict[int, GameInfo] = field(default_factory=dict)
    live_since: datetime | None = None
    label: str | None = None
    total_sessions: int = 0  # all sessions ever saved (any period)
    logs_missing: bool = False


def live_since(last: Session | None, now: datetime | None = None) -> datetime | None:
    """Start time of the session being played right now, or None.

    "Right now" = the newest session has no clean end AND its log was written
    in the last LIVE_WINDOW. A clean leave (or a quiet log) switches it off.
    """
    if last is None or last.clean_end:
        return None
    return last.start if (now or datetime.now(timezone.utc)) - last.end < LIVE_WINDOW else None


def poll_live(db_path: Path | None = None, folder: Path | None = None) -> tuple[ImportResult, datetime | None]:
    """Cheap check run every few seconds: import new log lines, report if Roblox is live."""
    conn = db.open_db(db_path)
    try:
        result = import_logs(conn, folder)
        return result, live_since(db.latest_session(conn))
    finally:
        conn.close()


def run_import(db_path: Path | None = None) -> ImportResult:
    conn = db.open_db(db_path)
    try:
        return import_logs(conn)
    finally:
        conn.close()


def load_dashboard(period: Period, db_path: Path | None = None, now: datetime | None = None) -> DashData:
    conn = db.open_db(db_path)
    try:
        sessions = db.all_sessions(conn)
        stats = compute_stats(sessions, period, now)
        infos = db.get_games(conn, stats.per_place.keys())
    finally:
        conn.close()

    games = merge_games(stats.per_place, infos)
    top_share = games[0].seconds / stats.total_seconds if games and stats.total_seconds else 0.0

    live = live_since(max(sessions, key=lambda s: s.start) if sessions else None, now)

    folder = default_log_dir()
    return DashData(
        stats=stats,
        games=games,
        infos=infos,
        live_since=live,
        label=fun_label(stats, top_share, len(games)),
        total_sessions=len(sessions),
        logs_missing=folder is None or not folder.is_dir(),
    )


def lookup_games(place_ids: list[int], db_path: Path | None = None) -> dict[int, GameInfo]:
    """Fetch names/icons from Roblox's public API (cached; offline-safe)."""
    conn = db.open_db(db_path)
    try:
        return roblox_api.get_game_infos(conn, place_ids)
    finally:
        conn.close()


# --------------------------------------------------------------------------
# Settings screen
# --------------------------------------------------------------------------


@dataclass
class LogStatus:
    folder: Path | None
    found: bool  # the folder exists and has at least one player log
    file_count: int = 0
    newest: datetime | None = None  # when Roblox last wrote a log


def log_status(folder: Path | None = None) -> LogStatus:
    folder = folder or default_log_dir()
    files = find_log_files(folder)
    newest = None
    for f in files:
        try:
            newest = max(newest or datetime.min.replace(tzinfo=timezone.utc), datetime.fromtimestamp(f.stat().st_mtime, timezone.utc))
        except OSError:
            continue
    return LogStatus(folder=folder, found=bool(files), file_count=len(files), newest=newest)


@dataclass
class DataOverview:
    sessions: int
    games: int
    first_session: datetime | None
    db_bytes: int
    icons_bytes: int
    data_dir: Path


def _folder_bytes(folder: Path) -> int:
    try:
        return sum(f.stat().st_size for f in folder.iterdir() if f.is_file())
    except OSError:
        return 0


def data_overview(db_path: Path | None = None, icons_dir: Path | None = None) -> DataOverview:
    path = db_path or db.default_db_path()
    conn = db.open_db(path)
    try:
        sessions = db.count_sessions(conn)
        games = len(db.session_place_ids(conn))
        first = db.all_sessions(conn)[0].start if sessions else None
    finally:
        conn.close()
    try:
        db_bytes = sum(p.stat().st_size for p in path.parent.glob(path.name + "*") if p.is_file())
    except OSError:
        db_bytes = 0
    return DataOverview(sessions, games, first, db_bytes, _folder_bytes(icons_dir or roblox_api.default_icons_dir()), path.parent)


def delete_all_data(db_path: Path | None = None, icons_dir: Path | None = None) -> None:
    """Erase sessions, game info and cached icons. Saved share cards are never touched."""
    conn = db.open_db(db_path)
    try:
        db.clear_all_data(conn)
    finally:
        conn.close()
    folder = icons_dir or roblox_api.default_icons_dir()
    if folder.is_dir():
        for f in folder.iterdir():
            if f.is_file() and f.suffix in (".png", ".tmp"):
                try:
                    os.remove(f)
                except OSError:
                    pass
