"""Yahoo Finance OHLCV with a per-symbol CSV cache."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from config.defaults import HISTORY_PERIOD, OHLC_DIR


class NoData(Exception):
    """Symbol returned no rows."""


COLUMNS = ["open", "high", "low", "close", "volume"]


def cache_path(symbol: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", symbol)
    return Path(OHLC_DIR) / f"{safe}.csv"


def fetch_history(symbol: str) -> pd.DataFrame:
    import yfinance as yf

    df = yf.Ticker(symbol).history(period=HISTORY_PERIOD, interval="1d",
                                   auto_adjust=True)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.rename(columns=str.lower)[COLUMNS]
    df.index = pd.DatetimeIndex(df.index).tz_localize(None).normalize()
    return df


def load_ohlc(symbol: str, *, refresh: bool = False,
              fetcher=fetch_history) -> pd.DataFrame:
    path = cache_path(symbol)
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True)
    df = fetcher(symbol)
    if df is None or df.empty:
        raise NoData(symbol)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path)
    # re-read so the first load and every cached load return identical frames
    return pd.read_csv(path, index_col=0, parse_dates=True)


def close_panel(symbols: list[str], *, refresh: bool = False,
                loader=load_ohlc) -> pd.DataFrame:
    closes = {}
    for sym in symbols:
        try:
            closes[sym] = loader(sym, refresh=refresh)["close"]
        except NoData:
            print(f"warning: no data for {sym}, dropping")
    return pd.DataFrame(closes)
