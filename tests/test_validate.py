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
