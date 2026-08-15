# Real content — use these exact strings and numbers

Everything below is live output from 14 Aug 2026. Build the mock with this,
not with placeholder text. The copy is deliberate and already tested; please
don't rewrite it.

---

## Masthead

```
Nifty Sector Rotation
Which part of the market is winning, and what is turning
Prices as of 2026-08-14  ·  coverage 16/16
```

The third line is a data-freshness stamp. It has three states, and the third
one also desaturates the entire page:

```
Prices as of 2026-08-14  ·  coverage 16/16
Prices as of 2026-08-13 — a session behind  ·  coverage 16/16
STALE — prices as of 2026-08-04  ·  coverage 12/16
```

## The four headline cards

Label, then value, then the explanation underneath.

| Label | Value | Explanation |
|---|---|---|
| STRONGEST RELATIVE TREND | Consumer Durables | Relative strength is above its recent norm and improving. |
| ROTATING IN | Realty, Banks, Private Banks | Relative strength is below its recent norm, but turning up. |
| LOSING STEAM | Auto, Metals, IT | Relative strength is above its recent norm, but fading. |
| TREAT AS NOISE | Auto, Metals, Pharma | Short and medium term disagree — wait for them to line up. |

The explanations are careful and slightly awkward on purpose: "above its
recent norm" is true, "beating the market" was not. Everything on this page is
measured against a sector's *own* trailing norm, not against zero. Don't
smooth this back into punchier claims.

Each card carries the colour of what it describes: green, blue, amber, grey
respectively. A card's value can be empty — it then reads `none`.

Note the fourth card is the honest one. It exists to say "these are
contradicting themselves". It should not look like an afterthought.

## The map

```
Where every sector sits
Right of centre is ahead of the market; above centre means that lead is still building.
```

Axis labels:

```
x:  RELATIVE STRENGTH  →
    100 = recent relative-strength norm vs market  ·  right = above it
y:  MOMENTUM  ↑
    above 100 = strength building
```

The four quadrant labels sit in the corners of the plot. Each has a plain line
and a technical one under it:

| Corner | Plain | Technical | Colour |
|---|---|---|---|
| top-right | AHEAD & SPEEDING UP | Leading | green |
| bottom-right | AHEAD BUT FADING | Weakening | amber |
| top-left | BEHIND BUT TURNING | Improving | blue |
| bottom-left | BEHIND & SLIPPING | Lagging | red |

Two more states that aren't corners: `MOVING WITH THE MARKET` (Neutral, grey —
a band ±0.10 wide around the centrelines) and `NOT ENOUGH HISTORY` (N/A).

### The 16 real data points

Both axes centre on 100. Note how tight the range is — everything lives
between 98.3 and 102.1. **That's the chart's hardest design problem: sixteen
labelled points inside a four-unit box, and they collide.**

| Sector | strength (x) | momentum (y) | quadrant | mixed? |
|---|---:|---:|---|---|
| Consumer Durables | 101.99 | 102.06 | Leading | |
| PSU Banks | 101.35 | 100.68 | Leading | |
| Auto | 100.88 | 98.63 | Weakening | mixed |
| Media | 100.87 | 99.13 | Weakening | |
| IT | 100.74 | 99.00 | Weakening | |
| Metals | 100.32 | 98.79 | Weakening | mixed |
| Pharma | 100.02 | 98.08 | Neutral | mixed |
| Infrastructure | 99.53 | 100.20 | Improving | mixed |
| Realty | 99.39 | 102.31 | Improving | mixed |
| Energy | 99.19 | 100.45 | Improving | |
| Banks | 99.18 | 101.47 | Improving | |
| Oil & Gas | 99.07 | 99.74 | Lagging | |
| Private Banks | 98.73 | 100.93 | Improving | |
| FMCG | 98.66 | 99.79 | Lagging | |
| Healthcare | 98.56 | 98.57 | Lagging | |
| Financial Services | 98.30 | 99.64 | Lagging | |

Each point also has a **trail** — six fortnightly past positions, drawn as a
line into the current dot. Sixteen trails at once is spaghetti, so the current
solution is: all trails very faint by default, and picking one sector from a
dropdown makes that trail bright and everything else nearly invisible. Better
ideas welcome; this is the part most worth rethinking.

`mixed` means the short and medium timeframes disagree. Currently drawn as a
hollow dot instead of a filled one. It's a "trust this less" marker.

### Legend

```
FILLED DOT — Short and medium term agree
HOLLOW DOT — Mixed signal — short and medium term disagree, treat as noise
FADED      — Data is older than expected
TRAIL      — Where it has been over the last 6 weeks
```

## The stock drill-down

```
Which stocks are leading
Ranked inside the sector, so a stock scores well on its own merit rather than
because its whole sector is hot.
```

A dropdown picks the sector; it opens on the strongest one. Real output for
Consumer Durables:

| Stock | Score | Strength in sector | Momentum | Money flow |
|---|---:|---|---|---|
| LGEINDIA | 0.954 | Strongest in sector | Strongest in sector | Buying confirmed |
| BATAINDIA | 0.692 | Top 20% | Top 20% | Buying not confirmed |
| DIXON | 0.681 | Middle third | Upper third | Buying confirmed |
| KAJARIACER | 0.681 | Upper third | Top 20% | Mixed confirmation |
| VOLTAS | 0.642 | Middle third | Upper third | Mixed confirmation |
| HAVELLS | 0.581 | Top 20% | Lower third | Mixed confirmation |
| TITAN | 0.573 | Upper third | Middle third | Mixed confirmation |
| KALYANKJIL | 0.535 | Middle third | Middle third | Mixed confirmation |
| AMBER | 0.500 | Middle third | Middle third | Mixed confirmation |
| PGEL | 0.400 | Lower third | Lower third | Buying confirmed |

