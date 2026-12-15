"""Where bundled files live, both when running from source and inside the PyInstaller .app."""

from __future__ import annotations

import sys
from pathlib import Path


def project_root() -> Path:
    bundled = getattr(sys, "_MEIPASS", None)  # set by PyInstaller
    return Path(bundled) if bundled else Path(__file__).resolve().parent.parent


def asset_path(*parts: str) -> Path:
    return project_root() / "assets" / Path(*parts)
