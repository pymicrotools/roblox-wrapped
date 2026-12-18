"""Pillow helpers: rounded game icons (``CTkImage``, so they are sharp on Retina displays)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

from wrapped.imaging import rounded_mask
from wrapped.ui import theme

# --- game icons -------------------------------------------------------------


@lru_cache(maxsize=8)
def _placeholder_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    try:
        return ImageFont.load_default(size)  # scalable in Pillow >= 10.1
    except TypeError:  # pragma: no cover
        return ImageFont.load_default()


def _placeholder(size: int, dark: bool) -> Image.Image:
    i = 1 if dark else 0
    fill, ink = theme.PLACEHOLDER_FILL[i], theme.PLACEHOLDER_INK[i]
    img = Image.new("RGBA", (size, size), fill)
    d = ImageDraw.Draw(img)
    f = _placeholder_font(int(size * 0.5))
    d.text((size / 2, size / 2), "?", font=f, fill=ink, anchor="mm")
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
