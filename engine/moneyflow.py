"""Money-flow confirmation metrics. Pure functions, no I/O."""
from __future__ import annotations

import numpy as np
import pandas as pd


def chaikin_money_flow(ohlc: pd.DataFrame, period: int = 20) -> pd.Series:
    high, low, close, vol = ohlc["high"], ohlc["low"], ohlc["close"], ohlc["volume"]
    rng = (high - low)
    mfm = ((close - low) - (high - close)) / rng.where(rng > 0)
    mfm = mfm.mask(rng.eq(0.0), 0.0)
    mfv = mfm * vol
    return mfv.rolling(period).sum() / vol.rolling(period).sum()


def delivery_trend(deliv_pct: pd.Series, short: int = 5, long: int = 20) -> float:
    clean = deliv_pct.dropna()
    if len(clean) < long:
        return float("nan")
    return float(clean.tail(short).mean() - clean.tail(long).mean())


def confirmation_flag(cmf_last: float, deliv_trend_value: float) -> str:
    if pd.isna(deliv_trend_value):
        return "N/A"
    cmf_ok = not pd.isna(cmf_last) and cmf_last > 0
    deliv_ok = deliv_trend_value > 0
    if cmf_ok and deliv_ok:
        return "CONFIRMED"
    if cmf_ok or deliv_ok:
        return "PARTIAL"
    return "WEAK"


def adtv(ohlc: pd.DataFrame, window: int = 20) -> float:
    # Split-adjusted close is right for RS; actual close is right for rupee
    # turnover. Synthetic/test frames may not carry raw_close.
    price = ohlc["raw_close"] if "raw_close" in ohlc else ohlc["close"]
    traded_value = (price * ohlc["volume"]).rolling(window).mean()
    return float(traded_value.iloc[-1]) if len(traded_value) else float("nan")
