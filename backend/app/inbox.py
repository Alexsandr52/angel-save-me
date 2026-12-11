"""Анонимные сообщения из терминала сайта (команда `msg`).

Хранится только текст и дата (без времени). Кто написал — не записывается нигде:
ни IP, ни браузер, а строка запроса вырезается из access-лога (см. main.DropMessageAccess).

Чтение на сервере:
    docker compose exec backend python -m app.inbox          # показать все
    docker compose exec backend python -m app.inbox --clear  # показать и удалить показанные
"""

import sys
import time
import unicodedata
from collections import defaultdict, deque

MAX_LEN = 500


def clean(text: str) -> str:
    """Убирает управляющие и невидимые символы (ANSI-escape, bidi-override и т. п.), схлопывает пробелы.

    Важно для чтения в терминале: чужой текст не должен управлять терминалом владельца.
    """
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if ch in "\t\n\r" or ch.isspace():
            out.append(" ")
        elif cat[0] == "C":  # Cc управляющие, Cf форматирующие (bidi), Co/Cs/Cn
            continue
        else:
            out.append(ch)
    return " ".join("".join(out).split())


class RateLimit:
    """Не больше `limit` сообщений с ключа за `window` секунд. Только в памяти, на диск не пишется."""

    def __init__(self, limit: int, window: float, clock=time.monotonic):
        self.limit, self.window, self._clock = limit, window, clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._next_sweep = 0.0

    MAX_KEYS = 10_000

    def allow(self, key: str) -> bool:
        now = self._clock()
        q = self._hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        # не копим ключи бесконечно: раз в окно выкидываем те, у кого последнее сообщение старше окна
        # (их очередь сама не пустеет: чистится только при новом запросе с того же ключа)
        if len(self._hits) > self.MAX_KEYS and now >= self._next_sweep:
            self._next_sweep = now + self.window
            for k in [k for k, v in self._hits.items() if not v or now - v[-1] > self.window]:
                del self._hits[k]
        return True


def main(argv: list[str]) -> None:
    from .config import settings
    from .store import Store

    store = Store(settings.db_path)
    rows = store.messages()
    if not rows:
        print("входящих нет")
        return
    for r in rows:
        print(f"[{r['day']}] {clean(r['text'])}")  # clean ещё раз: вдруг база правилась руками
    print(f"— всего: {len(rows)}")
    if "--clear" in argv:
        store.delete_messages(max(r["id"] for r in rows))
        print("удалены")


if __name__ == "__main__":
    main(sys.argv[1:])
