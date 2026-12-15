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

# --- surfaces ---------------------------------------------------------------
BG: Color = ("#F1F3FA", "#0B0F1A")
CARD: Color = ("#FFFFFF", "#141A2A")
CARD_HOVER: Color = ("#F6F7FD", "#1A2136")
BORDER: Color = ("#E0E4F1", "#222A3F")
TRACK: Color = ("#E7EAF5", "#1F2740")  # empty part of progress bars
SKELETON_A: Color = ("#E7EAF5", "#1B2238")
SKELETON_B: Color = ("#F4F6FC", "#262F4B")

# --- text -------------------------------------------------------------------
TEXT: Color = ("#12162A", "#F4F6FF")
MUTED: Color = ("#6B7290", "#8A93B2")
ON_ACCENT: Color = ("#FFFFFF", "#FFFFFF")  # text on gradients is always white

# --- accents ----------------------------------------------------------------
VIOLET = "#7C5CFF"
PINK = "#FF4FD8"
ORANGE = "#FFB547"
GRADIENT = (VIOLET, PINK, ORANGE)
GRADIENT_SHORT = (VIOLET, PINK)
CYAN: Color = ("#0EA5D4", "#3DDCFF")  # time
LIME: Color = ("#18A94B", "#7CFF6B")  # streaks, positive deltas
CORAL: Color = ("#E5484D", "#FF6B6B")  # negative deltas

# --- spacing / radii --------------------------------------------------------
SP_1, SP_2, SP_3, SP_4, SP_5, SP_6, SP_7 = 4, 8, 12, 16, 24, 32, 48
R_CARD = 20
R_BUTTON = 12
R_PILL = 18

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
