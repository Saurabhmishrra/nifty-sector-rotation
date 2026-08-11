"""Walk-forward sanity check of the sector rotation signal.

At each rebalance date t (every `hold` bars), compute the RRG snapshot using
data up to t ONLY (truncation => no look-ahead, proven by the engine's
truncation-invariance test), go long the Leading sectors equal-weight, and
compare the forward `hold`-bar return vs the benchmark.

Run: venv/bin/python scripts/validate.py [--window medium] [--hold 21]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np                        # noqa: E402
import pandas as pd                       # noqa: E402

from config import defaults               # noqa: E402
from data_layer import yahoo              # noqa: E402
from engine import rrg                    # noqa: E402


def walk_forward(closes: pd.DataFrame, bench: pd.Series, window_name: str,
                 window: int, hold: int) -> tuple[pd.DataFrame, dict]:
    """One row per rebalance: date, n_leading, basket and benchmark returns.

    Returns (results, skipped) — a rebalance is skipped when no sector is
    Leading, or when none of the Leading sectors has a priced forward bar
    (early dates where an index had not started trading yet). Skips are
    counted, never silently folded into the averages.
    """
    warmup = 3 * window + 10
    rows = []
    skipped = {"no_leading": 0, "no_priced_forward": 0}
    for t in range(warmup, len(bench) - hold, hold):
        snap = rrg.rrg_snapshot(closes.iloc[:t + 1], bench.iloc[:t + 1],
                                {window_name: window})
        leading = snap[snap[f"quadrant_{window_name}"] == "Leading"].index
        if leading.empty:
            skipped["no_leading"] += 1
            continue
        fwd = (closes.iloc[t + hold] / closes.iloc[t] - 1.0)[leading].dropna()
        if fwd.empty:
            skipped["no_priced_forward"] += 1
            continue
        rows.append({
            "date": bench.index[t],
            "n_leading": len(fwd),
            "basket": float(fwd.mean()),
            "benchmark": float(bench.iloc[t + hold] / bench.iloc[t] - 1.0),
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        out["excess"] = out["basket"] - out["benchmark"]
    return out, skipped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--window", default=defaults.RANK_WINDOW,
                        choices=list(defaults.RRG_WINDOWS))
    parser.add_argument("--hold", type=int, default=21)
    args = parser.parse_args()

    sector_syms = {n: y for n, (y, _) in defaults.SECTORS.items()}
    panel = yahoo.close_panel([defaults.BENCHMARK_SYMBOL,
                               *sector_syms.values()])
    bench = panel[defaults.BENCHMARK_SYMBOL].dropna()
    usable = {n: s for n, s in sector_syms.items()
              if s in panel.columns and panel[s].count() >= len(bench) // 2}
    closes = panel[list(usable.values())].copy()
    closes.columns = list(usable.keys())
    closes, bench = closes.align(bench, join="inner", axis=0)

    window = defaults.RRG_WINDOWS[args.window]
    results, skipped = walk_forward(closes, bench, args.window, window,
                                    args.hold)

    if results.empty:
        print("No rebalances with a Leading sector — not enough history?")
        return
    ex = results["excess"].to_numpy()
    assert np.isfinite(ex).all(), "non-finite excess leaked into the results"
    print(f"sectors={len(usable)} window={args.window}({window}) "
          f"hold={args.hold} rebalances={len(ex)} "
          f"history={bench.index[0].date()}..{bench.index[-1].date()}")
    print(f"mean excess per period: {ex.mean():+.4%}")
    print(f"median excess:          {np.median(ex):+.4%}")
    print(f"hit rate vs benchmark:  {(ex > 0).mean():.0%}")
    print(f"best / worst period:    {ex.max():+.4%} / {ex.min():+.4%}")
    print(f"mean sectors held:      {results['n_leading'].mean():.1f}")
    print(f"skipped rebalances:     {skipped['no_leading']} with no Leading "
          f"sector, {skipped['no_priced_forward']} with no priced forward bar")


if __name__ == "__main__":
    main()
