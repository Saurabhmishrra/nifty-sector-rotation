"""CLI: sector rotation scan and stock drill-down."""
from __future__ import annotations

import argparse

import pandas as pd
from rich.console import Console
from rich.table import Table

import pipeline
from config import defaults


def _fmt(v, spec=".2f"):
    return "n/a" if pd.isna(v) else format(v, spec)


def render_scan(snap: pd.DataFrame) -> Table:
    as_of = snap.attrs.get("as_of")
    coverage = snap.attrs.get("coverage", len(snap))
    universe_key = snap.attrs.get("universe_key", defaults.DEFAULT_UNIVERSE)
    universe = snap.attrs.get(
        "universe", len(defaults.universe_indices(universe_key)))
    label = defaults.UNIVERSE_LABELS[universe_key]
    noun = defaults.UNIVERSE_NOUNS[universe_key].title()
    suffix = f" · as of {pd.Timestamp(as_of).date()}" if as_of is not None else ""
    t = Table(title=f"{label} RRG vs Nifty 500 ({defaults.RANK_WINDOW} window; "
                    f"coverage {coverage}/{universe}){suffix}")
    for col in (noun, "RSR 10d", "RSR 21d", "RSR 63d", "Mom 21d",
                "Quadrant", "Direction", "Mixed"):
        t.add_column(col)
    for name, row in snap.iterrows():
        style = {"Leading": "green", "Improving": "cyan", "Neutral": "dim",
                 "Weakening": "yellow", "Lagging": "red"}.get(
                     row["quadrant_medium"], "")
        t.add_row(name, _fmt(row["ratio_short"]), _fmt(row["ratio_medium"]),
                  _fmt(row["ratio_long"]), _fmt(row["mom_medium"]),
                  row["quadrant_medium"], row["direction"],
                  "⚠ mixed" if row["mixed"] else "", style=style)
    return t


def render_drill(sector: str, scored: pd.DataFrame) -> Table:
    priced = scored.attrs.get("priced")
    constituents = scored.attrs.get("constituents")
    coverage = (f" · priced {priced}/{constituents}"
                if priced is not None and constituents is not None else "")
    t = Table(title=f"{sector}: top stocks by composite score{coverage}")
    for col in ("Stock", "Score", "RS vs index", "Mom vs index",
                "RS vs mkt", "CMF", "Deliv", "Flag"):
        t.add_column(col)
    for sym, row in scored.iterrows():
        style = {"CONFIRMED": "green", "PARTIAL": "yellow",
                 "WEAK": "red"}.get(row["flag"], "")
        t.add_row(sym, _fmt(row["composite"], ".3f"),
                  _fmt(row["ratio_vs_sector"]), _fmt(row["mom_vs_sector"]),
                  _fmt(row["ratio_vs_market"]), _fmt(row["cmf"]),
                  _fmt(row["deliv_trend"], "+.1f"), row["flag"], style=style)
    return t


def print_drill(console: Console, sector: str, scored: pd.DataFrame) -> None:
    if scored.empty:
        console.print(f"[dim]{sector}: nothing to rank "
                      f"(no history, or no constituent cleared the filters).[/dim]")
        return
    console.print(render_drill(sector, scored))
    for sym, row in scored.iterrows():
        console.print(f"  [bold]{sym}[/bold] — {row['rationale']}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sector_rotation")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="rank all sectors vs Nifty 500")
    p_scan.add_argument("--refresh", action="store_true")
    p_scan.add_argument("--universe", choices=sorted(defaults.UNIVERSE_KEYS),
                        default=defaults.DEFAULT_UNIVERSE)
    p_scan.add_argument("--drill-leading", action="store_true",
                        help="also drill into every Leading sector")
    p_scan.add_argument("--drill-candidates", action="store_true",
                        help="drill Leading and accelerating Improving sectors")
    p_scan.add_argument("--no-delivery", action="store_true")

    p_drill = sub.add_parser("drill", help="rank stocks inside one sector")
    p_drill.add_argument("sector", choices=sorted(defaults.INDICES))
    p_drill.add_argument("--top", type=int, default=10)
    p_drill.add_argument("--refresh", action="store_true")
    p_drill.add_argument("--no-delivery", action="store_true")

    args = parser.parse_args(argv)
    console = Console()

    if args.command == "scan":
        snap = pipeline.sector_scan(refresh=args.refresh,
                                    capture_membership=args.refresh,
                                    universe_key=args.universe)
        console.print(render_scan(snap))
        if args.drill_leading or args.drill_candidates:
            mask = snap["quadrant_medium"] == "Leading"
            if args.drill_candidates:
                mask |= ((snap["quadrant_medium"] == "Improving")
                         & (snap["direction"] == "accelerating"))
            candidates = snap[mask].index
            if candidates.empty:
                console.print("[dim]No sector currently meets the drill criteria.[/dim]")
            for sector in candidates:
                scored = pipeline.sector_drill(
                    sector, refresh=args.refresh,
                    include_delivery=not args.no_delivery)
                print_drill(console, sector, scored)
    else:
        scored = pipeline.sector_drill(
            args.sector, top=args.top, refresh=args.refresh,
            include_delivery=not args.no_delivery)
        print_drill(console, args.sector, scored)


if __name__ == "__main__":
    main()
