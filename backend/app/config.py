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
    # опрос очереди, если Ynison недоступен
    poll_interval_s: float = 15.0
    # трек считается пропущенным, если прослушан меньше этой доли
    skip_ratio: float = 0.3


settings = Settings()
