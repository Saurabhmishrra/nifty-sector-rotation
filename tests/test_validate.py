import importlib.util
import sys

import numpy as np
import pandas as pd
import pytest

from config.defaults import PROJECT_ROOT


def _load_validate():
    spec = importlib.util.spec_from_file_location(
        "validate_script", PROJECT_ROOT / "scripts" / "validate.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["validate_script"] = mod
    spec.loader.exec_module(mod)
    return mod


validate = _load_validate()


def _panel(n=400):
    idx = pd.bdate_range("2020-01-01", periods=n)
    t = np.arange(n, dtype=float)
    bench = pd.Series(100.0 * (1.001 ** t), index=idx)
    closes = pd.DataFrame({
        "LEAD": bench * (1 + 0.0001 * t**2),
        "LAG": bench * (1 - 0.0001 * t**2),
    }, index=idx)
    return closes, bench


def test_walk_forward_produces_finite_excess():
    closes, bench = _panel()
    results, skipped = validate.walk_forward(closes, bench, "medium", 21, 21)
    assert not results.empty
    assert np.isfinite(results["excess"].to_numpy()).all()
    assert (results["basket"] > results["benchmark"]).all()   # LEAD outruns bench
    assert skipped["incomplete_forward"] == 0
    assert (results["entry_date"] > results["date"]).all()


def test_unpriced_sector_is_skipped_not_averaged_as_nan():
    """A Leading sector with no price at the forward bar must not poison the mean.

    Mimics an index that stops printing partway through the sample: it still
    has enough trailing history to rank as Leading, but its forward bar is NaN.
    """
    closes, bench = _panel()
    closes.loc[closes.index[300:], "LEAD"] = np.nan
    results, skipped = validate.walk_forward(closes, bench, "medium", 21, 21)
    assert np.isfinite(results["excess"].to_numpy()).all()
    assert skipped["incomplete_forward"] + skipped["no_priced_entry"] >= 1
    # every counted rebalance really held at least one priced sector
    assert (results["n_leading"] >= 1).all()


def test_no_leading_sectors_reported_not_silently_dropped():
    closes, bench = _panel()
    closes["LEAD"] = closes["LAG"]          # nothing outperforms
    results, skipped = validate.walk_forward(closes, bench, "medium", 21, 21)
    assert skipped["no_leading"] > 0
    assert not results.empty
    assert (results["status"] == "cash").all()
    assert (results["basket"] == 0.0).all()


def test_same_close_entry_is_rejected():
    closes, bench = _panel()
    with pytest.raises(ValueError, match="entry_lag"):
        validate.walk_forward(closes, bench, "medium", 21, 21,
                              entry_lag=0)


def test_weekly_resample_keeps_last_close_per_week():
    closes, bench = _panel()
    w_closes, w_bench = validate.resample_weekly(closes, bench)
    # one bar per week, values equal the last daily close of that week
    assert 70 <= len(w_bench) <= 82          # ~400 bdays = ~80 weeks
    assert isinstance(w_bench.index, pd.DatetimeIndex)
    last_week_end = w_bench.index[-1]
    daily_in_week = bench.loc[bench.index <= last_week_end].iloc[-1]
    assert w_bench.iloc[-1] == daily_in_week
    assert list(w_closes.columns) == ["LEAD", "LAG"]
    assert len(w_closes) == len(w_bench)
    # no forward-fill: a week's bar must not contain future information
    assert (w_bench.index <= bench.index[-1]).all()


def test_walk_forward_on_weekly_bars_runs_clean():
    closes, bench = _panel()
    w_closes, w_bench = validate.resample_weekly(closes, bench)
    results, skipped = validate.walk_forward(w_closes, w_bench, "weekly", 13, 4)
    assert not results.empty
    assert np.isfinite(results["excess"].to_numpy()).all()
    invested = results[results["status"] == "invested"]
    assert (invested["basket"] > invested["benchmark"]).all()


def test_t_stat():
    ex = np.array([0.01, 0.02, -0.005, 0.015, 0.0, 0.01])
    t = validate.t_stat(ex)
    assert t == pytest.approx(ex.mean() / (ex.std(ddof=1) / np.sqrt(len(ex))))
    assert np.isnan(validate.t_stat(np.array([0.01])))
