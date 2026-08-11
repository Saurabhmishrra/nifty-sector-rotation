# Sector Rotation Scanner

NSE sector rotation & money-flow scanner. RRG relative strength of the 16
Nifty sectoral indices vs Nifty 500, with a stock-level drill-down blending
RS rank, RS-momentum rank, and money-flow confirmation (CMF-20 + NSE
delivery %).

Research tool only — not financial advice.

Spec: `docs/superpowers/specs/2026-08-11-sector-rotation-design.md`

## Setup

    python3.11 -m venv venv
    venv/bin/pip install -r requirements.txt
    venv/bin/pytest          # all green before first use
