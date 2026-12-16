"""Draw assets/icon.icns (flat yellow tile with a dark W). Run on macOS: python scripts/make_icon.py"""

import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from wrapped.imaging import rounded_mask  # noqa: E402
from wrapped.paths import asset_path  # noqa: E402

S = 1024


def build() -> Image.Image:
    # macOS icons leave a margin around the tile.
    tile = 824
    base = Image.new("RGBA", (tile, tile), "#FFD23F")
    base.putalpha(rounded_mask((tile, tile), 185))
    font = ImageFont.truetype(str(asset_path("fonts", "Outfit-Variable.ttf")), 560)
    font.set_variation_by_axes([800])
    d = ImageDraw.Draw(base)
    d.text((tile / 2, tile / 2 + 10), "W", font=font, fill="#151515", anchor="mm")
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((100, 112, 924, 936), 185, fill=(0, 0, 0, 90))
    from PIL import ImageFilter

    out.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)))
    out.alpha_composite(base, ((S - tile) // 2, (S - tile) // 2))
    return out


def main() -> None:
    img = build()
    target = asset_path("icon.icns")
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "icon.iconset"
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            img.resize((size, size), Image.LANCZOS).save(iconset / f"icon_{size}x{size}.png")
            img.resize((size * 2, size * 2), Image.LANCZOS).save(iconset / f"icon_{size}x{size}@2x.png")
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(target)], check=True)
    img.save(asset_path("icon.png"))
    print("wrote", target)


if __name__ == "__main__":
    main()
