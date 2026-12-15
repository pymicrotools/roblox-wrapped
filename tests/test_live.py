"""'Playing now' detection: it must switch off quickly when Roblox quits."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from wrapped.data import db, service
from wrapped.logs.parser import Session

JOB = "aaaaaaaa-0000-4000-8000-000000000001"


def ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def log_lines(start: datetime, *extra: str) -> str:
    return f"{ts(start)},1.0,x,6 [FLog::Output] ! Joining game '{JOB}' place 77 at 10.0.0.1\n" + "".join(extra)


def beat(t: datetime) -> str:
    return f"{ts(t)},2.0,x,6,Info [FLog::SessionL2ValidationHelper] onSessionHeartbeat\n"


def leave(t: datetime) -> str:
    return f"{ts(t)},3.0,x,6 [FLog::SingleSurfaceApp] leaveUGCGameInternal\n"


def sess(clean: bool, end_ago_s: float, now: datetime) -> Session:
    end = now - timedelta(seconds=end_ago_s)
    return Session(1, "j", "ip", end - timedelta(minutes=5), end, clean_end=clean)


def test_live_rules() -> None:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert service.live_since(None, now) is None
    assert service.live_since(sess(False, 15, now), now) is not None  # fresh heartbeat
    assert service.live_since(sess(False, 90, now), now) is None  # quiet for 90s: it quit
    assert service.live_since(sess(True, 5, now), now) is None  # clean leave is never live


def test_dot_switches_off_when_roblox_quits(tmp_path: Path) -> None:
    logs, dbp = tmp_path / "logs", tmp_path / "t.db"
    logs.mkdir()
    f = logs / "1.0_20260101T120000Z_Player_aaa_last.log"
    now = datetime.now(timezone.utc)

    f.write_text(log_lines(now - timedelta(minutes=5), beat(now - timedelta(seconds=10))))
    _res, live = service.poll_live(dbp, logs)
    assert live is not None  # playing right now

    with f.open("a") as fh:  # player leaves cleanly
        fh.write(leave(now - timedelta(seconds=2)))
    _res, live = service.poll_live(dbp, logs)
    assert live is None  # switched off on the very next poll


def test_clean_flag_is_saved_even_if_end_time_is_equal(tmp_path: Path) -> None:
    conn = db.open_db(tmp_path / "t.db")
    t = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    live = Session(5, "j", "ip", t, t + timedelta(minutes=10), clean_end=False)
    clean = Session(5, "j", "ip", t, t + timedelta(minutes=10), clean_end=True)
    with conn:
        assert db.upsert_session(conn, live) == "added"
        assert db.upsert_session(conn, clean) == "updated"
        assert db.upsert_session(conn, clean) == "unchanged"
    assert db.latest_session(conn).clean_end is True
    conn.close()
