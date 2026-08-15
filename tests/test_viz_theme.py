import re

from viz import theme


def test_every_quadrant_has_a_colour():
    for name in ("Leading", "Weakening", "Improving", "Lagging", "Neutral", "N/A"):
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", theme.QUADRANT_COLOR[name])


def test_direction_and_structure_never_share_a_hue():
    directions = {theme.QUADRANT_COLOR[n]
                  for n in ("Leading", "Weakening", "Improving", "Lagging")}
    assert theme.PALETTE["structure"] not in directions
    assert theme.PALETTE["grid"] not in directions


def test_neutral_is_not_a_direction_colour():
    directions = {theme.QUADRANT_COLOR[n]
                  for n in ("Leading", "Weakening", "Improving", "Lagging")}
    assert theme.QUADRANT_COLOR["Neutral"] not in directions


def test_fill_builds_rgba():
    assert theme.fill("#3f9e6a", 0.08) == "rgba(63,158,106,0.08)"


def test_page_css_degrades_only_when_asked():
    assert "saturate" not in theme.page_css(degraded=False)
    assert "saturate" in theme.page_css(degraded=True)
    assert theme.page_css(degraded=False).lstrip().startswith("<style>")
