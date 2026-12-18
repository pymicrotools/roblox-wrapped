"""SQLite storage for play sessions.

All times are stored as UTC text in one fixed format (sortable and readable):
    2026-11-08T21:25:04.010000Z

The schema version lives in SQLite's built-in ``PRAGMA user_version``.
To change the tables later, append a function to ``MIGRATIONS``. Existing
users' data is kept: only the missing steps run when the app starts.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from platformdirs import user_data_dir

from wrapped.logs.parser import Session

APP_NAME = "RobloxWrapped"
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


# --------------------------------------------------------------------------
# Time helpers (UTC <-> text)
# --------------------------------------------------------------------------


def to_db_time(dt: datetime) -> str:
    """Timezone-aware datetime -> UTC text."""
    return dt.astimezone(timezone.utc).strftime(_TIME_FORMAT)


def from_db_time(text: str) -> datetime:
    """UTC text -> timezone-aware UTC datetime."""
    return datetime.strptime(text, _TIME_FORMAT).replace(tzinfo=timezone.utc)


# --------------------------------------------------------------------------
# Schema + migrations
# --------------------------------------------------------------------------


def _migrate_to_v1(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE sessions (
            id          INTEGER PRIMARY KEY,
            place_id    INTEGER NOT NULL,
            job_id      TEXT    NOT NULL,
            server_ip   TEXT    NOT NULL,
            start_utc   TEXT    NOT NULL,
            end_utc     TEXT    NOT NULL,
            clean_end   INTEGER NOT NULL,      -- 1 = clean, 0 = crash / still running
            source_file TEXT    NOT NULL,
            -- The same stay in the same server can only exist once:
            UNIQUE (job_id, place_id, start_utc)
        );
        CREATE INDEX idx_sessions_start ON sessions (start_utc);
        CREATE INDEX idx_sessions_place ON sessions (place_id);

        -- Remembers which log files were read, so unchanged ones are skipped.
        CREATE TABLE imported_files (
            file_name   TEXT PRIMARY KEY,
            size        INTEGER NOT NULL,
            mtime_ns    INTEGER NOT NULL,
            imported_at TEXT    NOT NULL
        );

        -- Filled in step 3 (game names and icons). Empty for now.
        CREATE TABLE games (
            place_id    INTEGER PRIMARY KEY,
            universe_id INTEGER,
            name        TEXT,
            icon_path   TEXT,
            updated_at  TEXT
        );
        """
    )


def _migrate_to_v2(conn: sqlite3.Connection) -> None:
    # Small key/value table for app facts (e.g. when the user deleted all data).
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")


# MIGRATIONS[0] upgrades version 0 -> 1, MIGRATIONS[1] upgrades 1 -> 2, ...
MIGRATIONS: list[Callable[[sqlite3.Connection], None]] = [_migrate_to_v1, _migrate_to_v2]
SCHEMA_VERSION = len(MIGRATIONS)


