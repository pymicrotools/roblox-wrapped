"""Find where Roblox keeps its log files on this computer."""

from __future__ import annotations

import os
import platform
from pathlib import Path


def default_log_dir() -> Path | None:
    """Return the Roblox log folder for this OS, or None if the OS is unsupported.

    The folder may not exist (e.g. Roblox was never played on this machine).
    """
    system = platform.system()
    if system == "Darwin":
        return Path.home() / "Library" / "Logs" / "Roblox"
    if system == "Windows":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return Path(local) / "Roblox" / "logs"
    return None


def find_log_files(folder: Path | None = None) -> list[Path]:
    """Return the Roblox *player* log files, oldest first.

    Skips the installer and crash-handler logs (they never contain game joins).
    Returns an empty list if the folder is missing.
    """
    folder = folder or default_log_dir()
    if folder is None or not folder.is_dir():
        return []
    files = [
        p
        for p in folder.glob("*.log")
        if "_Player_" in p.name and "CrashHandler" not in p.name
    ]
    return sorted(files, key=lambda p: (p.stat().st_mtime, p.name))
