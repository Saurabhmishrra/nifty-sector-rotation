# Design brief — Nifty Sector Rotation

Paste this whole file into Claude Design, attach a screenshot of the current
page, and attach `CONTENT.md` (every real string and number) plus anything you
want from `current-code/`.

---

## 1. What this is

A daily read on **where money is rotating in the Indian stock market.**

There are 16 NSE sector indices — IT, Banks, Pharma, Metals, Realty and so on.
Every trading evening this tool asks two questions about each of them:

1. Is it beating the broad market (the Nifty 500) right now?
2. Is that lead growing or shrinking?

Those two answers are the x and y of a scatter plot, so every sector lands in
one of four corners: **ahead & speeding up**, **ahead but fading**, **behind
but turning**, **behind & slipping**. A sector drifts around that plot over
weeks — hence "rotation". Pick a sector and the page then ranks the individual
stocks inside it.

That's the whole product. One chart, one drill-down, one context strip.

## 2. Who reads it

Two audiences, one page, and this tension is the design problem.

**The owner** — a systematic trader. Wants density, exact numbers, no
hand-holding. Reads it on a desktop, alongside a broker terminal.

**His family and friends** — people who trade Indian equities casually and
know sector names but not "RS-Ratio" or "Chaikin Money Flow". They will open
this on a **phone**, in the **evening after market close**, and give it maybe
thirty seconds. If they can't tell what's working in one look, they close it.

The page currently resolves this by writing for the second group and hiding
the numbers behind a "Show raw numbers" toggle for the first. Keep that split;
design for the phone reader first.

## 3. What the page must do, in order

1. **In one look:** what is working right now, and what is turning.
2. **On request:** where does every sector sit relative to each other.
3. **On request:** which stocks inside one sector are leading.
4. **As background:** how much each sector actually beat the market by, over
   1 / 3 / 6 / 12 months.

Current section order, which is now settled and should not change:

```
masthead                centred, everything below it is left-aligned
four headline cards
─ Where every sector sits ──────────────────────────────
   [ Pick a sector ▾ ]  ← the page's only control
   THE MAP              ← the chart. This is the product.
   STOCKS               ← the same choice, one level down
   (collapsed) every sector as a table
─ How much each sector beat the market by ──────────────
   GROWTH STRIP         ← context, bottom of page
```

**One control governs the whole middle of the page.** Picking a sector grows
its dot on the map, brightens its trail, and fills the stock table below,
whose heading names it ("Leading stocks in Consumer Durables"). There used to
be two dropdowns asking for the same choice twice. Don't reintroduce a second
one — but this control is currently a bare Streamlit `selectbox` and is a good
candidate for something better: a row of sector chips, a segmented control, or
clicking a dot on the map directly.

## 4. Hard constraint: it's a Streamlit app

Read this part before designing anything, or the deliverable won't be usable.

