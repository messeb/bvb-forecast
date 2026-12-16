# BVB Forecast · 2026/27

<!-- generated:lastrun -->
<p align="center"><a href="../../actions/workflows/update.yml"><img src="https://img.shields.io/badge/last%20pipeline%20run-16%20Dec%202026%2C%2010%3A13%20UTC%20%C2%B7%20304%2F304%20checks%20passed-FDE100?style=for-the-badge&labelColor=111111" alt="last pipeline run: 16 Dec 2026, 10:13 UTC · 304/304 checks passed"></a></p>
<!-- /generated:lastrun -->

An open data product that forecasts **every Borussia Dortmund match** of the 2026/27 season (Bundesliga,
Champions League, DFB-Pokal) and **updates itself every day at 11:00**.

* **Match forecasts:** win / draw / loss chances and a score tip for every open BVB match.
* **Season outlook:** where BVB will finish, from 10,000 simulated seasons.
* **Players:** who is missing, and who is likely to score.
* **Honest check:** every forecast is scored against the real results and the bookmakers.
* **Gameday PDF:** a one-page preview for every BVB match, published as a [release](../../releases).

<p align="center"><a href="https://to.messeb.com/contact"><img src="https://img.shields.io/badge/-messingfeld-0A66C2?style=flat-square&logo=data:image/svg%2bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI+PHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0yMC40NDcgMjAuNDUyaC0zLjU1NHYtNS41NjljMC0xLjMyOC0uMDI3LTMuMDM3LTEuODUyLTMuMDM3LTEuODUzIDAtMi4xMzYgMS40NDUtMi4xMzYgMi45Mzl2NS42NjdIOS4zNTFWOWgzLjQxNHYxLjU2MWguMDQ2Yy40NzctLjkgMS42MzctMS44NSAzLjM3LTEuODUgMy42MDEgMCA0LjI2NyAyLjM3IDQuMjY3IDUuNDU1djYuMjg2ek01LjMzNyA3LjQzM2EyLjA2MiAyLjA2MiAwIDEgMSAwLTQuMTI1IDIuMDYyIDIuMDYyIDAgMCAxIDAgNC4xMjV6TTcuMTE5IDIwLjQ1MkgzLjU1NVY5aDMuNTY0djExLjQ1MnpNMjIuMjI1IDBIMS43NzFDLjc5MiAwIDAgLjc3NCAwIDEuNzI5djIwLjU0MkMwIDIzLjIyNy43OTIgMjQgMS43NzEgMjRoMjAuNDUxQzIzLjIgMjQgMjQgMjMuMjI3IDI0IDIyLjI3MVYxLjcyOUMyNCAuNzc0IDIzLjIgMCAyMi4yMjIgMGguMDAzeiIvPjwvc3ZnPg==" alt="LinkedIn: messingfeld"></a></p>

## Next game

<p align="center">
  <img src="docs/images/next-game.svg" width="800"
       alt="Next game card: kickoff, the model's tip, BVB win / draw / loss chances, expected goals and the most likely BVB scorer">
</p>

## Season outlook

<!-- generated:expected -->
<table>
  <tr><td colspan="2" align="center"><sub>As of 16 Dec 2026, 10:11 UTC (after Bundesliga matchday 13) · 10,000 simulated seasons</sub></td></tr>
  <tr>
    <td align="center"><a href="#expected-outcome"><img src="https://img.shields.io/badge/Bundesliga-expected%203rd%20%C2%B7%2068%20pts-FDE100?style=for-the-badge&labelColor=111111" alt="Bundesliga: expected 3rd · 68 pts"></a></td>
    <td align="center"><a href="#expected-outcome"><img src="https://img.shields.io/badge/UCL%20league%20phase-expected%207th%20%C2%B7%2016%20pts-1F4E9C?style=for-the-badge&labelColor=111111" alt="UCL league phase: expected 7th · 16 pts"></a></td>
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

