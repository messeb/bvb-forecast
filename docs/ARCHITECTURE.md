# Architecture

[← back to the README](../README.md)

This page is for people who maintain or extend the project. It describes how data moves from public sources to
the published CSV files, the app and the gameday PDF, and why the pieces are split the way they are. For what the
models compute, read the [methods](methods/README.md).

## Context

```mermaid
flowchart LR
  subgraph Sources
    OL[OpenLigaDB]
    FD[football-data.co.uk]
    AF[API-Football<br>injuries, key required]
  end
  subgraph Daily job [GitHub Actions, 11:00 Berlin]
    P[bvb-predict run]
    Q[contract checks]
    P --> Q
  end
  Sources --> P
  P --> CUR[(data/curated/*.csv<br>committed to main)]
  P --> DB[(metaDb<br>SQLite, local)]
  P --> RM[README and HISTORY<br>generated blocks]
  CUR --> APP[Streamlit app]
  CUR --> CSV[Any CSV reader]
  Q --> ODCS[data_product/contracts]
  CUR --> GD[Gameday PDF<br>release on match day]
  DB --> SC[Sidecar HTTP<br>discovery and run control]
```

The product has **no server of its own** for its main output. Its published interface is a set of CSV files in
the repository, described by data contracts. The app, the README and the gameday PDF are readers of those files.
The sidecar is an optional local service for discovery and for starting runs.

## Pipeline

`uv run bvb-predict run` executes seven steps. The entry point is `pipeline.run()`
(`src/bvb_predict/pipeline.py`), and every step has its own module:

| # | Step | Module(s) | Output |
|---|---|---|---|
| 1 | Ingest: download and normalise sources, one name per club | `sources/`, `transform.py`, `teams.py` | `data/raw/` (cache), `matches.csv` |
| 2 | Features: Elo, Colley, PageRank, form, rest, all computed before each kickoff | `features.py` | in memory |
| 3 | Match models: five models blended into one win / draw / loss forecast; score tips | `models/`, `modeling.py`, `tips.py` | `predictions.csv`, `bvb_tips.csv` |
| 4 | Backtest: score past forecasts against results and bookmaker odds | `modeling.py`, `evaluation.py` | `backtest_*.csv`, `calibration.csv` |
| 5 | Players and absences: scorers, injury feed, what-if adjustment | `players.py`, `sources/apifootball.py` | `player_forecasts.csv`, `absences.csv` |
| 6 | Season simulation: 10,000 seasons for Bundesliga and the Champions League | `simulation.py` | `sim_*.csv` |
| 7 | Publish and check: write outputs, record the run, check every output against its contract | `pipeline.py`, `quality.py`, `metadb.py` | `run_manifest.json`, `quality_report.json` |

Two design rules hold throughout:

* **No look-ahead.** Each forecast uses only matches that finished before its kickoff. `as_of` sets the clock
  for the whole run, so a run can be reproduced exactly: `bvb-predict run --as-of <UTC timestamp>`.
* **Probabilities, not picks.** Models output probabilities, which are scored with log loss. A tip is derived from
  those probabilities, never the other way round.

Within a run, the steps are sequential and in-process. Runs take about four minutes on a GitHub-hosted runner.

## Data contracts

