"""Write example cards (every size x every theme) with made-up data.

    python -m wrapped.cards.examples            # writes into ./examples/
    python -m wrapped.cards.examples --out DIR

The games and numbers are fictional: no real player data is used.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from wrapped.cards.render import THEMES, CardData, CardFormat, CardGame, CardOptions, render_card


def sample_data() -> CardData:
    h = 3600
    return CardData(
        title="My Week on Roblox",
        date_range="Dec 8–14",
        total_seconds=47 * h + 12 * 60,
        delta=("+3h 20m vs last week", "up"),
        games=[
            CardGame("Skyline Racers", 18 * h + 40 * 60),
            CardGame("Block Tycoon 🏗️", 11 * h + 5 * 60),
            CardGame("Dungeon Dash", 8 * h + 30 * 60),
            CardGame("Pixel Pets", 5 * h + 12 * 60),
            CardGame("Obby Rush", 3 * h + 45 * 60),
        ],
        streak=6,
        label="Night Owl",
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Write example share cards.")
    ap.add_argument("--out", type=Path, default=Path("examples"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    data = sample_data()
    for fmt in CardFormat:
        for key in THEMES:
            path = args.out / f"{fmt.value}-{key}.png"
            render_card(data, CardOptions(format=fmt, theme_key=key)).save(path, optimize=True)
            print("wrote", path)


if __name__ == "__main__":
    main()
