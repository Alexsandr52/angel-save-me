"""Поиск текущего трека на YouTube для радио на сайте.

Звук мы не скачиваем и не храним: фронт играет ролик в официальном встроенном плеере YouTube,
сервер только подбирает video_id. Выбор роликов вынесен в чистую функцию rank() и покрыт тестами.

Квота YouTube Data API — 10 000 единиц в сутки: search стоит 100, videos — 1, то есть ~99 новых
треков в день. Поэтому соответствие трек → ролик помним в памяти процесса (на диск ничего не пишем).
"""

import asyncio
import logging
import re
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone

from .models import Track

log = logging.getLogger(__name__)

API = "https://www.googleapis.com/youtube/v3"
MAX_DIFF_MS = 15_000  # Topic: длиннее или короче трека больше чем на 15 с — другая версия, синхрон не сойдётся
MAX_DIFF_OTHER_MS = 5_000  # прочие ролики (клипы, загрузки): только почти точное совпадение длины
# версии, которые звучат иначе, чем трек у Яндекса (если слова нет в самом названии трека)
OTHER_VERSIONS = ("live", "cover", "remix", "slowed", "sped up", "speed up", "nightcore", "8d", "karaoke",
                  "instrumental", "reverb", "bass boosted", "концерт", "кавер", "ремикс")


class QuotaExceeded(Exception):
    pass


_ISO = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


