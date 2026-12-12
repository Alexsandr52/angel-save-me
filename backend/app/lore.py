"""Лор станции: короткие фразы под играющий трек, которые иногда прорываются в интерфейс сайта.

Фразы пишет YandexGPT по промпту владельца (файл lore.md, живёт только на сервере) и данным трека.
Если модели нет, она отказала или кончился дневной лимит — берутся фразы, написанные владельцем
в том же файле. Разбор файла, сборка запроса и проверка ответа — чистые функции, покрыты тестами.

Формат lore.md:
    строки с «//» — комментарии, в модель не уходят;
    всё до первого «## » — промпт: кто такая angel, что болит, о чём она молчит;
    ## logo / ## title / ## warning / ## intercept — свои фразы списком «- …».
"""

import asyncio
import json
import logging
import random
import re
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from . import mood
from .inbox import clean
from .models import Track

log = logging.getLogger(__name__)

API = "https://ai.api.cloud.yandex.net/foundationModels/v1/completion"
KINDS = ("logo", "title", "warning", "intercept")
# лимиты длины под место в интерфейсе: логотип в шапке, строка названия, плашка, строка экрана взлома
# (логотип на время фразы ужимает шрифт под ширину шапки, поэтому влезают и длинные — до 32)
LIMITS = {"logo": 32, "title": 42, "warning": 64, "intercept": 48}
PER_KIND = 3
MISS_TTL_S = 86400.0  # модель отказала или ответила мусором: сутки не пробуем этот трек снова
RETRY_S = 600.0  # сеть или HTTP-ошибка: не долбим API, пробуем не чаще раза в 10 минут
LYRICS_MAX = 800

SCHEMA = {
    "type": "object",
    "properties": {k: {"type": "array", "items": {"type": "string"}} for k in KINDS},
    "required": list(KINDS),
}

RULES = f"""Ты — голос, который иногда прорывается сквозь интерфейс музыкальной станции angel.
Станция показывает, что angel слушает прямо сейчас. Под каждый трек ты пишешь короткие фразы,
которые на пару секунд подменяют части интерфейса. Опирайся на лор angel ниже и на сам трек:
его настроение, время суток, текст песни, если он есть.

Правила:
- только русский язык;
- никаких имён, адресов, мест и других личных данных из лора — только чувства, образы, намёки;
- не цитируй текст песни дословно, отвечай на него своими словами;
- logo: до {PER_KIND} фраз, каждая не длиннее {LIMITS["logo"]} символов, в стиле логотипа
  «angel_save_me»: строчные слова через подчёркивание, например «ангел_не_спит»;
- title: до {PER_KIND} фраз до {LIMITS["title"]} символов — мысль или цитата angel про этот трек;
- warning: до {PER_KIND} фраз до {LIMITS["warning"]} символов — системное предупреждение станции
  о состоянии angel, сухо и тревожно, как сообщение терминала;
- intercept: до {PER_KIND} фраз до {LIMITS["intercept"]} символов — обрывок перехваченного сигнала;
- подчёркивания только в logo; title, warning и intercept — обычный текст со словами через пробел;
- ответ строго JSON вида {{"logo": [...], "title": [...], "warning": [...], "intercept": [...]}},
  без пояснений."""

DAYPARTS = ((5, "ночь"), (11, "утро"), (17, "день"), (23, "вечер"), (24, "ночь"))


# ---------- чистые функции ----------
def load_lore(path: str) -> tuple[str, dict[str, list[str]]]:
    """lore.md -> (промпт, свои фразы по видам). Нет файла — пустой промпт и пустые списки."""
    own: dict[str, list[str]] = {k: [] for k in KINDS}
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return "", own
    prompt_lines, kind = [], None
    for line in text.splitlines():
        if line.lstrip().startswith("//"):  # комментарии владельца в модель не уходят
            continue
        head = re.match(r"^##\s+(\w+)", line)
        if head:
            kind = head.group(1).lower()
            continue
        if kind is None:
            prompt_lines.append(line)
        elif kind in own and line.lstrip().startswith("- "):
            phrase = clean(line.lstrip()[2:])
            if phrase and len(phrase) <= LIMITS[kind]:
                own[kind].append(phrase)
    return "\n".join(prompt_lines).strip(), own


def daypart(hour: int) -> str:
    return next(name for until, name in DAYPARTS if hour < until)


