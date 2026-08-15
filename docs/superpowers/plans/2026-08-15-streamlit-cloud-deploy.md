# Streamlit Cloud Deployment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy-mode dashboard that reads daily precomputed artifacts from `publish/`, plus the publish tooling and runbook, so a Streamlit Community Cloud app serves family without ever fetching NSE.

**Architecture:** `publish_store.py` (pure file I/O: write/read the artifact bundle with attrs carried in `manifest.json`) · `scripts/publish.py` (pipeline → bundle) · `scripts/eod.sh` (daily one-liner) · `app.py` deploy branch keyed on `SR_DEPLOYED` env var.

**Tech Stack:** Python 3.11, pandas CSV round-trips (no new deps), Streamlit env-driven mode switch.

## Global Constraints

- Repo root `~/Documents/Nifty Sector rotation` (quote the path), branch `main`, run via `venv/bin/...`.
- No new dependencies (CSV + json only — no pyarrow).
- No network in tests; `scripts/publish.py` takes injectable pipeline fns.
- Local (non-deploy) app behaviour unchanged; deploy mode only removes fetch paths.
- `publish/` is committed (do NOT gitignore it); `data/` stays ignored.

---

### Task 1: `publish_store.py`

**Files:**
- Create: `publish_store.py`, `tests/test_publish_store.py`

**Interfaces:**
- Produces:
  - `write_bundle(root: Path, scan: pd.DataFrame, trails_by_window: dict[str, dict[str, pd.DataFrame]], drills: dict[str, pd.DataFrame]) -> None` — writes the layout from the spec; `scan.attrs` → `manifest.json` plus `generated_at` (ISO, UTC now).
  - `read_manifest(root) -> dict` — raises `FileNotFoundError` if absent.
  - `read_scan(root) -> pd.DataFrame` — attrs reattached from manifest.
  - `read_trails(root, window: str) -> dict[str, pd.DataFrame]` — DatetimeIndex restored.
  - `read_drill(root, sector: str) -> pd.DataFrame` — attrs reattached; empty frame (not an error) if that sector file is missing.

- [ ] **Step 1: Write the failing tests** — `tests/test_publish_store.py`:

```python
import numpy as np
import pandas as pd
import pytest

import publish_store as ps


def _scan():
    snap = pd.DataFrame(
        {"ratio_short": [101.0, 99.0], "ratio_medium": [102.0, 98.0],
         "ratio_long": [103.0, 97.0], "mom_medium": [101.5, 98.5],
         "quadrant_medium": ["Leading", "Lagging"],
         "mixed": [False, True], "direction": ["accelerating", "decelerating"]},
        index=["IT", "METAL"])
    snap.attrs.update({"as_of": pd.Timestamp("2026-08-14"),
                       "coverage": 16, "universe": 16})
    return snap


def _trail():
    return pd.DataFrame({"ratio": [101.0, 102.0], "mom": [100.5, 101.0]},
                        index=pd.bdate_range("2026-08-06", periods=2))


def _drill():
    d = pd.DataFrame(
        {"composite": [0.9], "ratio_vs_sector": [102.0], "mom_vs_sector": [101.0],
         "ratio_vs_market": [103.0], "cmf": [0.2], "deliv_trend": [1.0],
         "flag": ["CONFIRMED"], "score_mode": ["cmf+delivery"],
         "as_of": [pd.Timestamp("2026-08-14")],
         "delivery_as_of": [pd.Timestamp("2026-08-14")],
         "rationale": ["RS 100%"]},
        index=["INFY"])
    d.attrs.update({"as_of": pd.Timestamp("2026-08-14")})
    return d


def _write(tmp_path):
    ps.write_bundle(tmp_path, _scan(),
                    {"medium": {"IT": _trail()}}, {"IT": _drill()})


def test_scan_round_trip_preserves_values_dtypes_and_attrs(tmp_path):
    _write(tmp_path)
    back = ps.read_scan(tmp_path)
    assert back.loc["IT", "ratio_medium"] == 102.0
    assert back["mixed"].dtype == bool and bool(back.loc["METAL", "mixed"])
    assert pd.Timestamp(back.attrs["as_of"]) == pd.Timestamp("2026-08-14")
    assert back.attrs["coverage"] == 16 and back.attrs["universe"] == 16


def test_trails_round_trip_restores_datetime_index(tmp_path):
    _write(tmp_path)
    trails = ps.read_trails(tmp_path, "medium")
    assert set(trails) == {"IT"}
    assert isinstance(trails["IT"].index, pd.DatetimeIndex)
    assert list(trails["IT"].columns) == ["ratio", "mom"]


def test_drill_round_trip_and_missing_sector_is_empty(tmp_path):
    _write(tmp_path)
    back = ps.read_drill(tmp_path, "IT")
    assert back.loc["INFY", "flag"] == "CONFIRMED"
    assert back.loc["INFY", "composite"] == 0.9
    assert pd.Timestamp(back.attrs["as_of"]) == pd.Timestamp("2026-08-14")
    missing = ps.read_drill(tmp_path, "PHARMA")
    assert missing.empty


def test_manifest_has_generated_at_and_missing_bundle_raises(tmp_path):
    _write(tmp_path)
    m = ps.read_manifest(tmp_path)
    assert m["generated_at"] and m["coverage"] == 16
    with pytest.raises(FileNotFoundError):
        ps.read_manifest(tmp_path / "nowhere")
```

