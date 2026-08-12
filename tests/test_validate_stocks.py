import importlib.util
import sys

import numpy as np
import pandas as pd
import pytest

from config.defaults import PROJECT_ROOT


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "validate_stocks_script", PROJECT_ROOT / "scripts" / "validate_stocks.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["validate_stocks_script"] = mod
    spec.loader.exec_module(mod)
    return mod


validate_stocks = _load_module()


def test_point_in_time_rankings_enter_on_later_bar():
    idx = pd.bdate_range("2024-01-01", periods=40)
    sector = pd.Series(100.0 + np.arange(40), index=idx)
    market = pd.Series(100.0 + 0.5 * np.arange(40), index=idx)
    stocks = pd.DataFrame({
        "A": 100.0 + 2.0 * np.arange(40),
        "B": 100.0 + 1.5 * np.arange(40),
    }, index=idx)
    rankings = {idx[5]: ["A", "B"]}
    out, skipped = validate_stocks.walk_forward_rankings(
        rankings, stocks, sector, market, hold=5, entry_lag=1,
        cost_bps=10)
    assert out.iloc[0]["entry_date"] == idx[6]
    assert out.iloc[0]["exit_date"] == idx[11]
    assert out.iloc[0]["basket"] == pytest.approx(
        ((stocks.loc[idx[11], ["A", "B"]]
          / stocks.loc[idx[6], ["A", "B"]] - 1).mean() - .001))
    assert not any(skipped.values())


def test_incomplete_future_basket_is_not_reweighted():
    idx = pd.bdate_range("2024-01-01", periods=20)
    refs = pd.Series(np.arange(20) + 100.0, index=idx)
    stocks = pd.DataFrame({"A": refs, "B": refs}, index=idx)
    stocks.loc[idx[8], "B"] = np.nan
    out, skipped = validate_stocks.walk_forward_rankings(
        {idx[2]: ["A", "B"]}, stocks, refs, refs, hold=5)
    assert out.empty
    assert skipped["incomplete_exit"] == 1


def test_same_bar_entry_rejected():
    idx = pd.bdate_range("2024-01-01", periods=10)
    refs = pd.Series(np.arange(10) + 100.0, index=idx)
    with pytest.raises(ValueError):
        validate_stocks.walk_forward_rankings(
            {}, pd.DataFrame(index=idx), refs, refs, hold=2, entry_lag=0)
