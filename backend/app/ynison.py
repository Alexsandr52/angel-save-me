"""Клиент Ynison — WebSocket, через который клиенты Яндекс Музыки синхронизируют «что играет».

Протокол неофициальный (по открытым реализациям), поэтому разбор вынесен в чистую функцию
parse_state() и покрыт тестами на фикстурах. Мы подключаемся «теневым» устройством
(is_shadow, can_be_player=False) и только читаем состояние: ничего не переключаем.
"""

import asyncio
import json
import logging
import secrets
import time
import uuid
from collections.abc import Awaitable, Callable

from .models import PlayerState

log = logging.getLogger(__name__)

REDIRECTOR = "wss://ynison.music.yandex.ru/redirector.YnisonRedirectService/GetRedirectToYnison"
STATE_PATH = "/ynison_state.YnisonStateService/PutYnisonState"


def _int(x, default: int = 0) -> int:
    try:
        return int(x)
    except (TypeError, ValueError):
        return default


# Тип устройства Ynison -> обобщённый класс для сайта. Название устройства наружу не отдаём:
# в нём бывает имя владельца («iPhone Саши»).
_DEVICE_KINDS = (
    ("IPAD", "tablet"),
    ("TABLET", "tablet"),
    ("IOS", "phone"),
    ("IPHONE", "phone"),
    ("ANDROID_TV", "tv"),
    ("TV", "tv"),
    ("ANDROID", "phone"),
    ("SPEAKER", "speaker"),
    ("STATION", "speaker"),
    ("CAR", "car"),
    ("WATCH", "watch"),
    ("MAC", "computer"),
    ("WINDOWS", "computer"),
    ("LINUX", "computer"),
    ("DESKTOP", "computer"),
    ("WEB", "web"),
)


def device_kind(device_type) -> str | None:
    t = str(device_type or "").upper()
    return next((kind for key, kind in _DEVICE_KINDS if key in t), None)


def playing_device(msg: dict) -> str | None:
    """С какого устройства слушают: класс устройства или None, если понять нельзя.

    Порядок: активное устройство -> кто последним менял статус / очередь -> единственное
    подключённое устройство. iOS не объявляет себя активным, поэтому нужны запасные шаги.
    """
    listed = [d for d in msg.get("devices") or [] if isinstance(d, dict)]
    devices = {(d.get("info") or {}).get("device_id"): d for d in listed}
    devices.pop(None, None)
    ps = msg.get("player_state") or {}
    candidates = [
        msg.get("active_device_id_optional"),
        ((ps.get("status") or {}).get("version") or {}).get("device_id"),
        ((ps.get("player_queue") or {}).get("version") or {}).get("device_id"),
    ]
    found = next((devices[c] for c in candidates if c and c in devices), None)
    if found is None:
        online = [d for d in listed if not d.get("is_offline")]
        if len(listed) == 1:
            found = listed[0]
        elif len(online) == 1:
            found = online[0]
    return device_kind((found.get("info") or {}).get("type")) if found else None


def parse_state(msg: dict) -> PlayerState | None:
    """Ответ PutYnisonState -> PlayerState. None, если в сообщении нет состояния плеера."""
    ps = msg.get("player_state")
    if not isinstance(ps, dict):
        return None
    queue = ps.get("player_queue") or {}
    status = ps.get("status") or {}
    items = queue.get("playable_list") or []
    idx = _int(queue.get("current_playable_index"), -1)
    active_device = msg.get("active_device_id_optional")

    state = PlayerState(
        progress_ms=_int(status.get("progress_ms")),
        duration_ms=_int(status.get("duration_ms")),
        paused=bool(status.get("paused", True)),
        active=bool(active_device),
        extra={"source": "ynison", "via": playing_device(msg)},
    )
    if 0 <= idx < len(items):
        item = items[idx]
        if item.get("playable_type", "TRACK") == "TRACK" and item.get("playable_id"):
            state.track_id = str(item["playable_id"])
            album = item.get("album_id_optional")
            state.album_id = str(album) if album else None
    return state


def _protocol_header(proto: dict) -> str:
    return f"Bearer, v2, {json.dumps(proto)}"


