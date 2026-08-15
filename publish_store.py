"""The publish bundle: precomputed dashboard frames, committed to git.

The cloud app reads these instead of calling the pipeline, so it needs no
network and no NSE parsing. DataFrame.attrs don't survive CSV, so
manifest.json carries them and readers reattach.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from config import defaults

_MANIFEST = "manifest.json"


class BundleInvalid(Exception):
    """The published bundle is missing, malformed, or fails its contract."""


def write_bundle(root: Path, scan: pd.DataFrame,
                 trails_by_window: dict[str, dict[str, pd.DataFrame]],
                 drills: dict[str, pd.DataFrame],
                 growth: tuple[pd.DataFrame, pd.Series] | None = None,
                 unavailable: dict[str, str] | None = None) -> None:
    """Build the whole bundle in a staging directory, then swap it in.

    Writing in place let a failed drill leave the previous day's
    ``drill_<SECTOR>.csv`` behind, which ``read_drill`` then served stamped
    with the *new* scan's as_of — yesterday's pick presented as today's. A
    staging directory starts empty, so a stale artifact cannot survive.
    """
    root = Path(root)
    staging = root.with_name(root.name + f".staging-{os.getpid()}")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    try:
        scan.to_csv(staging / "scan.csv")
        for window, trails in trails_by_window.items():
            stacked = (pd.concat(trails, names=["sector", "date"]) if trails
                       else pd.DataFrame(columns=["ratio", "mom"]))
            stacked.to_csv(staging / f"trails_{window}.csv")
        for sector, frame in drills.items():
            frame.to_csv(staging / f"drill_{sector}.csv")
        if growth is not None:
            excess, bench_ret = growth
            excess.to_csv(staging / "growth.csv")
            bench_ret.to_frame("value").to_csv(staging / "growth_benchmark.csv")
        manifest = {
            "schema": defaults.BUNDLE_SCHEMA,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "as_of": str(scan.attrs.get("as_of", "")),
            "coverage": scan.attrs.get("coverage"),
            "universe": scan.attrs.get("universe"),
            "sectors": sorted(drills),
            "unavailable": dict(unavailable or {}),
        }
        (staging / _MANIFEST).write_text(json.dumps(manifest, indent=2))
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    # Swap. The window is sub-millisecond and the previous bundle is in git.
    if root.exists():
        shutil.rmtree(root)
    os.replace(staging, root)


def read_manifest(root: Path) -> dict:
    path = Path(root) / _MANIFEST
    if not path.exists():
        raise FileNotFoundError(path)
    return json.loads(path.read_text())


def _attach_attrs(frame: pd.DataFrame, manifest: dict) -> pd.DataFrame:
    if manifest.get("as_of"):
        frame.attrs["as_of"] = pd.Timestamp(manifest["as_of"])
    if manifest.get("coverage") is not None:
        frame.attrs["coverage"] = manifest["coverage"]
    if manifest.get("universe") is not None:
        frame.attrs["universe"] = manifest["universe"]
    return frame


def read_scan(root: Path) -> pd.DataFrame:
    frame = pd.read_csv(Path(root) / "scan.csv", index_col=0)
    return _attach_attrs(frame, read_manifest(root))


def read_trails(root: Path, window: str) -> dict[str, pd.DataFrame]:
    path = Path(root) / f"trails_{window}.csv"
    if not path.exists():
        return {}
    stacked = pd.read_csv(path, index_col=[0, 1], parse_dates=[1])
    if stacked.empty:
        return {}
    return {sector: frame.droplevel("sector")
            for sector, frame in stacked.groupby(level="sector")}


def read_growth(root: Path) -> tuple[pd.DataFrame, pd.Series]:
    """Empty pair when absent, so a bundle published before the growth strip
    existed still renders the rest of the page."""
    excess_path = Path(root) / "growth.csv"
    bench_path = Path(root) / "growth_benchmark.csv"
    if not excess_path.exists():
        return pd.DataFrame(), pd.Series(dtype=float)
    excess = pd.read_csv(excess_path, index_col=0)
    bench = (pd.read_csv(bench_path, index_col=0)["value"]
             if bench_path.exists() else pd.Series(dtype=float))
    return excess, bench


def read_drill(root: Path, sector: str) -> pd.DataFrame:
    """Only sectors the manifest vouches for are served.

    The manifest is the authority, not the filesystem: a file that exists but
    is not listed was not produced by this bundle's build and must never be
    handed back carrying this bundle's as_of.
    """
    manifest = read_manifest(root)
    if sector not in manifest.get("sectors", []):
        return pd.DataFrame()
    path = Path(root) / f"drill_{sector}.csv"
    if not path.exists():
        return pd.DataFrame()
    frame = pd.read_csv(path, index_col=0)
    return _attach_attrs(frame, manifest)
