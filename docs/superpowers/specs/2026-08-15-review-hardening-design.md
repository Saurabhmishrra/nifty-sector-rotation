# Review Hardening — Design Spec

Status: approved 2026-08-15. Scope: all High and Medium findings (1–9) from
the external review of `f693fee`. Findings 10–12 deferred by decision.

Every finding below was independently verified before design; the verification
notes record what reproduced and what did not.

## Verification summary

| # | Claim | Verified? |
| --- | --- | --- |
| 1 | Failed drill leaves stale `drill_<SECTOR>.csv`, re-stamped with the new `as_of` | **Reproduced.** Day-1 pick returned with day-2 date |
| 2 | Backtest can classify a sector from a stale close | **Confirmed, and larger than first measured.** Restricting the universe *before* classification (rather than filtering the Leading list after) shows **303 sector-dates** classified without a signal-date close, min coverage 81%. None of them reached the traded basket, so the measured edge is unchanged — which is why an after-the-fact filter reported 0 and understated the problem |
| 3 | Truncated bhavcopy → thin cohort → perfect score | **Reproduced.** Worst-on-every-axis lone survivor scores 1.000 |
| 4 | Poisoned cache file skipped forever | **Reproduced exactly.** `sec_bhavdata_full_26062026.csv` holds 25-Jun; 90 files → 89 sessions; no marker |
| 5 | Writers not concurrency-safe | **Confirmed by inspection.** Yahoo writes final path directly; NSE `.tmp` name is fixed per target; bare `marker.unlink()` |
| 6 | NSE block discards a usable cache | Confirmed by inspection |
| 7 | Freshness is benchmark-relative, not calendar-relative | Confirmed: `as_of = bench.index[-1]`, all lag checks relative to it |
| 8 | Hosted mode fails open | Confirmed: absent/misspelled `SR_DEPLOYED` → local mode with Refresh button |
| 9 | Malformed bundle poisons or crashes | Confirmed by inspection |

## Design decisions

### 1. Bundle publishing is all-or-nothing and manifest-gated

`write_bundle` builds into a sibling staging directory, validates, then swaps
it into place. A stale artifact cannot survive a failed rebuild because the
staging directory starts empty. Sectors whose drill failed are recorded in
`manifest["unavailable"]` with a reason; `read_drill` returns empty for any
sector not in `manifest["sectors"]`, so a leftover file can never be served
even if one appears. The dashboard labels unavailable sectors explicitly
rather than showing an empty table.

The swap is `rmtree(target)` then `os.replace(staging, target)` — a
sub-millisecond window, and the previous bundle is recoverable from git. A
true two-phase directory swap is not worth the complexity for a
single-writer, git-versioned artifact.

### 2. The backtest restricts the universe before classifying

`walk_forward` restricts the universe to sectors with a finite close **exactly
at `t`** *before* calling `rrg_snapshot`, rather than filtering the Leading
list afterwards. Both approaches select the same basket, but pre-restriction
means the snapshot itself never contains a classification built on a stale
bar — nothing downstream can read one and trust it. It also measures the true
scale: 303 sector-dates, where post-filtering reported 0 because it only
inspected sectors that had already been labelled Leading.

`walk_forward` also drops any selected sector without a finite close at `t`, and additionally enforces the production rule — the sector's last close
may lag `t` by no more than `MAX_PRICE_LAG_BDAYS`. Each rebalance records
`n_signals`, `n_selected` and `n_dropped_stale`, so coverage is visible rather
than assumed. Dropping to an empty basket is a cash period, not a silent skip.

### 3. Bhavcopy is validated before it is cached, and thin cohorts do not score

`_parse_bhav_frame` rejects a payload that fails any invariant: required
columns present, exactly one session date, no duplicate symbol within a
series, `DELIV_PER` within [0, 100] when present, `LOW ≤ OPEN/CLOSE ≤ HIGH`,
and a minimum plausible row count. A rejected payload is never written to
cache.

