import pandas as pd

from viz import rrg_chart
from viz.theme import QUADRANT_COLOR


def _snap():
    return pd.DataFrame(
        {"ratio_medium": [102.0, 98.0, 100.0],
         "mom_medium": [101.0, 98.5, 100.0],
         "quadrant_medium": ["Leading", "Lagging", "Neutral"],
         "mixed": [False, True, False]},
        index=["IT", "METAL", "FMCG"])


def _trail():
    return pd.DataFrame({"ratio": [101.0, 101.5, 102.0],
                         "mom": [100.2, 100.6, 101.0]},
                        index=pd.bdate_range("2026-07-01", periods=3))


def _marker_trace(fig):
    return next(t for t in fig.data if t.mode and "markers" in t.mode)


def test_four_quadrant_regions_are_shaded():
    fig = rrg_chart.rrg_figure(_snap(), "medium")
    rects = [s for s in fig.layout.shapes if s.type == "rect"]
    assert len([r for r in rects if r.layer == "below"]) >= 4


def test_quadrants_are_labelled_in_plain_english():
    fig = rrg_chart.rrg_figure(_snap(), "medium")
    text = " ".join(a.text for a in fig.layout.annotations)
    for plain in ("AHEAD & SPEEDING UP", "AHEAD BUT FADING",
                  "BEHIND BUT TURNING", "BEHIND & SLIPPING"):
        assert plain in text


def test_mixed_rows_render_hollow_and_confirmed_rows_filled():
    fig = rrg_chart.rrg_figure(_snap(), "medium")
    trace = _marker_trace(fig)
    face = dict(zip(trace.text, trace.marker.color))
    assert face["Metals"] == "rgba(0,0,0,0)"          # hollow: mixed flag set
    assert face["IT"] == QUADRANT_COLOR["Leading"]    # filled: agrees


def test_neutral_row_uses_the_neutral_colour():
    fig = rrg_chart.rrg_figure(_snap(), "medium")
    trace = _marker_trace(fig)
    edge = dict(zip(trace.text, trace.marker.line.color))
    assert edge["FMCG"] == QUADRANT_COLOR["Neutral"]


def test_trails_are_drawn_only_when_supplied():
    without = rrg_chart.rrg_figure(_snap(), "medium")
    with_trail = rrg_chart.rrg_figure(_snap(), "medium", trails={"IT": _trail()})
    assert len(with_trail.data) > len(without.data)
    assert any(t.mode == "lines" for t in with_trail.data)


def test_trails_rest_faint_so_sixteen_of_them_are_texture_not_spaghetti():
    """With nothing highlighted every trail must be faint. Drawing them all
    strong is what turns a 16-sector map into spaghetti."""
    fig = rrg_chart.rrg_figure(_snap(), "medium",
                               trails={"IT": _trail(), "METAL": _trail()})
    lines = [t for t in fig.data if t.mode == "lines"]
    assert lines
    for trace in lines:
        assert trace.line.width <= 1.0
        alpha = float(trace.line.color.rsplit(",", 1)[1].rstrip(")"))
        assert alpha <= 0.25


def test_highlight_dims_the_others():
    fig = rrg_chart.rrg_figure(_snap(), "medium",
                               trails={"IT": _trail(), "METAL": _trail()},
                               highlight="IT")
    widths = {t.name: t.line.width for t in fig.data if t.mode == "lines"}
    assert widths["trail-IT"] > widths["trail-METAL"]


def test_axis_titles_explain_the_centerline():
    fig = rrg_chart.rrg_figure(_snap(), "medium")
    assert "100" in fig.layout.xaxis.title.text
    assert "MOMENTUM" in fig.layout.yaxis.title.text


def test_momentum_explanation_is_horizontal_not_a_rotated_axis_title():
    """Plotly rotates y-axis titles 90°, and a rotated sentence is unreadable,
    so the explanation must live in an annotation instead."""
    fig = rrg_chart.rrg_figure(_snap(), "medium")
    assert "strength building" not in fig.layout.yaxis.title.text
    notes = [a.text for a in fig.layout.annotations]
    assert any("strength building" in n for n in notes)


def test_axes_always_span_the_centerline():
    # all sectors on one side must still show the full quadrant map
    snap = _snap()
    snap[["ratio_medium", "mom_medium"]] = 105.0
    fig = rrg_chart.rrg_figure(snap, "medium")
    rects = [s for s in fig.layout.shapes if s.type == "rect"]
    xs = [s.x0 for s in rects] + [s.x1 for s in rects]
    ys = [s.y0 for s in rects] + [s.y1 for s in rects]
    assert min(xs) < 100.0 < max(xs)
    assert min(ys) < 100.0 < max(ys)


def test_empty_snapshot_does_not_raise():
    empty = _snap().iloc[0:0]
    fig = rrg_chart.rrg_figure(empty, "medium")
    assert fig is not None


def test_focus_grows_a_dot_and_never_dims_the_others():
    """All sixteen dots are the map even when crowded labels move to hover."""
    fig = rrg_chart.rrg_figure(_snap(), "medium", highlight="IT")
    dots = _marker_trace(fig)
    sizes = dict(zip(dots.text, dots.marker.size))
    assert sizes["IT"] > sizes["Metals"]
    # every outline stays a solid hue; a faded dot would be an rgba(...,0.35)
    assert all(str(c).startswith("#") for c in dots.marker.line.color)


def test_crowded_labels_never_overprint_and_focus_always_keeps_its_name():
    names = ["HEALTHCARE", "INFRA", "ENERGY", "OIL_GAS",
             "FMCG", "FIN_SERVICE", "BANK", "PVT_BANK"]
    snap = pd.DataFrame(
        {"ratio_medium": [99.88, 99.91, 99.94, 99.97,
                          100.00, 100.03, 100.06, 100.09],
         "mom_medium": [100.12, 100.10, 100.08, 100.06,
                        100.04, 100.02, 100.00, 99.98],
         "quadrant_medium": ["Neutral"] * len(names),
         "mixed": [False] * len(names)}, index=names)

    fig = rrg_chart.rrg_figure(snap, "medium", highlight="HEALTHCARE")
    label_trace = next(t for t in fig.data if t.name == "labels")
    shown = [text for text in label_trace.text if text]

    assert "Healthcare" in shown
    assert len(shown) < len(names), "colliding labels should move to hover"
    assert set(_marker_trace(fig).text) == {
        "Healthcare", "Infrastructure", "Energy", "Oil & Gas", "FMCG",
        "Financial Services", "Banks", "Private Banks"}


def test_unfocused_trails_stay_visible_as_context():
    """0.07 alpha erased them outright once focus became the normal state."""
    fig = rrg_chart.rrg_figure(_snap(), "medium",
                               trails={"IT": _trail(), "METAL": _trail()},
                               highlight="IT")
    alphas = {t.name: float(t.line.color.rsplit(",", 1)[1].rstrip(")"))
              for t in fig.data if t.mode == "lines"}
    assert alphas["trail-IT"] > alphas["trail-METAL"] >= 0.1
