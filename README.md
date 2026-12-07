# BVB Match Prediction · 2026/27

<!-- generated:lastrun -->
<p align="center"><a href="../../actions/workflows/update.yml"><img src="https://img.shields.io/badge/last%20pipeline%20run-7%20Dec%202026%2C%2016%3A06%20UTC%20%C2%B7%20287%2F287%20checks%20passed-FDE100?style=for-the-badge&labelColor=111111" alt="last pipeline run: 7 Dec 2026, 16:06 UTC · 287/287 checks passed"></a></p>
<!-- /generated:lastrun -->

Forecasts for **Borussia Dortmund's season** in the Bundesliga, the Champions League and the DFB-Pokal.
It is a Python data product with contract-checked outputs and a Streamlit app. It gives match probabilities
for every open fixture, Monte Carlo projections of the final tables and the knockout rounds, player
scoring odds with known absences, and an honest backtest against the betting market.

## Next game

<p align="center">
  <img src="docs/images/next-game.svg" width="800"
       alt="Next game forecast card: kickoff, the model's tip, BVB win / draw / loss probabilities, expected goals and the most likely BVB scorer">
</p>

<sub>Rebuilt on every pipeline run from `predictions.csv` and `player_forecasts.csv` (`uv run bvb-predict card`
redraws it from the published data). Probabilities are for 90 minutes and include known absences.</sub>

## Expected outcome

<!-- generated:expected -->
<table>
  <tr><td colspan="2" align="center"><sub>As of 7 Dec 2026, 16:05 UTC (after Bundesliga matchday 12) · 10,000 simulated seasons</sub></td></tr>
  <tr>
    <td align="center"><a href="#expected-outcome"><img src="https://img.shields.io/badge/Bundesliga-expected%203rd%20%C2%B7%2066%20pts-FDE100?style=for-the-badge&labelColor=111111" alt="Bundesliga: expected 3rd · 66 pts"></a></td>
    <td align="center"><a href="#expected-outcome"><img src="https://img.shields.io/badge/UCL%20league%20phase-expected%2012th%20%C2%B7%2014%20pts-1F4E9C?style=for-the-badge&labelColor=111111" alt="UCL league phase: expected 12th · 14 pts"></a></td>
  </tr>
  <tr>
    <td align="center"><a href="#expected-outcome"><img src="https://img.shields.io/badge/UCL%20knockouts-likely%20exit%20round%20of%2016-1F4E9C?style=for-the-badge&labelColor=111111" alt="UCL knockouts: likely exit round of 16"></a></td>
    <td align="center"><a href="#expected-outcome"><img src="https://img.shields.io/badge/DFB--Pokal-out%20%28round%20of%2016%29-DC3C3D?style=for-the-badge&labelColor=111111" alt="DFB-Pokal: out (round of 16)"></a></td>
  </tr>
</table>
<!-- /generated:expected -->

<table>
  <tr>
    <td><img src="docs/images/outlook-bundesliga.svg" width="400" alt="Bundesliga outlook: expected position and points, top-4 and title chances, final-position distribution"></td>
    <td><img src="docs/images/outlook-ucl-league.svg" width="400" alt="Champions League league phase outlook: expected position and points, top-8, play-off and elimination chances, rank distribution"></td>
  </tr>
  <tr>
    <td><img src="docs/images/outlook-ucl-knockout.svg" width="400" alt="Champions League knockout outlook: most likely exit round and the chance to reach each stage"></td>
    <td><img src="docs/images/outlook-dfb.svg" width="400" alt="DFB-Pokal: status and BVB's cup results this season"></td>
  </tr>
</table>