`Score` is 0–1 and currently drawn as a green progress bar. The three word
columns are the only vocabulary used: `Strongest in sector`, `Top 20%`,
`Upper third`, `Middle third`, `Lower third`, `Bottom 20%` — and for money
flow: `Buying confirmed`, `Mixed confirmation`, `Buying not confirmed`,
`No delivery data`.

A sidebar toggle, **Show raw numbers**, appends five numeric columns for the
owner: `RS vs sector`, `Mom vs sector`, `RS vs market`, `CMF`, `Delivery pp`.
Design for the plain view; the raw view just adds columns.

## The growth strip (bottom of page)

```
How much each sector beat the market by
Excess return versus the Nifty 500 — not the sector's total return and not a
signal. Positive means the sector did better over that stretch.
```

| Sector | 1 month | 3 months | 6 months | 12 months | Best vs market (3 months) |
|---|---:|---:|---:|---:|---|
| Realty | −2.7% | **+13.7%** | +6.2% | −4.8% | LODHA +42%, ANANTRAJ +24%, PRESTIGE +14% |
| Consumer Durables | +1.2% | +9.5% | +8.0% | +2.1% | KALYANKJIL +68%, DIXON +24%, PGEL +19% |
| IT | +7.6% | +8.4% | −11.6% | −14.0% | COFORGE +37%, OFSS +26%, MPHASIS +17% |
| Auto | +7.6% | +7.3% | +5.5% | +18.8% | SONACOMS +33%, EXIDEIND +32%, MOTHERSON +25% |
| Media | +3.0% | +6.0% | +9.9% | −6.5% | SAREGAMA +22%, NAZARA +14%, PVRINOX +12% |
| PSU Banks | +3.1% | +4.1% | −4.4% | +24.1% | UNIONBANK +11%, PNB +11%, SBIN +6% |
| Pharma | +0.1% | +2.6% | +19.0% | +16.9% | GLAND +54%, LAURUSLABS +30%, SAILIFE +28% |
| Banks | −1.7% | +2.3% | −4.9% | +0.4% | IDFCFIRSTB +22%, FEDERALBNK +20%, UNIONBANK +11% |
| Healthcare | −1.5% | +0.1% | +15.7% | +10.5% | LAURUSLABS +30%, DIVISLAB +21%, PPLPHARMA +13% |
| Private Banks | −4.0% | −0.3% | −5.7% | −2.1% | IDFCFIRSTB +22%, FEDERALBNK +20%, INDUSINDBK +10% |
| Financial Services | −2.9% | −1.3% | −6.5% | −4.1% | CHOLAFIN +18%, SHRIRAMFIN +15%, BAJFINANCE +15% |
| Infrastructure | −0.6% | −3.7% | −1.7% | +0.7% | MOTHERSON +25%, INDIGO +18%, DLF +13% |
| Oil & Gas | −1.5% | −5.2% | −8.2% | −2.1% | AEGISLOG +83%, AEGISVOPAK +31%, CHENNPETRO +26% |
| Metals | +2.0% | −7.4% | +7.1% | **+35.1%** | WELCORP +38%, ADANIENT +7%, LLOYDSME +6% |
| Energy | −3.6% | −7.9% | +5.8% | +6.9% | AEGISLOG +83%, ADANIENSOL +19%, ABB +15% |
| FMCG | −1.1% | −9.5% | −6.2% | −16.3% | RADICO +28%, UNITDSPR +12%, NESTLEIND +0% |

The last column names the three constituents with the biggest excess return
over the 3-month horizon the table sorts on. Note FMCG: the sector is −9.5%
while its best stock is +28%. **A sector being behind the market does not mean
its stocks are**, and the design must not imply otherwise — no row-level red
wash that would swallow the names, no framing that reads as "these stocks
caused this number".

This column is currently plain text and the widest thing in the table. It's a
candidate for something better: chips, a small inline bar per name, or names
stacked over a muted percentage.

Caption under it:

```
Nifty 500 itself: +1.6% (1 month)  ·  +4.7% (3 months)  ·  -0.4% (6 months)  ·  +3.5% (12 months)
```

Green for positive, red for negative, an em-dash for missing. Sorted by the
3-month column. This is a 16×4 grid of signed percentages — a heatmap, a set
of sparklines, or something else entirely are all fair game.

## Other surfaces

Sidebar controls: `Time frame` (short / medium / long), `Show rotation trails`,
`Show raw numbers`, and on the owner's machine only, `Refresh data` and
`Include delivery %`.

A collapsed section titled **Every sector, in a table** sits between the stocks
and the growth strip, holding all 16 sectors with columns
`What it's doing` / `Strength` / `Momentum` / `Agreement`.

Error and empty states, which need designing too and currently don't have any:

```
No published data yet — run scripts/publish.py and push.
The published data looks wrong, so nothing is being shown rather than showing
something misleading.
Pharma: not published in today's bundle (no constituents cleared the liquidity
filter). Showing nothing rather than yesterday's ranking.
Not enough history yet for the growth view.
```
