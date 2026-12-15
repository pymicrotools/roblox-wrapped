"""Turn place IDs into game names and icons using Roblox's PUBLIC web APIs.

Privacy: no login, no cookies. The only thing ever sent is a list of public
place / universe IDs. Results are cached in the ``games`` table and icons on disk.

Offline-friendly: if anything goes wrong (no internet, rate limit, server error)
nothing is cached as "unknown" and the caller still gets a GameInfo whose
``display_name`` is "Place 12345" and whose ``icon_path`` is None. The next call
simply tries again.

THREADING: these functions block on the network. Run them in a background
thread (never the Tk main thread), and open the database connection INSIDE that
thread (SQLite connections can't be shared between threads).
"""

from __future__ import annotations

import argparse
import logging
import time
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx
from platformdirs import user_data_dir

from wrapped.data import db
from wrapped.data.db import GameInfo

log = logging.getLogger(__name__)

# --- Endpoints (verified working) ---
UNIVERSE_URL = "https://apis.roblox.com/universes/v1/places/{place_id}/universe"
GAMES_URL = "https://games.roblox.com/v1/games"
ICONS_URL = "https://thumbnails.roblox.com/v1/games/icons"

# --- Tuning ---
BATCH_SIZE = 50  # IDs per request
TIMEOUT = httpx.Timeout(10.0)
MAX_ICON_BYTES = 2_000_000
NAME_TTL = timedelta(days=7)  # re-check names (games get renamed)
NOT_FOUND_TTL = timedelta(days=1)  # retry unknown places after a day
ICON_RETRY = timedelta(hours=1)  # icon still missing: try again after an hour
MAX_RETRIES_429 = 2
MAX_BACKOFF = 30.0  # seconds
USER_AGENT = "RobloxWrapped/0.1 (open-source playtime stats)"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class _Transient(Exception):
    """Network problem / server error / rate limit. Stop this run, retry later."""


def default_icons_dir() -> Path:
    return Path(user_data_dir(db.APP_NAME)) / "icons"


# --------------------------------------------------------------------------
# HTTP helpers
# --------------------------------------------------------------------------


def _request(
    client: httpx.Client, url: str, params: dict | None, sleep: Callable[[float], None]
) -> httpx.Response | None:
    """GET with 429 back-off. Returns None for "doesn't exist" (400/404).

    Raises _Transient for anything that means "try again later".
    """
    for attempt in range(MAX_RETRIES_429 + 1):
        try:
            r = client.get(url, params=params)
        except httpx.HTTPError as e:  # offline, DNS, timeout, ...
            raise _Transient(str(e)) from e

        if r.status_code == 429:
            if attempt == MAX_RETRIES_429:
                raise _Transient("rate limited (HTTP 429)")
            try:
                wait = float(r.headers.get("retry-after", ""))
            except ValueError:
                wait = 2.0 * (attempt + 1)
            sleep(min(max(wait, 0.0), MAX_BACKOFF))
            continue

        if r.status_code in (400, 404):
            return None
        if r.status_code >= 400:
            raise _Transient(f"HTTP {r.status_code}")
        return r
    raise _Transient("unreachable")  # pragma: no cover


def _get_json(client: httpx.Client, url: str, params: dict | None, sleep: Callable[[float], None]) -> dict | None:
    r = _request(client, url, params, sleep)
    if r is None:
        return None
    try:
        data = r.json()
    except ValueError as e:
        raise _Transient("bad JSON") from e
    return data if isinstance(data, dict) else None


def _chunks(items: list[int], n: int) -> Iterable[list[int]]:
    for i in range(0, len(items), n):
        yield items[i : i + n]


def _download_icon(
    client: httpx.Client, url: str, dest: Path, sleep: Callable[[float], None]
) -> bool:
    """Download one icon PNG. Only Roblox's image CDN is allowed. Returns success."""
    host = urlparse(url).hostname or ""
    if not (host == "rbxcdn.com" or host.endswith(".rbxcdn.com")):
        log.warning("Ignoring icon URL on unexpected host: %s", host)
        return False
    r = _request(client, url, None, sleep)
    if r is None or len(r.content) > MAX_ICON_BYTES or not r.content.startswith(_PNG_MAGIC):
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp")
    tmp.write_bytes(r.content)
    tmp.replace(dest)  # atomic: never leaves a half-written icon
    return True


# --------------------------------------------------------------------------
# Main entry point
# --------------------------------------------------------------------------


def _is_fresh(g: GameInfo | None, now: datetime) -> bool:
    if g is None or g.updated_at is None:
        return False
    return now - g.updated_at < (NAME_TTL if g.name else NOT_FOUND_TTL)


def _icon_missing(g: GameInfo) -> bool:
    return not g.icon_path or not Path(g.icon_path).is_file()


