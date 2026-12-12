import asyncio
import contextlib
import json
import logging
import time
from collections import Counter
from urllib.parse import quote

from datetime import date

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from . import mood
from .inbox import MAX_LEN, RateLimit, clean
from .config import settings
from .hub import Hub, demo_lookup, demo_source
from .store import Store

class RedactToken(logging.Filter):
    """Последний рубеж: вырезает OAuth-токен из любой строки лога (в т.ч. из трейсбеков)."""

    def __init__(self, secret: str):
        super().__init__()
        self._secret = secret

    def filter(self, record: logging.LogRecord) -> bool:
        if not self._secret:
            return True
        try:
            self._redact(record)
        except Exception:  # фильтр не должен ронять вызывающий код; args могли содержать токен
            record.msg, record.args = "<log record unformattable>", None
            record.exc_info = record.exc_text = None
        return True

    def _redact(self, record: logging.LogRecord) -> None:
        msg = record.getMessage()
        exc = logging.Formatter().formatException(record.exc_info) if record.exc_info else ""
        if self._secret in msg or self._secret in exc:
            record.msg = msg.replace(self._secret, "***")
            record.args = None
            if exc:
                record.msg += "\n" + exc.replace(self._secret, "***")
                record.exc_info = None
                record.exc_text = None


class DropMessageAccess(logging.Filter):
    """Вырезает из access-лога uvicorn запросы к /api/msg: там IP, а отправителя мы не записываем."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args if isinstance(record.args, tuple) else ()
        return not (len(args) >= 3 and str(args[2]).startswith("/api/msg"))


def install_redaction(*secrets: str) -> None:
    """Фильтр на все обработчики: корневые и uvicorn (у них свои обработчики и propagate=False)."""
    for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access"):
        for h in logging.getLogger(name).handlers:
            for secret in filter(None, secrets):
                if not any(isinstance(f, RedactToken) and f._secret == secret for f in h.filters):
                    h.addFilter(RedactToken(secret))
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, DropMessageAccess) for f in access.filters):
        access.addFilter(DropMessageAccess())


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
install_redaction(settings.yandex_token, settings.youtube_api_key, settings.yandex_gpt_key)
log = logging.getLogger("angel")

RANGES = {"24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400}


async def _no_like(_: str) -> bool:
    return False


async def _fallback_poller(hub: Hub, yandex, ynison) -> None:
    """Если Ynison не подключён — берём текущий трек из очереди.

    Тишина Ynison — не повод: он шлёт сообщения только при изменениях, и на долгой паузе молчит.
    Опрос тогда выдавал остановленный трек за играющий. Мёртвое соединение ловит heartbeat (ynison.py).
    """
    while True:
        await asyncio.sleep(settings.poll_interval_s)
        if ynison.connected:
            continue
        try:
            await hub.on_state(await yandex.queue_state())
        except Exception:
            log.exception("queue poll failed")


async def _backfill(yandex, store: Store) -> None:
    """Громкость и цвета обложек для записей, сделанных до появления этих признаков (30 дней)."""
    try:
        n = await yandex.backfill_features(store, time.time() - RANGES["30d"])
        if n:
            log.info("mood features backfilled for %d tracks", n)
    except Exception:
        log.exception("mood features backfill failed")


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    install_redaction(settings.yandex_token, settings.youtube_api_key, settings.yandex_gpt_key)  # uvicorn мог перенастроить логи после импорта
    store = Store(settings.db_path)
    tasks: list[asyncio.Task] = []
    app.state.yandex = None
    if settings.demo:
        hub = Hub(store, demo_lookup, _no_like, settings.skip_ratio, settings.hide_when_private)
        tasks.append(asyncio.create_task(demo_source(hub)))
        log.warning("DEMO mode: tracks are fake")
    else:
        if not settings.yandex_token:
            raise RuntimeError("YANDEX_TOKEN is empty (or set DEMO=1)")
        from .yandex import Yandex
        from .ynison import YnisonClient

        yandex = Yandex(settings.yandex_token)
        await yandex.init()
        hub = Hub(store, yandex.track, yandex.is_liked, settings.skip_ratio, settings.hide_when_private)
        ynison = YnisonClient(settings.yandex_token, hub.on_state, settings.ynison_dump)
        tasks.append(asyncio.create_task(ynison.run()))
        tasks.append(asyncio.create_task(_fallback_poller(hub, yandex, ynison)))
        tasks.append(asyncio.create_task(_backfill(yandex, store)))
        app.state.yandex = yandex
    tasks.append(asyncio.create_task(hub.keepalive()))
    app.state.hub = hub
    app.state.store = store
    app.state.youtube = None
    if settings.youtube_api_key:
        from .youtube import YouTube

        app.state.youtube = YouTube(settings.youtube_api_key, settings.youtube_proxy)
    from .lore import Lore

    y = app.state.yandex
    app.state.lore = Lore(
        store, settings.lore_path, settings.yandex_gpt_key, settings.yandex_gpt_folder, settings.yandex_gpt_model,
        settings.lore_max_per_day, lyrics=y.lyrics if y else None, is_liked=y.is_liked if y else None,
    )
    yield
    for t in tasks:
        t.cancel()
    if app.state.youtube is not None:
        await app.state.youtube.close()
    await app.state.lore.close()


app = FastAPI(title="angel save me", lifespan=lifespan, docs_url=None, redoc_url=None)


@app.get("/api/now")
async def now(request: Request):
    return request.app.state.hub.snapshot()


class _Streams:
    """Учёт открытых SSE-потоков: всего и по IP."""

    def __init__(self):
        self.total = 0
        self.per_ip: Counter[str] = Counter()
        self._warned_at = 0.0

    def _reject(self, code: int, text: str, ip: str) -> HTTPException:
        if time.time() - self._warned_at > 60:  # не чаще раза в минуту: под нагрузкой лог не зальёт
            self._warned_at = time.time()
            log.warning("SSE %s: %s (ip=%s, total=%d, from ip=%d)", code, text, ip, self.total, self.per_ip[ip])
        return HTTPException(code, text, headers={"Retry-After": "30"})

    def acquire(self, ip: str) -> None:
        if self.total >= settings.sse_max_total:
            raise self._reject(503, "too many listeners", ip)
        if self.per_ip[ip] >= settings.sse_max_per_ip:
            raise self._reject(429, "too many streams from this address", ip)
        self.total += 1
        self.per_ip[ip] += 1

    def release(self, ip: str) -> None:
        self.total -= 1
        self.per_ip[ip] -= 1
        if self.per_ip[ip] <= 0:
            del self.per_ip[ip]


streams = _Streams()


class _SSEResponse(StreamingResponse):
    """Освобождает слот потока в любом случае: даже если генератор так и не стартовал."""

    def __init__(self, content, on_close, **kw):
        super().__init__(content, **kw)
        self._on_close = on_close

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._on_close()


@app.get("/api/stream")
async def stream(request: Request):
    hub = request.app.state.hub
    ip = request.client.host if request.client else "?"
    # слот занимаем сразу, без await между проверкой и учётом: параллельный залп не проскочит лимит
    streams.acquire(ip)
    q = hub.subscribe()
    closed = False

    def close():
        nonlocal closed
        if not closed:
            closed = True
            hub.unsubscribe(q)
            streams.release(ip)

    async def gen():
        yield "retry: 3000\n\n"
        yield f"event: status\ndata: {json.dumps(hub.snapshot(), ensure_ascii=False)}\n\n"
        while True:
            if await request.is_disconnected():
                break
            try:
                item = await asyncio.wait_for(q.get(), timeout=30)
            except asyncio.TimeoutError:
                continue
            if item is hub.CLOSE:  # не успевал читать — закрываем, браузер переподключится
                break
            yield item

    return _SSEResponse(
        gen(),
        close,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/history")
async def history(request: Request, limit: int = Query(50, ge=1, le=200)):
    rows = request.app.state.store.history(limit)
    step = max(1, settings.history_time_step_s)
    return [
        {
            **{k: r[k] for k in ("track_id", "title", "artists", "album_id", "genre", "cover", "skipped", "liked")},
            "started_at": int(r["started_at"] // step * step),  # без точного времени: приватность
        }
        for r in rows
    ]


@app.get("/api/mood")
async def get_mood(request: Request, range: str = Query("24h", pattern="^(24h|7d|30d)$")):
    plays = request.app.state.store.since(time.time() - RANGES[range])
    return {"range": range, **mood.analyze(plays)}


@app.get("/api/playlist")
async def playlist(request: Request):
    y = request.app.state.yandex
    if y is None or not settings.playlist_owner:
        raise HTTPException(404, "playlist not configured")
    try:
        return await y.playlist(settings.playlist_owner, settings.playlist_kind, settings.playlist_url)
    except Exception:
        log.exception("playlist fetch failed")
        raise HTTPException(502, "yandex unavailable")


@app.get("/api/wave")
async def wave(request: Request):
    snap = request.app.state.hub.snapshot()
    t = snap["track"]
    return {
        "my_wave": settings.wave_url or None,
        "track": t["url"] if t else None,
        "genre": t["genre"] if t else None,
        "genre_url": f"https://music.yandex.ru/genre/{quote(t['genre'], safe='')}" if t and t.get("genre") else None,
    }


@app.get("/api/radio")
async def radio(request: Request):
    """Ролик YouTube для текущего трека. Ищем только то, что играет сейчас: произвольные id
    снаружи не принимаем, чтобы никто не мог сжечь квоту API."""
    yt = request.app.state.youtube
    if yt is None:
        raise HTTPException(404, "radio disabled")
    hub = request.app.state.hub
    track = hub.track
    if track is None or hub.status() == "offline":
        return {"track_id": None, "video_id": None, "yt_duration_ms": 0, "alternates": [], "reason": "offline"}
    found, reason = await yt.find_all(track)
    best = found[0] if found else None
    return {
        "track_id": track.id,
        "video_id": best["video_id"] if best else None,
        "yt_duration_ms": best["duration_ms"] if best else 0,
        # запасные ролики: основной может не играть у слушателя (регион, VPN в другой стране)
        "alternates": found[1:],
        "reason": reason,
    }


@app.get("/api/lore")
async def lore(request: Request):
    """Фразы лора для текущего трека. Произвольные id снаружи не принимаем: генерации платные."""
    hub = request.app.state.hub
    track = hub.track
    if track is None or hub.status() == "offline":
        return {"track_id": None, "lines": {}}
    return {"track_id": track.id, "lines": await request.app.state.lore.lines(track)}


class Message(BaseModel):
    text: str


_msg_limit = RateLimit(settings.msg_per_ip, settings.msg_window_s)


@app.post("/api/msg", status_code=204)
async def post_message(request: Request, body: Message):
    """Анонимное сообщение. Сохраняется только текст и дата; IP используется лишь для лимита в памяти.

    Ничего не логируем: ни текст, ни адрес (в том числе при отказах).
    """
    origin = request.headers.get("origin")
    if origin and origin.split("://", 1)[-1] != request.headers.get("host"):
        raise HTTPException(403, "foreign origin")
    if not request.headers.get("content-type", "").startswith("application/json"):
        raise HTTPException(415, "json only")
    text = clean(body.text)
    if not text:
        raise HTTPException(422, "empty")
    if len(text) > MAX_LEN:
        raise HTTPException(413, f"max {MAX_LEN} chars")
    ip = request.client.host if request.client else "?"
    if not _msg_limit.allow(ip):
        raise HTTPException(429, "slow down", headers={"Retry-After": str(settings.msg_window_s)})
    store = request.app.state.store
    today = date.today().isoformat()
    if store.count_messages(today) >= settings.msg_per_day or store.count_messages() >= settings.msg_store_max:
        raise HTTPException(507, "inbox full")
    store.add_message(text, today)


@app.get("/api/health")
async def health():
    return {"ok": True}


# Для локального запуска без Caddy: STATIC_DIR=../frontend/public — фронт и API на одном адресе.
if settings.static_dir:
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="static")
