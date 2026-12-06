import asyncio
import contextlib
import json
import logging
import time

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from . import mood
from .config import settings
from .hub import Hub, demo_lookup, demo_source
from .store import Store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("angel")

RANGES = {"24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400}


async def _no_like(_: str) -> bool:
    return False


async def _fallback_poller(hub: Hub, yandex, ynison) -> None:
    """Если Ynison молчит больше минуты — берём текущий трек из очереди."""
    while True:
        await asyncio.sleep(settings.poll_interval_s)
        if ynison.connected and time.time() - ynison.last_message_at < 600:
            continue
        try:
            await hub.on_state(await yandex.queue_state())
        except Exception:
            log.exception("queue poll failed")


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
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
        app.state.yandex = yandex
    tasks.append(asyncio.create_task(hub.keepalive()))
    app.state.hub = hub
    app.state.store = store
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="angel save me", lifespan=lifespan, docs_url=None, redoc_url=None)


@app.get("/api/now")
async def now(request: Request):
    return request.app.state.hub.snapshot()


@app.get("/api/stream")
async def stream(request: Request):
    hub = request.app.state.hub
    q = hub.subscribe()

    async def gen():
        try:
            yield "retry: 3000\n\n"
            yield f"event: status\ndata: {json.dumps(hub.snapshot(), ensure_ascii=False)}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    yield await asyncio.wait_for(q.get(), timeout=30)
                except asyncio.TimeoutError:
                    continue
        finally:
            hub.unsubscribe(q)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/history")
async def history(request: Request, limit: int = Query(50, ge=1, le=200)):
    rows = request.app.state.store.history(limit)
    return [
        {k: r[k] for k in ("track_id", "title", "artists", "album_id", "genre", "cover", "started_at", "skipped", "liked")}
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
        "genre_url": f"https://music.yandex.ru/genre/{t['genre']}" if t and t.get("genre") else None,
    }


@app.get("/api/health")
async def health():
    return {"ok": True}


# Для локального запуска без Caddy: STATIC_DIR=../frontend/public — фронт и API на одном адресе.
if settings.static_dir:
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="static")