This is Python + [Streamlit](https://streamlit.io). It is **not** React and
won't become React. Streamlit renders its own widgets and I inject CSS on top.

**Fully designable** (I can implement anything you draw):
- Page background, spacing, max-width, all layout
- Typography including **web fonts** — a Google Fonts `@import` works fine
- The masthead, the four cards, section headers — these are already
  hand-written HTML I control completely
- **The Plotly chart** — every colour, font, gridline, marker, annotation
- Any block I choose to hand-write as HTML instead of a Streamlit widget

**Awkward but possible:**
- The two data tables. They use `st.dataframe`, which renders to a `<canvas>`
  that page CSS cannot reach — only the theme in `streamlit-config.toml` gets
  in. **If your design needs styled tables, say so and I'll rebuild them as
  hand-written HTML.** That's a real option and probably the right one. Assume
  I will do it.
- Dropdowns, checkboxes, the sidebar. Restyleable with CSS but it's fiddly and
  breaks on Streamlit upgrades. Keep the design's identity out of these — don't
  make a custom-styled dropdown the signature element.

**Not possible:** anything needing a JS framework, a component library, canvas
animation, or a build step.

## 5. What's wrong with it today

My own critique, so you don't have to be polite about it:

- **There is no typeface choice at all.** Everything is Streamlit's stock
  Source Sans, with a monospace stack for figures, dates and tags. Nothing was
  chosen; it is simply the default. **This is the thing I most want fixed**,
  and it is the single change that would move the page furthest.
- **The palette is the default "trading terminal" dark.** Near-black
  (`#0d0f12`) plus a green accent. It's the look you get when nobody chose a
  look.
- **Four cards of equal visual weight.** Nothing says which to read first,
  so the eye bounces. The first card is the answer to the page's own question
  and it is styled identically to the caveat card at the far right.
- **The chart is the entire idea of the product and it's styled like a default
  Plotly scatter.** This is the biggest miss. It should be the thing someone
  screenshots and sends to a friend.
- **Every section header is the same size**, so the page reads as a flat stack
  of equal blocks rather than a hierarchy.
- **No sense of place.** This is specifically about the Indian equity market
  and it could be about literally anything.

Recently fixed, so don't spend the redesign re-solving these — but do feel free
to overrule any of them if your direction wants something else:

- Sector names used to render in monospace regular. Mono is now reserved for
  what is genuinely read as data: figures, dates, counts, the small uppercase
  tags. Names and prose are set in the body face.
- The column was 1500px wide, which put the centred masthead half a screen
  from a left-aligned heading. It's 1180px now, and section headings carry a
  3px left accent rule so they read as the start of a block.
- Card labels reserve two lines, so a label that wraps doesn't push its value
  below its neighbours'.

## 6. Rules the design must not break

These carry meaning. The hues can change; the semantics cannot.

| Meaning | Currently |
|---|---|
| Ahead of the market, lead growing | green `#3f9e6a` |
| Ahead of the market, lead shrinking | amber `#c9a227` |
| Behind the market, but turning up | blue `#4f86c6` |
| Behind the market, slipping | red `#c05a5a` |
| Too close to call | grey `#6b7280` |
| Structure — axes, gridlines, rails | desaturated teal-grey, never a meaning colour |
| Data is stale | whole page desaturates, no accent colour |

Non-negotiable:
- **Red never means "good"**, anywhere, including progress bars and score
  columns. A high score drawn in red reads as a loss. (This was a real bug.)
- The four directional colours must stay distinguishable **and be
  colour-blind survivable** — pair each with a position, a label, or a shape,
  never colour alone.
- Structural chrome never borrows a directional hue.

## 7. What I want back

Please deliver, in this order:

1. **A token system** — 4–6 named hex values with their roles, and how the
   five semantic colours above map into your palette.
2. **Typography** — 2 or 3 typefaces with explicit roles (display / body /
   numeric-tabular), and a real type scale with weights and tracking. Numbers
   matter here; a face with proper tabular figures is worth choosing
   deliberately. **This is the thing I most want fixed.**
3. **A layout concept**, described in a sentence plus a rough wireframe.
4. **One signature element** — the single thing this page is remembered by.
   My strong suggestion: make it the map. It's a 2×2 with a drift trail per
   sector; there is a lot of room to make that beautiful and legible instead
   of default.
5. **A self-contained HTML + CSS mock** of the full page using the real
   content in `CONTENT.md` — real sector names, real numbers. I'll port it
   into Streamlit myself. Inline SVG for the chart is fine; I'll translate it
   to Plotly.

Mobile matters more than desktop. Show me the phone layout, not just wide.

## 8. What to avoid

Three looks that show up by default and would each be a step sideways:

- Cream `#F4F1EA` background, high-contrast serif display, terracotta accent.
- Near-black background with a single acid-green or vermilion accent — **this
  is what it already is.**
- Broadsheet layout: hairline rules, zero border-radius, dense newsprint
  columns.

Also avoid the crypto-dashboard idiom: glassmorphism, neon gradient borders,
glowing cards, animated number tickers. This tool's whole claim is that it is
honest about a thin edge; it should not look like it's selling something.

Dark is not mandatory. A light or duotone treatment that's genuinely designed
would be a bigger improvement than a better dark one. The only requirement is
that the five semantic colours stay separable against the ground.

## 9. Tone of voice

Already deliberate — please match it, don't overwrite it:

- Plain English, sentence case, no finance jargon on the surface.
- The page never tells anyone to buy anything. It says what *has* happened,
  never what *will*. "Beating the market, and the lead is growing" — not
  "Strong buy signal".
- It's honest about being uncertain: there's a "TREAT AS NOISE" card whose
  entire job is to say *these ones are contradicting themselves, wait*. That
  honesty is the product's character and the design should carry it rather
  than paper over it with confident-looking chrome.

Every exact string is in `CONTENT.md`. Use those, don't write new ones.
