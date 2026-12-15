"""Share-card renderer: DashData-like numbers in, a 1080-wide PNG image out.

Pure Pillow: no Tk, no database, no network. Safe to run in a background thread
(a lock keeps font objects from being shared between two renders at once).

Sizes:  Story 9:16 = 1080x1920 (TikTok / Stories),  Square 1:1 = 1080x1080 (Discord).
No Roblox logo or branding is used anywhere; the title is just text.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from wrapped.imaging import gradient, hex_to_rgb, rounded_mask
from wrapped.paths import asset_path
from wrapped.stats.labels import format_delta
from wrapped.stats.periods import PERIOD_NAMES, Period

if TYPE_CHECKING:  # avoid importing the data layer just to render
    from wrapped.data.service import DashData

# TODO(you): put your real GitHub address here. It is printed at the bottom of every card.
GITHUB_URL = "github.com/pymicrotools/roblox-wrapped"
FOOTER_TEXT = "made with Roblox Wrapped"

_EMOJI_FONT = "/System/Library/Fonts/Apple Color Emoji.ttc"
_LOCK = threading.Lock()
WHITE = (255, 255, 255)


# --------------------------------------------------------------------------
# Public data types
# --------------------------------------------------------------------------


class CardFormat(Enum):
    STORY = "story"  # 9:16
    SQUARE = "square"  # 1:1

    @property
    def size(self) -> tuple[int, int]:
        return (1080, 1920) if self is CardFormat.STORY else (1080, 1080)

    @property
    def label(self) -> str:
        return "Story 9:16" if self is CardFormat.STORY else "Square 1:1"


@dataclass(frozen=True)
class CardTheme:
    key: str
    name: str
    stops: tuple[str, str, str]  # background gradient
    blobs: tuple[str, str]  # soft glows for depth


THEMES: dict[str, CardTheme] = {
    t.key: t
    for t in (
        CardTheme("aurora", "Aurora", ("#7C5CFF", "#FF4FD8", "#FFB547"), ("#FFFFFF", "#3DDCFF")),
        CardTheme("ocean", "Ocean", ("#3A2BFF", "#0094FF", "#3DDCFF"), ("#FFFFFF", "#7C5CFF")),
        CardTheme("sunset", "Sunset", ("#8E2DE2", "#FF4E50", "#F9A825"), ("#FFE08A", "#FF4FD8")),
        CardTheme("mint", "Mint", ("#0B8F85", "#22C96F", "#A6E85B"), ("#FFFFFF", "#3DDCFF")),
        CardTheme("midnight", "Midnight", ("#090C16", "#241466", "#6A4DFF"), ("#7C5CFF", "#FF4FD8")),
    )
}
DEFAULT_THEME = "aurora"


@dataclass
class CardGame:
    name: str
    seconds: float
    icon_path: str | None = None


@dataclass
class CardData:
    """Everything printed on a card. Built from the dashboard data (or made up for examples)."""

    title: str  # "My Week on Roblox"
    date_range: str  # "Dec 8–14"
    total_seconds: float = 0.0
    delta: tuple[str, str] | None = None  # ("+3h 20m vs last week", "up" | "down")
    games: list[CardGame] = field(default_factory=list)
    streak: int = 0
    label: str | None = None  # "Night Owl"


@dataclass
class CardOptions:
    format: CardFormat = CardFormat.STORY
    theme_key: str = DEFAULT_THEME
    show_total: bool = True
    show_games: bool = True
    show_streak: bool = True
    show_label: bool = True


# --------------------------------------------------------------------------
# Building CardData from the dashboard numbers
# --------------------------------------------------------------------------

_TITLES = {
    Period.TODAY: "My Day on Roblox",
    Period.WEEK: "My Week on Roblox",
    Period.MONTH: "My Month on Roblox",
    Period.YEAR: "My Year on Roblox",
    Period.ALL: "My Roblox Journey",
}
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
LABEL_EMOJI = {"Night Owl": "🦉", "Grinder": "🔥", "Explorer": "🧭", "Loyal Fan": "💜", "Chill Player": "😎"}


def _short(d) -> str:
    return f"{_MONTHS[d.month - 1][:3]} {d.day}"


def date_range_text(period: Period, start, end) -> str:
    """Human date text for the card header, e.g. "Dec 8–14" or "December 2026"."""
    if period is Period.TODAY:
        return _short(end)
    if period is Period.WEEK:
        last = start + __import__("datetime").timedelta(days=6)
        if last.month == start.month:
            return f"{_short(start)}–{last.day}"
        return f"{_short(start)} – {_short(last)}"
    if period is Period.MONTH:
        return f"{_MONTHS[start.month - 1]} {start.year}"
    if period is Period.YEAR:
        return str(start.year)
    return f"Since {_short(start)}, {start.year}"


def build_card_data(dash: DashData, max_games: int = 5) -> CardData:
    st = dash.stats
    delta = None
    d = st.delta_seconds
    if d is not None and st.period is not Period.ALL and abs(d) >= 60:
        versus = PERIOD_NAMES[st.period][1]
        delta = (f"{'+' if d > 0 else '−'}{format_delta(d)} vs {versus}", "up" if d > 0 else "down")
    return CardData(
        title=_TITLES[st.period],
        date_range=date_range_text(st.period, st.start, st.end),
        total_seconds=st.total_seconds,
        delta=delta,
        games=[CardGame(g.name, g.seconds, g.icon_path) for g in dash.games[:max_games]],
        streak=st.streak,
        label=dash.label,
    )


# --------------------------------------------------------------------------
# Fonts + emoji + text
# --------------------------------------------------------------------------

_FONT_FILES = {"outfit": "Outfit-Variable.ttf", "inter": "Inter-Variable.ttf"}
_FALLBACKS = ("/System/Library/Fonts/HelveticaNeue.ttc", "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf")


@lru_cache(maxsize=256)
def font(family: str, size: int, weight: int = 700) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Bundled OFL font at a size and weight (100-900). Falls back to system fonts if missing."""
    path = Path(asset_path("fonts", _FONT_FILES[family]))
    try:
        f = ImageFont.truetype(str(path), size)
        values = []
        for axis in f.get_variation_axes():
            if axis["name"] == b"Weight":
                values.append(max(axis["minimum"], min(axis["maximum"], weight)))
            else:  # optical size etc.: match the text size
                values.append(max(axis["minimum"], min(axis["maximum"], size)))
        f.set_variation_by_axes(values)
        return f
    except (OSError, AttributeError):
        for fb in _FALLBACKS:
            try:
                return ImageFont.truetype(fb, size)
            except OSError:
                continue
        return ImageFont.load_default(size)


