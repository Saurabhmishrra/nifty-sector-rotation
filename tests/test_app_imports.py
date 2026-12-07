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


# Table shaping moved to viz/tables.py — see tests/test_viz_tables.py.


def test_freshness_is_current_when_prices_are_todays(app_module):
    snap = _snap()
    snap.attrs.update({"as_of": pd.Timestamp.today().normalize(),
                       "coverage": 16, "universe": 16})
    text, degraded = app_module.freshness(snap)
    assert not degraded
    assert "16/16" in text


def test_freshness_degrades_on_incomplete_coverage(app_module):
    """A partial universe is a data problem, not a smaller market."""
    snap = _snap()
    snap.attrs.update({"as_of": pd.Timestamp.today().normalize(),
                       "coverage": 12, "universe": 16})
    _, degraded = app_module.freshness(snap)
    assert degraded


def test_freshness_degrades_when_prices_are_old(app_module):
    snap = _snap()
    snap.attrs.update({"as_of": pd.Timestamp.today().normalize() - pd.Timedelta(days=30),
                       "coverage": 16, "universe": 16})
    text, degraded = app_module.freshness(snap)
    assert degraded
    assert text.startswith("STALE")


def test_freshness_degrades_when_as_of_is_missing(app_module):
    _, degraded = app_module.freshness(_snap())
    assert degraded


def test_unknown_environment_defaults_to_read_only(app_module, monkeypatch):
    """review finding 8: the old flag failed open — an absent or misspelled
    secret gave a public app a live Refresh button."""
    monkeypatch.delenv("SR_DEPLOYED", raising=False)
    monkeypatch.delenv("SR_ALLOW_LOCAL_REFRESH", raising=False)
    assert app_module._deployed() is True

    monkeypatch.setenv("SR_DEPLOYEED", "1")          # typo'd secret
    assert app_module._deployed() is True


def test_mutation_is_opt_in(app_module, monkeypatch):
    monkeypatch.delenv("SR_DEPLOYED", raising=False)
    monkeypatch.setenv("SR_ALLOW_LOCAL_REFRESH", "1")
    assert app_module._deployed() is False
    monkeypatch.setenv("SR_ALLOW_LOCAL_REFRESH", "0")
    assert app_module._deployed() is True


def test_legacy_deployed_flag_still_forces_read_only(app_module, monkeypatch):
    monkeypatch.setenv("SR_DEPLOYED", "1")
    monkeypatch.setenv("SR_ALLOW_LOCAL_REFRESH", "1")
    assert app_module._deployed() is True


def test_published_readers_take_generated_at_cache_key(app_module):
    import inspect
    for fn in (app_module._scan_published, app_module._trails_published,
               app_module._drill_published, app_module._growth_published,
               app_module._leaders_published, app_module._validate_published):
        wrapped = getattr(fn, "__wrapped__", fn)
        assert "generated_at" in inspect.signature(wrapped).parameters, (
            f"{wrapped.__name__} must key its cache on the manifest timestamp")


def test_deploy_mode_never_calls_pipeline(app_module, monkeypatch, tmp_path):
    """In deploy mode the data path must be publish_store, not pipeline."""
    import publish_store as ps
    snap = _snap()
    snap.attrs.update({"as_of": pd.Timestamp("2026-08-14"),
                       "coverage": 2, "universe": 16})
    ps.write_bundle(tmp_path, snap, {"medium": {}}, {})
    monkeypatch.setattr(app_module, "PUBLISH_DIR", tmp_path)
    monkeypatch.setattr(app_module.pipeline, "sector_scan",
                        lambda **k: (_ for _ in ()).throw(
                            AssertionError("pipeline called in deploy mode")))
    app_module._scan_published.clear()
    got = app_module._scan_published(
        "core", ps.read_manifest(tmp_path)["generated_at"])
    assert got.loc["IT", "ratio_medium"] == 102.0
    assert got.attrs["coverage"] == 2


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
    for fn in (app_module._scan, app_module._drill, app_module._trails,
               app_module._growth, app_module._leaders):
        wrapped = getattr(fn, "__wrapped__", fn)
        assert "code_version" in inspect.signature(wrapped).parameters, (
            f"{wrapped.__name__} must take code_version so edits invalidate the cache")


# The figure moved to viz/rrg_chart.py; both of its guarantees — four shaded
# quadrants, and axes that always span the centerline — are covered by
# tests/test_viz_rrg_chart.py.


