"""Parser tests. Fixtures are real log line shapes with made-up IDs/IPs."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from wrapped.logs import locate
from wrapped.logs.parser import (
    JOIN_RE,
    LEAVE_RE,
    SERVER_RE,
    SHUTDOWN_RE,
    parse_file,
    parse_files,
    parse_lines,
    parse_timestamp,
)

FIX = Path(__file__).parent / "fixtures"


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


def test_timestamp_is_utc() -> None:
    ts = parse_timestamp("2026-01-02T10:00:04.010Z,3.01,abc,6 hello")
    assert ts == utc(2026, 1, 2, 10, 0, 4, 10000)


def test_timestamp_missing_or_garbage() -> None:
    assert parse_timestamp("no timestamp here") is None
    assert parse_timestamp("") is None
    assert parse_timestamp("2026-13-45T99:99:99Z,") is None


def test_join_regex() -> None:
    line = "2026-01-02T10:00:04.010Z,3,x,6 [FLog::Output] ! Joining game '11111111-aaaa-4bbb-8ccc-000000000001' place 1000000001 at 10.0.0.1"
    m = JOIN_RE.search(line)
    assert m
    assert m["job_id"] == "11111111-aaaa-4bbb-8ccc-000000000001"
    assert m["place_id"] == "1000000001"
    assert m["ip"] == "10.0.0.1"


def test_server_regex() -> None:
    line = "[FLog::Network] UDMUX Address = 203.0.113.10, Port = 60302 | RCC Server Address = 10.0.0.1, Port = 60302"
    m = SERVER_RE.search(line)
    assert m and m["ip"] == "203.0.113.10" and m["port"] == "60302"


def test_leave_regex_ignores_noop_leave() -> None:
    assert LEAVE_RE.search("[FLog::SingleSurfaceApp] leaveUGCGameInternal")
    assert not LEAVE_RE.search("[FLog::SingleSurfaceApp] leaveUGCGame: ... no-op, not in-game")


def test_shutdown_regex() -> None:
    assert SHUTDOWN_RE.search("[FLog::SessionTransitionFSM] Tearing down.")


def test_teleport_makes_two_sessions() -> None:
    s = parse_file(FIX / "clean_with_teleport.log")
    assert len(s) == 2
    first, second = s

    assert first.place_id == 1000000001
    assert first.job_id == "11111111-aaaa-4bbb-8ccc-000000000001"
    assert first.server_ip == "203.0.113.10"  # public UDMUX address wins
    assert first.start == utc(2026, 1, 2, 10, 0, 4, 10000)
    assert first.end == utc(2026, 1, 2, 10, 10, 0, 413000)  # ends when next join starts
    assert first.clean_end

    assert second.place_id == 1000000002
    assert second.server_ip == "203.0.113.20"
    assert second.end == utc(2026, 1, 2, 10, 25, 30, 542000)  # leave line
    assert second.clean_end
    assert second.source_file == "clean_with_teleport.log"


def test_crash_ends_at_last_timestamp() -> None:
    (s,) = parse_file(FIX / "crash_no_end.log")
    assert s.place_id == 1000000003
    assert not s.clean_end
    assert s.end == utc(2026, 1, 3, 20, 45, 12, 345000)
    assert s.duration == timedelta(minutes=45, seconds=8, milliseconds=335)


def test_no_game_means_no_sessions() -> None:
    assert parse_file(FIX / "no_game.log") == []


def test_garbage_never_crashes() -> None:
    lines = ["", "\x00\x01", "2026-01-01T00:00:00Z,", "! Joining game 'zzz' place abc at x", "ünïcödé ✓"]
    assert parse_lines(lines) == []


def test_missing_file_is_empty(tmp_path: Path) -> None:
    assert parse_file(tmp_path / "nope.log") == []


def test_parse_files_sorted_by_start() -> None:
    files = [FIX / "crash_no_end.log", FIX / "clean_with_teleport.log"]
    starts = [s.start for s in parse_files(files)]
    assert starts == sorted(starts) and len(starts) == 3


def test_find_log_files_skips_crash_and_installer(tmp_path: Path) -> None:
    for name in [
        "0.1_2026_Player_aaa_last.log",
        "0.1_2026_Player_bbb_CrashHandler_last.log",
        "RobloxPlayerInstaller_2026.log",
    ]:
        (tmp_path / name).write_text("x")
    found = locate.find_log_files(tmp_path)
    assert [p.name for p in found] == ["0.1_2026_Player_aaa_last.log"]


def test_find_log_files_missing_folder(tmp_path: Path) -> None:
    assert locate.find_log_files(tmp_path / "does-not-exist") == []
