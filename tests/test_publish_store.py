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


def test_growth_round_trip(tmp_path):
    excess = pd.DataFrame({"1M": [0.02], "3M": [0.05]}, index=["IT"])
    bench = pd.Series({"1M": 0.01, "3M": 0.03})
    ps.write_bundle(tmp_path, _scan(), {"medium": {}}, {}, growth=(excess, bench))
    back_excess, back_bench = ps.read_growth(tmp_path)
    assert back_excess.loc["IT", "3M"] == 0.05
    assert back_bench["1M"] == 0.01


def test_read_growth_on_a_bundle_without_it_is_empty(tmp_path):
    _write(tmp_path)
    excess, bench = ps.read_growth(tmp_path)
    assert excess.empty and bench.empty


# --- review finding 1: a failed rebuild must not leave stale artifacts ---

def test_rebuild_removes_artifacts_absent_from_the_new_bundle(tmp_path):
    """Reproduces the reported bug: day 1 publishes MEDIA, day 2's MEDIA drill
    fails, and the day-1 file survived to be served with day 2's as_of."""
    day1 = _scan()
    ps.write_bundle(tmp_path, day1, {"medium": {}},
                    {"IT": _drill(), "MEDIA": _drill()})
    assert not ps.read_drill(tmp_path, "MEDIA").empty

    day2 = _scan()
    day2.attrs["as_of"] = pd.Timestamp("2026-08-15")
    ps.write_bundle(tmp_path, day2, {"medium": {}}, {"IT": _drill()},
                    unavailable={"MEDIA": "drill failed"})
    assert ps.read_drill(tmp_path, "MEDIA").empty, "stale drill survived the rebuild"
    assert not (tmp_path / "drill_MEDIA.csv").exists()


def test_read_drill_refuses_a_sector_missing_from_the_manifest(tmp_path):
    """Belt and braces: even if a file appears out of band it is not served."""
    ps.write_bundle(tmp_path, _scan(), {"medium": {}}, {"IT": _drill()})
    (tmp_path / "drill_ROGUE.csv").write_text("x,composite\nSOMETHING,1.0\n")
    assert ps.read_drill(tmp_path, "ROGUE").empty


def test_manifest_records_unavailable_sectors_with_reasons(tmp_path):
    ps.write_bundle(tmp_path, _scan(), {"medium": {}}, {"IT": _drill()},
                    unavailable={"MEDIA": "NSE hiccup"})
    m = ps.read_manifest(tmp_path)
    assert m["unavailable"] == {"MEDIA": "NSE hiccup"}
    assert "MEDIA" not in m["sectors"]


def test_a_failed_write_leaves_the_previous_bundle_intact(tmp_path):
    ps.write_bundle(tmp_path, _scan(), {"medium": {}}, {"IT": _drill()})
    boom = _scan()
    boom.to_csv = lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
    with pytest.raises(OSError):
        ps.write_bundle(tmp_path, boom, {"medium": {}}, {"IT": _drill()})
    assert not ps.read_drill(tmp_path, "IT").empty     # old bundle still readable
    assert ps.read_manifest(tmp_path)["sectors"] == ["IT"]
