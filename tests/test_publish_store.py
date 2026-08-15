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


def test_missing_trails_window_is_empty_dict(tmp_path):
    _write(tmp_path)
    assert ps.read_trails(tmp_path, "long") == {}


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
    assert m["sectors"] == ["IT"]
    with pytest.raises(FileNotFoundError):
        ps.read_manifest(tmp_path / "nowhere")
