"""Orchestration: wire data layers into engine computations."""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import defaults
from data_layer import nse, yahoo
from engine import moneyflow, rrg, scorer


def _min_history() -> int:
    """Bars needed before the longest window's momentum has a value."""
    longest = max(defaults.RRG_WINDOWS.values())
    return 2 * longest + longest // 2


def sector_scan(*, refresh: bool = False,
                panel_fn=yahoo.close_panel) -> pd.DataFrame:
    sector_syms = {name: ysym for name, (ysym, _) in defaults.SECTORS.items()}
    panel = panel_fn([defaults.BENCHMARK_SYMBOL, *sector_syms.values()],
                     refresh=refresh)
    if defaults.BENCHMARK_SYMBOL not in panel.columns:
        raise RuntimeError("benchmark data unavailable")
    bench = panel[defaults.BENCHMARK_SYMBOL].dropna()
    present = {}
    for name, sym in sector_syms.items():
        if sym not in panel.columns:
            continue
        # Yahoo serves some newer indices as quote-only (one row of history).
        if panel[sym].count() < _min_history():
            print(f"warning: {name} ({sym}) has too little history, dropping")
            continue
        present[name] = sym
    closes = panel[list(present.values())].copy()
    closes.columns = list(present.keys())
    snap = rrg.rrg_snapshot(closes, bench, defaults.RRG_WINDOWS)
    rank_col = f"ratio_{defaults.RANK_WINDOW}"
    mom_col = f"mom_{defaults.RANK_WINDOW}"
    snap["direction"] = np.where(snap[mom_col] >= 100.0,
                                 "accelerating", "decelerating")
    return snap.sort_values(rank_col, ascending=False)


def sector_drill(sector: str, *, top: int = 10, refresh: bool = False,
                 include_delivery: bool = True,
                 panel_fn=yahoo.close_panel, ohlc_fn=yahoo.load_ohlc,
                 constituents_fn=nse.sector_constituents,
                 delivery_fn=nse.delivery_panel) -> pd.DataFrame:
    sector_sym = defaults.SECTORS[sector][0]
    index_panel = panel_fn([sector_sym, defaults.BENCHMARK_SYMBOL],
                           refresh=refresh)
    sector_close = index_panel[sector_sym].dropna()
    bench_close = index_panel[defaults.BENCHMARK_SYMBOL].dropna()
    if len(sector_close) < _min_history():
        print(f"warning: {sector} ({sector_sym}) has too little history to drill")
        return pd.DataFrame()

    deliv = delivery_fn(refresh_today=refresh) if include_delivery else pd.DataFrame()

    w = defaults.RRG_WINDOWS[defaults.RANK_WINDOW]
    rows = {}
    for nse_sym in constituents_fn(sector, refresh=refresh):
        ysym = nse.yahoo_symbol(nse_sym)
        try:
            ohlc = ohlc_fn(ysym, refresh=refresh)
        except yahoo.NoData:
            print(f"warning: no data for {ysym}, skipping")
            continue
        close = ohlc["close"].dropna()
        ratio_sec = rrg.rs_ratio(rrg.rs_line(close, sector_close), w)
        mom_sec = rrg.rs_momentum(ratio_sec, w)
        ratio_mkt = rrg.rs_ratio(rrg.rs_line(close, bench_close), w)
        deliv_series = (deliv[nse_sym] if nse_sym in deliv.columns
                        else pd.Series(dtype=float))
        rows[nse_sym] = {
            "ratio_vs_sector": ratio_sec.iloc[-1] if len(ratio_sec) else np.nan,
            "mom_vs_sector": mom_sec.iloc[-1] if len(mom_sec) else np.nan,
            "ratio_vs_market": ratio_mkt.iloc[-1] if len(ratio_mkt) else np.nan,
            "cmf": moneyflow.chaikin_money_flow(ohlc, defaults.CMF_PERIOD).iloc[-1],
            "deliv_trend": moneyflow.delivery_trend(
                deliv_series, defaults.DELIVERY_SHORT, defaults.DELIVERY_LONG),
            "adtv": moneyflow.adtv(ohlc, defaults.ADTV_WINDOW),
        }
    table = pd.DataFrame.from_dict(rows, orient="index")
    if table.empty:
        return table
    scored = scorer.composite_scores(table, defaults.WEIGHTS,
                                     defaults.LIQUIDITY_MIN_ADTV_INR)
    return scored.head(top)
