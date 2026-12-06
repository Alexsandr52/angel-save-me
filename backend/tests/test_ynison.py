import json
from pathlib import Path

from app.ynison import _initial_message, parse_state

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
