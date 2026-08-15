# Design handoff

For taking the dashboard to Claude Design (or any designer).

## What to send

1. **`BRIEF.md`** — paste this whole file first. Product, audience, hard
   constraints, what's wrong now, what to deliver.
2. **`CONTENT.md`** — every real string and number. Attach it so the mock
   comes back with actual sector names, not lorem ipsum.
3. **A screenshot of the current page** — take it yourself from the running
   dashboard, full page, on both desktop and phone width if you can. This is
   the one thing I can't put in the folder for you and it's the fastest way to
   communicate "this looks bad".

`current-code/` is optional. Send `theme.py` if you want the designer to see
the existing tokens, and `copy.py` for the full string list. The rest is only
useful if they ask how something is built.

## What good output looks like

An HTML + CSS mock of the whole page, self-contained, using the real content.
Not React, not a component library, no build step — see §4 of the brief for
why. I'll port whatever comes back into Streamlit.

## Files

| File | What it is |
|---|---|
| `BRIEF.md` | The brief. Start here. |
| `CONTENT.md` | Real strings and real numbers. |
| `current-code/theme.py` | Current palette and page CSS. |
| `current-code/copy.py` | Every user-facing string. |
| `current-code/rrg_chart.py` | The Plotly chart. |
| `current-code/summary.py` | The four headline cards. |
| `current-code/tables.py` | Stock and sector tables. |
| `current-code/growth.py` | The growth strip. |
| `current-code/app.py` | Page composition and section order. |
| `current-code/streamlit-config.toml` | Pinned Streamlit theme — the only thing that reaches `st.dataframe`. |
