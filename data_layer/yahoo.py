"""Yahoo Finance OHLCV with a per-symbol CSV cache."""
from __future__ import annotations

import re
import time
from pathlib import Path

import pandas as pd

from data_layer import atomic

from config.defaults import (HISTORY_PERIOD, INDEX_NAMES_BY_SYMBOL,
                             LEGACY_OHLC_DIR, OHLC_DIR, YAHOO_FETCH_RETRIES,
                             YAHOO_RETRY_SLEEP)


class NoData(Exception):
    """Symbol returned no rows."""


COLUMNS = ["open", "high", "low", "close", "volume"]
PRICE_COLUMNS = ["open", "high", "low", "close"]


def cache_path(symbol: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", symbol)
    return Path(OHLC_DIR) / f"{safe}.csv"


def split_adjust_prices(df: pd.DataFrame) -> pd.DataFrame:
    """Adjust OHLC for splits, but not dividends.

    NSE sector and benchmark series are price indices. Yahoo's normal
    ``auto_adjust`` also reinvests dividends for stocks, which makes their RS
    incomparable with a price index. Raw prices avoid that mismatch but create
    false jumps at splits, so only split factors are applied here. ``raw_close``
    is retained for traded-value/liquidity calculations.
    """
    out = df.rename(columns=str.lower).copy()
    out["raw_close"] = out["close"]
    splits = pd.to_numeric(
        out.get("stock splits", pd.Series(0.0, index=out.index)),
        errors="coerce",
    ).fillna(0.0)
    events = splits.where(splits > 0, 1.0)
    future_factor = events.shift(-1, fill_value=1.0).iloc[::-1].cumprod().iloc[::-1]
    for column in PRICE_COLUMNS:
        out[column] = pd.to_numeric(out[column], errors="coerce") / future_factor
    return out[[*COLUMNS, "raw_close"]]


def fetch_history(symbol: str) -> pd.DataFrame:
    import yfinance as yf

    df = yf.Ticker(symbol).history(period=HISTORY_PERIOD, interval="1d",
                                   auto_adjust=False, actions=True,
                                   timeout=10, raise_errors=True)
    if df is None or df.empty:
        return pd.DataFrame()
    df = split_adjust_prices(df)
    df.index = pd.DatetimeIndex(df.index).tz_localize(None).normalize()
    return df


def load_ohlc(symbol: str, *, refresh: bool = False,
              fetcher=fetch_history) -> pd.DataFrame:
    path = cache_path(symbol)
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True)
    # Auto-adjustment does not alter price-index series. Reuse the pre-v2 index
    # cache safely; adjusted constituent caches are intentionally never migrated.
    legacy = Path(LEGACY_OHLC_DIR) / path.name
    if not refresh and symbol in INDEX_NAMES_BY_SYMBOL and legacy.exists():
        df = pd.read_csv(legacy, index_col=0, parse_dates=True)
        if "raw_close" not in df:
            df["raw_close"] = df["close"]
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic.write_frame(path, df)
        return pd.read_csv(path, index_col=0, parse_dates=True)
    df = None
    last_error = None
    for attempt in range(YAHOO_FETCH_RETRIES):
        try:
            df = fetcher(symbol)
            if df is not None and not df.empty:
                break
            last_error = "empty response"
        except Exception as exc:  # network/provider failures are symbol-local
            last_error = exc
        if attempt + 1 < YAHOO_FETCH_RETRIES:
            time.sleep(YAHOO_RETRY_SLEEP)
    if df is None or df.empty:
        if path.exists():
            print(f"warning: refresh failed for {symbol} ({last_error}); using cached data")
            return pd.read_csv(path, index_col=0, parse_dates=True)
        raise NoData(f"{symbol}: {last_error}")
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic.write_frame(path, df)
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
