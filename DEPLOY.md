# Deploying the dashboard for friends & family

The deployed app never fetches from NSE — datacentre IPs are unreliable
against `nsearchives.nseindia.com`. Instead, your Mac publishes the computed
results (`publish/`) to GitHub daily, and the cloud app only reads those.
`publish/manifest.json` is the Core bundle and `publish/themes/` is the Themes
bundle. Family always sees the latest EOD scan; the cloud has nothing to break.

## One-time setup (~15 minutes)

1. **Push the repo to GitHub.** A private repo is fine — Streamlit Community
   Cloud can read private repos you authorise. There are no secrets in this
   repo (verified), so public is also fine.

       git remote add origin git@github.com:<you>/nifty-sector-rotation.git
       git push -u origin main

2. **Create the app.** Go to https://share.streamlit.io → **New app** →
   pick the repo, branch `main`, main file `app.py`. Under **Advanced
   settings**, choose **Python 3.11**.

3. **Deploy mode is now the default.** You do not need to set anything for
   the app to be safe: read-only published mode is what every unconfigured
   environment gets. Mutation is opt-in via `SR_ALLOW_LOCAL_REFRESH=1`, which
   you should **never** set on the hosted app.

   (`SR_DEPLOYED = "1"` is still honoured if you already set it. It is
   harmless, but it is no longer what makes the deployment safe — an earlier
   version failed *open*, so a missing or misspelled secret gave visitors a
   live Refresh button.)

4. **Share the URL** (something like `https://<app-name>.streamlit.app`).
   It works on phones. The URL is unlisted but not password-protected —
   fine for market data; don't put anything private in the dashboard.

## The daily habit

After the EOD archives land (~19:00 IST, `EOD_PUBLISH_HOUR_IST`), run one
command:

    ./scripts/eod.sh

To open the dashboard locally *with* the Refresh button, use
`./scripts/dashboard.sh` — a bare `streamlit run app.py` is read-only by
design.

That refreshes the NSE caches, builds and validates both universes, swaps the
complete `publish/` release atomically, commits it, and pushes. A failed Themes
build therefore cannot erase the previous good Themes bundle.
Streamlit Cloud picks up the push automatically within a minute or two.

If you skip a day (or it's a weekend), the app keeps showing the last
published EOD scan. After 2 business days without an update the page
desaturates and shows STALE — honest degradation, by design, so nobody
mistakes old numbers for current ones.

## Troubleshooting

- **"No published data yet"** — `publish/` is missing from the deployed
  branch. Run `venv/bin/python scripts/publish.py`, then
  `git add publish && git commit && git push`.
- **Page shows yesterday after you pushed** — the reader cache holds for up
  to 10 minutes; reload after that, or reboot the app from the Streamlit
  Cloud dashboard.
- **App asleep** — Community Cloud hibernates apps after ~12 h without
  visitors; the first visitor wakes it in ~30 s. Nothing is lost.
- **eod.sh fails at `git push`** — check you're on `main` and the remote is
  reachable; the scan and publish steps have already succeeded at that point,
  so re-running just the push is safe.
