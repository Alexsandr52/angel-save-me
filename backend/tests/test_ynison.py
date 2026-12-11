import json
from pathlib import Path

from app.ynison import _initial_message, device_kind, parse_state, playing_device

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text())


def test_parse_playing():
    s = parse_state(load("ynison_playing.json"))
    assert s.track_id == "222"
    assert s.album_id == "22"
    assert s.progress_ms == 73000 and s.duration_ms == 215000  # int64 приходят строками
    assert s.paused is False and s.active is True


def test_parse_idle():
    s = parse_state(load("ynison_idle.json"))
    assert s.track_id is None and s.active is False and s.paused is True


def test_parse_non_state_message():
    assert parse_state({"error": {"message": "x"}}) is None


def test_parse_skips_non_track_playable():
    msg = load("ynison_playing.json")
    msg["player_state"]["player_queue"]["playable_list"][1]["playable_type"] = "VIDEO_CLIP"
    assert parse_state(msg).track_id is None


def test_watcher_is_shadow_and_cannot_play():
    dev = _initial_message("abc")["update_full_state"]["device"]
    assert dev["is_shadow"] is True
    assert dev["capabilities"]["can_be_player"] is False
    assert dev["capabilities"]["can_be_remote_controller"] is False


def test_parse_real_paused_message():
    # снято с живого Ynison (обезличено): волна на паузе, активного устройства нет
    s = parse_state(load("ynison_real_paused.json"))
    assert s.track_id == "119519958" and s.album_id == "28326384"
    assert s.paused is True and s.active is False
    assert s.duration_ms == 140800


def test_device_from_active_id():
    assert parse_state(load("ynison_playing.json")).extra["via"] == "phone"  # ANDROID


def test_device_ios_without_active_falls_back_to_only_device():
    # реальное поведение iPhone: offline, нет active_device_id, но устройство в списке одно
    assert parse_state(load("ynison_real_paused.json")).extra["via"] == "phone"


def test_device_picks_status_author_among_many():
    msg = load("ynison_real_paused.json")
    msg["devices"] = [
        {"info": {"device_id": "a", "type": "IOS"}, "is_offline": True},
        {"info": {"device_id": "b", "type": "MACOS"}, "is_offline": True},
    ]
    msg["player_state"]["status"]["version"] = {"device_id": "b"}
    assert playing_device(msg) == "computer"
    del msg["player_state"]["status"]["version"]
    assert playing_device(msg) is None  # двое офлайн и автора нет — не гадаем


def test_device_kind_mapping_and_no_titles_leak():
    assert device_kind("IPAD") == "tablet" and device_kind("ANDROID_TV") == "tv"
    assert device_kind("SMART_SPEAKER") == "speaker" and device_kind("WEB") == "web"
    assert device_kind("SOMETHING_NEW") is None and device_kind(None) is None


def test_unreachable_node_rotates_device_id():
    """Редиректор закрепляет узел за device_id: при недоступном узле нужна новая личина."""
    import asyncio
    import json

    import aiohttp
    import pytest

    from app.ynison import YnisonClient

    class Redirect:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def receive(self, timeout=None):
            class M:
                data = json.dumps({"host": "dead.ynison.example", "redirect_ticket": "t", "session_id": 1})

            return M()

    class Http:
        def ws_connect(self, url, **kw):
            if "redirector" in url:
                return Redirect()

            async def fail():
                raise aiohttp.ClientConnectionError("unreachable")

            return fail()

    c = YnisonClient("tok", None, None)
    before = c._device_id
    with pytest.raises(aiohttp.ClientConnectionError):
        asyncio.run(c._session_once(Http()))
    assert c._device_id != before
