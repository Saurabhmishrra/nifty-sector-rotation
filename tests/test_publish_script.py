import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import publish as publish_script          # noqa: E402
import publish_store as ps                # noqa: E402
from config import defaults               # noqa: E402


def _scan(**kwargs):
    snap = pd.DataFrame(
        {"ratio_short": [101.0], "ratio_medium": [102.0], "ratio_long": [103.0],
         "mom_short": [101.0], "mom_medium": [101.0], "mom_long": [101.0],
         "quadrant_short": ["Leading"], "quadrant_medium": ["Leading"],
         "quadrant_long": ["Leading"], "mixed": [False],
         "direction": ["accelerating"]}, index=["IT"])
    snap.attrs.update({"as_of": pd.Timestamp("2026-08-14"),
                       "coverage": 16, "universe": 16})
    return snap


def _trails(*, window=None, **kwargs):
    return {"IT": pd.DataFrame({"ratio": [101.0], "mom": [100.5]},
                               index=pd.bdate_range("2026-08-13", periods=1))}


def _drill(sector, **kwargs):
    return pd.DataFrame(
        {"composite": [0.9], "ratio_vs_sector": [102.0],
         "mom_vs_sector": [101.0], "ratio_vs_market": [103.0],
         "cmf": [0.25], "deliv_trend": [1.5], "flag": ["CONFIRMED"],
         "adtv": [1e9], "score_mode": ["cmf+delivery"],
         "rs_rank": [1.0], "mom_rank": [1.0], "mf_rank": [1.0],
         "as_of": [pd.Timestamp("2026-08-14")],
         "delivery_as_of": [pd.Timestamp("2026-08-14")],
         "rationale": ["RS 100%"]},
        index=["INFY"])


def _growth(**kwargs):
    return (pd.DataFrame({"1M": [0.01], "3M": [0.04]}, index=["IT"]),
            pd.Series({"1M": 0.005, "3M": 0.02}))


def test_build_bundle_writes_all_windows_and_sectors(tmp_path):
    publish_script.build_bundle(tmp_path, scan_fn=_scan, trails_fn=_trails,
                                drill_fn=_drill, growth_fn=_growth,
                                leaders_fn=lambda: {})
    manifest = ps.read_manifest(tmp_path)
    assert manifest["coverage"] == 16
    assert set(manifest["sectors"]) == set(defaults.SECTORS)
    for window in defaults.RRG_WINDOWS:
        assert (tmp_path / f"trails_{window}.csv").exists()
    assert ps.read_scan(tmp_path).loc["IT", "ratio_medium"] == 102.0
    assert ps.read_drill(tmp_path, "AUTO").loc["INFY", "composite"] == 0.9
    excess, bench = ps.read_growth(tmp_path)
    assert excess.loc["IT", "3M"] == 0.04 and bench["1M"] == 0.005


def test_build_bundle_survives_one_failing_drill(tmp_path):
    def flaky_drill(sector, **kwargs):
        if sector == "MEDIA":
            raise RuntimeError("boom")
        return _drill(sector)

    manifest = publish_script.build_bundle(
        tmp_path, scan_fn=_scan, trails_fn=_trails, drill_fn=flaky_drill,
        growth_fn=_growth, leaders_fn=lambda: {})
    assert "MEDIA" not in manifest["sectors"]
    assert len(manifest["sectors"]) == len(defaults.SECTORS) - 1
