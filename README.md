# BVB Match Prediction · 2026/27

A Python data product that forecasts **Borussia Dortmund's current season** in the **Bundesliga,
DFB-Pokal and UEFA Champions League**: match probabilities and scorelines for every open fixture,
a Monte Carlo projection of the final tables, and an honest evaluation against the betting market.
It ships as a pipeline with contract-checked output ports and a **Streamlit app**.

```
uv sync                                   # Python 3.13 + locked dependencies in .venv
uv run bvb-predict run                    # ~4 min: ingest → features → models → simulate → publish → checks
uv run streamlit run app/streamlit_app.py # the app reads data/curated/*
uv run pytest                             # unit and contract tests
```

The repository already contains published outputs as of **6 Dec 2026, 23:00 UTC** (after
matchday 12, Schalke 0:1 BVB), so the app runs without a pipeline run.

## Snapshot (as of 6 Dec 2026)

| | |
|---|---|
| **Bundesliga** | 1st, 27 points from 12 matches (Bayern 26, Leverkusen 25) |
| Projected final points | 66.0 (80% range 58–74) |
| Top 4 / title | **87%** / 7% (Bayern 83%, Leverkusen 8%) |
| **Champions League** | 10 points after 5 matchdays; top 8 **31%**, play-offs 68%, out 0.5% |
| **DFB-Pokal** | Out in the round of 16 (Frankfurt 5:2 BVB, 2 Dec 2026) |

**Next three matches** (ensemble, 90 minutes, BVB perspective, including the injury feed's absences:
Can, Konstantelias, Lerma, Karetsas and Inácio for BVB):

| Date | Match | BVB win | Draw | BVB loss | Expected goals (home : away) |
|---|---|---|---|---|---|
| Wed 9 Dec | BVB – Inter (UCL) | 36% | 22% | 42% | 1.49 : 1.63 |
| Sat 12 Dec | BVB – Augsburg | 58% | 22% | 20% | 2.00 : 1.09 |
| Sat 19 Dec | RB Leipzig – BVB | 33% | 26% | 41% | 1.75 : 1.54 |

**Backtest on the 2026/27 test season so far** (log loss, lower is better; not used for training or tuning):

| Segment | Matches | Ensemble | Betting market | Base rates (46/25/29) |
|---|---|---|---|---|
| All (incl. 10 foreign leagues) | 1,534 | **0.949** | – | 1.066 |
| Matches with odds | 1,388 | 0.962 | **0.953** | 1.066 |
| Bundesliga | 108 | 0.989 | **0.982** | 1.044 |
| Champions League | 90 | **0.836** | – | 1.010 |
| DFB-Pokal | 56 | **0.804** | – | 1.144 |
| BVB matches | 20 | **0.886** | – | 1.060 |

The ensemble beats both baselines clearly and comes within about 0.01 log loss of the bookmakers'
average pre-match odds, which is the honest expectation for a model without line-up or injury information.
Ensemble weights (validation 2025/26): random forest 0.5, Poisson 0.2, gradient boosting 0.2,
Elo 0.1, logistic regression 0.

## Data sources (input ports)

