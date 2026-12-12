import asyncio
import json

from app.lore import KINDS, LIMITS, Lore, build_messages, daypart, load_lore, validate
from app.models import Track
from app.store import Store

TRACK = Track("1", "Твое тело", ["somewhaat"], "2", None, "rusrap", 200_000)
LORE_MD = """// комментарий не уходит в модель
angel не спит.
Говорит сухо.

## logo
- ангел_не_спит
- это_слишком_длинный_логотип_точно
## title
- это не песня
## warning
- перегрев чувств
## intercept
- если слышишь — я здесь
## other
- не наш вид
"""


def write_lore(tmp_path):
    p = tmp_path / "lore.md"
    p.write_text(LORE_MD, encoding="utf-8")
    return str(p)


def test_load_lore(tmp_path):
    prompt, own = load_lore(write_lore(tmp_path))
    assert prompt == "angel не спит.\nГоворит сухо."
    assert own["logo"] == ["ангел_не_спит"]  # длиннее лимита — отброшено
    assert own["title"] == ["это не песня"] and own["intercept"] == ["если слышишь — я здесь"]
    assert set(own) == set(KINDS)


def test_load_lore_missing_file(tmp_path):
    assert load_lore(str(tmp_path / "nope.md")) == ("", {k: [] for k in KINDS})


def test_build_messages():
    ctx = {"mood": "тоска, ночь", "daypart": "ночь", "liked": True, "lyrics": "строка " * 300}
    system, user = build_messages(TRACK, ctx, "лор angel")
    assert system["role"] == "system" and "лор angel" in system["text"] and "JSON" in system["text"]
    assert "Твое тело" in user["text"] and "somewhaat" in user["text"] and "тоска" in user["text"]
    assert "в любимых" in user["text"] and len(user["text"]) < 1200  # текст песни обрезан
    _, user2 = build_messages(TRACK, {"mood": "x", "daypart": "день"}, "")
    assert "Текст песни" not in user2["text"]


def test_daypart():
    assert [daypart(h) for h in (0, 4, 5, 12, 18, 23)] == ["ночь", "ночь", "утро", "день", "вечер", "ночь"]


def test_validate():
    raw = json.dumps({"logo": ["ангел_тут", "x" * 40, "ангел_тут"], "title": ["мысль", 5],
                      "warning": "не список", "intercept": ["‮обрывок\x07"]}, ensure_ascii=False)
    out = validate(f"```json\n{raw}\n```")
    assert out["logo"] == ["ангел_тут"]  # длинное и дубль отброшены
    assert out["title"] == ["мысль"]  # 5 -> "5": короче 2 символов
    assert out["warning"] == []
    assert out["intercept"] == ["обрывок"]  # управляющие символы вычищены
    assert all(len(p) <= LIMITS[k] for k in KINDS for p in out[k])


def test_validate_rejects_garbage():
    assert validate("Я не могу обсуждать эту тему") is None
    assert validate("[1, 2]") is None
    assert validate(json.dumps({k: [] for k in KINDS})) is None


def answer(lines=None, status="ALTERNATIVE_STATUS_FINAL"):
    text = json.dumps(lines or {"logo": ["ангел_тут"], "title": ["мысль про трек"], "warning": [], "intercept": []},
                      ensure_ascii=False)
    return {"result": {"alternatives": [{"message": {"role": "assistant", "text": text}, "status": status}]}}


class FakeApi:
    def __init__(self, reply=None, error=None):
        self.bodies = []
        self.reply = reply or answer()
        self.error = error

    async def __call__(self, body):
        self.bodies.append(body)
        await asyncio.sleep(0)
        if self.error:
            raise self.error
        return self.reply


def make(tmp_path, api, **kw):
    return Lore(Store(":memory:"), write_lore(tmp_path), "key", "folder", fetch=api, **kw)


def test_lines_mix_model_and_own(tmp_path):
    api = FakeApi()
    lore = make(tmp_path, api)

    async def run():
        a, b = await asyncio.gather(lore.lines(TRACK), lore.lines(TRACK))
        return a, b, await lore.lines(TRACK)

    a, b, c = asyncio.run(run())
    assert len(api.bodies) == 1  # одна генерация на все запросы, дальше из базы
    for out in (a, b, c):
        assert out["logo"] == ["ангел_тут", "ангел_не_спит"]
        assert out["title"] == ["мысль про трек", "это не песня"]
        assert out["warning"] == ["перегрев чувств"]  # модель не дала — только свои
    body = api.bodies[0]
    assert body["modelUri"] == "gpt://folder/yandexgpt-5.1" and "jsonSchema" in body
    assert "angel не спит" in body["messages"][0]["text"]


def test_content_filter_cached_for_a_day(tmp_path):
    now = [1_800_000_000.0]
    api = FakeApi(reply=answer(status="ALTERNATIVE_STATUS_CONTENT_FILTER"))
    lore = make(tmp_path, api, clock=lambda: now[0])
    out = asyncio.run(lore.lines(TRACK))
    assert out["title"] == ["это не песня"]  # отказ модели — свои строки
    asyncio.run(lore.lines(TRACK))
    assert len(api.bodies) == 1
    now[0] += 86401
    api.reply = answer()
    assert asyncio.run(lore.lines(TRACK))["title"][0] == "мысль про трек"


def test_network_error_not_cached_but_throttled(tmp_path):
    now = [1_800_000_000.0]
    api = FakeApi(error=OSError("down"))
    lore = make(tmp_path, api, clock=lambda: now[0])
    asyncio.run(lore.lines(TRACK))
    asyncio.run(lore.lines(TRACK))
    assert len(api.bodies) == 1  # сразу не повторяем
    now[0] += 601
    api.error = None
    assert asyncio.run(lore.lines(TRACK))["logo"][0] == "ангел_тут"


def test_daily_limit(tmp_path):
    api = FakeApi()
    lore = make(tmp_path, api, max_per_day=1)
    asyncio.run(lore.lines(TRACK))
    asyncio.run(lore.lines(Track("2", "Другой", ["x"])))
    assert len(api.bodies) == 1


def test_disabled_without_key_uses_own_lines(tmp_path):
    api = FakeApi()
    lore = Lore(Store(":memory:"), write_lore(tmp_path), fetch=api)
    out = asyncio.run(lore.lines(TRACK))
    assert not api.bodies and out["logo"] == ["ангел_не_спит"]


def test_underscores_only_in_logo():
    raw = json.dumps({"logo": ["ангел_не_спит"], "title": ["музыка_уносит_в_мир_покоя"],
                      "warning": ["риск__тоски_снижен"], "intercept": []})
    out = validate(raw)
    assert out["logo"] == ["ангел_не_спит"]
    assert out["title"] == ["музыка уносит в мир покоя"] and out["warning"] == ["риск тоски снижен"]


def test_long_logo_phrase_fits_limit():
    assert len("сигнал_бедствия_принят_вчера") <= LIMITS["logo"]  # 28 символов, как у владельца
