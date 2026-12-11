from dataclasses import asdict, dataclass, field


@dataclass
class Track:
    id: str
    title: str
    artists: list[str]
    album_id: str | None = None
    album: str | None = None
    genre: str | None = None
    duration_ms: int = 0
    cover: str | None = None
    # признаки для настроения (из API Яндекса): громкость r128, LUFS; цвета обложки, #rrggbb
    loudness: float | None = None
    color_avg: str | None = None
    color_accent: str | None = None

    @property
    def url(self) -> str:
        if self.album_id:
            return f"https://music.yandex.ru/album/{self.album_id}/track/{self.id}"
        return f"https://music.yandex.ru/track/{self.id}"

    def to_dict(self) -> dict:
        return {**asdict(self), "url": self.url}


@dataclass
class PlayerState:
    """Что сейчас играет, как это сообщил Яндекс (measured, а не догадка)."""

    track_id: str | None = None
    album_id: str | None = None
    progress_ms: int = 0
    duration_ms: int = 0
    paused: bool = True
    active: bool = False  # есть ли активное устройство
    extra: dict = field(default_factory=dict)