def build_messages(track: Track, ctx: dict, prompt: str) -> list[dict]:
    """Сообщения для модели: правила + лор владельца в system, данные трека в user."""
    system = RULES + ("\n\nЛор angel:\n" + prompt if prompt else "")
    facts = [
        f"Трек: {track.title}",
        f"Исполнитель: {', '.join(track.artists)}",
        f"Жанр: {track.genre or 'неизвестен'}",
        f"Настроение трека: {ctx.get('mood', 'неизвестно')}",
        f"Время суток у angel: {ctx.get('daypart', 'неизвестно')}",
    ]
    if ctx.get("liked"):
        facts.append("Этот трек у angel в любимых.")
    if ctx.get("lyrics"):
        facts.append("Текст песни (не цитировать):\n" + ctx["lyrics"][:LYRICS_MAX])
    return [{"role": "system", "text": system}, {"role": "user", "text": "\n".join(facts)}]


def validate(raw: str) -> dict[str, list[str]] | None:
    """Ответ модели -> фразы по видам. Длинные и пустые отбрасываются; ничего не осталось — None."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw or "").strip())
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    out: dict[str, list[str]] = {}
    for kind in KINDS:
        items = data.get(kind)
        seen: list[str] = []
        for item in items if isinstance(items, list) else []:
            phrase = clean(str(item)).strip(" \"'«»")
            if kind != "logo":  # модель тянет стиль логотипа в остальные фразы
                phrase = " ".join(phrase.replace("_", " ").split())
            if 2 <= len(phrase) <= LIMITS[kind] and phrase not in seen:
                seen.append(phrase)
        out[kind] = seen[:PER_KIND]
    return out if any(out.values()) else None


MOOD_RU = {"RAGE": "злость, напор", "MELANCHOLY": "тоска, ночь", "EUPHORIA": "кайф, движ",
           "CHILL": "спокойствие", "FOCUS": "ровный фон", "NO_SIGNAL": "неясно"}


def mood_label(track: Track) -> str:
    """Настроение трека по жанру, громкости и цветам обложки (та же модель, что у вкладки mood)."""
    v, e, _, _ = mood.track_point({"genre": track.genre, "loudness": track.loudness,
                                   "color_avg": track.color_avg, "color_accent": track.color_accent})
    return MOOD_RU[mood.label_for(v, e)]


# ---------- генерация ----------
Fetch = Callable[[dict], Awaitable[dict]]


class Lore:
    def __init__(
        self,
        store,
        path: str,
        key: str = "",
        folder: str = "",
        model: str = "yandexgpt-5.1",
        max_per_day: int = 150,
        lyrics: Callable[[str], Awaitable[str | None]] | None = None,
        is_liked: Callable[[str], Awaitable[bool]] | None = None,
        fetch: Fetch | None = None,
        clock: Callable[[], float] = time.time,
    ):
        self._store = store
        self._path = path
        self._key = key
        self._folder = folder
        self._model = model
        self._max_per_day = max_per_day
        self._lyrics = lyrics
        self._is_liked = is_liked
        self._fetch = fetch or self._http_post
        self._clock = clock
        self._inflight: dict[str, asyncio.Future] = {}
        self._failed_at: dict[str, float] = {}
        self._session = None

    @property
    def enabled(self) -> bool:
        return bool(self._key and self._folder)

    async def lines(self, track: Track) -> dict[str, list[str]]:
        """Фразы для сайта: от модели под этот трек + по 1–2 своих строки каждого вида."""
        generated = await self.generated(track) if self.enabled else None
        _, own = load_lore(self._path)
        out = {}
        for kind in KINDS:
            mine = random.sample(own[kind], min(len(own[kind]), random.randint(1, 2))) if own[kind] else []
            out[kind] = (generated or {}).get(kind, []) + [p for p in mine if p not in (generated or {}).get(kind, [])]
        return out

    async def generated(self, track: Track) -> dict[str, list[str]] | None:
        row = self._store.get_lore(track.id)
        if row is not None:
            if row["data"]:
                return json.loads(row["data"])
            if self._clock() - row["created_at"] < MISS_TTL_S:
                return None
        if self._clock() - self._failed_at.get(track.id, 0) < RETRY_S:
            return None
        fut = self._inflight.get(track.id)
        if fut is None:  # одновременные запросы одного трека делят одну генерацию
            fut = asyncio.ensure_future(self._generate(track))
            self._inflight[track.id] = fut
            fut.add_done_callback(lambda _: self._inflight.pop(track.id, None))
        return await asyncio.shield(fut)

    async def context(self, track: Track) -> dict:
        ctx = {"mood": mood_label(track), "daypart": daypart(time.localtime(self._clock()).tm_hour)}
        if self._is_liked:
            try:
                ctx["liked"] = await self._is_liked(track.id)
            except Exception:
                pass
        if self._lyrics:
            try:
                ctx["lyrics"] = await self._lyrics(track.id)
            except Exception:  # у трека нет текста или API не ответил: пишем без него
                pass
        return ctx

    def request(self, track: Track, ctx: dict, prompt: str) -> dict:
        return {
            "modelUri": f"gpt://{self._folder}/{self._model}",
            "completionOptions": {"stream": False, "temperature": 0.8, "maxTokens": "600"},
            "messages": build_messages(track, ctx, prompt),
            "jsonSchema": {"schema": SCHEMA},
        }

    async def ask(self, track: Track) -> tuple[dict[str, list[str]] | None, str]:
        """Один запрос к модели без кэша: (фразы, статус ответа). Для генерации и для `try`."""
        prompt, _ = load_lore(self._path)
        data = await self._fetch(self.request(track, await self.context(track), prompt))
        result = data.get("result", data)
        alt = (result.get("alternatives") or [{}])[0]
        status = alt.get("status", "")
        if status not in ("ALTERNATIVE_STATUS_FINAL", "ALTERNATIVE_STATUS_TRUNCATED_FINAL"):
            return None, status or "no alternatives"
        return validate((alt.get("message") or {}).get("text", "")), status

    async def _generate(self, track: Track) -> dict[str, list[str]] | None:
        day_start = time.mktime(time.localtime(self._clock())[:3] + (0, 0, 0, 0, 0, -1))
        if self._store.lore_since(day_start) >= self._max_per_day:
            return None
        try:
            lines, status = await self.ask(track)
        except Exception as e:  # сеть, HTTP, ответ не JSON: не запоминаем, попробуем позже
            self._failed_at[track.id] = self._clock()
            log.warning("lore generation failed: %s: %s", type(e).__name__, e)
            return None
        if lines is None:
            log.info("lore: model gave nothing for %s (%s)", track.id, status)
        self._store.put_lore(track.id, json.dumps(lines, ensure_ascii=False) if lines else "", self._model, self._clock())
        return lines

    async def _http_post(self, body: dict) -> dict:
        import aiohttp  # ленивый импорт: чистые функции тестируются без зависимостей

        if self._session is None:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40))
        async with self._session.post(API, json=body, headers={"Authorization": f"Api-Key {self._key}"}) as r:
            data = await r.json(content_type=None)
            if r.status != 200:
                msg = str(((data or {}).get("error") or {}).get("message", "") or data)[:200]
                raise RuntimeError(f"HTTP {r.status} {msg}")
            return data

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None


# ---------- утилита для владельца: python -m app.lore ----------
USAGE = """python -m app.lore list [N]        последние N треков и их фразы (что ушло на сайт)
python -m app.lore forget <id>|--all  забыть фразы: сгенерируются заново
python -m app.lore try [track_id]     сгенерировать для трека (по умолчанию текущий) и показать, не сохраняя"""


def _print_lines(lines: dict | None) -> None:
    if not lines:
        print("  (пусто)")
        return
    for kind in KINDS:
        for p in lines.get(kind, []):
            print(f"  {kind:<9} {p}")


async def _try(track_id: str | None) -> None:
    import urllib.request

    from .config import settings
    from .store import Store
    from .yandex import Yandex

    if not track_id:
        with urllib.request.urlopen("http://127.0.0.1:8000/api/now", timeout=5) as r:
            track_id = (json.load(r).get("track") or {}).get("id")
        if not track_id:
            print("сейчас ничего не играет: укажи track_id")
            return
    y = Yandex(settings.yandex_token)
    await y.init()
    track = await y.track(track_id)
    if track is None:
        print("трек не найден")
        return
    lore = Lore(Store(settings.db_path), settings.lore_path, settings.yandex_gpt_key, settings.yandex_gpt_folder,
                settings.yandex_gpt_model, lyrics=y.lyrics, is_liked=y.is_liked)
    if not lore.enabled:
        print("YANDEX_GPT_KEY / YANDEX_GPT_FOLDER не заданы")
        return
    try:
        print(f"{', '.join(track.artists)} — {track.title}")
        lines, status = await lore.ask(track)
        print(f"статус: {status}")
        _print_lines(lines)
    finally:
        await lore.close()


def main(argv: list[str]) -> None:
    from .config import settings
    from .store import Store

    store = Store(settings.db_path)
    cmd = argv[0] if argv else ""
    if cmd == "list":
        for r in store.recent_lore(int(argv[1]) if len(argv) > 1 else 10):
            print(f"[{time.strftime('%d.%m %H:%M', time.localtime(r['created_at']))}] {r['track_id']} ({r['model']})")
            _print_lines(json.loads(r["data"]) if r["data"] else None)
    elif cmd == "forget" and len(argv) > 1:
        store.forget_lore(None if argv[1] == "--all" else argv[1])
        print("забыто")
    elif cmd == "try":
        asyncio.run(_try(argv[1] if len(argv) > 1 else None))
    else:
        print(USAGE)


if __name__ == "__main__":
    main(sys.argv[1:])
