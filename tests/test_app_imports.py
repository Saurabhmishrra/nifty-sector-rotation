import ast
import sys
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
import pytest

from config.defaults import PROJECT_ROOT


def test_app_has_no_top_level_calls():
    """Importing app.py must not run the dashboard (and so must not fetch)."""
    tree = ast.parse(Path(PROJECT_ROOT / "app.py").read_text())
    top_calls = [n for n in tree.body if isinstance(n, ast.Expr)
                 and isinstance(n.value, ast.Call)]
    assert top_calls == []


@pytest.fixture
def app_module():
    sys.path.insert(0, str(PROJECT_ROOT))
    import app
    return app


def _snap():
    return pd.DataFrame(
        {"ratio_short": [101.0, 99.0], "ratio_medium": [102.0, 98.0],
         "ratio_long": [103.0, 97.0], "mom_short": [101.0, 99.0],
         "mom_medium": [101.5, 98.5], "mom_long": [101.0, 99.0],
         "quadrant_short": ["Leading", "Lagging"],
         "quadrant_medium": ["Leading", "Lagging"],
         "quadrant_long": ["Leading", "Lagging"],
         "mixed": [False, False], "direction": ["accelerating", "decelerating"]},
        index=["IT", "METAL"])


def _scored():
    return pd.DataFrame(
        {"ratio_vs_sector": [102.0], "mom_vs_sector": [101.0],
         "ratio_vs_market": [103.0], "cmf": [0.25], "deliv_trend": [1.5],
         "adtv": [1e9], "rs_rank": [1.0], "mom_rank": [1.0], "mf_rank": [1.0],
         "composite": [1.0], "flag": ["CONFIRMED"],
         "score_mode": ["cmf+delivery"],
         "as_of": [pd.Timestamp("2026-08-11")],
         "delivery_as_of": [pd.Timestamp("2026-08-11")],
         "rationale": ["RS 100% | Mom 100% | CMF +0.25 | Deliv +1.5pp CONFIRMED | mode=cmf+delivery"]},
        index=["INFY"])


def test_sector_view_columns_and_rounding(app_module):
    view = app_module.sector_view(_snap())
    assert list(view.columns) == ["RS-Ratio 10d", "RS-Ratio 21d", "RS-Ratio 63d",
                                  "RS-Mom 21d", "Quadrant", "Direction", "Mixed"]
    assert view.loc["IT", "RS-Ratio 21d"] == 102.0


def test_stock_view_columns(app_module):
    view = app_module.stock_view(_scored())
    assert list(view.columns) == ["Score", "RS vs sector", "Mom vs sector",
                                  "RS vs mkt", "CMF", "Deliv Δpp", "Flag",
                                  "Score mode", "Price as of", "Delivery as of",
                                  "Rationale"]
    assert view.loc["INFY", "Flag"] == "CONFIRMED"


def test_code_version_tracks_the_modules_that_build_cached_frames(app_module, tmp_path):
    """st.cache_data keys on the decorated function's own code and arguments —
    never on the functions it calls. A live server therefore keeps serving
    frames built by pre-edit pipeline/engine code, and the reloaded view code
    hits KeyError on columns the stale frames never had (seen live:
    ['score_mode', 'as_of', 'delivery_as_of'] not in index).

    Passing this fingerprint as a cache argument makes any edit to those
    modules a cache miss.
    """
    before = app_module._code_version()
    assert isinstance(before, str) and before

    target = Path(PROJECT_ROOT) / "pipeline.py"
    original = target.read_bytes()
    try:
        target.write_bytes(original + b"\n# cache-busting edit\n")
        assert app_module._code_version() != before
    finally:
        target.write_bytes(original)
    assert app_module._code_version() == before


def test_cached_wrappers_take_the_code_version(app_module):
    """The fingerprint must actually reach the cache key, not just exist."""
    import inspect
    for fn in (app_module._scan, app_module._drill):
        wrapped = getattr(fn, "__wrapped__", fn)
        assert "code_version" in inspect.signature(wrapped).parameters, (
            f"{wrapped.__name__} must take code_version so edits invalidate the cache")


def test_rrg_figure_shades_four_quadrants(app_module):
    fig = app_module.rrg_figure(_snap(), "medium")
    rects = [s for s in fig.layout.shapes if s.type == "rect"]
    assert len(rects) == 4          # plus the two centerline shapes
    labels = {a.text for a in fig.layout.annotations}
    assert labels == {"Leading", "Weakening", "Lagging", "Improving"}
    # every sector plotted
    assert set(fig.data[0].text) == {"IT", "METAL"}


def test_rrg_figure_axes_always_span_the_centerline(app_module):
    # all sectors on one side must still show the full quadrant map
    snap = _snap()
    snap[["ratio_medium", "mom_medium"]] = 105.0
    fig = app_module.rrg_figure(snap, "medium")
    rects = [s for s in fig.layout.shapes if s.type == "rect"]
    xs = [s.x0 for s in rects] + [s.x1 for s in rects]
    ys = [s.y0 for s in rects] + [s.y1 for s in rects]
    assert min(xs) < 100.0 < max(xs)
    assert min(ys) < 100.0 < max(ys)


def test_refresh_calls_are_not_cached_by_boolean_argument():
    """A refresh must bypass and clear the cache, never key into it.

    Caching on a `refresh` flag stores the fresh result under its own key and
    leaves the refresh=False key stale forever. `code_version` is exempt: it
    is a content fingerprint, not a request flag, and it exists precisely so
    edits invalidate the cache (see the _code_version tests above).
    """
    tree = ast.parse(Path(PROJECT_ROOT / "app.py").read_text())
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    scan_args = [a.arg for a in functions["_scan"].args.args]
    drill_args = [a.arg for a in functions["_drill"].args.args]
    assert "refresh" not in scan_args
    assert "refresh" not in drill_args
    assert drill_args[:2] == ["sector", "include_delivery"]
    assert set(scan_args) <= {"code_version"}
    source = Path(PROJECT_ROOT / "app.py").read_text()
    assert "_scan.clear()" in source and "_drill.clear()" in source
