# Data product

[← Methods](README.md)

The project is packaged as a data product following the Bitol standards: an **ODPS** descriptor wraps
**ODCS** data contracts, and a small sidecar makes the product discoverable and controllable.

## Descriptor and contracts

* **ODPS v1.1.0** descriptor `data_product/odps.yaml`: id, version (SemVer), owner, lifecycle status,
  input ports (OpenLigaDB, football-data.co.uk, API-Football, manual absences), output ports and
  management ports.
* **ODCS v3.2.0** contracts `data_product/contracts/*.odcs.yaml`, one per output port and one for the manual
  input file. Each contract is the source of truth for schema and quality: required and unique columns,
  ranges and enums, row counts, a **freshness SLA** (no match that has kicked off may wait more than 10 days
  for its result), and custom rules such as "probabilities sum to 1",
  "finished matches have scores", "position distributions sum to 1", "dates parse",
  "until ≥ from" and "exactly one UCL winner per run".

## Output ports (`data/curated/`)

| Port | Files |
|---|---|
| matches | `matches.csv` |
| predictions | `predictions.csv` |
| team_ratings | `team_ratings.csv`, `elo_history.csv` |
| season_simulation | `sim_bundesliga.csv`, `sim_ucl.csv`, `sim_ucl_knockout.csv`, `sim_points_distribution.csv` |
| model_performance | `backtest_metrics.csv`, `backtest_predictions.csv`, `calibration.csv`, `feature_importance.csv` |
| bvb_matches | `bvb_matches.csv`, `bvb_tips.csv` (tip ledger) |
| players | `player_stats.csv`, `scoring_shares.csv`, `player_forecasts.csv` |
| absences | `absences.csv` (feed + manual, as applied) |

Plus `model_params.json` (Poisson coefficients for the match explorer), `run_manifest.json` and
`quality_report.json`. Each run also redraws the README's SVG cards in `docs/images/`: the next-game card from `predictions.csv`
and `player_forecasts.csv`, and the four season-outlook cards from the simulation outputs and
`bvb_matches.csv`. It also rewrites the README blocks between `<!-- generated:… -->` markers: the as-of
line and badges, the snapshot tables (recent form, next three matches, absences, backtest) and the
quick-start sentence, and the tips summary. The full tips-vs-results table is written to
`docs/HISTORY.md`.

`bvb_tips.csv` is the one stateful output: each run rewrites the tips of BVB fixtures after the as-of
instant and keeps the rest, so a played match shows the last tip before its kickoff. A tip is the score
with the most expected Kicktipp points under the ensemble forecast (`tips.py`); the next-game card shows the
same tip. `uv run bvb-predict card` does only this step, from the published data.

## Operations

* **Contract-driven quality** (`quality.py`): every run checks all published datasets and the manual input
  against their contracts; `uv run bvb-predict quality` re-runs the checks alone.
* **metaDb** (`data/metadb.sqlite`, embedded SQLite): pipeline runs and steps, dataset versions (SHA-256),
  quality results and user activities (the app logs page views).
* **Sidecar** (`uv run bvb-predict sidecar`): `/products`, `/contracts`, `/pipelines` (GET status, POST start a
  run) and `/user-activities`.
* **Daily update** (`.github/workflows/update.yml`): GitHub Actions runs the pipeline at 05:17 UTC, then
  `pytest` (unit and contract tests), and commits only if both pass. The raw source cache (with the daily
  injury reports) is kept between runs in the Actions cache. A match's tip therefore comes from the run on
  the morning of match day.
* **Reproducible backfills**: `--as-of` treats every result that was not final at that instant as unknown
  (a match counts as decided 2.5 hours after kickoff, so games still in play stay open), drops their goal events and hides cup rounds that had not been drawn yet (a DFB-Pokal or UCL knockout round counts as
  drawn once the previous round is complete). `--no-feed-fetch` reads the injury feed from the cache only,
  so a backfill never mixes today's injury reports into an old date. The git history of `main` holds one
  such backfill: a snapshot before every BVB match of 2026/27 (see `git log -- README.md`).
