# Evaluation

[← Methods](README.md)

**In short:** the models are trained on one season, tuned on the next and tested on the current one.
Past forecasts are compared with the real results, with fixed base rates and with the bookmakers.

## Splits

Whole seasons, never shuffled:

| Split | Season | Use |
|---|---|---|
| Train | 2024/25 (2023/24 only as history for ratings and form) | Fit the classifiers |
| Validation | 2025/26 | Choose settings and ensemble weights |
| Test | 2026/27 so far | Only scored, never used for any choice |

The goals model is **refit every week** and predicts only the next week, so every past forecast uses only
matches that were already played.

## Scores

For $`N`$ matches with forecast $`p_{i,k}`$ for outcome $`k`$ (home, draw, away) and $`o_{i,k} = 1`$ for
what happened, $`0`$ otherwise:

| Score | Formula | Meaning |
|---|---|---|
| **Log loss** (main score) | $`-\frac{1}{N}\sum_i \ln p_{i,\text{actual}}`$ | Punishes confident mistakes; 0 is perfect, guessing ⅓ each gives 1.10 |
| Brier score | $`\frac{1}{N}\sum_i \sum_k (p_{i,k} - o_{i,k})^2`$ | Squared distance to what happened |
| RPS | $`\frac{1}{N}\sum_i \frac{1}{2}\sum_{k=1}^{2} (P_{i,k} - O_{i,k})^2`$ | Same on cumulative chances $`P`$, $`O`$: a home win is "closer" to a draw than to an away win |
| Accuracy | share of matches where the most likely outcome happened | For reference only |

**Calibration:** forecasts are grouped into ten bins (0–10%, 10–20%, …). In each bin the forecast chance
should match how often it happened (app: *Model performance*).

## Benchmarks

* **Base rates** (the floor): 46% home, 25% draw, 29% away for every match.
* **Betting market** (the bar): average pre-match odds from football-data.co.uk, margin removed
  ([formula](features.md#betting-odds)). A public-data model without line-ups usually stays slightly behind.

## Segments

Every score is reported for all matches, matches with odds, Bundesliga, DFB-Pokal, Champions League and
BVB matches, per split and per model (`backtest_metrics.csv`). The test-season forecasts per match are in
`backtest_predictions.csv`.

## Not evaluated

* The absence adjustment and the scorer odds: there is no historical absence data to test them on.
* The knockout simulation: no finished season in the new format to compare with yet.