_E = "[\U0001F000-\U0001FAFF☀-➿⬀-⯿⌀-⏿]"
EMOJI_RE = re.compile(f"{_E}(?:[️‍\U0001F3FB-\U0001F3FF]|{_E})*")


def _segments(text: str) -> list[tuple[bool, str]]:
    out: list[tuple[bool, str]] = []
    pos = 0
    for m in EMOJI_RE.finditer(text):
        if m.start() > pos:
            out.append((False, text[pos : m.start()]))
        out.append((True, m.group()))
        pos = m.end()
    if pos < len(text):
        out.append((False, text[pos:]))
    return out


@lru_cache(maxsize=128)
def _emoji_source(cluster: str) -> Image.Image | None:
    """Colour emoji rendered big (Apple Color Emoji only offers a 160px bitmap size)."""
    try:
        f = ImageFont.truetype(_EMOJI_FONT, 160)
    except OSError:
        return None
    tmp = Image.new("RGBA", (260, 260), (0, 0, 0, 0))
    try:
        ImageDraw.Draw(tmp).text((20, 20), cluster, font=f, embedded_color=True)
    except (OSError, ValueError):
        return None
    box = tmp.getbbox()
    return tmp.crop(box) if box else None


def _emoji_image(cluster: str, px: int) -> Image.Image | None:
    src = _emoji_source(cluster)
    if src is None:
        return None
    k = px / max(src.size)
    return src.resize((max(1, round(src.width * k)), max(1, round(src.height * k))), Image.LANCZOS)


