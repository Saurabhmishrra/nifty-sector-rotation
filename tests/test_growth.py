import numpy as np
import pandas as pd
import pytest

from engine import growth


def _panel(n=300):
    idx = pd.bdate_range("2025-01-01", periods=n)
    t = np.arange(n, dtype=float)
    bench = pd.Series(100.0 * (1.001 ** t), index=idx)
    closes = pd.DataFrame({"FAST": bench * (1.0 + 0.002 * t),
                           "SLOW": bench * (1.0 - 0.0005 * t)}, index=idx)
    return closes, bench


def test_total_return_is_a_simple_fraction_over_the_window():
    idx = pd.bdate_range("2025-01-01", periods=30)
    closes = pd.DataFrame({"X": np.linspace(100.0, 130.0, 30)}, index=idx)
    out = growth.total_returns(closes, {"1M": 21})
    expected = closes["X"].iloc[-1] / closes["X"].iloc[-22] - 1.0
    assert out.loc["X", "1M"] == pytest.approx(expected)


def test_short_history_is_nan_not_a_shorter_window():
    idx = pd.bdate_range("2025-01-01", periods=10)
    closes = pd.DataFrame({"X": np.linspace(100.0, 110.0, 10)}, index=idx)
    out = growth.total_returns(closes, {"1M": 21, "3M": 63})
    assert np.isnan(out.loc["X", "1M"])
    assert np.isnan(out.loc["X", "3M"])


def test_excess_is_sector_minus_benchmark():
    closes, bench = _panel()
    total = growth.total_returns(closes, {"3M": 63})
    bench_ret = growth.benchmark_returns(bench, {"3M": 63})
    excess = growth.excess_returns(closes, bench, {"3M": 63})
    assert excess.loc["FAST", "3M"] == pytest.approx(
        total.loc["FAST", "3M"] - bench_ret["3M"])
    assert excess.loc["FAST", "3M"] > 0      # outperformer
    assert excess.loc["SLOW", "3M"] < 0      # underperformer


def test_columns_follow_horizon_order_not_dict_luck():
    closes, bench = _panel()
    out = growth.excess_returns(closes, bench)
    assert list(out.columns) == ["1M", "3M", "6M", "12M"]


def test_all_horizons_nan_when_panel_is_tiny_but_shape_survives():
    idx = pd.bdate_range("2025-01-01", periods=5)
    closes = pd.DataFrame({"X": [1.0, 2, 3, 4, 5]}, index=idx)
    bench = pd.Series([1.0, 1, 1, 1, 1], index=idx)
    out = growth.excess_returns(closes, bench)
    assert list(out.index) == ["X"]
    assert out.isna().all().all()


def test_benchmark_alignment_uses_shared_dates():
    closes, bench = _panel()
    excess_full = growth.excess_returns(closes, bench, {"1M": 21})
    excess_trimmed = growth.excess_returns(closes, bench.iloc[5:], {"1M": 21})
    # trimming leading benchmark history must not change the latest reading
    assert excess_full.loc["FAST", "1M"] == pytest.approx(
        excess_trimmed.loc["FAST", "1M"])


def test_missing_interior_sector_bar_does_not_shift_the_return_interval():
    closes, bench = _panel(80)
    expected = growth.excess_returns(closes, bench, {"1M": 21})
    # The endpoint prices still exist.  A simple 21-session return must not
    # reach one day further back merely because an unrelated interior bar is
    # absent.
    closes.loc[closes.index[-10], "FAST"] = np.nan
    got = growth.excess_returns(closes, bench, {"1M": 21})
    assert got.loc["FAST", "1M"] == pytest.approx(expected.loc["FAST", "1M"])


def test_missing_exact_horizon_endpoint_is_refused():
    closes, bench = _panel(80)
    closes.loc[closes.index[-22], "FAST"] = np.nan
    got = growth.excess_returns(closes, bench, {"1M": 21})
    assert np.isnan(got.loc["FAST", "1M"])


# --- top_movers: which stocks carried a sector's excess return ---------------

def _stock_excess():
    return pd.DataFrame(
        {"3M": [0.30, 0.10, 0.20, -0.05, 0.50, np.nan]},
        index=["A", "B", "C", "D", "OTHER", "NOPRICE"])


def test_top_movers_ranks_within_a_sector_and_keeps_order():
    out = growth.top_movers(_stock_excess(), {"IT": ["A", "B", "C", "D"]},
                            "3M", top=3)
    assert out["IT"] == [("A", 0.30), ("C", 0.20), ("B", 0.10)]


def test_top_movers_never_borrows_a_stock_from_another_sector():
    """Membership decides the cohort. A priced symbol outside the sector's
    list would otherwise be attributed to it — OTHER outscores every member."""
    out = growth.top_movers(_stock_excess(), {"IT": ["A", "B"]}, "3M", top=3)
    assert [name for name, _ in out["IT"]] == ["A", "B"]


def test_top_movers_drops_unpriced_members_rather_than_ranking_nan():
    out = growth.top_movers(_stock_excess(), {"IT": ["NOPRICE", "B"]}, "3M")
    assert out["IT"] == [("B", 0.10)]


def test_a_sector_with_nothing_priced_is_absent_not_empty():
    """An empty list would render as a blank cell that looks like a real
    answer; an absent key lets the view show the em-dash it means."""
    out = growth.top_movers(_stock_excess(), {"IT": ["NOPRICE"],
                                              "GONE": ["MISSING"]}, "3M")
    assert "IT" not in out and "GONE" not in out


def test_unknown_horizon_yields_nothing_rather_than_the_wrong_column():
    assert growth.top_movers(_stock_excess(), {"IT": ["A"]}, "12M") == {}
    assert growth.top_movers(pd.DataFrame(), {"IT": ["A"]}, "3M") == {}


def test_top_movers_uses_the_same_excess_returns_as_the_sector_rows():
    """The named stocks and the sector number must be one measurement at two
    levels, so the engine path is shared, not re-implemented."""
    closes, bench = _panel()
    exc = growth.excess_returns(closes, bench, {"3M": 63})
    out = growth.top_movers(exc, {"X": ["FAST", "SLOW"]}, "3M", top=1)
    assert out["X"][0][0] == "FAST"
    assert out["X"][0][1] == pytest.approx(exc.loc["FAST", "3M"])
