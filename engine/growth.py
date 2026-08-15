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


def excess_returns(closes: pd.DataFrame, benchmark: pd.Series,
                   horizons: dict[str, int] | None = None) -> pd.DataFrame:
    horizons = horizons or HORIZONS
    aligned = closes.join(benchmark.rename("__bench__"), how="inner")
    bench = aligned["__bench__"]
    assets = aligned.drop(columns="__bench__")
    total = total_returns(assets, horizons)
    bench_ret = benchmark_returns(bench, horizons)
    return total.sub(bench_ret, axis=1)