def get_game_infos(
    conn,
    place_ids: Iterable[int],
    icons_dir: Path | None = None,
    client: httpx.Client | None = None,
    now: datetime | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[int, GameInfo]:
    """Return a GameInfo for EVERY requested place ID (never raises on network trouble).

    Only stale or missing places cause web requests, so calling this often is cheap.
    """
    ids = list(dict.fromkeys(place_ids))
    now = now or datetime.now(timezone.utc)
    icons_dir = icons_dir or default_icons_dir()
    cached = db.get_games(conn, ids)

    result: dict[int, GameInfo] = {i: cached.get(i) or GameInfo(place_id=i) for i in ids}

    # Which places need work?
    refresh: list[int] = []  # name + icon
    icon_only: list[int] = []
    for i in ids:
        g = cached.get(i)
        if not _is_fresh(g, now):
            refresh.append(i)
        elif g and g.name and _icon_missing(g) and g.updated_at and now - g.updated_at >= ICON_RETRY:
            icon_only.append(i)
    if not refresh and not icon_only:
        return result

    own_client = client is None
    client = client or httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}, follow_redirects=False)
    try:
        _fetch(conn, client, result, refresh, icon_only, icons_dir, now, sleep)
    except _Transient as e:
        log.info("Roblox lookup stopped (will retry later): %s", e)
    finally:
        if own_client:
            client.close()
    return result


def _fetch(
    conn,
    client: httpx.Client,
    result: dict[int, GameInfo],
    refresh: list[int],
    icon_only: list[int],
    icons_dir: Path,
    now: datetime,
    sleep: Callable[[float], None],
) -> None:
    """Do the web work. Saves each place as soon as it is complete."""
    # 1) place -> universe (only where we don't know it yet)
    for pid in refresh:
        g = result[pid]
        if g.universe_id is not None:
            continue
        data = _get_json(client, UNIVERSE_URL.format(place_id=pid), None, sleep)
        uid = data.get("universeId") if data else None
        if isinstance(uid, int):
            g.universe_id = uid
        else:  # Roblox says this place doesn't exist: remember, retry in a day
            g.name, g.icon_path, g.updated_at = None, None, now
            with conn:
                db.save_game(conn, g)

    # 2) universe -> name, in batches
    need_names = [pid for pid in refresh if result[pid].universe_id is not None]
    universes = list(dict.fromkeys(result[p].universe_id for p in need_names))  # type: ignore[misc]
    names: dict[int, str] = {}
    for chunk in _chunks(universes, BATCH_SIZE):  # type: ignore[arg-type]
        data = _get_json(client, GAMES_URL, {"universeIds": ",".join(map(str, chunk))}, sleep)
        for item in (data or {}).get("data", []):
            if isinstance(item, dict) and isinstance(item.get("id"), int) and isinstance(item.get("name"), str):
                names[item["id"]] = item["name"]

    # 3) universe -> icon url, in batches (for refreshed places + icon-only retries)
    need_icons = {result[p].universe_id for p in need_names + icon_only if result[p].universe_id}
    icon_urls: dict[int, str] = {}
    for chunk in _chunks(sorted(need_icons), BATCH_SIZE):  # type: ignore[type-var]
        params = {
            "universeIds": ",".join(map(str, chunk)),
            "returnPolicy": "PlaceHolder",
            "size": "512x512",
            "format": "Png",
            "isCircular": "false",
        }
        data = _get_json(client, ICONS_URL, params, sleep)
        for item in (data or {}).get("data", []):
            if (
                isinstance(item, dict)
                and item.get("state") == "Completed"
                and isinstance(item.get("targetId"), int)
                and isinstance(item.get("imageUrl"), str)
            ):
                icon_urls[item["targetId"]] = item["imageUrl"]

    # 4) download icons once per universe, then save every place
    icon_files: dict[int, str] = {}
    for uid in need_icons:
        url = icon_urls.get(uid)
        if url and _download_icon(client, url, icons_dir / f"{uid}.png", sleep):
            icon_files[uid] = str(icons_dir / f"{uid}.png")

    for pid in need_names + icon_only:
        g = result[pid]
        uid = g.universe_id
        if pid in need_names:
            g.name = names.get(uid) or g.name  # type: ignore[arg-type]
        if uid in icon_files:
            g.icon_path = icon_files[uid]
        g.updated_at = now  # "last attempt" - also throttles icon retries
        with conn:
            db.save_game(conn, g)


# --------------------------------------------------------------------------
# Debug command:  python -m wrapped.data.roblox_api
# --------------------------------------------------------------------------


def main() -> None:
    ap = argparse.ArgumentParser(description="Look up names/icons for the places in your database.")
    ap.add_argument("--db", type=Path, help="use this database file instead of the real one")
    ap.add_argument("--icons", type=Path, help="use this icon folder instead of the real one")
    args = ap.parse_args()

    conn = db.open_db(args.db)
    place_ids = db.session_place_ids(conn)
    if not place_ids:
        print("No sessions in the database yet. Run: python -m wrapped.data.importer")
        return

    print(f"Looking up {len(place_ids)} game(s)...")
    infos = get_game_infos(conn, place_ids, icons_dir=args.icons)
    print(f"\n{'Place ID':<16}{'Universe':<14}{'Icon':<6}Name")
    print("-" * 70)
    for pid in place_ids:
        g = infos[pid]
        icon = "yes" if g.icon_path and Path(g.icon_path).is_file() else "no"
        print(f"{pid:<16}{g.universe_id or '-':<14}{icon:<6}{g.display_name}")
    if any(not infos[p].name for p in place_ids):
        print("\nSome names are missing (offline, or Roblox hid the game). They'll be retried later.")


if __name__ == "__main__":
    main()
