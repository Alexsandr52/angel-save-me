import asyncio

from app.hub import Hub
from app.models import PlayerState, Track
from app.store import Store

TRACKS = {
    "1": Track("1", "One", ["A"], "10", "Al", "rock", 100_000),
    "2": Track("2", "Two", ["B"], "20", "Al", "pop", 100_000),
}


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


async def lookup(tid):
    return TRACKS.get(tid)


async def liked(tid):
    return tid == "2"


def make():
    clock = Clock()
    return Hub(Store(":memory:"), lookup, liked, 0.3, True, clock), clock


def run(coro):
    return asyncio.run(coro)


def test_track_change_records_history_and_skip():
    hub, clock = make()

    async def go():
        q = hub.subscribe()
        await hub.on_state(PlayerState("1", None, 0, 100_000, False, True))
        clock.t += 10  # прослушано 10 с из 100 -> скип
        await hub.on_state(PlayerState("2", None, 0, 100_000, False, True))
        events = [q.get_nowait() for _ in range(q.qsize())]
        return events

    events = run(go())
    assert sum(e.startswith("event: track") for e in events) == 2
    h = hub.store.history()
    assert [r["track_id"] for r in h] == ["2", "1"]
    assert h[1]["skipped"] == 1 and h[1]["listened_ms"] == 10_000
    assert h[0]["liked"] == 1


def test_progress_extrapolation_and_pause():
    hub, clock = make()
    run(hub.on_state(PlayerState("1", None, 5_000, 100_000, False, True)))
    clock.t += 3
    assert hub.progress_now() == 8_000
    run(hub.on_state(PlayerState("1", None, 8_000, 100_000, True, True)))
    clock.t += 50
    assert hub.progress_now() == 8_000
    assert hub.snapshot()["status"] == "paused"


def test_inactive_hidden_after_track_ends():
    hub, clock = make()
    run(hub.on_state(PlayerState("1", None, 0, 100_000, True, False)))
    clock.t += 100 + Hub.GRACE_S + 1  # трек давно должен был кончиться
    snap = hub.snapshot()
    assert snap["status"] == "offline" and snap["track"] is None


def test_ios_offline_paused_but_track_changed_is_playing():
    # iOS: is_offline, paused=True, но трек только что сменился
    hub, clock = make()
    run(hub.on_state(PlayerState("1", None, 1_000, 100_000, True, False)))
    clock.t += 10
    snap = hub.snapshot()
    assert snap["status"] == "playing" and snap["approx"] is True
    assert snap["progress_ms"] == 11_000


def test_active_device_pause_is_trusted():
    hub, _ = make()
    run(hub.on_state(PlayerState("1", None, 5_000, 100_000, True, True)))
    assert hub.snapshot()["status"] == "paused" and hub.snapshot()["approx"] is False


def test_snapshot_has_no_secrets():
    hub, _ = make()
    run(hub.on_state(PlayerState("1", None, 0, 100_000, False, True, {"source": "ynison"})))
    s = str(hub.snapshot())
    assert "token" not in s.lower() and "device" not in s.lower()


def test_restart_does_not_duplicate_play():
    store = Store(":memory:")
    clock = Clock()
    h1 = Hub(store, lookup, liked, 0.3, True, clock)
    run(h1.on_state(PlayerState("1", None, 0, 100_000, False, True)))
    clock.t += 20
    h2 = Hub(store, lookup, liked, 0.3, True, clock)  # «перезапуск»
    run(h2.on_state(PlayerState("1", None, 20_000, 100_000, False, True)))
    assert len(store.history()) == 1


def test_slow_subscriber_gets_close_marker():
    hub, _ = make()
    q = hub.subscribe()
    for _ in range(40):
        hub._broadcast("progress")
    assert hub.subscriber_count == 0
    assert q.qsize() == 1 and q.get_nowait() is Hub.CLOSE


def test_old_db_gets_feature_columns(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE plays (id INTEGER PRIMARY KEY, track_id TEXT NOT NULL, title TEXT NOT NULL,"
               " artists TEXT NOT NULL, album_id TEXT, genre TEXT, cover TEXT, duration_ms INTEGER NOT NULL DEFAULT 0,"
               " started_at REAL NOT NULL, listened_ms INTEGER NOT NULL DEFAULT 0, skipped INTEGER,"
               " liked INTEGER NOT NULL DEFAULT 0)")
    db.execute("INSERT INTO plays (track_id,title,artists,started_at) VALUES ('7','S','A',100)")
    db.commit(); db.close()
    s = Store(str(path))
    assert s.missing_features(0) == ["7"]
    s.set_features("7", -8.0, "#222222", None)
    assert s.missing_features(0) == [] and s.history()[0]["loudness"] == -8.0


def test_keepalive_sends_named_ping_event():
    """Комментарий «: ping» браузер не видит; именованный ping — видит и понимает, что поток жив."""
    import json

    hub, clock = make()

    async def go():
        q = hub.subscribe()
        task = asyncio.create_task(hub.keepalive(every=0))
        while q.empty():
            await asyncio.sleep(0)
        task.cancel()
        return q.get_nowait()

    msg = run(go())
    assert msg.startswith("event: ping\ndata: ") and msg.endswith("\n\n")
    assert json.loads(msg.split("data: ", 1)[1]) == {"server_time": clock.t}
