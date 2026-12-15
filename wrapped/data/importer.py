"""Read Roblox log files and save their sessions into the database.

Safe to run as often as you like: running it 10 times gives the same result
as running it once.

How it stays correct:
* A session is identified by (job_id, place_id, start). Seeing it again never
  creates a second row; it can only move the end time forward.
* A log file that changed (Roblox is still writing to it) is re-read from the
  top. That is cheap (logs are small) and much safer than remembering offsets.
* A log file that did NOT change (same size + modified time) is skipped.
* Each file is saved in one transaction, so a crash never leaves it half-saved.
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from wrapped.data import db
from wrapped.logs.locate import default_log_dir, find_log_files
from wrapped.logs.parser import Session, format_duration, parse_lines

log = logging.getLogger(__name__)


@dataclass
class ImportResult:
    files_found: int = 0
    files_skipped: int = 0  # unchanged since last import
    files_failed: int = 0  # unreadable; will be retried next time
    sessions_added: int = 0
    sessions_updated: int = 0  # existing sessions whose end moved forward


def _read_lines(path: Path) -> list[str] | None:
    """Return the file's lines, or None if it can't be read. Never raises."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.readlines()
    except OSError as e:
        log.warning("Could not read %s: %s", path.name, e)
        return None


def import_logs(conn: sqlite3.Connection, folder: Path | None = None) -> ImportResult:
    """Import every Roblox player log in ``folder`` (default: the real log folder)."""
    result = ImportResult()
    files = find_log_files(folder)
    result.files_found = len(files)
    cutoff = db.data_cleared_at(conn)  # sessions older than a "Delete all data" stay deleted

    for path in files:
        try:
            st = path.stat()
        except OSError:
            result.files_failed += 1
            continue

        if db.is_file_unchanged(conn, path.name, st.st_size, st.st_mtime_ns):
            result.files_skipped += 1
            continue

        lines = _read_lines(path)
        if lines is None:
            # Not recorded as imported, so the next run tries again.
            result.files_failed += 1
            continue

        sessions = parse_lines(lines, source_file=path.name)
        with conn:  # all sessions + the file record, or nothing
            for s in sessions:
                if cutoff is not None and s.start < cutoff:
                    continue
                outcome = db.upsert_session(conn, s)
                if outcome == "added":
                    result.sessions_added += 1
                elif outcome == "updated":
                    result.sessions_updated += 1
            # Record the size/mtime we saw BEFORE reading. If Roblox wrote more
            # while we were reading, the numbers differ next time and we re-read.
            db.record_file(conn, path.name, st.st_size, st.st_mtime_ns)

    return result


# --------------------------------------------------------------------------
# Debug command:  python -m wrapped.data.importer
# --------------------------------------------------------------------------


def _print_table(sessions: list[Session]) -> None:
    header = f"{'Place ID':<16}{'Start (local)':<21}{'End (local)':<21}{'Duration':<12}Note"
    print(header)
    print("-" * len(header))
    for s in sessions:
        start = s.start.astimezone().strftime("%Y-%m-%d %H:%M:%S")
        end = s.end.astimezone().strftime("%Y-%m-%d %H:%M:%S")
        note = "" if s.clean_end else "no clean end (crash or still playing)"
        print(f"{s.place_id:<16}{start:<21}{end:<21}{format_duration(s.duration):<12}{note}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Import Roblox logs into the Wrapped database.")
    ap.add_argument("--db", type=Path, help="use this database file instead of the real one")
    args = ap.parse_args()

    db_path = args.db or db.default_db_path()
    conn = db.open_db(db_path)
    result = import_logs(conn)

    print(f"Database:   {db_path}")
    print(f"Log folder: {default_log_dir()}")
    if result.files_found == 0:
        print("Couldn't find Roblox logs — have you played Roblox on this computer?")
    print(
        f"Log files: {result.files_found} found, {result.files_skipped} unchanged (skipped), "
        f"{result.files_failed} unreadable"
    )
    print(f"New sessions added:      {result.sessions_added}")
    print(f"Existing sessions grown: {result.sessions_updated}")
    print(f"Total sessions in database: {db.count_sessions(conn)}\n")

    recent = db.recent_sessions(conn, 10)
    if recent:
        print("10 most recent sessions:")
        _print_table(recent)


if __name__ == "__main__":
    main()
