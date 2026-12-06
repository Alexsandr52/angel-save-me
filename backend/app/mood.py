"""Эвристика настроения по метаданным: жанр -> (valence, energy) + время суток, скипы, лайки.

valence: 0 = мрачно, 1 = светло. energy: 0 = тихо, 1 = напор.
Это оценка по жанрам, а не анализ аудио — так и подписано на сайте.
"""

import time
from collections import Counter
from datetime import datetime

# Жанровые id Яндекс Музыки (и частые подстроки). Порядок важен: первое совпадение.
GENRE_MAP: list[tuple[str, tuple[float, float]]] = [
    ("phonk", (0.25, 0.85)),
    ("numetal", (0.2, 0.9)),
    ("metal", (0.2, 0.9)),
    ("hardrock", (0.35, 0.85)),
    ("punk", (0.4, 0.9)),
    ("industrial", (0.15, 0.85)),
    ("emo", (0.2, 0.6)),
    ("dnb", (0.5, 0.9)),
    ("dubstep", (0.35, 0.9)),
    ("techno", (0.4, 0.8)),
    ("house", (0.7, 0.75)),
    ("dance", (0.8, 0.8)),
    ("rusrap", (0.4, 0.7)),
    ("foreignrap", (0.45, 0.7)),
    ("rap", (0.45, 0.7)),
    ("hiphop", (0.45, 0.65)),
    ("electronics", (0.5, 0.6)),
    ("postrock", (0.35, 0.4)),
    ("rusrock", (0.4, 0.65)),
    ("rock", (0.45, 0.7)),
    ("alternative", (0.35, 0.55)),
    ("indie", (0.45, 0.45)),
    ("ruspop", (0.7, 0.6)),
    ("kpop", (0.8, 0.75)),
    ("pop", (0.75, 0.6)),
    ("rnb", (0.6, 0.45)),
    ("soul", (0.6, 0.4)),
    ("reggae", (0.75, 0.45)),
    ("jazz", (0.6, 0.35)),
    ("blues", (0.35, 0.35)),
    ("lofi", (0.5, 0.2)),
    ("lounge", (0.6, 0.25)),
    ("ambient", (0.45, 0.1)),
    ("newage", (0.6, 0.1)),
    ("classical", (0.5, 0.3)),
    ("soundtrack", (0.45, 0.45)),
    ("folk", (0.55, 0.35)),
    ("shanson", (0.4, 0.4)),
    ("estrada", (0.7, 0.5)),
]
DEFAULT = (0.5, 0.5)

LABELS = {
    "RAGE": "злость, напор",
    "MELANCHOLY": "тоска, ночь",
    "EUPHORIA": "кайф, движ",
    "CHILL": "спокойствие",
    "FOCUS": "ровный фон, работа",
    "NO_SIGNAL": "мало данных",
}


def genre_point(genre: str | None) -> tuple[float, float, bool]:
    """(valence, energy, known)."""
    if genre:
        g = genre.lower().replace("-", "").replace("_", "")
        for key, point in GENRE_MAP:
            if key in g:
                return (*point, True)
    return (*DEFAULT, False)


def label_for(valence: float, energy: float) -> str:
    if abs(valence - 0.5) < 0.1 and abs(energy - 0.5) < 0.12:
        return "FOCUS"
    if valence < 0.5:
        return "RAGE" if energy >= 0.55 else "MELANCHOLY"
    return "EUPHORIA" if energy >= 0.55 else "CHILL"


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def analyze(plays: list[dict], now: float | None = None) -> dict:
    """plays — строки из Store.since(). Возвращает точку настроения, метку и причины."""
    now = now or time.time()
    if not plays:
        return {
            "label": "NO_SIGNAL",
            "label_ru": LABELS["NO_SIGNAL"],
            "valence": 0.5,
            "energy": 0.5,
            "plays": 0,
            "genres": [],
            "hourly_energy": [None] * 24,
            "skip_rate": 0.0,
            "night_share": 0.0,
            "reasons": ["нет прослушиваний за период"],
        }

    wsum = v_acc = e_acc = 0.0
    genres: Counter[str] = Counter()
    hour_e: list[list[float]] = [[] for _ in range(24)]
    unknown = night = skipped = judged = 0

    for p in plays:
        v, e, known = genre_point(p.get("genre"))
        unknown += not known
        hour = datetime.fromtimestamp(p["started_at"]).hour
        is_night = hour < 5
        night += is_night
        if is_night:
            v -= 0.1  # ночные треки окрашиваем в меланхолию
        w = 1.0
        if p.get("skipped") is not None:
            judged += 1
            if p["skipped"]:
                skipped += 1
                w = 0.3  # скип — слабый сигнал
        if p.get("liked"):
            w *= 1.5
        wsum += w
        v_acc += w * v
        e_acc += w * e
        genres[p.get("genre") or "unknown"] += 1
        hour_e[hour].append(e)

    valence = v_acc / wsum
    energy = e_acc / wsum
    skip_rate = skipped / judged if judged else 0.0
    if skip_rate > 0.4:
        energy += 0.05  # много скипов — беспокойство
    valence, energy = _clamp(valence), _clamp(energy)
    label = label_for(valence, energy)

    n = len(plays)
    top = genres.most_common(5)
    reasons = [f"проанализировано треков: {n}"]
    if top:
        reasons.append("доминирует жанр: " + top[0][0] + f" ({top[0][1] * 100 // n}%)")
    if night:
        reasons.append(f"ночные прослушивания 00–05: {night * 100 // n}%")
    if judged:
        reasons.append(f"скипы: {round(skip_rate * 100)}%" + (" — неспокойно" if skip_rate > 0.4 else ""))
    if unknown:
        reasons.append(f"без жанра: {unknown} — взяты нейтральные значения")
    reasons.append(f"valence={valence:.2f} energy={energy:.2f} -> {label}")

    return {
        "label": label,
        "label_ru": LABELS[label],
        "valence": round(valence, 3),
        "energy": round(energy, 3),
        "plays": n,
        "genres": [{"genre": g, "count": c} for g, c in top],
        "hourly_energy": [round(sum(h) / len(h), 3) if h else None for h in hour_e],
        "skip_rate": round(skip_rate, 3),
        "night_share": round(night / n, 3),
        "reasons": reasons,
    }