| Source | What | Why |
|---|---|---|
| [OpenLigaDB](https://api.openligadb.de) | Fixtures, results and **goal scorers** (minute, penalty, own goal) for Bundesliga, 2. Bundesliga, DFB-Pokal, Champions League (2023/24 – 2026/27) | Open API with the same results kicker.de publishes. kicker.de itself answers automated clients with a captcha (DataDome), so it is not scraped. |
| [football-data.co.uk](https://www.football-data.co.uk) | Shots, shots on target, xG (from 2026/27), 1X2 odds for German leagues; results for 10 foreign top divisions | Odds give a market benchmark; foreign leagues rate BVB's European opponents from their domestic form, not from 6–10 UCL games. |

| [API-Football](https://www.api-football.com/documentation-v3) `/injuries` | Players reported missing or doubtful for each fixture, with reason (injury, suspension, illness) | The only legitimate automatic absence source found. Clubs and leagues match the other sources. The **free plan** only serves fixture dates from yesterday to tomorrow, so each run fetches 3 days (of 100 requests a day) and caches them; **run the pipeline daily** to keep every team's latest report. Key: `API_FOOTBALL_KEY` (in the Claude cloud environment the proxy injects it). Without a key the feed is skipped. |
| `data/manual/absences.csv` (manual) | Corrections and additions: team, player, status (out / doubtful / fit), reason, from/until, optional impact, source | Adds what the feed misses and overrides feed rows for the same player: set an impact (keepers, defenders) or an end date, or `fit` to clear an entry. |

All names are mapped to one canonical spelling (`src/bvb_predict/teams.py`); OpenLigaDB alone uses
three spellings for Shakhtar and two ids for Atlético.

## Method (from the *Soccer Analytics with Machine Learning* playbook)

| Playbook chapter | Implementation |
|---|---|
| Ch. 4 Regression: Poisson for goal counts | `models/poisson.py`: team-strength Poisson GLM (attack, defence, home advantage) plus **league effects** that link leagues through European and cup matches, ridge shrinkage, time-decay weights (half-life 240 days), **Dixon-Coles ρ** for low scores. Gives the full scoreline matrix → 1X2, over/under, BTTS, clean sheets, correct score. |
| Ch. 8 Feature engineering | `features.py`: **Elo** across all competitions (K 20/30, home advantage 60, margin multiplier, season regression), **Colley** and **PageRank** per league season as of each match date, **rolling form** over 3/5/10 matches with `shift(1)`, rolling std, shots-on-target form, home/away **venue splits**, **rest days** and **matches in the last 14 days**, rating **differences**. Strictly pre-match: no leakage. |
| Ch. 5 Classification | Multinomial logistic regression on all features, and an Elo-only logistic model. Evaluated with **log loss, Brier, RPS, calibration**, not accuracy alone. |
| Ch. 6 Tree ensembles | Random forest (bagging, OOB) and histogram gradient boosting (XGBoost-style, shallow and regularised after tuning on the validation season); permutation importance instead of SHAP. |
| Ch. 9 Betting | Market implied probabilities with overround removed as the benchmark; no staking advice. |

**Players and absences** (`players.py`). Player statistics come from OpenLigaDB goal events.
Spellings of the same player are merged ("Julian Brandt" = "J. Brandt"), and penalty-shootout kicks are
excluded. A player's weight is his recency-weighted share of his club's goals (400-day window,
half-life 180 days); a player whose latest goal came for another club is dropped as transferred.

* **Current absences.** For each club, the players in its latest pre-match report count as absent from that
  report's fixture date; a newer report that no longer lists a player clears him. Reports older than 21 days
  are ignored, and "coach's decision" entries are skipped, since that is selection, not availability.
  The merged list is published as `data/curated/absences.csv` with an `origin` column (feed or manual).
* **Absence effect.** Each absence active on a match date lowers the team's expected goals by 50% of
  the player's share; the rest is assumed covered by his replacement. Keepers and defenders take an
  explicit `attack_impact` / `defence_impact` (0–0.3); a doubtful player counts half. Losses are capped at 30% per team and match,
  and an absence with no end date counts for 14 days. The resulting change in the Dixon-Coles 1X2 is
  added to the ensemble; the unadjusted forecast is kept in `p_*_no_absences`. The adjusted expected
  goals feed the season simulation.
* **Not fitted.** These are transparent heuristics, not fitted parameters: there is no historical
  absence data to fit or backtest them on.
* **Anytime scorer.** P(player scores) = 1 − exp(−team expected goals × share), with absent players'
  shares redistributed to the rest of the squad.

**Ensemble.** The five models are blended with weights chosen by log loss on the 2025/26
validation season. To get scorelines that agree with the ensemble, the Dixon-Coles matrix keeps
the Poisson model's expected total goals and shifts the supremacy until its home/away split equals
the ensemble's.

**Evaluation.** Season-level walk-forward: train on 2024/25, tune on 2025/26, test on 2026/27 to date.
The Poisson component is refit **weekly**, so every prediction uses only earlier matches.

**Season simulation.** 10,000 Monte Carlo runs sample every open fixture from its score matrix.
Tables are ranked by points, goal difference and goals scored. Outputs: title, top-4 and relegation
odds for the Bundesliga, and top-8, play-off and elimination odds for the 36-team UCL league phase.

## Data product (from the *Building Data Products* playbook)

* **ODPS descriptor** `data_product/odps.yaml`: product id, input ports, six output ports,
  management ports, owner, lifecycle.
* **ODCS contracts** `data_product/contracts/*.odcs.yaml`, one per output port and the source of
  truth for schema and quality rules: required, unique, ranges and enums, row counts, duplicates,
  custom rules (probabilities sum to 1, finished matches have scores, position distributions sum
  to 1) and a **freshness SLA**.
* **Contract-driven quality** `quality.py`: every run checks all published datasets against their
  contracts and records the results.
* **metaDb** `data/metadb.sqlite` (embedded SQLite): pipeline runs, dataset versions (SHA-256),
  quality results, user activities. The app logs page views to it.
* **Sidecar** `uv run bvb-predict sidecar`: the MVP endpoints `/products`,
  `/contracts`, `/pipelines` (GET status, POST start a run) and `/user-activities`.

| Output port | Files in `data/curated/` |
|---|---|
| matches | `matches.csv` |
| predictions | `predictions.csv` |
| team_ratings | `team_ratings.csv`, `elo_history.csv` |
| season_simulation | `sim_bundesliga.csv`, `sim_ucl.csv`, `sim_points_distribution.csv` |
| model_performance | `backtest_metrics.csv`, `backtest_predictions.csv`, `calibration.csv`, `feature_importance.csv` |
| bvb_matches | `bvb_matches.csv` |
| players | `player_stats.csv`, `scoring_shares.csv`, `player_forecasts.csv` |
| absences | `absences.csv` (feed + manual, as applied) |

The manual input file has its own contract (status and reason enums, ISO dates, until ≥ from, impacts
in [0, 0.3]) and is checked on every run like the outputs.

Plus `model_params.json` (Poisson coefficients for the match explorer), `run_manifest.json` and
`quality_report.json`.

## Streamlit app

| Page | Content |
|---|---|
| Overview | Table position, projected points, top-4/title/UCL odds, Pokal status; next-match card with W/D/L, xG, scoreline heatmap and each model's view |
| Fixtures & forecasts | Every open BVB fixture with W/D/L, expected goals and points, over/under, BTTS, with match detail |
| Season projection | Bundesliga and UCL projected tables, BVB position and points distributions, DFB-Pokal path |
| BVB form & ratings | Elo trajectory vs rivals, goals vs xG, how surprising each result was, ratings table, season log with model vs market |
| Players & absences | Anytime-scorer odds for both sides of every BVB fixture, a **what-if** panel (mark players out and see W/D/L move), BVB scorers by competition, scoring records for any club, the applied absences (feed + manual, with origin), and an editor for manual corrections |
| Match explorer | Any pairing of this season's clubs (Poisson/Dixon-Coles), scoreline heatmap |
| Model performance | Metrics by split, segment and model vs market and baseline; calibration; feature importance; ensemble weights |
| Data product | Lineage, latest run, contract checks, ports, ODCS contracts, run history, ODPS descriptor |

## Project layout

```
src/bvb_predict/
  sources/        input-port adapters (OpenLigaDB, football-data) with on-disk cache
  transform.py    curated matches table
  features.py     Elo, Colley, PageRank, rolling form, rest
  models/         poisson.py (Dixon-Coles), classifiers.py
  modeling.py     walk-forward Poisson, backtest, fixture predictions
  simulation.py   Monte Carlo tables
  players.py      player stats, scoring shares, absences, anytime-scorer forecasts
  quality.py      ODCS contract checks
  metadb.py       embedded state
  sidecar.py      discovery / observability / control endpoints
  pipeline.py     orchestration + CLI
app/              Streamlit app (streamlit_app.py + views/)
data_product/     odps.yaml + contracts/
data/manual/      absences.csv (manual input port)
data/curated/     published output ports
tests/            unit + contract tests (pytest)
```

## Limitations

No line-ups, minutes played, assists or cards. Absences are only as current as the last daily run:
the free API-Football plan cannot look ahead more than one day or back more than one, and it gives
no return dates. Player importance is measured by goals alone, which
undervalues keepers, defenders and creators unless given an explicit impact. xG exists only from 2026/27 and only for league
matches, so it is shown but not used as a model input. Clubs without a domestic feed (e.g.
Bodø/Glimt, Sabah) are rated from European results only. Tie-breakers ignore head-to-head.
PageRank is noisy early in a season (it rewards *whom* a team beat), so it carries little weight. This is
educational: **not betting advice**.
