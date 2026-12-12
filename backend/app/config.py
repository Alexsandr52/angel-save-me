from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    yandex_token: str = ""
    playlist_owner: str = ""
    playlist_kind: int = 3
    wave_url: str = ""  # совместная «Моя волна» (music.yandex.ru/multivibe/…)
    playlist_url: str = ""  # ссылка для кнопки (например, share-ссылка lk.…)
    hide_when_private: bool = True
    demo: bool = False
    db_path: str = "angel.db"
    static_dir: str = ""
    ynison_dump: str = ""
    # радио на сайте: поиск текущего трека на YouTube (звук играет встроенный плеер YouTube)
    youtube_api_key: str = ""
    youtube_proxy: str = ""  # http://user:pass@host:port, если googleapis недоступен с сервера
    # лор: фразы под трек от YandexGPT (Yandex Cloud AI Studio) + свои строки из lore.md
    yandex_gpt_key: str = ""
    yandex_gpt_folder: str = ""
    yandex_gpt_model: str = "yandexgpt-5.1"
    lore_path: str = "/srv/lore/lore.md"
    lore_max_per_day: int = 150
    # опрос очереди, если Ynison недоступен
    poll_interval_s: float = 15.0
    # трек считается пропущенным, если прослушан меньше этой доли
    skip_ratio: float = 0.3
    # защита публичного SSE: всего потоков и потоков с одного IP
    sse_max_total: int = 300
    sse_max_per_ip: int = 10  # мобильный NAT: много людей за одним адресом
    # время в публичном журнале округляется вниз до этого шага (приватность)
    history_time_step_s: int = 900
    # анонимные сообщения (команда msg): лимиты против спама
    msg_per_ip: int = 3
    msg_window_s: int = 600
    msg_per_day: int = 200
    msg_store_max: int = 5000


settings = Settings()
