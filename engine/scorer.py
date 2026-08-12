"""Composite ranking: RS rank + momentum rank + money-flow rank."""
from __future__ import annotations

import pandas as pd

from engine.moneyflow import confirmation_flag


def _rationale(row: pd.Series) -> str:
    if pd.isna(row["deliv_trend"]):
        deliv = "Deliv n/a"
    else:
        deliv = f"Deliv {row['deliv_trend']:+.1f}pp"
    return (f"RS {row['rs_rank']:.0%} | Mom {row['mom_rank']:.0%} | "
            f"CMF {row['cmf']:+.2f} | {deliv} {row['flag']} | "
            f"mode={row['score_mode']}")


def composite_scores(table: pd.DataFrame, weights: dict[str, float],
                     min_adtv: float, *, require_delivery: bool = True) -> pd.DataFrame:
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
        for col in ("rs_rank", "mom_rank", "mf_rank", "composite"):
            out[col] = pd.Series(dtype=float)
        out["flag"] = pd.Series(dtype=str)
        out["score_mode"] = pd.Series(dtype=str)
        out["rationale"] = pd.Series(dtype=str)
        return out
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
