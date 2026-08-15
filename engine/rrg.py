"""RRG (Relative Rotation Graph) math. Pure functions, no I/O.

Open recreation of JdK RS-Ratio / RS-Momentum: trailing z-score of the RS
line rescaled around 100, and trailing z-score of the ratio's rate of change.
All windows trailing-only — no look-ahead.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def rs_line(asset: pd.Series, benchmark: pd.Series) -> pd.Series:
    aligned = pd.concat([asset, benchmark], axis=1, join="inner").dropna()
    return 100.0 * aligned.iloc[:, 0] / aligned.iloc[:, 1]


def _zscore100(series: pd.Series, window: int) -> pd.Series:
    mean = series.rolling(window).mean()
    std = series.rolling(window).std(ddof=0)
    z = (series - mean) / std.where(std > 0)
    z = z.mask(std.eq(0.0), 0.0)      # zero dispersion -> exactly on centerline
    return 100.0 + z


def rs_ratio(rs: pd.Series, window: int) -> pd.Series:
    return _zscore100(rs, window)


def rs_momentum(ratio: pd.Series, window: int, roc_period: int | None = None) -> pd.Series:
    if roc_period is None:
        roc_period = max(1, window // 2)
    roc = 100.0 * (ratio / ratio.shift(roc_period) - 1.0)
    return _zscore100(roc, window)


def quadrant(ratio: float, momentum: float, neutral_band: float = 0.0) -> str:
    if pd.isna(ratio) or pd.isna(momentum):
        return "N/A"
    if (abs(ratio - 100.0) <= neutral_band
            or abs(momentum - 100.0) <= neutral_band):
        return "Neutral"
    if ratio > 100.0 and momentum > 100.0:
        return "Leading"
    if ratio > 100.0:
        return "Weakening"
    if momentum > 100.0:
        return "Improving"
    return "Lagging"


def rrg_snapshot(closes: pd.DataFrame, benchmark: pd.Series,
                 windows: dict[str, int], neutral_band: float = 0.0) -> pd.DataFrame:
    rows = {}
    ordered_windows = sorted(windows, key=windows.get)
    w_short = ordered_windows[0]
    w_medium = ordered_windows[1] if len(ordered_windows) > 1 else w_short
    for col in closes.columns:
        rs = rs_line(closes[col].dropna(), benchmark)
        row: dict[str, object] = {}
        for name, w in windows.items():
            ratio = rs_ratio(rs, w)
            mom = rs_momentum(ratio, w)
            r, m = (ratio.iloc[-1], mom.iloc[-1]) if len(rs) else (np.nan, np.nan)
            row[f"ratio_{name}"] = r
            row[f"mom_{name}"] = m
            row[f"quadrant_{name}"] = quadrant(r, m, neutral_band)
        rs_s = row[f"ratio_{w_short}"]
        rs_m = row[f"ratio_{w_medium}"]
        row["mixed"] = (not pd.isna(rs_s) and not pd.isna(rs_m)
                        and (rs_s - 100.0) * (rs_m - 100.0) < 0)
        row["mixed_pair"] = f"{w_short}/{w_medium}"
        row["as_of"] = rs.index[-1] if len(rs) else pd.NaT
        rows[col] = row
    return pd.DataFrame.from_dict(rows, orient="index")


def rrg_trail(rs: pd.Series, window: int, points: int = 6,
              step: int = 5) -> pd.DataFrame:
    """The last `points` RRG positions, sampled every `step` bars.

    Same trailing-only series the snapshot reads its final value from, so a
    trail can never show a position the snapshot would not have shown on that
    date.
    """
    ratio = rs_ratio(rs, window)
    mom = rs_momentum(ratio, window)
    frame = pd.DataFrame({"ratio": ratio, "mom": mom}).dropna()
    if frame.empty:
        return pd.DataFrame(columns=["ratio", "mom"])
    sampled = frame.iloc[::-1].iloc[::step].iloc[::-1]   # keep the last bar exactly
    return sampled.tail(points)
