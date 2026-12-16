"""Share-card tests: sizes, toggles, odd data, threads, text fitting, export."""

import hashlib
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from PIL import Image

from wrapped.cards import export
from wrapped.cards.render import (
    THEMES,
    CardData,
    CardFormat,
    CardGame,
    CardOptions,
    build_card_data,
    date_range_text,
    fit_text,
    font,
    icon_tile,
    render_card,
    text_width,
)
from wrapped.data.service import DashData
from wrapped.logs.parser import Session
from wrapped.stats.games import GameTotal
from wrapped.stats.periods import Period, compute_stats

H = 3600


def sample(**kw) -> CardData:
    base = dict(
        title="My Week on Roblox",
        date_range="Dec 8–14",
        total_seconds=47 * H + 12 * 60,
        delta=("+3h 20m vs last week", "up"),
        games=[CardGame(f"Game {i}", (10 - i) * H) for i in range(6)],
        streak=6,
        label="Night Owl",
    )
    base.update(kw)
    return CardData(**base)


def digest(img: Image.Image) -> str:
    return hashlib.sha256(img.tobytes()).hexdigest()


@pytest.mark.parametrize("fmt,size", [(CardFormat.STORY, (1080, 1920)), (CardFormat.SQUARE, (1080, 1080))])
def test_sizes_for_every_theme(fmt: CardFormat, size: tuple[int, int]) -> None:
    for key in THEMES:
        img = render_card(sample(), CardOptions(format=fmt, theme_key=key))
        assert img.size == size and img.mode == "RGB"


def test_there_are_three_to_five_themes() -> None:
    assert 3 <= len(THEMES) <= 5


def test_same_input_same_picture() -> None:
    assert digest(render_card(sample())) == digest(render_card(sample()))


def test_themes_and_formats_look_different() -> None:
    a = digest(render_card(sample(), CardOptions(theme_key="scoreboard")))
    b = digest(render_card(sample(), CardOptions(theme_key="night")))
    assert a != b


@pytest.mark.parametrize("attr", ["show_total", "show_games", "show_streak", "show_label"])
def test_each_toggle_changes_the_card(attr: str) -> None:
    on = digest(render_card(sample(), CardOptions()))
    off = digest(render_card(sample(), CardOptions(**{attr: False})))
    assert on != off


def test_everything_switched_off_still_renders() -> None:
    img = render_card(sample(), CardOptions(show_total=False, show_games=False, show_streak=False, show_label=False))
    assert img.size == (1080, 1920)


def test_zero_data_and_no_games() -> None:
    img = render_card(CardData("My Day on Roblox", "Dec 14"), CardOptions(format=CardFormat.SQUARE))
    assert img.size == (1080, 1080)


def test_huge_totals_and_long_emoji_names_do_not_crash() -> None:
    games = [CardGame("Ultra Mega Super Duper Long Game Name That Never Ends 🎄🔥❄️ " * 3, 500 * H)] + [
        CardGame("日本語のゲーム名 ★ ✨", 2 * H), CardGame("", 1 * H), CardGame("   ", 60), CardGame("A", 30)
    ]
    for fmt in CardFormat:
        render_card(sample(total_seconds=1234 * H + 59 * 60, games=games), CardOptions(format=fmt))


def test_missing_or_broken_icons_use_a_placeholder(tmp_path: Path) -> None:
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not an image")
    for path in (None, str(tmp_path / "nope.png"), str(bad)):
        tile = icon_tile(path, "Skyline Racers", 100, 20, THEMES["scoreboard"])
        assert tile.size == (100, 100) and tile.getpixel((50, 50))[3] == 255  # opaque in the middle
        assert tile.getpixel((0, 0))[3] == 0  # rounded corner is transparent


def test_real_icon_is_used(tmp_path: Path) -> None:
    p = tmp_path / "icon.png"
    Image.new("RGB", (64, 64), (255, 0, 0)).save(p)
    tile = icon_tile(str(p), "x", 100, 20, THEMES["scoreboard"])
    assert tile.getpixel((50, 50))[:3] == (255, 0, 0)


def test_long_text_is_shortened_to_fit() -> None:
    f = font("inter", 40, 700)
    s = fit_text("A very long game name that cannot possibly fit 🎄 in the space", f, 300)
    assert s.endswith("…") and text_width(s, f) <= 300
    assert fit_text("Short", f, 300) == "Short"


def test_bundled_fonts_are_really_used() -> None:
    for fam, name in (("outfit", "Outfit-Variable.ttf"), ("inter", "Inter-Variable.ttf")):
        assert str(font(fam, 40, 700).path).endswith(name)


