"""Point-in-time walk-forward validation of the stock composite ranking.

This validator never applies today's constituent list to the past. Daily
``scan --refresh`` runs create immutable membership snapshots; validation can
start only once a snapshot exists before a signal date and a later exit price
exists. That refusal is intentional protection against survivorship bias.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np                         # noqa: E402
import pandas as pd                        # noqa: E402

import pipeline                            # noqa: E402
from config import defaults                # noqa: E402
from data_layer import market, nse          # noqa: E402


def walk_forward_rankings(rankings: dict[pd.Timestamp, list[str]],
                          stock_closes: pd.DataFrame,
                          sector: pd.Series, market_index: pd.Series,
                          hold: int, *, entry_lag: int = 1,
                          cost_bps: float = 0.0) -> tuple[pd.DataFrame, dict]:
    """Evaluate already point-in-time rankings on later entry/exit bars."""
    if entry_lag < 1 or hold < 1 or cost_bps < 0:
        raise ValueError("entry_lag/hold must be positive and costs non-negative")
    refs = pd.concat({"sector": sector, "market": market_index}, axis=1).dropna()
    rows = []
    skipped = {"no_forward_window": 0, "no_priced_entry": 0,
               "incomplete_exit": 0, "empty_ranking": 0}
    for signal_date, picks in sorted(rankings.items()):
        signal_date = pd.Timestamp(signal_date)
        if signal_date not in refs.index:
            skipped["no_forward_window"] += 1
            continue
        signal_pos = refs.index.get_loc(signal_date)
        if not isinstance(signal_pos, (int, np.integer)):
            raise ValueError("reference index must be unique")
        entry_pos = signal_pos + entry_lag
        exit_pos = entry_pos + hold
        if exit_pos >= len(refs):
            skipped["no_forward_window"] += 1
            continue
        if not picks:
            skipped["empty_ranking"] += 1
            continue
        entry_date, exit_date = refs.index[entry_pos], refs.index[exit_pos]
        available = [s for s in picks if s in stock_closes.columns
                     and entry_date in stock_closes.index
                     and pd.notna(stock_closes.at[entry_date, s])]
        if not available:
            skipped["no_priced_entry"] += 1
            continue
        exits = stock_closes.reindex(index=[exit_date], columns=available).iloc[0]
        if exits.isna().any():
            skipped["incomplete_exit"] += 1
            continue
        entries = stock_closes.loc[entry_date, available]
        basket = float((exits / entries - 1.0).mean() - cost_bps / 10_000.0)
        sector_return = float(refs.at[exit_date, "sector"]
                              / refs.at[entry_date, "sector"] - 1.0)
        market_return = float(refs.at[exit_date, "market"]
                              / refs.at[entry_date, "market"] - 1.0)
        rows.append({
            "signal_date": signal_date, "entry_date": entry_date,
            "exit_date": exit_date, "n_stocks": len(available),
            "basket": basket, "sector": sector_return, "market": market_return,
            "excess_sector": basket - sector_return,
            "excess_market": basket - market_return,
        })
    return pd.DataFrame(rows), skipped


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("sector", choices=sorted(defaults.SECTORS))
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--hold", type=int, default=21)
    parser.add_argument("--rebalance", type=int, default=21)
    parser.add_argument("--entry-lag", type=int, default=1)
    parser.add_argument("--cost-bps", type=float,
                        default=defaults.VALIDATION_COST_BPS)
    parser.add_argument("--weights", nargs=3, type=float,
                        default=[defaults.WEIGHTS["rs"],
                                 defaults.WEIGHTS["momentum"],
                                 defaults.WEIGHTS["moneyflow"]],
                        metavar=("RS", "MOM", "FLOW"))
    parser.add_argument("--no-delivery", action="store_true")
    args = parser.parse_args(argv)
    weights = dict(zip(("rs", "momentum", "moneyflow"), args.weights))

    snapshot_dates = nse.constituent_snapshot_dates(args.sector)
    if not snapshot_dates:
        print("No constituent snapshots. Run `cli.py scan --refresh` daily first.")
        return 2

    sector_symbol = defaults.SECTORS[args.sector][0]
    index_panel = market.close_panel([sector_symbol, defaults.BENCHMARK_SYMBOL])
    index_panel = index_panel.dropna()
    rankings = {}
    start = max(snapshot_dates[0], index_panel.index[0])
    candidates = index_panel.index[index_panel.index >= start][::args.rebalance]
    for signal_date in candidates:
        if signal_date >= index_panel.index[-1]:
            continue
        try:
            scored = pipeline.sector_drill(
                args.sector, top=args.top, as_of=signal_date,
                include_delivery=not args.no_delivery, weights=weights)
        except nse.NoConstituentSnapshot:
            continue
        rankings[signal_date] = list(scored.index)

    symbols = sorted({symbol for picks in rankings.values() for symbol in picks})
    if not symbols:
        print("No point-in-time rankings were eligible with the available snapshots/data.")
        return 2
    ysymbols = [nse.yahoo_symbol(s) for s in symbols]
    frames = market.load_many_ohlc(ysymbols, today=index_panel.index[-1])
    stock_panel = pd.DataFrame({
        symbol.removesuffix(".NS"): frame["close"]
        for symbol, frame in frames.items() if not frame.empty
    })
    results, skipped = walk_forward_rankings(
        rankings, stock_panel, index_panel[sector_symbol],
        index_panel[defaults.BENCHMARK_SYMBOL], args.hold,
        entry_lag=args.entry_lag, cost_bps=args.cost_bps)
    if results.empty:
        print("No completed forward periods yet. Continue collecting daily snapshots.")
        print("skipped:", skipped)
        return 2
    for column in ("excess_sector", "excess_market"):
        values = results[column].to_numpy()
        print(f"{column}: mean={values.mean():+.4%} median={np.median(values):+.4%} "
              f"hit={(values > 0).mean():.0%}")
    print(f"periods={len(results)} mean_stocks={results['n_stocks'].mean():.1f} "
          f"weights={weights} skipped={skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
