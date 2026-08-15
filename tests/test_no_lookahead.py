"""The no-look-ahead guarantee, end to end (review finding 10).

The previous test was partly vacuous: it computed `rrg_snapshot` on the same
truncated input twice and asserted the two were equal, which is true of any
function whatsoever. The only load-bearing assertion covered RS-Ratio.

The right shape is: append *adversarial* future rows, compute over the full
series, and check that the value at bar k equals the value a computation
truncated at k produces at its own last bar. If any statistic leaked future
information, the violent future would move the earlier reading.
"""
import numpy as np
import pandas as pd
import pytest

import pipeline
from config import defaults
from data_layer import yahoo
from engine import growth, moneyflow, rrg

WINDOW = 21
HISTORY = 300
FUTURE = 40
CUTS = (200, 250, HISTORY - 1)


def _dates(n):
    return pd.bdate_range("2024-01-02", periods=n)


def _adversarial_panel():
    """Ordinary history, then a future violent enough to wreck any leak.

    The future rows spike 10x and then crash 90%, so a statistic that peeked
    even one bar ahead would visibly move at the cut points.
    """
    n = HISTORY + FUTURE
    idx = _dates(n)
    t = np.arange(n, dtype=float)
    bench = pd.Series(100.0 * (1.0005 ** t), index=idx)
    sector = pd.Series(100.0 * (1.0010 ** t), index=idx)
    future = slice(HISTORY, None)
    sector.iloc[future] = sector.iloc[HISTORY - 1] * np.concatenate(
        [np.linspace(1.0, 10.0, FUTURE // 2),
         np.linspace(10.0, 0.1, FUTURE - FUTURE // 2)])
    bench.iloc[future] = bench.iloc[HISTORY - 1] * np.concatenate(
        [np.linspace(1.0, 0.2, FUTURE // 2),
         np.linspace(0.2, 5.0, FUTURE - FUTURE // 2)])
    return sector, bench


def _ohlc(close, volume=1_000_000.0):
    return pd.DataFrame({"open": close, "high": close * 1.02,
                         "low": close * 0.98, "close": close,
                         "volume": volume}, index=close.index)


def test_the_adversarial_future_is_actually_violent():
    """Guard the guard: if the future were tame these tests would pass on a
    leaking implementation too."""
    sector, bench = _adversarial_panel()
    assert sector.iloc[HISTORY:].max() > 5 * sector.iloc[HISTORY - 1]
    assert bench.iloc[HISTORY:].min() < 0.5 * bench.iloc[HISTORY - 1]


@pytest.mark.parametrize("cut", CUTS)
def test_rs_ratio_at_a_cut_ignores_the_future(cut):
    sector, bench = _adversarial_panel()
    full = rrg.rs_ratio(rrg.rs_line(sector, bench), WINDOW)
    truncated = rrg.rs_ratio(
        rrg.rs_line(sector.iloc[:cut + 1], bench.iloc[:cut + 1]), WINDOW)
    assert full.iloc[cut] == pytest.approx(truncated.iloc[-1])


@pytest.mark.parametrize("cut", CUTS)
def test_rs_momentum_at_a_cut_ignores_the_future(cut):
    sector, bench = _adversarial_panel()
    full = rrg.rs_momentum(rrg.rs_ratio(rrg.rs_line(sector, bench), WINDOW),
                           WINDOW)
    rs_cut = rrg.rs_line(sector.iloc[:cut + 1], bench.iloc[:cut + 1])
    truncated = rrg.rs_momentum(rrg.rs_ratio(rs_cut, WINDOW), WINDOW)
    assert full.iloc[cut] == pytest.approx(truncated.iloc[-1])


@pytest.mark.parametrize("cut", CUTS)
def test_snapshot_row_matches_the_full_series_value_at_that_date(cut):
    """Covers what the old test never did: quadrant labels and the mixed flag,
    not just the ratio."""
    sector, bench = _adversarial_panel()
    closes = pd.DataFrame({"SECT": sector})
    windows = {"short": 10, "medium": WINDOW, "long": 63}

    snap = rrg.rrg_snapshot(closes.iloc[:cut + 1], bench.iloc[:cut + 1],
                            windows, defaults.RRG_NEUTRAL_BAND)
    rs_full = rrg.rs_line(sector, bench)
    for name, w in windows.items():
        ratio_full = rrg.rs_ratio(rs_full, w)
        mom_full = rrg.rs_momentum(ratio_full, w)
        assert snap.loc["SECT", f"ratio_{name}"] == pytest.approx(ratio_full.iloc[cut])
        assert snap.loc["SECT", f"mom_{name}"] == pytest.approx(mom_full.iloc[cut])
        assert snap.loc["SECT", f"quadrant_{name}"] == rrg.quadrant(
            ratio_full.iloc[cut], mom_full.iloc[cut], defaults.RRG_NEUTRAL_BAND)
    assert snap.loc["SECT", "as_of"] == sector.index[cut]


@pytest.mark.parametrize("cut", CUTS)
def test_rrg_trail_ignores_the_future(cut):
    sector, bench = _adversarial_panel()
    full_rs = rrg.rs_line(sector.iloc[:cut + 1], bench.iloc[:cut + 1])
    trail = rrg.rrg_trail(full_rs, WINDOW, points=6)
    ratio_full = rrg.rs_ratio(rrg.rs_line(sector, bench), WINDOW)
    for date, row in trail.iterrows():
        assert row["ratio"] == pytest.approx(ratio_full.loc[date])


@pytest.mark.parametrize("cut", CUTS)
def test_chaikin_money_flow_at_a_cut_ignores_the_future(cut):
    sector, _ = _adversarial_panel()
    ohlc = _ohlc(sector)
    full = moneyflow.chaikin_money_flow(ohlc, defaults.CMF_PERIOD)
    truncated = moneyflow.chaikin_money_flow(ohlc.iloc[:cut + 1],
                                             defaults.CMF_PERIOD)
    assert full.iloc[cut] == pytest.approx(truncated.iloc[-1])


@pytest.mark.parametrize("cut", CUTS)
def test_delivery_trend_at_a_cut_ignores_the_future(cut):
    idx = _dates(HISTORY + FUTURE)
    deliv = pd.Series(np.linspace(20.0, 60.0, len(idx)), index=idx)
    deliv.iloc[HISTORY:] = 100.0                    # adversarial future
    truncated = moneyflow.delivery_trend(deliv.iloc[:cut + 1],
                                         defaults.DELIVERY_SHORT,
                                         defaults.DELIVERY_LONG)
    window = deliv.iloc[:cut + 1]
    expected = (window.tail(defaults.DELIVERY_SHORT).mean()
                - window.tail(defaults.DELIVERY_LONG).mean())
    assert truncated == pytest.approx(expected)


@pytest.mark.parametrize("cut", CUTS)
def test_growth_excess_returns_at_a_cut_ignore_the_future(cut):
    sector, bench = _adversarial_panel()
    closes = pd.DataFrame({"SECT": sector})
    got = growth.excess_returns(closes.iloc[:cut + 1], bench.iloc[:cut + 1],
                                {"3M": 63})
    s, b = sector.iloc[:cut + 1], bench.iloc[:cut + 1]
    expected = (s.iloc[-1] / s.iloc[-64] - 1.0) - (b.iloc[-1] / b.iloc[-64] - 1.0)
    assert got.loc["SECT", "3M"] == pytest.approx(expected)


def test_pipeline_drill_as_of_matches_a_truncated_pipeline():
    """End-to-end: asking for a past as_of over the full panel must equal
    running the pipeline on data that stops there. This is the slicing the
    review said was never proven."""
    sector, bench = _adversarial_panel()
    cut = 250
    as_of = sector.index[cut]
    sector_sym = defaults.SECTORS["IT"][0]
    names = [f"S{i}" for i in range(8)]
    stocks = {n: sector * (1.0 + 0.01 * i) for i, n in enumerate(names)}
    deliv = pd.DataFrame({n: np.linspace(30.0, 55.0, len(sector))
                          for n in names}, index=sector.index)

    def panel(symbols, *, refresh=False):
        return pd.DataFrame({sector_sym: sector,
                             defaults.BENCHMARK_SYMBOL: bench})

    def panel_cut(symbols, *, refresh=False):
        return panel(symbols).iloc[:cut + 1]

    def ohlc(symbol, *, refresh=False):
        return _ohlc(stocks[symbol.removesuffix(".NS")])

    def ohlc_cut(symbol, *, refresh=False):
        return ohlc(symbol).iloc[:cut + 1]

    common = dict(constituents_fn=lambda sec, refresh=False: names,
                  constituents_asof_fn=lambda sec, d: names,
                  include_delivery=True)

    with_future = pipeline.sector_drill(
        "IT", as_of=as_of, panel_fn=panel, ohlc_fn=ohlc,
        delivery_fn=lambda **k: deliv, **common)
    truncated = pipeline.sector_drill(
        "IT", as_of=as_of, panel_fn=panel_cut, ohlc_fn=ohlc_cut,
        delivery_fn=lambda **k: deliv.iloc[:cut + 1], **common)

    assert not with_future.empty
    assert list(with_future.index) == list(truncated.index)
    for column in ("composite", "ratio_vs_sector", "mom_vs_sector",
                   "ratio_vs_market", "cmf", "deliv_trend"):
        pd.testing.assert_series_equal(with_future[column], truncated[column])
