"""Live smoke test: verify every configured symbol and endpoint resolves.

Run: venv/bin/python scripts/smoke_live.py
Network required. Not part of the pytest suite.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import defaults               # noqa: E402
from data_layer import nse, yahoo         # noqa: E402


def main():
    failures = []
    syms = {"NIFTY500 (benchmark)": defaults.BENCHMARK_SYMBOL}
    syms.update({name: y for name, (y, _) in defaults.SECTORS.items()})
    for name, sym in syms.items():
        try:
            df = yahoo.fetch_history(sym)
            if df is None or df.empty:
                status = "FAIL empty"
                failures.append(name)
            else:
                status = f"OK   {len(df):4d} rows, last {df.index[-1].date()}"
                if len(df) < 200:
                    status += "  (SHORT HISTORY)"
        except Exception as exc:            # noqa: BLE001
            status = f"FAIL {exc}"
            failures.append(name)
        print(f"{name:22s} {sym:24s} {status}", flush=True)
    for name in defaults.SECTORS:
        try:
            n = len(nse.sector_constituents(name))
            print(f"constituents {name:18s} OK {n:3d} symbols", flush=True)
        except Exception as exc:            # noqa: BLE001
            print(f"constituents {name:18s} FAIL {exc}", flush=True)
            failures.append(f"constituents:{name}")
    print("\nFAILURES:", failures or "none")


if __name__ == "__main__":
    main()
