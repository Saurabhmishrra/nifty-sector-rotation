import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import publish_store as ps
from config import defaults


def _scan():
    snap = pd.DataFrame(
        {"ratio_short": [101.0, 99.0], "ratio_medium": [102.0, 98.0],
         "ratio_long": [103.0, 97.0],
         "mom_short": [101.0, 99.0], "mom_medium": [101.5, 98.5],
         "mom_long": [101.0, 99.0],
         "quadrant_short": ["Leading", "Lagging"],
         "quadrant_medium": ["Leading", "Lagging"],
         "quadrant_long": ["Leading", "Lagging"],
         "mixed": [False, True], "direction": ["accelerating", "decelerating"]},
        index=["IT", "METAL"])
    for sector in defaults.SECTORS:
        if sector not in snap.index:
            snap.loc[sector] = snap.loc["METAL"]
    snap.attrs.update({"as_of": pd.Timestamp("2026-08-14"),
                       "coverage": 16, "universe": 16})
    return snap


def _theme_scan():
    snap = _scan().iloc[:len(defaults.THEMES)].copy()
    snap.index = list(defaults.THEMES)
    snap.attrs.update({"coverage": len(defaults.THEMES),
                       "universe": len(defaults.THEMES),
                       "universe_key": "themes"})
    return snap


def _trail():
    return pd.DataFrame({"ratio": [101.0, 102.0], "mom": [100.5, 101.0]},
                        index=pd.bdate_range("2026-08-06", periods=2))


