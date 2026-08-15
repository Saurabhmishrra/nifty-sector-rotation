"""Composite ranking: RS rank + momentum rank + money-flow rank."""
from __future__ import annotations

import pandas as pd

from config import defaults
from engine.moneyflow import confirmation_flag


def _refused(table: pd.DataFrame, reason: str) -> pd.DataFrame:
    """An empty result that says why, so a refusal is never silent."""
    out = table.iloc[0:0].copy()
    for col in ("rs_rank", "mom_rank", "mf_rank", "composite"):
        out[col] = pd.Series(dtype=float)
    for col in ("flag", "score_mode", "rationale"):
        out[col] = pd.Series(dtype=str)
    out.attrs["refused"] = reason
    return out


def _rationale(row: pd.Series) -> str:
    if pd.isna(row["deliv_trend"]):
        deliv = "Deliv n/a"
    else:
        deliv = f"Deliv {row['deliv_trend']:+.1f}pp"
    return (f"RS {row['rs_rank']:.0%} | Mom {row['mom_rank']:.0%} | "
            f"CMF {row['cmf']:+.2f} | {deliv} {row['flag']} | "
            f"mode={row['score_mode']}")


def composite_scores(table: pd.DataFrame, weights: dict[str, float],
                     min_adtv: float, *, require_delivery: bool = True,
                     min_cohort: int | None = None) -> pd.DataFrame:
    required_weights = {"rs", "momentum", "moneyflow"}
    if set(weights) != required_weights or any(v < 0 for v in weights.values()):
        raise ValueError(f"weights must be non-negative values for {sorted(required_weights)}")
    if abs(sum(weights.values()) - 1.0) > 1e-9:
        raise ValueError("weights must sum to one")
    out = table[table["adtv"] >= min_adtv].copy()
    required = ["ratio_vs_sector", "mom_vs_sector", "cmf"]
    if require_delivery:
        required.append("deliv_trend")
    out = out.dropna(subset=required)
    if out.empty:
        return _refused(table, "no constituent cleared liquidity and completeness")
    # Percentile ranks need a cohort to be meaningful. Over one name every
    # rank is 1.0, so the worst stock in a truncated sector scores a perfect
    # composite. Refuse rather than publish a confident-looking artifact.
    floor = defaults.MIN_COHORT if min_cohort is None else min_cohort
    if len(out) < floor:
        return _refused(
            table, f"cohort of {len(out)} is below the minimum of {floor}")
    out["rs_rank"] = out["ratio_vs_sector"].rank(pct=True)
    out["mom_rank"] = out["mom_vs_sector"].rank(pct=True)
    cmf_rank = out["cmf"].rank(pct=True)
    if require_delivery:
        deliv_rank = out["deliv_trend"].rank(pct=True)
        out["mf_rank"] = pd.concat([cmf_rank, deliv_rank], axis=1).mean(axis=1)
        out["score_mode"] = "cmf+delivery"
    else:
        out["mf_rank"] = cmf_rank
        out["score_mode"] = "cmf-only"
    out["composite"] = (weights["rs"] * out["rs_rank"]
                        + weights["momentum"] * out["mom_rank"]
                        + weights["moneyflow"] * out["mf_rank"])
    out["flag"] = [confirmation_flag(c, d)
                   for c, d in zip(out["cmf"], out["deliv_trend"])]
    out["rationale"] = out.apply(_rationale, axis=1)
    return out.sort_values("composite", ascending=False)
