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


def test_streamlit_theme_matches_the_palette():
    """Streamlit renders dataframes to a canvas that follows *its* theme, not
    page CSS — and with no theme set it follows the viewer's OS preference, so
    a light-mode phone showed a dark page with white widgets."""
    import tomllib

    from config.defaults import PROJECT_ROOT
    config = PROJECT_ROOT / ".streamlit" / "config.toml"
    assert config.exists(), "no pinned Streamlit theme"
    parsed = tomllib.loads(config.read_text())["theme"]
    assert parsed["base"] == "dark"
    assert parsed["backgroundColor"].lower() == theme.PALETTE["bg"]
    assert parsed["secondaryBackgroundColor"].lower() == theme.PALETTE["panel"]
    assert parsed["textColor"].lower() == theme.PALETTE["text"]
    assert parsed["primaryColor"].lower() == theme.PALETTE["leading"]