"Expected" = the average over all simulated seasons. The knockout card plays every simulated league phase on
through the bracket ([how](docs/methods/season-simulation.md#champions-league-knockout-rounds)).

### Bundesliga position, matchday by matchday

<p align="center">
  <img src="docs/images/bvb-matchday-position.svg" width="800"
       alt="Bundesliga 2026/27, 34 matchdays: BVB's real league position after each matchday against the model's expected final position as it stood after that matchday">
</p>

This section shows BVB's **Bundesliga** position only, not the Champions League or DFB-Pokal. The **black line** is BVB's real place in the table after each finished matchday. The **yellow line** is the model's
expected final position as it stood after that matchday, from the simulation of 10,000 seasons at that time. The
dashed yellow line to matchday 34 is only today's expectation: the model does not project a position for each future
matchday.

The chart is rebuilt by every daily run, so it picks up a Bundesliga result the next morning at 11:00 Berlin time.

## Form and next matches

<!-- generated:snapshot -->
### Recent form

Last five competitive matches.

| | Date | Competition | Match | Score |
|---|---|---|---|---|
| ✅ | Sat 12 Dec | Bundesliga | **BVB** – Augsburg | 4:2 |
| ✅ | Wed 9 Dec | Champions League | **BVB** – Inter | 2:1 |
| ✅ | Sun 6 Dec | Bundesliga | Schalke – **BVB** | 0:1 |
| ❌ | Wed 2 Dec | DFB-Pokal | Frankfurt – **BVB** | 5:2 |
| ❌ | Sun 29 Nov | Bundesliga | **BVB** – Leverkusen | 1:2 |

### Next three matches

BVB's chances after 90 minutes: 🟩 win · ⬜ draw · 🟥 loss, one square = 10%. **Tip** = the score with the most expected Kicktipp points; the % is the chance of exactly that score.

| Date | Match | BVB win · draw · loss | Expected goals | Tip |
|---|---|---|---|---|
| Sat&nbsp;19&nbsp;Dec | 🇩🇪 RB Leipzig – **BVB** | 🟩⁠🟩⁠🟩⁠🟩⁠⬜⁠⬜⁠🟥⁠🟥⁠🟥⁠🟥<br>36% · 26% · 38% | 1.65&nbsp;:&nbsp;1.60 | **2:1**<br>8% |
| Fri&nbsp;8&nbsp;Jan | 🇩🇪 **BVB** – Mainz | 🟩⁠🟩⁠🟩⁠🟩⁠🟩⁠🟩⁠🟩⁠⬜⁠⬜⁠🟥<br>67% · 19% · 13% | 2.31&nbsp;:&nbsp;0.94 | **2:1**<br>10% |
| Tue&nbsp;12&nbsp;Jan | 🇩🇪 Köln – **BVB** | 🟩⁠🟩⁠🟩⁠🟩⁠🟩⁠⬜⁠⬜⁠🟥⁠🟥⁠🟥<br>47% · 25% · 28% | 1.27&nbsp;:&nbsp;1.72 | **1:2**<br>9% |

### Absences against RB Leipzig

From the injury feed. Together they lower BVB's expected goals by 7% (half of their share of BVB's goals).

| Player | Status | Injury | Share of BVB goals |
|---|---|---|---:|
| Svensson | out | Hip Injury | 4% |
| Can | out | Knee Injury | 1% |
| dos Santos | doubtful | Illness | – |
| Kobel | out | Knee Injury | – |
| Konstantelias | out | Knee Injury - ACL | 1% |
| Lerma | out | Muscle Injury | – |
| Karetsas | doubtful | Ankle Injury | 2% |
| Reggiani | out | Foot Injury | 1% |
| Sabitzer | out | Calf Injury | 2% |
| Inacio | out | Knee Injury | 3% |
| Anton | out | Illness | 1% |

### Likely BVB scorers against RB Leipzig

| Player | Scores | Scores twice or more | Share of BVB goals |
|---|---:|---:|---:|
| Guirassy | 37% | 8% | 25% |
| Nmecha | 22% | 3% | 13% |
| Fabio Silva | 21% | 2% | 12% |

<!-- /generated:snapshot -->

## How good is the model?

<!-- generated:accuracy -->
Log loss on the 2026/27 season so far: lower is better, and these matches were never used for training or tuning. The blend is the forecast shown everywhere else; the other columns are the single models it is made from, the bookmakers and the base rate. Best value per row in bold.

| Segment | Matches | Blend | Bookmakers | Base rates | Elo | Logistic reg. | Random forest | Gradient boost. | Goals model |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| All matches (incl. 10 foreign leagues) | 1,733 | 0.957 | – | 1.067 | 0.958 | **0.955** | 0.957 | 0.958 | 0.968 |
| Matches with odds | 1,569 | 0.966 | **0.959** | 1.067 | 0.969 | 0.964 | 0.965 | 0.967 | 0.977 |
| 🇩🇪 Bundesliga | 117 | 0.993 | **0.984** | 1.045 | 0.987 | 0.990 | 1.002 | 0.994 | 0.989 |
| ⭐ Champions League | 108 | 0.903 | – | 1.032 | **0.896** | 0.919 | 0.905 | 0.900 | 0.931 |
| 🏆 DFB-Pokal | 56 | 0.804 | – | 1.144 | 0.770 | **0.758** | 0.822 | 0.824 | 0.790 |
| BVB matches | 22 | 0.877 | – | 1.034 | 0.862 | **0.847** | 0.886 | 0.890 | 0.866 |

The model clearly beats the base rates. On the 281 Bundesliga, DFB-Pokal and Champions League matches of the test season, the best single model is the Elo (0.909) and the blend is +0.012 against it (95% interval -0.011 to +0.034), within the noise. It is 0.007 behind the bookmakers on matches with odds, as expected for a model without line-ups.
<!-- /generated:accuracy -->

## Tips vs results

<!-- generated:tips -->
**14 of 22 outcomes right (64%), 4 exact scores, 41 points**: 1.9 per match. Where expected points were recorded (2 tips), the model expected 1.3 per match. Always tipping a BVB win would have got 15 of 22 outcomes right. Tips up to 6 Dec 2026 are the ones published at the time (rule v1: the most likely score within the most likely outcome). From 7 Dec the tip maximises expected points (rule v2).

All matches with tip, result and points: **[docs/HISTORY.md](docs/HISTORY.md)**
<!-- /generated:tips -->

## How it works

```mermaid
flowchart LR
  A[OpenLigaDB<br>football-data<br>API-Football] --> B[Features] --> C[5 models] --> D[Forecast]
  D --> E[Absences] --> F[Tip]
  E --> G[10,000 seasons]
  F --> H[Checked outputs]
  G --> H
```

1. **Rate the teams** ([features](docs/methods/features.md)). Elo moves a rating after every match by how
   surprising the result was: $`R' = R + K\,(S - E)`$, with $`S`$ the result (1, ½, 0) and $`E`$ the
   expected result. Form, rest days and two league ratings (Colley, PageRank) complete the picture.
2. **Predict goals** ([match models](docs/methods/match-models.md)). Each side scores like a Poisson process:
   $`P(k \text{ goals}) = \lambda^k e^{-\lambda} / k!`$, where $`\lambda`$ grows with own attack and the
   opponent's weak defence.
3. **Blend five models.** Goals model, Elo, logistic regression, random forest and gradient boosting are fitted
   on the seasons before 2025/26. The blend $`p = \sum_m w_m p_m`$ uses the weights that scored best on 2025/26
   (a 0.1 grid, searched on that season only). A weight of zero means the model adds nothing to the blend.
<!-- generated:weights -->
Current weights: goals model 0.20, Elo 0.10, logistic regression 0.00, random forest 0.50, gradient boosting 0.20. Logistic regression gets no weight in this run.
<!-- /generated:weights -->

4. **Account for absences** ([players](docs/methods/players-and-absences.md)). A missing player costs half of
   his share of the club's goals: $`\lambda' = \lambda\,(1 - \tfrac12 \sum s_i)`$, at most −30%.
5. **Tip the score.** The tip is the score with the most expected Kicktipp points:
   $`\arg\max_t \sum P(x{:}y)\,\text{points}(t, x{:}y)`$.
6. **Simulate the season** ([simulation](docs/methods/season-simulation.md)). Play the rest of the season
   10,000 times: $`P(\text{top 4}) = \text{seasons in the top 4} / 10{,}000`$.
7. **Score the forecasts** ([evaluation](docs/methods/evaluation.md)). Log loss
   $`-\tfrac1N \sum \ln p_\text{actual}`$ punishes confident mistakes; lower is better.

All method pages: [docs/methods](docs/methods/README.md).

## The data product

| | |
|---|---|
| **Inputs** | [OpenLigaDB](https://www.openligadb.de) (results, scorers), [football-data.co.uk](https://www.football-data.co.uk) (shots, odds, foreign leagues), [API-Football](https://www.api-football.com) (injuries, free key). Details: [data sources](docs/data-sources.md) |
| **Outputs** | CSV files in [`data/curated/`](data/curated): matches, predictions, ratings, simulations, players, absences, tips, backtest |
| **Contracts** | One [ODCS](https://github.com/bitol-io/open-data-contract-standard) contract per output in [`data_product/contracts/`](data_product/contracts), described by the [ODPS](https://github.com/bitol-io/open-data-product-standard) file [`data_product/odps.yaml`](data_product/odps.yaml) |
| **Quality** | Every run checks every output against its contract (types, ranges, "probabilities sum to 1", freshness …) |
| **Updates** | [GitHub Actions](.github/workflows/update.yml) every day at 11:00 Berlin time: run, test, check, commit |
| **Gameday PDF** | On a BVB match day the same run prints a one-page A4 preview (forecast, tip, score chances, scorers, absences, form, season outlook) and publishes it as a [GitHub release](../../releases) |

Every output is a plain CSV file, so any tool can read it:

```python
import pandas as pd

pred = pd.read_csv("data/curated/predictions.csv")
bvb = pred[(pred.home_team == "Borussia Dortmund") | (pred.away_team == "Borussia Dortmund")]
print(bvb[["kickoff_utc", "home_team", "away_team", "p_home", "p_draw", "p_away"]].head())
```

More: [docs/methods/data-product.md](docs/methods/data-product.md).

## App

`uv run streamlit run app/streamlit_app.py`

![Overview](docs/images/overview.png)

| | |
|---|---|
| **Fixtures & forecasts**: every open BVB match<br>![Fixtures](docs/images/fixtures.png) | **Season projection**: Bundesliga table and BVB's position<br>![Season projection, Bundesliga](docs/images/season-bundesliga.png) |
| **Champions League**: league phase<br>![Champions League league phase](docs/images/season-ucl.png) | **Champions League**: knockout rounds<br>![Champions League knockout rounds](docs/images/season-ucl-knockout.png) |
| **Players & absences**: scorers, what-if, absences<br>![Players and absences](docs/images/players.png) | **Form & ratings**: Elo, goals vs xG, surprises<br>![Form and ratings](docs/images/form.png) |
| **Match explorer**: any pairing of this season's clubs<br>![Match explorer](docs/images/explorer.png) | **Model performance**: scores, calibration, importance<br>![Model performance](docs/images/performance.png) |
| **Data product**: lineage, runs, contract checks<br>![Data product](docs/images/data-product.png) | |

## Run it yourself

```
uv sync                                   # Python 3.14 and the locked dependencies
uv run bvb-predict run                    # about 4 minutes: download, model, simulate, publish, check
uv run streamlit run app/streamlit_app.py # the app
uv run pytest                             # tests
uv run --group pdf bvb-predict gameday    # one-page PDF for the next BVB match (dist/)
```

<!-- generated:quickstart -->
The repository contains published outputs as of 16 Dec 2026, 10:11 UTC, so the app runs without a pipeline run.
`uv run bvb-predict run --as-of 2026-12-16T10:11:52Z` reproduces them; without `--as-of` the run uses the
current time.
<!-- /generated:quickstart -->

For the injury feed set `API_FOOTBALL_KEY` ([setup](docs/data-sources.md#api-key-setup)).

## Project layout

```
src/bvb_predict/
  sources/        downloads with a local cache (OpenLigaDB, football-data, API-Football)
  transform.py    one clean match table
  features.py     Elo, Colley, PageRank, form, rest
  models/         goals model (poisson.py) and classifiers
  modeling.py     backtest and forecasts
  players.py      scorers, absences, scorer odds
  tips.py         score tips and Kicktipp points
  gameday.py      one-page gameday PDF
  simulation.py   season and knockout simulation
  quality.py      contract checks
  cards.py        SVG cards for this README
  readme.py       the generated parts of this README and docs/HISTORY.md
  metadb.py       run history (SQLite)
  sidecar.py      HTTP endpoints of the data product
  pipeline.py     runs it all (CLI: bvb-predict)
app/              Streamlit app
data_product/     odps.yaml and contracts/
data/curated/     the published data
docs/             data sources, methods, history, images
tests/            pytest
```

## Limitations

* **No line-ups, minutes, assists or cards** in the open sources, so a player's importance is measured by
  goals only.
* **Absences** are as fresh as the last daily run, and their effect is a fixed rule, not fitted to data.
* **xG** exists only from 2026/27 and only for league matches, so it is shown but not used by the models.
* **Simplified rules:** no head-to-head tie-breakers, no country protection in the knockout draw, team
  strengths frozen at the as-of date.

For learning and fun, **not betting advice**.

## Documentation

| For | Read |
|---|---|
| Using the forecasts | [Methods](docs/methods/README.md), [Data sources](docs/data-sources.md), [Tips vs results](docs/HISTORY.md) |
| Maintaining or extending the pipeline | [Architecture](docs/ARCHITECTURE.md), [Contributing](CONTRIBUTING.md) |
| Reporting a problem | [Support](SUPPORT.md), [Security policy](SECURITY.md) |

Licensed under the [MIT License](LICENSE). Contributions follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## References

* Haipeng Gao, Ari Joury, Weining Shen, Guanyu Hu: [*Soccer Analytics with Machine Learning*](https://learning.oreilly.com/library/view/-/9781098181109/), O'Reilly, 2026. Features, Poisson and classification models, evaluation, betting markets.
* Jean-Georges Perrin: [*Building Data Products*](https://learning.oreilly.com/library/view/-/9798341629394/), O'Reilly, 2026 (early release). Data contracts (ODCS), the product descriptor (ODPS), quality, metaDb, sidecar.
