"""All time math for the dashboard: calendar periods, splitting, comparisons.

Rules (from CLAUDE.md):
* Calendar periods in LOCAL time: Today = since 00:00, This Week = since Monday
  00:00, This Month = since the 1st, This Year = since Jan 1, All Time = everything.
* A session crossing a boundary (23:30 -> 00:45) is SPLIT by time.
* Storage is UTC. Every comparison here uses absolute timestamps, so DST
  (23 or 25 hour days) can never create or lose time.

Pure functions: no database, no UI. Easy to test.
"""

from __future__ import annotations

import bisect
import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone, tzinfo
from enum import Enum
from zoneinfo import ZoneInfo

from wrapped.logs.parser import Session


# Sessions shorter than this stay in the database but are ignored by every
# stat and share card (accidental joins, instant crashes). Change it here only.
MIN_SESSION_SECONDS = 60


class Period(Enum):
    TODAY = "today"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"
    ALL = "all"


PERIOD_LABELS = {
    Period.TODAY: "Today",
    Period.WEEK: "This Week",
    Period.MONTH: "This Month",
    Period.YEAR: "This Year",
    Period.ALL: "All Time",
}
# Words used in "Weekly Wrapped unlocks in N days" and "vs last week".
PERIOD_NAMES = {
    Period.TODAY: ("Daily", "yesterday"),
    Period.WEEK: ("Weekly", "last week"),
    Period.MONTH: ("Monthly", "last month"),
    Period.YEAR: ("Yearly", "last year"),
    Period.ALL: ("All-time", ""),
}
# Days of tracked history needed before a tab unlocks.
MIN_TRACKED_DAYS = {Period.WEEK: 7, Period.MONTH: 30, Period.YEAR: 365}

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


# --------------------------------------------------------------------------
# Time zone + small helpers
# --------------------------------------------------------------------------


def local_zone() -> tzinfo:
    """The computer's time zone WITH daylight-saving rules (falls back to a fixed offset)."""
    try:
        target = os.path.realpath("/etc/localtime")  # macOS / Linux
        if "zoneinfo/" in target:
            return ZoneInfo(target.split("zoneinfo/", 1)[1])
    except Exception:  # noqa: BLE001 - any failure just means "use the fallback"
        pass
    return datetime.now().astimezone().tzinfo or timezone.utc


def _midnight(d: date, tz: tzinfo) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=tz)


