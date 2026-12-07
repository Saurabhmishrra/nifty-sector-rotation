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

# Plotly does not avoid collisions for scatter text. Plan against a deliberately
# narrow plot so a layout that is clean here remains clean on wider screens.
_LABEL_CANVAS = (300.0, 500.0)
_LABEL_POSITIONS = (
    ("top center", 0, -1), ("bottom center", 0, 1),
    ("middle right", 1, 0), ("middle left", -1, 0),
    ("top right", 1, -1), ("top left", -1, -1),
    ("bottom right", 1, 1), ("bottom left", -1, 1),
)


def _bounds(values: pd.Series, floor: float, ceil: float, pad: float):
    if not len(values) or values.isna().all():
        return floor - pad, ceil + pad
    lo = min(values.min(), floor) - pad
    hi = max(values.max(), ceil) + pad
    return lo, hi


def _overlaps(a, b, gap: float = 4.0) -> bool:
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0]
                or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def _label_plan(x: pd.Series, y: pd.Series, labels: list[str],
                bounds: tuple[float, float, float, float],
                highlight: str | None) -> tuple[list[str], list[str]]:
    """Choose collision-free Plotly text positions on a compact canvas.

    A label that cannot fit without covering an earlier one is omitted from
    the static layer but remains available in the marker hover. The focused
    index is placed first and therefore never loses its label.
    """
    lo_x, hi_x, lo_y, hi_y = bounds
    canvas_w, canvas_h = _LABEL_CANVAS
    span_x = max(hi_x - lo_x, 1e-9)
    span_y = max(hi_y - lo_y, 1e-9)
    points = []
    for i, key in enumerate(x.index):
        if pd.isna(x.iloc[i]) or pd.isna(y.iloc[i]):
            continue
        px = (float(x.iloc[i]) - lo_x) / span_x * canvas_w
        py = (hi_y - float(y.iloc[i])) / span_y * canvas_h
        points.append((i, key, px, py))

    # Isolated labels are cheapest to retain. The focused point has absolute
    # priority; source order settles exact ties deterministically.
    nearest = {}
    for i, _, px, py in points:
        distances = [((px - qx) ** 2 + (py - qy) ** 2) ** 0.5
                     for j, _, qx, qy in points if j != i]
        nearest[i] = min(distances, default=float("inf"))
    ordered = sorted(points, key=lambda p: (
        0 if p[1] == highlight else 1, -nearest[p[0]], p[0]))

    visible = [""] * len(labels)
    positions = ["top center"] * len(labels)
    occupied = []
    for i, _, px, py in ordered:
        width = min(154.0, max(42.0, len(labels[i]) * 7.2))
        height = 18.0
        # Labels live in their own text-only trace. Plotly therefore anchors
        # them at the data point itself; it does not reserve the marker's
        # radius as clearance. Modelling a marker gap here looks nicer on
        # paper but lets a top label and a bottom label overlap in the actual
        # SVG when two points share nearly the same y-coordinate.
        marker_gap = 0.0
        for position, dx, dy in _LABEL_POSITIONS:
            cx = px + dx * (marker_gap + width / 2)
            cy = py + dy * (marker_gap + height / 2)
            box = (cx - width / 2, cy - height / 2,
                   cx + width / 2, cy + height / 2)
            inside = (box[0] >= 0 and box[1] >= 0
                      and box[2] <= canvas_w and box[3] <= canvas_h)
            if inside and not any(_overlaps(box, other) for other in occupied):
                visible[i] = labels[i]
                positions[i] = position
                occupied.append(box)
                break
    return visible, positions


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

    # Dots never dim: all sixteen positions are the map. Focus is additive —
    # the chosen sector's dot grows — while labels that cannot fit safely move
    # to hover. Trails still dim; that is where the spaghetti was.
    face, edge, sizes = [], [], []
    for name in snap.index:
        color = QUADRANT_COLOR.get(quadrants.loc[name], PALETTE["neutral"])
        edge.append(color)
        face.append("rgba(0,0,0,0)" if mixed.loc[name] else color)
        sizes.append(20 if name == highlight else 12)

    labels = [C.sector_name(k) for k in snap.index]
    visible_labels, label_positions = _label_plan(
        x, y, labels, (lo_x, hi_x, lo_y, hi_y), highlight)
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="markers", text=labels,
        name="sectors", showlegend=False,
        marker=dict(size=sizes, color=face, line=dict(color=edge, width=2)),
        customdata=[[label, C.quadrant_copy(q).plain]
                    for label, q in zip(labels, quadrants)],
        hovertemplate="<b>%{text}</b><br>%{customdata[1]}"
                      "<br>strength %{x:.2f} · momentum %{y:.2f}<extra></extra>"))
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="text", text=visible_labels,
        textposition=label_positions, name="labels", showlegend=False,
        textfont=dict(family=MONO, size=11, color=PALETTE["text"]),
        hoverinfo="skip"))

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
