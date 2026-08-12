"""Market-price router: official NSE indices and Yahoo constituent stocks."""
from __future__ import annotations

import pandas as pd

from config.defaults import INDEX_NAMES_BY_SYMBOL
from data_layer import nse, yahoo


def load_ohlc(symbol: str, *, refresh: bool = False) -> pd.DataFrame:
    if symbol in INDEX_NAMES_BY_SYMBOL:
        return nse.index_ohlc_panel([symbol], refresh=refresh)[symbol]
    if symbol.endswith(".NS"):
        nse_symbol = symbol.removesuffix(".NS")
        return nse.equity_ohlc_panel(
            [nse_symbol], refresh_today=refresh)[nse_symbol]
    return yahoo.load_ohlc(symbol, refresh=refresh)


def load_many_ohlc(symbols: list[str], *, refresh: bool = False,
                   today=None) -> dict[str, pd.DataFrame]:
    """Batch load symbols so shared NSE daily archives are parsed only once."""
    result = {}
    index_symbols = [s for s in symbols if s in INDEX_NAMES_BY_SYMBOL]
    equity_symbols = [s for s in symbols
                      if s not in INDEX_NAMES_BY_SYMBOL and s.endswith(".NS")]
    other_symbols = [s for s in symbols
                     if s not in INDEX_NAMES_BY_SYMBOL and not s.endswith(".NS")]
    if index_symbols:
        result.update(nse.index_ohlc_panel(index_symbols, refresh=refresh,
                                           today=today))
    if equity_symbols:
        nse_symbols = [s.removesuffix(".NS") for s in equity_symbols]
        frames = nse.equity_ohlc_panel(nse_symbols, refresh_today=refresh,
                                       today=today)
        result.update({f"{symbol}.NS": frame for symbol, frame in frames.items()})
    for symbol in other_symbols:
        result[symbol] = yahoo.load_ohlc(symbol, refresh=refresh)
    return result


def close_panel(symbols: list[str], *, refresh: bool = False) -> pd.DataFrame:
    index_symbols = [s for s in symbols if s in INDEX_NAMES_BY_SYMBOL]
    stock_symbols = [s for s in symbols if s not in INDEX_NAMES_BY_SYMBOL]
    panels = []
    if index_symbols:
        panels.append(nse.index_close_panel(index_symbols, refresh=refresh))
    if stock_symbols:
        panels.append(yahoo.close_panel(stock_symbols, refresh=refresh))
    if not panels:
        return pd.DataFrame()
    return pd.concat(panels, axis=1)