def test_sections_run_map_then_stocks_then_growth():
    """Section order is a product decision, not an accident.

    The map is the page: it answers "where is the market rotating" in one
    look. The stock list is the same question one level down, so it sits
    directly under the map — nothing between them — and the growth strip,
    which is context rather than a signal, sits at the bottom.
    """
    tree = ast.parse(Path(PROJECT_ROOT / "app.py").read_text())
    calls = [node for node in ast.walk(tree)
             if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute)
             and node.func.attr == "subheader"]
    # ast.walk is breadth-first, so it does not yield source order — sort by
    # position. Nor is the argument always a bare `C.NAME`: the drill heading
    # is `C.DRILL_HEADING.format(sector=...)`, so look for the copy constant
    # anywhere inside the argument.
    headings = []
    for call in sorted(calls, key=lambda n: (n.lineno, n.col_offset)):
        names = [child.attr for arg in call.args for child in ast.walk(arg)
                 if isinstance(child, ast.Attribute)
                 and isinstance(child.value, ast.Name) and child.value.id == "C"]
        constants = [name for name in names
                     if name in {"MAP_HEADING", "DRILL_HEADING",
                                 "GROWTH_HEADING"}]
        assert constants, f"subheader on line {call.lineno} does not use viz.copy"
        headings.append(constants[0])
    assert headings == ["MAP_HEADING", "DRILL_HEADING", "GROWTH_HEADING"]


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
    assert set(scan_args) <= {"universe_key", "code_version"}
    source = Path(PROJECT_ROOT / "app.py").read_text()
    for name in ("_scan", "_drill", "_trails", "_growth", "_leaders"):
        assert f"{name}.clear()" in source


def test_refresh_action_renders_the_fresh_snapshot_and_trails_pair(
        app_module, monkeypatch):
    """A stale trail cache must not be consulted on the refresh rerun."""
    fresh_snap = _snap()
    fresh_trails = {"IT": pd.DataFrame(
        {"ratio": [104.0], "mom": [103.0]})}
    paired_refresh = mock.Mock(return_value=(fresh_snap, fresh_trails))
    monkeypatch.setattr(app_module.pipeline, "sector_snapshot_and_trails",
                        paired_refresh)

    stale_trails = mock.Mock(return_value={"IT": pd.DataFrame(
        {"ratio": [95.0], "mom": [96.0]})})
    stale_trails.clear = mock.Mock()
    monkeypatch.setattr(app_module, "_trails", stale_trails)
    for name in ("_scan", "_drill", "_growth", "_leaders"):
        monkeypatch.setattr(getattr(app_module, name), "clear", mock.Mock())

    class AcquiredLock:
        def __enter__(self):
            return True

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(app_module.atomic, "refresh_lock",
                        lambda *args, **kwargs: AcquiredLock())

    snap, trails = app_module._local_sector_view(
        "core", "medium", "code-version", refresh=True, show_trails=True)

    assert snap is fresh_snap
    assert trails is fresh_trails
    stale_trails.assert_not_called()
    stale_trails.clear.assert_called_once_with()
    paired_refresh.assert_called_once_with(
        window="medium", refresh=True, capture_membership=True,
        universe_key="core")


def test_each_universe_has_an_independent_bundle_and_cache_key(app_module):
    import inspect

    assert app_module._bundle_root("core") == app_module.PUBLISH_DIR
    assert app_module._bundle_root("themes") == app_module.PUBLISH_DIR / "themes"
    for fn in (app_module._scan, app_module._trails, app_module._growth,
               app_module._leaders, app_module._scan_published,
               app_module._trails_published, app_module._growth_published,
               app_module._leaders_published, app_module._validate_published):
        wrapped = getattr(fn, "__wrapped__", fn)
        assert "universe_key" in inspect.signature(wrapped).parameters


def test_one_sector_control_drives_both_the_map_and_the_table():
    """Two dropdowns asked the reader to make the same choice twice, and the
    map's own one had nothing visible to do. There must be exactly one."""
    source = Path(PROJECT_ROOT / "app.py").read_text()
    tree = ast.parse(source)
    selectboxes = [n for n in ast.walk(tree)
                   if isinstance(n, ast.Call)
                   and isinstance(n.func, ast.Attribute)
                   and n.func.attr == "selectbox"
                   and isinstance(n.func.value, ast.Name)
                   and n.func.value.id == "st"]
    assert len(selectboxes) == 1, "the page grew a second sector dropdown"
    assert "highlight = sector" in source


def test_freshness_is_ok_on_the_latest_published_session(app_module, monkeypatch):
    """The banner must not cry wolf. Before the evening archives land, the
    previous session's close is the freshest that exists anywhere — calling it
    STALE and desaturating the page spends the warning on normal data."""
    session = pd.Timestamp("2026-08-19")
    monkeypatch.setattr(app_module.pipeline, "expected_session",
                        lambda *a, **k: session)
    snap = _snap()
    snap.attrs.update({"as_of": session, "coverage": 16, "universe": 16})
    text, degraded = app_module.freshness(snap)
    assert not degraded
    assert not text.startswith("STALE")


def test_freshness_still_flags_a_genuinely_missed_session(app_module, monkeypatch):
    monkeypatch.setattr(app_module.pipeline, "expected_session",
                        lambda *a, **k: pd.Timestamp("2026-08-20"))
    snap = _snap()
    snap.attrs.update({"as_of": pd.Timestamp("2026-08-18"),
                       "coverage": 16, "universe": 16})
    text, degraded = app_module.freshness(snap)
    assert degraded and text.startswith("STALE")
