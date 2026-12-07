import pytest

from viz import copy as C


ENGINE_QUADRANTS = ["Leading", "Weakening", "Improving", "Lagging", "Neutral", "N/A"]


def test_every_engine_quadrant_has_copy():
    for name in ENGINE_QUADRANTS:
        q = C.quadrant_copy(name)
        assert q.plain and q.technical and q.blurb
        assert q.plain == q.plain.upper(), "plain label is the loud one, keep it uppercase"


def test_plain_labels_are_distinct():
    plains = [C.quadrant_copy(n).plain for n in ENGINE_QUADRANTS]
    assert len(set(plains)) == len(plains)


def test_unknown_quadrant_falls_back_and_does_not_raise():
    assert C.quadrant_copy("nonsense").plain == C.quadrant_copy("N/A").plain


def test_axis_copy_explains_the_centerline():
    assert "100" in C.AXIS_X.subtitle
    assert "market" in C.AXIS_X.subtitle.lower()
    assert C.AXIS_Y.title and C.AXIS_Y.subtitle


def test_legend_covers_every_encoding():
    marks = " ".join(m for m, _ in C.LEGEND).lower()
    for encoding in ("filled", "hollow", "faded", "trail"):
        assert encoding in marks


def test_freshness_templates_format():
    assert "2026-08-14" in C.FRESHNESS_OK.format(date="2026-08-14", coverage="16/16")
    assert "16/16" in C.FRESHNESS_STALE.format(date="2026-08-14", coverage="16/16")


def test_universe_copy_preserves_core_and_names_themes():
    assert C.for_noun(C.MAP_HEADING, "sector") == "Where every sector sits"
    assert C.for_noun(C.MAP_HEADING, "theme") == "Where every theme sits"
    assert C.for_noun(C.FOCUS_LABEL, "theme") == "Pick a theme"
