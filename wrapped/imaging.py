"""Pure-Pillow image helpers (no Tk, no UI): colors and rounded corners.

Used by both the UI (``ui/images.py``) and the share-card renderer, so cards
can be rendered anywhere, including in a background thread and in tests.
"""

from __future__ import annotations

from PIL import Image, ImageDraw

_SS = 4  # supersampling for smooth rounded corners


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    """Antialiased rounded-rectangle mask ("L" image, 255 inside)."""
    w, h = size
    big = Image.new("L", (w * _SS, h * _SS), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * _SS - 1, h * _SS - 1), radius * _SS, fill=255)
    return big.resize((w, h), Image.LANCZOS)