- [ ] **Step 2: Run to verify failure** — `venv/bin/pytest tests/test_publish_store.py -q` → module-not-found FAIL.

- [ ] **Step 3: Implement `publish_store.py`**

```python
"""The publish bundle: precomputed dashboard frames, committed to git.

The cloud app reads these instead of calling the pipeline, so it needs no
network and no NSE parsing. DataFrame.attrs don't survive CSV, so
manifest.json carries them and readers reattach.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

_MANIFEST = "manifest.json"


def write_bundle(root: Path, scan: pd.DataFrame,
                 trails_by_window: dict[str, dict[str, pd.DataFrame]],
                 drills: dict[str, pd.DataFrame]) -> None:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    scan.to_csv(root / "scan.csv")
    for window, trails in trails_by_window.items():
        stacked = pd.concat(trails, names=["sector", "date"]) if trails else \
            pd.DataFrame(columns=["ratio", "mom"])
        stacked.to_csv(root / f"trails_{window}.csv")
    for sector, frame in drills.items():
        frame.to_csv(root / f"drill_{sector}.csv")
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "as_of": str(scan.attrs.get("as_of", "")),
        "coverage": scan.attrs.get("coverage"),
        "universe": scan.attrs.get("universe"),
        "sectors": sorted(drills),
    }
    (root / _MANIFEST).write_text(json.dumps(manifest, indent=2))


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
    return {sector: frame.droplevel("sector")
            for sector, frame in stacked.groupby(level="sector")}


def read_drill(root: Path, sector: str) -> pd.DataFrame:
    path = Path(root) / f"drill_{sector}.csv"
    if not path.exists():
        return pd.DataFrame()
    frame = pd.read_csv(path, index_col=0)
    return _attach_attrs(frame, read_manifest(root))
```

- [ ] **Step 4: Run to verify pass** — `venv/bin/pytest tests/test_publish_store.py -q` → PASS.
- [ ] **Step 5: Commit** — `git add publish_store.py tests/test_publish_store.py && git commit -m "feat: publish_store — artifact bundle with manifest-carried attrs"`

---

### Task 2: `scripts/publish.py` + `scripts/eod.sh`

**Files:**
- Create: `scripts/publish.py`, `scripts/eod.sh`, `tests/test_publish_script.py`

**Interfaces:**
- Consumes: `pipeline.sector_scan/sector_trails/sector_drill`, `publish_store.write_bundle`, `defaults.RRG_WINDOWS`, `defaults.SECTORS`, `defaults.PROJECT_ROOT`.
- Produces: `build_bundle(root, *, scan_fn, trails_fn, drill_fn) -> dict` (manifest written); CLI `venv/bin/python scripts/publish.py [--out publish]`.

- [ ] **Step 1: Write the failing test** — `tests/test_publish_script.py`:

```python
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import publish as publish_script          # noqa: E402
import publish_store as ps                # noqa: E402
from config import defaults               # noqa: E402


def _scan(**kwargs):
    snap = pd.DataFrame(
        {"ratio_medium": [102.0], "mom_medium": [101.0],
         "quadrant_medium": ["Leading"], "mixed": [False]}, index=["IT"])
    snap.attrs.update({"as_of": pd.Timestamp("2026-08-14"),
                       "coverage": 16, "universe": 16})
    return snap


def _trails(*, window=None, **kwargs):
    return {"IT": pd.DataFrame({"ratio": [101.0], "mom": [100.5]},
                               index=pd.bdate_range("2026-08-13", periods=1))}


def _drill(sector, **kwargs):
    return pd.DataFrame({"composite": [0.9]}, index=["INFY"])


def test_build_bundle_writes_all_windows_and_sectors(tmp_path):
    publish_script.build_bundle(tmp_path, scan_fn=_scan, trails_fn=_trails,
                                drill_fn=_drill)
    manifest = ps.read_manifest(tmp_path)
    assert manifest["coverage"] == 16
    assert set(manifest["sectors"]) == set(defaults.SECTORS)
    for window in defaults.RRG_WINDOWS:
        assert (tmp_path / f"trails_{window}.csv").exists()
    assert ps.read_scan(tmp_path).loc["IT", "ratio_medium"] == 102.0
    assert ps.read_drill(tmp_path, "AUTO").loc["INFY", "composite"] == 0.9
```

