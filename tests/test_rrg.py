import numpy as np
import pandas as pd
import pytest

from engine import rrg


def _dates(n):
    return pd.bdate_range("2024-01-02", periods=n)


def test_rs_line_inner_joins_and_scales():
    a = pd.Series([10.0, 11.0, 12.0], index=_dates(3))
    b = pd.Series([100.0, 110.0], index=_dates(2))
    rs = rrg.rs_line(a, b)
    assert list(rs.index) == list(_dates(2))
    assert rs.iloc[0] == pytest.approx(10.0)
    assert rs.iloc[1] == pytest.approx(10.0)


def test_rs_ratio_hand_computed():
    # rs = [1,2,3,4,5], w=3: at t2 mean=2 std=sqrt(2/3); ratio = 100 + 1/0.816497
    rs = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0], index=_dates(5))
    ratio = rrg.rs_ratio(rs, window=3)
    assert np.isnan(ratio.iloc[0]) and np.isnan(ratio.iloc[1])
    assert ratio.iloc[2] == pytest.approx(101.2247, abs=1e-3)
    assert ratio.iloc[4] == pytest.approx(101.2247, abs=1e-3)


def test_rs_ratio_constant_series_is_centerline():
    rs = pd.Series(5.0, index=_dates(10))
    ratio = rrg.rs_ratio(rs, window=3)
    assert np.isnan(ratio.iloc[1])
    assert (ratio.iloc[2:] == 100.0).all()


def test_rs_momentum_hand_computed():
    ratio = pd.Series([100.0, 101.0, 102.0, 104.0, 107.0, 111.0], index=_dates(6))
    mom = rrg.rs_momentum(ratio, window=3, roc_period=1)
    assert mom.iloc[-1] == pytest.approx(101.2083, abs=1e-3)


def test_quadrants():
    assert rrg.quadrant(101.0, 101.0) == "Leading"
    assert rrg.quadrant(101.0, 99.0) == "Weakening"
    assert rrg.quadrant(99.0, 101.0) == "Improving"
    assert rrg.quadrant(99.0, 99.0) == "Lagging"
    assert rrg.quadrant(float("nan"), 99.0) == "N/A"
    assert rrg.quadrant(100.0, 100.0) == "Neutral"
    assert rrg.quadrant(100.05, 101.0, neutral_band=0.1) == "Neutral"


def _synthetic_panel(n=300):
    t = np.arange(n, dtype=float)
    bench = pd.Series(100.0 * (1.001 ** t), index=_dates(n), name="BENCH")
    lead = bench * (1.0 + 0.0001 * t**2)      # convex outperformer -> Leading
    lag = bench * (1.0 - 0.0001 * t**2)       # concave underperformer -> Lagging
    closes = pd.DataFrame({"LEAD": lead, "LAG": lag})
    return closes, bench


def test_snapshot_quadrants_and_sorting():
    closes, bench = _synthetic_panel()
    snap = rrg.rrg_snapshot(closes, bench, {"short": 10, "medium": 21, "long": 63})
    assert snap.loc["LEAD", "quadrant_medium"] == "Leading"
    assert snap.loc["LAG", "quadrant_medium"] == "Lagging"
    assert snap.loc["LEAD", "ratio_medium"] > 100 > snap.loc["LAG", "ratio_medium"]
    assert not snap["mixed"].any()
    for w in ("short", "medium", "long"):
        assert {f"ratio_{w}", f"mom_{w}", f"quadrant_{w}"} <= set(snap.columns)


def test_snapshot_mixed_flag():
    # short-window ratio and medium-window ratio on opposite sides of 100.
    n = 300
    t = np.arange(n, dtype=float)
    bench = pd.Series(100.0, index=_dates(n), name="BENCH")
    rs = 2.0 - 0.003 * t
    rs[-2:] = rs[-3] + 0.005 * np.arange(1, 3)
    closes = pd.DataFrame({"FLIP": bench * rs})
    snap = rrg.rrg_snapshot(closes, bench, {"short": 10, "medium": 21, "long": 63})
    assert bool(snap.loc["FLIP", "mixed"]) is True
    assert snap.loc["FLIP", "mixed_pair"] == "short/medium"


def test_no_look_ahead_truncation_invariance():
    closes, bench = _synthetic_panel()
    cut = rrg.rrg_snapshot(closes.iloc[:250], bench.iloc[:250], {"medium": 21})
    full_early = rrg.rrg_snapshot(closes.iloc[:250], bench.iloc[:250], {"medium": 21})
    # identical inputs -> identical outputs, and truncating the future must not
    # change the value computed at the (new) last bar vs a fresh computation.
    pd.testing.assert_frame_equal(cut, full_early)
    ratio_series = rrg.rs_ratio(rrg.rs_line(closes["LEAD"], bench), 21)
    ratio_series_cut = rrg.rs_ratio(rrg.rs_line(closes["LEAD"].iloc[:250], bench.iloc[:250]), 21)
    assert ratio_series.iloc[249] == pytest.approx(ratio_series_cut.iloc[-1])


def test_rrg_trail_returns_requested_points_ending_at_now():
    closes, bench = _synthetic_panel()
    rs = rrg.rs_line(closes["LEAD"], bench)
    trail = rrg.rrg_trail(rs, window=21, points=6, step=5)
    assert list(trail.columns) == ["ratio", "mom"]
    assert len(trail) == 6
    assert trail.index.is_monotonic_increasing
    full_ratio = rrg.rs_ratio(rs, 21)
    full_mom = rrg.rs_momentum(full_ratio, 21)
    assert trail["ratio"].iloc[-1] == pytest.approx(full_ratio.iloc[-1])
    assert trail["mom"].iloc[-1] == pytest.approx(full_mom.iloc[-1])


def test_rrg_trail_degrades_when_history_is_short():
    # 65 bars leaves ~15 usable RRG observations, so a 5-bar sampling step
    # cannot fill 6 points. It must return fewer, not raise or pad.
    closes, bench = _synthetic_panel(n=65)
    rs = rrg.rs_line(closes["LEAD"], bench)
    trail = rrg.rrg_trail(rs, window=21, points=6, step=5)
    assert 0 < len(trail) < 6


def test_rrg_trail_empty_when_no_usable_history():
    closes, bench = _synthetic_panel(n=10)
    rs = rrg.rs_line(closes["LEAD"], bench)
    trail = rrg.rrg_trail(rs, window=21, points=6, step=5)
    assert trail.empty
    assert list(trail.columns) == ["ratio", "mom"]
