from datetime import datetime

from app.mood import analyze, genre_point, label_for, track_point


def ts(hour):
    return datetime(2026, 12, 1, hour, 0).timestamp()


def play(genre, hour=15, skipped=0, liked=0):
    return {"genre": genre, "started_at": ts(hour), "skipped": skipped, "liked": liked}


def test_genre_matching_order():
    assert genre_point("postrock")[:2] == (0.35, 0.4)
    assert genre_point("kpop")[:2] == (0.8, 0.75)
    assert genre_point("foreignrap")[:2] == (0.45, 0.55)
    assert genre_point(None)[2] is False


def test_labels():
    assert label_for(0.2, 0.9) == "RAGE"
    assert label_for(0.2, 0.2) == "MELANCHOLY"
    assert label_for(0.8, 0.8) == "EUPHORIA"
    assert label_for(0.8, 0.2) == "CHILL"
    assert label_for(0.5, 0.5) == "FOCUS"


def test_empty():
    assert analyze([])["label"] == "NO_SIGNAL"


def test_phonk_night_is_rage():
    r = analyze([play("phonk", hour=2) for _ in range(5)])
    assert r["label"] == "RAGE"
    assert r["night_share"] == 1.0
    assert r["hourly_energy"][2] == 0.85


def test_ambient_is_melancholy_or_chill():
    r = analyze([play("ambient", hour=23)])
    assert r["label"] == "MELANCHOLY"


def test_skips_weigh_less():
    plays = [play("dance")] + [play("metal", skipped=1) for _ in range(2)]
    r = analyze(plays)
    assert r["valence"] > 0.45  # dance перевешивает два скипнутых metal
    assert r["skip_rate"] == round(2 / 3, 3)


# реальные признаки треков из истории (Яндекс, 2026-12)
SAD_RAP = {"genre": "rusrap", "loudness": -8.11, "color_avg": "#222221", "color_accent": "#9a9a97"}  # «город в холоде»
LOUD_RED = {"genre": "rusrap", "loudness": -3.8, "color_avg": "#300d0c", "color_accent": "#e05551"}


def _play(at, **kw):
    return {"started_at": at, "skipped": 0, "liked": 0, **kw}


def test_dark_grey_rap_is_melancholy_not_rage():
    m = analyze([_play(ts(15) + i * 200, **SAD_RAP) for i in range(10)], now=ts(18))
    assert m["label"] == "MELANCHOLY"


def test_loud_saturated_red_rap_is_rage():
    m = analyze([_play(ts(15) + i * 200, **LOUD_RED) for i in range(10)], now=ts(18))
    assert m["label"] == "RAGE"


def test_genre_only_rows_still_work():
    v, e, known, feat = track_point({"genre": "ambient"})
    assert known and not feat and e < 0.2


def test_bad_color_ignored():
    v, e, _, feat = track_point({"genre": "rock", "color_avg": "zzz", "color_accent": "#12"})
    assert not feat and (v, e) == genre_point("rock")[:2]


def test_label_is_majority_not_mean():
    # 6 грустных и 4 громких злых: среднее у границы, но большинство — тоска
    plays = [_play(ts(15) + i, **SAD_RAP) for i in range(6)] + [_play(ts(16) + i, **LOUD_RED) for i in range(4)]
    assert analyze(plays, now=ts(18))["label"] == "MELANCHOLY"
