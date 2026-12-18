"""Tiny OS helpers (macOS first)."""

from __future__ import annotations

import platform
import subprocess
from pathlib import Path


def open_folder(path: Path, create: bool = False) -> None:
    """Open a folder in Finder (does not wait). ``create`` makes it first if it's missing."""
    if platform.system() != "Darwin":
        return
    if create:
        path.mkdir(parents=True, exist_ok=True)
    if not path.is_dir():
        return
    subprocess.Popen(["open", str(path)])