def _initial_message(device_id: str) -> dict:
    version = {"device_id": device_id, "version": 0, "timestamp_ms": 0}
    return {
        "update_full_state": {
            "player_state": {
                "player_queue": {
                    "current_playable_index": -1,
                    "entity_id": "",
                    "entity_type": "VARIOUS",
                    "playable_list": [],
                    "options": {"repeat_mode": "NONE"},
                    "entity_context": "BASED_ON_ENTITY_BY_DEFAULT",
                    "version": version,
                    "from_optional": "",
                },
                "status": {
                    "duration_ms": 0,
                    "paused": True,
                    "playback_speed": 1,
                    "progress_ms": 0,
                    "version": version,
                },
            },
            "device": {
                "capabilities": {
                    "can_be_player": False,
                    "can_be_remote_controller": False,
                    "volume_granularity": 16,
                },
                "info": {
                    "device_id": device_id,
                    "type": "WEB",
                    "title": "angel-save-me watcher",
                    "app_name": "Chrome",
                },
                "volume_info": {"volume": 0},
                "is_shadow": True,
            },
            "is_currently_active": False,
        },
        "rid": str(uuid.uuid4()),
        "player_action_timestamp_ms": 0,
        "activity_interception_type": "DO_NOT_INTERCEPT_BY_DEFAULT",
    }


class YnisonClient:
    def __init__(self, token: str, on_state: Callable[[PlayerState], Awaitable[None]], dump_path: str = ""):
        self._token = token
        self._dump_path = dump_path  # отладка: сюда пишется последнее сырое сообщение
        self._on_state = on_state
        self._device_id = secrets.token_hex(8)
        self.connected = False
        self.last_message_at = 0.0

    def _headers(self, proto: dict) -> dict:
        return {
            "Sec-WebSocket-Protocol": _protocol_header(proto),
            "Origin": "http://music.yandex.ru",
            "Authorization": f"OAuth {self._token}",
        }

    async def _session_once(self, http) -> None:
        import aiohttp

        proto = {
            "Ynison-Device-Id": self._device_id,
            "Ynison-Device-Info": json.dumps({"app_name": "Chrome", "type": 1}),
        }
        async with http.ws_connect(REDIRECTOR, headers=self._headers(proto)) as ws:
            redirect = json.loads((await ws.receive(timeout=15)).data)
        host, ticket = redirect["host"], redirect["redirect_ticket"]
        proto["Ynison-Redirect-Ticket"] = ticket
        proto["Ynison-Session-Id"] = str(redirect.get("session_id", ""))

        url = f"wss://{host}{STATE_PATH}"
        try:
            ws_cm = await http.ws_connect(url, headers=self._headers(proto), heartbeat=30)
        except (aiohttp.ClientConnectionError, asyncio.TimeoutError, OSError):
            # редиректор закрепляет узел за device_id: если узел недоступен (бывает с зарубежного сервера),
            # без новой личины мы будем стучаться в него вечно
            self._device_id = secrets.token_hex(8)
            raise
        async with ws_cm as ws:
            await ws.send_str(json.dumps(_initial_message(self._device_id)))
            self.connected = True
            log.info("ynison connected")
            async for m in ws:
                if m.type != aiohttp.WSMsgType.TEXT:
                    if m.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSED):
                        break
                    continue
                self.last_message_at = time.time()
                data = json.loads(m.data)
                if self._dump_path:
                    with open(self._dump_path, "w", encoding="utf-8") as f:
                        json.dump(data, f, ensure_ascii=False, indent=1)
                if "error" in data:
                    log.warning("ynison error: %s", data["error"])
                    break
                state = parse_state(data)
                if state is not None:
                    await self._on_state(state)

    async def run(self) -> None:
        import aiohttp  # ленивый импорт: parse_state() тестируется без зависимостей

        backoff = 2.0
        # долгий connect к недоступному узлу держал сессию ~30 с: 10 с хватает с запасом
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(sock_connect=10)) as http:
            while True:
                started = time.time()
                try:
                    await self._session_once(http)
                except asyncio.CancelledError:
                    raise
                except Exception as e:  # сеть, протокол, авторизация — логируем и переподключаемся
                    # не %r: repr ошибок aiohttp содержит заголовки запроса, то есть OAuth-токен
                    # сетевые ошибки — одной строкой; прочие (наш код, разбор) — со стеком.
                    # Токен из трейсбека вырезает RedactToken (app.main).
                    net = isinstance(e, (aiohttp.ClientError, asyncio.TimeoutError, OSError))
                    log.warning("ynison session failed: %s: %s", type(e).__name__, e, exc_info=not net)
                finally:
                    self.connected = False
                if time.time() - started > 60:
                    backoff = 2.0
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 120)
