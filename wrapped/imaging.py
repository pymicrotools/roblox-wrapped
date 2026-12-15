"""Pure-Pillow image helpers (no Tk, no UI): gradients, rounded corners, blurred blobs.

Used by both the UI (``ui/images.py``) and the share-card renderer, so cards
can be rendered anywhere, including in a background thread and in tests.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from PIL import Image, ImageDraw, ImageFilter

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


def gradient(size: tuple[int, int], stops: Sequence[str], angle_deg: float = 20.0, radius: int = 0) -> Image.Image:
    """RGBA gradient through the given hex colors. 0 degrees = left -> right, 90 = top -> bottom."""
    w, h = max(1, size[0]), max(1, size[1])
    n = 512
    strip = Image.new("RGB", (n, 1))
    rgb = [hex_to_rgb(c) for c in stops]
    px = strip.load()
    for x in range(n):
        pos = x / (n - 1) * (len(rgb) - 1)
        i = min(int(pos), len(rgb) - 2) if len(rgb) > 1 else 0
        f = pos - i
        a, b = rgb[i], rgb[min(i + 1, len(rgb) - 1)]
        px[x, 0] = tuple(round(a[k] + (b[k] - a[k]) * f) for k in range(3))  # type: ignore[index]
    # Sample the strip along the gradient direction with one affine transform (fast).
    th = math.radians(angle_deg)
    c, s = math.cos(th), math.sin(th)
    length = abs(w * c) + abs(h * s) or 1.0
    img = strip.transform(
        (w, h), Image.AFFINE, (c * (n - 1) / length, s * (n - 1) / length, 0, 0, 0, 0), resample=Image.BILINEAR
    )
    out = img.convert("RGBA")
    if radius:
        out.putalpha(rounded_mask((w, h), radius))
    return out


def glow_blob(size: int, color: str, alpha: int = 90) -> Image.Image:
    """Soft round blob (adds depth behind cards and heroes)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    r, g, b = hex_to_rgb(color)
    ImageDraw.Draw(img).ellipse((size * 0.2, size * 0.2, size * 0.8, size * 0.8), fill=(r, g, b, alpha))
    return img.filter(ImageFilter.GaussianBlur(size * 0.12))