- [ ] **Step 2: Run to verify failure** — import error.

- [ ] **Step 3: Implement `scripts/publish.py`**

```python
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
                 drill_fn=pipeline.sector_drill) -> dict:
    scan = scan_fn(refresh=False)
    trails_by_window = {w: trails_fn(window=w) for w in defaults.RRG_WINDOWS}
    drills = {}
    for sector in defaults.SECTORS:
        try:
            drills[sector] = drill_fn(sector, include_delivery=True)
        except Exception as exc:                  # noqa: BLE001
            print(f"warning: drill {sector} failed: {exc}")
            continue
    publish_store.write_bundle(Path(root), scan, trails_by_window, drills)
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
```

`scripts/eod.sh` (chmod +x):

```bash
#!/bin/sh
# Daily EOD: refresh caches, rebuild the publish bundle, push to GitHub.
# Run after ~19:00 IST: ./scripts/eod.sh
set -e
cd "$(dirname "$0")/.."
venv/bin/python cli.py scan --refresh
venv/bin/python scripts/publish.py
git add publish
git commit -m "data: EOD $(date +%F)" || echo "publish bundle unchanged"
git push
```

- [ ] **Step 4: Run to verify pass**, then a real end-to-end build:
  `venv/bin/python scripts/publish.py` → inspect `publish/` (20 files, small).
- [ ] **Step 5: Commit** — `git add scripts/publish.py scripts/eod.sh tests/test_publish_script.py publish && git commit -m "feat: daily publish script and eod.sh; first published bundle"`

---

### Task 3: Deploy mode in `app.py`

**Files:**
- Modify: `app.py`, `tests/test_app_imports.py`

**Interfaces:**
- Produces: `app._deployed() -> bool` (env `SR_DEPLOYED` truthy); `PUBLISH_DIR = defaults.PROJECT_ROOT / "publish"`; cached readers `_scan_published(generated_at)`, `_trails_published(window, generated_at)`, `_drill_published(sector, generated_at)`.

- [ ] **Step 1: Write the failing tests** — append to `tests/test_app_imports.py`:

```python
def test_deployed_reads_env(app_module, monkeypatch):
    monkeypatch.delenv("SR_DEPLOYED", raising=False)
    assert app_module._deployed() is False
    monkeypatch.setenv("SR_DEPLOYED", "1")
    assert app_module._deployed() is True
    monkeypatch.setenv("SR_DEPLOYED", "0")
    assert app_module._deployed() is False


def test_published_readers_take_generated_at_cache_key(app_module):
    import inspect
    for fn in (app_module._scan_published, app_module._trails_published,
               app_module._drill_published):
        wrapped = getattr(fn, "__wrapped__", fn)
        assert "generated_at" in inspect.signature(wrapped).parameters


def test_deploy_mode_never_calls_pipeline(app_module, monkeypatch, tmp_path):
    """In deploy mode the data path must be publish_store, not pipeline."""
    import pandas as pd
    import publish_store as ps
    snap = pd.DataFrame(
        {"ratio_medium": [102.0], "mom_medium": [101.0],
         "quadrant_medium": ["Leading"], "mixed": [False]}, index=["IT"])
    snap.attrs.update({"as_of": pd.Timestamp("2026-08-14"),
                       "coverage": 16, "universe": 16})
    ps.write_bundle(tmp_path, snap, {"medium": {}}, {})
    monkeypatch.setattr(app_module, "PUBLISH_DIR", tmp_path)
    monkeypatch.setattr(app_module.pipeline, "sector_scan",
                        lambda **k: (_ for _ in ()).throw(
                            AssertionError("pipeline called in deploy mode")))
    app_module._scan_published.clear()
    got = app_module._scan_published(ps.read_manifest(tmp_path)["generated_at"])
    assert got.loc["IT", "ratio_medium"] == 102.0
    assert got.attrs["coverage"] == 16
```

- [ ] **Step 2: Run to verify failure** — attribute errors.

- [ ] **Step 3: Implement in `app.py`** — add near the cache helpers:

```python
import os

import publish_store

PUBLISH_DIR = defaults.PROJECT_ROOT / "publish"


def _deployed() -> bool:
    return os.environ.get("SR_DEPLOYED", "").strip() not in ("", "0", "false")


@st.cache_data(ttl=600)
def _scan_published(generated_at: str) -> pd.DataFrame:
    return publish_store.read_scan(PUBLISH_DIR)


@st.cache_data(ttl=600)
def _trails_published(window: str, generated_at: str) -> dict:
    return publish_store.read_trails(PUBLISH_DIR, window)


@st.cache_data(ttl=600)
def _drill_published(sector: str, generated_at: str) -> pd.DataFrame:
    return publish_store.read_drill(PUBLISH_DIR, sector)
```

And in `main()`, replace the sidebar/data section with a mode split:

```python
    deployed = _deployed()
    if deployed:
        refresh = False
        include_delivery = True
        window = st.sidebar.selectbox("Time frame", list(defaults.RRG_WINDOWS), index=1)
        show_trails = st.sidebar.checkbox("Show rotation trails", value=True)
        st.sidebar.caption("Data updates daily after market close (IST).")
        try:
            manifest = publish_store.read_manifest(PUBLISH_DIR)
        except FileNotFoundError:
            st.set_page_config(page_title="Sector Rotation", layout="wide")
            st.error("No published data yet — run scripts/publish.py and push.")
            return
        generated_at = manifest["generated_at"]
        snap = _scan_published(generated_at)
    else:
        refresh = st.sidebar.button("Refresh data")
        window = st.sidebar.selectbox("Time frame", list(defaults.RRG_WINDOWS), index=1)
        show_trails = st.sidebar.checkbox("Show rotation trails", value=True)
        include_delivery = st.sidebar.checkbox("Include delivery %", value=True)
        code_version = _code_version()
        if refresh:
            _scan.clear(); _drill.clear(); _trails.clear()
            snap = pipeline.sector_scan(refresh=True, capture_membership=True)
        else:
            snap = _scan(code_version)
```

with the trails and drill lookups later in `main()` switching on the same
flag (`_trails_published(window, generated_at)` / `_drill_published(sector,
generated_at)` when deployed, the existing calls otherwise). `st.set_page_config`
stays the first Streamlit call in the normal path.

- [ ] **Step 4: Full suite + both modes by hand**

```bash
venv/bin/pytest
venv/bin/streamlit run app.py                    # local mode unchanged
SR_DEPLOYED=1 venv/bin/streamlit run app.py      # deploy mode from publish/
```

- [ ] **Step 5: Commit** — `git add app.py tests/test_app_imports.py && git commit -m "feat(app): deploy mode — read published artifacts, never fetch"`

---

### Task 4: DEPLOY.md + README pointer

**Files:**
- Create: `DEPLOY.md` · Modify: `README.md` (one Usage line)

- [ ] **Step 1: Write `DEPLOY.md`** — runbook: (1) create a GitHub repo
  (private works) and push `main`; (2) share.streamlit.io → New app → repo,
  branch `main`, file `app.py`, Python 3.11; (3) app Settings → Secrets →
  `SR_DEPLOYED = "1"`; (4) share the URL; (5) daily habit `./scripts/eod.sh`
  after 19:00 IST; (6) behaviour when a day is skipped (page keeps last EOD,
  degrades to STALE after `MAX_PRICE_LAG_BDAYS`); (7) troubleshooting
  (bundle missing, push didn't redeploy).
- [ ] **Step 2:** README Usage gains `./scripts/eod.sh` + a "Sharing / deployment: see DEPLOY.md" line.
- [ ] **Step 3:** `venv/bin/pytest` → all PASS.
- [ ] **Step 4: Commit** — `git add DEPLOY.md README.md && git commit -m "docs: Streamlit Cloud deployment runbook"`

---

## Self-review notes

- Spec coverage: artifact bundle → Task 1; publish tooling + eod.sh → Task 2;
  deploy mode incl. missing-bundle message, secrets-as-env, cache keyed on
  `generated_at` → Task 3; runbook → Task 4. Out-of-scope respected (no auth,
  no scheduler, local mode untouched).
- Type consistency: `write_bundle(root, scan, trails_by_window, drills)`
  matches Task 2's call; reader signatures match Task 3's cached wrappers;
  `generated_at: str` throughout.
- Known risk: `pd.read_csv(..., index_col=[0, 1], parse_dates=[1])` for the
  stacked trails — if date parsing lands as object dtype, parse after read
  with `pd.to_datetime(level 1)` and keep the test green; don't weaken the
  DatetimeIndex assertion.
