"""Plain multi-horizon growth: how far ahead of the market each sector is.

Context, not signal. Nothing scores or ranks off this — it exists so the
question "what has actually been working lately" has a legible answer that
needs no RRG vocabulary.
"""
from __future__ import annotations

import pandas as pd

# Trading days, so 1M/3M/6M/12M are calendar-honest approximations.
HORIZONS = {"1M": 21, "3M": 63, "6M": 126, "12M": 252}


def _window_return(series: pd.Series, bars: int) -> float:
    clean = series.dropna()
    if len(clean) < bars + 1:
        return float("nan")
    return float(clean.iloc[-1] / clean.iloc[-(bars + 1)] - 1.0)


def total_returns(closes: pd.DataFrame,
                  horizons: dict[str, int] | None = None) -> pd.DataFrame:
    horizons = horizons or HORIZONS
    return pd.DataFrame(
        {label: {name: _window_return(closes[name], bars)
                 for name in closes.columns}
         for label, bars in horizons.items()},
        columns=list(horizons))


def benchmark_returns(benchmark: pd.Series,
                      horizons: dict[str, int] | None = None) -> pd.Series:
    horizons = horizons or HORIZONS
    return pd.Series({label: _window_return(benchmark, bars)
                      for label, bars in horizons.items()},
                     index=list(horizons))


def top_movers(excess: pd.DataFrame, members: dict[str, list[str]],
               horizon: str, top: int = 3) -> dict[str, list[tuple[str, float]]]:
    """Per sector, the current constituents with the largest excess return.

    `excess` is stock-level, built by `excess_returns` against the same
    benchmark the sector rows use. These are not contribution figures: without
    point-in-time index weights they cannot say which stocks "carried" a
    cap-weighted sector return.

    Membership decides the cohort, never the price panel: a symbol priced but
    absent from a sector's list must not be attributed to it, and a sector
    whose members are entirely unpriced yields nothing rather than a short
    list drawn from whatever survived.
    """
    if excess.empty or horizon not in excess.columns:
        return {}
    column = excess[horizon]
    out: dict[str, list[tuple[str, float]]] = {}
    for sector, symbols in members.items():
        known = [s for s in symbols if s in column.index]
        if not known:
            continue
        ranked = column.loc[known].dropna().sort_values(ascending=False)
        if ranked.empty:
            continue
        out[sector] = [(name, float(value))
                       for name, value in ranked.head(top).items()]
    return out


def excess_returns(closes: pd.DataFrame, benchmark: pd.Series,
                   horizons: dict[str, int] | None = None) -> pd.DataFrame:
    """Sector minus benchmark return over identical benchmark-session dates.

    The horizon is defined by the benchmark calendar.  Computing each series
    after ``dropna`` can move a sector's start date backwards when it has one
    missing observation, while leaving the benchmark's start date unchanged.
    That subtracts returns from different intervals and can manufacture excess
    return.  Only the two exact endpoint prices are required for a simple
    holding-period return; missing intermediate observations do not change it.
    """
    horizons = horizons or HORIZONS
    bench = benchmark.dropna().sort_index()
    out = pd.DataFrame(index=closes.columns, columns=list(horizons), dtype=float)
    for label, bars in horizons.items():
        if len(bench) < bars + 1:
            continue
        start, end = bench.index[-(bars + 1)], bench.index[-1]
        bench_ret = float(bench.loc[end] / bench.loc[start] - 1.0)
        for name in closes.columns:
            series = closes[name]
            if start not in series.index or end not in series.index:
                continue
            first, last = series.loc[start], series.loc[end]
            if pd.isna(first) or pd.isna(last):
                continue
            out.loc[name, label] = float(last / first - 1.0) - bench_ret
    return out
