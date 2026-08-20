"""The handoff pack is a deliverable, so it must not quote copy the app no
longer uses.

CONTENT.md exists to give an external designer the real strings. Twice now the
copy was tightened for accuracy — "ahead of the market" became "above its
recent norm" — while the brief kept quoting the superseded wording, which is
exactly the claim the correction was made to remove.
"""
from pathlib import Path

import pytest

from config.defaults import PROJECT_ROOT
from viz import copy as C

CONTENT = PROJECT_ROOT / "design-handoff" / "CONTENT.md"

# Constants whose exact text the brief reproduces for the designer.
QUOTED = ("MAP_HEADING", "MAP_BLURB", "FOCUS_LABEL", "DRILL_BLURB",
          "GROWTH_HEADING", "GROWTH_BLURB", "RAW_TOGGLE_LABEL")


def _normalised(text: str) -> str:
    """Markdown wraps lines; the string does not."""
    return " ".join(text.split())


@pytest.mark.parametrize("name", QUOTED)
def test_content_quotes_the_copy_the_app_actually_ships(name):
    body = _normalised(CONTENT.read_text())
    value = _normalised(getattr(C, name))
    assert value in body, (
        f"design-handoff/CONTENT.md does not quote the current {name}:\n"
        f"  {value!r}\nRe-derive the strings from viz/copy.py.")


def test_content_names_the_sector_in_the_drill_heading():
    """DRILL_HEADING is a format string; the brief shows a filled example."""
    body = _normalised(CONTENT.read_text())
    assert _normalised(C.DRILL_HEADING.format(sector="Consumer Durables")) in body


def test_content_does_not_describe_the_removed_second_dropdown():
    body = CONTENT.read_text()
    assert "Highlight" not in body, (
        "the map's separate Highlight dropdown was removed; one control drives "
        "both the map and the stock table")


def test_the_code_snapshots_match_the_modules_they_snapshot():
    """current-code/ is what the designer reads to see the existing tokens."""
    snapshot_dir = PROJECT_ROOT / "design-handoff" / "current-code"
    stale = []
    for name in ("theme", "copy", "summary", "tables", "growth", "rrg_chart"):
        source = (PROJECT_ROOT / "viz" / f"{name}.py").read_text()
        if (snapshot_dir / f"{name}.py").read_text() != source:
            stale.append(f"viz/{name}.py")
    if (snapshot_dir / "app.py").read_text() != (PROJECT_ROOT / "app.py").read_text():
        stale.append("app.py")
    assert not stale, (
        f"design-handoff/current-code is behind: {stale}. "
        f"Re-copy before sending the pack.")
