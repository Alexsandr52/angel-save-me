"""Эвристика настроения по метаданным трека + время суток, скипы, лайки.

valence: 0 = мрачно, 1 = светло. energy: 0 = тихо, 1 = напор.
Сигналы трека: жанр альбома (грубо: «rusrap» бывает и грустным, и злым), громкость r128
и цвета обложки от Яндекса. Это не анализ звука — так и подписано на сайте.
"""

import colorsys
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
    # рэп по жанру не делится на грустный и злой: энергию задаёт громкость и обложка
    ("rusrap", (0.42, 0.55)),
    ("foreignrap", (0.45, 0.55)),
    ("rap", (0.45, 0.55)),
    ("hiphop", (0.45, 0.55)),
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
    "RAGE": "anger, drive",
    "MELANCHOLY": "longing, night",
    "EUPHORIA": "bliss, rush",
    "CHILL": "calm",
    "FOCUS": "steady background, work",
    "NO_SIGNAL": "not enough data",
}


def genre_point(genre: str | None) -> tuple[float, float, bool]:
    """(valence, energy, known)."""
    if genre:
        g = genre.lower().replace("-", "").replace("_", "")
        for key, point in GENRE_MAP:
            if key in g:
                return (*point, True)
    return (*DEFAULT, False)


# громкость r128 (LUFS): тихий мастер ≈ -13, очень громкий ≈ -5
LOUD_QUIET, LOUD_LOUD = -13.0, -5.0
# доли сигналов, если они есть у трека; отсутствующие не учитываются
W_ENERGY = {"genre": 0.35, "loud": 0.45, "sat": 0.2}
W_VALENCE = {"genre": 0.5, "cover": 0.5}


def _hls(color: str | None) -> tuple[float, float, float] | None:
    """#rrggbb -> (hue°, lightness, saturation) или None."""
    if not color or len(color) != 7 or color[0] != "#":
        return None
    try:
        r, g, b = (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    except ValueError:
        return None
    h, l, sat = colorsys.rgb_to_hls(r, g, b)
    return h * 360, l, sat


def _mix(parts: dict[str, float | None], weights: dict[str, float]) -> float:
    have = {k: v for k, v in parts.items() if v is not None}
    total = sum(weights[k] for k in have)
    return sum(weights[k] * v for k, v in have.items()) / total


def track_point(p: dict) -> tuple[float, float, bool, bool]:
    """(valence, energy, жанр известен, есть громкость/обложка) для строки истории."""
    gv, ge, known = genre_point(p.get("genre"))
    loud = p.get("loudness")
    loud_e = None if loud is None else _clamp(0.1 + 0.8 * (loud - LOUD_QUIET) / (LOUD_LOUD - LOUD_QUIET))
    avg, accent = _hls(p.get("color_avg")), _hls(p.get("color_accent"))
    cover_v = sat_e = None
    if avg:
        cover_v = 0.2 + 0.6 * _clamp((avg[1] - 0.05) / 0.4)  # тёмная обложка -> мрачнее
    if accent:
        hue, _, sat = accent
        sat_e = 0.2 + 0.6 * sat  # кислотная яркая обложка -> напор, серая -> тише
        if cover_v is not None and sat > 0.25:
            if 180 <= hue <= 290:  # синие и фиолетовые — холоднее
                cover_v -= 0.1
            elif 20 <= hue <= 70:  # жёлтые и оранжевые — теплее
                cover_v += 0.1
    energy = _mix({"genre": ge, "loud": loud_e, "sat": sat_e}, W_ENERGY)
    valence = _mix({"genre": gv, "cover": cover_v}, W_VALENCE)
    return valence, energy, known, loud_e is not None or cover_v is not None


def label_for(valence: float, energy: float) -> str:
    # узкая зона: среднее по многим трекам и так тянется к центру, широкая съедала бы всё
    if abs(valence - 0.5) < 0.05 and abs(energy - 0.5) < 0.08:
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
            "label_hint": LABELS["NO_SIGNAL"],
            "valence": 0.5,
            "energy": 0.5,
            "plays": 0,
            "genres": [],
            "hourly_energy": [None] * 24,
            "skip_rate": 0.0,
            "night_share": 0.0,
            "reasons": ["no plays in this period"],
        }

    wsum = v_acc = e_acc = 0.0
    genres: Counter[str] = Counter()
    hour_e: list[list[float]] = [[] for _ in range(24)]
    night = skipped = judged = 0
    by_label: Counter[str] = Counter()  # число треков по меткам (для причин)
    votes: Counter[str] = Counter()  # взвешенные голоса (скип слабее, лайк сильнее)

    for p in plays:
        v, e, _, _ = track_point(p)
        track_label = label_for(v, e)
        by_label[track_label] += 1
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
        votes[track_label] += w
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
    # Метка — за что «проголосовало» больше треков: среднее по смешанной истории тянется к центру
    # и на границе зон прыгает от любой поправки. Точка на графике остаётся средним.
    label = votes.most_common(1)[0][0]

    n = len(plays)
    top = genres.most_common(5)
    # короткие строки бортового журнала: без пояснений и внутренних чисел
    reasons = [f"tracks: {n}"]
    if top:
        reasons.append(f"genre: {top[0][0]} {top[0][1] * 100 // n}%")
    if night:
        reasons.append(f"at night: {night * 100 // n}%")
    if judged:
        reasons.append(f"skips: {round(skip_rate * 100)}%")
    reasons.append(" / ".join(f"{LABELS[k].split(',')[0]} {c * 100 // n}%" for k, c in by_label.most_common(3)))

    return {
        "label": label,
        "label_hint": LABELS[label],
        "valence": round(valence, 3),
        "energy": round(energy, 3),
        "plays": n,
        "genres": [{"genre": g, "count": c} for g, c in top],
        "hourly_energy": [round(sum(h) / len(h), 3) if h else None for h in hour_e],
        "skip_rate": round(skip_rate, 3),
        "night_share": round(night / n, 3),
        "reasons": reasons,
    }
