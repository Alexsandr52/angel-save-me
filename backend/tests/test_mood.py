from datetime import datetime

from app.mood import analyze, genre_point, label_for


def ts(hour):
    return datetime(2026, 12, 1, hour, 0).timestamp()


def play(genre, hour=15, skipped=0, liked=0):
    return {"genre": genre, "started_at": ts(hour), "skipped": skipped, "liked": liked}


def test_genre_matching_order():
    assert genre_point("postrock")[:2] == (0.35, 0.4)
    assert genre_point("kpop")[:2] == (0.8, 0.75)
    assert genre_point("foreignrap")[:2] == (0.45, 0.7)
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
