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
    out = scorer.composite_scores(_table(), WEIGHTS, min_adtv=5e7)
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
    out = scorer.composite_scores(_table(), WEIGHTS, min_adtv=5e7)
    assert out.loc["A", "flag"] == "CONFIRMED"
    assert out.loc["B", "flag"] == "PARTIAL"
    assert out.loc["C", "flag"] == "PARTIAL"
    assert "RS 100%" in out.loc["A", "rationale"]
    assert "CONFIRMED" in out.loc["A", "rationale"]


def test_explicit_no_delivery_mode_uses_cmf_only():
    t = _table().drop(index="D")
    t["deliv_trend"] = np.nan
    out = scorer.composite_scores(t, WEIGHTS, min_adtv=5e7,
                                  require_delivery=False)
    # mf_rank == cmf rank alone: A=1, B=1/3, C=2/3
    assert out.loc["A", "mf_rank"] == pytest.approx(1.0)
    assert out.loc["B", "mf_rank"] == pytest.approx(1 / 3, abs=1e-6)
    assert (out["flag"] == "N/A").all()
    assert (out["score_mode"] == "cmf-only").all()


def test_required_delivery_drops_only_incomplete_rows_before_ranking():
    t = _table().drop(index="D")
    t.loc["A", "deliv_trend"] = np.nan
    out = scorer.composite_scores(t, WEIGHTS, min_adtv=5e7,
                                  require_delivery=True)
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
    out = scorer.composite_scores(t, WEIGHTS, min_adtv=5e7)
    assert "C" not in out.index
