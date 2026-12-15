"""Roblox API tests. A fake internet (httpx.MockTransport) is used: no real requests."""

import io
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from PIL import Image

from wrapped.data import db
from wrapped.data import roblox_api as api

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)

# place id -> (universe id, name)
WORLD = {100: (1000, "Cool Game"), 200: (2000, "Other Game 🏡")}


def png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, "PNG")
    return buf.getvalue()


class FakeRoblox:
    """Pretends to be Roblox. Counts requests so tests can check caching."""

    def __init__(self, world=WORLD) -> None:
        self.world = dict(world)
        self.requests: list[httpx.Request] = []
        self.icon_state = "Completed"
        self.icon_host = "tr.rbxcdn.com"
        self.fail_with: Exception | None = None
        self.status_override: int | None = None
        self.retry_after: str | None = None

    def handler(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        if self.fail_with:
            raise self.fail_with
        if self.status_override:
            headers = {"retry-after": self.retry_after} if self.retry_after else {}
            return httpx.Response(self.status_override, headers=headers)
        host, path = req.url.host, req.url.path
        if host == "apis.roblox.com":
            pid = int(path.split("/")[-2])
            if pid in self.world:
                return httpx.Response(200, json={"universeId": self.world[pid][0]})
            return httpx.Response(404, json={"errors": []})
        if host == "games.roblox.com":
            ids = [int(x) for x in req.url.params["universeIds"].split(",")]
            names = {u: n for u, n in self.world.values()}
            return httpx.Response(200, json={"data": [{"id": i, "name": names[i]} for i in ids if i in names]})
        if host == "thumbnails.roblox.com":
            ids = [int(x) for x in req.url.params["universeIds"].split(",")]
            data = [
                {
                    "targetId": i,
                    "state": self.icon_state,
                    "imageUrl": f"https://{self.icon_host}/{i}/512/512/Image/Png",
                }
                for i in ids
            ]
            return httpx.Response(200, json={"data": data})
        if host.endswith("rbxcdn.com"):
            return httpx.Response(200, content=png_bytes())
        return httpx.Response(500)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handler))

    def api_calls(self) -> int:
        return len(self.requests)


@pytest.fixture
def conn(tmp_path: Path):
    c = db.open_db(tmp_path / "t.db")
    yield c
    c.close()


@pytest.fixture
def icons(tmp_path: Path) -> Path:
    return tmp_path / "icons"


def run(conn, ids, fake, icons, now=NOW, sleep=lambda s: None):
    return api.get_game_infos(conn, ids, icons_dir=icons, client=fake.client(), now=now, sleep=sleep)


def test_happy_path_name_and_icon(conn, icons) -> None:
    fake = FakeRoblox()
    out = run(conn, [100, 200], fake, icons)
    assert out[100].name == "Cool Game" and out[100].universe_id == 1000
    assert out[200].name == "Other Game 🏡"
    assert Path(out[100].icon_path).is_file()
    Image.open(out[100].icon_path).verify()  # a real PNG
    # saved in the database too
    assert db.get_games(conn, [100])[100].name == "Cool Game"


def test_second_call_uses_cache_no_requests(conn, icons) -> None:
    fake = FakeRoblox()
    run(conn, [100, 200], fake, icons)
    fake2 = FakeRoblox()
    out = run(conn, [100, 200], fake2, icons, now=NOW + timedelta(days=1))
    assert fake2.api_calls() == 0
    assert out[100].display_name == "Cool Game"


def test_requests_are_batched(conn, icons) -> None:
    world = {i: (i * 10, f"Game {i}") for i in range(1, 121)}
    fake = FakeRoblox(world)
    run(conn, list(world), fake, icons)
    names_calls = [r for r in fake.requests if r.url.host == "games.roblox.com"]
    assert len(names_calls) == 3  # 120 universes / 50 per request
    assert all(len(r.url.params["universeIds"].split(",")) <= 50 for r in names_calls)


def test_stale_name_is_refreshed_after_a_week(conn, icons) -> None:
    fake = FakeRoblox()
    run(conn, [100], fake, icons)
    fake2 = FakeRoblox({100: (1000, "Renamed Game")})
    out = run(conn, [100], fake2, icons, now=NOW + timedelta(days=8))
    assert out[100].name == "Renamed Game"
    # the universe id was already known, so no place->universe request
    assert not [r for r in fake2.requests if r.url.host == "apis.roblox.com"]


