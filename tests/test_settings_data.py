"""Settings file, database upgrade, and "Delete all data"."""

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from wrapped import settings
from wrapped.data import db, service
from wrapped.data.importer import import_logs
from wrapped.logs.parser import Session

# ---- settings -------------------------------------------------------------


def test_defaults_when_file_missing(tmp_path: Path) -> None:
    assert settings.load(tmp_path / "nope.json") == settings.Settings()


def test_roundtrip_and_no_temp_file_left(tmp_path: Path) -> None:
    p = tmp_path / "sub" / "settings.json"
    settings.save(settings.Settings(reduce_motion=True, appearance="dark"), p)
    assert settings.load(p) == settings.Settings(True, "dark", False)
    settings.save(settings.Settings(onboarded=True), p)
    assert settings.load(p).onboarded is True
    assert [f.name for f in p.parent.iterdir()] == ["settings.json"]


def test_corrupt_or_odd_files_give_defaults(tmp_path: Path) -> None:
    p = tmp_path / "s.json"
    for text in ("", "{not json", "[]", "42", "null"):
        p.write_text(text)
        assert settings.load(p) == settings.Settings()


def test_bad_values_fall_back_one_by_one(tmp_path: Path) -> None:
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"reduce_motion": "yes", "appearance": "dark", "unknown": 1}))
    assert settings.load(p) == settings.Settings(reduce_motion=False, appearance="dark")
    p.write_text(json.dumps({"reduce_motion": True, "appearance": "neon"}))
    assert settings.load(p) == settings.Settings(reduce_motion=True, appearance="system")


# ---- database upgrade -----------------------------------------------------


def test_old_v1_database_upgrades_and_keeps_data(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    db._migrate_to_v1(conn)  # exactly what the first app version created
    conn.execute("PRAGMA user_version = 1")
    conn.execute("INSERT INTO games (place_id, name) VALUES (7, 'Kept')")
    conn.execute(
        "INSERT INTO sessions (place_id, job_id, server_ip, start_utc, end_utc, clean_end, source_file)"
        " VALUES (7, 'j', 'ip', '2026-01-01T00:00:00.000000Z', '2026-01-01T00:10:00.000000Z', 1, 'f')"
    )
    conn.commit()
    conn.close()

    c = db.open_db(path)
    assert c.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION >= 2
    assert db.count_sessions(c) == 1 and c.execute("SELECT name FROM games").fetchone()[0] == "Kept"
    assert db.data_cleared_at(c) is None
    c.close()


# ---- delete all data ------------------------------------------------------

JOB = "aaaaaaaa-0000-4000-8000-00000000000{}"


def join(ts: datetime, n: int) -> str:
    return f"{ts.strftime('%Y-%m-%dT%H:%M:%S.000')}Z,1.0,x,6 [FLog::Output] ! Joining game '{JOB.format(n)}' place {n} at 10.0.0.1\n"


def leave(ts: datetime) -> str:
    return f"{ts.strftime('%Y-%m-%dT%H:%M:%S.000')}Z,1.0,x,6 [FLog::SingleSurfaceApp] leaveUGCGameInternal\n"


def test_delete_all_data_clears_everything_and_it_stays_gone(tmp_path: Path) -> None:
    logs, dbp, icons = tmp_path / "logs", tmp_path / "t.db", tmp_path / "icons"
    logs.mkdir()
    icons.mkdir()
    (icons / "1.png").write_bytes(b"x")
    (icons / "keep.txt").write_text("not an icon")
    old = datetime.now(timezone.utc) - timedelta(days=2)
    f = logs / "1.0_20260101T000000Z_Player_aaa_last.log"
    f.write_text(join(old, 1) + leave(old + timedelta(minutes=30)))

    conn = db.open_db(dbp)
    import_logs(conn, logs)
    with conn:
        db.save_game(conn, db.GameInfo(1, 11, "Old Game", str(icons / "1.png"), old))
    assert db.count_sessions(conn) == 1
    conn.close()

    service.delete_all_data(dbp, icons)

    conn = db.open_db(dbp)
    assert db.count_sessions(conn) == 0
    assert conn.execute("SELECT COUNT(*) FROM games").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM imported_files").fetchone()[0] == 0
    assert db.data_cleared_at(conn) is not None
    assert not (icons / "1.png").exists() and (icons / "keep.txt").exists()

    # Roblox's old log file is still on disk, but the deleted history must not come back...
    r = import_logs(conn, logs)
    assert r.sessions_added == 0 and db.count_sessions(conn) == 0

    # ...even when that same file grows, while a NEW session is saved normally.
    now = datetime.now(timezone.utc) + timedelta(seconds=2)  # a moment after the deletion
    with f.open("a") as fh:
        fh.write(join(now, 2) + leave(now + timedelta(minutes=5)))
    r = import_logs(conn, logs)
    assert r.sessions_added == 1 and [s.place_id for s in db.all_sessions(conn)] == [2]
    conn.close()


def test_data_overview_numbers(tmp_path: Path) -> None:
    dbp, icons = tmp_path / "t.db", tmp_path / "icons"
    icons.mkdir()
    (icons / "a.png").write_bytes(b"x" * 1000)
    conn = db.open_db(dbp)
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with conn:
        for i, place in enumerate([5, 6, 5]):
            db.upsert_session(conn, Session(place, f"j{i}", "ip", t + timedelta(hours=i), t + timedelta(hours=i, minutes=5)))
    conn.close()
    o = service.data_overview(dbp, icons)
    assert (o.sessions, o.games, o.first_session, o.icons_bytes, o.data_dir) == (3, 2, t, 1000, tmp_path)
    assert o.db_bytes > 0
    empty = service.data_overview(tmp_path / "new.db", tmp_path / "none")
    assert (empty.sessions, empty.games, empty.first_session, empty.icons_bytes) == (0, 0, None, 0)


def test_log_status(tmp_path: Path) -> None:
    missing = service.log_status(tmp_path / "nope")
    assert not missing.found and missing.file_count == 0 and missing.newest is None
    (tmp_path / "1.0_2026_Player_aaa_last.log").write_text("x")
    (tmp_path / "RobloxPlayerInstaller_x.log").write_text("x")
    ok = service.log_status(tmp_path)
    assert ok.found and ok.file_count == 1 and ok.newest is not None
