"""Importer + database tests. Always a temporary database, never the real one."""

import os
import sqlite3
from pathlib import Path

import pytest

from wrapped.data import db
from wrapped.data.importer import import_logs

FIXTURES = Path(__file__).parent / "fixtures"


def join(ts: str, job: str, place: int) -> str:
    return f"{ts},1.0,x,6 [FLog::Output] ! Joining game '{job}' place {place} at 10.0.0.1\n"


def filler(ts: str) -> str:
    return f"{ts},2.0,x,6,Info [FLog::AppMemUsageStatus] 123\n"


@pytest.fixture
def conn(tmp_path: Path):
    c = db.open_db(tmp_path / "test.db")
    yield c
    c.close()


@pytest.fixture
def logs(tmp_path: Path) -> Path:
    folder = tmp_path / "logs"
    folder.mkdir()
    return folder


def copy_fixtures(folder: Path) -> None:
    # Roblox player log names contain "_Player_"
    (folder / "1.0_20260102T100000Z_Player_aaa_last.log").write_bytes(
        (FIXTURES / "clean_with_teleport.log").read_bytes()
    )
    (folder / "1.0_20260103T200000Z_Player_bbb_last.log").write_bytes(
        (FIXTURES / "crash_no_end.log").read_bytes()
    )


def test_import_saves_sessions(conn: sqlite3.Connection, logs: Path) -> None:
    copy_fixtures(logs)
    r = import_logs(conn, logs)
    assert (r.files_found, r.sessions_added) == (2, 3)
    assert db.count_sessions(conn) == 3


def test_importing_ten_times_equals_once(conn: sqlite3.Connection, logs: Path) -> None:
    copy_fixtures(logs)
    import_logs(conn, logs)
    once = [(s.job_id, s.place_id, s.start, s.end) for s in db.all_sessions(conn)]

    for _ in range(9):
        r = import_logs(conn, logs)
        assert (r.sessions_added, r.sessions_updated, r.files_skipped) == (0, 0, 2)

    again = [(s.job_id, s.place_id, s.start, s.end) for s in db.all_sessions(conn)]
    assert again == once and len(again) == 3


def test_forced_reimport_still_no_duplicates(conn: sqlite3.Connection, logs: Path) -> None:
    """Even if the 'already imported' memory is lost, sessions are not duplicated."""
    copy_fixtures(logs)
    import_logs(conn, logs)
    with conn:
        conn.execute("DELETE FROM imported_files")
    r = import_logs(conn, logs)
    assert r.sessions_added == 0 and db.count_sessions(conn) == 3


def test_session_grows_while_roblox_is_open(conn: sqlite3.Connection, logs: Path) -> None:
    f = logs / "1.0_20260105T120000Z_Player_ccc_last.log"
    job = "aaaaaaaa-0000-4000-8000-000000000001"
    f.write_text(join("2026-01-05T12:00:00.000Z", job, 555) + filler("2026-01-05T12:05:00.000Z"))

    r1 = import_logs(conn, logs)
    (s1,) = db.all_sessions(conn)
    assert r1.sessions_added == 1 and not s1.clean_end
    assert s1.duration.total_seconds() == 300

    # Roblox keeps playing: the same file grows.
    with f.open("a") as fh:
        fh.write(filler("2026-01-05T12:30:00.000Z"))
    r2 = import_logs(conn, logs)
    (s2,) = db.all_sessions(conn)
    assert (r2.sessions_added, r2.sessions_updated) == (0, 1)
    assert s2.duration.total_seconds() == 1800 and s2.start == s1.start

    # Player teleports, then leaves cleanly: first session closes, second is new.
    job2 = "bbbbbbbb-0000-4000-8000-000000000002"
    with f.open("a") as fh:
        fh.write(join("2026-01-05T12:40:00.000Z", job2, 556))
        fh.write("2026-01-05T12:50:00.000Z,3.0,x,6 [FLog::SingleSurfaceApp] leaveUGCGameInternal\n")
    r3 = import_logs(conn, logs)
    sessions = db.all_sessions(conn)
    assert (r3.sessions_added, r3.sessions_updated) == (1, 1)
    assert [s.place_id for s in sessions] == [555, 556]
    assert sessions[0].duration.total_seconds() == 2400 and sessions[0].clean_end
    assert sessions[1].duration.total_seconds() == 600 and sessions[1].clean_end


