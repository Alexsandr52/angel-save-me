"""Обёртка над неофициальной библиотекой yandex-music (MarshalX). Только чтение."""

import logging
import time
from collections import OrderedDict

from yandex_music import ClientAsync

from .models import PlayerState, Track

log = logging.getLogger(__name__)
COVER_SIZE = "400x400"
TRACK_CACHE_MAX = 2000


def cover_url(uri: str | None) -> str | None:
    if not uri:
        return None
    return "https://" + uri.replace("%%", COVER_SIZE)


PLACEHOLDER_COLOR = "#999999"  # так Яндекс отдаёт цвета обложки, когда их не посчитал


def features(t) -> dict:
    """Громкость и цвета обложки трека: сигналы для настроения точнее, чем жанр альбома."""
    r128 = getattr(t, "r128", None)
    colors = getattr(t, "derived_colors", None)
    avg = getattr(colors, "average", None)
    accent = getattr(colors, "accent", None)
    if avg == PLACEHOLDER_COLOR and accent == PLACEHOLDER_COLOR:
        avg = accent = None
    return {"loudness": getattr(r128, "i", None), "color_avg": avg, "color_accent": accent}


def to_track(t) -> Track:
    album = t.albums[0] if t.albums else None
    return Track(
        id=str(t.id),
        title=t.title or "?",
        artists=[a.name for a in (t.artists or []) if a.name],
        album_id=str(album.id) if album else None,
        album=album.title if album else None,
        genre=album.genre if album else None,
        duration_ms=t.duration_ms or 0,
        cover=cover_url(t.cover_uri or (album.cover_uri if album else None)),
        **features(t),
    )


class Yandex:
    def __init__(self, token: str):
        self._token = token
        self.client: ClientAsync | None = None
        self._tracks: OrderedDict[str, Track] = OrderedDict()  # LRU, не растёт бесконечно
        self._likes: set[str] = set()
        self._likes_at = 0.0
        self._playlist: tuple[float, dict] | None = None

    async def init(self) -> None:
        self.client = await ClientAsync(self._token).init()
        log.info("yandex client ready")

    async def track(self, track_id: str) -> Track | None:
        if track_id in self._tracks:
            self._tracks.move_to_end(track_id)
            return self._tracks[track_id]
        res = await self.client.tracks([track_id])
        if not res:
            return None
        tr = to_track(res[0])
        self._tracks[track_id] = tr
        if len(self._tracks) > TRACK_CACHE_MAX:
            self._tracks.popitem(last=False)
        return tr

    async def backfill_features(self, store, since: float, batch: int = 50) -> int:
        """Дозаполняет громкость и цвета у старых записей истории. Возвращает число треков."""
        ids = store.missing_features(since)
        done = 0
        for i in range(0, len(ids), batch):
            for t in await self.client.tracks(ids[i : i + batch]):
                store.set_features(str(t.id), **features(t))
                done += 1
        return done

    async def lyrics(self, track_id: str) -> str | None:
        """Текст песни (для лора: уходит только в модель, на сайт не выводится). Нет текста — None."""
        try:
            found = await self.client.tracks_lyrics(track_id, "TEXT")
            return await found.fetch_lyrics_async() if found else None
        except Exception:  # NotFoundError — у трека нет текста; прочее для лора не критично
            return None

    async def is_liked(self, track_id: str) -> bool:
        if time.time() - self._likes_at > 600:
            try:
                likes = await self.client.users_likes_tracks()
                self._likes = {str(t.id).split(":")[0] for t in likes.tracks}
                self._likes_at = time.time()
            except Exception:
                log.exception("likes fetch failed")
        return track_id in self._likes

    async def queue_state(self) -> PlayerState:
        """Fallback без Ynison: текущий трек последней очереди. Прогресса и паузы тут нет."""
        queues = await self.client.queues_list()
        if not queues:
            return PlayerState(active=False)
        q = await self.client.queue(queues[0].id)
        if not q.tracks or q.current_index is None:
            return PlayerState(active=False)
        cur = q.tracks[q.current_index]
        return PlayerState(
            track_id=str(cur.id),
            album_id=str(cur.album_id) if cur.album_id else None,
            paused=False,
            active=True,
            extra={"source": "queue", "approx": True},
        )

    async def playlist(self, owner: str, kind: int, url: str = "", limit: int = 50) -> dict:
        """Плейлист для сайта: шапка + первые limit треков (в «Мне нравится» их тысячи)."""
        if self._playlist and time.time() - self._playlist[0] < 600:
            return self._playlist[1]
        pl = await self.client.users_playlists(kind, owner)
        shorts = (pl.tracks or [])[:limit]
        full = [ts.track for ts in shorts if ts.track]
        missing = [str(ts.id) for ts in shorts if not ts.track]
        if missing:  # одним запросом, а не по треку
            full += await self.client.tracks(missing)
        order = {str(ts.id).split(":")[0]: i for i, ts in enumerate(shorts)}
        tracks = sorted((to_track(t) for t in full if t), key=lambda t: order.get(t.id, 1_000_000))
        cover = None
        if pl.cover and pl.cover.uri:
            cover = cover_url(pl.cover.uri)
        elif pl.og_image:
            cover = cover_url(pl.og_image)
        data = {
            "title": pl.title,
            "description": pl.description,
            "count": pl.track_count,
            "duration_ms": pl.duration_ms,
            "cover": cover,
            "url": url or f"https://music.yandex.ru/users/{owner}/playlists/{kind}",
            "tracks": [t.to_dict() for t in tracks],
        }
        self._playlist = (time.time(), data)
        return data
