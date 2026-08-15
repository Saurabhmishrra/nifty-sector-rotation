"""Walk-forward sanity check of the sector rotation signal.

At each rebalance date t (every `hold` bars), compute the RRG snapshot using
data up to t ONLY, enter on a later bar (t+1 by default), hold the Leading
sectors equal-weight, deduct estimated round-trip costs, and compare with the
benchmark over the identical entry/exit interval. No-signal periods hold cash.

Run: venv/bin/python scripts/validate.py [--window medium] [--hold 21]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np                        # noqa: E402
import pandas as pd                       # noqa: E402

from config import defaults               # noqa: E402
from data_layer import nse, yahoo         # noqa: E402
from engine import rrg                    # noqa: E402


def resample_weekly(closes: pd.DataFrame,
                    bench: pd.Series) -> tuple[pd.DataFrame, pd.Series]:
    """Last daily close per calendar week (W-FRI), no forward fill.

    Weekly bars add no information — they are the same closes, subsampled —
    but the z-score estimator on weekly bars ignores daily-frequency noise,
    which is the classic-RRG behaviour this arm exists to test.

    Bars keep the date of the week's actual last trading day — pandas'
    resample would label a partial final week with its future Friday, and a
    signal stamped with a date that hasn't happened yet is a lie.
    """
    idx = bench.index
    week_last = idx.to_series().groupby(idx.to_period("W-FRI")).max()
    w_bench = bench.loc[week_last.values]
    w_closes = closes.reindex(w_bench.index)
    return w_closes, w_bench


def t_stat(excess: np.ndarray) -> float:
    """Naive one-sample t vs zero. Overlap-free by construction (disjoint
    holds), so no Newey-West needed."""
    if len(excess) < 2:
        return float("nan")
    sd = excess.std(ddof=1)
    if sd == 0:
        return float("nan")
    return float(excess.mean() / (sd / np.sqrt(len(excess))))


def walk_forward(closes: pd.DataFrame, bench: pd.Series, window_name: str,
                 window: int, hold: int, *, entry_lag: int = 1,
                 cost_bps: float = 0.0) -> tuple[pd.DataFrame, dict]:
    """One row per rebalance: date, n_leading, basket and benchmark returns.

    A rebalance with no Leading sector is retained as a cash period. A selected
    index must have both entry and exit prices; periods with an incomplete exit
    basket are reported and excluded rather than being reweighted using future
    data availability.
    """
    warmup = 3 * window + 10
    rows = []
    if entry_lag < 1:
        raise ValueError("entry_lag must be at least one bar for an EOD signal")
    if hold < 1 or cost_bps < 0:
        raise ValueError("hold must be positive and cost_bps non-negative")
    skipped = {"no_leading": 0, "no_priced_entry": 0,
               "incomplete_forward": 0, "dropped_stale_signals": 0,
               "no_eligible_universe": 0}
    for t in range(warmup, len(bench) - hold - entry_lag, hold):
        # Restrict the universe BEFORE classifying, not after. rs_line drops
        # missing observations, so either a missing signal close or an interior
        # source hole silently stretches the rolling window. Both would produce
        # a classification the live pipeline correctly refuses.
        signal_date = bench.index[t]
        signal_prices = closes.loc[signal_date]
        priced_at_signal = signal_prices.notna()
        required_history = 2 * window + window // 2
        expected = bench.index[:t + 1][-required_history:]
        complete_history = closes.reindex(expected).notna().all(axis=0)
        eligible_mask = priced_at_signal & complete_history
        eligible = closes.columns[eligible_mask]
        n_unpriced_signal = int((~priced_at_signal).sum())
        n_incomplete_history = int((priced_at_signal & ~complete_history).sum())
        if eligible.empty:
            skipped["no_eligible_universe"] += 1
            continue
        snap = rrg.rrg_snapshot(closes.loc[:signal_date, eligible],
                                bench.loc[:signal_date],
                                {window_name: window},
                                defaults.RRG_NEUTRAL_BAND)
        leading = snap[snap[f"quadrant_{window_name}"] == "Leading"].index
        n_signals = len(leading)
        n_dropped = int((~eligible_mask).sum())
        entry = t + entry_lag
        exit_ = entry + hold
        benchmark_return = float(bench.iloc[exit_] / bench.iloc[entry] - 1.0)
        skipped["dropped_stale_signals"] += n_dropped
        if leading.empty:
            skipped["no_leading"] += 1
            rows.append({
                "date": bench.index[t], "entry_date": bench.index[entry],
                "exit_date": bench.index[exit_], "n_signals": n_signals,
                "n_selected": 0, "n_dropped_stale": n_dropped,
                "n_unpriced_signal": n_unpriced_signal,
                "n_incomplete_history": n_incomplete_history,
                "signal_coverage": len(eligible) / len(closes.columns),
                "n_leading": 0, "basket": 0.0,
                "benchmark": benchmark_return, "status": "cash",
            })
            continue
        entry_prices = closes.iloc[entry][leading]
        tradable = entry_prices.dropna().index
        if tradable.empty:
            skipped["no_priced_entry"] += 1
            continue
        exit_prices = closes.iloc[exit_][tradable]
        if exit_prices.isna().any():
            skipped["incomplete_forward"] += 1
            continue
        fwd = exit_prices / entry_prices[tradable] - 1.0
        rows.append({
            "date": bench.index[t],
            "entry_date": bench.index[entry],
            "exit_date": bench.index[exit_],
            "n_signals": n_signals,
            "n_selected": len(tradable),
            "n_dropped_stale": n_dropped,
            "n_unpriced_signal": n_unpriced_signal,
            "n_incomplete_history": n_incomplete_history,
            "signal_coverage": len(eligible) / len(closes.columns),
            "held": ",".join(map(str, tradable)),
            "n_leading": len(fwd),
            "basket": float(fwd.mean() - cost_bps / 10_000.0),
            "benchmark": benchmark_return,
            "status": "invested",
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        out["excess"] = out["basket"] - out["benchmark"]
    return out, skipped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--window", default=defaults.RANK_WINDOW,
                        choices=list(defaults.RRG_WINDOWS))
    parser.add_argument("--hold", type=int, default=21,
                        help="hold in bars: days normally, weeks with --weekly")
    parser.add_argument("--weekly", action="store_true",
                        help="classic-RRG arm: W-FRI bars, 13-bar window")
    parser.add_argument("--weekly-window", type=int, default=13)
    parser.add_argument("--start", default=None,
                        help="ISO date: restrict history (for OOS splits)")
    parser.add_argument("--end", default=None,
                        help="ISO date: restrict history (for OOS splits)")
    parser.add_argument("--entry-lag", type=int, default=1)
    parser.add_argument("--cost-bps", type=float,
                        default=defaults.VALIDATION_COST_BPS)
    args = parser.parse_args()

    sector_syms = {n: y for n, (y, _) in defaults.SECTORS.items()}
    panel = yahoo.close_panel([defaults.BENCHMARK_SYMBOL,
                               *sector_syms.values()])
    official = nse.index_close_panel([defaults.BENCHMARK_SYMBOL,
                                      *sector_syms.values()])
    for symbol in official:
        if symbol in panel:
            panel[symbol] = panel[symbol].combine_first(official[symbol])
        else:
            panel[symbol] = official[symbol]
    bench = panel[defaults.BENCHMARK_SYMBOL].dropna()
    if args.weekly:
        window_name, window = "weekly", args.weekly_window
        bar = "weekly bars"
    else:
        window_name, window = args.window, defaults.RRG_WINDOWS[args.window]
        bar = "daily bars"
    min_history = (2 * window + window // 2) * (5 if args.weekly else 1)
    usable = {n: s for n, s in sector_syms.items()
              if s in panel.columns and panel[s].count() >= min_history}
    closes = panel[list(usable.values())].copy()
    closes.columns = list(usable.keys())
    closes, bench = closes.align(bench, join="inner", axis=0)
    if args.start:
        mask = bench.index >= pd.Timestamp(args.start)
        closes, bench = closes.loc[mask], bench.loc[mask]
    if args.end:
        mask = bench.index <= pd.Timestamp(args.end)
        closes, bench = closes.loc[mask], bench.loc[mask]
    if args.weekly:
        closes, bench = resample_weekly(closes, bench)

    results, skipped = walk_forward(closes, bench, window_name, window,
                                    args.hold, entry_lag=args.entry_lag,
                                    cost_bps=args.cost_bps)

    if results.empty:
        print("No rebalances with a Leading sector — not enough history?")
        return
    ex = results["excess"].to_numpy()
    assert np.isfinite(ex).all(), "non-finite excess leaked into the results"
    print(f"sectors={len(usable)} window={window_name}({window} {bar}) "
          f"hold={args.hold} rebalances={len(ex)} "
          f"entry_lag={args.entry_lag} cost={args.cost_bps:g}bps "
          f"history={bench.index[0].date()}..{bench.index[-1].date()}")
    print(f"mean excess per period: {ex.mean():+.4%}")
    print(f"median excess:          {np.median(ex):+.4%}")
    print(f"t-stat (naive, vs 0):   {t_stat(ex):+.2f}")
    print(f"hit rate vs benchmark:  {(ex > 0).mean():.0%}")
    print(f"best / worst period:    {ex.max():+.4%} / {ex.min():+.4%}")
    print(f"mean sectors held:      {results['n_leading'].mean():.1f}")
    print(f"cash rebalances:        {skipped['no_leading']} with no Leading sector")
    print(f"excluded rebalances:    {skipped['no_priced_entry']} with no priced entry, "
          f"{skipped['incomplete_forward']} with an incomplete exit basket")
    print(f"ineligible at signal:   {skipped['dropped_stale_signals']} sector-dates "
          f"excluded before classification (missing close or recent history)")
    print(f"min signal coverage:    {results['signal_coverage'].min():.0%} "
          f"of the universe priced at a rebalance")


if __name__ == "__main__":
    main()