def test_offline_gives_fallbacks_and_caches_nothing(conn, icons) -> None:
    fake = FakeRoblox()
    fake.fail_with = httpx.ConnectError("no internet")
    out = run(conn, [100, 200], fake, icons)
    assert out[100].display_name == "Place 100" and out[100].icon_path is None
    assert fake.api_calls() == 1  # gave up at once, didn't hammer the network
    assert db.get_games(conn, [100, 200]) == {}  # nothing cached as "unknown"

    # internet is back -> works on the next try
    out = run(conn, [100, 200], FakeRoblox(), icons)
    assert out[100].name == "Cool Game"


def test_unknown_place_is_remembered_then_retried_next_day(conn, icons) -> None:
    fake = FakeRoblox()
    out = run(conn, [999], fake, icons)
    assert out[999].display_name == "Place 999"
    assert fake.api_calls() == 1

    again = FakeRoblox()
    run(conn, [999], again, icons, now=NOW + timedelta(hours=2))
    assert again.api_calls() == 0  # not asked again right away

    later = FakeRoblox({999: (9990, "Now Public")})
    out = run(conn, [999], later, icons, now=NOW + timedelta(days=2))
    assert out[999].name == "Now Public"


def test_rate_limit_waits_then_succeeds(conn, icons) -> None:
    fake = FakeRoblox()
    sleeps: list[float] = []
    original = fake.handler
    state = {"n": 0}

    def flaky(req: httpx.Request) -> httpx.Response:
        state["n"] += 1
        if state["n"] == 1:
            return httpx.Response(429, headers={"retry-after": "3"})
        return original(req)

    client = httpx.Client(transport=httpx.MockTransport(flaky))
    out = api.get_game_infos(conn, [100], icons_dir=icons, client=client, now=NOW, sleep=sleeps.append)
    assert sleeps == [3.0]
    assert out[100].name == "Cool Game"


def test_rate_limit_forever_gives_up_cleanly(conn, icons) -> None:
    fake = FakeRoblox()
    fake.status_override = 429
    sleeps: list[float] = []
    out = run(conn, [100], fake, icons, sleep=sleeps.append)
    assert out[100].display_name == "Place 100"
    assert fake.api_calls() == api.MAX_RETRIES_429 + 1
    assert db.get_games(conn, [100]) == {}
    assert all(s <= api.MAX_BACKOFF for s in sleeps)


def test_server_error_is_transient_not_cached(conn, icons) -> None:
    fake = FakeRoblox()
    fake.status_override = 503
    out = run(conn, [100], fake, icons)
    assert out[100].name is None and db.get_games(conn, [100]) == {}


def test_icon_pending_keeps_name_and_retries_icon_later(conn, icons) -> None:
    fake = FakeRoblox()
    fake.icon_state = "Pending"
    out = run(conn, [100], fake, icons)
    assert out[100].name == "Cool Game" and out[100].icon_path is None

    # within the hour: no new requests
    quiet = FakeRoblox()
    run(conn, [100], quiet, icons, now=NOW + timedelta(minutes=10))
    assert quiet.api_calls() == 0

    # after an hour: only the icon is re-requested
    retry = FakeRoblox()
    out = run(conn, [100], retry, icons, now=NOW + timedelta(hours=2))
    assert Path(out[100].icon_path).is_file()
    assert {r.url.host for r in retry.requests} == {"thumbnails.roblox.com", "tr.rbxcdn.com"}


def test_icon_from_foreign_host_is_not_downloaded(conn, icons) -> None:
    fake = FakeRoblox()
    fake.icon_host = "evil.example.com"
    out = run(conn, [100], fake, icons)
    assert out[100].name == "Cool Game" and out[100].icon_path is None
    assert not [r for r in fake.requests if r.url.host == "evil.example.com"]


def test_no_cookies_or_login_sent(conn, icons) -> None:
    fake = FakeRoblox()
    run(conn, [100], fake, icons)
    for r in fake.requests:
        assert "cookie" not in r.headers and "authorization" not in r.headers


def test_garbage_json_is_transient(conn, icons) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>not json</html>")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = api.get_game_infos(conn, [100], icons_dir=icons, client=client, now=NOW)
    assert out[100].display_name == "Place 100"


def test_display_name_fallback() -> None:
    assert db.GameInfo(place_id=12345).display_name == "Place 12345"


def test_session_place_ids_most_recent_first(conn) -> None:
    from wrapped.logs.parser import Session

    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with conn:
        for n, pid in enumerate([5, 6, 5]):
            db.upsert_session(
                conn, Session(pid, f"job{n}", "1.1.1.1", t + timedelta(hours=n), t + timedelta(hours=n, minutes=5))
            )
    assert db.session_place_ids(conn) == [5, 6]