def _drill():
    d = pd.DataFrame(
        {"composite": [0.9], "ratio_vs_sector": [102.0], "mom_vs_sector": [101.0],
         "ratio_vs_market": [103.0], "cmf": [0.2], "deliv_trend": [1.0],
         "adtv": [1e9], "rs_rank": [1.0], "mom_rank": [1.0],
         "mf_rank": [1.0],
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


def test_theme_bundle_round_trip_uses_its_own_contract(tmp_path):
    scan = _theme_scan()
    ps.write_bundle(tmp_path, scan, {"medium": {}}, {"DEFENCE": _drill()},
                    universe_key="themes")

    manifest = ps.read_manifest(tmp_path)
    assert manifest["universe_key"] == "themes"
    assert manifest["sectors"] == ["DEFENCE"]
    assert ps.read_scan(tmp_path).attrs["universe_key"] == "themes"


def test_unknown_manifest_universe_is_rejected(tmp_path):
    _write(tmp_path)
    manifest_path = tmp_path / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["universe_key"] = "crypto"
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ps.BundleInvalid, match="unknown universe"):
        ps.read_manifest(tmp_path)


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
    day2_drill = _drill()
    day2_drill[["as_of", "delivery_as_of"]] = pd.Timestamp("2026-08-15")
    ps.write_bundle(tmp_path, day2, {"medium": {}}, {"IT": day2_drill},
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


# --- review finding 9: a malformed bundle must fail loudly, not poison ---

def test_invalid_json_manifest_raises_bundle_invalid(tmp_path):
    _write(tmp_path)
    (tmp_path / "manifest.json").write_text("{not json")
    with pytest.raises(ps.BundleInvalid, match="manifest"):
        ps.read_manifest(tmp_path)


def test_missing_manifest_key_raises_bundle_invalid(tmp_path):
    _write(tmp_path)
    import json
    m = json.loads((tmp_path / "manifest.json").read_text())
    del m["generated_at"]
    (tmp_path / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(ps.BundleInvalid, match="generated_at"):
        ps.read_manifest(tmp_path)


def test_unknown_schema_version_raises(tmp_path):
    _write(tmp_path)
    import json
    m = json.loads((tmp_path / "manifest.json").read_text())
    m["schema"] = 99
    (tmp_path / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(ps.BundleInvalid, match="schema"):
        ps.read_manifest(tmp_path)


def test_unknown_sector_name_is_rejected(tmp_path):
    _write(tmp_path)
    import json
    m = json.loads((tmp_path / "manifest.json").read_text())
    m["sectors"] = ["IT", "NOT_A_SECTOR"]
    (tmp_path / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(ps.BundleInvalid, match="sector"):
        ps.read_manifest(tmp_path)


def test_non_finite_values_in_the_scan_are_rejected(tmp_path):
    _write(tmp_path)
    scan = pd.read_csv(tmp_path / "scan.csv", index_col=0)
    scan.loc["IT", "ratio_medium"] = float("inf")
    scan.to_csv(tmp_path / "scan.csv")
    with pytest.raises(ps.BundleInvalid, match="finite"):
        ps.read_scan(tmp_path)


def test_scan_missing_a_required_column_is_rejected(tmp_path):
    _write(tmp_path)
    scan = pd.read_csv(tmp_path / "scan.csv", index_col=0)
    scan.drop(columns=["quadrant_medium"]).to_csv(tmp_path / "scan.csv")
    with pytest.raises(ps.BundleInvalid, match="column"):
        ps.read_scan(tmp_path)


def test_scan_row_count_must_match_declared_coverage(tmp_path):
    _write(tmp_path)
    scan = pd.read_csv(tmp_path / "scan.csv", index_col=0)
    scan.iloc[:-1].to_csv(tmp_path / "scan.csv")
    with pytest.raises(ps.BundleInvalid, match="declares coverage"):
        ps.read_scan(tmp_path)


def test_a_valid_bundle_still_reads(tmp_path):
    _write(tmp_path)
    assert not ps.read_scan(tmp_path).empty
    assert ps.read_manifest(tmp_path)["schema"] == 1


def test_manifest_metadata_cannot_inject_markup_into_freshness(tmp_path):
    _write(tmp_path)
    import json
    manifest_path = tmp_path / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["coverage"] = "<img src=x onerror=alert(1)>"
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ps.BundleInvalid, match="integers"):
        ps.read_manifest(tmp_path)


def test_scan_rejects_string_booleans(tmp_path):
    _write(tmp_path)
    scan = pd.read_csv(tmp_path / "scan.csv", index_col=0)
    scan["mixed"] = "not-a-bool"
    scan.to_csv(tmp_path / "scan.csv")
    with pytest.raises(ps.BundleInvalid, match="boolean"):
        ps.read_scan(tmp_path)


def test_complete_validation_rejects_a_malformed_drill(tmp_path):
    _write(tmp_path)
    drill = pd.read_csv(tmp_path / "drill_IT.csv", index_col=0)
    drill.drop(columns=["rs_rank"]).to_csv(tmp_path / "drill_IT.csv")
    with pytest.raises(ps.BundleInvalid, match="rs_rank"):
        ps.validate_bundle(tmp_path)


def test_complete_validation_rejects_a_malformed_trail(tmp_path):
    _write(tmp_path)
    trail = pd.read_csv(tmp_path / "trails_medium.csv", index_col=[0, 1])
    trail.iloc[0, trail.columns.get_loc("ratio")] = float("inf")
    trail.to_csv(tmp_path / "trails_medium.csv")
    with pytest.raises(ps.BundleInvalid, match="finite"):
        ps.validate_bundle(tmp_path)


def test_growth_and_benchmark_must_describe_the_same_horizons(tmp_path):
    excess = pd.DataFrame({"1M": [0.02], "3M": [0.05]}, index=["IT"])
    bench = pd.Series({"1M": 0.01, "3M": 0.03})
    ps.write_bundle(tmp_path, _scan(), {"medium": {}}, {},
                    growth=(excess, bench))
    benchmark = pd.read_csv(tmp_path / "growth_benchmark.csv", index_col=0)
    benchmark = benchmark.drop(index="3M")
    benchmark.to_csv(tmp_path / "growth_benchmark.csv")
    with pytest.raises(ps.BundleInvalid, match="horizons"):
        ps.validate_bundle(tmp_path)


def test_failed_directory_swap_restores_previous_generation(tmp_path,
                                                            monkeypatch):
    root = tmp_path / "bundle"
    ps.write_bundle(root, _scan(), {"medium": {}}, {"IT": _drill()})
    real_replace = ps.os.replace

    def fail_new_generation(src, dst):
        source = Path(src)
        if Path(dst) == root and source.name.startswith(".bundle.staging-"):
            raise OSError("rename failed")
        return real_replace(src, dst)

    monkeypatch.setattr(ps.os, "replace", fail_new_generation)
    with pytest.raises(OSError, match="rename failed"):
        ps.write_bundle(root, _scan(), {"medium": {}}, {"IT": _drill()})

    assert ps.read_manifest(root)["sectors"] == ["IT"]
    assert ps.read_drill(root, "IT").loc["INFY", "composite"] == 0.9


def test_nested_bundle_reads_from_previous_complete_release(tmp_path):
    root = tmp_path / "publish"
    nested = root / "themes"
    scan = _theme_scan()
    ps.write_bundle(nested, scan, {"medium": {}}, {},
                    universe_key="themes")
    previous = tmp_path / ".publish.previous"
    root.replace(previous)

    assert ps.read_manifest(nested)["universe_key"] == "themes"


# --- the leaders column ------------------------------------------------------

_LEADERS = {"IT": [("COFORGE", 0.37), ("OFSS", 0.26)],
            "METAL": [("WELCORP", 0.38)]}


def _write_with_leaders(tmp_path, leaders=None, horizon="3M"):
    excess = pd.DataFrame({"3M": [0.05, 0.03]}, index=["IT", "METAL"])
    bench = pd.Series({"3M": 0.02})
    ps.write_bundle(tmp_path, _scan(), {"medium": {"IT": _trail()}},
                    {"IT": _drill()},
                    growth=(excess, bench),
                    leaders=_LEADERS if leaders is None else leaders,
                    leaders_horizon=horizon)


def test_leaders_round_trip_preserves_the_published_order(tmp_path):
    _write_with_leaders(tmp_path)
    leaders, horizon = ps.read_leaders(tmp_path)
    assert horizon == "3M"
    assert leaders["IT"] == [("COFORGE", 0.37), ("OFSS", 0.26)]
    assert leaders["METAL"] == [("WELCORP", 0.38)]


def test_a_bundle_without_leaders_still_reads(tmp_path):
    """Back-compat: the deployed app must keep working on the bundle that is
    already pushed, which predates this column."""
    _write(tmp_path)
    assert not (tmp_path / "leaders.csv").exists()
    assert ps.read_leaders(tmp_path) == ({}, "")
    assert ps.read_manifest(tmp_path)["leaders_horizon"] is None


def test_leaders_with_an_unknown_sector_is_refused(tmp_path):
    _write_with_leaders(tmp_path)
    frame = pd.read_csv(tmp_path / "leaders.csv")
    frame.loc[0, "sector"] = "CRYPTO"
    frame.to_csv(tmp_path / "leaders.csv", index=False)
    with pytest.raises(ps.BundleInvalid, match="unknown sector"):
        ps.read_leaders(tmp_path)


def test_leaders_without_a_valid_horizon_is_refused(tmp_path):
    """The horizon travels in the manifest. Reading the names under the wrong
    label would attribute returns to a stretch they were never measured over."""
    _write_with_leaders(tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    manifest["leaders_horizon"] = "7M"
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ps.BundleInvalid, match="horizon"):
        ps.read_leaders(tmp_path)


def test_validate_bundle_checks_leaders_when_present(tmp_path):
    _write_with_leaders(tmp_path)
    (tmp_path / "leaders.csv").write_text("sector,symbol\nIT,COFORGE\n")
    with pytest.raises(ps.BundleInvalid, match="missing column"):
        ps.validate_bundle(tmp_path)


def test_empty_leaders_writes_no_artifact(tmp_path):
    _write_with_leaders(tmp_path, leaders={})
    assert not (tmp_path / "leaders.csv").exists()
    assert ps.validate_bundle(tmp_path)["leaders_horizon"] is None


def test_manifest_cannot_declare_a_missing_leaders_file(tmp_path):
    _write_with_leaders(tmp_path)
    (tmp_path / "leaders.csv").unlink()
    with pytest.raises(ps.BundleInvalid, match="no leaders.csv"):
        ps.validate_bundle(tmp_path)


def test_leaders_must_be_ranked_and_unique(tmp_path):
    _write_with_leaders(tmp_path)
    frame = pd.read_csv(tmp_path / "leaders.csv")
    it = frame[frame["sector"] == "IT"].index
    frame.loc[it, "excess"] = [0.1, 0.2]
    frame.to_csv(tmp_path / "leaders.csv", index=False)
    with pytest.raises(ps.BundleInvalid, match="not ranked"):
        ps.read_leaders(tmp_path)
