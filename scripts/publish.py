"""Build the publish/ bundle: everything the deployed dashboard shows.

Run daily after `cli.py scan --refresh`:
    venv/bin/python scripts/publish.py
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pipeline                                   # noqa: E402
import publish_store                              # noqa: E402
from config import defaults                       # noqa: E402


def build_bundle(root, *, scan_fn=pipeline.sector_scan,
                 trails_fn=pipeline.sector_trails,
                 drill_fn=pipeline.sector_drill,
                 growth_fn=pipeline.sector_growth,
                 leaders_fn=pipeline.sector_leaders) -> dict:
    scan = scan_fn(refresh=False)
    if scan.attrs.get("stale"):
        raise RuntimeError(
            f"refusing to publish a stale scan: benchmark is "
            f"{scan.attrs.get('benchmark_lag_bdays')} business day(s) behind "
            f"the expected session")
    trails_by_window = {w: trails_fn(window=w) for w in defaults.RRG_WINDOWS}
    drills = {}
    unavailable: dict[str, str] = {}
    for sector in defaults.SECTORS:
        try:
            frame = drill_fn(sector, include_delivery=True)
        except Exception as exc:                  # noqa: BLE001
            print(f"warning: drill {sector} failed: {exc}")
            unavailable[sector] = str(exc)
            continue
        if frame is None or frame.empty:
            unavailable[sector] = "no rankable constituents"
            continue
        drills[sector] = frame
    # Context, not a signal: a leaders failure must not cost the whole bundle.
    try:
        leaders = leaders_fn()
    except Exception as exc:                      # noqa: BLE001
        print(f"warning: leaders column unavailable: {exc}")
        leaders = {}
    publish_store.write_bundle(Path(root), scan, trails_by_window, drills,
                               growth=growth_fn(), unavailable=unavailable,
                               leaders=leaders,
                               leaders_horizon=defaults.LEADERS_HORIZON)
    return publish_store.read_manifest(Path(root))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(defaults.PROJECT_ROOT / "publish"))
    args = parser.parse_args()
    manifest = build_bundle(args.out)
    print(f"published {len(manifest['sectors'])} sectors, "
          f"as of {manifest['as_of']}, to {args.out}")


if __name__ == "__main__":
    main()
