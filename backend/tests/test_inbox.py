import logging

import pytest
from fastapi.testclient import TestClient

from app import inbox, main
from app.config import settings


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "demo", True)
    monkeypatch.setattr(settings, "db_path", str(tmp_path / "t.db"))
    monkeypatch.setattr(main, "_msg_limit", inbox.RateLimit(3, 600))
    with TestClient(main.app) as c:
        yield c


def test_message_saved_without_sender(client):
    r = client.post("/api/msg", json={"text": "  привет\tангел  "})
    assert r.status_code == 204
    rows = client.app.state.store.messages()
    assert len(rows) == 1 and rows[0]["text"] == "привет ангел"
    assert set(rows[0]) == {"id", "day", "text"}  # ни IP, ни времени


def test_control_and_bidi_chars_stripped():
    assert inbox.clean("a\x1b[31mred\x07‮b​c") == "a[31mredbc"


def test_rejects(client):
    assert client.post("/api/msg", json={"text": " \x1b "}).status_code == 422
    assert client.post("/api/msg", json={"text": "x" * 501}).status_code == 413
    assert client.post("/api/msg", content='{"text":"x"}', headers={"content-type": "text/plain"}).status_code in (415, 422)
    r = client.post("/api/msg", json={"text": "x"}, headers={"origin": "https://evil.example"})
    assert r.status_code == 403
    assert client.app.state.store.messages() == []


def test_rate_limit_per_sender(client):
    codes = [client.post("/api/msg", json={"text": f"m{i}"}).status_code for i in range(4)]
    assert codes == [204, 204, 204, 429]


def test_daily_cap(client, monkeypatch):
    monkeypatch.setattr(settings, "msg_per_day", 1)
    assert client.post("/api/msg", json={"text": "a"}).status_code == 204
    assert client.post("/api/msg", json={"text": "b"}).status_code == 507


def test_access_log_drops_msg_requests():
    f = main.DropMessageAccess()
    mk = lambda path: logging.LogRecord("uvicorn.access", 20, "", 0, '%s - "%s %s HTTP/%s" %d',
                                       ("1.2.3.4:5", "POST", path, "1.1", 204), None)
    assert f.filter(mk("/api/msg")) is False
    assert f.filter(mk("/api/now")) is True


def test_inbox_cli(tmp_path, monkeypatch, capsys):
    from app.store import Store

    monkeypatch.setattr(settings, "db_path", str(tmp_path / "c.db"))
    Store(settings.db_path).add_message("hi\x1b[2J", "2026-12-08")
    inbox.main(["--clear"])
    out = capsys.readouterr().out
    assert "[2026-12-08] hi[2J" in out and "\x1b" not in out
    assert Store(settings.db_path).messages() == []



def test_rate_limit_drops_stale_keys():
    t = [0.0]
    rl = inbox.RateLimit(3, 600, clock=lambda: t[0])
    rl.MAX_KEYS = 5
    for i in range(10):
        rl.allow(f"ip{i}")
    t[0] = 700.0  # все прежние ключи старше окна
    assert rl.allow("fresh")
    assert set(rl._hits) == {"fresh"}