def test_end_never_moves_backwards(conn: sqlite3.Connection, logs: Path) -> None:
    """If a log is later truncated/replaced with less data, saved history is kept."""
    f = logs / "1.0_20260106T120000Z_Player_ddd_last.log"
    job = "cccccccc-0000-4000-8000-000000000003"
    f.write_text(join("2026-01-06T12:00:00.000Z", job, 777) + filler("2026-01-06T13:00:00.000Z"))
    import_logs(conn, logs)
    f.write_text(join("2026-01-06T12:00:00.000Z", job, 777) + filler("2026-01-06T12:10:00.000Z"))
    import_logs(conn, logs)
    (s,) = db.all_sessions(conn)
    assert s.duration.total_seconds() == 3600


def test_history_survives_when_roblox_deletes_logs(conn: sqlite3.Connection, logs: Path) -> None:
    copy_fixtures(logs)
    import_logs(conn, logs)
    for p in logs.iterdir():
        p.unlink()
    r = import_logs(conn, logs)
    assert r.files_found == 0 and db.count_sessions(conn) == 3


def test_empty_folder(conn: sqlite3.Connection, logs: Path) -> None:
    r = import_logs(conn, logs)
    assert r.files_found == 0 and r.sessions_added == 0
    assert db.count_sessions(conn) == 0


def test_missing_folder(conn: sqlite3.Connection, tmp_path: Path) -> None:
    r = import_logs(conn, tmp_path / "does-not-exist")
    assert r.files_found == 0 and db.count_sessions(conn) == 0


def test_corrupted_file_is_skipped(conn: sqlite3.Connection, logs: Path) -> None:
    (logs / "1.0_20260107T000000Z_Player_bad_last.log").write_bytes(os.urandom(5000) + b"\xff\xfe\x00")
    copy_fixtures(logs)
    r = import_logs(conn, logs)
    assert db.count_sessions(conn) == 3  # good files still imported
    assert r.files_failed == 0  # garbage is readable, it just has no sessions


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="needs POSIX permissions, non-root")
def test_unreadable_file_is_skipped_and_retried(conn: sqlite3.Connection, logs: Path) -> None:
    copy_fixtures(logs)
    locked = logs / "1.0_20260108T000000Z_Player_locked_last.log"
    locked.write_text(join("2026-01-08T10:00:00.000Z", "dddddddd-0000-4000-8000-000000000004", 888))
    locked.chmod(0o000)
    try:
        r = import_logs(conn, logs)
        assert r.files_failed == 1 and db.count_sessions(conn) == 3

        locked.chmod(0o644)  # fixed -> next import picks it up
        r2 = import_logs(conn, logs)
        assert r2.sessions_added == 1 and db.count_sessions(conn) == 4
    finally:
        locked.chmod(0o644)


def test_folder_named_like_a_log_is_skipped(conn: sqlite3.Connection, logs: Path) -> None:
    (logs / "weird_Player_dir.log").mkdir()
    r = import_logs(conn, logs)
    assert r.files_failed == 1 and db.count_sessions(conn) == 0


def test_schema_version_and_tables(tmp_path: Path) -> None:
    c = db.open_db(tmp_path / "v.db")
    assert c.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"sessions", "imported_files", "games"} <= tables
    c.close()


def test_reopening_keeps_data(tmp_path: Path) -> None:
    path = tmp_path / "keep.db"
    c = db.open_db(path)
    with c:
        c.execute("INSERT INTO games (place_id, name) VALUES (1, 'Kept')")
    c.close()
    c2 = db.open_db(path)  # migrations must not wipe anything
    assert c2.execute("SELECT name FROM games").fetchone()[0] == "Kept"
    c2.close()


def test_times_are_stored_as_utc_text(conn: sqlite3.Connection, logs: Path) -> None:
    copy_fixtures(logs)
    import_logs(conn, logs)
    row = conn.execute("SELECT start_utc FROM sessions ORDER BY start_utc LIMIT 1").fetchone()
    assert row[0] == "2026-01-02T10:00:04.010000Z"