def text_width(text: str, fnt) -> float:
    return sum(
        round(fnt.size * 1.05) if emoji else fnt.getlength(seg) for emoji, seg in _segments(text)
    )


def fit_text(text: str, fnt, max_width: float) -> str:
    """Shorten with "…" so the text fits the width."""
    if text_width(text, fnt) <= max_width:
        return text
    while len(text) > 1 and text_width(text + "…", fnt) > max_width:
        text = text[:-1]
    return text.rstrip() + "…"


def draw_text(img: Image.Image, x: float, y: float, text: str, fnt, fill, align: str = "l") -> float:
    """Draw text with colour emoji. ``y`` is the vertical middle. Returns the text width."""
    width = text_width(text, fnt)
    if align == "m":
        x -= width / 2
    elif align == "r":
        x -= width
    draw = ImageDraw.Draw(img, "RGBA")
    cx = x
    for emoji, seg in _segments(text):
        if emoji:
            px = round(fnt.size * 1.05)
            im = _emoji_image(seg, px)
            if im is not None:
                img.paste(im, (round(cx + (px - im.width) / 2), round(y - im.height / 2)), im)
            cx += px
        else:
            draw.text((cx, y), seg, font=fnt, fill=fill, anchor="lm")
            cx += fnt.getlength(seg)
    return width


# --- durations: big numbers, smaller units ("47h 12m") ----------------------


def _duration_parts(seconds: float) -> list[tuple[str, str]]:
    minutes = int(round(seconds / 60))
    h, m = divmod(minutes, 60)
    if h and m:
        return [(str(h), "h"), (f"{m:02d}", "m")]
    if h:
        return [(str(h), "h")]
    return [(str(m), "m")]


def _duration_width(parts: list[tuple[str, str]], size: int) -> float:
    fn, fu = font("outfit", size, 800), font("outfit", int(size * 0.46), 600)
    gap = size * 0.12
    return sum(fn.getlength(n) + fu.getlength(u) + gap * 1.0 for n, u in parts) - gap


def fit_duration_size(seconds: float, max_width: float, size: int) -> int:
    parts = _duration_parts(seconds)
    while size > 20 and _duration_width(parts, size) > max_width:
        size -= 4
    return size


def draw_duration(img: Image.Image, x: float, baseline: float, seconds: float, size: int, fill=WHITE, align: str = "l") -> float:
    parts = _duration_parts(seconds)
    fn, fu = font("outfit", size, 800), font("outfit", int(size * 0.46), 600)
    gap = size * 0.12
    total = _duration_width(parts, size)
    if align == "r":
        x -= total
    draw = ImageDraw.Draw(img, "RGBA")
    cx = x
    for i, (num, unit) in enumerate(parts):
        draw.text((cx, baseline), num, font=fn, fill=fill, anchor="ls")
        cx += fn.getlength(num) + size * 0.03
        draw.text((cx, baseline), unit, font=fu, fill=(*WHITE, 200) if fill == WHITE else fill, anchor="ls")
        cx += fu.getlength(unit) + (gap if i < len(parts) - 1 else 0)
    return total


# --------------------------------------------------------------------------
# Shapes
# --------------------------------------------------------------------------


