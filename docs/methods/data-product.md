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
  ranges and enums, row counts, a **freshness SLA**, and custom rules such as "probabilities sum to 1",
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
| bvb_matches | `bvb_matches.csv` |
| players | `player_stats.csv`, `scoring_shares.csv`, `player_forecasts.csv` |
| absences | `absences.csv` (feed + manual, as applied) |

Plus `model_params.json` (Poisson coefficients for the match explorer), `run_manifest.json` and
`quality_report.json`. Each run also redraws the README's SVG cards in `docs/images/`: the next-game card from `predictions.csv`
and `player_forecasts.csv`, and the four season-outlook cards from the simulation outputs and
`bvb_matches.csv` (`uv run bvb-predict card` does only this step).

## Operations

* **Contract-driven quality** (`quality.py`): every run checks all published datasets and the manual input
  against their contracts; `uv run bvb-predict quality` re-runs the checks alone.
* **metaDb** (`data/metadb.sqlite`, embedded SQLite): pipeline runs and steps, dataset versions (SHA-256),
  quality results and user activities (the app logs page views).
* **Sidecar** (`uv run bvb-predict sidecar`): `/products`, `/contracts`, `/pipelines` (GET status, POST start a
  run) and `/user-activities`.
* **Reproducible backfills**: `--as-of` treats every result after that instant as unknown.
