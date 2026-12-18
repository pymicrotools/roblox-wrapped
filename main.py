"""Roblox Wrapped entry point: builds the app, nothing else."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from platformdirs import user_data_dir


def setup_logging() -> None:
    """Errors go to a file in the data folder (not to the screen)."""
    folder = Path(user_data_dir("RobloxWrapped"))
    folder.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=folder / "wrapped.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Roblox Wrapped")
    ap.add_argument("--db", type=Path, help="use this database file instead of the real one (for testing)")
    args = ap.parse_args()

    setup_logging()
    from wrapped.ui.app import App  # imported late so a Tk problem is logged, not a crash at import

    App(db_path=args.db).mainloop()


if __name__ == "__main__":
    main()