def round_panel(img: Image.Image, box, radius: int, fill, outline=None, outline_w: int = 2) -> None:
    """Translucent rounded rectangle composited onto ``img`` (antialiased)."""
    x0, y0, x1, y1 = (round(v) for v in box)
    w, h = x1 - x0, y1 - y0
    if w < 2 or h < 2:
        return
    s = 3
    layer = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(
        (0, 0, w * s - 1, h * s - 1), radius * s, fill=fill, outline=outline, width=outline_w * s if outline else 0
    )
    img.alpha_composite(layer.resize((w, h), Image.LANCZOS), (x0, y0))


def icon_tile(path: str | None, name: str, size: int, radius: int, theme: CardTheme) -> Image.Image:
    """Rounded game icon; a coloured letter tile when there is no icon file."""
    tile: Image.Image | None = None
    if path and Path(path).is_file():
        try:
            with Image.open(path) as src:
                tile = src.convert("RGBA").resize((size, size), Image.LANCZOS)
        except OSError:
            tile = None
    if tile is None:
        pairs = [(theme.stops[0], theme.stops[1]), (theme.stops[1], theme.stops[2]), (theme.stops[0], theme.stops[2])]
        a, b = pairs[sum(map(ord, name)) % len(pairs)]
        tile = gradient((size, size), (a, b), 45)
        d = ImageDraw.Draw(tile)
        letter = next((c for c in name if c.isalnum()), "?").upper()
        d.text((size / 2, size / 2), letter, font=font("outfit", int(size * 0.5), 800), fill=(255, 255, 255, 235), anchor="mm")
    tile.putalpha(rounded_mask((size, size), radius))
    return tile