Separately, `composite_scores` refuses to rank a cohort smaller than
`MIN_COHORT` (5): percentile ranks over one or two names are degenerate, and a
worst-on-every-axis lone survivor currently scores 1.000. `sector_drill` also
requires a minimum fraction of the constituent list to be priced
(`MIN_PRICED_COVERAGE`, 0.6) before scoring, and surfaces the achieved
coverage in the frame's attrs, the dashboard, and the published manifest.

### 4. Mismatched cache files are quarantined and repaired; gapped windows are refused

On read, a bhavcopy whose internal session disagrees with its filename is
moved to `data/bhav/quarantine/`, a retry marker is written, and the day is
refetched on the next refresh. `delivery_trend` returns `NaN` when the session
window it needs spans materially more business days than it should
(`DELIVERY_MAX_GAP_BDAYS`), so a "20-session" average silently covering 25
calendar sessions is reported as unavailable rather than computed.

### 5. Writers are atomic and refreshes are serialised

All cache writes go through one helper: unique temp file in the destination
directory, `os.replace` to land. Marker deletion is idempotent
(`missing_ok=True`). A `data_layer/locking.py` file lock (`fcntl.flock`)
serialises refreshes across processes, so two browser sessions cannot
interleave writes. The dashboard clears Streamlit caches only **after** a
refresh succeeds.

### 6. Rate limits are distinguished from absence, and a good cache wins

`RateLimited` (403/429/timeout) is separate from `NotFound` (404). Retries
honour `Retry-After` and add jitter. When a refresh fails but a validated
cache exists, the app keeps serving the cache and shows an explicit degraded
warning instead of losing availability. `scripts/publish.py` refuses to write
a bundle when freshness is unacceptable, so a bad day is never committed.

### 7. Freshness is measured against a real market session

`sector_scan` accepts `expected_session` (default: the most recent business
day). The benchmark's own lag against it is recorded as
`attrs["benchmark_lag_bdays"]` and, past `MAX_PRICE_LAG_BDAYS`,
`attrs["stale"] = True`. The publisher refuses to publish a stale scan. This
closes the case where every index is uniformly one session old and internal
agreement masks it.

### 8. Hosted mode fails closed

Mutation becomes opt-in: `SR_ALLOW_LOCAL_REFRESH=1` enables the Refresh button
and any fetching path. Every unknown environment — including a misspelled or
absent secret — defaults to read-only published mode. `SR_DEPLOYED` is no
longer required for safety; it is accepted as a legacy alias but a public app
is safe without it. `scripts/dashboard.sh` sets the flag for local use so the
daily workflow is unchanged.

### 9. A published bundle is validated before it is trusted

`manifest["schema"] = 1`. Readers validate: schema version, required keys,
sector names against `defaults.SECTORS`, window names against
`defaults.RRG_WINDOWS`, expected columns present, and numeric values finite.
Any failure raises `BundleInvalid`, which the dashboard catches and renders as
a plain "published data looks wrong" screen naming the problem.

Deliberately **not** included: per-file hashes and schema-version negotiation.
For a ~100 KB single-writer artifact under git, validation plus a clear
failure screen captures the value; hashing is ceremony this tool does not
need.

## Later additions

Findings 10 and 11 were folded in after the first pass:

- **10 — the truncation test proved nothing.** It compared
  `rrg_snapshot(closes[:250])` with itself. Replaced by
  `tests/test_no_lookahead.py`, which appends an adversarial future and checks
  every statistic at each cut against a truncated computation, end to end
  through `sector_drill`. Validated by injecting a centered rolling window:
  the old assertion still passes, the new file fails six tests.
- **11 — dependencies were open ranges.** Pinned to the tested versions with a
  full `requirements-lock.txt`, and a test asserts the pins match the
  environment the suite actually runs in.

## Out of scope

- Finding 12 (git identity) — needs a decision before the repo goes public.
- Any change to RRG, scoring weights, or the growth strip's maths.