def _add_months(d: date, n: int) -> date:
    m = d.year * 12 + (d.month - 1) + n
    return date(m // 12, m % 12 + 1, 1)


def _ts(dt: datetime) -> float:
    return dt.timestamp()


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


# --------------------------------------------------------------------------
# Period bounds
# --------------------------------------------------------------------------


def period_start(period: Period, now: datetime, first_session: datetime | None = None) -> datetime:
    """Start of the calendar period containing ``now`` (``now`` must be in local time)."""
    tz = now.tzinfo
    d = now.date()
    if period is Period.TODAY:
        return _midnight(d, tz)
    if period is Period.WEEK:
        return _midnight(d - timedelta(days=d.weekday()), tz)
    if period is Period.MONTH:
        return _midnight(d.replace(day=1), tz)
    if period is Period.YEAR:
        return _midnight(d.replace(month=1, day=1), tz)
    if first_session is not None:
        return _midnight(first_session.astimezone(tz).date(), tz)
    return _midnight(d, tz)


def previous_bounds(period: Period, now: datetime) -> tuple[datetime, datetime] | None:
    """Same stretch of the PREVIOUS period, for a fair comparison.

    On Wednesday 15:00, "This Week" is compared with last Monday 00:00 ->
    last Wednesday 15:00 (not the whole of last week). All Time has none.
    """
    if period is Period.ALL:
        return None
    start = period_start(period, now)
    d = start.date()
    if period is Period.TODAY:
        prev_d = d - timedelta(days=1)
    elif period is Period.WEEK:
        prev_d = d - timedelta(days=7)
    elif period is Period.MONTH:
        prev_d = _add_months(d, -1)
    else:
        prev_d = date(d.year - 1, 1, 1)
    prev_start = _midnight(prev_d, now.tzinfo)
    elapsed = timedelta(seconds=_ts(now) - _ts(start))
    prev_end_ts = min(_ts(prev_start) + elapsed.total_seconds(), _ts(start))
    return prev_start, datetime.fromtimestamp(prev_end_ts, tz=now.tzinfo)


def seconds_in_window(sessions: Sequence[Session], start: datetime, end: datetime) -> float:
    """Total play time inside [start, end]; sessions are clipped (split) at the edges."""
    w0, w1 = _ts(start), _ts(end)
    return sum(_overlap(_ts(s.start), _ts(s.end), w0, w1) for s in sessions)


# --------------------------------------------------------------------------
# Chart series (bars)
# --------------------------------------------------------------------------


@dataclass
class Bucket:
    label: str
    seconds: float
    start: datetime
    title: str = ""  # nicer text for tooltips, e.g. "Tuesday 9 Dec"


@dataclass
class Series:
    buckets: list[Bucket]
    label_every: int = 1  # show every Nth x-label so they never overlap


def _bucket_edges(period: Period, now: datetime, first_session: datetime | None) -> tuple[list[datetime], list[str], list[str], int]:
    """Bucket boundaries (n+1 local datetimes), labels, tooltip titles, label_every."""
    tz, d = now.tzinfo, now.date()
    if period is Period.TODAY:
        edges = [datetime(d.year, d.month, d.day, h, tzinfo=tz) for h in range(24)]
        edges.append(_midnight(d + timedelta(days=1), tz))
        labels = [f"{h}" for h in range(24)]
        titles = [f"{h:02d}:00" for h in range(24)]
        return edges, labels, titles, 6
    if period is Period.WEEK:
        mon = d - timedelta(days=d.weekday())
        days = [mon + timedelta(days=i) for i in range(7)]
        edges = [_midnight(x, tz) for x in days] + [_midnight(mon + timedelta(days=7), tz)]
        return edges, list(_DAYS), [f"{_DAYS[x.weekday()]} {x.day} {_MONTHS[x.month - 1]}" for x in days], 1
    if period is Period.MONTH:
        first = d.replace(day=1)
        nxt = _add_months(first, 1)
        n = (nxt - first).days
        days = [first + timedelta(days=i) for i in range(n)]
        edges = [_midnight(x, tz) for x in days] + [_midnight(nxt, tz)]
        return edges, [str(x.day) for x in days], [f"{_DAYS[x.weekday()]} {x.day} {_MONTHS[x.month - 1]}" for x in days], 5
    # YEAR and ALL are drawn per month.
    if period is Period.YEAR:
        first = date(d.year, 1, 1)
        months = [_add_months(first, i) for i in range(12)]
    else:
        cur = d.replace(day=1)
        f = first_session.astimezone(tz).date().replace(day=1) if first_session else cur
        f = min(f, _add_months(cur, -5))  # at least 6 bars so the chart isn't one lonely bar
        count = (cur.year - f.year) * 12 + cur.month - f.month + 1
        months = [_add_months(f, i) for i in range(count)]
    edges = [_midnight(m, tz) for m in months] + [_midnight(_add_months(months[-1], 1), tz)]
    labels = [_MONTHS[m.month - 1] + (f" '{m.year % 100:02d}" if m.month == 1 and period is Period.ALL else "") for m in months]
    titles = [f"{_MONTHS[m.month - 1]} {m.year}" for m in months]
    return edges, labels, titles, 1 if len(months) <= 12 else 3


def build_series(sessions: Sequence[Session], period: Period, now: datetime, first_session: datetime | None = None) -> Series:
    edges, labels, titles, every = _bucket_edges(period, now, first_session)
    b = [_ts(e) for e in edges]
    secs = [0.0] * (len(b) - 1)
    for s in sessions:
        s0, e0 = max(_ts(s.start), b[0]), min(_ts(s.end), b[-1])
        if e0 <= s0:
            continue
        i = max(0, bisect.bisect_right(b, s0) - 1)
        while i < len(secs) and b[i] < e0:
            secs[i] += _overlap(s0, e0, b[i], b[i + 1])
            i += 1
    buckets = [Bucket(labels[i], secs[i], edges[i], titles[i]) for i in range(len(secs))]
    return Series(buckets, every)


# --------------------------------------------------------------------------
# Other per-day / per-hour numbers
# --------------------------------------------------------------------------


def seconds_per_day(sessions: Sequence[Session], tz: tzinfo) -> dict[date, float]:
    """Play seconds for every local calendar day (sessions split at midnight)."""
    out: dict[date, float] = {}
    for s in sessions:
        d = s.start.astimezone(tz).date()
        last = s.end.astimezone(tz).date()
        s0, s1 = _ts(s.start), _ts(s.end)
        while d <= last:
            nxt = d + timedelta(days=1)
            secs = _overlap(s0, s1, _ts(_midnight(d, tz)), _ts(_midnight(nxt, tz)))
            if secs > 0:
                out[d] = out.get(d, 0.0) + secs
            d = nxt
    return out


def current_streak(day_seconds: dict[date, float], today: date, min_seconds: float = 60.0) -> int:
    """Consecutive days with play, ending today (or yesterday if you haven't played yet today)."""
    played = {d for d, s in day_seconds.items() if s >= min_seconds}
    d = today if today in played else today - timedelta(days=1)
    n = 0
    while d in played:
        n += 1
        d -= timedelta(days=1)
    return n


def seconds_per_hour_of_day(sessions: Sequence[Session], start: datetime, end: datetime, tz: tzinfo) -> list[float]:
    """24 numbers: how much play happened during each local clock hour (0..23)."""
    hours = [0.0] * 24
    w0, w1 = _ts(start), _ts(end)
    for s in sessions:
        cur, stop = max(_ts(s.start), w0), min(_ts(s.end), w1)
        while cur < stop:
            local = datetime.fromtimestamp(cur, tz)
            hour_start = local.replace(minute=0, second=0, microsecond=0)
            nxt = min(stop, _ts(hour_start) + 3600)
            if nxt <= cur:  # safety net against odd DST edges
                nxt = min(stop, cur + 60)
            hours[local.hour] += nxt - cur
            cur = nxt
    return hours


# --------------------------------------------------------------------------
# The big summary
# --------------------------------------------------------------------------


@dataclass
class PlaceTotal:
    seconds: float = 0.0
    sessions: int = 0


@dataclass
class PeriodStats:
    period: Period
    start: datetime
    end: datetime
    total_seconds: float = 0.0
    session_count: int = 0
    longest_seconds: float = 0.0
    per_place: dict[int, PlaceTotal] = field(default_factory=dict)
    series: Series = field(default_factory=lambda: Series([]))
    hour_seconds: list[float] = field(default_factory=lambda: [0.0] * 24)
    previous_seconds: float | None = None  # None = no comparison possible
    streak: int = 0
    tracked_days: int = 0
    first_session: datetime | None = None
    locked: bool = False
    unlock_in_days: int = 0

    @property
    def delta_seconds(self) -> float | None:
        return None if self.previous_seconds is None else self.total_seconds - self.previous_seconds

    @property
    def most_active_hour(self) -> int | None:
        if max(self.hour_seconds) <= 0:
            return None
        return max(range(24), key=lambda h: self.hour_seconds[h])


def compute_stats(
    sessions: Sequence[Session],
    period: Period,
    now: datetime | None = None,
    tz: tzinfo | None = None,
) -> PeriodStats:
    """Everything the dashboard needs for one tab."""
    tz = tz or local_zone()
    now = (now or datetime.now(timezone.utc)).astimezone(tz)
    sessions = [s for s in sessions if (s.end - s.start).total_seconds() >= MIN_SESSION_SECONDS]
    first = min((s.start for s in sessions), default=None)
    start = period_start(period, now, first)
    st = PeriodStats(period=period, start=start, end=now, first_session=first)

    # Roblox gives each session an end, but never trust the future.
    w0, w1 = _ts(start), _ts(now)
    for s in sessions:
        secs = _overlap(_ts(s.start), _ts(s.end), w0, w1)
        if secs <= 0:
            continue
        st.total_seconds += secs
        st.session_count += 1
        st.longest_seconds = max(st.longest_seconds, secs)
        pt = st.per_place.setdefault(s.place_id, PlaceTotal())
        pt.seconds += secs
        pt.sessions += 1

    st.series = build_series(sessions, period, now, first)
    st.hour_seconds = seconds_per_hour_of_day(sessions, start, now, tz)

    prev = previous_bounds(period, now)
    if prev is not None:
        st.previous_seconds = seconds_in_window(sessions, *prev)

    st.streak = current_streak(seconds_per_day(sessions, tz), now.date())

    if first is not None:
        st.tracked_days = (now.date() - first.astimezone(tz).date()).days + 1
    need = MIN_TRACKED_DAYS.get(period, 0)
    st.locked = st.tracked_days < need
    st.unlock_in_days = max(0, need - st.tracked_days)
    return st
