# angel save me

Терминал в стиле Watch Dogs поверх моей Яндекс Музыки: что играет сейчас, синхрон для гостей,
анализ настроения по жанрам, история прослушиваний, плейлист.

- `backend/`: FastAPI. Источники: Ynison (WebSocket Яндекса, только чтение, «теневое» устройство),
  запасной вариант — опрос очереди. История пишется в SQLite, настроение считается эвристикой (`app/mood.py`).
- `frontend/public/`: статика без сборки (HTML + CSS + JS-модуль), её раздаёт Caddy.

## Токен Яндекс Музыки
Нужен OAuth-токен аккаунта. Способы получения описаны в документации библиотеки
[yandex-music](https://yandex-music.readthedocs.io/en/main/token.html). Токен хранится только в `.env` на сервере
и наружу не отдаётся.

## Запуск
```bash
cp .env.example .env        # вписать YANDEX_TOKEN, PLAYLIST_OWNER, PLAYLIST_KIND, PUBLIC_DOMAIN
docker compose up -d --build
```
Без токена, для вёрстки: `DEMO=1` в `.env` (треки фейковые, помечены как demo).

Локально без Docker:
```bash
cd backend && python -m venv .venv && .venv/bin/pip install -e '.[dev]'
DEMO=1 DB_PATH=./angel.db .venv/bin/uvicorn app.main:app --reload
# фронт: любой статический сервер из frontend/public с прокси /api -> :8000 (или через Caddy)
```

### Обновление со старой версии
Бэкенд теперь работает не от root (uid 10001). Права на старый том с базой entrypoint исправляет сам при старте.

### Отладка
`YNISON_DUMP=путь` пишет последнее сырое сообщение Ynison в файл. В нём данные аккаунта и устройств: в проде оставлять пустым.
`index.html` обрабатывается шаблонами Caddy (`{{env "PUBLIC_DOMAIN"}}` в og:image). При локальном запуске через
`STATIC_DIR` шаблон не раскрывается: на вёрстку это не влияет, ломается только превью ссылки.

## Тесты
```bash
cd backend && .venv/bin/pytest
```

## API
`/api/now`, `/api/stream` (SSE: track/status/progress), `/api/history`, `/api/mood?range=24h|7d|30d`,
`/api/playlist`, `/api/wave`, `/api/health`.

Запись только одна: `POST /api/msg`, анонимное сообщение (команда `msg` в терминале). Хранятся текст и дата,
без IP; лимиты `MSG_PER_IP`/`MSG_WINDOW_S`/`MSG_PER_DAY`/`MSG_STORE_MAX`. Прочитать на сервере:
`docker compose exec backend python -m app.inbox` (`--clear` удаляет прочитанное).

## Публичный доступ (ссылка в био Telegram)
- Страница открывается во встроенном браузере Telegram; при возврате из фона поток SSE переподключается сам.
- Превью ссылки в чатах: `og:*` в `index.html`, картинка `frontend/public/og.png`.
- Лимиты SSE: `SSE_MAX_TOTAL` (по умолчанию 300) и `SSE_MAX_PER_IP` (4). Время в журнале округляется до
  `HISTORY_TIME_STEP_S` (900 с); «сейчас играет» показывается в реальном времени.
- Ссылки на music.yandex.ru из браузера Telegram на iOS могут открыться внутри него, а не в приложении Яндекса.
- Отчёт аудита: `docs/security-audit.md`.

## Ограничения
- API Яндекс Музыки неофициальное; протокол Ynison может поменяться. Фикстуры в `backend/tests/fixtures`
  собраны по открытым реализациям, а не записаны с живого сервера: после первого запуска стоит заменить их реальными сообщениями.
- «Синхрон» не передаёт звук: гость получает ссылки на каждый новый трек и слушает у себя.
- Настроение считается по жанрам, времени суток, скипам и лайкам, а не по аудио.
