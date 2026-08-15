# Streamlit Cloud Deployment — Design Spec

Status: approved 2026-08-15 (user chose Streamlit Community Cloud for sharing
the dashboard with friends and family; non-technical audience, phones, a
permanent URL).

## Goal

A `*.streamlit.app` URL anyone can open, fed by the user's Mac. The cloud
never fetches from NSE — datacentre IPs are unreliable against
`nsearchives.nseindia.com`, and a family-facing page must not depend on a
flaky fetch.

## Architecture: publish artifacts, not caches

The Mac keeps running the daily EOD scan it already runs. A publish step then
computes everything the dashboard shows and commits the *results* — not the
raw caches — to the repo:

```
publish/
  manifest.json            # as_of, coverage, universe, generated_at
  scan.csv                 # sector_scan snapshot (all windows)
  trails_short.csv         # sector_trails per window
  trails_medium.csv
  trails_long.csv
  drill_<SECTOR>.csv       # sector_drill(sector, delivery=True), 16 files
```

Why artifacts instead of committing `data/`:
- The raw caches are ~90 bhavcopy files (~1.5 MB/day growth in git history
  forever); the computed frames are a few hundred KB total.
- Cloud cold-start becomes "read 20 small CSVs" instead of "parse 90
  bhavcopies per drill".
- The cloud app needs zero network and zero NSE parsing — nothing to break.

DataFrame `attrs` (as_of, coverage, universe) do not survive CSV round-trips,
so `manifest.json` carries them and the reader reattaches.

## Components

1. **`publish_store.py`** (repo root, same rank as `pipeline.py`):
   `write_bundle(dir, scan, trails_by_window, drills)` and
   `read_scan(dir)`, `read_trails(dir, window)`, `read_drill(dir, sector)`,
   `read_manifest(dir)`. Pure file I/O, no fetching. Round-trip fidelity for
   every column the viz layer touches (dtypes, DatetimeIndex on trails,
   booleans, attrs) is pinned by tests.
2. **`scripts/publish.py`**: builds the bundle from `pipeline.sector_scan`,
   `sector_trails` (all three windows), and `sector_drill` for every sector
   (delivery on). Pipeline functions injectable for tests.
3. **`scripts/eod.sh`**: the one daily command — scan --refresh, publish,
   `git add publish && git commit && git push`.
4. **Deploy mode in `app.py`**: enabled by env var `SR_DEPLOYED=1`
   (Community Cloud exposes app Secrets as environment variables). When set:
   - "Refresh data" button and delivery toggle are not rendered; a caption
     says data updates daily after market close (IST).
   - `_scan`/`_trails`/`_drill` read from `publish/` via `publish_store`
     instead of calling the pipeline; cache keyed on the manifest's
     `generated_at` so a data push invalidates.
   - Missing `publish/` shows a friendly "no published data yet" message,
     not a traceback.
   - Freshness/degradation logic is unchanged — it reads the same attrs.
   Window selector, trails toggle, and highlight still work: they operate on
   the precomputed frames.
5. **`DEPLOY.md`**: the user's runbook — GitHub repo creation and push,
   share.streamlit.io app creation (branch `main`, `app.py`, Python 3.11),
   setting the `SR_DEPLOYED` secret, the daily `scripts/eod.sh` habit, and
   what stale looks like when a day is skipped.

## Out of scope

- Auth/user accounts (the URL is unlisted; the data is public-market data).
- Automating the daily push (a later cron/launchd step if the habit sticks).
- Any change to scoring, ranking, or the local (non-deploy) app behaviour.
