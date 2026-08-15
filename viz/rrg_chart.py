"""The map. One rule: everything is a position relative to the market, and
the centerline at 100 is the only reference."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from config import defaults
from viz import copy as C
from viz.theme import MONO, PALETTE, QUADRANT_COLOR, fill

# Sixteen trails at full strength is spaghetti, so the resting state is
# texture: every trail faint. Highlighting one is what makes it readable.
_TRAIL_WIDTH = {"highlighted": 2.4, "resting": 1.0, "dimmed": 0.7}
# `dimmed` used to be 0.07, which was right when "nothing highlighted" was the
# normal state and dimming was the exception. A sector is always in focus now,
# so 0.07 would erase the other fifteen paths entirely instead of leaving them
# as the context that makes the bright one mean something.
_TRAIL_ALPHA = {"highlighted": 0.85, "resting": 0.22, "dimmed": 0.13}


def _bounds(values: pd.Series, floor: float, ceil: float, pad: float):
    if not len(values) or values.isna().all():
        return floor - pad, ceil + pad
    lo = min(values.min(), floor) - pad
    hi = max(values.max(), ceil) + pad
    return lo, hi


def rrg_figure(snap: pd.DataFrame, window: str,
               trails: dict[str, pd.DataFrame] | None = None,
               highlight: str | None = None) -> go.Figure:
    x = snap[f"ratio_{window}"]
    y = snap[f"mom_{window}"]
    quadrants = snap[f"quadrant_{window}"]
    mixed = snap["mixed"].fillna(False).astype(bool)

    lo_x, hi_x = _bounds(x, 98.0, 102.0, 0.6)
    lo_y, hi_y = _bounds(y, 98.0, 102.0, 0.6)

    fig = go.Figure()

    regions = [
        ("Leading", 100, hi_x, 100, hi_y, "right", "top"),
        ("Weakening", 100, hi_x, lo_y, 100, "right", "bottom"),
        ("Lagging", lo_x, 100, lo_y, 100, "left", "bottom"),
        ("Improving", lo_x, 100, 100, hi_y, "left", "top"),
    ]
    for key, x0, x1, y0, y1, xside, yside in regions:
        color = QUADRANT_COLOR[key]
        fig.add_shape(type="rect", x0=x0, x1=x1, y0=y0, y1=y1,
                      fillcolor=fill(color, 0.06), line_width=0, layer="below")
        text = C.quadrant_copy(key)
        fig.add_annotation(
            x=x1 if xside == "right" else x0,
            y=y1 if yside == "top" else y0,
            xanchor="right" if xside == "right" else "left",
            yanchor="top" if yside == "top" else "bottom",
            xshift=-10 if xside == "right" else 10,
            yshift=-8 if yside == "top" else 8,
            text=f"<b>{text.plain}</b><br><span style='font-size:0.72em'>"
                 f"{text.technical}</span>",
            showarrow=False, align="right" if xside == "right" else "left",
            font=dict(family=MONO, size=11, color=fill(color, 0.75)))

    # the neutral band is structure, drawn under everything
    band = defaults.RRG_NEUTRAL_BAND
    fig.add_shape(type="rect", x0=100 - band, x1=100 + band, y0=lo_y, y1=hi_y,
                  fillcolor=fill(PALETTE["neutral"], 0.05), line_width=0,
                  layer="below")
    fig.add_shape(type="rect", x0=lo_x, x1=hi_x, y0=100 - band, y1=100 + band,
                  fillcolor=fill(PALETTE["neutral"], 0.05), line_width=0,
                  layer="below")

    # trails first so the current dots sit on top of them
    for name, frame in (trails or {}).items():
        if frame.empty:
            continue
        if highlight is None:
            state = "resting"
        else:
            state = "highlighted" if name == highlight else "dimmed"
        quadrant = quadrants.get(name, "N/A") if name in quadrants.index else "N/A"
        color = QUADRANT_COLOR.get(quadrant, PALETTE["neutral"])
        fig.add_trace(go.Scatter(
            # linear, not spline: a spline overshoots between noisy weekly
            # points and invents loops the sector never traded through.
            x=frame["ratio"], y=frame["mom"], mode="lines", name=f"trail-{name}",
            line=dict(color=fill(color, _TRAIL_ALPHA[state]),
                      width=_TRAIL_WIDTH[state], shape="linear"),
            hoverinfo="skip", showlegend=False))

    # Dots never dim. Sixteen labelled positions *are* the map, and one sector
    # is always in focus now that a single control drives this and the stock
    # table, so subtractive emphasis would leave fifteen sectors permanently
    # washed out. Focus is additive instead: the chosen sector's dot grows.
    # Trails still dim — that is where the spaghetti was.
    face, edge, sizes = [], [], []
    for name in snap.index:
        color = QUADRANT_COLOR.get(quadrants.loc[name], PALETTE["neutral"])
        edge.append(color)
        face.append("rgba(0,0,0,0)" if mixed.loc[name] else color)
        sizes.append(20 if name == highlight else 12)

    fig.add_trace(go.Scatter(
        x=x, y=y, mode="markers+text",
        text=[C.sector_name(k) for k in snap.index],
        textposition="top center", name="sectors", showlegend=False,
        textfont=dict(family=MONO, size=11, color=PALETTE["text"]),
        marker=dict(size=sizes, color=face, line=dict(color=edge, width=2)),
        customdata=[[C.quadrant_copy(q).plain] for q in quadrants],
        hovertemplate="<b>%{text}</b><br>%{customdata[0]}"
                      "<br>strength %{x:.2f} · momentum %{y:.2f}<extra></extra>"))

    fig.add_vline(x=100, line=dict(color=PALETTE["structure"], width=1, dash="dot"))
    fig.add_hline(y=100, line=dict(color=PALETTE["structure"], width=1, dash="dot"))

    fig.update_layout(
        height=640, showlegend=False,
        paper_bgcolor=PALETTE["bg"], plot_bgcolor=PALETTE["bg"],
        margin=dict(t=46, b=64, l=72, r=24),   # room for the momentum note
        font=dict(family=MONO, color=PALETTE["text_dim"]),
        xaxis=dict(title=dict(
            text=f"{C.AXIS_X.title}<br><span style='font-size:0.78em'>"
                 f"{C.AXIS_X.subtitle}</span>", font=dict(size=12)),
            range=[lo_x, hi_x], gridcolor=PALETTE["grid"],
            zeroline=False, showline=False),
        # The y subtitle is NOT put in the axis title: Plotly rotates it 90°
        # and a rotated sentence is unreadable. It goes above the axis instead.
        yaxis=dict(title=dict(text=C.AXIS_Y.title, font=dict(size=12)),
                   range=[lo_y, hi_y], gridcolor=PALETTE["grid"],
                   zeroline=False, showline=False),
        hoverlabel=dict(font_family=MONO))

    fig.add_annotation(
        xref="paper", yref="paper", x=0, y=1.045, xanchor="left",
        text=C.AXIS_Y.subtitle, showarrow=False,
        font=dict(family=MONO, size=11, color=PALETTE["text_dim"]))
    return fig
