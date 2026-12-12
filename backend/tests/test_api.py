import logging

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import settings
from app.models import Track


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "demo", True)
    monkeypatch.setattr(settings, "db_path", str(tmp_path / "t.db"))
    with TestClient(main.app) as c:
        yield c


def test_history_time_is_coarse(client, monkeypatch):
    monkeypatch.setattr(settings, "history_time_step_s", 900)
    store = client.app.state.store
    store.start_play(Track("x", "X", ["A"], "1", None, "rock", 1000), at=1_700_000_123.456)
    rows = client.get("/api/history").json()
    row = next(r for r in rows if r["track_id"] == "x")
    assert row["started_at"] % 900 == 0 and 0 <= 1_700_000_123.456 - row["started_at"] < 900


def test_sse_limits(client, monkeypatch):
    monkeypatch.setattr(settings, "sse_max_per_ip", 0)
    assert client.get("/api/stream").status_code == 429
    monkeypatch.setattr(settings, "sse_max_total", 0)
    r = client.get("/api/stream")
    assert r.status_code == 503 and r.headers["retry-after"] == "30"


def test_wave_genre_is_quoted(client):
    hub = client.app.state.hub
    hub.track = Track("x", "X", ["A"], "1", None, "a/b?c", 1000)
    hub.state.active, hub.state.paused = True, False
    assert client.get("/api/wave").json()["genre_url"].endswith("/genre/a%2Fb%3Fc")


def test_token_redacted_from_logs():
    rec = logging.LogRecord("x", logging.WARNING, __file__, 1, "fail %r", ("OAuth SECRET123",), None)
    try:
        raise RuntimeError("headers: Authorization: OAuth SECRET123")
    except RuntimeError:
        import sys

        rec2 = logging.LogRecord("x", logging.ERROR, __file__, 1, "boom", (), sys.exc_info())
    f = main.RedactToken("SECRET123")
    fmt = logging.Formatter()
    for r in (rec, rec2):
        assert f.filter(r)
        assert "SECRET123" not in fmt.format(r)


def test_streams_acquire_release(monkeypatch):
    monkeypatch.setattr(settings, "sse_max_per_ip", 2)
    monkeypatch.setattr(settings, "sse_max_total", 3)
    s = main._Streams()
    s.acquire("a"), s.acquire("a")
    with pytest.raises(main.HTTPException) as e:
        s.acquire("a")
    assert e.value.status_code == 429
    s.acquire("b")
    with pytest.raises(main.HTTPException) as e:
        s.acquire("c")
    assert e.value.status_code == 503
    for ip in ("a", "a", "b"):
        s.release(ip)
    assert s.total == 0 and not s.per_ip


def test_redaction_survives_bad_format():
    rec = logging.LogRecord("x", logging.WARNING, __file__, 1, "%s %s", ("SECRET123",), None)
    assert main.RedactToken("SECRET123").filter(rec)
    assert "SECRET123" not in logging.Formatter().format(rec)


class FakeYouTube:
    def __init__(self):
        self.asked = []

    async def find_all(self, track):
        self.asked.append(track.id)
        return [{"video_id": "vid", "duration_ms": 1000}, {"video_id": "alt", "duration_ms": 1001}], None

    async def close(self):
        pass


def test_radio_disabled_without_key(client):
    assert client.get("/api/radio").status_code == 404


def test_radio_only_current_track(client):
    yt = client.app.state.youtube = FakeYouTube()
    hub = client.app.state.hub
    hub.track = None
    assert client.get("/api/radio").json() == {"track_id": None, "video_id": None, "yt_duration_ms": 0,
                                              "alternates": [], "reason": "offline"}
    hub.track = Track("x", "X", ["A"], "1", None, "rock", 1000)
    hub.state.active, hub.state.paused = True, False
    r = client.get("/api/radio", params={"track_id": "other"}).json()  # чужой id игнорируется
    assert r == {"track_id": "x", "video_id": "vid", "yt_duration_ms": 1000,
                 "alternates": [{"video_id": "alt", "duration_ms": 1001}], "reason": None}
    assert yt.asked == ["x"]


def test_youtube_key_redacted():
    rec = logging.LogRecord("x", logging.WARNING, __file__, 1, "GET ?key=YTKEY42 failed", (), None)
    main.install_redaction("tok", "YTKEY42")
    for h in logging.getLogger().handlers:
        for f in h.filters:
            f.filter(rec)
    assert "YTKEY42" not in logging.Formatter().format(rec)


def test_lore_only_current_track(client, tmp_path, monkeypatch):
    hub = client.app.state.hub
    hub.track = None
    assert client.get("/api/lore").json() == {"track_id": None, "lines": {}}
    hub.track = Track("x", "X", ["A"], "1", None, "rock", 1000)
    hub.state.active, hub.state.paused = True, False
    r = client.get("/api/lore", params={"track_id": "other"}).json()  # чужой id игнорируется
    assert r["track_id"] == "x" and set(r["lines"]) == {"logo", "title", "warning", "intercept"}


def test_fallback_poller_only_when_ynison_disconnected(monkeypatch):
    """Ynison молчит на долгой паузе: это не повод верить устаревшей очереди."""
    import asyncio

    from app.models import PlayerState

    monkeypatch.setattr(settings, "poll_interval_s", 0)

    class Ynison:
        connected, last_message_at = True, 0.0  # подключён, но молчит давно

    class Yandex:
        polls = 0

        async def queue_state(self):
            self.polls += 1
            return PlayerState()

    class HubStub:
        async def on_state(self, state):
            pass

    async def run(ynison, yandex):
        task = asyncio.create_task(main._fallback_poller(HubStub(), yandex, ynison))
        for _ in range(5):
            await asyncio.sleep(0)
        task.cancel()

    y = Yandex()
    asyncio.run(run(Ynison(), y))
    assert y.polls == 0
    off = Ynison()
    off.connected = False
    asyncio.run(run(off, y))
    assert y.polls > 0
