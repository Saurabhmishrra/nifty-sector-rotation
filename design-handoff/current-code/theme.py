"""The visual grammar in one place: palette, fonts, page chrome.

Colour is strict. Green means ahead and extending, amber ahead but fading,
blue behind but turning, red behind and slipping, grey the neutral band.
Structure — axes, rails, grid — is a desaturated teal-grey and never borrows a
direction hue. Data problems desaturate the page; they never get an accent
colour, because amber already means something.
"""
from __future__ import annotations

PALETTE = {
    "bg": "#0d0f12",
    "panel": "#14171c",
    "grid": "#1e232a",
    "text": "#e6e8ea",
    "text_dim": "#8b9199",
    "structure": "#5a6b73",
    "leading": "#3f9e6a",
    "weakening": "#c9a227",
    "improving": "#4f86c6",
    "lagging": "#c05a5a",
    "neutral": "#6b7280",
}

QUADRANT_COLOR = {
    "Leading": PALETTE["leading"],
    "Weakening": PALETTE["weakening"],
    "Improving": PALETTE["improving"],
    "Lagging": PALETTE["lagging"],
    "Neutral": PALETTE["neutral"],
    "N/A": PALETTE["neutral"],
}

MONO = 'ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace'


def fill(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def page_css(degraded: bool = False) -> str:
    degrade = ""
    if degraded:
        degrade = ".stApp { filter: saturate(0.35); }"
    return f"""<style>
    .stApp {{ background: {PALETTE['bg']}; color: {PALETTE['text']}; }}
    .block-container {{ padding-top: 2.5rem; max-width: 1500px; }}
    h1 {{
        font-family: {MONO}; letter-spacing: 0.02em;
        color: {PALETTE['text']} !important; margin-bottom: 0.1rem;
    }}
    h2, h3 {{
        font-family: {MONO}; letter-spacing: 0.06em;
        color: {PALETTE['text']} !important;
    }}
    .cockpit-eyebrow {{
        font-family: {MONO}; font-size: 0.72rem; letter-spacing: 0.18em;
        text-transform: uppercase; color: {PALETTE['text_dim']};
    }}
    /* Centred masthead. The subtitle was set in letterspaced mono uppercase,
       which looked deliberate and read badly; sentence case is the job. */
    .cockpit-header {{ text-align: center; margin-bottom: 1.6rem; }}
    .cockpit-header h1 {{
        font-size: clamp(1.8rem, 4vw, 3rem); margin: 0 0 0.35rem;
        color: {PALETTE['text']};
    }}
    .cockpit-header .cockpit-sub {{
        color: {PALETTE['text_dim']}; font-size: 1rem; margin: 0 0 0.5rem;
    }}
    .cockpit-header .cockpit-freshness {{
        font-family: {MONO}; font-size: 0.78rem; color: {PALETTE['text_dim']};
        margin: 0;
    }}
    .cockpit-header .cockpit-freshness.stale {{
        color: {PALETTE['lagging']}; font-weight: 600;
    }}
    /* the freshness line sits directly under the eyebrow — give it room */
    .cockpit-eyebrow + div {{ margin-top: 0.4rem; }}
    /* One grid, so every card is as tall as the tallest. Per-column cards
       take their natural height and the one whose text wraps stands proud. */
    .cockpit-cards {{
        display: grid; grid-template-columns: repeat(4, 1fr);
        gap: 0.75rem; align-items: stretch;
    }}
    @media (max-width: 1100px) {{
        .cockpit-cards {{ grid-template-columns: repeat(2, 1fr); }}
    }}
    @media (max-width: 620px) {{
        .cockpit-cards {{ grid-template-columns: 1fr; }}
    }}
    .cockpit-card {{
        background: {PALETTE['panel']};
        border: 1px solid {PALETTE['grid']};
        border-left: 3px solid var(--accent, {PALETTE['structure']});
        border-radius: 6px; padding: 0.85rem 1rem;
        display: flex; flex-direction: column;
    }}
    /* push the note to the bottom so the explanations line up across cards */
    .cockpit-card .note {{ margin-top: auto; }}
    .cockpit-card .value {{
        font-family: {MONO}; font-size: 1.05rem; color: {PALETTE['text']};
        margin-top: 0.35rem; line-height: 1.5;
    }}
    .cockpit-card .note {{
        font-size: 0.78rem; color: {PALETTE['text_dim']}; padding-top: 0.5rem;
    }}
    .cockpit-chip {{
        font-family: {MONO}; font-size: 0.72rem; letter-spacing: 0.08em;
        padding: 0.2rem 0.55rem; border-radius: 999px;
        border: 1px solid currentColor;
    }}
    {degrade}
    </style>"""