Every published output has an [ODCS](https://github.com/bitol-io/open-data-contract-standard) contract in
`data_product/contracts/`. The product as a whole is described by one [ODPS](https://github.com/bitol-io/open-data-product-standard)
descriptor, `data_product/odps.yaml`, which lists input ports (the three sources), output ports (the CSV files) and
the contract each one must satisfy.

`quality.py` reads the contracts and checks the data. Supported checks:

* schema: declared columns exist, `required` means no nulls, `unique` means no duplicates, numeric bounds
* library rules: row count, null values, duplicate values, valid values
* custom rules, e.g. "probabilities sum to 1", implemented in `CUSTOM_CHECKS`
* freshness: a latency SLA on a timestamp column

Results go to `data/curated/quality_report.json` and to the run record in metaDb. A failed check fails the daily job,
and the README's run badge shows the count.

The contracts are the **interface** for consumers. Changing a column means changing its contract and bumping its
version (see [CONTRIBUTING](../CONTRIBUTING.md#things-to-know-before-changing-data-or-generated-files)).

## Storage

| Store | Location | Committed | Purpose |
|---|---|---|---|
| Raw source cache | `data/raw/` | no | Avoids re-downloading history. The daily job keeps it between runs through `actions/cache`, because the injury reports are only available for a few days. |
| Published data | `data/curated/` | yes, by the daily job | The product. Plain CSV and JSON, readable by any tool. |
| metaDb | `data/metadb.sqlite` | no | Local operational state: pipeline runs, dataset versions with SHA-256 hashes, quality results, user activities. Read by the sidecar and the app's data-product page. |

There is no database the app depends on. The app reads the CSV files directly, so it works from a clean clone.

## Generated content

Some documentation is generated from the data, so it cannot drift from the numbers:

* the `generated:` blocks of `README.md` (next game, outlook, form, accuracy, tips, quickstart)
* `docs/HISTORY.md`, the tip-by-tip ledger

Both are written by `src/bvb_predict/readme.py`. The code replaces text between marker comments and leaves the rest of
the README alone, so hand-written prose is safe. Edits inside the markers are overwritten.

## Runtime and automation

| Trigger | Workflow | What happens |
|---|---|---|
| Daily, 11:00 Berlin (two cron entries for CET and CEST, the job chooses the right one) | [`update.yml`](../.github/workflows/update.yml) | Full pipeline, tests, contract checks, commit and push to `main`, and a gameday PDF release on match days. |
| Manual | `update.yml` (`workflow_dispatch`) | Same run, with an optional `as_of` time and an option to skip the commit. |
| Pull request | [`ci.yml`](../.github/workflows/ci.yml) | Unit tests and contract checks on the published data. |

The daily job is the only writer to `main` for data. It uses a concurrency group so two runs never overlap, and it
rebases before pushing if `main` moved.

The app is deployed by the user: `uv run streamlit run app/streamlit_app.py`. It has no server-side state.

## Interfaces

| Interface | Where | Use |
|---|---|---|
| CSV files | `data/curated/` | Analysis, notebooks, other products |
| Streamlit app | `app/` (eight pages, one module per page in `app/views/`) | Exploration |
| CLI | `bvb-predict` (`pipeline:main`) | `run`, `quality`, `card`, `gameday`, `sidecar` |
| Sidecar HTTP | `sidecar.py` | `GET /products`, `GET /contracts`, `GET|POST /pipelines`, `GET /user-activities` |
| Gameday PDF | `gameday.py` (optional `pdf` dependency group) | One-page preview per BVB match day |

The sidecar is a standard-library HTTP server for local use. It is not hardened for exposure to the internet.

## Code layout

```text
src/bvb_predict/
  sources/        downloads with a local cache (OpenLigaDB, football-data, API-Football)
  transform.py    one clean match table
  features.py     Elo, Colley, PageRank, form, rest
  models/         goals model (poisson.py) and classifiers
  modeling.py     backtest and forecasts
  players.py      scorers, absences, scorer odds
  tips.py         score tips and Kicktipp points
  simulation.py   season and knockout simulation
  quality.py      contract checks
  readme.py       the generated parts of README.md and docs/HISTORY.md
  cards.py        SVG cards for the README
  gameday.py      one-page gameday PDF
  metadb.py       run history (SQLite)
  sidecar.py      HTTP endpoints of the data product
  pipeline.py     runs it all (CLI)
  config.py       paths, seasons, feeds and model parameters
app/              Streamlit app: streamlit_app.py and views/
data_product/     odps.yaml and contracts/
data/curated/     published data
tests/            pytest, run in CI
```

`config.py` is the only place that holds paths, season numbers, the OpenLigaDB feed mapping and model hyperparameters.
Modules import from it rather than repeating constants.

## Key decisions

| Decision | Why | Trade-off |
|---|---|---|
| CSV as the published interface, not an API or a database | Any tool reads it; git history is the audit log; the app works from a clean clone | No query layer; consumers must download whole files |
| Contracts checked on every run, failing the daily job | Bad data is caught before the app or README shows it | A failing upstream source blocks the run; that is intended |
| Daily job commits generated data to `main` | Keeps one source of truth and a reviewable history of every forecast | Data changes land on `main` without review; pull requests must avoid touching `data/curated/` |
| OpenLigaDB for results instead of scraping kicker.de | Same results, a documented open API, no captcha | Relies on one community-run API |
| Raw source cache kept between runs with `actions/cache` | Injury reports are only available for a few days | Cache eviction can force a re-download; the run still works |
| Five simple, interpretable models, blended | Log loss is hard to beat with complexity; the blend is easy to explain | Less expressive than one large model |
| Standard library HTTP for the sidecar, SQLite for metaDb | No extra services or dependencies for a single-maintainer product | Not designed for concurrent multi-user load |

## Known limits

Listed in the [README](../README.md#limitations). The architectural ones: head-to-head tie-breakers and line-ups are not
modelled, team strengths are frozen at the as-of date, and the pipeline runs as one sequential process.