def test_rendering_from_several_threads_at_once() -> None:
    results: list[str] = []
    errors: list[Exception] = []

    def work() -> None:
        try:
            results.append(digest(render_card(sample(), CardOptions(format=CardFormat.SQUARE))))
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=work) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and len(set(results)) == 1 and len(results) == 4


def test_no_logo_files_are_shipped_with_cards() -> None:
    # The renderer only uses fonts and the player's own game icons.
    import wrapped.cards.render as r

    assert "logo" not in Path(r.__file__).read_text().lower().replace("no roblox logo", "")


# ---- building card data ---------------------------------------------------


def make_dash(period: Period = Period.WEEK) -> DashData:
    tz = ZoneInfo("Europe/Berlin")
    now = datetime(2026, 12, 9, 15, tzinfo=tz)  # a Wednesday
    mk = lambda day, h, mins, place, job: Session(  # noqa: E731
        place, job, "ip", datetime(2026, 12, day, h, tzinfo=tz), datetime(2026, 12, day, h, tzinfo=tz) + timedelta(minutes=mins)
    )
    sessions = [mk(7, 10, 120, 1, "a"), mk(8, 22, 90, 2, "b"), mk(2, 10, 30, 1, "c"), mk(1, 9, 5, 3, "d")]
    stats = compute_stats(sessions, period, now, tz)
    games = [GameTotal("p1", "Game One", 7200, 1, [1]), GameTotal("p2", "Game Two", 5400, 1, [2])]
    return DashData(stats=stats, games=games, label="Chill Player")


def test_build_card_data_from_dashboard_numbers() -> None:
    d = build_card_data(make_dash())
    assert d.title == "My Week on Roblox" and d.date_range == "Dec 7–13"
    assert d.total_seconds == 12600
    assert [g.name for g in d.games] == ["Game One", "Game Two"]
    assert d.delta and d.delta[0] == "+2h 55m vs last week" and d.delta[1] == "up"
    assert d.label == "Chill Player"


def test_all_time_has_no_comparison_chip() -> None:
    assert build_card_data(make_dash(Period.ALL)).delta is None


def test_card_data_keeps_at_most_five_games() -> None:
    dash = make_dash()
    dash.games = [GameTotal(f"p{i}", f"G{i}", 100 - i, 1) for i in range(9)]
    assert len(build_card_data(dash).games) == 5


def test_date_range_text() -> None:
    d = lambda y, m, day: datetime(y, m, day).date()  # noqa: E731
    assert date_range_text(Period.TODAY, d(2026, 12, 14), d(2026, 12, 14)) == "Dec 14"
    assert date_range_text(Period.WEEK, d(2026, 12, 8), d(2026, 12, 10)) == "Dec 8–14"
    assert date_range_text(Period.WEEK, d(2026, 11, 30), d(2026, 12, 2)) == "Nov 30 – Dec 6"
    assert date_range_text(Period.MONTH, d(2026, 12, 1), d(2026, 12, 14)) == "December 2026"
    assert date_range_text(Period.YEAR, d(2026, 1, 1), d(2026, 12, 14)) == "2026"
    assert date_range_text(Period.ALL, d(2026, 11, 8), d(2026, 12, 14)) == "Since Nov 8, 2026"


# ---- export ---------------------------------------------------------------


def test_save_png_never_overwrites(tmp_path: Path) -> None:
    img = Image.new("RGB", (10, 10), "red")
    name = export.card_filename(Period.WEEK, CardFormat.STORY, datetime(2026, 12, 14, 9, 5, 7))
    assert name == "roblox-wrapped-week-story-20261214-090507.png"
    a = export.save_png(img, tmp_path / "new" / "folder", name)
    b = export.save_png(img, tmp_path / "new" / "folder", name)
    assert a != b and a.exists() and b.exists() and b.name.endswith("-2.png")
    assert Image.open(a).size == (10, 10)


def test_default_export_folder_is_pictures() -> None:
    assert export.default_export_dir() == Path.home() / "Pictures" / "Roblox Wrapped"


def test_clipboard_is_macos_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export.platform, "system", lambda: "Windows")
    assert export.copy_to_clipboard(Image.new("RGB", (4, 4))) is False


def test_clipboard_failure_returns_false(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export.platform, "system", lambda: "Darwin")

    def boom(*a, **k):
        raise OSError("no osascript")

    monkeypatch.setattr(export.subprocess, "run", boom)
    assert export.copy_to_clipboard(Image.new("RGB", (4, 4))) is False


def test_clipboard_calls_osascript_with_png(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export.platform, "system", lambda: "Darwin")
    seen: dict = {}

    class Done:
        returncode = 0

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return Done()

    monkeypatch.setattr(export.subprocess, "run", fake_run)
    assert export.copy_to_clipboard(Image.new("RGB", (4, 4))) is True
    assert seen["cmd"][0] == "osascript" and "PNGf" in seen["cmd"][2]
