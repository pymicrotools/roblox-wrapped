"""Period math: boundaries, splitting, DST, comparisons, streaks, locking."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from wrapped.data.db import GameInfo
from wrapped.logs.parser import Session
from wrapped.stats.games import merge_games
from wrapped.stats.labels import format_delta, format_duration, fun_label
from wrapped.stats.periods import (
    MIN_SESSION_SECONDS,
    Period,
    PlaceTotal,
    build_series,
    compute_stats,
    current_streak,
    period_start,
    previous_bounds,
    seconds_in_window,
    seconds_per_day,
)

UTC = timezone.utc
BERLIN = ZoneInfo("Europe/Berlin")  # UTC+1 in winter, +2 in summer
NY = ZoneInfo("America/New_York")


def sess(start: datetime, minutes: float, place: int = 1, job: str = "j") -> Session:
    return Session(place, f"{job}{start.isoformat()}", "1.1.1.1", start, start + timedelta(minutes=minutes))


def local(y, m, d, h=0, mi=0, tz=BERLIN) -> datetime:
    return datetime(y, m, d, h, mi, tzinfo=tz)


# ---- boundaries ----------------------------------------------------------


def test_week_starts_monday_midnight() -> None:
    wed = local(2026, 12, 9, 15, 30)  # a Wednesday
    assert period_start(Period.WEEK, wed) == local(2026, 12, 7)
    sun = local(2026, 12, 13, 23, 59)
    assert period_start(Period.WEEK, sun) == local(2026, 12, 7)
    mon = local(2026, 12, 14, 0, 0)
    assert period_start(Period.WEEK, mon) == local(2026, 12, 14)


def test_month_year_today_starts() -> None:
    now = local(2026, 12, 9, 15)
    assert period_start(Period.TODAY, now) == local(2026, 12, 9)
    assert period_start(Period.MONTH, now) == local(2026, 12, 1)
    assert period_start(Period.YEAR, now) == local(2026, 1, 1)


def test_all_starts_at_first_session_day() -> None:
    first = local(2026, 3, 5, 18, 0)
    assert period_start(Period.ALL, local(2026, 12, 9), first) == local(2026, 3, 5)


# ---- splitting -----------------------------------------------------------


def test_session_across_midnight_is_split() -> None:
    s = sess(local(2026, 12, 8, 23, 30), 75)  # 23:30 -> 00:45
    mon_end = local(2026, 12, 9)
    assert seconds_in_window([s], local(2026, 12, 8), mon_end) == 30 * 60
    assert seconds_in_window([s], mon_end, local(2026, 12, 10)) == 45 * 60
    days = seconds_per_day([s], BERLIN)
    assert days == {date(2026, 12, 8): 1800, date(2026, 12, 9): 2700}


def test_session_across_week_boundary() -> None:
    s = sess(local(2026, 12, 6, 23, 0), 120)  # Sun 23:00 -> Mon 01:00
    now = local(2026, 12, 9, 12)
    st = compute_stats([s], Period.WEEK, now, BERLIN)
    assert st.total_seconds == 3600  # only the Monday hour counts


def test_session_across_month_and_year_boundary() -> None:
    s = sess(local(2026, 12, 31, 23, 0), 120)
    jan = compute_stats([s], Period.YEAR, local(2027, 1, 5), BERLIN)
    assert jan.total_seconds == 3600
    dec = compute_stats([s], Period.MONTH, local(2026, 12, 31, 23, 30), BERLIN)
    assert dec.total_seconds == 1800  # only up to "now"
    month = compute_stats([s], Period.MONTH, local(2027, 1, 20), BERLIN)
    assert month.total_seconds == 3600


def test_future_part_of_session_is_ignored() -> None:
    s = sess(local(2026, 12, 9, 10), 120)
    st = compute_stats([s], Period.TODAY, local(2026, 12, 9, 11), BERLIN)
    assert st.total_seconds == 3600


# ---- DST -----------------------------------------------------------------


def test_dst_spring_forward_day_has_no_phantom_hour() -> None:
    # New York, 8 Mar 2026: 02:00 -> 03:00 doesn't exist. 01:30 EST -> 03:30 EDT is 1 real hour.
    start = datetime(2026, 3, 8, 6, 30, tzinfo=UTC)  # 01:30 EST
    s = Session(1, "j", "ip", start, start + timedelta(hours=1))
    now = datetime(2026, 3, 8, 23, 0, tzinfo=NY)
    st = compute_stats([s], Period.TODAY, now, NY)
    assert st.total_seconds == 3600
    assert len(st.series.buckets) == 24
    assert abs(sum(b.seconds for b in st.series.buckets) - 3600) < 1
    assert abs(sum(st.hour_seconds) - 3600) < 1


def test_dst_fall_back_day_counts_all_25_hours() -> None:
    # 1 Nov 2026: 25 hour day in New York. Play from 00:00 EDT for 25 real hours.
    start = datetime(2026, 11, 1, 4, 0, tzinfo=UTC)
    s = Session(1, "j", "ip", start, start + timedelta(hours=25))
    now = datetime(2026, 11, 2, 12, 0, tzinfo=NY)
    day = compute_stats([s], Period.TODAY, datetime(2026, 11, 1, 23, 59, tzinfo=NY), NY)
    assert day.total_seconds == 25 * 3600 - 60  # the 25-hour day, minus the last minute
    assert seconds_per_day([s], NY)[date(2026, 11, 1)] == 25 * 3600
    assert compute_stats([s], Period.ALL, now, NY).total_seconds == 25 * 3600


def test_week_in_dst_change_still_starts_monday_midnight() -> None:
    now = datetime(2026, 3, 10, 12, tzinfo=NY)  # week of the spring-forward
    assert period_start(Period.WEEK, now) == datetime(2026, 3, 9, tzinfo=NY)
    now2 = datetime(2026, 3, 8, 12, tzinfo=NY)  # Sunday after switch
    assert period_start(Period.WEEK, now2) == datetime(2026, 3, 2, tzinfo=NY)


# ---- comparisons ---------------------------------------------------------


def test_comparison_uses_same_elapsed_span() -> None:
    now = local(2026, 12, 9, 15)  # Wed 15:00
    prev = previous_bounds(Period.WEEK, now)
    assert prev is not None
    assert prev == (local(2026, 11, 30), local(2026, 12, 2, 15))  # last Mon 00:00 -> last Wed 15:00
    # play last Wed 16:00 must NOT count; last Tue 10:00 must
    last_tue = sess(local(2026, 12, 1, 10), 60)
    last_wed_late = sess(local(2026, 12, 2, 16), 60)
    this_week = sess(local(2026, 12, 7, 10), 120)
    st = compute_stats([last_tue, last_wed_late, this_week], Period.WEEK, now, BERLIN)
    assert st.total_seconds == 7200
    assert st.previous_seconds == 3600
    assert st.delta_seconds == 3600


def test_comparison_month_and_year_and_all() -> None:
    now = local(2026, 3, 31, 12)
    prev = previous_bounds(Period.MONTH, now)
    assert prev is not None and prev[0] == local(2026, 2, 1)
    assert prev[1] <= local(2026, 3, 1)  # capped: February is shorter
    assert previous_bounds(Period.YEAR, now)[0] == local(2025, 1, 1)
    assert previous_bounds(Period.ALL, now) is None
    assert compute_stats([], Period.ALL, now, BERLIN).delta_seconds is None


# ---- series --------------------------------------------------------------


def test_week_series_has_seven_bars_monday_first() -> None:
    now = local(2026, 12, 9, 15)
    series = build_series([sess(local(2026, 12, 8, 10), 90)], Period.WEEK, now)
    assert [b.label for b in series.buckets] == ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    assert series.buckets[1].seconds == 5400
    assert sum(b.seconds for b in series.buckets) == 5400


def test_month_series_length_and_year_series() -> None:
    assert len(build_series([], Period.MONTH, local(2026, 2, 10)).buckets) == 28
    assert len(build_series([], Period.MONTH, local(2026, 12, 10)).buckets) == 31
    year = build_series([sess(local(2026, 3, 5, 12), 60)], Period.YEAR, local(2026, 12, 10))
    assert len(year.buckets) == 12 and year.buckets[2].seconds == 3600


def test_all_series_has_at_least_six_months() -> None:
    now = local(2026, 12, 10)
    s = sess(local(2026, 12, 1, 12), 60)
    assert len(build_series([s], Period.ALL, now, s.start).buckets) == 6


def test_today_series_24_hours() -> None:
    now = local(2026, 12, 9, 15)
    series = build_series([sess(local(2026, 12, 9, 13, 30), 60)], Period.TODAY, now)
    assert len(series.buckets) == 24
    assert series.buckets[13].seconds == 1800 and series.buckets[14].seconds == 1800


# ---- extras --------------------------------------------------------------


def test_streak_counts_back_from_today_or_yesterday() -> None:
    today = date(2026, 12, 9)
    days = {today - timedelta(days=i): 3600.0 for i in range(1, 4)}  # not played today yet
    assert current_streak(days, today) == 3
    days[today] = 3600.0
    assert current_streak(days, today) == 4
    assert current_streak({today - timedelta(days=3): 3600.0}, today) == 0  # broken
    assert current_streak({today: 10.0}, today) == 0  # under a minute doesn't count


def test_locked_tabs_and_unlock_countdown() -> None:
    now = local(2026, 12, 13, 12)
    first = sess(local(2026, 12, 2, 12), 30)  # 12 days tracked
    month = compute_stats([first], Period.MONTH, now, BERLIN)
    assert month.tracked_days == 12 and month.locked and month.unlock_in_days == 18
    assert not compute_stats([first], Period.WEEK, now, BERLIN).locked
    assert compute_stats([first], Period.YEAR, now, BERLIN).locked
    assert not compute_stats([first], Period.ALL, now, BERLIN).locked
    assert not compute_stats([first], Period.TODAY, now, BERLIN).locked


def test_empty_sessions_are_fine() -> None:
    st = compute_stats([], Period.WEEK, local(2026, 12, 9), BERLIN)
    assert st.total_seconds == 0 and st.most_active_hour is None and st.tracked_days == 0


def test_longest_session_and_most_active_hour() -> None:
    now = local(2026, 12, 9, 23)
    st = compute_stats(
        [sess(local(2026, 12, 9, 20), 30), sess(local(2026, 12, 9, 21, 0), 90, job="b")], Period.TODAY, now, BERLIN
    )
    assert st.session_count == 2 and st.longest_seconds == 5400
    assert st.most_active_hour == 21


# ---- games + labels + format ---------------------------------------------


def test_places_of_one_universe_are_merged() -> None:
    per_place = {1: PlaceTotal(600, 1), 2: PlaceTotal(300, 2), 3: PlaceTotal(100, 1)}
    infos = {
        1: GameInfo(1, universe_id=9, name="Big Game", icon_path="/i.png"),
        2: GameInfo(2, universe_id=9, name="Big Game"),
    }
    games = merge_games(per_place, infos)
    assert [g.name for g in games] == ["Big Game", "Place 3"]
    assert games[0].seconds == 900 and games[0].sessions == 3 and games[0].icon_path == "/i.png"
    assert games[0].known and not games[1].known


def test_format_duration() -> None:
    assert format_duration(0) == "0m"
    assert format_duration(59 * 60) == "59m"
    assert format_duration(3600) == "1h"
    assert format_duration(47 * 3600 + 12 * 60) == "47h 12m"
    assert format_duration(3600 + 5 * 60) == "1h 05m"
    assert format_delta(-12000) == "3h 20m" and format_delta(20) == "under 1m"


def test_fun_labels() -> None:
    now = local(2026, 12, 9, 23, 59)
    night = compute_stats([sess(local(2026, 12, 9, 23, 0), 59)], Period.TODAY, now, BERLIN)
    night.total_seconds = 3 * 3600
    assert fun_label(night, 0.3, 3) == "Night Owl"
    assert fun_label(night, 0.9, 3) == "Loyal Fan"
    assert fun_label(night, 0.3, 12) == "Explorer"
    assert fun_label(compute_stats([], Period.TODAY, now, BERLIN), 0, 0) is None


def test_sessions_under_the_cutoff_are_ignored_everywhere() -> None:
    now = local(2026, 12, 9, 23)
    blip = sess(local(2026, 12, 9, 10), (MIN_SESSION_SECONDS - 1) / 60)
    real = sess(local(2026, 12, 9, 12), MIN_SESSION_SECONDS / 60, job="r")  # exactly the cutoff counts
    st = compute_stats([blip], Period.TODAY, now, BERLIN)
    assert st.total_seconds == 0 and st.session_count == 0 and st.streak == 0 and st.tracked_days == 0
    st = compute_stats([blip, real], Period.TODAY, now, BERLIN)
    assert st.session_count == 1 and st.total_seconds == MIN_SESSION_SECONDS


def test_format_ago_and_bytes() -> None:
    from wrapped.stats.labels import format_ago, format_bytes

    assert format_ago(5) == "just now" and format_ago(59) == "just now"
    assert format_ago(60) == "1 minute ago" and format_ago(5 * 60) == "5 minutes ago"
    assert format_ago(3 * 3600) == "3 hours ago" and format_ago(2 * 86400 + 5) == "2 days ago"
    assert format_bytes(0) == "0 B" and format_bytes(999) == "999 B"
    assert format_bytes(12_000) == "12 KB" and format_bytes(1_234_000) == "1.2 MB" and format_bytes(45_600_000) == "46 MB"