def parse_iso_duration(s) -> int:
    """'PT3M25S' -> 205000 (мс). 0, если строка не разобралась."""
    m = _ISO.match(str(s or ""))
    if not m:
        return 0
    d, h, mi, sec = (int(x or 0) for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60_000 + sec * 1000


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", s.lower()).split())


def _has_word(word: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.IGNORECASE) is not None


ALTERNATES = 2  # запасные ролики: у слушателя ролик может быть заблокирован в его регионе


def rank(track: Track, items: list[dict]) -> list[dict]:
    """Ответ videos.list -> подходящие ролики {"video_id", "duration_ms"}, лучший первым.

    Плеер на сайте невидим, важен только звук. Предпочитаем каналы «… - Topic»: это аудио
    с альбома, тайминг как у Яндекса. Прочие ролики берём, только если длина почти совпала
    (у клипов бывают вставки). Меньше очков — лучше: секунды расхождения длительности,
    бонусы за Topic, совпадение названия и артиста. Чужие версии (remix, live…) звучат иначе:
    они идут, только если ничего другого нет, и тогда одна.
    """
    want = track.duration_ms
    title = _norm(track.title)
    artists = [_norm(a) for a in track.artists if a]
    allowed = {w for w in OTHER_VERSIONS if _has_word(w, track.title)}
    clean: list[tuple[float, dict]] = []
    other: list[tuple[float, dict]] = []
    for it in items:
        status = it.get("status") or {}
        details = it.get("contentDetails") or {}
        snippet = it.get("snippet") or {}
        if not it.get("id") or not status.get("embeddable") or status.get("privacyStatus", "public") != "public":
            continue
        if (details.get("contentRating") or {}).get("ytRating") == "ytAgeRestricted":
            continue  # встроенный плеер такие не играет
        dur = parse_iso_duration(details.get("duration"))
        name, channel = snippet.get("title") or "", snippet.get("channelTitle") or ""
        topic = channel.endswith(" - Topic")
        if not dur or (want and abs(dur - want) > (MAX_DIFF_MS if topic else MAX_DIFF_OTHER_MS)):
            continue
        score = abs(dur - want) / 1000 if want else 0.0
        if topic:
            score -= 10
        if title and title in _norm(name):
            score -= 5
        if any(a and (a in _norm(channel) or a in _norm(name)) for a in artists):
            score -= 3
        foreign = any(w not in allowed and _has_word(w, name) for w in OTHER_VERSIONS)
        (other if foreign else clean).append((score, {"video_id": str(it["id"]), "duration_ms": dur}))
    if clean:
        return [v for _, v in sorted(clean, key=lambda x: x[0])]
    return [min(other, key=lambda x: x[0])[1]] if other else []


def pick(track: Track, items: list[dict]) -> dict | None:
    """Лучший ролик или None (см. rank)."""
    found = rank(track, items)
    return found[0] if found else None


def next_quota_reset(now: float) -> float:
    """Квота YouTube обнуляется в полночь по тихоокеанскому времени."""
    try:
        from zoneinfo import ZoneInfo

        tz = ZoneInfo("America/Los_Angeles")
    except Exception:  # в образе может не быть tzdata: берём PST без перехода на летнее время
        tz = timezone(timedelta(hours=-8))
    local = datetime.fromtimestamp(now, tz)
    midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.timestamp()


Fetch = Callable[[str, dict], Awaitable[dict]]


class YouTube:
    def __init__(
        self,
        key: str,
        proxy: str = "",
        fetch: Fetch | None = None,
        clock: Callable[[], float] = time.time,
        cache_size: int = 2000,
        miss_ttl_s: float = 3600.0,
    ):
        self._key = key
        self._proxy = proxy or None
        self._fetch = fetch or self._http_get
        self._clock = clock
        self._cache_size = cache_size
        self._miss_ttl = miss_ttl_s
        self._cache: OrderedDict[str, tuple[float, list[dict]]] = OrderedDict()
        self._inflight: dict[str, asyncio.Future] = {}
        self._quota_until = 0.0
        self._session = None

    async def find(self, track: Track) -> tuple[dict | None, str | None]:
        """(лучший ролик, причина неудачи): причина — not_found | quota | error, у найденного None."""
        found, reason = await self.find_all(track)
        return (found[0] if found else None), reason

    async def find_all(self, track: Track) -> tuple[list[dict], str | None]:
        """(лучший ролик и до ALTERNATES запасных, причина неудачи). Пустой список — не нашли."""
        hit = self._cache.get(track.id)
        if hit is not None and (hit[1] or self._clock() - hit[0] < self._miss_ttl):
            self._cache.move_to_end(track.id)
            return hit[1], None if hit[1] else "not_found"
        if self._clock() < self._quota_until:
            return [], "quota"
        fut = self._inflight.get(track.id)
        if fut is None:  # одновременные запросы одного трека делят один поиск
            fut = asyncio.ensure_future(self._search(track))
            self._inflight[track.id] = fut
            fut.add_done_callback(lambda _: self._inflight.pop(track.id, None))
        return await asyncio.shield(fut)

    async def _search(self, track: Track) -> tuple[list[dict], str | None]:
        query = f"{' '.join(track.artists)} {track.title}".strip()
        try:
            found = await self._fetch("search", {
                "part": "id", "q": query, "type": "video", "maxResults": "10",
                "videoEmbeddable": "true", "videoSyndicated": "true",
            })
            ids = [i["id"]["videoId"] for i in found.get("items") or [] if (i.get("id") or {}).get("videoId")]
            items = []
            if ids:
                videos = await self._fetch("videos", {"part": "snippet,contentDetails,status", "id": ",".join(ids)})
                items = videos.get("items") or []
        except QuotaExceeded:
            self._quota_until = next_quota_reset(self._clock())
            log.warning("youtube quota exceeded, radio search paused until the reset")
            return [], "quota"
        except Exception as e:  # сеть, ответ не JSON и т.п.: не запоминаем, попробуем на следующем запросе
            log.warning("youtube search failed: %s: %s", type(e).__name__, e)
            return [], "error"
        result = rank(track, items)[: 1 + ALTERNATES]
        self._cache[track.id] = (self._clock(), result)
        self._cache.move_to_end(track.id)
        while len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return result, None if result else "not_found"

    async def _http_get(self, path: str, params: dict) -> dict:
        import aiohttp  # ленивый импорт: pick() тестируется без зависимостей

        if self._session is None:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10))
        # ключ в заголовке, а не в URL: адрес запроса попадает в текст ошибок aiohttp и в логи
        async with self._session.get(
            f"{API}/{path}", params=params, headers={"X-Goog-Api-Key": self._key}, proxy=self._proxy
        ) as r:
            data = await r.json(content_type=None)
            error = (data or {}).get("error") or {}
            if r.status == 403 and any(
                e.get("reason") in ("quotaExceeded", "dailyLimitExceeded") for e in error.get("errors") or []
            ):
                raise QuotaExceeded
            if r.status != 200:
                raise RuntimeError(f"{path}: HTTP {r.status} {str(error.get('message', ''))[:160]}")
            return data

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None
