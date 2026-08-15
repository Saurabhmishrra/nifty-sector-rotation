import numpy as np
import pandas as pd
import pytest

from engine import scorer

WEIGHTS = {"rs": 0.40, "momentum": 0.30, "moneyflow": 0.30}


def _table():
    return pd.DataFrame(
        {
            "ratio_vs_sector": [102.0, 101.0, 99.0, 103.0],
            "mom_vs_sector": [99.0, 102.0, 101.0, 104.0],
            "ratio_vs_market": [101.0, 100.5, 99.5, 102.0],
            "cmf": [0.2, -0.1, 0.1, 0.3],
            "deliv_trend": [2.0, 1.0, -1.0, 3.0],
            "adtv": [1e8, 2e8, 3e8, 1e6],   # D fails the 5cr liquidity floor
        },
        index=["A", "B", "C", "D"],
    )


def test_liquidity_filter_and_ordering():
    out = scorer.composite_scores(_table(), WEIGHTS, min_adtv=5e7, min_cohort=1)
    assert "D" not in out.index
    # hand-computed: rs_rank A=1, B=2/3, C=1/3 ; mom_rank A=1/3, B=1, C=2/3
    # cmf_rank A=1, B=1/3, C=2/3 ; deliv_rank A=1, B=2/3, C=1/3
    # mf_rank A=1, B=0.5, C=0.5
    # composite A=0.8, B=0.71667, C=0.48333
    assert list(out.index) == ["A", "B", "C"]
    assert out.loc["A", "composite"] == pytest.approx(0.8)
    assert out.loc["B", "composite"] == pytest.approx(0.716667, abs=1e-4)
    assert out.loc["C", "composite"] == pytest.approx(0.483333, abs=1e-4)


def test_flags_and_rationale():
    out = scorer.composite_scores(_table(), WEIGHTS, min_adtv=5e7, min_cohort=1)
    assert out.loc["A", "flag"] == "CONFIRMED"
    assert out.loc["B", "flag"] == "PARTIAL"
    assert out.loc["C", "flag"] == "PARTIAL"
    assert "RS 100%" in out.loc["A", "rationale"]
    assert "CONFIRMED" in out.loc["A", "rationale"]


def test_explicit_no_delivery_mode_uses_cmf_only():
    t = _table().drop(index="D")
    t["deliv_trend"] = np.nan
    out = scorer.composite_scores(t, WEIGHTS, min_adtv=5e7,
                                  require_delivery=False, min_cohort=1)
    # mf_rank == cmf rank alone: A=1, B=1/3, C=2/3
    assert out.loc["A", "mf_rank"] == pytest.approx(1.0)
    assert out.loc["B", "mf_rank"] == pytest.approx(1 / 3, abs=1e-6)
    assert (out["flag"] == "N/A").all()
    assert (out["score_mode"] == "cmf-only").all()


def test_required_delivery_drops_only_incomplete_rows_before_ranking():
    t = _table().drop(index="D")
    t.loc["A", "deliv_trend"] = np.nan
    out = scorer.composite_scores(t, WEIGHTS, min_adtv=5e7,
                                  require_delivery=True, min_cohort=1)
    assert "A" not in out.index
    assert set(out.index) == {"B", "C"}
    assert (out["score_mode"] == "cmf+delivery").all()


def test_invalid_weights_rejected():
    with pytest.raises(ValueError, match="sum to one"):
        scorer.composite_scores(_table(), {"rs": .4, "momentum": .3,
                                           "moneyflow": .2}, 0)


def test_nan_rs_rows_dropped():
    t = _table().drop(index="D")
    t.loc["C", "ratio_vs_sector"] = np.nan
    out = scorer.composite_scores(t, WEIGHTS, min_adtv=5e7, min_cohort=1)
    assert "C" not in out.index


# --- review finding 3: percentile ranks over a tiny cohort are degenerate ---

def _row(ratio, mom, cmf, deliv, adtv=1e9):
    return {"ratio_vs_sector": ratio, "mom_vs_sector": mom,
            "ratio_vs_market": ratio, "cmf": cmf, "deliv_trend": deliv,
            "adtv": adtv}


def test_lone_survivor_is_not_ranked_at_all():
    """A single name that is worst on every axis scored a perfect 1.000,
    because rank(pct=True) over one row is 1.0 by construction."""
    one = pd.DataFrame({k: [v] for k, v in _row(99.0, 98.0, -0.4, -9.0).items()},
                       index=["LONE"])
    out = scorer.composite_scores(one, WEIGHTS, min_adtv=5e7)
    assert out.empty


def test_cohort_below_the_minimum_is_refused():
    rows = {f"S{i}": _row(100.0 + i, 100.0 + i, 0.1 * i, float(i))
            for i in range(4)}                      # 4 < MIN_COHORT (5)
    out = scorer.composite_scores(pd.DataFrame(rows).T, WEIGHTS, min_adtv=5e7)
    assert out.empty


def test_cohort_at_the_minimum_still_ranks():
    rows = {f"S{i}": _row(100.0 + i, 100.0 + i, 0.1 * i, float(i))
            for i in range(5)}                      # exactly MIN_COHORT
    out = scorer.composite_scores(pd.DataFrame(rows).T, WEIGHTS, min_adtv=5e7)
    assert len(out) == 5
    assert out["composite"].max() <= 1.0


def test_refusal_reason_is_recorded_not_silent():
    one = pd.DataFrame({k: [v] for k, v in _row(99.0, 98.0, -0.4, -9.0).items()},
                       index=["LONE"])
    out = scorer.composite_scores(one, WEIGHTS, min_adtv=5e7)
    assert "cohort" in out.attrs.get("refused", "").lower()
