# Data product

[← Methods](README.md)

**In short:** the outputs are published like a product. A descriptor says what the product is and offers.
Each output has a contract that says what its data must look like. Every run checks the data against these
contracts before anything is committed.

## Descriptor and contracts

| File | Standard | What it says |
|---|---|---|
| `data_product/odps.yaml` | [ODPS](https://github.com/bitol-io/open-data-product-standard) v1.1.0 | Name, version, owner, status; input ports (the sources), output ports (the files), management ports |
| `data_product/contracts/*.odcs.yaml` | [ODCS](https://github.com/bitol-io/open-data-contract-standard) v3.2.0 | Per output: columns and types, required and unique columns, ranges and allowed values, quality rules, freshness |

Examples of contract rules: "probabilities sum to 1", "finished matches have scores", "every tip was made
before kickoff", "exactly one UCL winner per simulated season", "position distributions sum to 1".
**Freshness:** no match that has kicked off may wait more than 10 days for its result.

## Output ports (`data/curated/`)

| Port | Files | Contract |
|---|---|---|
| matches | `matches.csv` | `matches.odcs.yaml` |
| predictions | `predictions.csv` | `predictions.odcs.yaml` |
| team_ratings | `team_ratings.csv`, `elo_history.csv` | `team_ratings.odcs.yaml` |
| season_simulation | `sim_bundesliga.csv`, `sim_ucl.csv`, `sim_ucl_knockout.csv`, `sim_points_distribution.csv` | `season_simulation.odcs.yaml` |
| model_performance | `backtest_metrics.csv`, `backtest_predictions.csv`, `calibration.csv`, `feature_importance.csv` | `model_performance.odcs.yaml` |
| bvb_matches | `bvb_matches.csv`, `bvb_tips.csv` | `bvb_matches.odcs.yaml` |
| players | `player_stats.csv`, `scoring_shares.csv`, `player_forecasts.csv` | `players.odcs.yaml` |
| absences | `absences.csv` | `absences.odcs.yaml` |

Also published: `model_params.json` (goals model coefficients, used by the app's match explorer),
`run_manifest.json` (what ran, when, with which result) and `quality_report.json` (every check).

**`bvb_tips.csv` is the only output with memory.** Each run rewrites the tips of matches that have not
kicked off. A played match keeps the last tip made before its kickoff.

## What each run also writes

* The SVG cards in `docs/images/` (next game, season outlook).
* The README parts between `<!-- generated:… -->` markers: last-run badge, expected outcome, form, next
  matches, absences, scorers, backtest, tips summary.
* [`docs/HISTORY.md`](../HISTORY.md): every tip next to its result.

`uv run bvb-predict card` redraws cards, README and HISTORY from the published data only.

## Gameday PDF

`gameday.py`. On a BVB match day the daily run prints a one-page A4 preview of the match and publishes it as a
GitHub release (tag `gameday-YYYY-MM-DD-<opponent>`, pointing at the commit with that day's 11:00 data). The page
shows the forecast and the tip, the score chances (0–4 goals each), likely scorers and absences of both teams,
BVB's last five results, the season outlook and the tips' record so far. It is HTML printed with headless
Chrome (Playwright, dependency group `pdf`).

`uv run --group pdf bvb-predict gameday` builds it for the next BVB match (`--if-matchday`: only on match day;
`--curated DIR`: from another data snapshot, used to build the pages of the replay snapshots).

## Operations

| Part | What it does |
|---|---|
| Quality checks (`quality.py`) | Every run checks every output against its contract; `uv run bvb-predict quality` runs the checks alone |
| metaDb (`data/metadb.sqlite`) | Small SQLite store: runs and steps, dataset versions (SHA-256), check results, app page views |
| Sidecar (`uv run bvb-predict sidecar`) | HTTP endpoints `/products`, `/contracts`, `/pipelines` (status, start a run), `/user-activities` |
| Daily update (`.github/workflows/update.yml`) | GitHub Actions runs the pipeline every day at 11:00 Berlin time, then the tests, and commits only if both pass. A match's tip and gameday PDF come from the 11:00 run on match day, before every kickoff |

## Replaying the past

`--as-of TIME` rebuilds the product as it would have looked at that time:

* A result counts as known only 2.5 hours after kickoff, so matches still in play stay open.
* Goal events of unknown results are dropped.
* Cup rounds that were not drawn yet are hidden (a round counts as drawn once the previous round is complete).
* `--no-feed-fetch` reads injury reports from the cache only, so today's injuries never leak into an old date.

The history of `main` holds such a replay: one snapshot before every BVB match of 2026/27
(`git log -- README.md`).