def draw_chip(img: Image.Image, x: float, y: float, text: str, fnt, height: int, color=WHITE, pad: int = 30) -> float:
    """Dark glass pill with text. (x, y) = top-left. Returns the chip width."""
    w = text_width(text, fnt) + pad * 2
    round_panel(img, (x, y, x + w, y + height), height // 2, fill=(8, 6, 30, 105), outline=(255, 255, 255, 45), outline_w=2)
    draw_text(img, x + pad, y + height / 2 + 1, text, fnt, color)
    return w


# --------------------------------------------------------------------------
# Layout metrics per format
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Metrics:
    margin: int
    top: int
    footer_h: int
    title: int
    date: int
    label: int
    number: int
    chip_h: int
    chip_font: int
    row_h: int
    icon: int
    name: int
    time: int
    max_rows: int
    pad: int
    panel_head: int
    min_gap: int
    max_gap: int


METRICS = {
    CardFormat.STORY: Metrics(72, 100, 170, 66, 38, 28, 250, 76, 32, 150, 108, 40, 46, 5, 40, 90, 24, 110),
    CardFormat.SQUARE: Metrics(64, 64, 100, 54, 30, 24, 160, 62, 27, 112, 84, 31, 36, 3, 30, 76, 14, 60),
}


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------


def _background(fmt: CardFormat, theme: CardTheme) -> Image.Image:
    w, h = fmt.size
    img = gradient((w, h), theme.stops, 62 if fmt is CardFormat.STORY else 40)
    # Soft blurred blobs for depth (made small and scaled up: fast and smooth).
    s = 4
    layer = Image.new("RGBA", (w // s, h // s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for color, (cx, cy, r), alpha in (
        (theme.blobs[0], (0.85, 0.12, 0.42), 80),
        (theme.blobs[1], (0.05, 0.62, 0.50), 70),
        (theme.blobs[0], (0.70, 0.95, 0.40), 55),
    ):
        rr = r * (w / s)
        x, y = cx * w / s, cy * h / s
        d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(*hex_to_rgb(color), alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(28)).resize((w, h), Image.BICUBIC)
    img = Image.alpha_composite(img, layer)
    # A gentle dark scrim keeps white text readable on bright themes.
    ramp = Image.linear_gradient("L").resize((w, h)).point(lambda v: int(40 + v * 0.30))
    scrim = Image.new("RGBA", (w, h), (6, 4, 24, 0))
    scrim.putalpha(ramp)
    return Image.alpha_composite(img, scrim)


def render_card(data: CardData, options: CardOptions | None = None) -> Image.Image:
    """Render a full-resolution card. Returns an RGB image (1080x1920 or 1080x1080)."""
    options = options or CardOptions()
    with _LOCK:
        return _render(data, options)


def _render(data: CardData, o: CardOptions) -> Image.Image:
    fmt = o.format
    W, H = fmt.size
    m = METRICS[fmt]
    theme = THEMES.get(o.theme_key, THEMES[DEFAULT_THEME])
    img = _background(fmt, theme)
    inner_w = W - 2 * m.margin

    # ---- footer (always) ----
    draw_text(img, W / 2, H - m.footer_h / 2 - 14, FOOTER_TEXT, font("inter", 32 if fmt is CardFormat.STORY else 26, 700), (255, 255, 255, 235), "m")
    draw_text(img, W / 2, H - m.footer_h / 2 + 24, GITHUB_URL, font("inter", 26 if fmt is CardFormat.STORY else 22, 500), (255, 255, 255, 165), "m")

    # ---- header (always, pinned to the top) ----
    draw_text(img, m.margin, m.top + m.title / 2, fit_text(data.title, font("outfit", m.title, 800), inner_w), font("outfit", m.title, 800), WHITE)
    draw_text(img, m.margin, m.top + m.title + m.date * 0.9, data.date_range, font("inter", m.date, 500), (255, 255, 255, 205))
    header_bottom = m.top + m.title + m.date * 1.9

    # ---- the blocks below the header ----
    blocks: list[tuple[int, callable]] = []  # (height, draw(y))

    if o.show_total:
        number = fit_duration_size(data.total_seconds, inner_w, m.number)

        def draw_total(y: int, number=number) -> None:
            draw_text(img, m.margin, y + m.label / 2, "TOTAL PLAYTIME", font("inter", m.label, 700), (255, 255, 255, 200))
            draw_duration(img, m.margin - number * 0.03, y + m.label + 14 + number * 0.78, data.total_seconds, number)

        blocks.append((int(m.label + 14 + number * 0.92), draw_total))

    chips: list[tuple[str, tuple]] = []
    if o.show_label and data.label:
        chips.append((f"{data.label} {LABEL_EMOJI.get(data.label, '')}".strip(), WHITE))
    if o.show_streak and data.streak > 0:
        chips.append((f"🔥 {data.streak} day streak", WHITE))
    if o.show_total and data.delta:
        chips.append((data.delta[0], (182, 255, 158) if data.delta[1] == "up" else (255, 179, 179)))
    if chips:
        cfont = font("inter", m.chip_font, 700)
        rows: list[list[tuple[str, tuple]]] = [[]]
        used = 0.0
        for chip in chips:  # wrap onto a new line when the row is full
            w = text_width(chip[0], cfont) + 60
            if rows[-1] and used + w + 16 > inner_w:
                rows.append([])
                used = 0.0
            rows[-1].append(chip)
            used += w + 16

        def draw_chips(y: int, rows=rows, cfont=cfont) -> None:
            for r, row in enumerate(rows):
                cx = float(m.margin)
                for text, color in row:
                    cx += draw_chip(img, cx, y + r * (m.chip_h + 14), text, cfont, m.chip_h, color) + 16

        blocks.append((len(rows) * m.chip_h + (len(rows) - 1) * 14, draw_chips))

    games_block_index = None
    if o.show_games:
        games_block_index = len(blocks)
        blocks.append((0, lambda y: None))  # placeholder, sized below

    # Fit as many game rows as the space allows.
    avail = H - m.footer_h - header_bottom
    n_rows = min(len(data.games), m.max_rows) if data.games else 0

    def games_height(n: int) -> int:
        return m.pad * 2 + m.panel_head + max(n, 1) * m.row_h

    while True:
        heights = [h for h, _ in blocks]
        if games_block_index is not None:
            heights[games_block_index] = games_height(n_rows)
        free = avail - sum(heights)
        gap = free / (len(blocks) + 1) if blocks else 0
        if gap >= m.min_gap or n_rows <= 1:
            break
        n_rows -= 1
    if games_block_index is not None:
        blocks[games_block_index] = (games_height(n_rows), lambda y, n=n_rows: _draw_games(img, y, data, n, m, theme, W))

    heights = [h for h, _ in blocks]
    free = avail - sum(heights)
    gap = max(0.0, min(m.max_gap, free / (len(blocks) + 1))) if blocks else 0
    y = header_bottom + (free - gap * (len(blocks) - 1)) / 2 if blocks else 0
    for h, draw in blocks:
        draw(int(y))
        y += h + gap

    return img.convert("RGB")


def _draw_games(img: Image.Image, y: int, data: CardData, n_rows: int, m: Metrics, theme: CardTheme, W: int) -> None:
    left, right = m.margin, W - m.margin
    height = m.pad * 2 + m.panel_head + max(n_rows, 1) * m.row_h
    round_panel(img, (left, y, right, y + height), 44, fill=(8, 6, 30, 110), outline=(255, 255, 255, 38))
    draw_text(img, left + m.pad + 6, y + m.pad + m.panel_head * 0.42, "TOP GAMES", font("inter", m.label, 700), (255, 255, 255, 190))

    if not data.games:
        draw_text(img, (left + right) / 2, y + m.pad + m.panel_head + m.row_h / 2, "Play some Roblox and this fills up!", font("inter", m.name, 600), (255, 255, 255, 220), "m")
        return

    games = data.games[:n_rows]
    top = max(g.seconds for g in games) or 1.0
    row_y = y + m.pad + m.panel_head
    name_font, time_font = font("inter", m.name, 700), font("outfit", m.time, 700)
    badge = 46 if m.icon > 100 else 38
    # One shared track width, so every bar starts and ends at the same x.
    widest_time = max(text_width(_short_duration(g.seconds), time_font) for g in games)
    nx = left + m.pad + badge + 22 + m.icon + 24
    track_w = right - m.pad - 6 - widest_time - 28 - nx
    for i, g in enumerate(games):
        cy = row_y + i * m.row_h + m.row_h / 2
        x = left + m.pad
        # rank badge: #1 is solid white, the rest are glass
        first = i == 0
        round_panel(img, (x, cy - badge / 2, x + badge, cy + badge / 2), badge // 2, fill=(255, 255, 255, 245) if first else (255, 255, 255, 55))
        draw_text(img, x + badge / 2, cy + 1, str(i + 1), font("outfit", int(badge * 0.55), 800), (30, 18, 90) if first else WHITE, "m")
        # icon
        ix = x + badge + 22
        img.alpha_composite(icon_tile(g.icon_path, g.name, m.icon, int(m.icon * 0.22), theme), (round(ix), round(cy - m.icon / 2)))
        # time on the right
        time_text = _short_duration(g.seconds)
        tw = draw_text(img, right - m.pad - 6, cy - 4, time_text, time_font, WHITE, "r")  # right-aligned
        # name + bar in between
        draw_text(img, nx, cy - m.name * 0.62, fit_text(g.name, name_font, track_w), name_font, WHITE)
        bar_h = 14 if m.icon > 100 else 12
        by = cy + m.name * 0.55
        round_panel(img, (nx, by, nx + track_w, by + bar_h), bar_h // 2, fill=(255, 255, 255, 55))
        round_panel(img, (nx, by, nx + max(bar_h, track_w * g.seconds / top), by + bar_h), bar_h // 2, fill=(255, 255, 255, 245 if first else 205))
        del tw


def _short_duration(seconds: float) -> str:
    minutes = int(round(seconds / 60))
    h, m = divmod(minutes, 60)
    return f"{h}h {m:02d}m" if h and m else (f"{h}h" if h else f"{m}m")
