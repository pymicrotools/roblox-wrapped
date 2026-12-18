"""Saving cards as PNG files and copying them to the clipboard (macOS).

Blocking work: call these from a background thread, never from the Tk main thread.
"""

from __future__ import annotations

import platform
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from PIL import Image

from wrapped.cards.render import CardFormat
from wrapped.stats.periods import Period


def default_export_dir() -> Path:
    """~/Pictures/Roblox Wrapped (created on first save)."""
    return Path.home() / "Pictures" / "Roblox Wrapped"


def card_filename(period: Period, fmt: CardFormat, now: datetime | None = None) -> str:
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    return f"roblox-wrapped-{period.value}-{fmt.value}-{stamp}.png"


def save_png(image: Image.Image, folder: Path | None, filename: str) -> Path:
    """Write the card and return the file path. Never overwrites an existing file."""
    folder = folder or default_export_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / filename
    n = 2
    while path.exists():
        path = folder / f"{Path(filename).stem}-{n}.png"
        n += 1
    image.save(path, "PNG", optimize=True)
    return path


def copy_to_clipboard(image: Image.Image) -> bool:
    """Put the image on the macOS clipboard. Returns False if it didn't work."""
    if platform.system() != "Darwin":
        return False
    with tempfile.TemporaryDirectory(prefix="wrapped-card-") as tmp:
        path = Path(tmp) / "card.png"
        image.save(path, "PNG")
        script = f'set the clipboard to (read (POSIX file "{path}") as «class PNGf»)'
        try:
            result = subprocess.run(["osascript", "-e", script], capture_output=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0


def reveal_in_finder(path: Path) -> None:
    """Show the file in Finder (does not wait for it)."""
    if platform.system() == "Darwin":
        subprocess.Popen(["open", "-R", str(path)])
