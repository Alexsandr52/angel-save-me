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
-- анонимные сообщения: только текст и дата, без времени и отправителя
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    text TEXT NOT NULL
);
-- лор: фразы модели под трек (JSON); пустая строка — модель отказала, повтор через сутки
CREATE TABLE IF NOT EXISTS lore (
    track_id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at REAL NOT NULL
);
"""
# колонки, добавленные после первой версии: (имя, тип). Существующие базы дополняются при старте.
MIGRATIONS = [("loudness", "REAL"), ("color_avg", "TEXT"), ("color_accent", "TEXT")]


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        have = {r["name"] for r in self.db.execute("PRAGMA table_info(plays)")}
        for name, kind in MIGRATIONS:
            if name not in have:
                self.db.execute(f"ALTER TABLE plays ADD COLUMN {name} {kind}")
        self.db.commit()

    def start_play(self, track: Track, liked: bool = False, at: float | None = None) -> int:
        cur = self.db.execute(
            "INSERT INTO plays (track_id,title,artists,album_id,genre,cover,duration_ms,started_at,liked,"
            "loudness,color_avg,color_accent) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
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
                track.loudness,
                track.color_avg,
                track.color_accent,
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

    def missing_features(self, since: float) -> list[str]:
        rows = self.db.execute(
            "SELECT DISTINCT track_id FROM plays WHERE started_at >= ? AND loudness IS NULL"
            " AND color_avg IS NULL",
            (since,),
        ).fetchall()
        return [r["track_id"] for r in rows]

    def set_features(self, track_id: str, loudness, color_avg, color_accent) -> None:
        self.db.execute(
            "UPDATE plays SET loudness=?, color_avg=?, color_accent=? WHERE track_id=?",
            (loudness, color_avg, color_accent, track_id),
        )
        self.db.commit()

    def add_message(self, text: str, day: str) -> None:
        self.db.execute("INSERT INTO messages (day, text) VALUES (?, ?)", (day, text))
        self.db.commit()

    def count_messages(self, day: str | None = None) -> int:
        if day is None:
            return self.db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        return self.db.execute("SELECT COUNT(*) FROM messages WHERE day=?", (day,)).fetchone()[0]

    def messages(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM messages ORDER BY id")]

    def delete_messages(self, up_to_id: int) -> None:
        self.db.execute("DELETE FROM messages WHERE id <= ?", (up_to_id,))
        self.db.commit()

    def get_lore(self, track_id: str):
        return self.db.execute("SELECT * FROM lore WHERE track_id=?", (track_id,)).fetchone()

    def put_lore(self, track_id: str, data: str, model: str, at: float) -> None:
        self.db.execute("INSERT OR REPLACE INTO lore (track_id,data,model,created_at) VALUES (?,?,?,?)",
                        (track_id, data, model, at))
        self.db.commit()

    def lore_since(self, ts: float) -> int:
        """Сколько генераций было с момента ts (для дневного лимита)."""
        return self.db.execute("SELECT COUNT(*) FROM lore WHERE created_at >= ?", (ts,)).fetchone()[0]

    def recent_lore(self, limit: int = 10) -> list[dict]:
        rows = self.db.execute("SELECT * FROM lore ORDER BY created_at DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def forget_lore(self, track_id: str | None = None) -> None:
        if track_id is None:
            self.db.execute("DELETE FROM lore")
        else:
            self.db.execute("DELETE FROM lore WHERE track_id=?", (track_id,))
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