def _run_migrations(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for target, migrate in enumerate(MIGRATIONS[version:], start=version + 1):
        with conn:  # one transaction per step: all or nothing
            migrate(conn)
            conn.execute(f"PRAGMA user_version = {target}")


# --------------------------------------------------------------------------
# Connecting
# --------------------------------------------------------------------------


def default_db_path() -> Path:
    """~/Library/Application Support/RobloxWrapped/wrapped.db on a Mac."""
    return Path(user_data_dir(APP_NAME)) / "wrapped.db"


def open_db(path: Path | None = None) -> sqlite3.Connection:
    """Open (and create / upgrade if needed) the database.

    Tests pass a temporary path so they never touch the real database.
    """
    path = path or default_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    _run_migrations(conn)
    return conn


# --------------------------------------------------------------------------
# Sessions
# --------------------------------------------------------------------------


def upsert_session(conn: sqlite3.Connection, s: Session) -> str:
    """Save a session. Returns "added", "updated" or "unchanged".

    Same (job_id, place_id, start) = same session. If we already have it, only
    move its end FORWARD (a session still being played keeps growing), never back.
    Does not commit: the caller decides the transaction.
    """
    key = (s.job_id, s.place_id, to_db_time(s.start))
    end = to_db_time(s.end)
    row = conn.execute(
        "SELECT id, end_utc, clean_end FROM sessions WHERE job_id = ? AND place_id = ? AND start_utc = ?",
        key,
    ).fetchone()

    if row is None:
        conn.execute(
            "INSERT INTO sessions (place_id, job_id, server_ip, start_utc, end_utc, clean_end, source_file)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (s.place_id, s.job_id, s.server_ip, key[2], end, int(s.clean_end), s.source_file),
        )
        return "added"

    # Move the end forward; also accept "it ended cleanly after all" even if the end time is equal.
    became_clean = s.clean_end and not row["clean_end"]
    if end > row["end_utc"] or became_clean:
        conn.execute(
            "UPDATE sessions SET end_utc = ?, clean_end = ?, server_ip = ? WHERE id = ?",
            (max(end, row["end_utc"]), int(s.clean_end or bool(row["clean_end"])), s.server_ip, row["id"]),
        )
        return "updated"
    return "unchanged"


def _row_to_session(row: sqlite3.Row) -> Session:
    return Session(
        place_id=row["place_id"],
        job_id=row["job_id"],
        server_ip=row["server_ip"],
        start=from_db_time(row["start_utc"]),
        end=from_db_time(row["end_utc"]),
        clean_end=bool(row["clean_end"]),
        source_file=row["source_file"],
    )


def count_sessions(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]


def recent_sessions(conn: sqlite3.Connection, limit: int = 10) -> list[Session]:
    """Newest sessions first."""
    rows = conn.execute("SELECT * FROM sessions ORDER BY start_utc DESC LIMIT ?", (limit,)).fetchall()
    return [_row_to_session(r) for r in rows]


def latest_session(conn: sqlite3.Connection) -> Session | None:
    row = conn.execute("SELECT * FROM sessions ORDER BY start_utc DESC LIMIT 1").fetchone()
    return _row_to_session(row) if row else None


def all_sessions(conn: sqlite3.Connection) -> list[Session]:
    """Every session, oldest first."""
    rows = conn.execute("SELECT * FROM sessions ORDER BY start_utc").fetchall()
    return [_row_to_session(r) for r in rows]


# --------------------------------------------------------------------------
# Imported-file bookkeeping
# --------------------------------------------------------------------------


def is_file_unchanged(conn: sqlite3.Connection, file_name: str, size: int, mtime_ns: int) -> bool:
    row = conn.execute(
        "SELECT size, mtime_ns FROM imported_files WHERE file_name = ?", (file_name,)
    ).fetchone()
    return row is not None and row["size"] == size and row["mtime_ns"] == mtime_ns


def record_file(conn: sqlite3.Connection, file_name: str, size: int, mtime_ns: int) -> None:
    conn.execute(
        "INSERT INTO imported_files (file_name, size, mtime_ns, imported_at) VALUES (?, ?, ?, ?)"
        " ON CONFLICT(file_name) DO UPDATE SET size = excluded.size,"
        " mtime_ns = excluded.mtime_ns, imported_at = excluded.imported_at",
        (file_name, size, mtime_ns, to_db_time(datetime.now(timezone.utc))),
    )


# --------------------------------------------------------------------------
# Games (names + icons, filled by roblox_api.py)
# --------------------------------------------------------------------------


@dataclass
class GameInfo:
    """What we know about a place. ``name`` is None until Roblox told us."""

    place_id: int
    universe_id: int | None = None
    name: str | None = None
    icon_path: str | None = None  # absolute path of a cached PNG, or None
    updated_at: datetime | None = None  # last time we TRIED to look it up (UTC)

    @property
    def display_name(self) -> str:
        """Name for the UI; falls back to "Place 12345" when offline/unknown."""
        return self.name or f"Place {self.place_id}"


def get_games(conn: sqlite3.Connection, place_ids: Iterable[int]) -> dict[int, GameInfo]:
    """Cached rows for these place IDs (missing ones are simply absent)."""
    ids = list(dict.fromkeys(place_ids))
    out: dict[int, GameInfo] = {}
    for i in range(0, len(ids), 500):  # stay under SQLite's variable limit
        chunk = ids[i : i + 500]
        marks = ",".join("?" * len(chunk))
        for r in conn.execute(f"SELECT * FROM games WHERE place_id IN ({marks})", chunk):
            out[r["place_id"]] = GameInfo(
                place_id=r["place_id"],
                universe_id=r["universe_id"],
                name=r["name"],
                icon_path=r["icon_path"],
                updated_at=from_db_time(r["updated_at"]) if r["updated_at"] else None,
            )
    return out


def save_game(conn: sqlite3.Connection, g: GameInfo) -> None:
    """Insert or replace one game row. Does not commit."""
    conn.execute(
        "INSERT INTO games (place_id, universe_id, name, icon_path, updated_at) VALUES (?, ?, ?, ?, ?)"
        " ON CONFLICT(place_id) DO UPDATE SET universe_id = excluded.universe_id,"
        " name = excluded.name, icon_path = excluded.icon_path, updated_at = excluded.updated_at",
        (g.place_id, g.universe_id, g.name, g.icon_path, to_db_time(g.updated_at) if g.updated_at else None),
    )


def session_place_ids(conn: sqlite3.Connection) -> list[int]:
    """Every place ID we have played, most-played-recently first."""
    rows = conn.execute(
        "SELECT place_id FROM sessions GROUP BY place_id ORDER BY MAX(start_utc) DESC"
    ).fetchall()
    return [r[0] for r in rows]


# --------------------------------------------------------------------------
# Meta + deleting everything
# --------------------------------------------------------------------------


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def data_cleared_at(conn: sqlite3.Connection) -> datetime | None:
    """When the user last chose "Delete all data" (None = never)."""
    value = get_meta(conn, "data_cleared_at")
    return from_db_time(value) if value else None


def clear_all_data(conn: sqlite3.Connection, now: datetime | None = None) -> None:
    """Delete every session, game and import record. The tables stay.

    Roblox keeps its own log files for about a week, so we remember WHEN the
    user cleared things: the importer ignores sessions that started before that
    moment, so deleted history can't quietly come back on the next scan.
    """
    with conn:
        conn.execute("DELETE FROM sessions")
        conn.execute("DELETE FROM games")
        conn.execute("DELETE FROM imported_files")
        set_meta(conn, "data_cleared_at", to_db_time(now or datetime.now(timezone.utc)))
    conn.execute("VACUUM")  # give the disk space back
