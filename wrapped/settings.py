"""User settings, saved as a small JSON file in the app data folder.

Loading never fails: a missing, unreadable or hand-edited file just gives the
defaults (a bad setting can never stop the app from opening).
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from platformdirs import user_data_dir

log = logging.getLogger(__name__)
APP_NAME = "RobloxWrapped"
APPEARANCES = ("system", "light", "dark")


@dataclass
class Settings:
    reduce_motion: bool = False  # every animation jumps straight to its end
    appearance: str = "system"  # "system" | "light" | "dark"
    onboarded: bool = False  # the welcome screen has been seen


def settings_path() -> Path:
    return Path(user_data_dir(APP_NAME)) / "settings.json"


def load(path: Path | None = None) -> Settings:
    path = path or settings_path()
    defaults = Settings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaults
    if not isinstance(raw, dict):
        return defaults
    out = Settings()
    for f in fields(Settings):
        value = raw.get(f.name, getattr(defaults, f.name))
        if type(value) is not type(getattr(defaults, f.name)):
            continue  # wrong type: keep the default for this one setting
        setattr(out, f.name, value)
    if out.appearance not in APPEARANCES:
        out.appearance = defaults.appearance
    return out


def save(settings: Settings, path: Path | None = None) -> None:
    """Write atomically, so a crash can never leave a half-written file."""
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
        tmp.replace(path)
    except OSError as e:
        log.warning("Could not save settings: %s", e)
