import asyncio
import json
from pathlib import Path

from app.models import Track
from app.youtube import QuotaExceeded, YouTube, next_quota_reset, parse_iso_duration, pick, rank

FIX = Path(__file__).parent / "fixtures"
TRACK = Track("1", "Твое тело", ["somewhaat"], "2", None, "rusrap", 200_000)


def items():
    return json.loads((FIX / "youtube_videos.json").read_text())["items"]


def test_parse_iso_duration():
    assert parse_iso_duration("PT3M25S") == 205_000
    assert parse_iso_duration("PT1H2S") == 3_602_000
    assert parse_iso_duration("P1DT1M") == 86_460_000
    assert parse_iso_duration("PT45S") == 45_000
    assert parse_iso_duration("bad") == 0 and parse_iso_duration(None) == 0


def test_pick_prefers_topic_and_skips_unplayable():
    # клип длиннее на 25 с; remix ближе по длительности, но чужая версия;
    # неembeddable и 18+ встроенный плеер не сыграет
    assert pick(TRACK, items()) == {"video_id": "topic", "duration_ms": 202_000}


def test_pick_allows_version_named_in_track_title():
    remix = Track("1", "Твое тело (Remix)", ["somewhaat"], None, None, None, 201_000)
    only = [i for i in items() if i["id"] in ("remix", "clip")]
    assert pick(remix, only)["video_id"] == "remix"


def test_pick_nothing_suitable():
    assert pick(TRACK, [i for i in items() if i["id"] in ("clip", "noembed", "age")]) is None
    assert pick(TRACK, []) is None


def _upload(vid, dur, channel="somewhaat"):
    return {"id": vid, "snippet": {"title": "somewhaat - Твое тело", "channelTitle": channel},
            "contentDetails": {"duration": dur}, "status": {"embeddable": True}}


def test_pick_non_topic_only_with_close_duration():
    assert pick(TRACK, [_upload("c", "PT3M24S")])["video_id"] == "c"  # 4 с — годится
    assert pick(TRACK, [_upload("c", "PT3M27S")]) is None  # 7 с — клип со вставкой, мимо синхрона
    # Topic с расхождением 6 с лучше точной загрузки
    assert pick(TRACK, [_upload("c", "PT3M20S"), _upload("t", "PT3M26S", "somewhaat - Topic")])["video_id"] == "t"


def test_live_word_does_not_match_inside_other_words():
    t = Track("1", "Alive", ["x"], None, None, None, 200_000)
    vids = [{"id": "a", "snippet": {"title": "Alive", "channelTitle": "x - Topic"},
             "contentDetails": {"duration": "PT3M20S"}, "status": {"embeddable": True}}]
    assert pick(t, vids)["video_id"] == "a"


def test_rank_gives_alternates_and_keeps_foreign_versions_out():
    vids = [_upload("t", "PT3M21S", "somewhaat - Topic"), _upload("c", "PT3M22S"),
            _upload("t2", "PT3M30S", "somewhaat - Topic")]
    assert [v["video_id"] for v in rank(TRACK, vids)] == ["t", "t2", "c"]
    # точный remix с Topic не обходит чистую загрузку с расхождением 4 с: это другая версия песни
    remix = {**_upload("r", "PT3M20S", "somewhaat - Topic"), "snippet": {"title": "Твое тело (remix)", "channelTitle": "somewhaat - Topic"}}
    assert [v["video_id"] for v in rank(TRACK, [remix, _upload("c", "PT3M24S")])] == ["c"]
    # чужая версия — только если ничего другого нет, и одна
    assert [v["video_id"] for v in rank(TRACK, [remix, {**remix, "id": "r2"}])] == ["r"]


class FakeApi:
    def __init__(self, videos=None, error=None):
        self.calls = []
        self.videos = items() if videos is None else videos
        self.error = error

    async def __call__(self, path, params):
        self.calls.append(path)
        await asyncio.sleep(0)
        if self.error:
            raise self.error
        if path == "search":
            return {"items": [{"id": {"videoId": v["id"]}} for v in self.videos]}
        return {"items": self.videos}


def test_find_caches_and_shares_inflight():
    api = FakeApi()
    yt = YouTube("k", fetch=api)

    async def run():
        a, b = await asyncio.gather(yt.find(TRACK), yt.find(TRACK))
        c = await yt.find(TRACK)
        return a, b, c

    a, b, c = asyncio.run(run())
    assert a == b == c == ({"video_id": "topic", "duration_ms": 202_000}, None)
    assert api.calls == ["search", "videos"]  # один поиск на три запроса


def test_find_all_returns_best_with_alternates():
    vids = [_upload(f"t{i}", f"PT3M{20 + i}S", "somewhaat - Topic") for i in range(5)]
    yt = YouTube("k", fetch=FakeApi(videos=vids))
    found, reason = asyncio.run(yt.find_all(TRACK))
    assert reason is None and [v["video_id"] for v in found] == ["t0", "t1", "t2"]  # лучший + 2 запасных
    assert asyncio.run(yt.find(TRACK)) == ({"video_id": "t0", "duration_ms": 200_000}, None)


def test_find_remembers_miss_for_a_while():
    now = [1000.0]
    api = FakeApi(videos=[])
    yt = YouTube("k", fetch=api, clock=lambda: now[0], miss_ttl_s=3600)
    assert asyncio.run(yt.find(TRACK)) == (None, "not_found")
    assert asyncio.run(yt.find(TRACK)) == (None, "not_found")
    assert api.calls == ["search"]  # пустой поиск: videos не запрашиваем, повтор из памяти
    now[0] += 3601
    asyncio.run(yt.find(TRACK))
    assert api.calls == ["search", "search"]


def test_find_quota_pauses_until_reset():
    now = [1_800_000_000.0]
    api = FakeApi(error=QuotaExceeded())
    yt = YouTube("k", fetch=api, clock=lambda: now[0])
    assert asyncio.run(yt.find(TRACK)) == (None, "quota")
    assert asyncio.run(yt.find(Track("other", "x", ["y"]))) == (None, "quota")
    assert api.calls == ["search"]
    now[0] = next_quota_reset(1_800_000_000.0) + 1
    api.error = None
    assert asyncio.run(yt.find(TRACK))[0]["video_id"] == "topic"


def test_find_network_error_is_not_cached():
    api = FakeApi(error=OSError("down"))
    yt = YouTube("k", fetch=api)
    assert asyncio.run(yt.find(TRACK)) == (None, "error")
    api.error = None
    assert asyncio.run(yt.find(TRACK))[0]["video_id"] == "topic"


def test_quota_reset_is_next_pacific_midnight():
    t = 1_800_000_000.0
    r = next_quota_reset(t)
    assert t < r <= t + 86400
    assert next_quota_reset(r + 1) - r in (82800, 86400, 90000)  # сутки (±час на переходе времени)
