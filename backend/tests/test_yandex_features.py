from types import SimpleNamespace as NS

import pytest

pytest.importorskip("yandex_music")
from app.yandex import features  # noqa: E402


def test_placeholder_colors_dropped():
    t = NS(r128=NS(i=-7.0), derived_colors=NS(average="#999999", accent="#999999"))
    assert features(t) == {"loudness": -7.0, "color_avg": None, "color_accent": None}


def test_missing_fields():
    assert features(NS()) == {"loudness": None, "color_avg": None, "color_accent": None}
