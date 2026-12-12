"""Сводит источники (Ynison / опрос очереди / demo) в одно состояние, пишет историю, рассылает SSE."""

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable

from .models import PlayerState, Track
from .store import Store

log = logging.getLogger(__name__)

TrackLookup = Callable[[str], Awaitable[Track | None]]
LikeLookup = Callable[[str], Awaitable[bool]]


class Hub:
    def __init__(
        self,
        store: Store,
        lookup: TrackLookup,
        is_liked: LikeLookup,
        skip_ratio: float = 0.3,
        hide_inactive: bool = True,
        clock: Callable[[], float] = time.time,
    ):
        self.store = store
        self._lookup = lookup
        self._is_liked = is_liked
        self._skip_ratio = skip_ratio
        self._hide_inactive = hide_inactive
        self._clock = clock
        self._subs: set[asyncio.Queue] = set()
        self._lock = asyncio.Lock()

        self.track: Track | None = None
        self.state = PlayerState()
        self.updated_at = 0.0  # когда пришло последнее состояние (для экстраполяции прогресса)
        self.changed_at = 0.0  # когда последний раз менялся трек или прогресс
        self._last_status = "offline"
        self._play_id: int | None = None

    # ---------- публичное состояние ----------
    # Некоторые клиенты (iOS) шлют смену трека, но помечают себя offline и paused=True,
    # хотя музыка играет. Тогда считаем трек играющим «по оценке», пока не истечёт его длительность.
    GRACE_S = 60.0
    FALLBACK_TRACK_S = 300.0

    def _duration(self) -> int:
        return self.state.duration_ms or (self.track.duration_ms if self.track else 0)

    def _inferred(self) -> bool:
        """Нет честного «играет», но трек недавно сменился — вероятно, играет."""
        if self.track is None or (self.state.active and not self.state.paused):
            return False
        if self.state.active:  # активное устройство честно сообщило паузу
            return False
        dur_s = self._duration() / 1000 or self.FALLBACK_TRACK_S
        left = dur_s - self.state.progress_ms / 1000
        return self._clock() - self.changed_at < max(left, 0) + self.GRACE_S

    def _playing(self) -> bool:
        return (self.state.active and not self.state.paused) or self._inferred()

    def progress_now(self) -> int:
        p = self.state.progress_ms
        if self._playing() and self.updated_at:
            p += int((self._clock() - self.updated_at) * 1000)
        dur = self._duration()
        return min(p, dur) if dur else p

    def status(self) -> str:
        if self.track is None:
            return "offline"
        if self._playing():
            return "playing"
        if self._hide_inactive and not self.state.active:
            return "offline"
        return "paused"

    def snapshot(self) -> dict:
        status = self.status()
        visible = status != "offline"
        return {
            "status": status,
            "track": self.track.to_dict() if (self.track and visible) else None,
            "progress_ms": self.progress_now() if visible else 0,
            "duration_ms": self._duration() if visible else 0,
            "source": self.state.extra.get("source"),
            "via": self.state.extra.get("via") if visible else None,  # с чего слушают: phone / computer / …
            "approx": bool(self.state.extra.get("approx")) or (visible and self._inferred()),
            "server_time": self._clock(),
        }

    # ---------- подписки SSE ----------
    # В очереди подписчика: строка SSE или CLOSE — «поток закрыт сервером, переподключись».
    CLOSE = None

    @property
    def subscriber_count(self) -> int:
        return len(self._subs)

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=32)
        self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs.discard(q)

    def _put(self, q: asyncio.Queue, payload: str) -> None:
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            # Медленный клиент: отписываем и закрываем его поток, иначе он молча «замёрзнет».
            # EventSource сам переподключится и получит свежий снапшот.
            self._subs.discard(q)
            log.info("SSE: slow subscriber dropped, %d left", len(self._subs))
            while not q.empty():
                q.get_nowait()
            q.put_nowait(self.CLOSE)

    def _broadcast(self, event: str) -> None:
        self._last_status = self.status()
        payload = f"event: {event}\ndata: {json.dumps(self.snapshot(), ensure_ascii=False)}\n\n"
        for q in list(self._subs):
            self._put(q, payload)

    # ---------- приём состояния ----------
    async def on_state(self, new: PlayerState) -> None:
        async with self._lock:
            prev_status = self.status()
            changed = new.track_id is not None and (
                self.track is None or new.track_id != self.track.id
            )
            if changed:
                self._close_play()
                track = await self._lookup(new.track_id)
                if track is None:
                    log.warning("track %s not found", new.track_id)
                else:
                    if new.album_id and not track.album_id:
                        track.album_id = new.album_id
                    self.track = track
                    last = self.store.last()
                    resumed = (  # после перезапуска сервера тот же трек ещё играет — не дублируем
                        self._play_id is None
                        and last is not None
                        and last["track_id"] == track.id
                        and last["skipped"] is None
                        and self._clock() - last["started_at"] < (track.duration_ms / 1000 or 300) + 60
                    )
                    if resumed:
                        self._play_id = last["id"]
                    else:
                        liked = await self._is_liked(track.id)
                        self._play_id = self.store.start_play(track, liked=liked, at=self._clock())
            if changed or new.progress_ms != self.state.progress_ms or new.paused != self.state.paused:
                self.changed_at = self._clock()
            self.state = new
            self.updated_at = self._clock()
            if changed and self.track is not None:
                self._broadcast("track")
            elif self.status() != prev_status:
                self._broadcast("status")
            else:
                self._broadcast("progress")

    def _close_play(self) -> None:
        if self._play_id is not None:
            self.store.finish_play(self._play_id, self.progress_now(), self._skip_ratio)
            self._play_id = None

    async def keepalive(self, every: float = 15.0) -> None:
        while True:
            await asyncio.sleep(every)
            if self.status() != self._last_status:  # истекла оценка «играет» — сообщим фронту
                self._broadcast("status")
            # именованное событие, а не комментарий: комментарии EventSource не показывает,
            # а по ping браузер понимает, что поток жив (иначе переподключается сам)
            ping = f"event: ping\ndata: {json.dumps({'server_time': self._clock()})}\n\n"
            for q in list(self._subs):
                self._put(q, ping)


# ---------- demo-источник для разработки фронта без токена ----------
DEMO_TRACKS = [
    Track("demo1", "Neon Rain", ["DEMO // Ghost Signal"], None, "demo", "phonk", 158_000),
    Track("demo2", "Static Heart", ["DEMO // Night Relay"], None, "demo", "alternative", 201_000),
    Track("demo3", "Low Orbit", ["DEMO // Halo Drift"], None, "demo", "ambient", 244_000),
    Track("demo4", "Glass City", ["DEMO // ctrl+alt"], None, "demo", "electronics", 189_000),
]


async def demo_lookup(track_id: str) -> Track | None:
    return next((t for t in DEMO_TRACKS if t.id == track_id), None)


async def demo_source(hub: Hub, step_s: float = 40.0) -> None:
    i = 0
    while True:
        t = DEMO_TRACKS[i % len(DEMO_TRACKS)]
        for k in range(int(step_s // 5)):
            await hub.on_state(
                PlayerState(
                    track_id=t.id,
                    progress_ms=k * 5000,
                    duration_ms=t.duration_ms,
                    paused=False,
                    active=True,
                    extra={"source": "demo"},
                )
            )
            await asyncio.sleep(5)
        i += 1
