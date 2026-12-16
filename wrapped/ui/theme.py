"""Single source of truth for colors, fonts, spacing and radii.

Every color is a (light, dark) tuple. CustomTkinter widgets accept tuples and
switch by themselves. Plain Tk canvases cannot, so they call ``resolve()`` and
redraw when the app tells them the appearance changed.
"""

from __future__ import annotations

import tkinter.font as tkfont

import customtkinter as ctk

from wrapped.imaging import hex_to_rgb as _hex_to_rgb

Color = tuple[str, str]  # (light, dark)

# --- surfaces: warm near-black, flat, no gradients ---------------------------
BG: Color = ("#F4F3EF", "#111214")
CARD: Color = ("#FFFFFF", "#1A1B1F")
CARD_HOVER: Color = ("#F9F8F4", "#222429")  # raised / hovered surface
BORDER: Color = ("#E2E0D8", "#2A2C31")
BORDER_HOVER: Color = ("#BDBAAF", "#4A4D55")
TRACK: Color = ("#ECEAE2", "#26282D")  # empty part of progress bars, quiet fills
NEUTRAL_BAR: Color = ("#BDBAAF", "#4A4D55")  # bars for games that are not #1
SKELETON_A: Color = ("#ECEAE2", "#1E2024")
SKELETON_B: Color = ("#F6F5F0", "#26282D")

# --- text -------------------------------------------------------------------
TEXT: Color = ("#151515", "#F2F2F0")
MUTED: Color = ("#6F7076", "#8B8D93")

# --- the ONE accent: scoreboard yellow ----------------------------------------
# Used only for: the #1 game, the active tab, primary buttons and key numbers.
ACCENT = "#FFD23F"
ACCENT_HOVER = "#FFDB63"
ACCENT_PRESS = "#E6BC2E"
ON_ACCENT = "#151515"  # text on the accent is always dark
ACCENT_INK: Color = ("#151515", "#FFD23F")  # a key number: black on light, yellow on dark
ON_NEG = "#FFFFFF"  # text on a filled red (danger) button
PLACEHOLDER_FILL: Color = ("#E4E2DA", "#26282D")  # game icon placeholder tile
PLACEHOLDER_INK: Color = ("#9A978C", "#6B6E76")
SWITCH_KNOB: Color = ("#151515", "#F2F2F0")  # knob on a yellow switch track
INVERSE: Color = ("#151515", "#F2F2F0")  # tooltips: dark on light, light on dark
ON_INVERSE: Color = ("#F2F2F0", "#151515")

# --- deltas: small text only ---------------------------------------------------
POS: Color = ("#15803D", "#4ADE80")
NEG: Color = ("#DC2626", "#F87171")

# --- spacing / radii --------------------------------------------------------
SP_1, SP_2, SP_3, SP_4, SP_5, SP_6, SP_7 = 4, 8, 12, 16, 24, 32, 48
R_CARD = 12
R_BUTTON = 8
R_SMALL = 6  # bars, badges

MIN_WINDOW = (1000, 680)

# --- fonts ------------------------------------------------------------------
_family: str | None = None
_font_cache: dict[tuple[int, str], ctk.CTkFont] = {}


def init_fonts() -> str:
    """Pick the macOS system font once a Tk root exists. Returns the family name."""
    global _family
    if _family is None:
        installed = set(tkfont.families())
        for candidate in ("SF Pro Display", "SF Pro Text", ".AppleSystemUIFont", "Helvetica Neue", "Segoe UI"):
            if candidate in installed:
                _family = candidate
                break
        else:
            _family = "Helvetica"
    return _family


def family() -> str:
    return init_fonts()


def font(size: int, weight: str = "normal") -> ctk.CTkFont:
    """CTkFont for labels. ``weight`` is "normal" or "bold"."""
    key = (size, weight)
    if key not in _font_cache:
        _font_cache[key] = ctk.CTkFont(family=family(), size=size, weight=weight)  # type: ignore[arg-type]
    return _font_cache[key]


def canvas_font(size: int, weight: str = "normal") -> tuple[str, int, str]:
    """Font tuple for text drawn directly on a Tk canvas."""
    return (family(), size, weight)


# --- color helpers ----------------------------------------------------------


def is_dark() -> bool:
    return ctk.get_appearance_mode() == "Dark"


def resolve(color: Color | str) -> str:
    """Pick light/dark from a tuple according to the current appearance."""
    if isinstance(color, str):
        return color
    return color[1] if is_dark() else color[0]


hex_to_rgb = _hex_to_rgb


def lerp_color(a: str, b: str, t: float) -> str:
    """Blend two "#rrggbb" colors. t=0 -> a, t=1 -> b. (Tk has no real opacity: we fake it.)"""
    t = max(0.0, min(1.0, t))
    ra, ga, ba = hex_to_rgb(a)
    rb, gb, bb = hex_to_rgb(b)
    return f"#{round(ra + (rb - ra) * t):02x}{round(ga + (gb - ga) * t):02x}{round(ba + (bb - ba) * t):02x}"


def lerp_tuple(a: Color, b: Color, t: float) -> Color:
    """Blend two (light, dark) colors, keeping both variants."""
    return (lerp_color(a[0], b[0], t), lerp_color(a[1], b[1], t))


def caps(text: str) -> str:
    """UPPERCASE with a little extra letter spacing (Tk has no letter-spacing setting).

    A hair space (U+200A) goes between the letters.
    """
    return "\u200a".join(text.upper())
