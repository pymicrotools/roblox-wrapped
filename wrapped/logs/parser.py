"""Turn Roblox log files into play sessions.

ALL regexes for log lines live in this file. If a Roblox update changes the
log wording and sessions stop showing up, this is the only file to fix.

Log lines look like:
    2026-11-08T21:25:04.010Z,3.010506,7083f000,6 [FLog::Output] ! Joining game ...
The first field is a UTC timestamp.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

# --------------------------------------------------------------------------
# Regexes (keep every pattern here)
# --------------------------------------------------------------------------

# Start of every line: "2026-11-08T21:25:04.010Z,"
TIMESTAMP_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?)Z,")

# Joining a game (also happens after a teleport to another place):
# "[FLog::Output] ! Joining game '<job id>' place <place id> at <ip>"
JOIN_RE = re.compile(
    r"! Joining game '(?P<job_id>[0-9a-fA-F-]+)' place (?P<place_id>\d+) at (?P<ip>[\d.]+)"
)

# The public server address the client really connects to:
# "[FLog::Network] UDMUX Address = 128.116.5.33, Port = 60302 | RCC Server Address = ..."
SERVER_RE = re.compile(r"UDMUX Address = (?P<ip>[\d.]+), Port = (?P<port>\d+)")

# The player left the game (clicked Leave, or closed the game window):
LEAVE_RE = re.compile(r"\[FLog::SingleSurfaceApp\] leaveUGCGameInternal")

# The whole Roblox app is closing down cleanly:
SHUTDOWN_RE = re.compile(r"\[FLog::SessionTransitionFSM\] Tearing down\.")

# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------


@dataclass
class Session:
    """One stay in one game server."""

    place_id: int
    job_id: str
    server_ip: str
    start: datetime  # timezone-aware, UTC
    end: datetime  # timezone-aware, UTC
    clean_end: bool = True  # False = crash/force-quit; end guessed from last log line
    source_file: str = ""

    @property
    def duration(self) -> timedelta:
        return self.end - self.start


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------


def parse_timestamp(line: str) -> datetime | None:
    """Return the UTC time at the start of a log line, or None if it has none."""
    m = TIMESTAMP_RE.match(line)
    if not m:
        return None
    try:
        return datetime.fromisoformat(m.group(1)).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def parse_lines(lines: Iterable[str], source_file: str = "") -> list[Session]:
    """Build sessions from the lines of ONE log file. Never raises on odd lines."""
    sessions: list[Session] = []
    current: Session | None = None
    last_ts: datetime | None = None

    def close(end: datetime, clean: bool) -> None:
        nonlocal current
        if current is not None:
            current.end = max(end, current.start)
            current.clean_end = clean
            sessions.append(current)
            current = None

    for line in lines:
        ts = parse_timestamp(line)
        if ts is None:
            continue
        last_ts = ts

        join = JOIN_RE.search(line)
        if join:
            # Teleport: joining a new server ends the previous session.
            close(ts, clean=True)
            current = Session(
                place_id=int(join["place_id"]),
                job_id=join["job_id"],
                server_ip=join["ip"],
                start=ts,
                end=ts,
                source_file=source_file,
            )
            continue

        if current is None:
            continue

        server = SERVER_RE.search(line)
        if server:
            current.server_ip = server["ip"]
        elif LEAVE_RE.search(line) or SHUTDOWN_RE.search(line):
            close(ts, clean=True)

    # Still open at the end of the file -> crash / force quit. Use the last timestamp.
    if current is not None and last_ts is not None:
        close(last_ts, clean=False)

    return sessions


def parse_file(path: Path) -> list[Session]:
    """Parse one log file. Unreadable files give an empty list."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return parse_lines(f, source_file=path.name)
    except OSError:
        return []


def parse_files(paths: Iterable[Path]) -> list[Session]:
    """Parse many log files; result is sorted by start time."""
    sessions: list[Session] = []
    for path in paths:
        sessions.extend(parse_file(path))
    return sorted(sessions, key=lambda s: s.start)


# --------------------------------------------------------------------------
# Debug table:  python -m wrapped.logs.parser
# --------------------------------------------------------------------------


def format_duration(td: timedelta) -> str:
    total = int(td.total_seconds())
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m:02d}m {s:02d}s" if h else f"{m}m {s:02d}s"


def main() -> None:
    from wrapped.logs.locate import default_log_dir, find_log_files

    folder = default_log_dir()
    files = find_log_files()
    if not files:
        print(f"Couldn't find Roblox logs in {folder} — have you played Roblox on this computer?")
        return

    sessions = parse_files(files)
    print(f"Log folder: {folder}")
    print(f"Read {len(files)} log file(s), found {len(sessions)} session(s).\n")
    if not sessions:
        return

    header = f"{'Place ID':<16}{'Start (local)':<21}{'End (local)':<21}{'Duration':<12}{'Server IP':<17}Note"
    print(header)
    print("-" * len(header))
    for s in sessions:
        start = s.start.astimezone().strftime("%Y-%m-%d %H:%M:%S")
        end = s.end.astimezone().strftime("%Y-%m-%d %H:%M:%S")
        note = "" if s.clean_end else "no clean end (crash?)"
        print(f"{s.place_id:<16}{start:<21}{end:<21}{format_duration(s.duration):<12}{s.server_ip:<17}{note}")

    total = sum((s.duration for s in sessions), timedelta())
    print(f"\nTotal: {format_duration(total)}")


if __name__ == "__main__":
    main()
