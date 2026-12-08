# Forecast Lab V3.0

Historical multi-sport research dashboard. Reconstructed, unvalidated Elo estimates for completed events at least 14 days old; no upcoming wagers or trading signals.

## Deployment

1. In Settings > Pages, select GitHub Actions as the build and deployment source.
2. In Actions, choose Refresh historical data and publish, then Run workflow on main.
3. Check the run for errors and the Pages deployment link.

The scheduled workflow runs daily at 14:37 UTC (actual starts may be delayed). It uses an unofficial ESPN scoreboard endpoint, and retains partial coverage and errors. Initial archive is empty. Source availability and workflow permissions must be verified. The site is public and contains only historical sports data. Soccer ties are excluded from binary evaluation. Five prior games per team required. No same-day outcomes are used in the ratings. No claim of trained or calibrated probabilities.

Run tests: python -m unittest discover -s tests
