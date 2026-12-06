"""SQLite-история прослушиваний."""

import sqlite3
import time
from pathlib import Path

from .models import Track

SCHEMA = """
CREATE TABLE IF NOT EXISTS plays (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    track_id TEXT NOT NULL,
    title TEXT NOT NULL,
    artists TEXT NOT NULL,
    album_id TEXT,
    genre TEXT,
    cover TEXT,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    started_at REAL NOT NULL,
    listened_ms INTEGER NOT NULL DEFAULT 0,
    skipped INTEGER,
    liked INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS plays_started ON plays(started_at);
"""


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def start_play(self, track: Track, liked: bool = False, at: float | None = None) -> int:
        cur = self.db.execute(
            "INSERT INTO plays (track_id,title,artists,album_id,genre,cover,duration_ms,started_at,liked)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                track.id,
                track.title,
                ", ".join(track.artists),
                track.album_id,
                track.genre,
                track.cover,
                track.duration_ms,
                at if at is not None else time.time(),
                int(liked),
            ),
        )
        self.db.commit()
        return cur.lastrowid

    def finish_play(self, play_id: int, listened_ms: int, skip_ratio: float) -> None:
        row = self.db.execute("SELECT duration_ms FROM plays WHERE id=?", (play_id,)).fetchone()
        if row is None:
            return
        duration = row["duration_ms"]
        skipped = None if duration <= 0 else int(listened_ms < duration * skip_ratio)
        self.db.execute(
            "UPDATE plays SET listened_ms=?, skipped=? WHERE id=?", (listened_ms, skipped, play_id)
        )
        self.db.commit()

    def last(self) -> dict | None:
        row = self.db.execute("SELECT * FROM plays ORDER BY started_at DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    def history(self, limit: int = 50) -> list[dict]:
        rows = self.db.execute(
            "SELECT * FROM plays ORDER BY started_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def since(self, ts: float) -> list[dict]:
        rows = self.db.execute(
            "SELECT * FROM plays WHERE started_at >= ? ORDER BY started_at", (ts,)
        ).fetchall()
        return [dict(r) for r in rows]
