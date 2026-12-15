"""Pillow helpers: gradients, rounded corners, game icons.

Tk has no gradients, so we pre-render them with Pillow. Game icons use
``CTkImage`` so they are sharp on Retina displays.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

from wrapped.imaging import glow_blob, gradient, rounded_mask  # noqa: F401  (re-exported for the UI)
from wrapped.ui import theme

# --- game icons -------------------------------------------------------------


@lru_cache(maxsize=8)
def _placeholder_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    try:
        return ImageFont.load_default(size)  # scalable in Pillow >= 10.1
    except TypeError:  # pragma: no cover
        return ImageFont.load_default()


def _placeholder(size: int, dark: bool) -> Image.Image:
    top, bottom = ("#2A3354", "#1B2238") if dark else ("#DDE2F3", "#C9D0E8")
    img = gradient((size, size), (top, bottom), angle_deg=90)
    d = ImageDraw.Draw(img)
    f = _placeholder_font(int(size * 0.5))
    d.text((size / 2, size / 2), "?", font=f, fill="#7C86AD" if dark else "#8A93B8", anchor="mm")
    return img


@lru_cache(maxsize=256)
def game_icon(path: str | None, size: int, radius: int) -> ctk.CTkImage:
    """Rounded game icon (light + dark variants). ``path=None`` -> placeholder."""

    def build(dark: bool) -> Image.Image:
        px = size * 2  # 2x for Retina
        img: Image.Image | None = None
        if path and Path(path).is_file():
            try:
                with Image.open(path) as src:
                    img = src.convert("RGBA").resize((px, px), Image.LANCZOS)
            except OSError:
                img = None
        if img is None:
            img = _placeholder(px, dark)
        img.putalpha(rounded_mask((px, px), radius * 2))
        return img

    return ctk.CTkImage(light_image=build(False), dark_image=build(True), size=(size, size))


@lru_cache(maxsize=32)
def gradient_image(width: int, height: int, stops: tuple[str, ...], radius: int, angle: float = 0.0) -> ctk.CTkImage:
    """Crisp gradient CTkImage (2x) for pills and buttons."""
    img = gradient((width * 2, height * 2), stops, angle, radius * 2)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(width, height))