The cards are redrawn on every pipeline run. "Expected" position is the mean over all simulations, rounded.
The knockout card continues every simulated league phase through the seeded bracket
([how](docs/methods/season-simulation.md#champions-league-knockout-rounds)).

## Snapshot

<!-- generated:snapshot -->
**Recent form** (last five competitive matches)

| | Date | Competition | Match | Score |
|---|---|---|---|---|
| ✅ | Sun 6 Dec | Bundesliga | Schalke – **BVB** | 0:1 |
| ❌ | Wed 2 Dec | DFB-Pokal | Frankfurt – **BVB** | 5:2 |
| ❌ | Sun 29 Nov | Bundesliga | **BVB** – Leverkusen | 1:2 |
| ➖ | Tue 24 Nov | Champions League | Arsenal – **BVB** | 1:1 |
| ✅ | Sat 21 Nov | Bundesliga | Gladbach – **BVB** | 0:1 |

**Next three matches** (90 minutes, BVB perspective; 🟩 win · ⬜ draw · 🟥 loss, one square ≈ 10%; expected goals home : away; tip = the score with the most expected Kicktipp points, with the chance of that exact score)

| Date | Match | BVB win · draw · loss | Expected goals | Tip |
|---|---|---|---|---|
| Wed&nbsp;9&nbsp;Dec | ⭐ **BVB** – Inter | 🟩⁠🟩⁠🟩⁠🟩⁠⬜⁠⬜⁠🟥⁠🟥⁠🟥⁠🟥<br>36% · 21% · 42% | 1.49&nbsp;:&nbsp;1.63 | **1:2**<br>9% |
| Sat&nbsp;12&nbsp;Dec | 🇩🇪 **BVB** – Augsburg | 🟩⁠🟩⁠🟩⁠🟩⁠🟩⁠🟩⁠⬜⁠⬜⁠🟥⁠🟥<br>58% · 22% · 20% | 1.99&nbsp;:&nbsp;1.09 | **2:1**<br>10% |
| Sat&nbsp;19&nbsp;Dec | 🇩🇪 RB Leipzig – **BVB** | 🟩⁠🟩⁠🟩⁠⬜⁠⬜⁠⬜⁠🟥⁠🟥⁠🟥⁠🟥<br>33% · 26% · 41% | 1.75&nbsp;:&nbsp;1.54 | **2:1**<br>8% |

🩹 **BVB absences against Inter** (from the injury feed; BVB expected goals −4%)

| Player | Status | Injury | Share of BVB goals |
|---|---|---|---:|
| Can | out | Knee Injury | 2% |
| Konstantelias | out | Knee Injury - ACL | 1% |
| Lerma | out | Muscle Injury | – |
| Karetsas | out | Ankle Injury | 2% |
| Inacio | out | Knee Injury | 4% |

⚽ **Most likely BVB scorers against Inter**

| Player | Scores | Scores twice or more | Share of BVB goals |
|---|---:|---:|---:|
| Guirassy | 32% | 6% | 24% |
| Nmecha | 19% | 2% | 13% |
| Fabio Silva | 18% | 2% | 12% |

**How good are the forecasts?** Log loss on the 2026/27 test season so far (lower is better; never used for training or tuning):

| Segment | Matches | Ensemble | Betting market | Base rates |
|---|---:|---:|---:|---:|
| All matches (incl. 10 foreign leagues) | 1,534 | **0.949** | – | 1.066 |
| Matches with odds | 1,388 | 0.962 | **0.953** | 1.066 |
| 🇩🇪 Bundesliga | 108 | 0.989 | **0.982** | 1.044 |
| ⭐ Champions League | 90 | **0.836** | – | 1.010 |
| 🏆 DFB-Pokal | 56 | **0.804** | – | 1.144 |
| BVB matches | 20 | **0.886** | – | 1.060 |

The ensemble clearly beats the base rates. It comes within 0.009 of the bookmakers' average pre-match odds, which is what to expect from a model without line-up information.
<!-- /generated:snapshot -->

## Tips vs results

The model's tip for each BVB match, two hours before kickoff, against the real result
(Kicktipp points: 4 exact score, 3 goal difference, 2 tendency). The tip is the score with the most expected
points, which is not always the single most likely score.

<!-- generated:tips -->
**13 of 20 tendencies right (65%), 4 exact scores, 40 points** (2.0 per match; the model expected 1.5). Tipping a BVB win every time would have got 13 of 20 tendencies right.

All matches with tip, result and points: **[docs/HISTORY.md](docs/HISTORY.md)**
<!-- /generated:tips -->

## Data sources

| Source | What | Access |
|---|---|---|
| [OpenLigaDB](https://www.openligadb.de) | Fixtures, results and goal scorers: Bundesliga, 2. Bundesliga, DFB-Pokal, Champions League (2023/24 – 2026/27) | Open JSON API |
| [football-data.co.uk](https://www.football-data.co.uk) | Shots, xG and betting odds for German leagues; results of 10 foreign top divisions | Open CSV files |
| [API-Football](https://www.api-football.com/documentation-v3) | Players reported missing or doubtful per fixture | Free API key (`API_FOOTBALL_KEY`) |

👉 Endpoints, API key setup, refresh cadence and the sources that were checked but not used:
**[docs/data-sources.md](docs/data-sources.md)**

## Methods

* **[Features](docs/methods/features.md).** Elo ratings across all competitions, Colley and PageRank per
  league, rolling form, venue splits and rest days, all strictly pre-match.
* **[Match models](docs/methods/match-models.md).** A Poisson team-strength model with Dixon-Coles
  correction and league effects. Logistic regression, random forest and gradient boosting run alongside it.
  They are blended into one ensemble with consistent scorelines.
* **[Evaluation](docs/methods/evaluation.md).** A season-level walk-forward (train 2024/25, validate 2025/26,
  test 2026/27) scored with log loss, Brier and RPS, plus calibration, against base rates and the betting market.
* **[Players & absences](docs/methods/players-and-absences.md).** Scoring shares from goal events. Absences
  from the injury feed lower expected goals, and anytime-scorer odds follow from them.
* **[Season simulation](docs/methods/season-simulation.md).** Monte Carlo tables for the Bundesliga and the UCL
  league phase. The simulation continues into the UCL knockout bracket.
* **[Data product](docs/methods/data-product.md).** An ODPS descriptor, ODCS contracts with automatic quality
  checks, a metaDb and a sidecar API.

All method pages: [docs/methods](docs/methods/README.md)

## Streamlit app

![Overview](docs/images/overview.png)

| | |
|---|---|
| **Fixtures & forecasts**: every open BVB fixture<br>![Fixtures](docs/images/fixtures.png) | **Season projection**: Bundesliga table and BVB's position and points<br>![Season projection, Bundesliga](docs/images/season-bundesliga.png) |
| **Champions League**: league phase<br>![Champions League league phase](docs/images/season-ucl.png) | **Champions League**: knockout rounds<br>![Champions League knockout rounds](docs/images/season-ucl-knockout.png) |
| **Players & absences**: anytime scorers, what-if, absences<br>![Players and absences](docs/images/players.png) | **BVB form & ratings**: Elo, goals vs xG, surprises<br>![Form and ratings](docs/images/form.png) |
| **Match explorer**: any pairing of this season's clubs<br>![Match explorer](docs/images/explorer.png) | **Model performance**: metrics, calibration, importance<br>![Model performance](docs/images/performance.png) |
| **Data product**: lineage, runs, contract checks<br>![Data product](docs/images/data-product.png) | |

## Quick start

```
uv sync                                   # Python 3.13 + locked dependencies in .venv
uv run bvb-predict run                    # ~4 min: ingest → features → models → simulate → publish → checks
uv run streamlit run app/streamlit_app.py # the app reads data/curated/*
uv run pytest                             # unit and contract tests
```

<!-- generated:quickstart -->
The repository contains published outputs as of 7 Dec 2026, 16:05 UTC, so the app runs without a pipeline run.
`uv run bvb-predict run --as-of 2026-12-07T16:05:53Z` reproduces them; without `--as-of` the run uses the
current time.
<!-- /generated:quickstart -->

Set `API_FOOTBALL_KEY` for the injury feed ([setup](docs/data-sources.md#api-key-setup)).

**Daily update on GitHub.** The workflow [`.github/workflows/update.yml`](.github/workflows/update.yml) runs the
whole pipeline every morning at 05:17 UTC, runs the tests and contract checks, and commits the new forecasts,
cards, README sections and [`docs/HISTORY.md`](docs/HISTORY.md) to `main`. It needs the repository secret
`API_FOOTBALL_KEY` for the injury feed, and can also be started by hand from the Actions tab (optionally with
an as-of time).

## Project layout

```
src/bvb_predict/
  sources/        input-port adapters (OpenLigaDB, football-data, API-Football) with on-disk cache
  transform.py    curated matches table
  features.py     Elo, Colley, PageRank, rolling form, rest
  models/         poisson.py (Dixon-Coles), classifiers.py
  modeling.py     walk-forward Poisson, backtest, fixture predictions
  players.py      player stats, scoring shares, absences, anytime-scorer forecasts
  cards.py        README cards: next game and season outlook (docs/images/*.svg)
  readme.py       generated README blocks between <!-- generated:… --> markers
  tips.py         tip per BVB match (ledger data/curated/bvb_tips.csv) and Kicktipp points
  simulation.py   Monte Carlo tables and the UCL knockout bracket
  quality.py      ODCS contract checks
  metadb.py       embedded state
  sidecar.py      discovery / observability / control endpoints
  pipeline.py     orchestration + CLI
app/              Streamlit app (streamlit_app.py + views/)
data_product/     odps.yaml + contracts/
data/curated/     published output ports
docs/             data sources, methods, screenshots
tests/            unit + contract tests (pytest)
```

## Limitations

* **Missing match data.** There are no line-ups, minutes, assists or cards. Player importance is measured
  by goals alone.
* **Absences.** They are only as current as the last daily run (05:17 UTC), and the absence effect is a heuristic that
  has not been fitted to data.
* **xG.** It exists only from 2026/27 and only for league matches, so it is shown but not used as a model
  input.
* **Simplifications.** Tie-breakers ignore head-to-head, the knockout draw ignores country protection, and
  team strengths are frozen at the as-of date.

This project is educational: **not betting advice**.

## References

The methods follow two books:

* Haipeng Gao, Ari Joury, Weining Shen, Guanyu Hu: [*Soccer Analytics with Machine Learning*](https://learning.oreilly.com/library/view/-/9781098181109/), O'Reilly, 2026. Features, Poisson and classification models, tree ensembles, evaluation and betting markets.
* Jean-Georges Perrin: [*Building Data Products*](https://learning.oreilly.com/library/view/-/9798341629394/), O'Reilly, 2026 (early release). Data contracts (ODCS), the data product descriptor (ODPS), quality, metaDb and the sidecar.
