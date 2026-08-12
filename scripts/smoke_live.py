"""Live smoke test: verify every configured symbol and endpoint resolves.

Run: venv/bin/python scripts/smoke_live.py
Network required. Not part of the pytest suite.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import defaults               # noqa: E402
from data_layer import market, nse        # noqa: E402


def main():
    failures = []
    syms = {"NIFTY500 (benchmark)": defaults.BENCHMARK_SYMBOL}
    syms.update({name: y for name, (y, _) in defaults.SECTORS.items()})
    try:
        panel = market.close_panel(list(syms.values()), refresh=True)
    except Exception as exc:                 # noqa: BLE001
        print(f"official index archive FAIL {exc}", flush=True)
        panel = None
    for name, sym in syms.items():
        if panel is None or sym not in panel or panel[sym].dropna().empty:
            status = "FAIL empty"
            failures.append(name)
        else:
            series = panel[sym].dropna()
            status = f"OK   {len(series):4d} rows, last {series.index[-1].date()}"
        print(f"{name:22s} {sym:24s} {status}", flush=True)
    for name in defaults.SECTORS:
        try:
            n = len(nse.sector_constituents(name))
            print(f"constituents {name:18s} OK {n:3d} symbols", flush=True)
        except Exception as exc:            # noqa: BLE001
            print(f"constituents {name:18s} FAIL {exc}", flush=True)
            failures.append(f"constituents:{name}")
    try:
        reliance = nse.equity_ohlc_panel(["RELIANCE"], days=5,
                                         refresh_today=True)["RELIANCE"]
        print(f"security bhavcopy      RELIANCE                 OK {len(reliance):3d} rows",
              flush=True)
    except Exception as exc:                 # noqa: BLE001
        print(f"security bhavcopy      RELIANCE                 FAIL {exc}", flush=True)
        failures.append("security-bhavcopy")
    print("\nFAILURES:", failures or "none")


if __name__ == "__main__":
    main()
