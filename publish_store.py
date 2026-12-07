"""The publish bundle: precomputed dashboard frames, committed to git.

The cloud app reads these instead of calling the pipeline, so it needs no
network and no NSE parsing. DataFrame.attrs don't survive CSV, so
manifest.json carries them and readers reattach.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from config import defaults
from engine import growth as growth_engine

_MANIFEST = "manifest.json"


class BundleInvalid(Exception):
    """The published bundle is missing, malformed, or fails its contract."""


def write_bundle(root: Path, scan: pd.DataFrame,
                 trails_by_window: dict[str, dict[str, pd.DataFrame]],
                 drills: dict[str, pd.DataFrame],
                 growth: tuple[pd.DataFrame, pd.Series] | None = None,
                 unavailable: dict[str, str] | None = None,
                 leaders: dict[str, list[tuple[str, float]]] | None = None,
                 leaders_horizon: str | None = None,
                 universe_key: str = defaults.DEFAULT_UNIVERSE) -> None:
    """Build the whole bundle in a staging directory, then swap it in.

    Writing in place let a failed drill leave the previous day's
    ``drill_<SECTOR>.csv`` behind, which ``read_drill`` then served stamped
    with the *new* scan's as_of — yesterday's pick presented as today's. A
    staging directory starts empty, so a stale artifact cannot survive.
    """
    allowed = defaults.universe_indices(universe_key)
    scan_key = scan.attrs.get("universe_key", universe_key)
    if scan_key != universe_key:
        raise BundleInvalid(
            f"scan belongs to universe {scan_key!r}, not {universe_key!r}")
    if scan.attrs.get("universe") != len(allowed):
        raise BundleInvalid(
            f"scan universe size {scan.attrs.get('universe')!r} does not match "
            f"{universe_key!r} ({len(allowed)})")
    if scan.attrs.get("coverage") != len(scan):
        raise BundleInvalid(
            f"scan has {len(scan)} row(s) but declares coverage "
            f"{scan.attrs.get('coverage')!r}")
    root = Path(root)
    root.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(dir=root.parent,
                                    prefix=f".{root.name}.staging-"))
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
        if leaders:
            pd.DataFrame(
                [{"sector": sector, "symbol": symbol, "excess": value}
                 for sector, picks in leaders.items()
                 for symbol, value in picks]
            ).to_csv(staging / "leaders.csv", index=False)
        manifest = {
            "schema": defaults.BUNDLE_SCHEMA,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "as_of": str(scan.attrs.get("as_of", "")),
            "coverage": scan.attrs.get("coverage"),
            "universe": scan.attrs.get("universe"),
            "universe_key": universe_key,
            "sectors": sorted(drills),
            "unavailable": dict(unavailable or {}),
            # The horizon travels with the data: a leaders column read under
            # the wrong label would attribute returns to the wrong stretch.
            "leaders_horizon": (leaders_horizon or defaults.LEADERS_HORIZON
                                if leaders else None),
        }
        (staging / _MANIFEST).write_text(json.dumps(manifest, indent=2))
        validate_bundle(staging)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    # Preserve the previous generation until the new directory is in place.
    # Removing `root` first made a failed rename destroy the last good bundle.
    backup = root.with_name(f".{root.name}.previous")
    if backup.exists():
        shutil.rmtree(backup)
    moved_old = False
    try:
        if root.exists():
            os.replace(root, backup)
            moved_old = True
        os.replace(staging, root)
    except BaseException:
        if moved_old and backup.exists() and not root.exists():
            os.replace(backup, root)
        shutil.rmtree(staging, ignore_errors=True)
        raise
    else:
        shutil.rmtree(backup, ignore_errors=True)


_REQUIRED_MANIFEST_KEYS = (
    "schema", "generated_at", "as_of", "coverage", "universe", "sectors")


def _resolved_root(root: Path) -> Path:
    """Use the previous generation during the tiny directory-swap window."""
    root = Path(root)
    if root.exists():
        return root
    backup = root.with_name(f".{root.name}.previous")
    if backup.exists():
        return backup
    # A complete multi-universe release swaps the outer ``publish`` directory.
    # During that rename, a nested root such as ``publish/themes`` lives under
    # ``.publish.previous/themes`` rather than ``publish/.themes.previous``.
    parent_backup = root.parent.with_name(f".{root.parent.name}.previous")
    nested_backup = parent_backup / root.name
    return nested_backup if nested_backup.exists() else root


def read_manifest(root: Path) -> dict:
    """Read and validate the manifest.

    A published bundle is data this app trusts completely, so it is checked
    before it is believed: an unreadable or wrong-shaped manifest must produce
    a clear failure, not a Plotly traceback three layers down.
    """
    path = _resolved_root(root) / _MANIFEST
    if not path.exists():
        raise FileNotFoundError(path)
    try:
        manifest = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise BundleInvalid(f"manifest is not valid JSON: {exc}") from exc
    if not isinstance(manifest, dict):
        raise BundleInvalid("manifest is not an object")
    for key in _REQUIRED_MANIFEST_KEYS:
        if key not in manifest:
            raise BundleInvalid(f"manifest is missing '{key}'")
    if manifest["schema"] != defaults.BUNDLE_SCHEMA:
        raise BundleInvalid(
            f"bundle schema {manifest['schema']} is not the expected "
            f"{defaults.BUNDLE_SCHEMA}")
    if not isinstance(manifest["sectors"], list):
        raise BundleInvalid("manifest 'sectors' is not a list")
    if not all(isinstance(sector, str) for sector in manifest["sectors"]):
        raise BundleInvalid("manifest 'sectors' must contain only strings")
    if len(manifest["sectors"]) != len(set(manifest["sectors"])):
        raise BundleInvalid("manifest lists duplicate sectors")
    universe_key = manifest.get("universe_key", defaults.DEFAULT_UNIVERSE)
    if not isinstance(universe_key, str):
        raise BundleInvalid("manifest universe_key is not a string")
    try:
        allowed = defaults.universe_indices(universe_key)
    except ValueError as exc:
        raise BundleInvalid(str(exc)) from exc
    unknown = [s for s in manifest["sectors"] if s not in allowed]
    if unknown:
        raise BundleInvalid(f"manifest lists unknown sector(s): {unknown}")
    try:
        generated_at = pd.Timestamp(manifest["generated_at"])
        as_of = pd.Timestamp(manifest["as_of"])
    except (TypeError, ValueError) as exc:
        raise BundleInvalid(f"manifest has an invalid timestamp: {exc}") from exc
    if pd.isna(generated_at) or pd.isna(as_of):
        raise BundleInvalid("manifest timestamps cannot be NaT")
    coverage, universe = manifest["coverage"], manifest["universe"]
    if type(coverage) is not int or type(universe) is not int:
        raise BundleInvalid("manifest coverage and universe must be integers")
    if universe != len(allowed) or not 0 <= coverage <= universe:
        raise BundleInvalid("manifest has impossible coverage/universe values")
    unavailable = manifest.get("unavailable", {})
    if not isinstance(unavailable, dict):
        raise BundleInvalid("manifest 'unavailable' is not an object")
    if not all(isinstance(reason, str) for reason in unavailable.values()):
        raise BundleInvalid("manifest unavailable reasons must be strings")
    bad_unavailable = [s for s in unavailable if s not in allowed]
    if bad_unavailable:
        raise BundleInvalid(f"manifest has unknown unavailable sector(s): "
                            f"{bad_unavailable}")
    overlap = set(unavailable) & set(manifest["sectors"])
    if overlap:
        raise BundleInvalid(f"sector(s) both available and unavailable: "
                            f"{sorted(overlap)}")
    return manifest


_REQUIRED_SCAN_COLUMNS = ("mixed",)


def _validate_frame(frame: pd.DataFrame, required: tuple[str, ...],
                    what: str, *, allow_nan: bool = False) -> pd.DataFrame:
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise BundleInvalid(f"{what} is missing column(s): {missing}")
    numeric = frame.select_dtypes(include="number")
    if len(numeric.columns):
        values = numeric.to_numpy()
        if np.isinf(values).any() or (not allow_nan and np.isnan(values).any()):
            raise BundleInvalid(f"{what} contains non-finite values")
    if frame.index.has_duplicates:
        raise BundleInvalid(f"{what} has duplicate row labels")
    return frame


def _validate_sector_index(frame: pd.DataFrame, what: str,
                           manifest: dict) -> None:
    allowed = defaults.universe_indices(
        manifest.get("universe_key", defaults.DEFAULT_UNIVERSE))
    unknown = [str(s) for s in frame.index if str(s) not in allowed]
    if unknown:
        raise BundleInvalid(f"{what} has unknown sector row(s): {unknown[:5]}")


def _attach_attrs(frame: pd.DataFrame, manifest: dict) -> pd.DataFrame:
    if manifest.get("as_of"):
        frame.attrs["as_of"] = pd.Timestamp(manifest["as_of"])
    if manifest.get("coverage") is not None:
        frame.attrs["coverage"] = manifest["coverage"]
    if manifest.get("universe") is not None:
        frame.attrs["universe"] = manifest["universe"]
    frame.attrs["universe_key"] = manifest.get(
        "universe_key", defaults.DEFAULT_UNIVERSE)
    return frame


def read_scan(root: Path) -> pd.DataFrame:
    base = _resolved_root(root)
    manifest = read_manifest(base)
    path = base / "scan.csv"
    if not path.exists():
        raise BundleInvalid("bundle has no scan.csv")
    try:
        frame = pd.read_csv(path, index_col=0)
    except Exception as exc:                       # noqa: BLE001
        raise BundleInvalid(f"scan.csv is unreadable: {exc}") from exc
    required = tuple(
        column for window in defaults.RRG_WINDOWS
        for column in (f"ratio_{window}", f"mom_{window}", f"quadrant_{window}"))
    required += _REQUIRED_SCAN_COLUMNS + ("direction",)
    _validate_frame(frame, required, "scan.csv")
    _validate_sector_index(frame, "scan.csv", manifest)
    if len(frame) != manifest["coverage"]:
        raise BundleInvalid(
            f"scan.csv has {len(frame)} row(s) but manifest declares coverage "
            f"{manifest['coverage']}")
    allowed_quadrants = {"Leading", "Weakening", "Improving", "Lagging",
                         "Neutral", "N/A"}
    for window in defaults.RRG_WINDOWS:
        values = set(frame[f"quadrant_{window}"].astype(str))
        if not values <= allowed_quadrants:
            raise BundleInvalid(f"scan.csv has invalid {window} quadrant value(s)")
    if not pd.api.types.is_bool_dtype(frame["mixed"]):
        raise BundleInvalid("scan.csv mixed column is not boolean")
    allowed_directions = {"accelerating", "decelerating", "neutral"}
    if not set(frame["direction"].astype(str)) <= allowed_directions:
        raise BundleInvalid("scan.csv has an invalid direction value")
    return _attach_attrs(frame, manifest)


def read_trails(root: Path, window: str) -> dict[str, pd.DataFrame]:
    if window not in defaults.RRG_WINDOWS:
        raise BundleInvalid(f"unknown trail window: {window}")
    base = _resolved_root(root)
    manifest = read_manifest(base)
    path = base / f"trails_{window}.csv"
    if not path.exists():
        return {}
    try:
        stacked = pd.read_csv(path, index_col=[0, 1], parse_dates=[1])
    except Exception as exc:                       # noqa: BLE001
        raise BundleInvalid(f"{path.name} is unreadable: {exc}") from exc
    if stacked.empty:
        return {}
    _validate_frame(stacked, ("ratio", "mom"), path.name)
    sectors = stacked.index.get_level_values(0).astype(str)
    allowed = defaults.universe_indices(
        manifest.get("universe_key", defaults.DEFAULT_UNIVERSE))
    unknown = sorted(set(sectors) - set(allowed))
    if unknown:
        raise BundleInvalid(f"{path.name} has unknown sector(s): {unknown}")
    dates = stacked.index.get_level_values(1)
    if not isinstance(dates, pd.DatetimeIndex) or dates.isna().any():
        raise BundleInvalid(f"{path.name} has invalid dates")
    return {str(sector): frame.droplevel(0)
            for sector, frame in stacked.groupby(level=0)}


def read_growth(root: Path) -> tuple[pd.DataFrame, pd.Series]:
    """Empty pair when absent, so a bundle published before the growth strip
    existed still renders the rest of the page."""
    base = _resolved_root(root)
    manifest = read_manifest(base)
    excess_path = base / "growth.csv"
    bench_path = base / "growth_benchmark.csv"
    if not excess_path.exists():
        return pd.DataFrame(), pd.Series(dtype=float)
    if not bench_path.exists():
        raise BundleInvalid("bundle has growth.csv but no growth_benchmark.csv")
    try:
        excess = pd.read_csv(excess_path, index_col=0)
        bench_frame = pd.read_csv(bench_path, index_col=0)
    except Exception as exc:                       # noqa: BLE001
        raise BundleInvalid(f"growth artifact is unreadable: {exc}") from exc
    _validate_frame(excess, tuple(), "growth.csv", allow_nan=True)
    _validate_sector_index(excess, "growth.csv", manifest)
    unknown_horizons = set(excess.columns) - set(growth_engine.HORIZONS)
    if unknown_horizons:
        raise BundleInvalid(f"growth.csv has unknown horizon(s): "
                            f"{sorted(unknown_horizons)}")
    _validate_frame(bench_frame, ("value",), "growth_benchmark.csv",
                    allow_nan=True)
    if set(bench_frame.index) != set(excess.columns):
        raise BundleInvalid("growth benchmark horizons do not match growth.csv")
    bench = bench_frame["value"]
    return excess, bench


def read_leaders(root: Path) -> tuple[dict[str, list[tuple[str, float]]], str]:
    """Empty pair when absent, so a bundle published before the leaders column
    existed still renders the growth strip without it."""
    base = _resolved_root(root)
    manifest = read_manifest(base)
    path = base / "leaders.csv"
    if not path.exists():
        if manifest.get("leaders_horizon") is not None:
            raise BundleInvalid(
                "manifest declares leaders but bundle has no leaders.csv")
        return {}, ""
    horizon = manifest.get("leaders_horizon") or ""
    if horizon not in growth_engine.HORIZONS:
        raise BundleInvalid(
            f"bundle has leaders.csv but its horizon {horizon!r} is not one of "
            f"{sorted(growth_engine.HORIZONS)}")
    try:
        frame = pd.read_csv(path)
    except Exception as exc:                       # noqa: BLE001
        raise BundleInvalid(f"leaders.csv is unreadable: {exc}") from exc
    _validate_frame(frame, ("sector", "symbol", "excess"), "leaders.csv")
    allowed = defaults.universe_indices(
        manifest.get("universe_key", defaults.DEFAULT_UNIVERSE))
    unknown = sorted({s for s in frame["sector"] if s not in allowed})
    if unknown:
        raise BundleInvalid(f"leaders.csv has unknown sector(s): {unknown[:5]}")
    symbols = frame["symbol"].astype(str).str.strip()
    if not symbols.str.fullmatch(r"[A-Za-z0-9&_.-]+").all():
        raise BundleInvalid("leaders.csv has an invalid symbol")
    pairs = pd.MultiIndex.from_arrays([frame["sector"], symbols])
    if pairs.has_duplicates:
        raise BundleInvalid("leaders.csv has duplicate sector/symbol rows")
    out: dict[str, list[tuple[str, float]]] = {}
    # Row order is the published ranking; re-sorting here would let a reader
    # and the builder disagree about which name is first.
    for row in frame.itertuples(index=False):
        out.setdefault(row.sector, []).append((str(row.symbol), float(row.excess)))
    for sector, picks in out.items():
        if len(picks) > defaults.LEADERS_TOP:
            raise BundleInvalid(f"leaders.csv has too many rows for {sector}")
        values = [value for _, value in picks]
        if values != sorted(values, reverse=True):
            raise BundleInvalid(f"leaders.csv is not ranked for {sector}")
    return out, horizon


def read_drill(root: Path, sector: str) -> pd.DataFrame:
    """Only sectors the manifest vouches for are served.

    The manifest is the authority, not the filesystem: a file that exists but
    is not listed was not produced by this bundle's build and must never be
    handed back carrying this bundle's as_of.
    """
    base = _resolved_root(root)
    manifest = read_manifest(base)
    if sector not in manifest.get("sectors", []):
        return pd.DataFrame()
    path = base / f"drill_{sector}.csv"
    if not path.exists():
        raise BundleInvalid(f"manifest lists {sector} but {path.name} is missing")
    try:
        frame = pd.read_csv(path, index_col=0)
    except Exception as exc:                       # noqa: BLE001
        raise BundleInvalid(f"{path.name} is unreadable: {exc}") from exc
    required = ("composite", "ratio_vs_sector", "mom_vs_sector",
                "ratio_vs_market", "cmf", "deliv_trend", "adtv",
                "rs_rank", "mom_rank", "mf_rank", "flag", "score_mode",
                "as_of", "delivery_as_of", "rationale")
    _validate_frame(frame, required, path.name)
    if not frame["composite"].between(0.0, 1.0).all():
        raise BundleInvalid(f"{path.name} has a composite outside [0, 1]")
    if not frame["cmf"].between(-1.0, 1.0).all():
        raise BundleInvalid(f"{path.name} has CMF outside [-1, 1]")
    for column in ("rs_rank", "mom_rank", "mf_rank"):
        if not frame[column].between(0.0, 1.0).all():
            raise BundleInvalid(f"{path.name} has {column} outside [0, 1]")
    allowed_flags = {"CONFIRMED", "PARTIAL", "WEAK", "N/A"}
    if not set(frame["flag"].astype(str)) <= allowed_flags:
        raise BundleInvalid(f"{path.name} has an unexpected confirmation flag")
    if set(frame["score_mode"]) != {"cmf+delivery"}:
        raise BundleInvalid(f"{path.name} has an unexpected score mode")
    try:
        price_dates = pd.to_datetime(frame["as_of"], errors="raise")
        delivery_dates = pd.to_datetime(frame["delivery_as_of"], errors="raise")
    except (TypeError, ValueError) as exc:
        raise BundleInvalid(f"{path.name} has an invalid as-of date: {exc}") from exc
    manifest_as_of = pd.Timestamp(manifest["as_of"]).tz_localize(None).normalize()
    price_dates = pd.DatetimeIndex(price_dates).tz_localize(None).normalize()
    delivery_dates = pd.DatetimeIndex(delivery_dates).tz_localize(None).normalize()
    if price_dates.isna().any() or delivery_dates.isna().any():
        raise BundleInvalid(f"{path.name} has a missing as-of date")
    if not (price_dates == manifest_as_of).all():
        raise BundleInvalid(f"{path.name} price as-of disagrees with manifest")
    if (delivery_dates > manifest_as_of).any():
        raise BundleInvalid(f"{path.name} has delivery data from the future")
    return _attach_attrs(frame, manifest)


def validate_bundle(root: Path) -> dict:
    """Validate every artifact reachable from the manifest."""
    manifest = read_manifest(root)
    read_scan(root)
    base = _resolved_root(root)
    for path in base.glob("trails_*.csv"):
        read_trails(root, path.stem.removeprefix("trails_"))
    growth_path = base / "growth.csv"
    bench_path = base / "growth_benchmark.csv"
    if growth_path.exists() or bench_path.exists():
        read_growth(root)
    leaders, _ = read_leaders(root)
    if leaders:
        excess, _ = read_growth(root)
        unknown = sorted(set(leaders) - set(excess.index))
        if unknown:
            raise BundleInvalid(
                f"leaders.csv sectors missing from growth.csv: {unknown}")
    for sector in manifest["sectors"]:
        if read_drill(root, sector).empty:
            raise BundleInvalid(f"published drill for {sector} is empty")
    return manifest
