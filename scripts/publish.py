"""Build the publish/ bundle: everything the deployed dashboard shows.

Run daily after `cli.py scan --refresh`:
    venv/bin/python scripts/publish.py
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pipeline                                   # noqa: E402
import publish_store                              # noqa: E402
from config import defaults                       # noqa: E402
from data_layer import atomic                     # noqa: E402


def bundle_root(root, universe_key: str) -> Path:
    root = Path(root)
    return root if universe_key == defaults.DEFAULT_UNIVERSE else root / universe_key


def build_bundle(root, *, universe_key: str = defaults.DEFAULT_UNIVERSE,
                 scan_fn=pipeline.sector_scan,
                 trails_fn=pipeline.sector_trails,
                 drill_fn=pipeline.sector_drill,
                 growth_fn=pipeline.sector_growth,
                 leaders_fn=pipeline.sector_leaders) -> dict:
    indices = defaults.universe_indices(universe_key)
    scan = scan_fn(refresh=False, universe_key=universe_key)
    if scan.attrs.get("stale"):
        raise RuntimeError(
            f"refusing to publish a stale scan: benchmark is "
            f"{scan.attrs.get('benchmark_lag_bdays')} business day(s) behind "
            f"the expected session")
    trails_by_window = {
        w: trails_fn(window=w, universe_key=universe_key)
        for w in defaults.RRG_WINDOWS}
    drills = {}
    unavailable: dict[str, str] = {}
    for sector in indices:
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
        leaders = leaders_fn(universe_key=universe_key)
    except Exception as exc:                      # noqa: BLE001
        print(f"warning: leaders column unavailable: {exc}")
        leaders = {}
    publish_store.write_bundle(Path(root), scan, trails_by_window, drills,
                               growth=growth_fn(universe_key=universe_key),
                               unavailable=unavailable,
                               leaders=leaders,
                               leaders_horizon=defaults.LEADERS_HORIZON,
                               universe_key=universe_key)
    return publish_store.read_manifest(Path(root))


def build_all_bundles(root, *, build_fn=build_bundle) -> dict[str, dict]:
    """Build every universe, then publish the complete release atomically.

    Core lives at the bundle root for backwards compatibility and themes live
    below it. Rebuilding Core directly would therefore erase the previous
    Themes directory before the Themes build had succeeded. A release staging
    tree keeps the last complete generation readable until every universe has
    built and validated.
    """
    root = Path(root)
    root.parent.mkdir(parents=True, exist_ok=True)
    release_parent = Path(tempfile.mkdtemp(
        dir=root.parent, prefix=f".{root.name}.release-"))
    candidate = release_parent / root.name
    manifests = {}
    try:
        for universe_key in defaults.UNIVERSE_KEYS:
            target = bundle_root(candidate, universe_key)
            manifests[universe_key] = build_fn(
                target, universe_key=universe_key)

        backup = root.with_name(f".{root.name}.previous")
        if backup.exists():
            shutil.rmtree(backup)
        moved_old = False
        try:
            if root.exists():
                os.replace(root, backup)
                moved_old = True
            os.replace(candidate, root)
        except BaseException:
            if moved_old and backup.exists() and not root.exists():
                os.replace(backup, root)
            raise
        else:
            shutil.rmtree(backup, ignore_errors=True)
        return manifests
    finally:
        shutil.rmtree(release_parent, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(defaults.PROJECT_ROOT / "publish"))
    args = parser.parse_args()
    root = Path(args.out)
    default_root = defaults.PROJECT_ROOT / "publish"
    lock_path = (defaults.DATA_DIR / "publish.lock" if root == default_root
                 else root.parent / f".{root.name}.lock")
    with atomic.refresh_lock(lock_path) as acquired:
        if not acquired:  # blocking lock currently makes this defensive only
            raise RuntimeError("another publish is already running")
        manifests = build_all_bundles(root)
    for universe_key, manifest in manifests.items():
        target = bundle_root(root, universe_key)
        label = defaults.UNIVERSE_LABELS[universe_key].lower()
        print(f"published {len(manifest['sectors'])} {label}, "
              f"as of {manifest['as_of']}, to {target}")


if __name__ == "__main__":
    main()
